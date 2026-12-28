import json
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from functools import cache, partial

import boto3
from botocore.config import Config as ClientConfig
from botocore.exceptions import BotoCoreError, ClientError

from .config import CONFIG_PARAMETER, Config
from .council import Collection
from .schedule import TIMEZONE

STATE_PARAMETER = "/binday/state"
# Every bin goes at least once a fortnight, so one that has gone longer than this
# without a new date is suspended, like a garden bin over winter, not just late.
LONGEST_CYCLE = timedelta(days=14)
TIMEOUT = 1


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
        latest = {item.council_name: item.date for item in sorted(self.collections)}
        overdue_since = self.fetched_on - LONGEST_CYCLE
        return not any(
            day is None and latest[name] >= overdue_since
            for name, day in self.next_dates(on).items()
        )

    def next_dates(self, on: date) -> dict[str, date | None]:
        """Each bin's next date by the council's name for it, or None if not known."""
        names = sorted({item.council_name for item in self.collections})
        due = [item for item in self.collections if item.date >= on]
        return {
            name: min((i.date for i in due if i.council_name == name), default=None)
            for name in names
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


@cache
def client():
    # By default a stalled connection is given a minute, longer than the function has.
    config = ClientConfig(
        connect_timeout=TIMEOUT,
        read_timeout=TIMEOUT,
        retries={"mode": "standard", "total_max_attempts": 1},
    )
    return boto3.client("ssm", config=config)


def load_config() -> Config:
    return Config.from_mapping(json.loads(_read(CONFIG_PARAMETER)))


def load_state() -> State:
    try:
        return State.from_json(_read(STATE_PARAMETER))
    except client().exceptions.ParameterNotFound:
        return State()


def _read(name: str) -> str:
    read = partial(client().get_parameter, Name=name, WithDecryption=True)
    try:
        response = read()
    except BotoCoreError, ClientError:
        # It may be a brief fault, or the connection may have closed while Lambda had
        # the function paused.
        response = read()
    return response["Parameter"]["Value"]


def save_state(state: State) -> None:
    client().put_parameter(
        Name=STATE_PARAMETER,
        Value=state.to_json(),
        Type="SecureString",
        Overwrite=True,
    )
