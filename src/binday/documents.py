"""The one source for the widget's and the full-screen views' APL documents.

Alexa needs each document whole, so anything they share is written once here and
`uv run binday documents` builds every file.
"""

import json
from pathlib import Path

from .schedule import DEFAULT_LID, LID_COLOURS
from .widget import KEY, NAMESPACE

FULLSCREEN = Path("src/binday/fullscreen.json")
FULLSCREEN_LIST = Path("src/binday/fullscreen_list.json")
WIDGET = Path("skill-package/dataStorePackages/binday/documents/document.json")

CALM = "#DCE6E8"
ACTION = "#FFD21F"
PANEL = "#FFFFFF99"
BODY = "#465259"
RIBS = "#5B6971"
# A green bin is green all over. Its body is darker than its lid so both still show.
GREEN_BODY = "#1F7A3A"
GREEN_RIBS = "#3B9A58"
MAX_BINS = 4
BINS_PER_ROW = 4
# The widest a bin can be full screen and still leave room for a name on two lines.
MAX_SLOT = 320

BACKGROUND = f"${{act ? '{ACTION}' : '{CALM}'}}"
HEADLINE = (
    "${wait == 0 ? 'Today' : (wait == 1 ? 'Tomorrow' : "
    "(current ? current.weekday : 'binday'))}"
)
COUNTDOWN = (
    "${wait == 0 ? 'Collection day' : (wait == 1 ? 'Put out tonight' : "
    "(wait > 1 ? 'In ' + wait + ' days' : ''))}"
)
WAITING = "'Waiting for new dates from the council'"
NOT_LINKED = "'Say “Alexa, open bin day” to load your dates'"


def build() -> dict[Path, str]:
    return {
        path: json.dumps(document, indent=2, ensure_ascii=False) + "\n"
        for path, document in (
            (FULLSCREEN, fullscreen()),
            (FULLSCREEN_LIST, fullscreen_list()),
            (WIDGET, widget()),
        )
    }


def write(_env: object = None) -> None:
    for path, text in build().items():
        path.write_text(text, "utf-8")
        print(f"Built {path}")


def widget() -> dict:
    source = "StoredSchedule"
    return {
        **_header(),
        "extensions": [{"name": "DataStore", "uri": "alexaext:datastore:10"}],
        "settings": {
            "DataStore": {
                "dataBindings": [
                    {
                        "namespace": NAMESPACE,
                        "key": KEY,
                        "dataBindingName": source,
                        "dataType": "OBJECT",
                    }
                ]
            }
        },
        **_shared_assets(),
        "mainTemplate": {
            "parameters": ["payload"],
            "items": [
                {
                    "type": "TouchWrapper",
                    "width": "100vw",
                    "height": "100vh",
                    "bind": [
                        *_bindings(source, 328, 552),
                        _number(
                            "count",
                            "${current ? Math.min(current.bins.length, "
                            f"{MAX_BINS}) : 1}}",
                        ),
                    ],
                    "accessibilityLabel": (
                        "${current ? 'Next bin collection, ' + current.weekday "
                        "+ ' ' + current.date : 'binday'}"
                    ),
                    "onPress": [
                        {
                            "type": "SendEvent",
                            "arguments": ["openSchedule"],
                            "flags": {"interactionMode": "STANDARD"},
                        }
                    ],
                    "item": {
                        "type": "Frame",
                        "width": "100%",
                        "height": "100%",
                        "backgroundColor": BACKGROUND,
                        "item": _widget_layout(),
                    },
                }
            ],
        },
    }


