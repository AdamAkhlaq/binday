import re
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest
from apl import children, evaluate, expressions, visible_text
from conftest import BLUE, GREEN, GREY, RED

from binday import documents
from binday.schedule import (
    DEFAULT_LID,
    LID_COLOURS,
    CollectionDay,
    display_data,
    list_data,
)

ROOT = Path(__file__).parents[1]
MONDAY = date(2026, 12, 28)
DOCUMENTS = {
    "widget": documents.widget(),
    "fullscreen": documents.fullscreen(),
    "list": documents.fullscreen_list(),
}
GRAPHIC_COLOURS = {
    parameter["name"]: parameter["default"]
    for parameter in documents.widget()["graphics"]["bin"]["parameters"]
}


@pytest.fixture(params=DOCUMENTS)
def view(request):
    return request.param


def root(view):
    (component,) = DOCUMENTS[view]["mainTemplate"]["items"]
    return component


def source(view):
    """What each document calls the data it's sent."""
    return "StoredSchedule" if view == "widget" else "schedule"


def context(view, data, on, at=time(12)):
    # An Echo's `localTime` counts from 1970 as if its own time zone were UTC.
    local_time = datetime.combine(on, at, UTC).timestamp() * 1000
    viewport = {"width": 1280, "height": 800}
    return {source(view): data, "localTime": local_time, "viewport": viewport}


def text(view, data, on, at=time(12)):
    return visible_text(root(view), context(view, data, on, at))


def drawn_bins(node, values):
    """The colours each bin on screen is drawn in."""
    values = dict(values)
    for bind in node.get("bind", []):
        values[bind["name"]] = evaluate(bind["value"], values)
    if evaluate(node.get("display", "normal"), values) == "none":
        return []
    if node["type"] == "VectorGraphic":
        return [{name: evaluate(node[name], values) for name in GRAPHIC_COLOURS}]
    return [
        colours for child in children(node, values) for colours in drawn_bins(*child)
    ]


def sent(view, day, config):
    """What the skill sends: only the list gets every bin's own date."""
    if view == "list":
        dates = dict.fromkeys(day.council_names, day.date)
        return list_data(dates, day, config.bin_names)
    return display_data(day, config.bin_names)


@pytest.mark.parametrize("path", documents.build())
def test_built_documents_are_up_to_date(path):
    built = documents.build()[path]
    message = "Run `uv run binday documents`"
    assert (ROOT / path).read_text("utf-8") == built, message


def test_the_skill_sends_each_document_the_fields_it_reads_and_no_more(view, config):
    data = sent(view, CollectionDay(MONDAY, (GREEN,)), config)
    (a_bin,) = data["bins"] if view == "list" else data["collection"]["bins"]
    fields = {
        source(view): data,
        "(?:next|current)": data["collection"],
        r"current\.bins\[\d\]" if view == "widget" else "data": a_bin,
    }
    code = " ".join(expressions(DOCUMENTS[view]))
    for name, value in fields.items():
        assert set(re.findall(rf"\b{name}\.(\w+)", code)) == value.keys()


@pytest.mark.parametrize("at", [time(0), time(23, 59)])
@pytest.mark.parametrize(
    ("days_before", "headline", "detail", "countdown"),
    [
        (0, "Today", "Monday 28 December", "Collection day"),
        (1, "Tomorrow", "Monday 28 December", "Put out tonight"),
        (2, "Monday", "28 December", "In 2 days"),
        (14, "Monday", "28 December", "In 14 days"),
    ],
)
def test_wording(view, config, at, days_before, headline, detail, countdown):
    data = sent(view, CollectionDay(MONDAY, (GREEN, BLUE)), config)
    on = MONDAY - timedelta(days=days_before)
    extra = ["Next collection", *["Mon 28 December"] * 2] if view == "list" else []
    assert sorted(text(view, data, on, at)) == sorted(
        [headline, detail, countdown, "Green Bin", "Blue Bin", *extra]
    )


