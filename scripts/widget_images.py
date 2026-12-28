"""Draws the widget's icon and preview for the Widget Gallery, and the README's picture.

They all come from the widget design, so run this again whenever that changes:

    uv run --with playwright==1.63.0 --with font-source-sans-pro==0.0.1 \
        python scripts/widget_images.py

It needs Chromium, which `uvx playwright@1.63.0 install chromium` downloads.
"""

import base64
import sys
from datetime import date
from html import escape
from pathlib import Path

from font_source_sans_pro import SourceSansProBold, SourceSansProSemibold
from playwright.sync_api import sync_playwright

from binday import documents
from binday.schedule import EPOCH, LID_COLOURS, CollectionDay, display_data

ROOT = Path(__file__).parents[1]
# The tests already work out what an APL document says.
sys.path.append(str(ROOT / "tests"))
from apl import children, evaluate  # noqa: E402

IMAGES = ROOT / "docs/widget-gallery"
README_IMAGE = ROOT / "docs/widget.png"
# The sizes Amazon asks for, in pixels.
ICON_SIZE = (450, 450)
PREVIEW_SIZE = (328, 552)

SAMPLE = CollectionDay(date(2027, 1, 11), ("Green Bin", "Red Bin", "Black Bin"))
DAY_BEFORE = date(2027, 1, 10)

# Each collection in the README's picture, and the day the widget is showing it.
README_CARDS = (
    (
        CollectionDay(date(2027, 1, 4), ("Green Bin", "Blue Bin", "Black Bin")),
        date(2026, 12, 31),
    ),
    (SAMPLE, DAY_BEFORE),
    (
        CollectionDay(date(2027, 1, 18), ("Green Bin", "Blue Bin", "Black Bin")),
        date(2027, 1, 18),
    ),
)
CARD_GAP = 24
CARD_RADIUS = 16
README_SIZE = (
    len(README_CARDS) * (PREVIEW_SIZE[0] + CARD_GAP) - CARD_GAP,
    PREVIEW_SIZE[1],
)

ALIGNMENT = {"start": "flex-start", "end": "flex-end", "spaceBetween": "space-between"}
STYLES = {
    "alignItems": "align-items",
    "backgroundColor": "background",
    "borderRadius": "border-radius",
    "color": "color",
    "direction": "flex-direction",
    "display": "display",
    "fontSize": "font-size",
    "fontWeight": "font-weight",
    "grow": "flex-grow",
    "height": "height",
    "justifyContent": "justify-content",
    "lineHeight": "line-height",
    "paddingBottom": "padding-bottom",
    "paddingLeft": "padding-left",
    "paddingRight": "padding-right",
    "paddingTop": "padding-top",
    "shrink": "flex-shrink",
    "textAlign": "text-align",
    "width": "width",
    "wrap": "flex-wrap",
}
UNITLESS = {"fontWeight", "grow", "lineHeight", "shrink"}


def main() -> None:
    IMAGES.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for name, size, body in (
            ("icon.png", ICON_SIZE, icon()),
            ("preview.png", PREVIEW_SIZE, preview()),
        ):
            screenshot(browser, page(body), size, IMAGES / name)
            print(f"Drew {IMAGES / name}")
        screenshot(
            browser,
            page(readme_cards()),
            README_SIZE,
            README_IMAGE,
            scale=2,
            transparent=True,
        )
        print(f"Drew {README_IMAGE}")
        browser.close()


def screenshot(
    browser,
    html: str,
    size: tuple[int, int],
    path: Path,
    *,
    scale: int = 1,
    transparent: bool = False,
) -> None:
    width, height = size
    tab = browser.new_page(
        viewport={"width": width, "height": height}, device_scale_factor=scale
    )
    tab.set_content(html)
    for frame in tab.frames:
        frame.evaluate("document.fonts.ready")
    tab.screenshot(path=path, omit_background=transparent)
    tab.close()


def icon() -> str:
    graphic = documents.widget()["graphics"]["bin"]
    green = {"lid": LID_COLOURS["green"]}
    colours = {
        name: evaluate(value, green)
        for name, value in documents.bin_colours("lid").items()
    }
    return (
        f'<div style="height:100%;padding:55px;background:{documents.ACTION}">'
        f"{svg(graphic, colours)}</div>"
    )


def preview() -> str:
    return widget(SAMPLE, DAY_BEFORE)


