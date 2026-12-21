from datetime import date, timedelta

import pytest
from conftest import BLUE, GREEN, GREY, RED

from binday.council import Collection
from binday.schedule import (
    LID_COLOURS,
    CollectionDay,
    display_data,
    lid_colour,
    next_collection,
    speech,
)

MONDAY = date(2026, 12, 28)
NEXT_MONDAY = date(2027, 1, 4)


def test_shows_only_the_next_collection():
    collections = [
        Collection(date(2026, 12, 21), GREY),
        Collection(NEXT_MONDAY, BLUE),
        Collection(MONDAY, RED),
        Collection(MONDAY, GREEN),
    ]
    day = next_collection(collections, date(2026, 12, 24))
    assert day == CollectionDay(MONDAY, (GREEN, RED))


def test_bin_day_stays_until_midnight():
    # On the day itself the council may already have moved a bin on to next week.
    collections = [
        Collection(MONDAY, GREEN),
        Collection(MONDAY, RED),
        Collection(NEXT_MONDAY, GREEN),
        Collection(NEXT_MONDAY, BLUE),
    ]
    assert next_collection(collections, MONDAY) == CollectionDay(MONDAY, (GREEN, RED))
    assert next_collection(collections, MONDAY + timedelta(days=1)) == CollectionDay(
        NEXT_MONDAY, (GREEN, BLUE)
    )


def test_display_data(config):
    day = CollectionDay(MONDAY, (GREEN,))
    assert display_data(day, config.bin_names) == {
        "collection": {
            "day": 20815,
            "weekday": "Monday",
            "date": "28 December",
            "bins": [{"name": "Green Bin", "lid": "#2E9E4F"}],
        }
    }
    assert display_data(None, config.bin_names) == {"collection": {}}


@pytest.mark.parametrize(
    ("name", "council_name", "colour"),
    [
        ("Black Bin", GREY, "black"),
        ("Garden waste", GREEN, "green"),
        ("Mystery box", "Mystery box", "grey"),
    ],
)
def test_lid_colour(name, council_name, colour):
    assert lid_colour(name, council_name) == LID_COLOURS[colour]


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
            "Your green bin and red bin are being collected today.",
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
    assert speech(next_collection(collections, on), config.bin_names, on) == expected
