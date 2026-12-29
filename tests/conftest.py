import json

import pytest

from binday.config import Config

GREEN = "Garden bin (Green)"
BLUE = "Recycling bin (Blue)"
RED = "Paper bin (Red)"
GREY = "Rubbish bin (Grey)"
# A made-up calendar, on a different weekday from the made-up council dates.
CALENDAR = {
    "BIN_NAMES": json.dumps({name: name for name in (GREEN, BLUE, RED, GREY)}),
    "CALENDAR_WEEKDAY": "Thursday",
    "CALENDAR_EVERY_WEEK": json.dumps([GREEN, GREY]),
    "CALENDAR_ALTERNATE_WEEKS": json.dumps({BLUE: "2027-03-04", RED: "2027-03-11"}),
    "CALENDAR_UNTIL": "2028-01-20",
    "CALENDAR_MOVED": json.dumps({"2027-12-23": "2027-12-22"}),
}

# What the council's website sends back before the lookup itself, in order.
SESSION = {"auth-session": "session-1"}
FORM_PAGE = r"""<!DOCTYPE html>
<script>FS.FormDefinition = {"form-1": {"data": {
"form_uri":"publish:\/\/bins\/definition.json","lookupLoadTicket":"ticket.1+a\/b="
}}};</script>"""
TOKEN = {"lookupContextToken": "token.1+c/d="}


@pytest.fixture
def config() -> Config:
    return Config(
        uprn="100000000001",
        session_url="https://council.example/session",
        form_url="https://council.example/service/bins",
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
