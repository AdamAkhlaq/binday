import json
from datetime import date

import pytest
from conftest import BLUE, GREEN, RED

from binday import cli
from binday.config import REQUIRED
from binday.council import Collection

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
