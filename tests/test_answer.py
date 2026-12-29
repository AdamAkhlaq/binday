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

# A made-up Christmas. The blue bin's week on the 23rd goes a day early, and the red
# bin's on the 30th not until the 4th.
EARLY, USUALLY_EARLY = date(2027, 12, 22), date(2027, 12, 23)
LATE, USUALLY_LATE = date(2028, 1, 4), date(2027, 12, 30)
AFTER_LATE = date(2028, 1, 6)
CHRISTMAS = {USUALLY_EARLY: EARLY, USUALLY_LATE: LATE}


@pytest.fixture
def config(config):
    return replace(config, calendar=Calendar.from_mapping(CALENDAR))


@pytest.fixture
def christmas(config):
    return moving(config, CHRISTMAS)


def moving(config, moved, **changes):
    return replace(config, calendar=replace(config.calendar, moved=moved, **changes))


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


def test_the_calendar_fills_in_the_bins_whose_saved_date_has_passed(config):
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


def test_a_moved_collection_still_on_its_usual_date_is_not_a_disagreement(
    config, caplog
):
    # Looked up two days before one collection, when the website hadn't moved the next.
    config = moving(config, {USUALLY_LATE: LATE})
    state = saved(date(2027, 12, 21), {USUALLY_EARLY: BLUE_WEEK, USUALLY_LATE: [RED]})
    christmas_eve = date(2027, 12, 24)
    assert known_collection(config, state, christmas_eve) == CollectionDay(
        LATE, RED_WEEK
    )
    assert known_dates(config, state, christmas_eve) == {
        GREEN: LATE,
        BLUE: AFTER_LATE,
        RED: LATE,
        GREY: LATE,
    }
    assert warnings(caplog) == []


@pytest.mark.parametrize(
    ("fetched_on", "dates", "bins"),
    [
        # The red bin is on neither its usual date nor its new one,
        (21, {23: BLUE_WEEK, 31: [RED]}, [RED]),
        # or on the new date of a collection it isn't in.
        (20, {22: BLUE_WEEK + (RED,)}, [RED]),
        # The blue bin is on the red bin's usual date.
        (21, {23: [GREEN, GREY], 30: [BLUE, RED]}, [BLUE]),
        # Each bin is in the other's week.
        (21, {23: RED_WEEK, 30: [BLUE]}, [RED, BLUE]),
        # Every bin is on the wrong weekday.
        (21, {24: BLUE_WEEK, 31: [RED]}, [GREEN, RED, BLUE, GREY]),
        # The green bin misses the collection that moves to the 4th.
        (27, {23: BLUE_WEEK, 30: [RED, GREY], 37: [GREEN]}, [GREEN]),
        # The green bin is suspended.
        (21, {-26: [GREEN], 23: [BLUE, GREY], 30: [RED]}, [GREEN]),
        # The red bin has no dates.
        (21, {23: BLUE_WEEK}, [RED]),
    ],
)
def test_waits_when_dates_around_a_move_show_the_calendar_is_wrong(
    christmas, caplog, fetched_on, dates, bins
):
    def december(day):
        return date(2027, 12, 1) + timedelta(days=day - 1)

    dates = {december(day): names for day, names in dates.items()}
    state = saved(december(fetched_on), dates)
    assert known_collection(christmas, state, date(2028, 1, 7)) is None
    [warning] = warnings(caplog)
    assert warning.endswith(f"differ from the saved ones for: {', '.join(bins)}")


def test_a_bin_that_misses_the_day_another_collection_moves_onto_disagrees(
    config, caplog
):
    # The 23rd moves onto the 30th, which is the green bin's own collection too.
    config = moving(config, {USUALLY_EARLY: USUALLY_LATE})
    dates = {
        USUALLY_EARLY: BLUE_WEEK,
        USUALLY_LATE: [RED, GREY],
        AFTER_LATE: [GREEN, BLUE],
    }
    state = saved(date(2027, 12, 26), dates)
    assert known_collection(config, state, date(2027, 12, 31)) is None
    [warning] = warnings(caplog)
    assert warning.endswith(f": {GREEN}")


def test_a_collection_that_moves_past_the_end_of_the_calendar_disagrees(
    christmas, caplog
):
    # The calendar can't say when the red bin goes, only that the saved date is wrong.
    config = moving(christmas, CHRISTMAS, until=date(2027, 12, 31))
    dates = {
        date(2027, 12, 16): RED_WEEK,
        USUALLY_EARLY: [BLUE, GREY],
        USUALLY_LATE: [RED],
    }
    state = saved(date(2027, 12, 21), dates)
    assert known_collection(config, state, date(2027, 12, 21)) is None
    [warning] = warnings(caplog)
    assert warning.endswith(f": {RED}")


