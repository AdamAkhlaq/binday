import io
import json
import threading
from datetime import UTC, datetime, timedelta
from http.client import IncompleteRead
from urllib.parse import parse_qs

import pytest

from binday import widget
from binday.budget import Budget
from binday.widget import Delivery


@pytest.fixture
def amazon(monkeypatch):
    """Amazon's sign-in and widget services. Steps named in `stuck` never finish."""

    class Amazon:
        results = [{"deviceId": "a", "type": "INVALID_DEVICE"}]
        status = 200
        error = None
        stuck = ()

    amazon = Amazon()
    amazon.tokens = []
    amazon.updates = []
    test_over = threading.Event()
    amazon.carry_on = test_over.set

    def step(name):
        if name in amazon.stuck:
            test_over.wait()
        if amazon.error:
            raise amazon.error

    def urlopen(request, timeout):
        step("token")
        amazon.tokens.append(request)
        return io.BytesIO(b'{"access_token": "token"}')

    class Response(io.BytesIO):
        status = property(lambda _: amazon.status)
        reason = "Reason"

    class Connection:
        def __init__(self, host, timeout):
            assert host == widget.COMMANDS_HOST

        def connect(self):
            step("connect")

        def request(self, *request):
            amazon.updates.append(request)

        def getresponse(self):
            step("reply")
            return Response(json.dumps({"results": amazon.results}).encode())

    monkeypatch.setattr(widget, "urlopen", urlopen)
    monkeypatch.setattr(widget, "HTTPSConnection", Connection)
    yield amazon
    test_over.set()


def update_sent(amazon):
    [(method, path, body, headers)] = amazon.updates
    assert (method, path) == ("POST", widget.COMMANDS_PATH)
    return json.loads(body), headers


def test_push(config, amazon):
    amazon.results.append({"deviceId": "b", "type": "SUCCESS"})
    delivery = widget.push(config, "user-1", {"collections": []})
    assert delivery is Delivery.EVERYWHERE

    [token_request] = amazon.tokens
    form = parse_qs(token_request.data.decode())
    assert form["scope"] == ["alexa::datastore"]
    body, headers = update_sent(amazon)
    assert headers["Authorization"] == "Bearer token"
    assert body["target"] == {"type": "USER", "id": "user-1"}
    assert body["commands"][0]["content"] == {"collections": []}
    datetime.strptime(body["attemptDeliveryUntil"], "%Y-%m-%dT%H:%M:%SZ")


def test_push_reports_when_no_device_has_the_widget(config, amazon):
    assert not widget.push(config, "user-1", {})


@pytest.mark.parametrize("outcome", ["DEVICE_UNAVAILABLE", "INTERNAL_ERROR"])
def test_push_reports_when_only_some_devices_have_it(config, amazon, outcome):
    amazon.results += [{"type": "SUCCESS"}, {"type": outcome}]
    assert widget.push(config, "user-1", {}) is Delivery.SOMEWHERE


@pytest.mark.parametrize("error", [TimeoutError(), IncompleteRead(b"")])
def test_push_wraps_network_errors(config, amazon, error):
    amazon.error = error
    with pytest.raises(widget.WidgetError):
        widget.push(config, "user-1", {})


def test_push_reports_a_refused_update(config, amazon):
    amazon.status = 403
    with pytest.raises(widget.WidgetError, match="403"):
        widget.push(config, "user-1", {})


@pytest.mark.parametrize(
    ("stuck", "sent"), [("token", 0), ("connect", 0), ("reply", 1)]
)
def test_an_update_is_never_sent_after_its_request_is_over(config, amazon, stuck, sent):
    amazon.stuck = [stuck]
    before = set(threading.enumerate())
    with pytest.raises(widget.WidgetError):
        widget.push(config, "user-1", {}, budget=Budget(0.1))
    assert len(amazon.updates) == sent

    # Lambda lets the work that was left behind carry on during a later request.
    left_behind = set(threading.enumerate()) - before
    assert left_behind
    amazon.carry_on()
    for thread in left_behind:
        thread.join(5)
    assert len(amazon.updates) == sent


def test_push_can_give_up_sooner(config, amazon):
    widget.push(config, "user-1", {}, timedelta(minutes=5))
    until = update_sent(amazon)[0]["attemptDeliveryUntil"]
    assert datetime.fromisoformat(until) <= datetime.now(UTC) + timedelta(minutes=5)
