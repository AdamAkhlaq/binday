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
# Words that don't say which bin is meant. "s" is what's left of "bin's".
FILLER = {"the", "my", "our", "your", "s", "next", "one", "bin", "bins", "wheelie"}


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
    """The next collection, for the widget and the full-screen view."""
    if day is None:
        return {"collection": {}}
    bins = [_bin(council_name, names) for council_name in day.council_names]
    return {"collection": {**_when(day), "bins": bins}}


def list_data(
    dates: Mapping[str, date | None],
    day: CollectionDay | None,
    names: Mapping[str, str],
) -> dict:
    """Every bin's next date, for the full-screen list, and when the next ones go."""
    return {
        "collection": _when(day) if day else {},
        "bins": bin_list(dates, day, names),
    }


def _when(day: CollectionDay) -> dict:
    return {
        # Days since 1970 lets the device work out "today" and "tomorrow" itself, so
        # they stay right even if an update is missed.
        "day": (day.date - EPOCH).days,
        "weekday": f"{day.date:%A}",
        "date": f"{day.date.day} {day.date:%B}",
    }


def bin_list(
    dates: Mapping[str, date | None],
    day: CollectionDay | None,
    names: Mapping[str, str],
) -> list[dict]:
    """Every bin for the full-screen list, soonest first and unknown dates last."""
    return [
        {
            **_bin(council_name, names),
            "date": f"{due:%a} {due.day} {due:%B}" if due else "Date not known",
            "isNext": day is not None and due == day.date,
        }
        for council_name, due in sorted(
            dates.items(), key=lambda item: (item[1] or date.max, item[0])
        )
    ]


def _bin(council_name: str, names: Mapping[str, str]) -> dict:
    name = names.get(council_name, council_name)
    return {"name": name, "lid": lid_colour(name, council_name)}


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


def bin_speech(
    said: str, dates: Mapping[str, date | None], names: Mapping[str, str], on: date
) -> str:
    """The answer to a question about one bin, given every bin's next date."""
    found = find_bins(said, dates, names)
    if not found:
        known = _join([_spoken(council_name, names) for council_name in dates])
        return f"I don't know that bin. I know about your {known}."
    return " ".join(
        _one_bin_speech(council_name, dates[council_name], names, on)
        for council_name in found
    )


def names_a_bin(said: str) -> bool:
    """Whether a question was about one bin, not just "the bins" or "the next bin"."""
    return bool(_words(said) - FILLER)


def find_bins(
    said: str, council_names: Iterable[str], names: Mapping[str, str]
) -> list[str]:
    """The bins that fit what was said, by the council's names for them.

    Every word has to fit, so asking about a bin you don't have never gets an answer
    about another one. Your own names win over the council's, as with lid colours.
    """
    words = _words(said) - FILLER
    # "Garden waste" should find a "Garden Bin", but "waste" might be all there is.
    wanted = words - {"waste"} or words
    yours = {name: _words(names.get(name, name)) for name in council_names}
    either = {name: known | _words(name) for name, known in yours.items()}
    return [name for name, known in yours.items() if wanted <= known] or [
        name for name, known in either.items() if wanted <= known
    ]


def _words(text: str) -> set[str]:
    words = re.findall(r"\w+", text.lower())
    return {"grey" if word == "gray" else word for word in words}


def _one_bin_speech(
    council_name: str, due: date | None, names: Mapping[str, str], on: date
) -> str:
    if due is None:
        name = _spoken(council_name, names)
        return f"The council hasn't published the next date for your {name} yet."
    return speech(CollectionDay(due, (council_name,)), names, on)


def _bin_names(day: CollectionDay, names: Mapping[str, str]) -> str:
    return _join([_spoken(name, names) for name in day.council_names])


def _spoken(council_name: str, names: Mapping[str, str]) -> str:
    return names.get(council_name, council_name).lower()


def _full_date(day: CollectionDay) -> str:
    return f"{day.date:%A} the {_ordinal(day.date.day)} of {day.date:%B}"


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _ordinal(number: int) -> str:
    if 11 <= number % 100 <= 13:
        return f"{number}th"
    return f"{number}{ORDINAL_SUFFIXES.get(number % 10, 'th')}"
