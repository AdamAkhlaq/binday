"""Decides what the next collection is. Everything that shows or says it asks here."""

import logging
from datetime import date, timedelta

from .config import Config
from .council import Collection
from .council_calendar import Calendar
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
    if not _calendar_answers(config, state, on):
        return saved
    published: dict[str, date] = {}
    for item in calendar_collections(config, on):
        published.setdefault(item.council_name, item.date)
    return {**saved, **published}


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
        # The council gives each bin's last and next dates, so there are no others
        # between them, or between either of them and the lookup.
        covered = calendar.between(
            min(state.fetched_on, *days), max(state.fetched_on, *days)
        )
        expected = {day for day, bin_name in covered if bin_name == name}
        unexpected = {day for day in days if day <= calendar.until} - expected
        # The council may take a day to count a collection as the last one.
        just_gone = {state.fetched_on, state.fetched_on - timedelta(days=1)}
        if not days or unexpected or expected - days - just_gone:
            names.add(name)
    return sorted(names)
