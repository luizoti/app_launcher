"""Translation between evdev events and launcher actions.

This module is the single source of truth for "event -> action". The running
app (:class:`src.gui.components.device_monitor.DeviceEventWorker`) and the
device configuration screen
(:class:`src.gui.components.settings_window.SettingsWindow`) both use it, so
a button behaves exactly the same in both places -- including the joystick
d-pads, which the launcher handles natively through the hat axes.
"""

import typing

from evdev import ecodes
from evdev.events import InputEvent  # type: ignore[import]
from evdev.util import categorize  # type: ignore[import]

from src.types.protocols.device import InputEventProtocol, KeyEventProtocol

#: Actions the launcher understands.
ACTIONS: tuple[str, ...] = ("up", "down", "left", "right", "enter", "toggle_view")

#: Hat axes (joystick d-pads) handled natively by the launcher.
DPAD_DIRECTIONS: dict[int, dict[int, str]] = {
    ecodes.ABS_HAT0X: {-1: "left", 1: "right"},  # type: ignore
    ecodes.ABS_HAT0Y: {-1: "up", 1: "down"},  # type: ignore
}


def is_key_press(event: InputEventProtocol) -> bool:
    """True when the event is the press of a key (not the release/repeat)."""
    try:
        key_event: KeyEventProtocol = typing.cast(
            KeyEventProtocol,
            categorize(typing.cast(InputEvent, event)),
        )
        return key_event.keystate == 1
    except AttributeError:
        return False


def key_press_code(event: InputEventProtocol) -> str | None:
    """evdev code of a key press, or None when the event is not a press."""
    if not is_key_press(event):
        return None
    return str(event.code)


def key_action(
    event: InputEventProtocol, buttons: typing.Mapping[str, str]
) -> str | None:
    """Action bound to the pressed key, if the key is mapped."""
    code = key_press_code(event)
    if code is None:
        return None
    return buttons.get(code)


def dpad_action(event: InputEventProtocol) -> str | None:
    """Direction of a hat/axis event, when the axis is a d-pad."""
    if event.type != ecodes.EV_ABS:  # type: ignore
        return None
    directions = DPAD_DIRECTIONS.get(event.code)
    if not directions:
        return None
    return directions.get(event.value)


def action_for_event(
    event: InputEventProtocol, buttons: typing.Mapping[str, str]
) -> str | None:
    """Action produced by an event, exactly as the running app computes it."""
    if event.type == ecodes.EV_KEY:  # type: ignore
        return key_action(event, buttons)
    if event.type == ecodes.EV_ABS:  # type: ignore
        return dpad_action(event)
    return None


def code_name(code: str) -> str:
    """Human readable evdev name for a key code (KEY_* or BTN_*)."""
    number = int(code)
    tables = typing.cast(
        tuple[dict[int, object], ...],
        (ecodes.KEY, ecodes.BTN),  # type: ignore
    )
    for table in tables:
        name = table.get(number)
        if isinstance(name, str):
            return name
        if isinstance(name, list):
            values = typing.cast(list[object], name)
            if values:
                return str(values[0])
    return "?"


def axis_name(code: int) -> str:
    """Human readable evdev name for an axis code (ABS_*)."""
    tables = typing.cast(
        tuple[dict[int, object], ...],
        (ecodes.ABS,),  # type: ignore
    )
    for table in tables:
        name = table.get(code)
        if isinstance(name, str):
            return name
        if isinstance(name, list):
            values = typing.cast(list[object], name)
            if values:
                return str(values[0])
    return "?"