def _widget_layout() -> dict:
    return {
        "type": "Container",
        "width": "100%",
        "height": "100%",
        "justifyContent": "spaceBetween",
        "paddingLeft": "${24 * s}",
        "paddingRight": "${24 * s}",
        "paddingTop": "${28 * s}",
        "paddingBottom": "${28 * s}",
        "items": [
            {
                "type": "Container",
                "items": [
                    {
                        "type": "Text",
                        "text": HEADLINE,
                        "color": "@ink",
                        "fontFamily": "amazon-ember-display",
                        "fontSize": "${50 * s}",
                        "fontWeight": "700",
                        "lineHeight": 1.05,
                        "maxLines": 1,
                    },
                    {
                        "type": "Text",
                        "text": _detail(f"(next ? {WAITING} : {NOT_LINKED})"),
                        "color": "@inkSoft",
                        "fontSize": "${26 * s}",
                        "fontWeight": "500",
                        "lineHeight": 1.2,
                        "paddingTop": "${4 * s}",
                        "maxLines": 3,
                    },
                ],
            },
            {
                "type": "Container",
                "direction": "row",
                "wrap": "wrap",
                "justifyContent": "center",
                "alignItems": "start",
                "width": "100%",
                "bind": [
                    _number(
                        "slot",
                        "${count == 1 ? 150 * s : (count == 3 ? 93.3 * s : "
                        "(count == 2 ? 138 * s : 112 * s))}",
                    ),
                    _number("gap", "${(count == 3 ? 3 : 8) * s}"),
                ],
                "items": _slots(gap="gap", font_size="(count == 3 ? 18 : 20) * s"),
            },
            {
                "type": "Text",
                "text": COUNTDOWN,
                "color": "@ink",
                "fontSize": "${28 * s}",
                "fontWeight": "700",
                "textAlign": "center",
                "maxLines": 1,
            },
        ],
    }


def fullscreen() -> dict:
    """The next collection and nothing else, like a large widget."""
    return _fullscreen(
        _fullscreen_headline(128, countdown_top=43), _next_bins(), _plain_bin()
    )


def fullscreen_list() -> dict:
    """Every bin with its own next date, for a question about one bin.

    The headline is still the next collection, which may not be the bin that was asked
    about, so it says what it is.
    """
    return _fullscreen(
        _fullscreen_headline(88, countdown_top=58, label="Next collection"),
        _bin_list(),
    )


def _fullscreen(*items: dict) -> dict:
    return {
        **_header(),
        "settings": {"idleTimeout": 60000},
        **_shared_assets(),
        "mainTemplate": {
            "parameters": ["schedule"],
            "items": [
                {
                    "type": "Frame",
                    "width": "100vw",
                    "height": "100vh",
                    "bind": _bindings("schedule", 1280, 800),
                    "backgroundColor": BACKGROUND,
                    "item": {
                        "type": "Container",
                        "width": "100%",
                        "height": "100%",
                        "justifyContent": "spaceBetween",
                        "paddingLeft": "${56 * s}",
                        "paddingRight": "${56 * s}",
                        "paddingTop": "${48 * s}",
                        "paddingBottom": "${48 * s}",
                        "items": list(items),
                    },
                }
            ],
        },
    }


def _fullscreen_headline(font_size: int, countdown_top: int, label: str = "") -> dict:
    above = [_label(label)] if label else []
    return {
        "type": "Container",
        "direction": "row",
        "justifyContent": "spaceBetween",
        "alignItems": "start",
        "width": "100%",
        "paddingLeft": "${16 * s}",
        "paddingRight": "${16 * s}",
        "items": [
            {
                "type": "Container",
                "shrink": 1,
                "items": [
                    *above,
                    {
                        "type": "Text",
                        "text": HEADLINE,
                        "color": "@ink",
                        "fontFamily": "amazon-ember-display",
                        "fontSize": f"${{{font_size} * s}}",
                        "fontWeight": "700",
                        "lineHeight": 1.15,
                        "maxLines": 1,
                    },
                    {
                        "type": "Text",
                        "text": _detail(WAITING),
                        "color": "@inkSoft",
                        "fontSize": "${48 * s}",
                        "fontWeight": "500",
                        "lineHeight": 1.2,
                        "paddingTop": "${8 * s}",
                    },
                ],
            },
            {
                "type": "Text",
                "text": COUNTDOWN,
                "color": "@ink",
                "fontSize": "${48 * s}",
                "fontWeight": "700",
                "paddingTop": f"${{{countdown_top} * s}}",
            },
        ],
    }


def _label(text: str) -> dict:
    return {
        "type": "Text",
        "display": "${current ? 'normal' : 'none'}",
        "text": text,
        "color": "@inkSoft",
        "fontSize": "${32 * s}",
        "fontWeight": "700",
        "lineHeight": 1.2,
    }


