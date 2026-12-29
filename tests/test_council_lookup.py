import io
import json
from datetime import date
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPCookieProcessor

import pytest
from conftest import FORM_PAGE, GREEN, SESSION, TOKEN

from binday import council
from binday.council import Collection, CouncilError, fetch_collections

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
        reply = self.replies.pop(0)
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return io.BytesIO(text.encode())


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
    opener = answer_with(SESSION, FORM_PAGE, TOKEN, LOOKUP)
    assert fetch_collections(config) == [Collection(date(2026, 12, 28), GREEN)]

    session_request, _, _, lookup_request = opener.requests
    assert session_request.full_url == config.session_url
    assert session_request.get_method() == "GET"

    url = urlsplit(lookup_request.full_url)
    query = parse_qs(url.query)
    assert f"{url.scheme}://{url.netloc}{url.path}" == config.api_url
    assert query["id"] == ["abc123"]
    assert query["sid"] == ["session-1"]
    assert query["lookupContextToken"] == ["token.1+c/d="]
    assert lookup_request.get_method() == "POST"
    assert json.loads(lookup_request.data) == {
        "formValues": {"Section 1": {"uprn": {"value": "100000000001"}}}
    }


def test_swaps_the_ticket_in_the_form_for_a_token(config, answer_with):
    opener = answer_with(SESSION, FORM_PAGE, TOKEN, LOOKUP)
    fetch_collections(config)

    _, form_request, token_request, _ = opener.requests
    assert form_request.full_url == config.form_url
    assert form_request.get_method() == "POST"
    assert form_request.data == b"noLoginPrompt=1"

    url = urlsplit(token_request.full_url)
    assert f"{url.scheme}://{url.netloc}{url.path}" == (
        "https://council.example/issueContextToken"
    )
    assert parse_qs(url.query) == {
        "ctxType": ["form"],
        "uri": ["publish://bins/definition.json"],
        "lookupLoadTicket": ["ticket.1+a/b="],
        "sid": ["session-1"],
    }
    assert token_request.get_method() == "GET"


def test_every_request_looks_like_the_council_form(config, answer_with):
    opener = answer_with(SESSION, FORM_PAGE, TOKEN, LOOKUP)
    fetch_collections(config)

    # The session's cookies have to be sent back with the lookup.
    assert any(isinstance(item, HTTPCookieProcessor) for item in opener.handlers)
    session, form, token, lookup = (
        {name.lower(): value for name, value in request.header_items()}
        for request in opener.requests
    )
    for headers in (session, form, token, lookup):
        assert headers["referer"] == config.referer
        assert headers["user-agent"] == "Mozilla/5.0"
    for headers in (session, token, lookup):
        assert headers["x-requested-with"] == "XMLHttpRequest"
        assert headers["content-type"] == "application/json"
        assert headers["accept"] == "application/json"
    # The form is a page that a browser opens, not a request made by a script.
    assert "x-requested-with" not in form
    assert "content-type" not in form


def test_a_shorter_timeout_applies_to_every_request(config, answer_with):
    opener = answer_with(SESSION, FORM_PAGE, TOKEN, LOOKUP)
    fetch_collections(config, timeout=2)
    assert opener.timeouts == [2, 2, 2, 2]


def test_stops_when_the_council_gives_no_session(config, answer_with):
    opener = answer_with({})
    with pytest.raises(CouncilError, match="session ID"):
        fetch_collections(config)
    assert len(opener.requests) == 1


@pytest.mark.parametrize(
    "page",
    [
        "Our forms system is down",
        '{"form_uri":"publish:\\/\\/bins"}',
        '{"lookupLoadTicket":"ticket"}',
        '{"form_uri":"","lookupLoadTicket":""}',
    ],
)
def test_stops_when_the_form_is_not_on_its_page(config, answer_with, page):
    opener = answer_with(SESSION, page)
    with pytest.raises(CouncilError, match="form did not load"):
        fetch_collections(config)
    assert len(opener.requests) == 2


def test_stops_when_the_council_gives_no_token(config, answer_with):
    opener = answer_with(SESSION, FORM_PAGE, {})
    with pytest.raises(CouncilError, match="lookup token"):
        fetch_collections(config)
    assert len(opener.requests) == 3
