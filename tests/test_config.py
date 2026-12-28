import pytest

from binday.config import REQUIRED, Config, ConfigError

SETTINGS = dict.fromkeys(REQUIRED, "value")


@pytest.mark.parametrize("text", [None, "", "{}"])
def test_bin_names_are_optional(text):
    assert Config.from_mapping(SETTINGS | {"BIN_NAMES": text}).bin_names == {}


def test_reads_bin_names():
    config = Config.from_mapping(SETTINGS | {"BIN_NAMES": '{"Council": "Friendly"}'})
    assert config.bin_names == {"Council": "Friendly"}


@pytest.mark.parametrize(
    "text", ["{oops", "[]", "null", '"text"', '{"Council": 1}', '{"Council": null}']
)
def test_rejects_bin_names_that_are_not_names(text):
    with pytest.raises(ConfigError, match="BIN_NAMES must be JSON"):
        Config.from_mapping(SETTINGS | {"BIN_NAMES": text})
