from datetime import date, timedelta

import pytest
from conftest import BLUE, GREEN, GREY, RED

from binday.council import Collection
from binday.schedule import (
    LID_COLOURS,
    CollectionDay,
    bin_list,
    bin_speech,
    display_data,
    find_bins,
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


@pytest.mark.parametrize(
    ("said", "found"),
    [
        ("red", [RED]),
        ("the red bin", [RED]),
        ("Red bin's", [RED]),
        # Your own name for a bin wins over the council's, which calls this one grey.
        ("black", [GREY]),
        ("grey", [GREY]),
        ("gray", [GREY]),
        ("recycling", [BLUE]),
        ("blue recycling", [BLUE]),
        ("garden waste", [GREEN]),
        ("purple", []),
        ("purple recycling", []),
        ("waste", []),
    ],
)
def test_finds_the_bin_that_was_asked_about(said, found, config):
    assert find_bins(said, (GREEN, BLUE, RED, GREY), config.bin_names) == found


def test_your_own_bin_names_win_over_the_councils():
    names = {"Refuse (Grey)": "Black Bin", "Paper (White)": "Grey Bin"}
    assert find_bins("grey", names, names) == ["Paper (White)"]


def test_bins_without_your_own_name_go_by_the_councils():
    assert find_bins("food waste", ["Food waste caddy"], {}) == ["Food waste caddy"]


def test_a_bin_can_be_called_just_waste():
    assert find_bins("waste bin", ["Waste", "Recycling"], {}) == ["Waste"]


@pytest.mark.parametrize(
    ("on", "expected"),
    [
        (
            date(2026, 12, 24),
            "Your red bin is being collected on Monday the 28th of December.",
        ),
        (
            date(2026, 12, 27),
            "Your red bin is being collected tomorrow, Monday the 28th of December. "
            "Put it out tonight.",
        ),
        (MONDAY, "Your red bin is being collected today."),
    ],
)
def test_bin_speech(on, expected, config):
    dates = {GREEN: NEXT_MONDAY, RED: MONDAY}
    assert bin_speech("red", dates, config.bin_names, on) == expected


def test_answers_about_every_bin_that_fits():
    dates = {"Recycling (paper)": MONDAY, "Recycling (glass)": None}
    assert bin_speech("recycling", dates, {}, MONDAY) == (
        "Your recycling (paper) is being collected today. "
        "The council hasn't published the next date for your recycling (glass) yet."
    )


def test_lists_every_bin_soonest_first_with_unknown_dates_last(config):
    dates = {GREEN: None, BLUE: NEXT_MONDAY, RED: MONDAY}
    day = CollectionDay(MONDAY, (RED,))
    assert bin_list(dates, day, config.bin_names) == [
        {
            "name": "Red Bin",
            "lid": LID_COLOURS["red"],
            "date": "Mon 28 December",
            "isNext": True,
        },
        {
            "name": "Blue Bin",
            "lid": LID_COLOURS["blue"],
            "date": "Mon 4 January",
            "isNext": False,
        },
        {
            "name": "Green Bin",
            "lid": LID_COLOURS["green"],
            "date": "Date not known",
            "isNext": False,
        },
    ]


def test_marks_no_bin_as_next_when_the_next_collection_is_not_known(config):
    listed = bin_list({GREEN: None, RED: MONDAY}, None, config.bin_names)
    assert not any(item["isNext"] for item in listed)
