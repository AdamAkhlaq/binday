import json
from functools import cache

import boto3

from .config import CONFIG_PARAMETER, Config
from .state import State as State

STATE_PARAMETER = "/binday/state"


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
