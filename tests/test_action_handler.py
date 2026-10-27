"""Tests for the action dispatch in :class:`src.gui.app.AppMainWindow`.

The keyboard/gamepad path (``action_handler``) and the tray path
(``_tray_handler``) must behave the same way for ``toggle_view``:
hiding/showing the launcher is never blocked by ``block_if_running``.
"""

import typing
import unittest
from unittest.mock import MagicMock, patch

from src.gui.app import AppMainWindow


class _FakeWindow:
    """Minimal stand-in for the parts of AppMainWindow used by the handler."""

    def __init__(self, visible: bool = True) -> None:
        self._visible = visible
        self.toggled = 0
        self.app_grid = MagicMock()
        self.settings_window = None

    def isVisible(self) -> bool:
        return self._visible

    def setVisible(self, visible: bool) -> None:
        self._visible = visible

    def toggle_view(self) -> None:
        self.toggled += 1
        self._visible = not self._visible


class TestActionHandler(unittest.TestCase):
    def _handler(self, window: _FakeWindow) -> typing.Callable[[str], None]:
        """Build a bound ``action_handler`` over a fake window."""
        return typing.cast(
            typing.Callable[[str], None],
            AppMainWindow.action_handler.__get__(window),
        )

    @patch("src.gui.app.ActionManager._is_blocked", return_value=True)
    def test_toggle_view_is_not_blocked(self, mock_blocked: MagicMock) -> None:
        window = _FakeWindow(visible=True)
        self._handler(window)("toggle_view")
        self.assertEqual(window.toggled, 1)
        self.assertFalse(window.isVisible())

    @patch("src.gui.app.ActionManager._is_blocked", return_value=True)
    def test_toggle_view_is_not_blocked_while_hidden(
        self, mock_blocked: MagicMock
    ) -> None:
        window = _FakeWindow(visible=False)
        self._handler(window)("toggle_view")
        self.assertEqual(window.toggled, 1)
        self.assertTrue(window.isVisible())

    @patch("src.gui.app.ActionManager._is_blocked", return_value=True)
    def test_other_actions_are_still_blocked(self, mock_blocked: MagicMock) -> None:
        window = _FakeWindow(visible=True)
        self._handler(window)("enter")
        window.app_grid.enter.assert_not_called()

    @patch("src.gui.app.ActionManager._is_blocked", return_value=False)
    def test_other_actions_reach_the_grid(self, mock_blocked: MagicMock) -> None:
        window = _FakeWindow(visible=True)
        self._handler(window)("enter")
        window.app_grid.enter.assert_called_once()

    @patch("src.gui.app.ActionManager._is_blocked", return_value=False)
    def test_hidden_window_ignores_navigation(self, mock_blocked: MagicMock) -> None:
        window = _FakeWindow(visible=False)
        self._handler(window)("enter")
        window.app_grid.enter.assert_not_called()


class TestTrayHandler(unittest.TestCase):
    def _handler(self, window: _FakeWindow) -> typing.Callable[[str], None]:
        return typing.cast(
            typing.Callable[[str], None],
            AppMainWindow._tray_handler.__get__(window),  # type: ignore[reportPrivateUsage]
        )

    @patch("src.gui.app.ActionManager._is_blocked", return_value=True)
    def test_tray_toggle_view_ignores_block(self, mock_blocked: MagicMock) -> None:
        window = _FakeWindow(visible=True)
        self._handler(window)("toggle_view")
        self.assertEqual(window.toggled, 1)
        self.assertFalse(window.isVisible())


if __name__ == "__main__":
    unittest.main()
