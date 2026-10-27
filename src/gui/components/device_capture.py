"""Background reader used by the device configuration screen.

The launcher only reads the devices that are already mapped, but the
configuration screen needs the raw events of any device, including the ones
that are not mapped yet.
"""

import logging
import select
import typing

from PySide6.QtCore import QObject, QRunnable, Signal

from src.types.protocols.device import InputDeviceEvDevProtocol

logger: logging.Logger = logging.getLogger(__name__)


class CaptureSignals(QObject):
    """Signals emitted by :class:`DeviceCaptureWorker`."""

    #: Event type, code and value of a captured event.
    event_captured = Signal(int, int, int)

    def emit_event(self, event_type: int, code: int, value: int) -> None:
        """Emit a captured event."""
        self.event_captured.emit(event_type, code, value)

    def connect_event(
        self, callback: typing.Callable[[int, int, int], None]
    ) -> None:
        """Connect a callback to the captured event signal."""
        self.event_captured.connect(callback)


class DeviceCaptureWorker(QRunnable):
    """Reads the events of a device group in the background."""

    def __init__(self, devices: list[InputDeviceEvDevProtocol]) -> None:
        super().__init__()
        self.signals = CaptureSignals()
        self._devices = devices
        self._stopped = False

    def stop(self) -> None:
        """Ask the worker to stop reading."""
        self._stopped = True

    def run(self) -> None:
        handles: dict[int, InputDeviceEvDevProtocol] = {}
        for device in self._devices:
            try:
                handles[device.fd] = device
            except OSError:
                continue

        while not self._stopped and handles:
            try:
                readable, _, _ = select.select(list(handles), [], [], 0.2)
            except (OSError, ValueError):
                break
            for fd in readable:
                device = handles[fd]
                try:
                    events = list(device.read())
                except OSError:
                    continue
                for event in events:
                    if self._stopped:
                        break
                    self.signals.emit_event(
                        event.type, event.code, event.value
                    )
