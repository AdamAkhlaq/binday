import json
import subprocess
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from conftest import BLUE, CALENDAR, GREEN

from binday import cli, sample, skill, storage, widget
from binday.council import Collection
from binday.council_calendar import Calendar
from binday.schedule import EPOCH

TODAY = date(2026, 12, 27)
SAVED = storage.State(
    "user-1",
    datetime(2026, 12, 27, 12, tzinfo=UTC),
    (Collection(date(2026, 12, 28), GREEN), Collection(date(2027, 1, 4), BLUE)),
)


@pytest.fixture
def echo(monkeypatch, config):
    class Echo:
        state = SAVED
        has_widget = True

    echo = Echo()
    echo.pushed = []

    def push(_config, user_id, content, retry_for):
        # Longer, and it could arrive after the next scheduled update.
        assert retry_for <= timedelta(minutes=5)
        echo.pushed.append((user_id, content["collection"]))
        return echo.has_widget

    def fail(*_args):
        raise AssertionError("Sample data must not be saved or use the council")

    monkeypatch.setattr(storage, "load_config", lambda: config)
    monkeypatch.setattr(storage, "load_state", lambda: echo.state)
    monkeypatch.setattr(storage, "save_state", fail)
    monkeypatch.setattr(skill.council, "fetch_collections", fail)
    monkeypatch.setattr(widget, "push", push)
    monkeypatch.setattr(sample, "today", lambda: TODAY)
    return echo


@pytest.mark.parametrize("days", [-1, 0, 1, 5])
def test_shows_made_up_bins(echo, days):
    skill.handler({"task": "sample", "days": days, "bins": ["red", "Food Caddy"]})
    [(user_id, collection)] = echo.pushed
    assert user_id == "user-1"
    assert collection["day"] == (TODAY - EPOCH).days + days
    assert [item["name"] for item in collection["bins"]] == ["Red Bin", "Food Caddy"]


def test_opening_the_skill_replaces_made_up_bins(echo, monkeypatch):
    saved = []
    monkeypatch.setattr(storage, "save_state", saved.append)
    echo.state = replace(SAVED, shown="the real dates")
    skill.handler({"task": "sample", "days": 1, "bins": ["red"]})
    # The skill updates a widget it doesn't know to be up to date.
    assert saved == [SAVED]


def test_puts_the_saved_dates_back_without_the_council(echo):
    skill.handler({"task": "clear-sample"})
    [(_, collection)] = echo.pushed
    assert (collection["date"], collection["bins"][0]["name"]) == (
        "28 December",
        "Green Bin",
    )


def test_never_puts_back_a_partial_collection(echo, monkeypatch):
    # The green bin went on the 28th, so its date after that is unknown. The widget
    # shows an empty collection as "Waiting for new dates".
    monkeypatch.setattr(sample, "today", lambda: date(2026, 12, 29))
    skill.handler({"task": "clear-sample"})
    assert echo.pushed == [("user-1", {})]


def test_puts_back_the_collection_after_one_that_has_passed(echo, monkeypatch):
    # Saved on collection day, after the council had moved the green bin on.
    echo.state = storage.State(
        "user-1",
        datetime(2026, 12, 28, 12, tzinfo=UTC),
        (
            Collection(date(2026, 12, 28), GREEN),
            Collection(date(2027, 1, 4), GREEN),
            Collection(date(2027, 1, 4), BLUE),
        ),
    )
    monkeypatch.setattr(sample, "today", lambda: date(2026, 12, 30))
    skill.handler({"task": "clear-sample"})
    [(_, collection)] = echo.pushed
    assert collection["date"] == "4 January"
    assert [item["name"] for item in collection["bins"]] == ["Green Bin", "Blue Bin"]


def test_puts_back_the_calendar_when_nothing_is_saved(echo, monkeypatch, config):
    config = replace(config, calendar=Calendar.from_mapping(CALENDAR))
    monkeypatch.setattr(storage, "load_config", lambda: config)
    monkeypatch.setattr(sample, "today", lambda: date(2027, 3, 5))
    echo.state = storage.State("user-1")
    skill.handler({"task": "clear-sample"})
    [(_, collection)] = echo.pushed
    assert collection["date"] == "11 March"


def test_puts_back_an_empty_widget_when_nothing_is_saved(echo):
    echo.state = storage.State("user-1")
    skill.handler({"task": "clear-sample"})
    assert echo.pushed == [("user-1", {})]


@pytest.mark.parametrize(
    ("state", "has_widget", "message"),
    [(storage.State(), True, "No Echo"), (SAVED, False, "None of your devices")],
)
def test_says_when_there_is_nowhere_to_show_it(echo, state, has_widget, message):
    echo.state, echo.has_widget = state, has_widget
    with pytest.raises(widget.WidgetError, match=message):
        skill.handler({"task": "sample", "days": 1, "bins": ["green"]})


@pytest.fixture
def aws(monkeypatch):
    class Aws:
        response = {}

    aws = Aws()
    aws.commands = []

    def run(command, **_options):
        aws.commands.append(command)
        Path(command[-1]).write_text(json.dumps(aws.response), "utf-8")

    monkeypatch.setattr(subprocess, "run", run)
    return aws


def binday(monkeypatch, *arguments):
    monkeypatch.setattr("sys.argv", ["binday", *arguments])
    cli.main()


@pytest.mark.parametrize(
    ("arguments", "event"),
    [
        (
            ["tomorrow"],
            {"task": "sample", "days": 1, "bins": ["green", "blue", "black"]},
        ),
        (["5", "red"], {"task": "sample", "days": 5, "bins": ["red"]}),
        (["passed", "red"], {"task": "sample", "days": -1, "bins": ["red"]}),
        (["off"], {"task": "clear-sample"}),
    ],
)
def test_sample_command(aws, monkeypatch, arguments, event):
    binday(monkeypatch, "sample", *arguments)
    [command] = aws.commands
    assert command[command.index("--profile") + 1] == "binday"
    assert json.loads(command[command.index("--payload") + 1]) == event


def test_sample_command_reports_function_errors(aws, monkeypatch):
    aws.response = {"errorMessage": "No Echo is linked yet", "errorType": "WidgetError"}
    with pytest.raises(SystemExit, match="No Echo is linked yet"):
        binday(monkeypatch, "sample", "today")


def test_sample_command_rejects_unknown_days(aws, monkeypatch, capsys):
    with pytest.raises(SystemExit):
        binday(monkeypatch, "sample", "someday")
    assert "a number of days" in capsys.readouterr().err
    assert aws.commands == []
