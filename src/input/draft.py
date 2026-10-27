"""Working copy of a device mapping being edited on the settings screen.

The launcher stores mappings as ``{code: action}`` while the settings screen
shows one row per action, so this class keeps both views in sync. It has no
dependency on Qt, which keeps the editing rules testable on their own.
"""

import typing
from dataclasses import dataclass, field

from src.input.actions import (
    axis_name,
    code_name,
    dpad_action,
    key_press_code,
)
from src.types.protocols.device import InputEventProtocol


@dataclass
class NativeEntry:
    """A d-pad axis the launcher already handles on its own."""

    axis: str
    directions: dict[int, str] = field(default_factory=dict[int, str])

    def describe(self) -> str:
        """Short description shown on the settings screen."""
        parts = ", ".join(
            f"{value:+d} -> {direction}"
            for value, direction in sorted(self.directions.items())
        )
        return f"{self.axis} ({parts})"


@dataclass
class CaptureResult:
    """Outcome of recording a captured event."""

    #: "key" (mapped), "native" (d-pad) or "ignored".
    kind: str
    code: str = ""
    action: str = ""
    direction: str = ""
    moved_from: str = ""


class MappingDraft:
    """Editable view of the mapping of a single device."""

    def __init__(
        self,
        key: str,
        buttons: typing.Mapping[str, str] | None = None,
        tray: bool = False,
    ) -> None:
        self.key = key
        self.tray = tray
        self._codes: dict[str, list[str]] = {}
        self._native: dict[int, NativeEntry] = {}
        for code, action in (buttons or {}).items():
            self._codes.setdefault(action, []).append(code)

    @property
    def buttons(self) -> dict[str, str]:
        """The draft in the settings format (code -> action)."""
        result: dict[str, str] = {}
        for action, codes in self._codes.items():
            for code in codes:
                result[code] = action
        return result

    @property
    def native_entries(self) -> list[NativeEntry]:
        """D-pad axes detected while capturing."""
        return list(self._native.values())

    def codes_for(self, action: str) -> list[str]:
        """Codes mapped to an action."""
        return list(self._codes.get(action, []))

    def primary_code(self, action: str) -> str | None:
        """First code mapped to an action."""
        codes = self._codes.get(action, [])
        return codes[0] if codes else None

    def event_name(self, action: str) -> str:
        """evdev name of the code mapped to an action."""
        code = self.primary_code(action)
        if code is None:
            return ""
        return code_name(code)

    def add_code(self, code: str, action: str) -> str:
        """Map a code to an action.

        Returns the action the code belonged to before, when it was moved
        from another one (an empty string when nothing changed).
        """
        moved_from = ""
        for other_action, codes in list(self._codes.items()):
            if other_action == action or code not in codes:
                continue
            codes.remove(code)
            if not codes:
                del self._codes[other_action]
            moved_from = other_action

        codes = self._codes.setdefault(action, [])
        if code not in codes:
            codes.append(code)
        return moved_from

    def clear_action(self, action: str) -> list[str]:
        """Remove every code mapped to an action and return them."""
        return self._codes.pop(action, [])

    def record_event(self, event: InputEventProtocol, action: str) -> CaptureResult:
        """Record a captured event for an action."""
        direction = dpad_action(event)
        if direction:
            axis = event.code
            entry = self._native.setdefault(
                axis, NativeEntry(axis=axis_name(axis))
            )
            entry.directions[event.value] = direction
            return CaptureResult(
                kind="native", action=action, direction=direction
            )

        code = key_press_code(event)
        if code is None:
            return CaptureResult(kind="ignored", action=action)

        moved_from = self.add_code(code, action)
        return CaptureResult(
            kind="key",
            code=code,
            action=action,
            moved_from=moved_from,
        )
