import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import cache

import boto3

from .config import CONFIG_PARAMETER, Config
from .council import Collection
from .schedule import TIMEZONE

STATE_PARAMETER = "/binday/state"


@dataclass(frozen=True)
class State:
    user_id: str | None = None
    fetched_at: datetime | None = None
    collections: tuple[Collection, ...] = ()

    @property
    def fetched_on(self) -> date | None:
        return self.fetched_at and self.fetched_at.astimezone(TIMEZONE).date()

    def is_fresh(self, on: date) -> bool:
        return self.fetched_on == on

    def is_settled(self, on: date) -> bool:
        """Whether today's lookup worked and gave every bin an upcoming date.

        The council can be slow to publish a bin's next date after a collection.
        """
        bins = {item.council_name for item in self.collections}
        upcoming = {item.council_name for item in self.collections if item.date >= on}
        return self.is_fresh(on) and bins == upcoming

    def is_complete(self, on: date) -> bool:
        """Whether every bin's next date is still known.

        The council gives only each bin's next date, so once one has passed, that
        bin would be missing from the following collection.
        """
        return self.fetched_on is not None and not any(
            self.fetched_on <= item.date < on for item in self.collections
        )

    def with_collections(self, collections: Iterable[Collection]) -> State:
        return State(self.user_id, datetime.now(UTC), tuple(collections))

    def to_json(self) -> str:
        return json.dumps(
            {
                "userId": self.user_id,
                "fetchedAt": self.fetched_at.isoformat() if self.fetched_at else None,
                "collections": [
                    [item.date.isoformat(), item.council_name]
                    for item in self.collections
                ],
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
        )


@cache
def _client():
    return boto3.client("ssm")


def load_config() -> Config:
    response = _client().get_parameter(Name=CONFIG_PARAMETER, WithDecryption=True)
    return Config.from_mapping(json.loads(response["Parameter"]["Value"]))


def load_state() -> State:
    try:
        response = _client().get_parameter(Name=STATE_PARAMETER, WithDecryption=True)
    except _client().exceptions.ParameterNotFound:
        return State()
    return State.from_json(response["Parameter"]["Value"])


def save_state(state: State) -> None:
    _client().put_parameter(
        Name=STATE_PARAMETER,
        Value=state.to_json(),
        Type="SecureString",
        Overwrite=True,
    )
