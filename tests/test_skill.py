import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from conftest import BLUE, CALENDAR, GREEN, GREY, RED

from binday import skill, state, storage, widget
from binday.council import Collection, CouncilError
from binday.council_calendar import Calendar

SKILL_ID = "amzn1.ask.skill.test"
TODAY = date(2026, 12, 27)
COLLECTIONS = [
    Collection(date(2026, 12, 28), GREEN),
    Collection(date(2027, 1, 4), BLUE),
]
COLLECTION_DAY = date(2026, 12, 28)
NEXT_COLLECTION_DAY = date(2027, 1, 4)
# What the council says once it has moved every bin on, late on collection day.
ROLLED_OVER = [
    Collection(date(2026, 12, 21), BLUE),
    Collection(COLLECTION_DAY, GREEN),
    Collection(COLLECTION_DAY, RED),
    Collection(COLLECTION_DAY, GREY),
    Collection(NEXT_COLLECTION_DAY, GREEN),
    Collection(NEXT_COLLECTION_DAY, BLUE),
    Collection(NEXT_COLLECTION_DAY, GREY),
    Collection(date(2027, 1, 11), RED),
]
# The green bin went on the 28th, and the council hasn't said when it goes next.
GREEN_NOT_PUBLISHED = [
    item for item in ROLLED_OVER if item != Collection(NEXT_COLLECTION_DAY, GREEN)
]
SUSPENDED = Collection(date(2026, 11, 30), GREEN)
SKILL_PACKAGE = Path(__file__).parents[1] / "skill-package"


@pytest.fixture
def world(monkeypatch, config):
    """An in-memory AWS, council and Echo that records what the skill does."""

    class World:
        today = TODAY
        state = storage.State()
        published = COLLECTIONS
        lookups = 0
        council_down = False
        widget_down = False

    world = World()
    world.pushed = []

    class Clock(datetime):
        @classmethod
        def now(cls, _tz=None):
            return noon(world.today)

    def fetch(_config, _timeout=10):
        world.lookups += 1
        if world.council_down:
            raise CouncilError("down")
        return world.published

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
    monkeypatch.setattr(skill, "today", lambda: world.today)
    monkeypatch.setattr(state, "datetime", Clock)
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


def noon(day):
    return datetime(day.year, day.month, day.day, 12, tzinfo=UTC)


def saved_on(day, collections=COLLECTIONS):
    return storage.State("user-1", noon(day), tuple(collections))


def ask():
    return skill.handler(event({"type": "LaunchRequest"}))["response"]


def shown(content):
    """The date and bins in something sent to the widget."""
    collection = content["collection"]
    return collection["date"], [item["name"] for item in collection["bins"]]


def intent(name):
    return event({"type": "IntentRequest", "intent": {"name": name}})


def ask_about(said, *, screen=False):
    slot = {"name": "bin"} if said is None else {"name": "bin", "value": said}
    request = {"name": "BinCollectionIntent", "slots": {"bin": slot}}
    return skill.handler(
        event({"type": "IntentRequest", "intent": request}, screen=screen)
    )["response"]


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
    assert world.pushed == [("user-1", {"collection": schedule["collection"]})]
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


def test_never_shows_a_partial_collection_when_the_council_is_down(world):
    world.council_down = True
    world.state = saved_on(TODAY)
    # The green bin went on the 28th, so its date after that is unknown.
    world.today = date(2026, 12, 29)
    response = skill.handler(event({"type": "LaunchRequest"}))["response"]
    assert response["outputSpeech"]["text"] == skill.UNAVAILABLE
    assert world.pushed == []


@pytest.mark.parametrize("days", range(1, 8))
def test_an_outage_after_collection_day_goes_unnoticed_for_a_week(world, days):
    world.council_down = True
    world.state = saved_on(COLLECTION_DAY, ROLLED_OVER)
    world.today = COLLECTION_DAY + timedelta(days=days)
    text = ask()["outputSpeech"]["text"]
    assert "green bin, blue bin and black bin" in text
    with pytest.raises(CouncilError):
        skill.handler({"task": "refresh"})
    assert [shown(content) for _, content in world.pushed] == [
        ("4 January", ["Green Bin", "Blue Bin", "Black Bin"])
    ] * 2


def test_an_outage_shows_once_the_next_collection_has_passed(world):
    world.council_down = True
    world.state = saved_on(COLLECTION_DAY, ROLLED_OVER)
    world.today = NEXT_COLLECTION_DAY + timedelta(days=1)
    assert ask()["outputSpeech"]["text"] == skill.UNAVAILABLE
    with pytest.raises(CouncilError):
        skill.handler({"task": "refresh"})
    assert world.pushed == []


