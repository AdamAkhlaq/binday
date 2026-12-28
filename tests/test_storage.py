import json
from dataclasses import replace
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest
from botocore.awsrequest import AWSResponse
from botocore.exceptions import ConnectionClosedError, ConnectTimeoutError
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


@pytest.fixture
def parameter_store(monkeypatch):
    """The real client, with a made-up network. Errors in `replies` are raised."""
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-2")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "made-up")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "made-up")
    client = storage.client.__wrapped__()
    client.replies = []
    client.calls = 0

    def reply(**_kwargs):
        client.calls += 1
        answer = client.replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        status = 500 if "__type" in answer else 200
        body = json.dumps(answer).encode()
        return AWSResponse("", status, {}, SimpleNamespace(stream=lambda: [body]))

    client.meta.events.register("before-send.ssm", reply)
    monkeypatch.setattr(storage, "client", lambda: client)
    return client


CLOSED = ConnectionClosedError(endpoint_url="https://aws.example")
SLOW = ConnectTimeoutError(endpoint_url="https://aws.example")


@pytest.mark.parametrize("fault", [CLOSED, SLOW, {"__type": "InternalServerError"}])
def test_reading_survives_a_brief_fault(parameter_store, fault):
    saved = {"Parameter": {"Value": State("user-1").to_json()}}
    parameter_store.replies += [fault, saved]
    assert storage.load_state() == State("user-1")


def test_a_save_is_only_tried_once_to_keep_to_its_time_limit(parameter_store):
    parameter_store.replies += [CLOSED, {"Version": 1}]
    with pytest.raises(ConnectionClosedError):
        storage.save_state(State())
    assert parameter_store.calls == 1
    assert parameter_store.meta.config.read_timeout == storage.TIMEOUT


@pytest.mark.parametrize(
    ("ours", "theirs", "kept"),
    [
        (YESTERDAY, TODAY, TODAY),
        (TODAY, YESTERDAY, TODAY),
        (None, TODAY, TODAY),
        (TODAY, None, TODAY),
        (None, None, None),
    ],
)
def test_keeps_the_dates_that_were_fetched_last(ours, theirs, kept):
    states = {
        None: State("user-1"),
        **{day: fetched_on(day, Collection(day, GREEN)) for day in (YESTERDAY, TODAY)},
    }
    state = replace(states[ours], user_id="user-2", shown="ours")
    result = state.with_newer_dates(states[theirs])
    assert result == replace(states[kept], user_id="user-2", shown="ours")
