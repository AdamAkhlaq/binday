import json
import re
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
WIDGET = ROOT / "skill-package/dataStorePackages/binday"
PUBLISHED = "https://raw.githubusercontent.com/AdamAkhlaq/binday/main/"
# Alexa's .tpl files are JSON too.
JSON_FILES = [
    *sorted((ROOT / "src/binday").glob("*.json")),
    *sorted((ROOT / "skill-package").rglob("*.json")),
    *sorted((ROOT / "skill-package").rglob("*.tpl")),
]


def read_json(path):
    return json.loads(path.read_text("utf-8"))


@pytest.mark.parametrize(
    "path", JSON_FILES, ids=lambda path: path.relative_to(ROOT).as_posix()
)
def test_is_valid_json(path):
    read_json(path)


def test_the_widget_only_refers_to_files_that_exist():
    manifest = read_json(WIDGET / "manifest.json")["manifest"]
    assert manifest["id"] == WIDGET.name
    for definition in manifest["presentationDefinitions"]:
        presentation = read_json(WIDGET / definition["url"])
        assert (WIDGET / presentation["documentUrl"]).is_file()
        assert (WIDGET / presentation["datasourceUrl"]).is_file()


def test_every_phrase_only_uses_slots_that_are_defined():
    model = read_json(ROOT / "skill-package/interactionModels/custom/en-GB.json")
    language = model["interactionModel"]["languageModel"]
    types = {item["name"] for item in language["types"]}
    for intent in language["intents"]:
        slots = {slot["name"]: slot["type"] for slot in intent.get("slots", [])}
        used = set(re.findall(r"\{(\w+)\}", " ".join(intent["samples"])))
        assert used == slots.keys()
        assert set(slots.values()) <= types


def test_no_phrase_belongs_to_two_intents():
    model = read_json(ROOT / "skill-package/interactionModels/custom/en-GB.json")
    intents = model["interactionModel"]["languageModel"]["intents"]
    phrases = [phrase.lower() for intent in intents for phrase in intent["samples"]]
    assert len(phrases) == len(set(phrases))


@pytest.mark.parametrize(
    ("field", "size"), [("iconUri", (450, 450)), ("previews", (328, 552))]
)
def test_gallery_images_are_in_the_repository_at_the_size_amazon_asks_for(field, size):
    manifest = read_json(WIDGET / "manifest.json")
    (locale,) = manifest["publishingInformation"]["locales"]["en-GB"]
    value = locale["metadata"][field]
    (url,) = [value] if isinstance(value, str) else value
    assert url.startswith(PUBLISHED)
    image = (ROOT / url.removeprefix(PUBLISHED)).read_bytes()
    assert image.startswith(b"\x89PNG")
    # A PNG's width and height always come straight after its first 16 bytes.
    assert struct.unpack(">II", image[16:24]) == size
