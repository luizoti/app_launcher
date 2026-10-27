import logging

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFont, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QVBoxLayout,
    QWidget,
)

from src.gui.action_manager import ActionManager
from src.gui.centralized_resolution import CentralizedAppResolution
from src.gui.components.custom_button import CustomButton
from src.gui.components.device_monitor import DeviceMonitor
from src.gui.components.grid import AppGrid
from src.gui.components.settings_window import SettingsWindow
from src.gui.components.tray_icon import TrayIcon
from src.gui.icons.cache_loader import get_icon
from src.instance import destroy_pid_file
from src.settings import Settings, get_settings
from src.types.schemas import AppsModel, WindowMode
from src.version import get_version

logger: logging.Logger = logging.getLogger(__name__)
settings: Settings = get_settings()


class AppMainWindow(QMainWindow, ActionManager):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowIcon(get_icon(settings.tray.standby))
        self._apply_window_mode(settings.window.window_mode)
        self.app_grid = AppGrid(row_limit=settings.window.apps_per_row)
        self.info_label = QLabel("Select an app")
        self.info_label.setFont(QFont("Arial", 12, weight=QFont.Weight.Bold))

        app_version = get_version()
        self.version_label = QLabel(app_version)
        self.version_label.setFont(QFont("Arial", 7))
        self.version_label.setStyleSheet("color: #7a7f87;")
        self.version_label.setToolTip(f"App Launcher {app_version}")

        self.setWindowTitle("Application Launcher")
        self.setFixedSize(
            settings.window.width,
            settings.window.height,
        )

        self.tray_icon = TrayIcon(parent=self)
        self.device_monitor_worker = DeviceMonitor()
        self.settings_window: SettingsWindow | None = None

        self._init_ui()
        logger.info("Starting AppLauncher interface")
        self._set_on_center()
        self.tray_icon.show()

        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor("#202326"))
        self.setPalette(palette)
        self.setAutoFillBackground(True)

        self._set_signals()
        self.device_monitor_worker.start_monitor()

        self._setup_tab_shortcut()
        app_instance = QApplication.instance()
        if app_instance:
            app_instance.aboutToQuit.connect(self._on_about_to_quit)

    def _setup_tab_shortcut(self) -> None:
        shortcut = QShortcut(QKeySequence(Qt.Key.Key_Tab), self)
        shortcut.activated.connect(self._cycle_window_mode)

    def _set_signals(self) -> None:
        self.tray_icon.tray_action.connect(self._tray_handler)

        self.device_monitor_worker.tray_action.connect(
            self.tray_icon.handler_switch_icon
        )

        self.device_monitor_worker.connection_status.connect(
            self.tray_icon.handle_connection_status
        )

        self.device_monitor_worker.action.connect(self.action_handler)

    def _tray_handler(self, action_name: str) -> None:
        if action_name == "toggle_view":
            self.toggle_view()
        elif action_name == "settings":
            self._open_settings()

    def _set_on_center(self) -> None:
        self.move(CentralizedAppResolution(app=self).centralized_resolution())

    def _get_apps_list(self) -> dict[str, AppsModel]:
        return settings.apps

    def _open_settings(self) -> None:
        """Show the device configuration screen."""
        if self.settings_window is None:
            self.settings_window = SettingsWindow(
                parent=self,
                device_monitor=self.device_monitor_worker,
            )
        self.settings_window.show()
        self.settings_window.raise_()
        self.settings_window.activateWindow()

    def _change_label_text(self, new_text: str) -> None:
        self.info_label.setText(new_text.capitalize())

    def _init_ui(self) -> None:
        central_widget = QWidget(self)
        main_layout = QVBoxLayout()

        created_app_grid: QGridLayout = self.app_grid.plot_app_grid(
            apps=self._get_apps_list(),
            label_changer=self._change_label_text,
            hide_window=self.hide,
        )

        main_layout.addLayout(created_app_grid)
        main_layout.setAlignment(created_app_grid, Qt.AlignmentFlag.AlignCenter)

        config_layout = QHBoxLayout()
        config_layout.setContentsMargins(8, 0, 0, 4)

        config_button = CustomButton(
            name="Settings", size=(48, 48), icon_size=QSize(40, 40)
        )
        config_button.no_animation()
        config_button.focused_change_label.connect(self._change_label_text)
        config_button.setIcon(get_icon(settings.menu.settings))
        config_button.clicked.connect(self._open_settings)

        hide_button = CustomButton(name="Hide", size=(48, 48), icon_size=QSize(40, 40))
        hide_button.no_animation()
        hide_button.setIcon(get_icon(settings.menu.hide))
        hide_button.clicked.connect(self.hide)

        self.info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # canto inferior esquerdo
        config_layout.addWidget(
            self.version_label,
            alignment=Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        )
        config_layout.addStretch(1)

        config_layout.addWidget(self.info_label)

        # stretch após o nome mantém o info_label no centro geométrico da
        # janela, mesmo com a versão à esquerda e os botões à direita
        config_layout.addStretch(1)

        config_layout.addWidget(hide_button)
        config_layout.addWidget(config_button)

        main_layout.addLayout(config_layout)

        central_widget.setLayout(main_layout)
        self.setCentralWidget(central_widget)

    def show_ui(self) -> None:
        self.setVisible(True)
        return None

    def toggle_view(self) -> None:
        if self.isVisible():
            self.setVisible(False)
            return None
        self.setVisible(True)
        return None

    def action_handler(self, action_name: str) -> None:
        logger.debug(f"action_handler: {action_name}")

        settings_window = self.settings_window
        if settings_window is not None and settings_window.isVisible():
            # While a button is being captured the actions of the device
            # belong to the capture and must not navigate the launcher.
            if settings_window.should_swallow_actions():
                return
            if action_name == "toggle_view":
                settings_window.close()
                return
            settings_window.handle_action(action_name)
            return

        # "toggle_view" nunca e bloqueado: esconder/mostrar o launcher nao tem
        # relacao com `block_if_running` (que existe para nao abrir um app que
        # ja esta rodando). O caminho da tray (_tray_handler) tambem nao
        # bloqueia, entao os dois caminhos precisam ter o mesmo comportamento.
        if action_name == "toggle_view":
            self.toggle_view()
            return

        if ActionManager._is_blocked():
            logger.debug(f"action_handler: blocked ({action_name})")
            return

        if not self.isVisible():
            logger.debug(f"action_handler: not visible ({action_name})")
            return

        method = getattr(self.app_grid, action_name, None)
        if callable(method):
            method()
        else:
            logger.debug(f"action_handler: no method {action_name}")

    def _apply_window_mode(self, mode: WindowMode | None = None) -> None:
        mode = mode or settings.window.window_mode

        if mode == WindowMode.BORDERLESS:
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
            )
            self.setFixedSize(settings.window.width, settings.window.height)
        elif mode == WindowMode.MAXIMIZED:
            self.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint)
            self.showMaximized()
        elif mode == WindowMode.FULLSCREEN:
            self.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint)
            self.showFullScreen()

        self.show()

    def _cycle_window_mode(self) -> None:
        if not self.isVisible():
            return

        modes = list(WindowMode)
        current = modes.index(settings.window.window_mode)
        next_mode = modes[(current + 1) % len(modes)]
        settings.window.window_mode = next_mode
        self._apply_window_mode(next_mode)
        logger.info(f"Window mode changed to: {next_mode.value}")

    def _on_about_to_quit(self) -> None:
        self.device_monitor_worker.stop_all()
        destroy_pid_file()
