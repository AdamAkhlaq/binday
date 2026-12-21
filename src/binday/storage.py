import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import cache

import boto3

from .config import CONFIG_PARAMETER, Config
from .council import Collection

STATE_PARAMETER = "/binday/state"
FRESH_FOR = timedelta(hours=24)


@dataclass(frozen=True)
class State:
    user_id: str | None = None
    fetched_at: datetime | None = None
    collections: tuple[Collection, ...] = ()

    def is_fresh(self, now: datetime) -> bool:
        return self.fetched_at is not None and now - self.fetched_at < FRESH_FOR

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
        response = _client().get_parameter(Name=STATE_PARAMETER)
    except _client().exceptions.ParameterNotFound:
        return State()
    return State.from_json(response["Parameter"]["Value"])


def save_state(state: State) -> None:
    _client().put_parameter(
        Name=STATE_PARAMETER, Value=state.to_json(), Type="String", Overwrite=True
    )