@pytest.fixture
def with_calendar(monkeypatch, config):
    config = replace(config, calendar=Calendar.from_mapping(CALENDAR))
    monkeypatch.setattr(storage, "load_config", lambda: config)


def test_the_calendar_answers_everywhere_during_an_outage(world, with_calendar):
    world.council_down = True
    world.today = date(2027, 3, 5)
    response = ask()
    with pytest.raises(CouncilError):
        skill.handler({"task": "refresh"})
    assert response["outputSpeech"]["text"] == (
        "Your green bin, red bin and black bin are being collected "
        "on Thursday the 11th of March."
    )
    schedule = response["directives"][0]["datasources"]["schedule"]
    assert shown(schedule) == ("11 March", ["Green Bin", "Red Bin", "Black Bin"])
    assert [(item["name"], item["date"]) for item in schedule["bins"]] == [
        ("Green Bin", "Thu 11 March"),
        ("Red Bin", "Thu 11 March"),
        ("Black Bin", "Thu 11 March"),
        ("Blue Bin", "Thu 18 March"),
    ]
    assert "Thursday the 18th of March" in ask_about("blue")["outputSpeech"]["text"]
    assert [content for _, content in world.pushed] == [
        {"collection": schedule["collection"]}
    ] * 3
    # Only what the council's lookup says is ever saved.
    assert world.state == storage.State("user-1")


def test_the_calendar_answers_when_a_bin_has_not_been_published(world, with_calendar):
    world.today = date(2027, 3, 5)
    world.published = [
        *(Collection(date(2027, 3, 4), name) for name in (GREEN, BLUE, GREY)),
        Collection(date(2027, 3, 11), RED),
    ]
    text = ask()["outputSpeech"]["text"]
    assert "green bin, red bin and black bin" in text
    assert world.lookups == 1


def test_an_outage_shows_once_the_calendar_has_run_out(world, with_calendar):
    world.council_down = True
    world.today = date(2028, 1, 21)
    assert ask()["outputSpeech"]["text"] == skill.UNAVAILABLE
    with pytest.raises(CouncilError):
        skill.handler({"task": "refresh"})
    # Sent even so, in case the widget still has a date from before a correction.
    assert world.pushed == [("user-1", {"collection": {}})]


def test_waits_when_the_council_has_not_published_every_bin(world):
    world.state = storage.State("user-1", None, ())
    world.published = GREEN_NOT_PUBLISHED
    world.today = COLLECTION_DAY + timedelta(days=1)
    skill.handler({"task": "refresh"})
    text = ask()["outputSpeech"]["text"]
    assert text == "The council hasn't published your next bin collection yet."
    assert [content for _, content in world.pushed] == [{"collection": {}}] * 2


def test_a_suspended_bin_does_not_hold_up_the_others(world):
    world.state = storage.State("user-1", None, ())
    world.published = [SUSPENDED, *GREEN_NOT_PUBLISHED[4:]]
    world.today = COLLECTION_DAY + timedelta(days=1)
    skill.handler({"task": "refresh"})
    world.council_down = True
    world.today = NEXT_COLLECTION_DAY
    assert "blue bin" in ask()["outputSpeech"]["text"]
    assert [shown(content) for _, content in world.pushed] == [
        ("4 January", ["Blue Bin", "Black Bin"])
    ] * 2


@pytest.mark.parametrize(("days_ago", "complete"), [(14, False), (15, True)])
def test_a_bin_is_suspended_after_a_fortnight_without_a_new_date(days_ago, complete):
    last = Collection(COLLECTION_DAY - timedelta(days=days_ago), GREEN)
    state = saved_on(COLLECTION_DAY, [last, Collection(NEXT_COLLECTION_DAY, BLUE)])
    assert state.is_complete(COLLECTION_DAY) is complete


def test_a_bin_does_not_become_suspended_during_an_outage():
    state = saved_on(COLLECTION_DAY, GREEN_NOT_PUBLISHED)
    assert state.is_complete(COLLECTION_DAY)
    assert not state.is_complete(COLLECTION_DAY + timedelta(days=30))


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
    world,
):
    # The green bin went yesterday, and the council hasn't published its next date.
    world.today = date(2026, 12, 29)
    world.state = saved_on(date(2026, 12, 29))
    skill.handler({"task": "refresh"})
    assert world.lookups == 1


def test_scheduled_refresh_asks_again_on_collection_day_until_the_dates_roll_over(
    world,
):
    world.today = COLLECTION_DAY
    world.state = saved_on(COLLECTION_DAY)
    skill.handler({"task": "refresh"})
    assert world.lookups == 1
    world.published = ROLLED_OVER
    skill.handler({"task": "refresh"})
    assert world.lookups == 2
    skill.handler({"task": "refresh"})
    assert world.lookups == 2
    assert world.state.collections == tuple(ROLLED_OVER)
    assert {shown(content)[0] for _, content in world.pushed} == {"28 December"}


