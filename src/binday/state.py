"""What is remembered between runs. Kept apart from storage.py, which needs boto3, so
that the terminal command can use it."""

import json
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta

from .council import Collection
from .schedule import TIMEZONE

# Every bin goes at least once a fortnight, so one that has gone longer than this
# without a new date is suspended, like a garden bin over winter, not just late.
LONGEST_CYCLE = timedelta(days=14)


@dataclass(frozen=True)
class State:
    user_id: str | None = None
    fetched_at: datetime | None = None
    collections: tuple[Collection, ...] = ()
    # Fingerprint of the last update the widget took, or None if that isn't known.
    shown: str | None = None

    @property
    def fetched_on(self) -> date | None:
        return self.fetched_at and self.fetched_at.astimezone(TIMEZONE).date()

    def is_fresh(self, on: date) -> bool:
        return self.fetched_on == on

    def is_settled(self, on: date) -> bool:
        """Whether today's lookup worked and will still be complete tomorrow.

        On collection day that means asking again until the dates have rolled over,
        so that an outage straight afterwards doesn't matter.
        """
        return self.is_fresh(on) and self.is_complete(on + timedelta(days=1))

    def is_complete(self, on: date) -> bool:
        """Whether every bin's next date is known, leaving out suspended bins.

        A bin whose latest date has passed would be missing from the following
        collection. Whether it's suspended is judged as of the lookup, so a bin
        can't start to look suspended just because the council is down.
        """
        if self.fetched_on is None:
            return False
        dates = self.next_dates(on)
        return all(dates[name] for name in self.active_bins())

    def next_dates(self, on: date) -> dict[str, date | None]:
        """Each bin's next date by the council's name for it, or None if not known."""
        names = sorted({item.council_name for item in self.collections})
        due = [item for item in self.collections if item.date >= on]
        return {
            name: min((i.date for i in due if i.council_name == name), default=None)
            for name in names
        }

    def active_bins(self) -> set[str]:
        """The council's names for every bin that isn't suspended."""
        if self.fetched_on is None:
            return set()
        overdue_since = self.fetched_on - LONGEST_CYCLE
        return {
            item.council_name for item in self.collections if item.date >= overdue_since
        }

    def with_collections(self, collections: Iterable[Collection]) -> State:
        now = datetime.now(UTC)
        on = now.astimezone(TIMEZONE).date()
        # Asking again on collection day mustn't lose the bins going out today, if
        # the council moves a bin's next date on before it updates the last one.
        due_today = {
            item for item in self.collections if self.is_fresh(on) and item.date == on
        }
        return replace(
            self,
            fetched_at=now,
            collections=tuple(sorted(due_today.union(collections))),
            shown=None,
        )

    def with_newer_dates(self, other: State) -> State:
        """This state, but with the other one's dates if they were fetched later."""
        if other.fetched_at is None:
            return self
        if self.fetched_at and self.fetched_at >= other.fetched_at:
            return self
        return replace(self, fetched_at=other.fetched_at, collections=other.collections)

    def to_json(self) -> str:
        return json.dumps(
            {
                "userId": self.user_id,
                "fetchedAt": self.fetched_at.isoformat() if self.fetched_at else None,
                "collections": [
                    [item.date.isoformat(), item.council_name]
                    for item in self.collections
                ],
                "shown": self.shown,
            }
        )

    @classmethod
    def from_json(cls, text: str) -> State:
        data = json.loads(text)
        fetched_at = data["fetchedAt"]
        return cls(
            data["userId"],
            datetime.fromisoformat(fetched_at) if fetched_at else None,
            tuple(
                Collection(date.fromisoformat(day), name)
                for day, name in data["collections"]
            ),
            data.get("shown"),
        )
