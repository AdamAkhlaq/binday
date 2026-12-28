import logging
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from conftest import BLUE, CALENDAR, GREEN, GREY, RED

from binday.answer import calendar_collections, known_collection, known_dates
from binday.council import Collection
from binday.council_calendar import Calendar
from binday.schedule import CollectionDay
from binday.storage import State

# The calendar has the blue bin's week on the 4th and the red bin's on the 11th.
MONDAY = date(2027, 3, 1)
THURSDAY = date(2027, 3, 4)
NEXT_THURSDAY = date(2027, 3, 11)
BLUE_WEEK = (GREEN, BLUE, GREY)
RED_WEEK = (GREEN, RED, GREY)


@pytest.fixture
def config(config):
    return replace(config, calendar=Calendar.from_mapping(CALENDAR))


def saved(fetched_on, dates):
    """What was saved on a day, from each day's bins."""
    noon = datetime(fetched_on.year, fetched_on.month, fetched_on.day, 12, tzinfo=UTC)
    collections = [
        Collection(day, name) for day, names in dates.items() for name in names
    ]
    return State("user-1", noon, tuple(sorted(collections)))


def warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def test_the_calendar_answers_when_nothing_is_saved(config, caplog):
    answer = known_collection(config, State(), MONDAY)
    assert answer == CollectionDay(THURSDAY, BLUE_WEEK)
    assert warnings(caplog) == []


def test_without_a_calendar_there_is_no_answer(config):
    assert known_collection(replace(config, calendar=None), State(), MONDAY) is None


def test_the_calendar_takes_over_once_the_saved_collection_has_passed(config, caplog):
    state = saved(MONDAY, {THURSDAY: BLUE_WEEK, NEXT_THURSDAY: [RED]})
    assert known_collection(config, state, THURSDAY).council_names == BLUE_WEEK
    friday = THURSDAY + timedelta(days=1)
    # On their own, the saved dates would show only the red bin.
    expected = CollectionDay(NEXT_THURSDAY, RED_WEEK)
    assert known_collection(config, state, friday) == expected
    assert warnings(caplog) == []


def test_the_calendar_carries_on_through_a_long_outage(config):
    state = saved(MONDAY, {THURSDAY: BLUE_WEEK, NEXT_THURSDAY: [RED]})
    answer = known_collection(config, state, date(2027, 6, 1))
    assert answer == CollectionDay(date(2027, 6, 3), RED_WEEK)


@pytest.mark.parametrize(
    "dates",
    [
        {THURSDAY + timedelta(days=1): BLUE_WEEK, NEXT_THURSDAY: [RED]},
        {THURSDAY: RED_WEEK, NEXT_THURSDAY: [BLUE]},
    ],
)
def test_the_councils_lookup_wins_a_disagreement(config, caplog, dates):
    day, names = next(iter(dates.items()))
    answer = known_collection(config, saved(MONDAY, dates), MONDAY)
    assert answer == CollectionDay(day, names)
    [warning] = warnings(caplog)
    assert "but the calendar says" in warning


@pytest.mark.parametrize(
    ("dates", "bin_name"),
    [
        # Collected a day earlier than the calendar says,
        ({THURSDAY - timedelta(days=1): BLUE_WEEK, NEXT_THURSDAY: [RED]}, BLUE),
        # or a day later.
        ({THURSDAY + timedelta(days=1): BLUE_WEEK, NEXT_THURSDAY: [RED]}, BLUE),
        # The red bin's week, not the blue bin's.
        ({THURSDAY: RED_WEEK, NEXT_THURSDAY: [BLUE]}, RED),
        # The green bin isn't collected every week after all.
        ({THURSDAY: [BLUE, GREY], NEXT_THURSDAY: [GREEN, RED]}, GREEN),
        # A bin that the calendar has never heard of.
        ({THURSDAY: [*BLUE_WEEK, "Food caddy"], NEXT_THURSDAY: [RED]}, "Food caddy"),
        # The green bin is suspended.
        (
            {date(2027, 1, 7): [GREEN], THURSDAY: [BLUE, GREY], NEXT_THURSDAY: [RED]},
            GREEN,
        ),
    ],
)
def test_waits_when_the_saved_dates_show_the_calendar_is_wrong(
    config, caplog, dates, bin_name
):
    state = saved(MONDAY, dates)
    # After every saved date has passed.
    assert known_collection(config, state, NEXT_THURSDAY + timedelta(days=1)) is None
    [warning] = warnings(caplog)
    assert "Not using the calendar" in warning
    assert bin_name in warning


def test_a_collection_not_yet_counted_on_the_day_is_not_a_disagreement(config):
    # The council has moved every next date on, but not the last ones.
    dates = {
        date(2027, 2, 25): RED_WEEK,
        NEXT_THURSDAY: RED_WEEK,
        date(2027, 3, 18): [BLUE],
    }
    answer = known_collection(config, saved(THURSDAY, dates), date(2027, 3, 12))
    assert answer == CollectionDay(date(2027, 3, 18), BLUE_WEEK)


