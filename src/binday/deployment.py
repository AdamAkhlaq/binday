"""The commands that put binday on AWS and Alexa."""

import json
import subprocess
from collections.abc import Mapping
from itertools import takewhile
from pathlib import Path
from typing import Any

from .config import ConfigError

# Never the default profile, which may belong to another AWS account.
PROFILE = "binday"
STACK = "binday"
ALEXA_SETTINGS = ("ALEXA_SKILL_ID", "ALEXA_CLIENT_ID", "ALEXA_CLIENT_SECRET")
SIGN_IN_HINT = ". If your sign-in has expired, run `aws login --profile binday-admin` and try again"


class CommandError(Exception):
    pass


def run(*command: str, **options: Any) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, check=True, text=True, **options)
    except FileNotFoundError as error:
        raise CommandError(
            f"The `{command[0]}` command isn't installed, or isn't on your PATH. "
            "See docs/setup.md for what to install"
        ) from error
    except subprocess.CalledProcessError as error:
        name = " ".join(takewhile(lambda word: not word.startswith("-"), command))
        hint = SIGN_IN_HINT if PROFILE in command else ""
        raise CommandError(
            f"Stopped because `{name}` failed, for the reason shown above{hint}"
        ) from error


def check_alexa_settings(env: Mapping[str, str | None]) -> None:
    """These are optional until the first deployment, so Config allows them to be blank.

    Saving them blank later would stop the widget from being updated.
    """
    if missing := [key for key in ALEXA_SETTINGS if not env.get(key)]:
        raise ConfigError(f"Missing settings: {', '.join(missing)}")


def linked_skill_id(env: Mapping[str, str | None]) -> str:
    """The skill ID in .env, once it's known to be the one ask-cli will update.

    ask-cli creates a new skill if its own file, which isn't in Git, has no ID.
    """
    skill_id = env.get("ALEXA_SKILL_ID") or ""
    try:
        states = json.loads(Path(".ask/ask-states.json").read_text("utf-8"))
        linked = states["profiles"]["default"]["skillId"]
    except OSError, ValueError, KeyError, TypeError:
        linked = None
    if linked != skill_id:
        raise CommandError(
            "This folder isn't linked to the skill in ALEXA_SKILL_ID, so uploading "
            'could change the wrong one. See "Using a new copy" in docs/setup.md'
        )
    return skill_id


def build_function() -> None:
    run("sam", "build")


def deploy_function(skill_id: str) -> None:
    run(
        *("sam", "deploy", "--profile", PROFILE),
        *("--parameter-overrides", f"SkillId={skill_id}"),
        # Otherwise, having nothing new to deploy counts as a failure.
        "--no-fail-on-empty-changeset",
    )


def function_arn() -> str:
    query = "Stacks[0].Outputs[?OutputKey=='FunctionArn'].OutputValue"
    result = run(
        *("aws", "cloudformation", "describe-stacks", "--profile", PROFILE),
        *("--stack-name", STACK, "--query", query, "--output", "text"),
        stdout=subprocess.PIPE,
    )
    arn = result.stdout.strip()
    if not arn.startswith("arn:"):
        raise CommandError(
            f"The {STACK} stack on AWS has no FunctionArn output. "
            "Check that template.yaml still has one"
        )
    return arn


def upload_skill() -> None:
    run("npx", "ask-cli", "deploy")
