import json
import time
from dataclasses import dataclass
from datetime import date
from http.client import HTTPException
from http.cookiejar import CookieJar
from urllib.parse import urlencode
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
        {"id": config.api_lookup_id, "_": int(time.time() * 1000), "sid": sid}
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


def _get_json(
    opener: OpenerDirector,
    config: Config,
    url: str,
    timeout: float,
    body: dict | None = None,
) -> dict:
    try:
        request = Request(
            url,
            data=json.dumps(body).encode() if body is not None else None,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0",
                "X-Requested-With": "XMLHttpRequest",
                "Referer": config.referer,
            },
        )
        with opener.open(request, timeout=timeout) as response:
            content = json.load(response)
    except (OSError, HTTPException, ValueError) as error:
        raise CouncilError(f"The council lookup failed: {error}") from error
    if not isinstance(content, dict):
        raise CouncilError("The council's response has changed format")
    return content
