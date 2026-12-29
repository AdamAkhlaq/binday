import json
import re
import time
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from http.client import HTTPException
from http.cookiejar import CookieJar
from urllib.parse import urlencode, urljoin
from urllib.request import HTTPCookieProcessor, OpenerDirector, Request, build_opener

from .config import Config


class CouncilError(RuntimeError):
    pass


@dataclass(frozen=True, order=True)
class Collection:
    date: date
    council_name: str


def fetch_collections(config: Config, timeout: float = 10) -> list[Collection]:
    opener = build_opener(HTTPCookieProcessor(CookieJar()))
    session = _get_json(opener, config, config.session_url, timeout)
    sid = session.get("auth-session")
    if not sid:
        raise CouncilError("The council did not return a session ID")

    query = urlencode(
        {
            "id": config.api_lookup_id,
            "_": int(time.time() * 1000),
            "sid": sid,
            "lookupContextToken": _get_token(opener, config, sid, timeout),
        }
    )
    body = {"formValues": {"Section 1": {config.uprn_field: {"value": config.uprn}}}}
    response = _get_json(opener, config, f"{config.api_url}?{query}", timeout, body)
    return parse_collections(response, config)


def parse_collections(response: dict, config: Config) -> list[Collection]:
    # The next date can roll over on collection day itself, so the last date is
    # needed too or a bin going out today would disappear.
    columns = (config.collection_date_column, config.last_collection_date_column)
    try:
        if response.get("status") == "error":
            raise CouncilError("The council lookup returned an error")
        transformed = (response.get("integration") or {}).get("transformed") or {}
        collections = {
            Collection(date.fromisoformat(row[column]), row[config.bin_name_column])
            for row in dict(transformed.get("rows_data") or {}).values()
            for column in columns
            if row.get(column)
        }
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise CouncilError("The council's response has changed format") from error
    if not collections:
        raise CouncilError("The council returned no collections for this address")
    return sorted(collections)


def _get_token(opener: OpenerDirector, config: Config, sid: str, timeout: float) -> str:
    """The council refuses a lookup without a token from the form it belongs to.

    The form's page has a ticket in it, which can be swapped for the token.
    """
    # Without this answer, the page asks you to log in instead of showing the form.
    answer = urlencode({"noLoginPrompt": 1}).encode()
    reply = _send(opener, config, config.form_url, timeout, answer)
    page = reply.decode(errors="replace")
    uri = _find_in_page(page, "form_uri")
    ticket = _find_in_page(page, "lookupLoadTicket")
    if not (uri and ticket):
        raise CouncilError("The council's bin collection form did not load")
    query = urlencode(
        {"ctxType": "form", "uri": uri, "lookupLoadTicket": ticket, "sid": sid}
    )
    url = urljoin(config.api_url, "issueContextToken")
    response = _get_json(opener, config, f"{url}?{query}", timeout)
    token = response.get("lookupContextToken")
    if not token:
        raise CouncilError("The council did not return a lookup token")
    return token


def _find_in_page(page: str, name: str) -> str:
    found = re.search(rf'"{name}"\s*:\s*("(?:[^"\\]|\\.)+")', page)
    try:
        return json.loads(found[1]) if found else ""
    except ValueError:
        return ""


def _get_json(
    opener: OpenerDirector,
    config: Config,
    url: str,
    timeout: float,
    body: dict | None = None,
) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }
    try:
        content = json.loads(_send(opener, config, url, timeout, data, headers))
    except ValueError as error:
        raise CouncilError(f"The council lookup failed: {error}") from error
    if not isinstance(content, dict):
        raise CouncilError("The council's response has changed format")
    return content


def _send(
    opener: OpenerDirector,
    config: Config,
    url: str,
    timeout: float,
    data: bytes | None = None,
    headers: Mapping[str, str] | None = None,
) -> bytes:
    try:
        request = Request(
            url,
            data=data,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Referer": config.referer,
                **(headers or {}),
            },
        )
        with opener.open(request, timeout=timeout) as response:
            return response.read()
    except (OSError, HTTPException, ValueError) as error:
        raise CouncilError(f"The council lookup failed: {error}") from error