def test_every_answer_agrees_when_the_council_is_halfway_through_moving_on(config):
    # On collection day, the grey bin's next date has moved on and the green bin's
    # hasn't been published.
    dates = {
        date(2027, 2, 25): RED_WEEK,
        THURSDAY: [BLUE],
        NEXT_THURSDAY: [RED, GREY],
    }
    state = saved(THURSDAY, dates)
    answer = known_collection(config, state, THURSDAY)
    assert answer == CollectionDay(THURSDAY, BLUE_WEEK)
    assert known_dates(config, state, THURSDAY)[GREY] == THURSDAY


def test_a_last_date_a_day_out_of_date_is_not_a_disagreement(config):
    dates = {date(2027, 2, 25): RED_WEEK, THURSDAY: [BLUE], NEXT_THURSDAY: RED_WEEK}
    state = saved(THURSDAY + timedelta(days=1), dates)
    answer = known_collection(config, state, NEXT_THURSDAY + timedelta(days=1))
    assert answer == CollectionDay(date(2027, 3, 18), BLUE_WEEK)


@pytest.mark.parametrize(
    "published",
    [{}, {date(2028, 1, 4): [GREEN, GREY], date(2028, 1, 6): [BLUE]}],
)
def test_a_long_gap_at_christmas_does_not_look_like_a_suspended_bin(config, published):
    # The red bin's usual fortnight ends on the 30th, which moves to the 4th.
    moved = {
        date(2027, 12, 23): date(2027, 12, 22),
        date(2027, 12, 30): date(2028, 1, 4),
    }
    config = replace(config, calendar=replace(config.calendar, moved=moved))
    new_years_eve = date(2027, 12, 31)
    dates = {date(2027, 12, 16): [RED], date(2027, 12, 22): BLUE_WEEK, **published}
    answer = known_collection(config, saved(new_years_eve, dates), new_years_eve)
    assert answer == CollectionDay(date(2028, 1, 4), RED_WEEK)


def test_waits_when_a_bin_has_missed_a_collection_the_calendar_expected(config):
    # The green bin's last date is too recent for it to count as suspended.
    dates = {
        THURSDAY: [GREEN, BLUE],
        NEXT_THURSDAY: [RED, GREY],
        date(2027, 3, 18): [BLUE, GREY],
    }
    state = saved(date(2027, 3, 15), dates)
    assert known_collection(config, state, date(2027, 3, 15)) is None


def test_a_suspended_bin_missing_from_the_calendar_does_not_matter(config):
    dates = {THURSDAY: BLUE_WEEK, NEXT_THURSDAY: [RED]}
    state = saved(MONDAY, {date(2027, 1, 7): ["Food caddy"], **dates})
    answer = known_collection(config, state, THURSDAY + timedelta(days=1))
    assert answer.council_names == RED_WEEK


def test_saved_dates_after_the_calendar_ends_do_not_count_against_it(config):
    calendar = replace(config.calendar, until=NEXT_THURSDAY)
    dates = {THURSDAY: BLUE_WEEK, NEXT_THURSDAY: [RED], date(2027, 3, 19): [BLUE]}
    state = saved(THURSDAY, dates)
    answer = known_collection(replace(config, calendar=calendar), state, NEXT_THURSDAY)
    assert answer == CollectionDay(NEXT_THURSDAY, RED_WEEK)


@pytest.mark.parametrize("days", range(14))
def test_the_calendar_looks_far_enough_ahead_for_every_bin(config, days):
    collections = calendar_collections(config, MONDAY + timedelta(days=days))
    assert {item.council_name for item in collections} == {*BLUE_WEEK, *RED_WEEK}


def test_the_calendar_fills_in_only_the_bins_without_a_saved_date(config):
    state = saved(MONDAY, {THURSDAY: BLUE_WEEK, NEXT_THURSDAY: [RED]})
    friday = THURSDAY + timedelta(days=1)
    assert known_dates(config, state, friday) == {
        GREEN: NEXT_THURSDAY,
        BLUE: date(2027, 3, 18),
        RED: NEXT_THURSDAY,
        GREY: NEXT_THURSDAY,
    }


def test_a_calendar_that_does_not_match_gives_no_bin_a_date(config):
    state = saved(MONDAY, {THURSDAY: RED_WEEK, NEXT_THURSDAY: [BLUE]})
    friday = THURSDAY + timedelta(days=1)
    assert known_dates(config, state, friday) == {
        GREEN: None,
        BLUE: NEXT_THURSDAY,
        RED: None,
        GREY: None,
    }


def test_the_calendar_gives_every_bin_its_next_dates(config):
    collections = calendar_collections(config, MONDAY)
    red = [item.date for item in collections if item.council_name == RED]
    assert red[:2] == [NEXT_THURSDAY, date(2027, 3, 25)]
    assert calendar_collections(replace(config, calendar=None), MONDAY) == []
