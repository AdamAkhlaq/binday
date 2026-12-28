import json
from datetime import UTC, date, datetime

import pytest
from conftest import BLUE, CALENDAR, GREEN, RED

from binday import cli, state
from binday.config import REQUIRED
from binday.council import Collection, CouncilError

ENV = dict.fromkeys(REQUIRED, "value") | {"BIN_NAMES": json.dumps({GREEN: "Green Bin"})}


@pytest.fixture(autouse=True)
def council_dates(monkeypatch):
    collections = [
        Collection(date(2026, 12, 21), BLUE),
        Collection(date(2026, 12, 28), GREEN),
        Collection(date(2026, 12, 28), RED),
        Collection(date(2027, 1, 4), BLUE),
    ]
    monkeypatch.setattr(cli, "fetch_collections", lambda _config: collections)


def test_show_prints_the_next_collection_with_your_own_bin_names(monkeypatch, capsys):
    monkeypatch.setattr(cli, "today", lambda: date(2026, 12, 24))
    cli.show(ENV)
    assert capsys.readouterr().out == (
        "Next collection: Monday, 28 December 2026\n - Green Bin\n - Paper bin (Red)\n"
    )


def test_show_fails_with_a_message_when_nothing_is_upcoming(monkeypatch, capsys):
    monkeypatch.setattr(cli, "today", lambda: date(2027, 1, 5))
    with pytest.raises(SystemExit) as error:
        cli.show(ENV)
    # Python prints a text exit code as an error and exits with status 1.
    assert error.value.code == (
        "The council has no upcoming collections for this address"
    )
    assert capsys.readouterr().out == ""


def test_show_never_prints_a_partial_collection(monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, _tz=None):
            return datetime(2026, 12, 29, 12, tzinfo=UTC)

    # The green and red bins went the day before, so only the blue bin's date is known.
    monkeypatch.setattr(cli, "today", lambda: date(2026, 12, 29))
    monkeypatch.setattr(state, "datetime", Clock)
    with pytest.raises(SystemExit, match="hasn't published every bin's next date yet"):
        cli.show(ENV)


@pytest.fixture
def council_down(monkeypatch):
    def fail(_config):
        raise CouncilError("The council lookup failed: down")

    monkeypatch.setattr(cli, "fetch_collections", fail)


def test_show_uses_the_calendar_when_the_council_is_down(council_down, capsys):
    cli.show(dict.fromkeys(REQUIRED, "value") | CALENDAR, on=date(2027, 3, 5))
    output = capsys.readouterr()
    assert output.out.splitlines() == [
        "Next collection: Thursday, 11 March 2027",
        " - Garden bin (Green)",
        " - Paper bin (Red)",
        " - Rubbish bin (Grey)",
    ]
    assert output.err.splitlines() == [
        "The council lookup failed: down",
        "Using the council's calendar instead",
    ]


@pytest.mark.parametrize(
    ("settings", "on"), [({}, date(2027, 3, 5)), (CALENDAR, date(2028, 1, 21))]
)
def test_show_reports_an_outage_without_a_calendar_to_use(council_down, settings, on):
    with pytest.raises(CouncilError, match="down"):
        cli.show(dict.fromkeys(REQUIRED, "value") | settings, on=on)
