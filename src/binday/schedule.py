import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import groupby
from zoneinfo import ZoneInfo

from .council import Collection

TIMEZONE = ZoneInfo("Europe/London")
EPOCH = date(1970, 1, 1)
MAX_DAYS = 3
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


def upcoming(collections: Iterable[Collection], on: date) -> list[CollectionDay]:
    due = sorted({item for item in collections if item.date >= on})
    return [
        CollectionDay(day, tuple(item.council_name for item in items))
        for day, items in groupby(due, key=lambda item: item.date)
    ][:MAX_DAYS]


def lid_colour(council_name: str) -> str:
    words = re.findall(r"[a-z]+", council_name.lower())
    return next(
        (LID_COLOURS[word] for word in words if word in LID_COLOURS), DEFAULT_LID
    )


def display_data(days: Iterable[CollectionDay], names: Mapping[str, str]) -> dict:
    return {
        "collections": [
            {
                # Days since 1970 lets the device work out "today" and "tomorrow"
                # itself, so they stay right even if an update is missed.
                "day": (day.date - EPOCH).days,
                "weekday": f"{day.date:%A}",
                "date": f"{day.date.day} {day.date:%B}",
                "bins": [
                    {"name": names.get(name, name), "lid": lid_colour(name)}
                    for name in day.council_names
                ],
            }
            for day in days
        ]
    }


def speech(days: list[CollectionDay], names: Mapping[str, str], on: date) -> str:
    if not days:
        return "The council hasn't published your next bin collection yet."
    first, *later = days
    text = _sentence(first, names, on)
    if first.date == on + timedelta(days=1):
        return f"{text} Put {'it' if len(first.council_names) == 1 else 'them'} out tonight."
    if first.date == on and later:
        return f"{text} After that, {_lower_first(_sentence(later[0], names, on))}"
    return text


def _sentence(day: CollectionDay, names: Mapping[str, str], on: date) -> str:
    bins = _join([names.get(name, name).lower() for name in day.council_names])
    verb = "is" if len(day.council_names) == 1 else "are"
    full_date = f"{day.date:%A} the {_ordinal(day.date.day)} of {day.date:%B}"
    if day.date == on:
        when = "today"
    elif day.date == on + timedelta(days=1):
        when = f"tomorrow, {full_date}"
    else:
        when = f"on {full_date}"
    return f"Your {bins} {verb} being collected {when}."


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _lower_first(text: str) -> str:
    return text[0].lower() + text[1:]


def _ordinal(number: int) -> str:
    if 11 <= number % 100 <= 13:
        return f"{number}th"
    return f"{number}{ORDINAL_SUFFIXES.get(number % 10, 'th')}"