def test_asking_again_on_collection_day_keeps_the_bins_going_out_today(world):
    world.today = COLLECTION_DAY
    world.state = saved_on(COLLECTION_DAY)
    # The green bin's next date has moved on, but its last date hasn't caught up.
    world.published = [
        Collection(date(2026, 12, 21), GREEN),
        Collection(NEXT_COLLECTION_DAY, GREEN),
        Collection(NEXT_COLLECTION_DAY, BLUE),
    ]
    skill.handler({"task": "refresh"})
    world.today = COLLECTION_DAY + timedelta(days=1)
    skill.handler({"task": "refresh"})
    assert [shown(content) for _, content in world.pushed] == [
        ("28 December", ["Green Bin"]),
        ("4 January", ["Green Bin", "Blue Bin"]),
    ]


def test_scheduled_refresh_does_not_keep_asking_about_a_suspended_bin(world):
    world.state = saved_on(TODAY, [SUSPENDED, *COLLECTIONS[1:]])
    skill.handler({"task": "refresh"})
    assert world.lookups == 0


def test_an_outage_later_on_collection_day_still_updates_the_widget(world):
    world.council_down = True
    world.today = COLLECTION_DAY
    world.state = saved_on(COLLECTION_DAY)
    with pytest.raises(CouncilError):
        skill.handler({"task": "refresh"})
    assert [shown(content)[0] for _, content in world.pushed] == ["28 December"]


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


def test_answers_about_one_bin_without_a_screen(world):
    world.published = ROLLED_OVER
    world.today = COLLECTION_DAY + timedelta(days=1)
    assert ask_about("red") == {
        "outputSpeech": {
            "type": "PlainText",
            "text": "Your red bin is being collected on Monday the 11th of January.",
        },
        "shouldEndSession": True,
    }


def test_answers_about_one_bin_with_every_bin_on_screen(world):
    world.published = ROLLED_OVER
    response = ask_about("red", screen=True)
    (directive,) = response["directives"]
    listed = directive["datasources"]["schedule"]["bins"]
    assert {item["name"] for item in listed} == {
        "Green Bin",
        "Blue Bin",
        "Red Bin",
        "Black Bin",
    }


def test_one_bin_without_a_date_does_not_hide_the_others(world):
    world.today = COLLECTION_DAY + timedelta(days=1)
    world.state = saved_on(world.today, GREEN_NOT_PUBLISHED)
    assert ask_about("green")["outputSpeech"]["text"] == (
        "The council hasn't published the next date for your green bin yet."
    )
    assert "Monday the 11th of January" in ask_about("red")["outputSpeech"]["text"]


@pytest.mark.parametrize("collections", [ROLLED_OVER[4:], [SUSPENDED, *COLLECTIONS]])
def test_known_dates_cover_every_bin_in_the_settings(config, collections):
    # The council may give no dates at all for a bin, such as one that is suspended.
    state = saved_on(NEXT_COLLECTION_DAY, collections)
    known = skill.known_dates(config, state, NEXT_COLLECTION_DAY + timedelta(days=1))
    assert set(known) == {GREEN, BLUE, RED, GREY}
    assert known[GREEN] is None


# Alexa can fit "when do I put the bins out" to a phrase meant for one bin.
@pytest.mark.parametrize("said", ["bins", "next", "next bin", None])
def test_a_question_about_no_bin_in_particular_gets_the_next_collection(world, said):
    text = ask_about(said)["outputSpeech"]["text"]
    assert "green bin is being collected tomorrow" in text


def test_an_unknown_bin_gets_a_list_of_the_bins_it_knows(world):
    assert ask_about("purple")["outputSpeech"]["text"] == (
        "I don't know that bin. "
        "I know about your green bin, blue bin, red bin and black bin."
    )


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
    package = SKILL_PACKAGE / "dataStorePackages/binday"
    document = json.loads((package / "documents/document.json").read_text("utf-8"))
    (binding,) = document["settings"]["DataStore"]["dataBindings"]
    assert (binding["namespace"], binding["key"]) == (widget.NAMESPACE, widget.KEY)


def test_every_declared_widget_exists():
    manifest = json.loads((SKILL_PACKAGE / "skill.json").read_text("utf-8"))
    interfaces = manifest["manifest"]["apis"]["custom"]["interfaces"]
    declared = {p["id"] for i in interfaces for p in i.get("packages", [])}
    folders = {path.name for path in (SKILL_PACKAGE / "dataStorePackages").iterdir()}
    assert declared == folders
