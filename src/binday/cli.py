import argparse
import json
import shutil
import subprocess
import sys
from datetime import date
from functools import partial
from pathlib import Path

from dotenv import dotenv_values, find_dotenv

from . import documents, recording, sample_command
from .config import CONFIG_PARAMETER, OPTIONAL, REQUIRED, Config, ConfigError
from .council import CouncilError, fetch_collections
from .schedule import next_collection, today

# Never the default profile, which may belong to another AWS account.
PROFILE = "binday"


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="binday", description="Bin collection days on an Echo Show"
    )
    parser.set_defaults(run=show)
    commands = parser.add_subparsers()
    shown = commands.add_parser("show", help="print the next collection (the default)")
    recording.add_arguments(shown)
    sample = commands.add_parser("sample", help="show made-up bins on the widget")
    sample_command.add_arguments(sample)
    sample.set_defaults(run=partial(sample_command.run, PROFILE))
    commands.add_parser(
        "documents", help="build the widget and full-screen designs"
    ).set_defaults(run=documents.write)
    commands.add_parser(
        "package", help="build the Alexa skill package in build/"
    ).set_defaults(run=package)
    commands.add_parser(
        "sync-config", help="copy the settings in .env to AWS, encrypted"
    ).set_defaults(run=sync_config)
    options = vars(parser.parse_args())
    run = options.pop("run")
    try:
        run(dotenv_values(find_dotenv(usecwd=True)), **options)
    except (ConfigError, CouncilError) as error:
        sys.exit(str(error))


def show(
    env: dict[str, str | None],
    response: Path | None = None,
    settings: Path | None = None,
    on: date | None = None,
) -> None:
    config = Config.from_mapping(dotenv_values(settings) if settings else env)
    on = on or today()
    if response:
        collections = recording.read_collections(response, config, on)
    else:
        collections = fetch_collections(config)
    day = next_collection(collections, on)
    if day is None:
        sys.exit("The council has no upcoming collections for this address")
    print(f"Next collection: {day.date:%A, %d %B %Y}")
    for name in day.council_names:
        print(f" - {config.bin_names.get(name, name)}")


def package(env: dict[str, str | None]) -> None:
    target = Path("build/skill-package")
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree("skill-package", target)
    if arn := env.get("LAMBDA_ARN"):
        manifest_path = target / "skill.json"
        manifest = json.loads(manifest_path.read_text("utf-8"))
        manifest["manifest"]["apis"]["custom"]["endpoint"] = {"uri": arn}
        manifest_path.write_text(json.dumps(manifest, indent=2), "utf-8")
        print(f"Built {target}, connected to your Lambda function")
    else:
        print(f"Built {target}, without a Lambda function yet")


def sync_config(env: dict[str, str | None]) -> None:
    Config.from_mapping(env)
    values = {key: env[key] for key in (*REQUIRED, *OPTIONAL) if env.get(key)}
    # Passed through stdin so that the secrets never appear in the process list.
    subprocess.run(
        [
            *("aws", "ssm", "put-parameter", "--profile", PROFILE, "--overwrite"),
            *("--name", CONFIG_PARAMETER),
            *("--type", "SecureString"),
            *("--value", "file:///dev/stdin"),
        ],
        input=json.dumps(values),
        text=True,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    print(f"Saved your settings to {CONFIG_PARAMETER}")
