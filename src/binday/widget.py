import json
import logging
from datetime import UTC, datetime, timedelta
from enum import IntEnum
from functools import partial
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .budget import Budget
from .config import Config

TOKEN_URL = "https://api.amazon.com/auth/o2/token"
COMMANDS_HOST = "api.eu.amazonalexa.com"
COMMANDS_PATH = "/v1/datastore/commands"
NAMESPACE = "binday"
KEY = "schedule"
# Shorter than the gap between scheduled updates, so an old update queued for an
# offline Echo can never arrive after a newer one.
RETRY_FOR = timedelta(hours=7)
TIMEOUT = 2

log = logging.getLogger(__name__)


class WidgetError(RuntimeError):
    pass


class Delivery(IntEnum):
    NOWHERE = 0
    SOMEWHERE = 1
    EVERYWHERE = 2


def push(
    config: Config,
    user_id: str,
    content: dict,
    retry_for: timedelta = RETRY_FOR,
    budget: Budget | None = None,
) -> Delivery:
    """Send content to the user's widgets. NOWHERE if no device has the widget yet."""
    if not (config.alexa_client_id and config.alexa_client_secret):
        raise WidgetError("ALEXA_CLIENT_ID and ALEXA_CLIENT_SECRET are not set")
    commands = _commands(user_id, content, datetime.now(UTC) + retry_for)
    try:
        response = _send(config, commands, budget or Budget())
    except (OSError, HTTPException, ValueError, KeyError) as error:
        raise WidgetError(f"The widget update failed: {error}") from error

    outcomes = [result["type"] for result in response.get("results", [])]
    log.info("Widget update results: %s", outcomes)
    return _delivery(outcomes)


def _send(config: Config, commands: dict, budget: Budget) -> dict:
    # Sending is a step of its own, so that an update is either sent before Alexa's
    # reply or not at all. Sent later, it could replace a newer one.
    token = budget.wait_for(partial(_access_token, config))
    connection = HTTPSConnection(COMMANDS_HOST, timeout=TIMEOUT)
    budget.wait_for(connection.connect)
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}
    body = json.dumps(commands).encode()
    budget.finish(
        partial(connection.request, "POST", COMMANDS_PATH, body, headers), needs=0
    )
    return budget.wait_for(partial(_read_reply, connection))


def _read_reply(connection: HTTPSConnection) -> dict:
    with connection.getresponse() as response:
        if response.status >= 300:
            raise HTTPException(f"HTTP {response.status} {response.reason}")
        return json.load(response)


def _delivery(outcomes: list[str]) -> Delivery:
    # Amazon keeps trying a device that is unavailable, but only until `retry_for` is
    # up. An invalid one is an Echo without the widget.
    if {"SUCCESS", "DEVICE_UNAVAILABLE"}.isdisjoint(outcomes):
        return Delivery.NOWHERE
    if set(outcomes) <= {"SUCCESS", "INVALID_DEVICE"}:
        return Delivery.EVERYWHERE
    return Delivery.SOMEWHERE


def fingerprint(user_id: str, content: dict) -> str:
    """Identifies an update, to tell whether the widget already has it."""
    return sha256(json.dumps([user_id, content], sort_keys=True).encode()).hexdigest()


def _commands(user_id: str, content: dict, retry_until: datetime) -> dict:
    return {
        "commands": [
            {
                "type": "PUT_OBJECT",
                "namespace": NAMESPACE,
                "key": KEY,
                "content": content,
            }
        ],
        "target": {"type": "USER", "id": user_id},
        "attemptDeliveryUntil": f"{retry_until:%Y-%m-%dT%H:%M:%SZ}",
    }


def _access_token(config: Config) -> str:
    form = {
        "grant_type": "client_credentials",
        "client_id": config.alexa_client_id,
        "client_secret": config.alexa_client_secret,
        "scope": "alexa::datastore",
    }
    headers = {"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"}
    request = Request(TOKEN_URL, data=urlencode(form).encode(), headers=headers)
    with urlopen(request, timeout=TIMEOUT) as response:
        return json.load(response)["access_token"]
