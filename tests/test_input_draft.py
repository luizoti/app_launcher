import unittest
from unittest.mock import MagicMock

from src.input.draft import MappingDraft


def _key_event(code: int, value: int = 1) -> MagicMock:
    event = MagicMock()
    event.type = 1
    event.code = code
    event.value = value
    event.sec = 0
    event.usec = 0
    return event


def _abs_event(code: int, value: int) -> MagicMock:
    event = MagicMock()
    event.type = 3
    event.code = code
    event.value = value
    event.sec = 0
    event.usec = 0
    return event


class MappingDraftTest(unittest.TestCase):
    def test_an_empty_draft(self) -> None:
        draft = MappingDraft("123 COM Smart Control")
        self.assertEqual(draft.buttons, {})
        self.assertEqual(draft.codes_for("up"), [])

    def test_the_buttons_keep_the_settings_format(self) -> None:
        draft = MappingDraft(
            "123 COM Smart Control", {"142": "toggle_view", "172": "toggle_view"}
        )
        self.assertEqual(
            draft.buttons, {"142": "toggle_view", "172": "toggle_view"}
        )
        self.assertEqual(draft.codes_for("toggle_view"), ["142", "172"])

    def test_add_code_maps_the_code(self) -> None:
        draft = MappingDraft("device")
        draft.add_code("142", "toggle_view")
        self.assertEqual(draft.buttons, {"142": "toggle_view"})

    def test_add_code_is_idempotent(self) -> None:
        draft = MappingDraft("device")
        draft.add_code("142", "toggle_view")
        draft.add_code("142", "toggle_view")
        self.assertEqual(draft.codes_for("toggle_view"), ["142"])

    def test_add_code_moves_the_code_from_another_action(self) -> None:
        draft = MappingDraft("device", {"142": "toggle_view"})
        moved_from = draft.add_code("142", "enter")
        self.assertEqual(moved_from, "toggle_view")
        self.assertEqual(draft.buttons, {"142": "enter"})
        self.assertEqual(draft.codes_for("toggle_view"), [])

    def test_add_code_keeps_the_other_codes_of_the_action(self) -> None:
        draft = MappingDraft("device", {"142": "toggle_view"})
        draft.add_code("172", "toggle_view")
        self.assertEqual(
            draft.codes_for("toggle_view"), ["142", "172"]
        )

    def test_clear_action(self) -> None:
        draft = MappingDraft("device", {"142": "toggle_view"})
        removed = draft.clear_action("toggle_view")
        self.assertEqual(removed, ["142"])
        self.assertEqual(draft.buttons, {})

    def test_clear_action_of_an_unmapped_action(self) -> None:
        draft = MappingDraft("device")
        self.assertEqual(draft.clear_action("up"), [])

    def test_event_name(self) -> None:
        draft = MappingDraft("device", {"142": "toggle_view"})
        self.assertEqual(draft.event_name("toggle_view"), "KEY_SLEEP")
        self.assertEqual(draft.event_name("up"), "")

    def test_record_event_maps_the_key(self) -> None:
        draft = MappingDraft("device")
        result = draft.record_event(_key_event(142), "toggle_view")
        self.assertEqual(result.kind, "key")
        self.assertEqual(result.code, "142")
        self.assertEqual(result.action, "toggle_view")
        self.assertEqual(draft.buttons, {"142": "toggle_view"})

    def test_record_event_ignores_the_release(self) -> None:
        draft = MappingDraft("device")
        result = draft.record_event(_key_event(142, value=0), "toggle_view")
        self.assertEqual(result.kind, "ignored")
        self.assertEqual(draft.buttons, {})

    def test_record_event_reports_the_dpad_as_native(self) -> None:
        draft = MappingDraft("device")
        result = draft.record_event(_abs_event(17, -1), "up")
        self.assertEqual(result.kind, "native")
        self.assertEqual(result.direction, "up")
        # The native d-pad is not stored in the buttons.
        self.assertEqual(draft.buttons, {})
        self.assertEqual(len(draft.native_entries), 1)
        self.assertIn("ABS_HAT0Y", draft.native_entries[0].describe())

    def test_record_event_reports_the_moved_code(self) -> None:
        draft = MappingDraft("device", {"142": "toggle_view"})
        result = draft.record_event(_key_event(142), "enter")
        self.assertEqual(result.kind, "key")
        self.assertEqual(result.moved_from, "toggle_view")


if __name__ == "__main__":
    unittest.main()
