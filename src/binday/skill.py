import json
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from functools import partial
from pathlib import Path

from . import council, sample, storage, widget
from .answer import known_collection, known_dates
from .budget import Budget
from .config import Config
from .schedule import (
    bin_speech,
    display_data,
    list_data,
    names_a_bin,
    speech,
    today,
)

HELP = (
    "Ask me when the next bin day is, and I'll tell you which bins to put out. "
    "You can also ask about one bin, such as when the green bin goes out."
)
UNAVAILABLE = "Sorry, I couldn't reach the council's website. Please try again later."
PROBLEM = "Sorry, something went wrong. Please try again later."
APL = "Alexa.Presentation.APL"
# Alexa gives up on a skill after 8 seconds. The rest is for starting the function
# and for the reply to get back.
ANSWER_WITHIN = 5
# Nobody is waiting for a reply, but the function itself is stopped after 30 seconds.
FILL_NEW_WIDGET_WITHIN = 20
LIVE_LOOKUP_TIMEOUT = 2
# What a live lookup has to leave of that time. If there's no answer unless it works,
# it only leaves enough to save.
TIME_TO_SAVE = 1.75
TIME_TO_SAVE_AND_UPDATE_WIDGET = 2.25
FULLSCREEN, FULLSCREEN_LIST = (
    json.loads(Path(__file__).with_name(name).read_text("utf-8"))
    for name in ("fullscreen.json", "fullscreen_list.json")
)

log = logging.getLogger(__name__)
logging.getLogger().setLevel(logging.INFO)

# Lambda has more CPU while it starts than while it answers, so get this done early.
if "AWS_LAMBDA_FUNCTION_NAME" in os.environ:
    storage.client()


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
            # A corrected calendar has to replace what the last one sent, even if it
            # no longer has an answer.
            if config.calendar or state.is_complete(on):
                push(config, state)
            raise
        state = save(state, Budget())
    push(config, state)


def push(
    config: Config,
    state: storage.State,
    budget: Budget | None = None,
    *,
    linking: bool = False,
) -> None:
    if not state.user_id:
        log.info("No Echo is linked yet, so there is no widget to update")
        return
    budget = budget or Budget()
    if state.shown and not is_widget_current(config, state):
        # If the update's reply is lost, there's no telling what the widget has.
        with optional("clear the record of the last widget update"):
            state = save(replace(state, shown=None), budget, linking=linking)
    # Worked out after that save, which may have picked up newer dates.
    content = widget_content(config, state)
    shown = widget.fingerprint(state.user_id, content)
    received = None
    try:
        delivery = widget.push(config, state.user_id, content, budget=budget)
        if delivery is widget.Delivery.EVERYWHERE:
            received = shown
    finally:
        if state.shown != received:
            save(replace(state, shown=received), budget, linking=linking)
    if delivery is widget.Delivery.NOWHERE:
        log.warning("None of the user's devices have the widget installed")


def save(
    state: storage.State, budget: Budget, *, linking: bool = False
) -> storage.State:
    # Another request may have saved newer dates, or linked an Echo, while this one was
    # busy. Reading them also means the save has a working connection, so its time
    # limit holds.
    stored = budget.wait_for(storage.load_state, leaving=storage.TIMEOUT)
    state = state.with_newer_dates(stored)
    if stored.user_id and not linking:
        state = replace(state, user_id=stored.user_id)
    budget.finish(partial(storage.save_state, state), needs=storage.TIMEOUT)
    return state


def widget_content(config: Config, state: storage.State) -> dict:
    return display_data(known_collection(config, state, today()), config.bin_names)


def is_widget_current(config: Config, state: storage.State) -> bool:
    content = widget_content(config, state)
    return state.shown == widget.fingerprint(state.user_id, content)


def handle_alexa(event: dict) -> dict:
    system = event["context"]["System"]
    if system["application"]["applicationId"] != os.environ["SKILL_ID"]:
        raise PermissionError("The request came from a different skill")

    request = event["request"]
    match request["type"]:
        case "LaunchRequest" | "Alexa.Presentation.APL.UserEvent" | "IntentRequest":
            return answer(request, system)
        case (
            "Alexa.DataStore.PackageManager.UsagesInstalled"
            | "Alexa.DataStore.PackageManager.UpdateRequest"
        ):
            load_schedule(system, new_widget=True)
        case "SessionEndedRequest" | "Alexa.DataStore.PackageManager.UsagesRemoved":
            pass
        case _:
            log.warning("Unhandled request: %s", json.dumps(request))
    return {"version": "1.0", "response": {}}


def answer(request: dict, system: dict) -> dict:
    try:
        if request["type"] == "IntentRequest":
            return handle_intent(request["intent"], system)
        return show_schedule(system, opening=True)
    except Exception:
        log.exception("Could not answer the request")
        return respond(PROBLEM, end=True)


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


def show_schedule(
    system: dict, asked_about: str = "", *, opening: bool = False
) -> dict:
    loaded = load_schedule(system, opening=opening)
    if loaded is None:
        return respond(UNAVAILABLE, end=True)

    config, state = loaded
    on = today()
    day = known_collection(config, state, on)
    if names_a_bin(asked_about):
        dates = known_dates(config, state, on)
        text = bin_speech(asked_about, dates, config.bin_names, on)
        document, data = FULLSCREEN_LIST, list_data(dates, day, config.bin_names)
    else:
        text = speech(day, config.bin_names, on)
        document, data = FULLSCREEN, display_data(day, config.bin_names)
    if APL not in system["device"].get("supportedInterfaces", {}):
        return respond(text, end=True)
    return respond(
        text,
        directives=[
            {
                "type": f"{APL}.RenderDocument",
                "token": "schedule",
                "document": document,
                "datasources": {"schedule": data},
            }
        ],
    )


def load_schedule(
    system: dict, *, opening: bool = False, new_widget: bool = False
) -> tuple[Config, storage.State] | None:
    """The settings and dates to answer from. Also links the Echo and its widget.

    Only reading what's saved has to work. The rest is worth trying in the time
    that's left, but mustn't cost the user an answer.
    """
    budget = Budget(FILL_NEW_WIDGET_WITHIN if new_widget else ANSWER_WITHIN)
    config = budget.wait_for(storage.load_config)
    saved = budget.wait_for(storage.load_state)
    state = replace(saved, user_id=system["user"]["userId"])
    if new_widget:
        # Saved before the update, so that if it fails the next request tries again.
        state = replace(state, shown=None)
    on = today()
    if not state.is_fresh(on):
        with optional("look up the latest dates"):
            lookup = partial(council.fetch_collections, config, LIVE_LOOKUP_TIMEOUT)
            leaving = (
                TIME_TO_SAVE_AND_UPDATE_WIDGET
                if known_collection(config, state, on)
                else TIME_TO_SAVE
            )
            state = state.with_collections(budget.wait_for(lookup, leaving))
    if state != saved:
        with optional("save the dates"):
            state = save(state, budget, linking=True)
    # Today's lookup may be missing a bin, but then it's the council that hasn't
    # published a date, not an outage.
    if not (
        state.is_fresh(on)
        or state.is_complete(on)
        or known_collection(config, state, on)
    ):
        return None
    # Opening the skill is how to repair a widget that only seems to be up to date.
    if opening or not is_widget_current(config, state):
        with optional("update the widget"):
            push(config, state, budget, linking=True)
    return config, state


@contextmanager
def optional(task: str) -> Iterator[None]:
    try:
        yield
    except Exception:
        log.exception("Could not %s", task)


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
