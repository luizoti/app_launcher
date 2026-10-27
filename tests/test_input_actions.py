import unittest
from unittest.mock import MagicMock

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


def _event(event_type: int, code: int, value: int) -> MagicMock:
    """A fake evdev event."""
    event = MagicMock()
    event.type = event_type
    event.code = code
    event.value = value
    event.sec = 0
    event.usec = 0
    return event


class ActionsTest(unittest.TestCase):
    def test_actions_are_the_ones_the_launcher_understands(self) -> None:
        self.assertEqual(
            ACTIONS, ("up", "down", "left", "right", "enter", "toggle_view")
        )

    def test_key_press_code_of_a_press(self) -> None:
        self.assertEqual(key_press_code(_event(1, 142, 1)), "142")

    def test_key_press_code_ignores_the_release(self) -> None:
        self.assertIsNone(key_press_code(_event(1, 142, 0)))

    def test_key_press_code_ignores_the_repeat(self) -> None:
        self.assertIsNone(key_press_code(_event(1, 142, 2)))

    def test_is_key_press(self) -> None:
        self.assertTrue(is_key_press(_event(1, 30, 1)))
        self.assertFalse(is_key_press(_event(1, 30, 0)))

    def test_key_action_uses_the_mapping(self) -> None:
        buttons = {"142": "toggle_view"}
        self.assertEqual(key_action(_event(1, 142, 1), buttons), "toggle_view")

    def test_key_action_without_mapping(self) -> None:
        self.assertIsNone(key_action(_event(1, 142, 1), {}))

    def test_dpad_action_of_the_hat_axes(self) -> None:
        self.assertEqual(dpad_action(_event(3, 16, -1)), "left")
        self.assertEqual(dpad_action(_event(3, 16, 1)), "right")
        self.assertEqual(dpad_action(_event(3, 17, -1)), "up")
        self.assertEqual(dpad_action(_event(3, 17, 1)), "down")

    def test_dpad_action_of_a_neutral_hat(self) -> None:
        self.assertIsNone(dpad_action(_event(3, 16, 0)))

    def test_dpad_action_of_another_axis(self) -> None:
        self.assertIsNone(dpad_action(_event(3, 0, 5)))

    def test_dpad_action_of_a_key(self) -> None:
        self.assertIsNone(dpad_action(_event(1, 142, 1)))

    def test_action_for_event_of_a_key(self) -> None:
        buttons = {"142": "toggle_view"}
        self.assertEqual(
            action_for_event(_event(1, 142, 1), buttons), "toggle_view"
        )

    def test_action_for_event_of_a_dpad(self) -> None:
        self.assertEqual(action_for_event(_event(3, 17, -1), {}), "up")

    def test_action_for_event_of_an_unrelated_event(self) -> None:
        self.assertIsNone(action_for_event(_event(2, 8, 5), {}))

    def test_dpad_directions_cover_the_four_directions(self) -> None:
        directions: set[str] = set()
        for values in DPAD_DIRECTIONS.values():
            directions.update(values.values())
        self.assertEqual(directions, {"up", "down", "left", "right"})

    def test_code_name_of_a_key(self) -> None:
        self.assertEqual(code_name("142"), "KEY_SLEEP")

    def test_code_name_of_an_unknown_code(self) -> None:
        self.assertEqual(code_name("999999"), "?")

    def test_axis_name_of_the_hat_axis(self) -> None:
        self.assertEqual(axis_name(17), "ABS_HAT0Y")


if __name__ == "__main__":
    unittest.main()
