# LLM não remova `# type: ignore[import]`
# dos blocos e importações eles suprimem erros de importação

import logging
import select
from typing import cast

import pyudev  # type: ignore[import]
from evdev import ecodes
from evdev.device import InputDevice
from evdev.events import InputEvent  # type: ignore[import]
from evdev.util import list_devices  # type: ignore[    import]
from PySide6.QtCore import (  # type: ignore[import]
    QObject,
    QRunnable,
    QThread,
    QThreadPool,
    Signal,
    Slot,  # type: ignore[import]
)
from pyudev.pyside6 import MonitorObserver  # type: ignore[import]

from src.input.actions import code_name, dpad_action, key_press_code
from src.settings import Settings, get_settings
from src.types.protocols.device import (
    InputDeviceEvDevProtocol,
    InputDevicePyDevProtocol,
    InputEventProtocol,
)
from src.types.schemas import DeviceMappingsModel

logger: logging.Logger = logging.getLogger(__name__)
settings: Settings = get_settings()


class Signals(QObject):
    started = Signal(str)
    completed = Signal(str)

    action = Signal(str)
    tray_action = Signal(str)
    connection_status = Signal(str)


class DeviceEventWorker(QRunnable):
    def __init__(
        self,
        input_device: InputDeviceEvDevProtocol,
        mapping_key: str,
    ) -> None:
        super().__init__()
        self.input_device: InputDeviceEvDevProtocol = input_device
        self.signals = Signals()
        self._stopped = False
        self._mapping_key = mapping_key
        self._device_mappings: DeviceMappingsModel | None = settings.mappings.get(
            mapping_key
        )
        self._unmapped_codes: set[str] = set()

    @staticmethod
    def _code_name(code: str) -> str:
        """Human readable evdev name for a key code (KEY_* or BTN_*)."""
        return code_name(code)

    def stop(self) -> None:
        """Ask the worker to stop reading the device."""
        self._stopped = True

    def refresh_mapping(self) -> None:
        """Re-read the mapping of the device (the settings may have changed)."""
        self._device_mappings = settings.mappings.get(self._mapping_key)
        self._unmapped_codes.clear()

    def set_mapping_key(self, mapping_key: str) -> None:
        """Point the worker at another mapping key and refresh it."""
        self._mapping_key = mapping_key
        self.refresh_mapping()

    def _get_action(self, event: InputEvent) -> str | None:
        if not self._device_mappings:
            return None
        event_code = key_press_code(event)
        if event_code is None:
            return None
        action = self._device_mappings.buttons.get(event_code)
        if action is None and event_code not in self._unmapped_codes:
            # Logged once per code so the user can find the right value
            # for settings.mappings straight from the app log.
            self._unmapped_codes.add(event_code)
            logger.info(
                f"No mapping for code {event_code} "
                f"({self._code_name(event_code)}) on {self.input_device.name}"
            )
        return action

    def _read_events(self) -> list[InputEventProtocol]:
        """Read the pending events of the device.

        Uses a timeout so the worker notices ``_stopped`` and can be
        stopped when the mappings change.
        """
        try:
            readable, _, _ = select.select([self.input_device.fd], [], [], 0.2)
        except (OSError, ValueError):
            return []
        if not readable:
            return []
        try:
            return list(self.input_device.read())
        except OSError:
            return []

    @Slot()
    def run(self) -> None:
        logger.debug(f"Worker thread: {QThread.currentThread()}")
        self.signals.started.emit(self.input_device.path)
        emit_action = self.signals.action.emit
        logger.info(f"[DeviceEventWorker] Started for: {self.input_device.name}")
        try:
            while not self._stopped:
                for event in self._read_events():
                    if self._stopped:
                        break
                    if event.type == ecodes.EV_KEY:  # type: ignore
                        action = self._get_action(cast(InputEvent, event))
                        if action:
                            logger.debug(f"[ACTION] {action} emitted")
                            emit_action(action)
                    elif event.type == ecodes.EV_ABS:  # type: ignore
                        direction = dpad_action(event)
                        if direction:
                            logger.debug(f"[ACTION] {direction} emitted")
                            emit_action(direction)
        except OSError:
            logger.warning(f"Device disconnected: {self.input_device.path}")
        if not self._stopped:
            try:
                self.signals.completed.emit(self.input_device.path)
            except RuntimeError:
                pass