def test_a_bin_that_went_early_is_not_still_due_on_its_usual_date(config):
    # The green bin's next date is missing, so the calendar is needed, but it ends
    # before the blue bin's following collection.
    config = moving(config, {USUALLY_EARLY: EARLY}, until=USUALLY_LATE)
    dates = {
        date(2027, 12, 9): [BLUE],
        date(2027, 12, 16): RED_WEEK,
        USUALLY_EARLY: [BLUE, GREY],
        USUALLY_LATE: [RED],
    }
    state = saved(date(2027, 12, 20), dates)
    answer = known_collection(config, state, USUALLY_EARLY)
    assert answer == CollectionDay(USUALLY_LATE, RED_WEEK)
    assert known_dates(config, state, USUALLY_EARLY) == {
        GREEN: USUALLY_LATE,
        BLUE: None,
        RED: USUALLY_LATE,
        GREY: USUALLY_LATE,
    }


def council_dates(moved):
    """Every collection around Christmas, as the council would list them."""
    dates = {}
    for week in range(12):
        usual_day = date(2027, 11, 25) + timedelta(days=7 * week)
        names = RED_WEEK if week % 2 else BLUE_WEEK
        dates.setdefault(moved.get(usual_day, usual_day), set()).update(names)
    return dates


def website(dates, on, days_late, moved_on):
    """Each bin's last and next dates, as the council's website gives them."""
    found = {}
    counted = on - timedelta(days=days_late)
    for name in (GREEN, BLUE, RED, GREY):
        days = [day for day, names in dates.items() if name in names]
        found.setdefault(max(d for d in days if d <= counted), []).append(name)
        following = min(d for d in days if d > on or (d == on and not moved_on))
        found.setdefault(following, []).append(name)
    return saved(on, found)


@pytest.mark.parametrize(
    "moved",
    [
        CHRISTMAS,
        {USUALLY_EARLY: date(2027, 12, 28), USUALLY_LATE: date(2027, 12, 29)},
        # Onto the same day as another collection, later and earlier.
        {USUALLY_EARLY: USUALLY_LATE},
        {USUALLY_LATE: AFTER_LATE},
        {USUALLY_LATE: USUALLY_EARLY},
        # Onto a day that another collection has moved away from.
        {USUALLY_EARLY: USUALLY_LATE, USUALLY_LATE: LATE},
    ],
)
@pytest.mark.parametrize("applied", [True, False], ids=["applied", "never applied"])
@pytest.mark.parametrize(
    ("days_late", "moved_on"),
    # The website moves next dates on during collection day, and can take a day more to
    # count a collection as the last one.
    [(1, False), (0, True), (1, True), (2, True)],
)
def test_every_day_around_christmas_gets_the_real_date(
    config, moved, applied, days_late, moved_on
):
    config = moving(config, moved)
    actual = council_dates(moved)
    listed = actual if applied else council_dates({})
    for start in range(42):
        fetched_on = date(2027, 12, 10) + timedelta(days=start)
        state = website(listed, fetched_on, days_late, moved_on)
        for days in range(22):
            on = min(fetched_on + timedelta(days=days), config.calendar.until)
            dates = known_dates(config, state, on)
            answer = known_collection(config, state, on)
            day = min(day for day in actual if day >= on)
            assert answer == CollectionDay(day, tuple(sorted(actual[day])))
            next_bins = {name for name, day in dates.items() if day == answer.date}
            assert min(filter(None, dates.values())) == answer.date
            assert next_bins == set(answer.council_names)


def test_a_moved_collection_is_not_shown_on_its_usual_date(christmas, caplog):
    # The website is working, but still gives the usual dates.
    state = saved(USUALLY_LATE, {USUALLY_LATE: RED_WEEK, AFTER_LATE: [BLUE]})
    answer = known_collection(christmas, state, USUALLY_LATE)
    assert answer == CollectionDay(LATE, RED_WEEK)
    assert known_dates(christmas, state, USUALLY_LATE) == {
        GREEN: LATE,
        BLUE: AFTER_LATE,
        RED: LATE,
        GREY: LATE,
    }
    assert warnings(caplog) == []


def test_the_website_wins_when_it_comes_back_with_the_new_date(christmas, caplog):
    # It moves the collection to the 5th, not to the 4th like the calendar.
    announced = date(2028, 1, 5)
    dates = {EARLY: BLUE_WEEK, announced: RED_WEEK, AFTER_LATE: [BLUE]}
    state = saved(date(2027, 12, 31), dates)
    answer = known_collection(christmas, state, date(2027, 12, 31))
    assert answer == CollectionDay(announced, RED_WEEK)
    [warning] = warnings(caplog)
    assert "but the calendar says" in warning
