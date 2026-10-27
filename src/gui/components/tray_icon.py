from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtWidgets import QSystemTrayIcon

from src.gui.components.context_menu import ContextMenu
from src.gui.icons.cache_loader import get_icon
from src.settings import Settings, get_settings

settings: Settings = get_settings()


# Classe para o ícone do tray
class TrayIcon(QSystemTrayIcon):
    tray_action = Signal(str)

    def __init__(
        self,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent=parent)
        self.settings = settings
        self.menu = ContextMenu()
        self.setIcon(get_icon(settings.tray.standby))
        self.setToolTip(settings.app_name)
        self._set_signals()
        self.setContextMenu(self.menu)
        self.setVisible(True)

    def _on_toggle_visibility(self) -> None:
        """Callback para alternar a visibilidade da interface."""
        self.tray_action.emit("toggle_view")

    def _on_exit(self) -> None:
        """Callback para fechar a aplicação."""
        self.tray_action.emit("close")

    def _on_settings(self) -> None:
        """Callback para abrir a tela de configuração."""
        self.tray_action.emit("settings")

    def _set_signals(self) -> None:
        self.activated.connect(self._handle_tray_click)

        if self.menu.change_visibility_action:
            self.menu.change_visibility_action.triggered.connect(
                self._on_toggle_visibility
            )

        if self.menu.settings_action:
            self.menu.settings_action.triggered.connect(self._on_settings)

        if self.menu.exit_action:
            self.menu.exit_action.triggered.connect(self._on_exit)

    @Slot(QSystemTrayIcon.ActivationReason)
    def _handle_tray_click(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == self.ActivationReason.Trigger:
            self.tray_action.emit("toggle_view")

    @Slot(str)
    def handler_switch_icon(self, reason: str) -> None:
        if self.settings:
            self.setIcon(get_icon(getattr(settings.tray, reason)))

    @Slot(str)
    def handle_connection_status(self, status: str) -> None:
        if self.settings:
            if status == "connected":
                self.setIcon(get_icon(self.settings.tray.connected))
            else:
                self.setIcon(get_icon(self.settings.tray.disconnected))
