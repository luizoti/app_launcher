"""Shared input handling: event translation, device discovery and mappings.

The modules here are used by the running app, by the device configuration
screen and by the command line helper, so a button behaves exactly the same
in every place.
"""

from src.input.actions import (
    ACTIONS,
    DPAD_DIRECTIONS,
    action_for_event,
    axis_name,
    code_name,
    dpad_action,
    is_key_press,
    key_action,
    key_press_code,
)

__all__ = [
    "ACTIONS",
    "DPAD_DIRECTIONS",
    "action_for_event",
    "axis_name",
    "code_name",
    "dpad_action",
    "is_key_press",
    "key_action",
    "key_press_code",
]
