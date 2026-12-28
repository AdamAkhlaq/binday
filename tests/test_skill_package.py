import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
WIDGET = ROOT / "skill-package/dataStorePackages/binday"
# Alexa's .tpl files are JSON too.
JSON_FILES = [
    ROOT / "src/binday/fullscreen.json",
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
