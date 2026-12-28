import json
from datetime import date, timedelta

import pytest
from conftest import BLUE, CALENDAR, GREEN, GREY, RED
from dotenv import dotenv_values

from binday.config import OPTIONAL, REQUIRED, Config, ConfigError
from binday.council_calendar import NEEDED, SETTINGS, Calendar

ADDRESS = dict.fromkeys(REQUIRED, "value")
# In alphabetical order, as collections are.
BLUE_WEEK = [GREEN, BLUE, GREY]
RED_WEEK = [GREEN, RED, GREY]


def calendar(**changes):
    settings = CALENDAR | {f"CALENDAR_{key}": value for key, value in changes.items()}
    return Config.from_mapping(ADDRESS | settings).calendar


def days(calendar, on):
    found = {}
    for day, name in calendar.between(on, on + timedelta(days=42)):
        found.setdefault(day, []).append(name)
    return found


def next_day(calendar, on):
    return next(iter(days(calendar, on).items()))


def test_there_is_no_calendar_without_its_settings():
    assert Config.from_mapping(ADDRESS).calendar is None
    blank = dict.fromkeys(SETTINGS, "")
    assert Config.from_mapping(ADDRESS | blank).calendar is None


@pytest.mark.parametrize(
    ("on", "day", "bins"),
    [
        (date(2027, 3, 2), date(2027, 3, 4), BLUE_WEEK),
        (date(2027, 3, 4), date(2027, 3, 4), BLUE_WEEK),
        (date(2027, 3, 5), date(2027, 3, 11), RED_WEEK),
        # Before the dates that fix which week is which, and long after them.
        (date(2027, 2, 24), date(2027, 2, 25), RED_WEEK),
        (date(2027, 9, 10), date(2027, 9, 16), BLUE_WEEK),
    ],
)
def test_two_bins_take_turns(on, day, bins):
    assert next_day(calendar(MOVED=""), on) == (day, bins)


def test_moved_collections_keep_the_bins_of_their_usual_week():
    # Thursday 23 December goes on the Wednesday before, and Thursday the 30th not
    # until the following week, two days before that week's own collection.
    moved = calendar(MOVED='{"2027-12-23": "2027-12-22", "2027-12-30": "2028-01-04"}')
    assert days(moved, date(2027, 12, 14)) == {
        date(2027, 12, 16): RED_WEEK,
        date(2027, 12, 22): BLUE_WEEK,
        date(2028, 1, 4): RED_WEEK,
        date(2028, 1, 6): BLUE_WEEK,
        date(2028, 1, 13): RED_WEEK,
        date(2028, 1, 20): BLUE_WEEK,
    }


def test_a_moved_collection_is_still_to_come_after_its_usual_date():
    moved = calendar(MOVED='{"2027-12-30": "2028-01-04"}')
    assert next_day(moved, date(2027, 12, 31)) == (date(2028, 1, 4), RED_WEEK)


def test_a_collection_moved_onto_another_takes_all_the_bins():
    moved = calendar(MOVED='{"2027-12-23": "2027-12-30"}')
    together = [GREEN, RED, BLUE, GREY]
    assert next_day(moved, date(2027, 12, 20)) == (date(2027, 12, 30), together)


def test_a_bin_has_the_usual_and_real_dates_of_only_its_own_collections():
    moved = calendar(MOVED='{"2027-12-23": "2027-12-22", "2027-12-30": "2028-01-04"}')
    assert moved.dates_for(RED, date(2027, 12, 16), date(2028, 1, 4)) == [
        (date(2027, 12, 16), date(2027, 12, 16)),
        (date(2027, 12, 30), date(2028, 1, 4)),
    ]
    assert moved.dates_for(RED, date(2027, 12, 17), date(2028, 1, 3)) == []


def test_says_nothing_about_collections_after_its_last_date():
    ending = calendar(UNTIL="2027-12-16", MOVED="")
    assert next_day(ending, date(2027, 12, 16)) == (date(2027, 12, 16), RED_WEEK)
    assert days(ending, date(2027, 12, 17)) == {}


