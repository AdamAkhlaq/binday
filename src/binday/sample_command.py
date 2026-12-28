"""The `binday sample` command, which asks the Lambda function to show sample data."""

import json
import subprocess
import sys
from argparse import ArgumentParser, ArgumentTypeError
from pathlib import Path
from tempfile import TemporaryDirectory

DAYS = {"passed": -1, "today": 0, "tomorrow": 1}
OFF = "off"


def add_arguments(parser: ArgumentParser) -> None:
    parser.add_argument(
        "when",
        type=_when,
        help="today, tomorrow, passed, a number of days from today, "
        "or off to put the real dates back",
    )
    parser.add_argument(
        "bins",
        nargs="*",
        default=["green", "blue", "black"],
        help='colours, or full names such as "Food Caddy" (default: green blue black)',
    )


def run(profile: str, _env: object, when: int | str, bins: list[str]) -> None:
    if when == OFF:
        _invoke(profile, {"task": "clear-sample"})
        print("Sent the saved dates back to the widget")
        return
    _invoke(profile, {"task": "sample", "days": when, "bins": bins})
    print("Sent sample data to the widget. To put the real dates back, run:")
    print("  uv run binday sample off")


def _when(text: str) -> int | str:
    if text == OFF:
        return OFF
    try:
        return DAYS[text] if text in DAYS else int(text)
    except ValueError:
        choices = ", ".join((*DAYS, OFF))
        raise ArgumentTypeError(f"use {choices} or a number of days") from None


def _invoke(profile: str, event: dict) -> None:
    with TemporaryDirectory() as folder:
        output = Path(folder) / "response.json"
        subprocess.run(
            [
                *("aws", "lambda", "invoke", "--profile", profile),
                *("--function-name", "binday"),
                *("--cli-binary-format", "raw-in-base64-out"),
                *("--payload", json.dumps(event)),
                str(output),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        response = json.loads(output.read_text("utf-8"))
    # The AWS CLI counts a function that raised an error as a success.
    if "errorMessage" in response:
        sys.exit(
            f"The function couldn't update the widget: {response['errorMessage']}\n"
            "If you haven't deployed it since updating binday, do that first."
        )
