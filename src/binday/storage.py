import json
from functools import cache, partial

import boto3
from botocore.config import Config as ClientConfig
from botocore.exceptions import BotoCoreError, ClientError

from .config import CONFIG_PARAMETER, Config
from .state import State as State

STATE_PARAMETER = "/binday/state"
TIMEOUT = 1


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
