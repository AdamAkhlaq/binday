import pytest

from binday.config import Config

GREEN = "Garden bin (Green)"
BLUE = "Recycling bin (Blue)"
RED = "Paper bin (Red)"
GREY = "Rubbish bin (Grey)"


@pytest.fixture
def config() -> Config:
    return Config(
        uprn="100000000001",
        session_url="https://council.example/session",
        api_url="https://council.example/lookup",
        referer="https://council.example/form",
        api_lookup_id="abc123",
        uprn_field="uprn",
        bin_name_column="Bin",
        collection_date_column="Next",
        last_collection_date_column="Last",
        bin_names={
            GREEN: "Green Bin",
            BLUE: "Blue Bin",
            RED: "Red Bin",
            GREY: "Black Bin",
        },
        alexa_client_id="client",
        alexa_client_secret="secret",
    )
