from datetime import date

import pytest
from conftest import BLUE, GREEN

from binday.config import Config, ConfigError
from binday.council import Collection, CouncilError, parse_collections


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


def test_config_names_every_missing_setting():
    with pytest.raises(ConfigError, match="UPRN, SESSION_URL"):
        Config.from_mapping({})
