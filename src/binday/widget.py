import json
import logging
import math
import time
from datetime import UTC, datetime, timedelta
from enum import IntEnum
from hashlib import sha256
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import Config

TOKEN_URL = "https://api.amazon.com/auth/o2/token"
COMMANDS_URL = "https://api.eu.amazonalexa.com/v1/datastore/commands"
NAMESPACE = "binday"
KEY = "schedule"
# Shorter than the gap between scheduled updates, so an old update queued for an
# offline Echo can never arrive after a newer one.
RETRY_FOR = timedelta(hours=7)
TIMEOUT = 2
# Plenty for an update to be on its way, even if the reply takes longer.
TIME_TO_SEND = 1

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
    give_up_at: float = math.inf,
) -> Delivery:
    """Send content to the user's widgets. NOWHERE if no device has the widget yet.

    `give_up_at` is a time.monotonic() time. Nothing is sent just before it or later,
    so that an update left behind by its request doesn't undo a newer one.
    """
    if not (config.alexa_client_id and config.alexa_client_secret):
        raise WidgetError("ALEXA_CLIENT_ID and ALEXA_CLIENT_SECRET are not set")
    try:
        token = _access_token(config)
        if time.monotonic() > give_up_at - TIME_TO_SEND:
            raise WidgetError("There was no time left to send the widget update")
        response = _post_json(
            COMMANDS_URL,
            json.dumps(
                _commands(user_id, content, datetime.now(UTC) + retry_for)
            ).encode(),
            {"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
    except (OSError, HTTPException, ValueError, KeyError) as error:
        raise WidgetError(f"The widget update failed: {error}") from error

    outcomes = [result["type"] for result in response.get("results", [])]
    log.info("Widget update results: %s", outcomes)
    return _delivery(outcomes)


def _delivery(outcomes: list[str]) -> Delivery:
    # Amazon keeps trying a device that is unavailable. An invalid one is an Echo
    # without the widget.
    accepted = {"SUCCESS", "DEVICE_UNAVAILABLE"}
    if accepted.isdisjoint(outcomes):
        return Delivery.NOWHERE
    failed = set(outcomes) - accepted - {"INVALID_DEVICE"}
    return Delivery.SOMEWHERE if failed else Delivery.EVERYWHERE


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
    return _post_json(TOKEN_URL, urlencode(form).encode(), headers)["access_token"]


def _post_json(url: str, data: bytes, headers: dict[str, str]) -> dict:
    with urlopen(Request(url, data=data, headers=headers), timeout=TIMEOUT) as response:
        return json.load(response)
