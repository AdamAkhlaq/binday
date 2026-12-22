import json
import subprocess

from binday import cli
from binday.config import REQUIRED


def test_sync_config_never_uses_the_default_aws_profile(monkeypatch):
    calls = []
    monkeypatch.setattr(
        subprocess, "run", lambda command, **options: calls.append((command, options))
    )
    env = dict.fromkeys(REQUIRED, "value") | {"BIN_NAMES": "", "LAMBDA_ARN": "arn"}

    cli.sync_config(env)

    [(command, options)] = calls
    assert command[command.index("--profile") + 1] == "binday"
    assert "UPRN" in json.loads(json.loads(options["input"])["Value"])
    assert not any("value" in argument for argument in command)
