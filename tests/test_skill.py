import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from conftest import BLUE, GREEN

from binday import skill, storage, widget
from binday.council import Collection, CouncilError

SKILL_ID = "amzn1.ask.skill.test"
TODAY = date(2026, 12, 27)
COLLECTIONS = [
    Collection(date(2026, 12, 28), GREEN),
    Collection(date(2027, 1, 4), BLUE),
]
SKILL_PACKAGE = Path(__file__).parents[1] / "skill-package"


@pytest.fixture
def world(monkeypatch, config):
    """An in-memory AWS, council and Echo that records what the skill does."""

    class World:
        state = storage.State()
        lookups = 0
        council_down = False
        widget_down = False

    world = World()
    world.pushed = []

    def fetch(_config, _timeout=10):
        world.lookups += 1
        if world.council_down:
            raise CouncilError("down")
        return COLLECTIONS

    def push(_config, user_id, content):
        if world.widget_down:
            raise widget.WidgetError("down")
        world.pushed.append((user_id, content))
        return True

    monkeypatch.setenv("SKILL_ID", SKILL_ID)
    monkeypatch.setattr(storage, "load_config", lambda: config)
    monkeypatch.setattr(storage, "load_state", lambda: world.state)
    monkeypatch.setattr(storage, "save_state", lambda s: setattr(world, "state", s))
    monkeypatch.setattr(skill.council, "fetch_collections", fetch)
    monkeypatch.setattr(skill.widget, "push", push)
    monkeypatch.setattr(skill, "today", lambda: TODAY)
    return world


def event(request, *, skill_id=SKILL_ID, screen=True):
    interfaces = {"Alexa.Presentation.APL": {}} if screen else {}
    return {
        "context": {
            "System": {
                "application": {"applicationId": skill_id},
                "user": {"userId": "user-1"},
                "device": {"supportedInterfaces": interfaces},
            }
        },
        "request": request,
    }


def saved_on(day):
    noon = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
    return storage.State("user-1", noon, tuple(COLLECTIONS))


def intent(name):
    return event({"type": "IntentRequest", "intent": {"name": name}})


@pytest.mark.parametrize(
    "request_event",
    [
        event({"type": "LaunchRequest"}),
        event({"type": "Alexa.Presentation.APL.UserEvent"}),
        intent("NextCollectionIntent"),
    ],
)
def test_speaks_shows_and_updates_the_widget(world, request_event):
    response = skill.handler(request_event)["response"]
    assert "green bin is being collected tomorrow" in response["outputSpeech"]["text"]
    (directive,) = response["directives"]
    schedule = directive["datasources"]["schedule"]
    assert schedule["collection"]["date"] == "28 December"
    assert world.pushed == [("user-1", schedule)]
    assert world.state.user_id == "user-1"


def test_speaks_without_a_screen(world):
    response = skill.handler(event({"type": "LaunchRequest"}, screen=False))["response"]
    assert "directives" not in response
    assert response["shouldEndSession"] is True


def test_installing_the_widget_fills_it(world):
    request = {"type": "Alexa.DataStore.PackageManager.UsagesInstalled"}
    assert skill.handler(event(request))["response"] == {}
    assert len(world.pushed) == 1


def test_uses_dates_already_fetched_today(world):
    world.state = saved_on(TODAY)
    skill.handler(event({"type": "LaunchRequest"}))
    assert world.lookups == 0


def test_uses_old_dates_when_the_council_is_down(world):
    world.council_down = True
    world.state = saved_on(TODAY - timedelta(days=3))
    response = skill.handler(event({"type": "LaunchRequest"}))["response"]
    assert "green bin" in response["outputSpeech"]["text"]


