from datetime import date

import pytest
from conftest import BLUE, GREEN, GREY, RED

from binday.council import Collection
from binday.schedule import display_data, lid_colour, speech, upcoming

MONDAY = date(2026, 12, 28)
NEXT_MONDAY = date(2027, 1, 4)


def test_groups_bins_under_their_own_date():
    days = upcoming(
        [
            Collection(date(2026, 12, 21), GREY),
            Collection(NEXT_MONDAY, BLUE),
            Collection(MONDAY, GREEN),
            Collection(MONDAY, RED),
        ],
        date(2026, 12, 24),
    )
    assert [(day.date, day.council_names) for day in days] == [
        (MONDAY, (GREEN, RED)),
        (NEXT_MONDAY, (BLUE,)),
    ]


def test_keeps_todays_collection():
    assert upcoming([Collection(MONDAY, GREEN)], MONDAY)[0].date == MONDAY


def test_display_data(config):
    days = upcoming([Collection(MONDAY, GREEN)], MONDAY)
    assert display_data(days, config.bin_names) == {
        "collections": [
            {
                "day": 20815,
                "weekday": "Monday",
                "date": "28 December",
                "bins": [{"name": "Green Bin", "lid": "#2E9E4F"}],
            }
        ]
    }


def test_unknown_colour_falls_back_to_grey():
    assert lid_colour("Mystery box") == lid_colour(GREY)


@pytest.mark.parametrize(
    ("on", "expected"),
    [
        (
            date(2026, 12, 24),
            "Your green bin and red bin are being collected on Monday the 28th of December.",
        ),
        (
            date(2026, 12, 27),
            "Your green bin and red bin are being collected tomorrow, "
            "Monday the 28th of December. Put them out tonight.",
        ),
        (
            MONDAY,
            "Your green bin and red bin are being collected today. "
            "After that, your blue bin is being collected on Monday the 4th of January.",
        ),
        (
            date(2027, 1, 3),
            "Your blue bin is being collected tomorrow, Monday the 4th of January. "
            "Put it out tonight.",
        ),
        (
            date(2027, 1, 5),
            "The council hasn't published your next bin collection yet.",
        ),
    ],
)
def test_speech(on, expected, config):
    collections = [
        Collection(MONDAY, GREEN),
        Collection(MONDAY, RED),
        Collection(NEXT_MONDAY, BLUE),
    ]
    assert speech(upcoming(collections, on), config.bin_names, on) == expected
