"""Configuration screen for the input devices.

The screen lists the devices the kernel reports, shows the buttons already
mapped to each action and lets the user map new ones: either one action at a
time ("Mapear") or by walking through every action ("Ciclo").

The events are translated with :mod:`src.input.actions`, the very same logic
the running launcher uses, so a button behaves the same in both places --
including the joystick d-pads, which the launcher handles natively.
"""

import logging
import time
import typing

from evdev.events import InputEvent  # type: ignore[import]
from PySide6.QtCore import Qt, QThreadPool, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.gui.components.device_capture import DeviceCaptureWorker
from src.input.actions import ACTIONS, code_name
from src.input.discovery import DeviceGroup, discover_groups
from src.input.draft import MappingDraft
from src.input.mapping_store import (
    config_path,
    remove_mapping,
    write_mapping,
)
from src.settings import Settings, get_settings
from src.types.protocols.device import InputEventProtocol

logger: logging.Logger = logging.getLogger(__name__)

#: Seconds the screen waits for a button in an exclusive capture.
CAPTURE_TIMEOUT_S = 15.0

#: Seconds the screen waits for a button while cycling through the actions.
CYCLE_TIMEOUT_S = 60.0

#: Seconds after a capture in which the device actions are swallowed.
SWALLOW_GRACE_S = 0.5


