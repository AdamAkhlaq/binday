import json
import logging
import os
from datetime import date
from pathlib import Path

from . import council, sample, storage, widget
from .config import Config
from .schedule import (
    CollectionDay,
    bin_list,
    bin_speech,
    display_data,
    names_a_bin,
    next_collection,
    speech,
    today,
)

HELP = (
    "Ask me when the next bin day is, and I'll tell you which bins to put out. "
    "You can also ask about one bin, such as when the green bin goes out."
)
UNAVAILABLE = "Sorry, I couldn't reach the council's website. Please try again later."
APL = "Alexa.Presentation.APL"
# Alexa gives up on a skill after 8 seconds, so a live lookup has to be quick.
LIVE_LOOKUP_TIMEOUT = 2
FULLSCREEN = json.loads(Path(__file__).with_name("fullscreen.json").read_text("utf-8"))

log = logging.getLogger(__name__)
logging.getLogger().setLevel(logging.INFO)


def handler(event: dict, _context: object = None) -> dict:
    if event.get("task") == "refresh":
        refresh()
        return {}
    if event.get("task") == "sample":
        sample.show(event["days"], event["bins"])
        return {}
    if event.get("task") == "clear-sample":
        sample.clear()
        return {}
    return handle_alexa(event)


def refresh() -> None:
    config = storage.load_config()
    state = storage.load_state()
    on = today()
    if not state.is_settled(on):
        try:
            state = state.with_collections(council.fetch_collections(config))
        except council.CouncilError:
            if state.is_complete(on):
                push(config, state)
            raise
        storage.save_state(state)
    push(config, state)


def push(config: Config, state: storage.State) -> None:
    if not state.user_id:
        log.info("No Echo is linked yet, so there is no widget to update")
        return
    day = known_collection(state, today())
    if not widget.push(config, state.user_id, display_data(day, config.bin_names)):
        log.warning("None of the user's devices have the widget installed")


def known_collection(state: storage.State, on: date) -> CollectionDay | None:
    return next_collection(state.collections, on) if state.is_complete(on) else None


def known_dates(
    config: Config, state: storage.State, on: date
) -> dict[str, date | None]:
    """Each bin's next date, or None if it isn't known.

    A bin in the settings counts even if the council gave no dates for it at all.
    """
    return {**dict.fromkeys(config.bin_names), **state.next_dates(on)}


def handle_alexa(event: dict) -> dict:
    system = event["context"]["System"]
    if system["application"]["applicationId"] != os.environ["SKILL_ID"]:
        raise PermissionError("The request came from a different skill")

    request = event["request"]
    match request["type"]:
        case "LaunchRequest" | "Alexa.Presentation.APL.UserEvent":
            return show_schedule(system)
        case "IntentRequest":
            return handle_intent(request["intent"], system)
        case "Alexa.DataStore.PackageManager.UsagesInstalled":
            load_schedule(system)
        case "SessionEndedRequest" | "Alexa.DataStore.PackageManager.UsagesRemoved":
            pass
        case _:
            log.warning("Unhandled request: %s", json.dumps(request))
    return {"version": "1.0", "response": {}}


def handle_intent(intent: dict, system: dict) -> dict:
    match intent["name"]:
        case "NextCollectionIntent":
            return show_schedule(system)
        case "BinCollectionIntent":
            slot = intent.get("slots", {}).get("bin", {})
            return show_schedule(system, slot.get("value", ""))
        case "AMAZON.StopIntent" | "AMAZON.CancelIntent" | "AMAZON.NavigateHomeIntent":
            return respond(end=True)
        case _:
            return respond(HELP, reprompt="When is the next bin day?")


def show_schedule(system: dict, asked_about: str = "") -> dict:
    loaded = load_schedule(system)
    if loaded is None:
        return respond(UNAVAILABLE, end=True)

    config, state = loaded
    on = today()
    day = known_collection(state, on)
    dates = known_dates(config, state, on)
    if names_a_bin(asked_about):
        text = bin_speech(asked_about, dates, config.bin_names, on)
    else:
        text = speech(day, config.bin_names, on)
    if APL not in system["device"].get("supportedInterfaces", {}):
        return respond(text, end=True)
    return respond(
        text,
        directives=[
            {
                "type": f"{APL}.RenderDocument",
                "token": "schedule",
                "document": FULLSCREEN,
                "datasources": {
                    "schedule": {
                        **display_data(day, config.bin_names),
                        "bins": bin_list(dates, day, config.bin_names),
                    }
                },
            }
        ],
    )


def load_schedule(system: dict) -> tuple[Config, storage.State] | None:
    config = storage.load_config()
    saved = storage.load_state()
    state = storage.State(system["user"]["userId"], saved.fetched_at, saved.collections)
    on = today()
    if not state.is_fresh(on):
        try:
            state = state.with_collections(
                council.fetch_collections(config, LIVE_LOOKUP_TIMEOUT)
            )
        except council.CouncilError:
            log.exception("Live council lookup failed")
    if state != saved:
        storage.save_state(state)
    # Today's lookup may be missing a bin, but then it's the council that hasn't
    # published a date, not an outage.
    if not (state.is_fresh(on) or state.is_complete(on)):
        return None
    try:
        push(config, state)
    except widget.WidgetError:
        log.exception("Could not update the widget")
    return config, state


def respond(
    text: str | None = None,
    *,
    reprompt: str | None = None,
    directives: list[dict] | None = None,
    end: bool | None = None,
) -> dict:
    response: dict = {}
    if text:
        response["outputSpeech"] = {"type": "PlainText", "text": text}
    if reprompt:
        response["reprompt"] = {"outputSpeech": {"type": "PlainText", "text": reprompt}}
        response["shouldEndSession"] = False
    if directives:
        response["directives"] = directives
    if end is not None:
        response["shouldEndSession"] = end
    return {"version": "1.0", "response": response}
