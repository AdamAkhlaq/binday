import io
import json
from datetime import date
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPCookieProcessor

import pytest
from conftest import GREEN

from binday import council
from binday.council import Collection, CouncilError, fetch_collections

SESSION = {"auth-session": "session-1"}
LOOKUP = {
    "integration": {
        "transformed": {"rows_data": {"0": {"Bin": GREEN, "Next": "2026-12-28"}}}
    }
}


class FakeOpener:
    """Answers with each reply in turn, and records what was asked."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.handlers = ()
        self.requests = []
        self.timeouts = []

    def open(self, request, timeout):
        self.requests.append(request)
        self.timeouts.append(timeout)
        return io.BytesIO(json.dumps(self.replies.pop(0)).encode())


@pytest.fixture
def answer_with(monkeypatch):
    def install(*replies):
        opener = FakeOpener(*replies)

        def build_opener(*handlers):
            opener.handlers = handlers
            return opener

        monkeypatch.setattr(council, "build_opener", build_opener)
        return opener

    return install


def test_looks_up_collections_with_a_new_session(config, answer_with):
    opener = answer_with(SESSION, LOOKUP)
    assert fetch_collections(config) == [Collection(date(2026, 12, 28), GREEN)]

    session_request, lookup_request = opener.requests
    assert session_request.full_url == config.session_url
    assert session_request.get_method() == "GET"

    url = urlsplit(lookup_request.full_url)
    query = parse_qs(url.query)
    assert f"{url.scheme}://{url.netloc}{url.path}" == config.api_url
    assert query["id"] == ["abc123"]
    assert query["sid"] == ["session-1"]
    assert lookup_request.get_method() == "POST"
    assert json.loads(lookup_request.data) == {
        "formValues": {"Section 1": {"uprn": {"value": "100000000001"}}}
    }


def test_both_requests_look_like_the_council_form(config, answer_with):
    opener = answer_with(SESSION, LOOKUP)
    fetch_collections(config)

    # The session's cookies have to be sent back with the lookup.
    assert any(isinstance(item, HTTPCookieProcessor) for item in opener.handlers)
    assert len(opener.requests) == 2
    for request in opener.requests:
        headers = {name.lower(): value for name, value in request.header_items()}
        assert headers["referer"] == config.referer
        assert headers["x-requested-with"] == "XMLHttpRequest"
        assert headers["content-type"] == "application/json"
        assert headers["accept"] == "application/json"
        assert headers["user-agent"] == "Mozilla/5.0"


def test_a_shorter_timeout_applies_to_both_requests(config, answer_with):
    opener = answer_with(SESSION, LOOKUP)
    fetch_collections(config, timeout=2)
    assert opener.timeouts == [2, 2]


def test_stops_when_the_council_gives_no_session(config, answer_with):
    opener = answer_with({})
    with pytest.raises(CouncilError, match="session ID"):
        fetch_collections(config)
    assert len(opener.requests) == 1
