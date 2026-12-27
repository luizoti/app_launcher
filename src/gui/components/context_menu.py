from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QMenu, QWidget

from src.version import get_version


class ContextMenu(QMenu):
    def __init__(
        self,
        parent: QWidget | None = None,
    ):
        super().__init__(parent=parent)
        self.change_visibility_action = self.addAction("Hide/Show")
        self.settings_action = self.addAction("Settings")
        self.addSeparator()
        self.version_action = self.addAction(get_version())
        self.version_action.setEnabled(False)
        self.addSeparator()
        self.exit_action = self.addAction("Exit")
        q_app_instance = QCoreApplication.instance()
        if q_app_instance:
            self.exit_action.triggered.connect(q_app_instance.quit)
