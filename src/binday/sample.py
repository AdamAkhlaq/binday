"""Shows made-up collections on the widget. Runs in the Lambda function, which is the
only thing that knows which Echo to send them to."""

from dataclasses import replace
from datetime import timedelta

from . import storage, widget
from .config import Config
from .schedule import (
    LID_COLOURS,
    CollectionDay,
    display_data,
    next_collection,
    today,
)

# Long enough for an Echo that is switched on. These can be sent at any time, so a
# longer wait could deliver them after the next scheduled update and undo it.
RETRY_FOR = timedelta(minutes=5)


def show(days: int, bins: list[str]) -> None:
    names = tuple(_bin_name(name) for name in bins)
    day = CollectionDay(today() + timedelta(days=days), names)
    config, state = storage.load_config(), storage.load_state()
    _push(config, state, display_data(day, {}))


def clear() -> None:
    """Put the saved dates back, without needing the council's website."""
    config, state = storage.load_config(), storage.load_state()
    on = today()
    # The same rule as a scheduled update, so this gives what the widget had before
    # the sample and never a half answer.
    day = next_collection(state.collections, on) if state.is_complete(on) else None
    _push(config, state, display_data(day, config.bin_names))


def _push(config: Config, state: storage.State, content: dict) -> None:
    if not state.user_id:
        raise widget.WidgetError("No Echo is linked yet. Say “Alexa, open bin day”")
    if state.shown:
        # Otherwise opening the skill would leave the sample there, taking the widget
        # to be up to date.
        storage.save_state(replace(state, shown=None))
    if not widget.push(config, state.user_id, content, RETRY_FOR):
        raise widget.WidgetError("None of your devices have the widget installed")


def _bin_name(name: str) -> str:
    return f"{name.title()} Bin" if name.lower() in LID_COLOURS else name