@pytest.mark.parametrize("key", NEEDED)
def test_a_calendar_with_settings_missing_is_refused(key):
    with pytest.raises(ConfigError, match=f"also needs {key}$"):
        Config.from_mapping(ADDRESS | CALENDAR | {key: ""})


def test_moved_dates_alone_are_refused():
    with pytest.raises(ConfigError, match="also needs CALENDAR_WEEKDAY"):
        Config.from_mapping(ADDRESS | {"CALENDAR_MOVED": "{}"})


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("WEEKDAY", "Thurs", "must be a day of the week, like Monday"),
        ("EVERY_WEEK", GREEN, "must be a JSON list"),
        ("EVERY_WEEK", "[1]", "must be a JSON list"),
        ("EVERY_WEEK", json.dumps([BLUE]), "can't be in both"),
        ("ALTERNATE_WEEKS", "{oops", "gives two bins a date each"),
        ("ALTERNATE_WEEKS", json.dumps({BLUE: "2027-03-04"}), "two bins a date each"),
        (
            "ALTERNATE_WEEKS",
            json.dumps({BLUE: "2027-03-04", RED: "2027-03-18"}),
            "must be in alternate weeks",
        ),
        (
            "ALTERNATE_WEEKS",
            json.dumps({BLUE: "2027-03-04", RED: "2027-03-12"}),
            "2027-03-12, which is a Friday, but CALENDAR_WEEKDAY is Thursday",
        ),
        (
            "ALTERNATE_WEEKS",
            json.dumps({BLUE: "2027-03-04", RED: "11 March"}),
            "'11 March', which isn't a date like",
        ),
        ("UNTIL", "Christmas", "CALENDAR_UNTIL has 'Christmas', which isn't a date"),
        ("MOVED", "[]", "pairs each usual date with its new one"),
        ("MOVED", '{"2027-12-23": 5}', "CALENDAR_MOVED has 5, which isn't a date"),
        ("MOVED", '{"2027-12-22": "2027-12-23"}', "2027-12-22, which is a Wednesday"),
        ("MOVED", '{"2027-12-30": "2027-01-04"}', "more than two weeks away"),
        (
            "MOVED",
            '{"2027-12-23": "2027-12-22", "2027-12-23": "2027-12-24"}',
            "once each",
        ),
    ],
)
def test_mistakes_are_explained(key, value, message):
    with pytest.raises(ConfigError, match=message):
        calendar(**{key: value})


@pytest.mark.parametrize(
    ("bins", "unmatched"),
    [
        ([], ", ".join([GREEN, RED, BLUE, GREY])),
        ([GREEN, RED, GREY], BLUE),
        ([GREEN, BLUE, RED, GREY, "Food caddy"], "Food caddy"),
    ],
)
def test_bins_must_be_the_ones_with_friendly_names(bins, unmatched):
    names = {"BIN_NAMES": json.dumps(dict.fromkeys(bins, "Friendly name"))}
    with pytest.raises(ConfigError) as error:
        Config.from_mapping(ADDRESS | CALENDAR | names)
    assert str(error.value).endswith(f"Only one of them has: {unmatched}")


def test_the_weekday_can_be_typed_in_any_case():
    assert calendar(WEEKDAY=" thursday ") == calendar()


def test_the_settings_can_be_typed_over_several_lines(tmp_path):
    env = tmp_path / ".env"
    env.write_text('CALENDAR_MOVED=\'{\n  "2027-12-23": "2027-12-22"\n}\'\n', "utf-8")
    read = Calendar.from_mapping(CALENDAR | dotenv_values(env))
    assert read and read.moved == {date(2027, 12, 23): date(2027, 12, 22)}


def test_a_full_calendar_leaves_most_of_the_settings_limit_free():
    usual = [date(2027, 12, 9) + timedelta(days=7 * week) for week in range(6)]
    moved = {str(day): str(day + timedelta(days=1)) for day in usual}
    settings = CALENDAR | {"CALENDAR_MOVED": json.dumps(moved)}
    assert Calendar.from_mapping(settings)
    assert set(settings) <= set(OPTIONAL)
    # A standard parameter holds 4,096 bytes.
    assert len(json.dumps(settings)) < 1024