def _next_bins() -> dict:
    """The bins going out next, however many there are.

    The full-screen views are drawn once from the data sent with them, so they can use
    a `data` array where the widget can't.
    """
    return {
        "type": "Container",
        "direction": "row",
        "justifyContent": "center",
        "alignItems": "start",
        "width": "100%",
        "display": "${current ? 'normal' : 'none'}",
        "bind": [
            _number("count", "${current ? current.bins.length : 1}"),
            _number("slot", f"${{Math.min({MAX_SLOT}, 1168 / count) * s}}"),
        ],
        "data": "${current.bins}",
        "item": _slot(
            "data",
            "normal",
            gap="(count > 3 ? 12 : 20) * s",
            font_size="(count > 3 ? 30 : 34) * s",
        ),
    }


def _plain_bin() -> dict:
    """Stands in for the bins when the next collection isn't known, as on the widget."""
    return {
        "type": "VectorGraphic",
        "source": "bin",
        "display": "${current ? 'none' : 'normal'}",
        "width": "100%",
        "height": "${392 * s}",
        "scale": "best-fit",
        "lid": DEFAULT_LID,
        "body": BODY,
        "ribs": RIBS,
    }


def _bin_list() -> dict:
    """Every bin and its own next date, with the ones going out next on a panel."""
    return {
        "type": "Container",
        "direction": "row",
        "wrap": "wrap",
        "justifyContent": "center",
        "width": "100%",
        "bind": [
            _number("rows", f"${{Math.ceil(schedule.bins.length / {BINS_PER_ROW})}}"),
            # What is left of each row's share of the height below the headline,
            # after its text and spacing.
            _number("binHeight", "${(rows == 1 ? 270 : 490 / rows - 107) * s}"),
        ],
        "data": "${schedule.bins}",
        "item": {
            "type": "Container",
            "width": f"${{{1168 // BINS_PER_ROW} * s}}",
            "paddingLeft": "${8 * s}",
            "paddingRight": "${8 * s}",
            "paddingTop": "${8 * s}",
            "paddingBottom": "${8 * s}",
            "item": {
                "type": "Frame",
                "width": "100%",
                "grow": 1,
                "backgroundColor": f"${{data.isNext ? '{PANEL}' : 'transparent'}}",
                "borderRadius": "${24 * s}",
                "item": _listed_bin(),
            },
        },
    }


def _listed_bin() -> dict:
    return {
        "type": "Container",
        "width": "100%",
        "alignItems": "center",
        "paddingLeft": "${8 * s}",
        "paddingRight": "${8 * s}",
        "paddingTop": "${(rows == 1 ? 20 : 10) * s}",
        "paddingBottom": "${(rows == 1 ? 20 : 10) * s}",
        "items": [
            {
                "type": "VectorGraphic",
                "source": "bin",
                "width": "100%",
                "height": "${binHeight}",
                "scale": "best-fit",
                **bin_colours("data.lid"),
            },
            {
                "type": "Text",
                "text": "${data.name}",
                "color": "@ink",
                "fontSize": "${(rows == 1 ? 34 : 26) * s}",
                "fontWeight": "700",
                "lineHeight": 1.15,
                "textAlign": "center",
                "maxLines": "${rows == 1 ? 2 : 1}",
                "paddingTop": "${8 * s}",
                "width": "100%",
            },
            {
                "type": "Text",
                "text": "${data.date}",
                "color": "@inkSoft",
                "fontSize": "${(rows == 1 ? 30 : 24) * s}",
                "fontWeight": "500",
                "lineHeight": 1.2,
                "textAlign": "center",
                "maxLines": 1,
                "paddingTop": "${4 * s}",
                "width": "100%",
            },
        ],
    }


def _header() -> dict:
    return {"type": "APL", "version": "2024.3", "theme": "light"}


def _shared_assets() -> dict:
    return {
        "resources": [
            {
                "colors": {
                    "calm": CALM,
                    "action": ACTION,
                    "ink": "#12242B",
                    "inkSoft": "#40555D",
                }
            }
        ],
        "graphics": {"bin": _bin_graphic()},
    }


