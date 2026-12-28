import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values, find_dotenv

from .config import CONFIG_PARAMETER, OPTIONAL, REQUIRED, Config, ConfigError
from .council import CouncilError, fetch_collections
from .deployment import (
    PROFILE,
    CommandError,
    build_function,
    deploy_function,
    function_arn,
    linked_skill_id,
    run,
    upload_skill,
)
from .schedule import next_collection, today

NO_ENV_FILE = (
    "There is no .env file in this folder. "
    "Copy .env.example to .env and fill it in, as described in docs/setup.md"
)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="binday", description="Bin collection days on an Echo Show"
    )
    parser.set_defaults(run=show)
    commands = parser.add_subparsers()
    commands.add_parser(
        "package", help="build the Alexa skill package in build/"
    ).set_defaults(run=package)
    commands.add_parser(
        "sync-config", help="copy the settings in .env to AWS, encrypted"
    ).set_defaults(run=sync_config)
    commands.add_parser(
        "deploy", help="update everything on AWS and Alexa, after the first setup"
    ).set_defaults(run=deploy)
    env_file = find_dotenv(usecwd=True)
    try:
        parser.parse_args().run(dotenv_values(env_file))
    except ConfigError as error:
        sys.exit(f"{error}. Fix this in {env_file}" if env_file else NO_ENV_FILE)
    except (CommandError, CouncilError) as error:
        sys.exit(str(error))


def show(env: dict[str, str | None]) -> None:
    config = Config.from_mapping(env)
    day = next_collection(fetch_collections(config), today())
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
    run(
        *("aws", "ssm", "put-parameter", "--profile", PROFILE, "--overwrite"),
        *("--name", CONFIG_PARAMETER),
        *("--type", "SecureString"),
        *("--value", "file:///dev/stdin"),
        input=json.dumps(values),
        stdout=subprocess.DEVNULL,
    )
    print(f"Saved your settings to {CONFIG_PARAMETER}")


def deploy(env: dict[str, str | None]) -> None:
    Config.from_mapping(env)
    skill_id = linked_skill_id(env)
    # Built first, so that a failed build leaves everything on AWS as it was.
    build_function()
    sync_config(env)
    deploy_function(skill_id)
    package(env | {"LAMBDA_ARN": function_arn()})
    upload_skill()
    print("Deployed binday to AWS and Alexa")
