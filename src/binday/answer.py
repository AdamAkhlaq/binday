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
    saved = next_collection(state.collections, on) if state.is_complete(on) else None
    if config.calendar is None:
        return saved
    published = next_collection(calendar_collections(config, on), on)
    if saved:
        if published and published != saved:
            log.warning("Using %s, but the calendar says %s", saved, published)
        return saved
    if published and (names := _disagreements(config.calendar, state)):
        log.warning(
            "Not using the calendar, as its dates differ from the saved ones for: %s",
            ", ".join(names),
        )
        return None
    if published:
        log.info("Using the calendar, which says %s", published)
    return published


def known_dates(config: Config, state: State, on: date) -> dict[str, date | None]:
    """Each bin's next date, or None if it isn't known.

    A bin in the settings counts even if the council gave no dates for it at all. The
    calendar fills the gaps on the same terms as in known_collection, so the two agree.
    """
    saved = {**dict.fromkeys(config.bin_names), **state.next_dates(on)}
    if config.calendar is None or _disagreements(config.calendar, state):
        return saved
    published: dict[str, date] = {}
    for item in calendar_collections(config, on):
        published.setdefault(item.council_name, item.date)
    return {
        name: saved.get(name) or published.get(name) for name in {**saved, **published}
    }


def calendar_collections(config: Config, on: date) -> list[Collection]:
    """What the council's calendar says for the next few weeks, for every bin."""
    if config.calendar is None:
        return []
    return [
        Collection(day, name)
        for day, name in config.calendar.between(on, on + LOOK_AHEAD)
    ]


def _disagreements(calendar: Calendar, state: State) -> list[str]:
    """The bins whose calendar dates don't match the council's last lookup.

    If the calendar was wrong then, its later dates can't be trusted either.
    """
    if not (state.fetched_on and state.collections):
        return []
    saved = state.recent_dates()
    names = set(saved.keys() ^ calendar.bins)
    for name, days in saved.items():
        # The council gives each bin's last and next dates, so there are no others
        # between them, or between either of them and the lookup.
        covered = calendar.between(
            min(state.fetched_on, *days), max(state.fetched_on, *days)
        )
        expected = {day for day, bin_name in covered if bin_name == name}
        unexpected = {day for day in days if day <= calendar.until} - expected
        # A collection on the day of the lookup may not be counted as the last one yet.
        missing = expected - days - {state.fetched_on}
        if unexpected or missing:
            names.add(name)
    return sorted(names)