def test_never_shows_a_partial_collection_when_the_council_is_down(world, monkeypatch):
    world.council_down = True
    world.state = saved_on(TODAY)
    # The green bin went on the 28th, so its date after that is unknown.
    monkeypatch.setattr(skill, "today", lambda: date(2026, 12, 29))
    response = skill.handler(event({"type": "LaunchRequest"}))["response"]
    assert response["outputSpeech"]["text"] == skill.UNAVAILABLE
    assert world.pushed == []


def test_apologises_when_there_is_nothing_to_show(world):
    world.council_down = True
    response = skill.handler(event({"type": "LaunchRequest"}))["response"]
    assert response["outputSpeech"]["text"] == skill.UNAVAILABLE


def test_an_echo_linked_while_the_council_is_down_gets_the_next_update(world):
    world.council_down = True
    skill.handler(event({"type": "LaunchRequest"}))
    world.council_down = False
    skill.handler({"task": "refresh"})
    assert [user_id for user_id, _ in world.pushed] == ["user-1"]


def test_still_answers_when_the_widget_update_fails(world):
    world.widget_down = True
    response = skill.handler(event({"type": "LaunchRequest"}))["response"]
    assert "green bin" in response["outputSpeech"]["text"]


def test_scheduled_refresh_updates_the_widget(world):
    world.state = storage.State("user-1", None, ())
    skill.handler({"task": "refresh"})
    assert world.state.collections == tuple(COLLECTIONS)
    assert len(world.pushed) == 1


def test_scheduled_refresh_asks_the_council_once_a_day(world):
    world.state = saved_on(TODAY)
    skill.handler({"task": "refresh"})
    assert world.lookups == 0
    assert len(world.pushed) == 1


def test_scheduled_refresh_asks_again_until_every_bin_has_a_new_date(
    world, monkeypatch
):
    # The green bin went yesterday, and the council hasn't published its next date.
    monkeypatch.setattr(skill, "today", lambda: date(2026, 12, 29))
    world.state = saved_on(date(2026, 12, 29))
    skill.handler({"task": "refresh"})
    assert world.lookups == 1


def test_scheduled_refresh_fails_loudly_so_aws_retries(world):
    world.council_down = True
    with pytest.raises(CouncilError):
        skill.handler({"task": "refresh"})


def test_an_outage_keeps_the_saved_dates(world):
    world.state = saved = saved_on(TODAY - timedelta(days=1))
    world.council_down = True
    with pytest.raises(CouncilError):
        skill.handler({"task": "refresh"})
    assert world.state == saved


def test_rejects_other_skills(world):
    with pytest.raises(PermissionError):
        skill.handler(event({"type": "LaunchRequest"}, skill_id="other"))


def test_help_and_stop(world):
    help_response = skill.handler(intent("AMAZON.HelpIntent"))["response"]
    assert help_response["shouldEndSession"] is False
    assert skill.handler(intent("AMAZON.StopIntent"))["response"] == {
        "shouldEndSession": True
    }


def test_state_survives_storage():
    state = storage.State("user-1", datetime.now(UTC), tuple(COLLECTIONS))
    assert storage.State.from_json(state.to_json()) == state
    assert storage.State.from_json(storage.State().to_json()) == storage.State()


def test_widget_reads_the_data_the_skill_sends():
    package = SKILL_PACKAGE / "dataStorePackages/BinDayWidget"
    document = json.loads((package / "documents/document.json").read_text("utf-8"))
    (binding,) = document["settings"]["DataStore"]["dataBindings"]
    assert (binding["namespace"], binding["key"]) == (widget.NAMESPACE, widget.KEY)
    assert document["graphics"] == skill.FULLSCREEN["graphics"]


def test_every_declared_widget_exists():
    manifest = json.loads((SKILL_PACKAGE / "skill.json").read_text("utf-8"))
    interfaces = manifest["manifest"]["apis"]["custom"]["interfaces"]
    declared = {p["id"] for i in interfaces for p in i.get("packages", [])}
    folders = {path.name for path in (SKILL_PACKAGE / "dataStorePackages").iterdir()}
    assert declared == folders
