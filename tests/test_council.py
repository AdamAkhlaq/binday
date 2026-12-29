import io
import json
from dataclasses import replace
from datetime import date
from http.client import BadStatusLine, IncompleteRead

import pytest
from conftest import BLUE, FORM_PAGE, GREEN, SESSION, TOKEN

from binday import council
from binday.config import Config, ConfigError
from binday.council import (
    Collection,
    CouncilError,
    fetch_collections,
    parse_collections,
)


def response(*rows):
    data = {str(index): row for index, row in enumerate(rows)}
    return {"integration": {"transformed": {"rows_data": data}}}


def test_reads_next_and_last_dates(config):
    rows = response(
        {"Bin": GREEN, "Next": "2026-12-28", "Last": "2026-12-21"},
        {"Bin": BLUE, "Next": "2027-01-04", "Last": ""},
    )
    assert parse_collections(rows, config) == [
        Collection(date(2026, 12, 21), GREEN),
        Collection(date(2026, 12, 28), GREEN),
        Collection(date(2027, 1, 4), BLUE),
    ]


@pytest.mark.parametrize(
    "bad",
    [
        {"status": "error"},
        {},
        {"integration": None},
        {"integration": {"transformed": {"rows_data": []}}},
        ["not", "an", "object"],
        response("not a row"),
        response({"Renamed": GREEN, "Next": "2026-12-28"}),
        response({"Bin": GREEN, "Next": "28/12/2026"}),
    ],
)
def test_rejects_responses_without_collections(bad, config):
    with pytest.raises(CouncilError):
        parse_collections(bad, config)


@pytest.fixture
def replies(monkeypatch):
    """What the council's website sends back, in order. Errors are raised."""
    waiting = []

    class Opener:
        def open(self, _request, timeout):
            reply = waiting.pop(0)
            if isinstance(reply, Exception):
                raise reply
            text = reply if isinstance(reply, str) else json.dumps(reply)
            return io.BytesIO(text.encode())

    monkeypatch.setattr(council, "build_opener", lambda *_: Opener())
    return waiting


def test_looks_up_collections(config, replies):
    rows = response({"Bin": GREEN, "Next": "2026-12-28"})
    replies += [SESSION, FORM_PAGE, TOKEN, rows]
    assert fetch_collections(config) == [Collection(date(2026, 12, 28), GREEN)]


@pytest.mark.parametrize(
    "broken",
    [
        [TimeoutError()],
        [IncompleteRead(b"")],
        [BadStatusLine("")],
        [["not", "an", "object"]],
        [None],
        [{}],
        [SESSION, IncompleteRead(b"")],
        [SESSION, FORM_PAGE, IncompleteRead(b"")],
        [SESSION, FORM_PAGE, ["not", "an", "object"]],
        [SESSION, FORM_PAGE, TOKEN, IncompleteRead(b"")],
        [SESSION, FORM_PAGE, TOKEN, ["not", "an", "object"]],
    ],
)
def test_a_broken_council_website_counts_as_an_outage(config, replies, broken):
    replies += broken
    with pytest.raises(CouncilError):
        fetch_collections(config)


def test_a_malformed_council_url_counts_as_an_outage(config):
    with pytest.raises(CouncilError):
        fetch_collections(replace(config, session_url="not a url"))


def test_config_names_every_missing_setting():
    with pytest.raises(ConfigError, match="UPRN, SESSION_URL"):
        Config.from_mapping({})
