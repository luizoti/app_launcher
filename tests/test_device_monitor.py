"""Tests for :class:`src.gui.components.device_monitor.DeviceEventWorker`.

The worker translates evdev events into launcher actions using the button
mapping from the settings. Codes without a mapping are reported once per
code so the correct value can be copied from the app log into
``settings.mappings``.
"""

import typing
import unittest
from unittest.mock import MagicMock, patch

from evdev import ecodes

from src.gui.components.device_monitor import DeviceEventWorker
from src.types.schemas import DeviceMappingsModel


class _FakeDevice:
    """Minimal stand-in for the parts of InputDevice used by the worker."""

    def __init__(self, name: str = "Compx 2.4G Wireless Receiver Keyboard") -> None:
        self.name = name
        self.path = "/dev/input/event7"


def _event(code: int, value: int = 1) -> MagicMock:
    event = MagicMock()
    event.code = code
    event.value = value
    event.type = ecodes.EV_KEY  # type: ignore[attr-defined]
    return event


def _worker(buttons: dict[str, str]) -> DeviceEventWorker:
    device = typing.cast(typing.Any, _FakeDevice())
    worker = DeviceEventWorker.__new__(DeviceEventWorker)
    worker.input_device = device
    worker._device_mappings = DeviceMappingsModel(  # type: ignore[reportPrivateUsage]
        buttons=buttons, tray=True
    )
    worker._unmapped_codes = set()  # type: ignore[reportPrivateUsage]
    return worker


class TestCodeName(unittest.TestCase):
    def test_known_key_code(self) -> None:
        name = DeviceEventWorker._code_name("28")  # type: ignore[reportPrivateUsage]
        self.assertEqual(name, "KEY_ENTER")

    def test_known_button_code(self) -> None:
        name = DeviceEventWorker._code_name("272")  # type: ignore[reportPrivateUsage]
        self.assertEqual(name, "BTN_LEFT")

    def test_unknown_code(self) -> None:
        name = DeviceEventWorker._code_name("9999")  # type: ignore[reportPrivateUsage]
        self.assertEqual(name, "?")


class TestGetAction(unittest.TestCase):
    def _get_action(
        self, worker: DeviceEventWorker, event: MagicMock
    ) -> str | None:
        return worker._get_action(event)  # type: ignore[reportPrivateUsage]

    def test_mapped_code_returns_action(self) -> None:
        worker = _worker({"28": "enter"})
        self.assertEqual(self._get_action(worker, _event(28)), "enter")

    def test_unmapped_code_returns_none(self) -> None:
        worker = _worker({"28": "enter"})
        self.assertIsNone(self._get_action(worker, _event(172)))

    def test_release_event_is_ignored(self) -> None:
        worker = _worker({"28": "enter"})
        self.assertIsNone(self._get_action(worker, _event(28, value=0)))

    def test_unmapped_code_is_logged_once(self) -> None:
        worker = _worker({"28": "enter"})
        with self.assertLogs("src.gui.components.device_monitor", level="INFO") as logs:
            self._get_action(worker, _event(172))
            self._get_action(worker, _event(172))
        unmapped = [line for line in logs.output if "No mapping" in line]
        self.assertEqual(len(unmapped), 1)
        self.assertIn("172", unmapped[0])
        self.assertIn("KEY_HOMEPAGE", unmapped[0])

    def test_mapped_code_is_not_logged(self) -> None:
        worker = _worker({"28": "enter"})
        with patch("src.gui.components.device_monitor.logger") as mock_logger:
            self._get_action(worker, _event(28))
        mock_logger.info.assert_not_called()

    def test_worker_without_mapping_ignores_events(self) -> None:
        worker = _worker({})
        worker._device_mappings = None  # type: ignore[reportPrivateUsage]
        self.assertIsNone(self._get_action(worker, _event(28)))


if __name__ == "__main__":
    unittest.main()
