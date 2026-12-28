"""The council's published calendar, copied into the settings by hand.

It knows nothing about the rest of the app, so the settings can include it.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

WEEKDAY = "CALENDAR_WEEKDAY"
EVERY_WEEK = "CALENDAR_EVERY_WEEK"
ALTERNATE_WEEKS = "CALENDAR_ALTERNATE_WEEKS"
UNTIL = "CALENDAR_UNTIL"
MOVED = "CALENDAR_MOVED"
NEEDED = (WEEKDAY, EVERY_WEEK, ALTERNATE_WEEKS, UNTIL)
SETTINGS = (*NEEDED, MOVED)

WEEKDAYS = (
    *("Monday", "Tuesday", "Wednesday", "Thursday"),
    *("Friday", "Saturday", "Sunday"),
)
WEEK = timedelta(days=7)
# Moves are only ever a few days, so a longer one is a typing mistake.
LONGEST_MOVE = timedelta(days=14)


@dataclass(frozen=True)
class Calendar:
    weekday: int
    every_week: tuple[str, ...]
    # Each bin with one of its usual collection dates, which fixes its weeks.
    alternate_weeks: Mapping[str, date]
    moved: Mapping[date, date]
    until: date

    @classmethod
    def from_mapping(cls, values: Mapping[str, str | None]) -> Calendar | None:
        """Read the settings, or None without any. Raises ValueError if they're wrong."""
        if not any(values.get(key) for key in SETTINGS):
            return None
        # All or nothing, because a calendar without some of its bins would give
        # half an answer.
        if missing := [key for key in NEEDED if not values.get(key)]:
            raise ValueError(f"The council's calendar also needs {', '.join(missing)}")
        calendar = cls(
            weekday=_weekday(values[WEEKDAY] or ""),
            every_week=_bin_names(values[EVERY_WEEK] or ""),
            alternate_weeks=_alternate_weeks(values[ALTERNATE_WEEKS] or ""),
            moved=_moved(values.get(MOVED) or "{}"),
            until=_date(UNTIL, values[UNTIL]),
        )
        calendar._check()
        return calendar

    @property
    def bins(self) -> frozenset[str]:
        return frozenset((*self.every_week, *self.alternate_weeks))

    def between(self, first: date, last: date) -> list[tuple[date, str]]:
        """Every collection from first to last, as dates and the council's names."""
        # A set, because a collection can move onto another with the same bins.
        return sorted(
            {
                (day, name)
                for usual_day, day in self._days(first, last)
                for name in self._bins_for(usual_day)
            }
        )

    def dates_for(self, name: str, first: date, last: date) -> list[tuple[date, date]]:
        """One bin's collections from first to last, each as its usual and real dates.

        They're the same unless the collection moves.
        """
        return [
            (usual_day, day)
            for usual_day, day in self._days(first, last)
            if name in self._bins_for(usual_day)
        ]

    def _days(self, first: date, last: date) -> list[tuple[date, date]]:
        last = min(last, self.until)
        # Collections from just outside these dates can move into them.
        start = first - LONGEST_MOVE
        start += timedelta(days=(self.weekday - start.weekday()) % 7)
        weeks = (last + LONGEST_MOVE - start) // WEEK
        usual_days = [start + WEEK * week for week in range(weeks + 1)]
        return [
            (usual_day, day)
            for usual_day in usual_days
            for day in [self.moved.get(usual_day, usual_day)]
            if first <= day <= last
        ]

    def _bins_for(self, usual_day: date) -> list[str]:
        """A moved collection keeps its usual week's bins, so this isn't given the
        day it moved to."""
        alternate = [
            name
            for name, reference in self.alternate_weeks.items()
            if _same_fortnight_week(usual_day, reference)
        ]
        return [*self.every_week, *alternate]

    def _check(self) -> None:
        for key, days in (
            (ALTERNATE_WEEKS, self.alternate_weeks.values()),
            (MOVED, self.moved),
        ):
            for day in days:
                if day.weekday() != self.weekday:
                    raise ValueError(
                        f"{key} has {day}, which is a {WEEKDAYS[day.weekday()]}, "
                        f"but {WEEKDAY} is {WEEKDAYS[self.weekday]}"
                    )
        if _same_fortnight_week(*self.alternate_weeks.values()):
            raise ValueError(
                f"The two dates in {ALTERNATE_WEEKS} must be in alternate weeks"
            )
        if both := set(self.every_week) & set(self.alternate_weeks):
            raise ValueError(
                f"{', '.join(sorted(both))} can't be in both {EVERY_WEEK} "
                f"and {ALTERNATE_WEEKS}"
            )


def _same_fortnight_week(day: date, other: date) -> bool:
    return (day - other) % (2 * WEEK) == timedelta()


def _weekday(text: str) -> int:
    if text.strip().title() not in WEEKDAYS:
        raise ValueError(f"{WEEKDAY} must be a day of the week, like Monday")
    return WEEKDAYS.index(text.strip().title())


def _bin_names(text: str) -> tuple[str, ...]:
    names = _json(text)
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError(
            f"{EVERY_WEEK} must be a JSON list of the council's bin names, like "
            f"""{EVERY_WEEK}='["Council bin name", "Another bin name"]'"""
        )
    return tuple(names)


def _alternate_weeks(text: str) -> dict[str, date]:
    dates = _json(text)
    if not isinstance(dates, dict) or len(dates) != 2:
        raise ValueError(
            f"{ALTERNATE_WEEKS} must be JSON that gives two bins a date each, like "
            f"""{ALTERNATE_WEEKS}='{{"One bin": "2027-01-04", """
            """"Other bin": "2027-01-11"}'"""
        )
    return {name: _date(ALTERNATE_WEEKS, day) for name, day in dates.items()}


def _moved(text: str) -> dict[date, date]:
    dates = _json(text)
    if not isinstance(dates, dict):
        raise ValueError(
            f"{MOVED} must be JSON that pairs each usual date with its new one, "
            f"""once each, like {MOVED}='{{"2027-12-27": "2027-12-29"}}'"""
        )
    moved = {_date(MOVED, usual): _date(MOVED, new) for usual, new in dates.items()}
    for usual, new in moved.items():
        if abs(new - usual) > LONGEST_MOVE:
            raise ValueError(
                f"{MOVED} moves {usual} to {new}, which is more than two weeks away"
            )
    return moved


def _date(key: str, value: Any) -> date:
    try:
        return date.fromisoformat(value)
    except TypeError, ValueError:
        raise ValueError(
            f"{key} has {value!r}, which isn't a date like 2027-01-04"
        ) from None


def _json(text: str) -> Any:
    try:
        return json.loads(text, object_pairs_hook=_without_repeats)
    except ValueError:
        return None


def _without_repeats(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    # JSON would quietly keep only the last of a repeated date.
    if len(dict(pairs)) < len(pairs):
        raise ValueError("Repeated name")
    return dict(pairs)
