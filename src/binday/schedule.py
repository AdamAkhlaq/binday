import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .council import Collection

TIMEZONE = ZoneInfo("Europe/London")
EPOCH = date(1970, 1, 1)
ORDINAL_SUFFIXES = {1: "st", 2: "nd", 3: "rd"}
LID_COLOURS = {
    "green": "#2E9E4F",
    "blue": "#1F78D1",
    "red": "#D8382F",
    "grey": "#8E979D",
    "gray": "#8E979D",
    "black": "#1C2326",
    "brown": "#7A4A2A",
    "purple": "#7B4BB3",
    "pink": "#E0609A",
    "orange": "#E8781E",
    "yellow": "#F2C230",
    "white": "#F4F6F6",
}
DEFAULT_LID = LID_COLOURS["grey"]


@dataclass(frozen=True)
class CollectionDay:
    date: date
    council_names: tuple[str, ...]


def today() -> date:
    return datetime.now(TIMEZONE).date()


def next_collection(
    collections: Iterable[Collection], on: date
) -> CollectionDay | None:
    due = [item for item in collections if item.date >= on]
    if not due:
        return None
    day = min(item.date for item in due)
    names = sorted({item.council_name for item in due if item.date == day})
    return CollectionDay(day, tuple(names))


def lid_colour(name: str, council_name: str) -> str:
    # Your own name for a bin wins, so a "Black Bin" is drawn black even if the
    # council calls its lid grey.
    words = re.findall(r"[a-z]+", f"{name} {council_name}".lower())
    return next(
        (LID_COLOURS[word] for word in words if word in LID_COLOURS), DEFAULT_LID
    )


def display_data(day: CollectionDay | None, names: Mapping[str, str]) -> dict:
    if day is None:
        return {"collection": {}}
    return {
        "collection": {
            # Days since 1970 lets the device work out "today" and "tomorrow"
            # itself, so they stay right even if an update is missed.
            "day": (day.date - EPOCH).days,
            "weekday": f"{day.date:%A}",
            "date": f"{day.date.day} {day.date:%B}",
            "bins": [
                {"name": name, "lid": lid_colour(name, council_name)}
                for council_name in day.council_names
                for name in [names.get(council_name, council_name)]
            ],
        }
    }


def speech(day: CollectionDay | None, names: Mapping[str, str], on: date) -> str:
    if day is None:
        return "The council hasn't published your next bin collection yet."
    one = len(day.council_names) == 1
    text = f"Your {_bin_names(day, names)} {'is' if one else 'are'} being collected"
    if day.date == on:
        return f"{text} today."
    if day.date == on + timedelta(days=1):
        put_out = f"Put {'it' if one else 'them'} out tonight."
        return f"{text} tomorrow, {_full_date(day)}. {put_out}"
    return f"{text} on {_full_date(day)}."


def _bin_names(day: CollectionDay, names: Mapping[str, str]) -> str:
    return _join([names.get(name, name).lower() for name in day.council_names])


def _full_date(day: CollectionDay) -> str:
    return f"{day.date:%A} the {_ordinal(day.date.day)} of {day.date:%B}"


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _ordinal(number: int) -> str:
    if 11 <= number % 100 <= 13:
        return f"{number}th"
    return f"{number}{ORDINAL_SUFFIXES.get(number % 10, 'th')}"
