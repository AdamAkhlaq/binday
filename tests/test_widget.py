import io
import json
from datetime import UTC, datetime, timedelta
from http.client import IncompleteRead
from urllib.parse import parse_qs

import pytest

from binday import widget


@pytest.fixture
def requests(monkeypatch):
    sent = []
    results = [{"deviceId": "a", "type": "INVALID_DEVICE"}]

    def urlopen(request, timeout):
        sent.append(request)
        is_token = request.full_url == widget.TOKEN_URL
        body = {"access_token": "token"} if is_token else {"results": results}
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr(widget, "urlopen", urlopen)
    sent_and_results = (sent, results)
    return sent_and_results


def test_push(config, requests):
    sent, results = requests
    results.append({"deviceId": "b", "type": "SUCCESS"})
    assert widget.push(config, "user-1", {"collections": []})

    token_request, command_request = sent
    form = parse_qs(token_request.data.decode())
    assert form["scope"] == ["alexa::datastore"]
    assert command_request.get_header("Authorization") == "Bearer token"
    body = json.loads(command_request.data)
    assert body["target"] == {"type": "USER", "id": "user-1"}
    assert body["commands"][0]["content"] == {"collections": []}
    datetime.strptime(body["attemptDeliveryUntil"], "%Y-%m-%dT%H:%M:%SZ")


def test_push_reports_when_no_device_has_the_widget(config, requests):
    assert not widget.push(config, "user-1", {})


@pytest.mark.parametrize("error", [TimeoutError(), IncompleteRead(b"")])
def test_push_wraps_network_errors(config, monkeypatch, error):
    def fail(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(widget, "urlopen", fail)
    with pytest.raises(widget.WidgetError):
        widget.push(config, "user-1", {})


def test_push_can_give_up_sooner(config, requests):
    sent, _ = requests
    widget.push(config, "user-1", {}, timedelta(minutes=5))
    until = json.loads(sent[-1].data)["attemptDeliveryUntil"]
    assert datetime.fromisoformat(until) <= datetime.now(UTC) + timedelta(minutes=5)