def readme_cards() -> str:
    # The widget fills its viewport, so each card needs a frame of its own.
    width, height = PREVIEW_SIZE
    cards = "".join(
        f'<iframe srcdoc="{escape(page(widget(collection, on)))}" '
        f'style="width:{width}px;height:{height}px;border:0;'
        f'border-radius:{CARD_RADIUS}px"></iframe>'
        for collection, on in README_CARDS
    )
    return f'<div style="display:flex;gap:{CARD_GAP}px">{cards}</div>'


def widget(collection: CollectionDay, on: date) -> str:
    data = display_data(collection, {})
    return component_page(
        documents.widget(), {"StoredSchedule": data}, on, PREVIEW_SIZE
    )


def component_page(document: dict, data: dict, on: date, size: tuple[int, int]) -> str:
    """The document as HTML, near enough to how an Echo Show lays it out."""
    context = {
        **data,
        "localTime": (on - EPOCH).days * 86400000,
        "viewport": dict(zip(("width", "height"), size, strict=True)),
    }
    (root,) = document["mainTemplate"]["items"]
    return component(root, context, document)


def component(node: dict, context: dict, document: dict) -> str:
    context = dict(context)
    for bind in node.get("bind", []):
        context[bind["name"]] = evaluate(bind["value"], context)
    values = {
        key: resolve(node[key], context, document) for key in STYLES if key in node
    }
    if values.get("display") == "none":
        return ""
    values.pop("display", None)
    style = ";".join(
        f"{STYLES[key]}:{css(key, value)}" for key, value in values.items()
    )
    kind = node["type"]
    if kind == "Text":
        lines = resolve(node.get("maxLines", 0), context, document)
        clamp = f"-webkit-line-clamp:{lines}" if lines else ""
        text = escape(evaluate(node["text"], context) or "")
        return f'<div style="{style}"><p style="{clamp}">{text}</p></div>'
    if kind == "VectorGraphic":
        graphic = document["graphics"][node["source"]]
        names = [parameter["name"] for parameter in graphic["parameters"]]
        colours = {name: evaluate(node[name], context) for name in names}
        return f'<div style="{style}">{svg(graphic, colours)}</div>'
    inner = "".join(
        component(child, below, document) for child, below in children(node, context)
    )
    return f'<div class="{kind}" style="{style}">{inner}</div>'


def resolve(value, context: dict, document: dict):
    value = evaluate(value, context) if isinstance(value, str) else value
    if isinstance(value, str) and value.startswith("@"):
        return document["resources"][0]["colors"][value[1:]]
    return value


def css(key: str, value) -> str:
    if isinstance(value, str):
        return ALIGNMENT.get(value, value)
    return str(value) if key in UNITLESS else f"{value}px"


def svg(graphic: dict, parameters: dict) -> str:
    """An Alexa vector graphic as SVG. It handles paths, which is all ours has."""
    paths = ""
    for item in graphic["items"]:
        assert item["type"] == "path", f"Can't draw a {item['type']}"
        paths += (
            f'<path d="{item["pathData"]}" '
            f'fill="{evaluate(item.get("fill", "none"), parameters)}" '
            f'stroke="{evaluate(item.get("stroke", "none"), parameters)}" '
            f'stroke-width="{item.get("strokeWidth", 1)}" '
            f'stroke-linecap="{item.get("strokeLineCap", "butt")}"/>'
        )
    box = f"0 0 {graphic['viewportWidth']} {graphic['viewportHeight']}"
    return f'<svg viewBox="{box}" width="100%" height="100%">{paths}</svg>'


def page(body: str) -> str:
    # Amazon's own font isn't free to use elsewhere. This is the closest that is.
    faces = "".join(
        f"@font-face{{font-family:Sans;font-weight:{weight};"
        f"src:url(data:font/ttf;base64,{encode(font)})}}"
        for weight, font in ((500, SourceSansProSemibold), (700, SourceSansProBold))
    )
    return f"""<!doctype html><style>{faces}
        * {{ box-sizing: border-box; margin: 0 }}
        html, body {{ height: 100%; font-family: Sans }}
        svg {{ display: block }}
        .Container {{ display: flex; flex-direction: column }}
        .Container > * {{ flex-shrink: 0 }}
        p {{ display: -webkit-box; -webkit-box-orient: vertical; overflow: hidden }}
        </style>{body}"""


def encode(font: str) -> str:
    return base64.b64encode(Path(font).read_bytes()).decode()


if __name__ == "__main__":
    main()