def test_waits_for_new_dates_once_a_collection_has_passed(view, config):
    data = sent(view, CollectionDay(MONDAY, (GREEN,)), config)
    assert text(view, data, MONDAY + timedelta(days=1))[:2] == [
        "binday",
        "Waiting for new dates from the council",
    ]


def test_the_full_screen_view_only_says_it_is_waiting_when_dates_are_not_known(config):
    data = display_data(None, config.bin_names)
    assert text("fullscreen", data, MONDAY) == [
        "binday",
        "Waiting for new dates from the council",
    ]
    assert drawn_bins(root("fullscreen"), context("fullscreen", data, MONDAY)) == [
        GRAPHIC_COLOURS
    ]


def test_an_unlinked_widget_says_how_to_load_dates():
    assert text("widget", None, MONDAY) == [
        "binday",
        "Say “Alexa, open bin day” to load your dates",
    ]


def test_turns_yellow_only_when_there_is_something_to_do(view, config):
    data = sent(view, CollectionDay(MONDAY, (GREEN,)), config)
    frame = root(view)
    background = (frame if frame["type"] == "Frame" else frame["item"])[
        "backgroundColor"
    ]

    def colour(days_before):
        values = context(view, data, MONDAY - timedelta(days=days_before))
        for bind in frame["bind"]:
            values[bind["name"]] = evaluate(bind["value"], values)
        return evaluate(background, values)

    assert [colour(days) for days in (2, 1, 0, -1)] == [
        documents.CALM,
        documents.ACTION,
        documents.ACTION,
        documents.CALM,
    ]


def test_the_widget_shows_up_to_four_bins_and_the_full_screen_views_all(view, config):
    names = (GREEN, BLUE, RED, GREY, "Food bin")
    data = sent(view, CollectionDay(MONDAY, names), config)
    shown = text(view, data, MONDAY)
    assert {"Green Bin", "Blue Bin", "Red Bin", "Black Bin"} <= set(shown)
    assert ("Food bin" in shown) is (view != "widget")


def test_the_list_shows_each_bin_with_its_own_date(config):
    day = CollectionDay(MONDAY, (GREEN,))
    dates = {GREEN: MONDAY, BLUE: MONDAY + timedelta(days=7), RED: None}
    data = list_data(dates, day, config.bin_names)
    assert text("list", data, MONDAY)[-6:] == [
        *("Green Bin", "Mon 28 December"),
        *("Blue Bin", "Mon 4 January"),
        *("Red Bin", "Date not known"),
    ]


def test_the_list_shows_known_dates_while_waiting_for_the_rest(config):
    data = list_data({GREEN: None, BLUE: MONDAY}, None, config.bin_names)
    assert text("list", data, MONDAY) == [
        *("binday", "Waiting for new dates from the council"),
        *("Blue Bin", "Mon 28 December"),
        *("Green Bin", "Date not known"),
    ]


def test_a_green_bin_is_green_all_over(view, config):
    data = sent(view, CollectionDay(MONDAY, (GREEN,)), config)
    assert drawn_bins(root(view), context(view, data, MONDAY)) == [
        {
            "lid": LID_COLOURS["green"],
            "body": documents.GREEN_BODY,
            "ribs": documents.GREEN_RIBS,
        }
    ]


@pytest.mark.parametrize("name", [*sorted(LID_COLOURS.keys() - {"green"}), "food"])
def test_any_other_bin_only_has_a_coloured_lid(view, config, name):
    data = sent(view, CollectionDay(MONDAY, (f"{name} bin",)), config)
    assert drawn_bins(root(view), context(view, data, MONDAY)) == [
        {
            "lid": LID_COLOURS.get(name, DEFAULT_LID),
            "body": documents.BODY,
            "ribs": documents.RIBS,
        }
    ]


def test_a_widget_with_no_dates_shows_a_plain_bin():
    values = context("widget", None, MONDAY)
    assert drawn_bins(root("widget"), values) == [GRAPHIC_COLOURS]
