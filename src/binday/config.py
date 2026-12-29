import json
from collections.abc import Mapping
from dataclasses import dataclass

from . import council_calendar
from .council_calendar import Calendar

CONFIG_PARAMETER = "/binday/config"
REQUIRED = (
    "UPRN",
    "SESSION_URL",
    "FORM_URL",
    "API_URL",
    "REFERER",
    "API_LOOKUP_ID",
    "UPRN_FIELD",
    "BIN_NAME_COLUMN",
    "COLLECTION_DATE_COLUMN",
    "LAST_COLLECTION_DATE_COLUMN",
)
OPTIONAL = (
    "BIN_NAMES",
    "ALEXA_CLIENT_ID",
    "ALEXA_CLIENT_SECRET",
    *council_calendar.SETTINGS,
)


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    uprn: str
    session_url: str
    form_url: str
    api_url: str
    referer: str
    api_lookup_id: str
    uprn_field: str
    bin_name_column: str
    collection_date_column: str
    last_collection_date_column: str
    bin_names: Mapping[str, str]
    alexa_client_id: str
    alexa_client_secret: str
    calendar: Calendar | None = None

    def __post_init__(self) -> None:
        if self.calendar is None:
            return
        # The council's website may not be there to compare with, so this is the only
        # way to notice a bin that is misspelt or left out.
        if unmatched := self.calendar.bins ^ self.bin_names.keys():
            raise ConfigError(
                "The council's calendar and BIN_NAMES must have the same bins. "
                f"Only one of them has: {', '.join(sorted(unmatched))}"
            )

    @classmethod
    def from_mapping(cls, values: Mapping[str, str | None]) -> Config:
        missing = [key for key in REQUIRED if not values.get(key)]
        if missing:
            raise ConfigError(f"Missing settings: {', '.join(missing)}")
        return cls(
            **{key.lower(): values[key] for key in REQUIRED},
            bin_names=_parse_bin_names(values.get("BIN_NAMES") or "{}"),
            alexa_client_id=values.get("ALEXA_CLIENT_ID") or "",
            alexa_client_secret=values.get("ALEXA_CLIENT_SECRET") or "",
            calendar=_calendar(values),
        )


def _parse_bin_names(text: str) -> dict[str, str]:
    try:
        names = json.loads(text)
    except json.JSONDecodeError:
        names = None
    if not isinstance(names, dict) or not all(
        isinstance(name, str) for name in names.values()
    ):
        raise ConfigError(
            "BIN_NAMES must be JSON that pairs names with names, like "
            """BIN_NAMES='{"Council bin name": "Friendly name"}'"""
        )
    return names


def _calendar(values: Mapping[str, str | None]) -> Calendar | None:
    try:
        return Calendar.from_mapping(values)
    except ValueError as error:
        raise ConfigError(str(error)) from error
