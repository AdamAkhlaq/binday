"""Lets `binday show` read a saved council response, for when the website is down."""

import json
from argparse import ArgumentParser
from datetime import date
from pathlib import Path

from .config import Config
from .council import Collection, CouncilError, parse_collections


def add_arguments(parser: ArgumentParser) -> None:
    parser.add_argument(
        "--response", type=Path, help="use a saved council response, not the website"
    )
    parser.add_argument(
        "--settings", type=Path, help="use this settings file instead of .env"
    )
    parser.add_argument(
        "--on", type=date.fromisoformat, help="pretend today is YYYY-MM-DD"
    )


def read_collections(path: Path, config: Config, on: date) -> list[Collection]:
    try:
        response = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError) as error:
        raise CouncilError(f"Could not read the saved response: {error}") from error
    collections = parse_collections(response, config)
    upcoming = {item.council_name for item in collections if item.date >= on}
    if passed := {item.council_name for item in collections} - upcoming:
        # Showing only the other bins would look like a full answer.
        raise CouncilError(
            f"The saved response has no date from {on} onwards for: "
            f"{', '.join(sorted(passed))}. Use --on to pick an earlier day"
        )
    return collections