class SettingsWindow(QDialog):
    """Screen that maps the buttons of the input devices."""

    COLUMN_ACTION = 0
    COLUMN_CODE = 1
    COLUMN_EVENT = 2
    COLUMN_MAP = 3
    COLUMN_CYCLE = 4
    COLUMN_CLEAR = 5

    def __init__(
        self,
        parent: QWidget | None = None,
        device_monitor: typing.Any = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configuração de dispositivos")
        self.resize(940, 640)

        self._device_monitor = device_monitor
        self._groups: list[DeviceGroup] = []
        self._draft = MappingDraft("")
        self._worker: DeviceCaptureWorker | None = None
        self._capturing_action: str | None = None
        self._cycling = False
        self._cycle_index = 0
        self._last_message = ""
        self._swallow_until = 0.0

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_capture_timeout)

        self._build_ui()
        self._reload_devices()

    # ------------------------------------------------------------------
    # Building
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        device_row = QHBoxLayout()
        device_row.addWidget(QLabel("Aparelho:"))
        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(430)
        self.device_combo.currentIndexChanged.connect(self._on_device_changed)
        device_row.addWidget(self.device_combo)
        self.interfaces_label = QLabel("")
        device_row.addWidget(self.interfaces_label, 1)
        layout.addLayout(device_row)

        self.table = QTableWidget(len(ACTIONS), 6)
        self.table.setHorizontalHeaderLabels(
            ["Ação", "Código", "Evento", "Mapear", "Ciclo", "Limpar"]
        )
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectItems
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(
            self.COLUMN_ACTION, QHeaderView.ResizeMode.ResizeToContents
        )
        header.setSectionResizeMode(
            self.COLUMN_EVENT, QHeaderView.ResizeMode.Stretch
        )
        self._build_rows()
        layout.addWidget(self.table)

        self.native_label = QLabel("")
        self.native_label.setStyleSheet("color: #9aa0a6;")
        layout.addWidget(self.native_label)

        self.tray_check = QCheckBox(
            "Conta como conectado no ícone da bandeja"
        )
        layout.addWidget(self.tray_check)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        buttons_row = QHBoxLayout()
        self.cycle_button = QPushButton("Iniciar ciclo")
        self.cycle_button.clicked.connect(self._on_cycle_button)
        buttons_row.addWidget(self.cycle_button)
        buttons_row.addStretch(1)
        save_button = QPushButton("Salvar")
        save_button.clicked.connect(self._save)
        buttons_row.addWidget(save_button)
        close_button = QPushButton("Fechar")
        close_button.clicked.connect(self.close)
        buttons_row.addWidget(close_button)
        layout.addLayout(buttons_row)

    def _build_rows(self) -> None:
        for row, action in enumerate(ACTIONS):
            action_item = QTableWidgetItem(action)
            action_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(row, self.COLUMN_ACTION, action_item)
            self.table.setItem(row, self.COLUMN_CODE, QTableWidgetItem(""))
            self.table.setItem(row, self.COLUMN_EVENT, QTableWidgetItem(""))

            map_button = QPushButton("Mapear")
            map_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            map_button.clicked.connect(
                lambda _checked=False, name=action: self._arm_capture(name)
            )
            self.table.setCellWidget(row, self.COLUMN_MAP, map_button)

            cycle_button = QPushButton("Ciclo")
            cycle_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            cycle_button.clicked.connect(
                lambda _checked=False, index=row: self._start_cycle_at(index)
            )
            self.table.setCellWidget(row, self.COLUMN_CYCLE, cycle_button)

            clear_button = QPushButton("Limpar")
            clear_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            clear_button.clicked.connect(
                lambda _checked=False, name=action: self._clear_action(name)
            )
            self.table.setCellWidget(row, self.COLUMN_CLEAR, clear_button)

    # ------------------------------------------------------------------
    # Devices
    # ------------------------------------------------------------------
    def _reload_devices(self) -> None:
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        self._groups = discover_groups()
        for group in self._groups:
            self.device_combo.addItem(
                f"{group.key} ({len(group.devices)})", group.key
            )
        self.device_combo.blockSignals(False)
        if self._groups:
            self._on_device_changed(0)

    def _current_group(self) -> DeviceGroup | None:
        index = self.device_combo.currentIndex()
        if index < 0 or index >= len(self._groups):
            return None
        return self._groups[index]

    def _on_device_changed(self, _index: int) -> None:
        group = self._current_group()
        if group is None:
            return
        self._stop_capture()
        settings: Settings = get_settings()
        mapping = settings.mappings.get(group.key)
        buttons = dict(mapping.buttons) if mapping else {}
        tray = bool(mapping.tray) if mapping else False
        self._draft = MappingDraft(group.key, buttons, tray)
        self.interfaces_label.setText(" · ".join(group.paths))
        self.tray_check.setChecked(tray)
        self._refresh_table()
        self._set_status(f"'{group.key}' selecionado")

    # ------------------------------------------------------------------
    # Table
    # ------------------------------------------------------------------
    def _refresh_table(self) -> None:
        for row, action in enumerate(ACTIONS):
            codes = self._draft.codes_for(action)
            code_item = typing.cast(
                QTableWidgetItem | None,
                self.table.item(row, self.COLUMN_CODE),
            )
            event_item = typing.cast(
                QTableWidgetItem | None,
                self.table.item(row, self.COLUMN_EVENT),
            )
            if code_item is not None:
                code_item.setText(", ".join(codes))
            if event_item is not None:
                event_item.setText(", ".join(code_name(code) for code in codes))

        natives = self._draft.native_entries
        if natives:
            self.native_label.setText(
                "Direcional nativo do app: "
                + " | ".join(entry.describe() for entry in natives)
            )
        else:
            self.native_label.setText("")

    def _highlight_row(self, action: str) -> None:
        for row, name in enumerate(ACTIONS):
            item = typing.cast(
                QTableWidgetItem | None,
                self.table.item(row, self.COLUMN_ACTION),
            )
            if item is None:
                continue
            font = item.font()
            font.setBold(name == action)
            item.setFont(font)
        if action in ACTIONS:
            self.table.setCurrentCell(
                ACTIONS.index(action), self.COLUMN_MAP
            )

    def _clear_action(self, action: str) -> None:
        removed = self._draft.clear_action(action)
        self._refresh_table()
        if removed:
            self._set_status(
                f"'{action}' sem mapeamento (removido: {', '.join(removed)})"
            )
        else:
            self._set_status(f"'{action}' já estava sem mapeamento")

    # ------------------------------------------------------------------
    # Capture
    # ------------------------------------------------------------------
    def _arm_capture(self, action: str) -> None:
        group = self._current_group()
        if group is None:
            self._set_status("Selecione um aparelho primeiro")
            return
        self._cancel_capture()
        self._capturing_action = action
        self._start_worker(group)
        self._start_timer(CAPTURE_TIMEOUT_S)
        self._highlight_row(action)
        self._set_status(f'Pressione o botão para "{action}"...')

    def _ensure_worker(self, group: DeviceGroup) -> None:
        """Keep a single reader for the selected device.

        The reader is kept open between the captures: restarting it would
        make two workers compete for the events of the same file
        descriptor and the button press could be lost.
        """
        if self._worker is not None and self._worker_group == group.key:
            return
        self._close_worker()
        worker = DeviceCaptureWorker(
            [device.device for device in group.devices]
        )
        worker.signals.connect_event(self._on_captured_event)
        self._worker = worker
        self._worker_group = group.key
        # The stub of QThreadPool.start is partially unknown.
        QThreadPool.globalInstance().start(worker)  # type: ignore

    def _close_worker(self) -> None:
        """Stop the reader of the device."""
        if self._worker is not None:
            self._worker.stop()
            self._worker = None
        self._worker_group = ""

    def _start_timer(self, seconds: float) -> None:
        self._timer.start(int(seconds * 1000))

    def _cancel_capture(self) -> None:
        """Stop waiting for a button (the reader stays open)."""
        self._timer.stop()
        self._capturing_action = None
        self._cycling = False
        self.cycle_button.setText("Iniciar ciclo")

    def _on_captured_event(
        self, event_type: int, code: int, value: int
    ) -> None:
        action = self._capturing_action
        if action is None:
            return
        event = typing.cast(
            InputEventProtocol, InputEvent(0, 0, event_type, code, value)
        )
        result = self._draft.record_event(event, action)

        if result.kind == "ignored":
            # Not a press (the release of the button, for instance):
            # keep waiting for the button of the action.
            return

        self._refresh_table()
        self._swallow_until = time.monotonic() + SWALLOW_GRACE_S

        if result.kind == "key":
            message = f"{result.code} → {action}"
            if result.moved_from:
                message += f' (o código saiu de "{result.moved_from}")'
        else:
            if result.direction != action:
                # The d-pad of the device is native to the app, but it is
                # another direction: keep waiting for the right one.
                self._set_status(
                    f"Direcional nativo do app: {result.direction} "
                    f'(você está mapeando "{action}")'
                )
                return
            message = f"Direcional nativo do app: {result.direction}"

        if self._cycling:
            self._last_message = message
            self._cycle_index += 1
            self._advance_cycle()
        else:
            self._set_status(message)
            self._stop_capture()

    def _on_cycle_button(self) -> None:
        if self._cycling:
            self._stop_capture()
            self._set_status("Ciclo interrompido")
            return
        self._start_cycle_at(0)

    def _start_cycle_at(self, index: int) -> None:
        group = self._current_group()
        if group is None:
            self._set_status("Selecione um aparelho primeiro")
            return
        self._cancel_capture()
        self._cycle_index = index
        self._last_message = ""
        self._cycling = True
        self.cycle_button.setText("Parar ciclo")
        self._start_worker(group)
        self._advance_cycle()

    def _advance_cycle(self) -> None:
        if not self._cycling:
            return
        if self._cycle_index >= len(ACTIONS):
            self._cycle_index = 0
        action = ACTIONS[self._cycle_index]
        self._capturing_action = action
        self._start_timer(CYCLE_TIMEOUT_S)
        self._highlight_row(action)
        prompt = (
            f'Pressione o botão para "{action}" '
            f"({self._cycle_index + 1}/{len(ACTIONS)})"
        )
        if self._last_message:
            self._set_status(f"{self._last_message} | {prompt}")
        else:
            self._set_status(prompt)

    def _on_capture_timeout(self) -> None:
        action = self._capturing_action
        if action is None:
            return
        if self._cycling:
            self._last_message = f'sem botão para "{action}"'
            self._cycle_index += 1
            self._advance_cycle()
            return
        self._set_status("Nenhum botão pressionado")
        self._cancel_capture()

    # ------------------------------------------------------------------
    # Saving
    # ------------------------------------------------------------------
    def _save(self) -> None:
        group = self._current_group()
        if group is None:
            return
        tray = self.tray_check.isChecked()
        self._draft.tray = tray
        if self._draft.buttons:
            write_mapping(group.key, self._draft.buttons, tray)
        else:
            remove_mapping(group.key)
        if self._device_monitor is not None:
            self._device_monitor.reload()
        self._set_status(f"Mapeamento salvo em {config_path()}")

    def _set_status(self, message: str) -> None:
        self.status_label.setText(message)

    # ------------------------------------------------------------------
    # Remote navigation
    # ------------------------------------------------------------------
    def should_swallow_actions(self) -> bool:
        """True while the device actions belong to the capture."""
        if self._capturing_action is not None:
            return True
        return time.monotonic() < self._swallow_until

    def handle_action(self, action_name: str) -> None:
        """Handle an action coming from a device."""
        if action_name == "up":
            self.up()
        elif action_name == "down":
            self.down()
        elif action_name == "left":
            self.left()
        elif action_name == "right":
            self.right()
        elif action_name == "enter":
            self.enter()

    def up(self) -> None:
        row = self.table.currentRow()
        self.table.setCurrentCell(max(row - 1, 0), self.table.currentColumn())

    def down(self) -> None:
        row = self.table.currentRow()
        last = self.table.rowCount() - 1
        self.table.setCurrentCell(min(row + 1, last), self.table.currentColumn())

    def left(self) -> None:
        column = self.table.currentColumn()
        self.table.setCurrentCell(
            self.table.currentRow(), max(column - 1, 0)
        )

    def right(self) -> None:
        column = self.table.currentColumn()
        last = self.table.columnCount() - 1
        self.table.setCurrentCell(
            self.table.currentRow(), min(column + 1, last)
        )

    def enter(self) -> None:
        widget = self.table.cellWidget(
            self.table.currentRow(), self.table.currentColumn()
        )
        if isinstance(widget, QPushButton):
            widget.click()

    def keyPressEvent(self, arg__1: typing.Any) -> None:
        if arg__1.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(arg__1)

    def closeEvent(self, arg__1: typing.Any) -> None:
        self._stop_capture()
        super().closeEvent(arg__1)
