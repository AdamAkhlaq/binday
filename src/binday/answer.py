"""Decides what the next collection is. Everything that shows or says it asks here."""

import logging
from datetime import date, timedelta

from .config import Config
from .council import Collection
from .council_calendar import LONGEST_MOVE, Calendar
from .schedule import CollectionDay, next_collection
from .state import State

# Far enough ahead to include every bin's next collection, however it has moved.
LOOK_AHEAD = timedelta(days=42)

log = logging.getLogger(__name__)


def known_collection(config: Config, state: State, on: date) -> CollectionDay | None:
    """The next collection, if every bin in it is known.

    The council's lookup comes first. Its published calendar fills in when the saved
    dates can't give a whole answer.
    """
    published = next_collection(calendar_collections(config, on), on)
    if _calendar_answers(config, state, on):
        log.info("Using the calendar, which says %s", published)
        return published
    saved = next_collection(state.collections, on) if state.is_complete(on) else None
    if config.calendar and published and saved is None:
        log.warning(
            "Not using the calendar, as its dates differ from the saved ones for: %s",
            ", ".join(_disagreements(config.calendar, state)),
        )
    elif published and published != saved:
        log.warning("Using %s, but the calendar says %s", saved, published)
    return saved


def known_dates(config: Config, state: State, on: date) -> dict[str, date | None]:
    """Each bin's next date, or None if it isn't known.

    A bin in the settings counts even if the council gave no dates for it at all.
    """
    saved = {**dict.fromkeys(config.bin_names), **state.next_dates(on)}
    if config.calendar is None or not _calendar_answers(config, state, on):
        return saved
    # A saved date the calendar covers but doesn't give is the usual date of a
    # collection that moved earlier and has already gone.
    until = config.calendar.until
    later = {name: day if day and day > until else None for name, day in saved.items()}
    published: dict[str, date] = {}
    for item in calendar_collections(config, on):
        published.setdefault(item.council_name, item.date)
    return {**later, **published}


def calendar_collections(config: Config, on: date) -> list[Collection]:
    """What the council's calendar says for the next few weeks, for every bin."""
    if config.calendar is None:
        return []
    return [
        Collection(day, name)
        for day, name in config.calendar.between(on, on + LOOK_AHEAD)
    ]


def _calendar_answers(config: Config, state: State, on: date) -> bool:
    """Whether the calendar is needed, still covers this day and can be trusted."""
    if config.calendar is None or not calendar_collections(config, on):
        return False
    saved = state.next_dates(on)
    # Not is_complete, which can mistake a bin for a suspended one if Christmas moves
    # its next collection more than a fortnight after the last.
    needed = any(saved.get(name) is None for name in config.calendar.bins)
    return needed and not _disagreements(config.calendar, state)


def _disagreements(calendar: Calendar, state: State) -> list[str]:
    """The bins whose calendar dates don't match the council's last lookup.

    If the calendar was wrong then, its later dates can't be trusted either.
    """
    if not (state.fetched_on and state.collections):
        return []
    names = state.active_bins() - calendar.bins
    for name in calendar.bins:
        days = {item.date for item in state.collections if item.council_name == name}
        if not days or not _agrees(calendar, name, days, state.fetched_on):
            names.add(name)
    return sorted(names)


def _agrees(calendar: Calendar, name: str, days: set[date], fetched_on: date) -> bool:
    """Whether a bin's saved dates fit the calendar's.

    The council's website may not have moved a collection yet, so either its usual
    date or its new one will do.
    """
    first, last = min(fetched_on, *days), max(fetched_on, *days)
    # A collection can have its usual date in this range and its new one outside it.
    collections = calendar.dates_for(name, first - LONGEST_MOVE, last + LONGEST_MOVE)
    possible = {day for dates in collections for day in dates}
    if any(day <= calendar.until and day not in possible for day in days):
        return False
    # The council gives each bin's last and next dates, so there are no others
    # between them, or between either of them and the lookup. It may take a day to
    # count a collection as the last one.
    accounted_for = days | {fetched_on, fetched_on - timedelta(days=1)}
    return all(
        accounted_for & {usual_day, day}
        for usual_day, day in collections
        if first <= day <= last
    )
