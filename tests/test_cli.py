import json
import subprocess
from pathlib import Path

import pytest

from binday import cli
from binday.config import REQUIRED

FIXTURES = Path(__file__).parent / "fixtures"


def test_sync_config_never_uses_the_default_aws_profile(monkeypatch):
    calls = []
    monkeypatch.setattr(
        subprocess, "run", lambda command, **options: calls.append((command, options))
    )
    env = dict.fromkeys(REQUIRED, "secret") | {"BIN_NAMES": "", "LAMBDA_ARN": "arn"}

    cli.sync_config(env)

    [(command, options)] = calls
    assert command[command.index("--profile") + 1] == "binday"
    assert "UPRN" in json.loads(options["input"])
    assert not any("secret" in argument for argument in command)


def show_recording(monkeypatch, response, on):
    settings = FIXTURES / "council.env"
    options = ["--response", str(response), "--settings", str(settings), "--on", on]
    monkeypatch.setattr("sys.argv", ["binday", "show", *options])
    cli.main()


def test_shows_a_saved_council_response(monkeypatch, capsys):
    show_recording(monkeypatch, FIXTURES / "council-response.json", "2027-01-01")
    assert capsys.readouterr().out.splitlines() == [
        "Next collection: Monday, 04 January 2027",
        " - Green Bin",
        " - Blue Bin",
        " - Black Bin",
    ]


def test_explains_an_unreadable_response(monkeypatch, tmp_path):
    with pytest.raises(SystemExit, match="Could not read the saved response"):
        show_recording(monkeypatch, tmp_path / "missing.json", "2027-01-01")


def test_never_shows_a_partial_collection_from_an_old_response(monkeypatch):
    # The other bins went on the 4th, so their dates after that are unknown.
    with pytest.raises(SystemExit, match="no date from 2027-01-05 onwards for: Garden"):
        show_recording(monkeypatch, FIXTURES / "council-response.json", "2027-01-05")