def bin_colours(lid: str) -> dict[str, str]:
    """The bin graphic's colours, given the expression that reads the lid's colour."""
    green = f"{lid} == '{LID_COLOURS['green']}'"
    return {
        "lid": f"${{{lid} ? {lid} : '{DEFAULT_LID}'}}",
        "body": f"${{{green} ? '{GREEN_BODY}' : '{BODY}'}}",
        "ribs": f"${{{green} ? '{GREEN_RIBS}' : '{RIBS}'}}",
    }


def _bin_graphic() -> dict:
    return {
        "type": "AVG",
        "version": "1.2",
        "width": 100,
        "height": 140,
        "viewportWidth": 100,
        "viewportHeight": 140,
        "parameters": [
            {"name": "lid", "type": "color", "default": DEFAULT_LID},
            {"name": "body", "type": "color", "default": BODY},
            {"name": "ribs", "type": "color", "default": RIBS},
        ],
        "items": [
            {
                "type": "path",
                "fill": "#12181B",
                "pathData": "M20,131 a9,9 0 1,0 18,0 a9,9 0 1,0 -18,0 Z "
                "M62,131 a9,9 0 1,0 18,0 a9,9 0 1,0 -18,0 Z",
            },
            {
                "type": "path",
                "fill": "${body}",
                "pathData": "M15,36 L85,36 L78,126 Q77.5,132 72,132 "
                "L28,132 Q22.5,132 22,126 Z",
            },
            {
                "type": "path",
                "stroke": "${ribs}",
                "strokeWidth": 4,
                "strokeLineCap": "round",
                "pathData": "M36,54 L39,114 M50,54 L50,114 M64,54 L61,114",
            },
            {
                "type": "path",
                "fill": "${lid}",
                "pathData": "M7,29 Q7,19 17,17.5 L78,8.5 Q93,7 93,20 "
                "L93,34 Q93,40 87,40 L13,40 Q7,40 7,34 Z",
            },
        ],
    }


def _bindings(source: str, width: int, height: int) -> list[dict]:
    scale = f"Math.min(viewport.width / {width}, viewport.height / {height})"
    return [
        _number("s", f"${{{scale}}}"),
        _number("today", "${Math.floor(localTime / 86400000)}"),
        {"name": "next", "type": "any", "value": f"${{{source}.collection}}"},
        {
            "name": "current",
            "type": "any",
            "value": "${next.day >= today ? next : null}",
        },
        _number("wait", "${current ? current.day - today : -1}"),
        {"name": "act", "type": "boolean", "value": "${wait == 0 || wait == 1}"},
    ]


def _number(name: str, value: str) -> dict:
    return {"name": name, "type": "number", "value": value}


def _detail(no_dates: str) -> str:
    """The line under the headline. It repeats the weekday if the headline doesn't."""
    dates = "(act ? current.weekday + ' ' + current.date : current.date)"
    return f"${{current ? {dates} : {no_dates}}}"


def _slots(gap: str, font_size: str) -> list[dict]:
    # Fixed slots rather than APL's `data` array, which might not follow the
    # widget's live data when the number of bins changes.
    return [
        _slot(
            f"current.bins[{index}]",
            f"${{count > {index} ? 'normal' : 'none'}}",
            gap,
            font_size,
        )
        for index in range(MAX_BINS)
    ]


def _slot(item: str, display: str, gap: str, font_size: str) -> dict:
    return {
        "type": "Container",
        "alignItems": "center",
        "display": display,
        "width": "${slot}",
        "paddingLeft": f"${{{gap}}}",
        "paddingRight": f"${{{gap}}}",
        "items": [
            {
                "type": "VectorGraphic",
                "source": "bin",
                "width": "100%",
                "height": f"${{(slot - 2 * {gap}) * 1.4}}",
                "scale": "best-fit",
                "align": "bottom",
                **bin_colours(f"{item}.lid"),
            },
            {
                "type": "Text",
                "text": f"${{{item}.name}}",
                "color": "@ink",
                "fontSize": f"${{{font_size}}}",
                "fontWeight": "700",
                "textAlign": "center",
                "maxLines": 2,
                "paddingTop": "${8 * s}",
                "width": "100%",
            },
        ],
    }