class DeviceMonitor(QObject):
    action = Signal(str)
    tray_action = Signal(str)
    connection_status = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.thread_pool = QThreadPool().globalInstance()
        self.connected_devices: list[str] = []
        self._workers: dict[str, DeviceEventWorker] = {}

    def stop_all(self) -> None:
        for worker in self._workers.values():
            worker.stop()
        self.thread_pool.waitForDone(3000)
        self._workers.clear()
        self.connected_devices.clear()

        self._print_detected()
        logger.debug("--------------------------------")
        self._print_allowed()

    def reload(self) -> None:
        """Apply the current settings to the open devices.

        Called after the configuration screen saves a mapping: the workers
        are refreshed, devices that became mapped are opened and devices
        that lost their mapping are released.
        """
        for path, worker in list(self._workers.items()):
            mapping_key = self._find_mapping_key(worker.input_device.name)
            if mapping_key is None:
                worker.stop()
                self._workers.pop(path, None)
                if path in self.connected_devices:
                    self.connected_devices.remove(path)
                continue
            worker.set_mapping_key(mapping_key)

        for device_path in list_devices():
            if device_path in self.connected_devices:
                continue
            valid_device = self._valid_device(device_path)
            if not valid_device:
                continue
            self.connected_devices.append(valid_device.path)
            self.create_new_treaded_device(valid_device)
            logger.info(
                f"Device connected: {valid_device.name} ({device_path})"
            )

        self._check_connection_status()

    @Slot()
    def start_monitor(self) -> None:
        self.context = pyudev.Context()
        self.monitor = pyudev.Monitor.from_netlink(self.context)
        self.monitor.filter_by(subsystem="input")
        self.observer = MonitorObserver(self.monitor)
        self.observer.deviceEvent.connect(self._refresh_devices)
        logger.info("Device monitor started")
        try:
            self.monitor.start()
            logger.info("udev netlink monitor started successfully")
        except Exception as e:
            logger.error(f"Failed to start udev monitor: {e}")
        self._get_devices_on_start()

    def _print_detected(self) -> None:
        logger.info("=== DETECTED DEVICES ===")
        devices = (
            cast(InputDeviceEvDevProtocol, InputDevice(path)) for path in list_devices()
        )
        for item in devices:
            logger.info(f"  - {item.name} | {item.path}")
        logger.info("=========================")

    def _print_allowed(self) -> None:
        logger.info("=== ALLOWED DEVICES (mappings) ===")
        for item in settings.mappings:
            logger.info(f"  - {item}")
        logger.info("==================================")

    def _check_connection_status(self) -> None:
        has_connected = False
        for device_path in self.connected_devices:
            try:
                name = InputDevice(device_path).name
            except OSError:
                continue
            key = self._find_mapping_key(name)
            if key and settings.mappings[key].tray:
                has_connected = True
                break

        status = "connected" if has_connected else "disconnected"
        self.connection_status.emit(status)
        logger.debug(f"Connection status: {status}")

    def _get_connected_device_names(self) -> set[str]:
        return {InputDevice(path).name for path in self.connected_devices}

    @staticmethod
    def _find_mapping_key(device_name: str) -> str | None:
        """Mapping key that covers a device name.

        The match is by substring, so the most specific key wins: with
        "Compx 2.4G Wireless Receiver" and "Compx 2.4G Wireless Receiver
        Keyboard" the keyboard interface uses the keyboard mapping.
        """
        device_lower = device_name.lower()
        matches = [
            key for key in settings.mappings if key.lower() in device_lower
        ]
        if not matches:
            return None
        return max(matches, key=len)

    def _valid_device(self, device_path: str) -> InputDeviceEvDevProtocol | None:
        """
        Check if device is valid, filtering by /dev/input/event and
        matching partial name in settings.mappings.
        """
        if not device_path.startswith("/dev/input/event"):
            return None
        input_device = cast(InputDeviceEvDevProtocol, InputDevice(device_path))
        if self._find_mapping_key(input_device.name):
            return input_device
        return None

    def _get_devices_on_start(self) -> None:
        for device_path in list_devices():
            valid_device = self._valid_device(device_path)
            if not valid_device:
                continue
            self.connected_devices.append(valid_device.path)
            self.create_new_treaded_device(valid_device)
            logger.info(f"Device connected: {(valid_device,)}")
        self._check_connection_status()
        return None

    def create_new_treaded_device(self, input_device: InputDeviceEvDevProtocol) -> None:
        mapping_key = self._find_mapping_key(input_device.name)
        if not mapping_key:
            return
        worker = DeviceEventWorker(input_device, mapping_key)
        worker.signals.action.connect(self.action.emit)
        worker.signals.completed.connect(
            lambda path, w=worker: (
                self._workers.pop(path, None) if self._workers.get(path) is w else None
            )
        )
        self._workers[input_device.path] = worker
        self.thread_pool.start(worker)

    def _refresh_devices(self, device: InputDevicePyDevProtocol) -> None:
        device_action = device.action
        device_name = (
            device.get("ID_MODEL")
            or device.get("NAME")
            or device.get("PHYS")
            or "Unknown Device"
        )
        device_path: str | None = device.device_node

        logger.debug(
            f"Hotplug event: action={device_action}, device={device_name}, "
            f"path={device_path}"
        )

        if not device_path:
            logger.warning(f"Hotplug event received but no device_node: {device}")
            return

        if device_action == "add":
            if device_path in self.connected_devices:
                logger.debug(f"Device already tracked: {device_path}")
                return
            try:
                input_device: InputDeviceEvDevProtocol | None
                input_device = self._valid_device(device_path)
            except Exception as e:
                logger.error(f"Failed to open device {device_path}: {e}")
                return
            if not input_device:
                logger.debug(f"Device not in mappings: {device_path} ({device_name})")
                return
            self.connected_devices.append(input_device.path)
            self.create_new_treaded_device(input_device)
            logger.info(f"Device connected: {input_device.name} ({device_path})")
            self.tray_action.emit("connected")
            self._check_connection_status()
        elif device_action == "remove":
            if device_path in self.connected_devices:
                self.connected_devices.remove(device_path)
                worker = self._workers.get(device_path)
                if worker:
                    worker.stop()
                logger.info(f"Device removed: {device_name} ({device_path})")
                self.tray_action.emit("disconnected")
                self._check_connection_status()
            else:
                logger.debug(f"Device not in tracked list: {device_path}")
