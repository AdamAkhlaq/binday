from datetime import UTC, date, datetime

from conftest import BLUE, GREEN

from binday import storage
from binday.council import Collection
from binday.storage import State

TODAY = date(2026, 12, 28)
YESTERDAY = date(2026, 12, 27)
NEXT_WEEK = date(2027, 1, 4)


def fetched_on(day, *collections):
    noon = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
    return State("user-1", noon, collections)


def test_dates_are_fresh_only_on_the_day_they_were_fetched():
    assert fetched_on(TODAY).is_fresh(TODAY)
    assert not fetched_on(YESTERDAY).is_fresh(TODAY)


def test_dates_never_fetched_are_not_fresh():
    assert not State().is_fresh(TODAY)


def test_fresh_follows_the_clock_in_the_uk():
    # Half past midnight on 2 July in the UK is still 1 July in UTC.
    state = State("user-1", datetime(2026, 7, 1, 23, 30, tzinfo=UTC))
    assert state.is_fresh(date(2026, 7, 2))
    assert not state.is_fresh(date(2026, 7, 1))


def test_settled_once_every_bin_has_an_upcoming_date():
    state = fetched_on(
        TODAY,
        Collection(YESTERDAY, GREEN),
        Collection(NEXT_WEEK, GREEN),
        Collection(NEXT_WEEK, BLUE),
    )
    assert state.is_settled(TODAY)


def test_not_settled_while_a_bin_has_only_past_dates():
    state = fetched_on(TODAY, Collection(YESTERDAY, GREEN), Collection(NEXT_WEEK, BLUE))
    assert not state.is_settled(TODAY)


def test_not_settled_by_dates_from_an_earlier_day():
    state = fetched_on(YESTERDAY, Collection(NEXT_WEEK, GREEN))
    assert not state.is_settled(TODAY)


def test_a_save_keeps_to_its_time_limit(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-2")
    config = storage.saving_client.__wrapped__().meta.config
    assert config.read_timeout == storage.SAVE_TIMEOUT
    assert config.retries["total_max_attempts"] == 1
