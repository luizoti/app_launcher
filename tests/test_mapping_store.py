import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.input.mapping_store import (
    apply_to_settings,
    config_path,
    load_config,
    read_mapping,
    remove_mapping,
    save_config,
    write_mapping,
)


class MappingStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.config_dir = Path(self._tmp.name)
        self.settings_patcher = patch(
            "src.input.mapping_store.get_settings"
        )
        self.settings = self.settings_patcher.start().return_value
        self.settings.mappings = {}
        self.dir_patcher = patch(
            "src.input.mapping_store.get_config_directory",
            return_value=self.config_dir,
        )
        self.dir_patcher.start()

    def tearDown(self) -> None:
        self.dir_patcher.stop()
        self.settings_patcher.stop()
        self._tmp.cleanup()

    def _write_file(self, data: dict[str, object]) -> None:
        self.config_dir.joinpath("settings.json").write_text(
            json.dumps(data, indent=2)
        )

    def test_config_path_points_to_the_settings_file(self) -> None:
        self.assertEqual(
            config_path(), self.config_dir.joinpath("settings.json")
        )

    def test_load_config_of_a_missing_file(self) -> None:
        self.assertEqual(load_config(), {})

    def test_save_config_keeps_a_backup(self) -> None:
        self._write_file({"apps": {}})
        save_config({"apps": {}, "mappings": {}})
        backup = self.config_dir.joinpath("settings.json.bak")
        self.assertTrue(backup.exists())
        self.assertEqual(json.loads(backup.read_text()), {"apps": {}})

    def test_write_mapping_creates_the_entry(self) -> None:
        self._write_file({"apps": {"kodi": {}}})
        write_mapping("123 COM Smart Control", {"142": "toggle_view"}, True)
        data = json.loads(config_path().read_text())
        self.assertEqual(
            data["mappings"]["123 COM Smart Control"],
            {"buttons": {"142": "toggle_view"}, "tray": True},
        )
        # The other sections are preserved.
        self.assertIn("apps", data)

    def test_write_mapping_merges_with_the_existing_entry(self) -> None:
        self._write_file(
            {
                "mappings": {
                    "123 COM Smart Control": {
                        "buttons": {"142": "toggle_view"},
                        "tray": True,
                    }
                }
            }
        )
        write_mapping("123 COM Smart Control", {"172": "enter"}, False)
        entry = json.loads(config_path().read_text())["mappings"][
            "123 COM Smart Control"
        ]
        self.assertEqual(entry["buttons"], {"172": "enter"})
        self.assertFalse(entry["tray"])

    def test_write_mapping_updates_the_running_settings(self) -> None:
        write_mapping("123 COM Smart Control", {"142": "toggle_view"}, True)
        self.assertIn("123 COM Smart Control", self.settings.mappings)
        mapping = self.settings.mappings["123 COM Smart Control"]
        self.assertEqual(mapping.buttons, {"142": "toggle_view"})
        self.assertTrue(mapping.tray)

    def test_read_mapping(self) -> None:
        self._write_file(
            {
                "mappings": {
                    "123 COM Smart Control": {
                        "buttons": {"142": "toggle_view"},
                        "tray": True,
                    }
                }
            }
        )
        buttons, tray = read_mapping("123 COM Smart Control")
        self.assertEqual(buttons, {"142": "toggle_view"})
        self.assertTrue(tray)

    def test_read_mapping_of_an_unknown_key(self) -> None:
        self._write_file({"mappings": {}})
        buttons, tray = read_mapping("nothing")
        self.assertEqual(buttons, {})
        self.assertFalse(tray)

    def test_remove_mapping(self) -> None:
        self._write_file(
            {
                "mappings": {
                    "123 COM Smart Control": {
                        "buttons": {"142": "toggle_view"},
                        "tray": True,
                    },
                    "other": {"buttons": {}, "tray": False},
                }
            }
        )
        remove_mapping("123 COM Smart Control")
        data = json.loads(config_path().read_text())
        self.assertNotIn("123 COM Smart Control", data["mappings"])
        self.assertIn("other", data["mappings"])
        self.assertNotIn("123 COM Smart Control", self.settings.mappings)

    def test_apply_to_settings_removes_an_empty_mapping(self) -> None:
        apply_to_settings("123 COM Smart Control", {"142": "toggle_view"}, True)
        self.assertIn("123 COM Smart Control", self.settings.mappings)
        apply_to_settings("123 COM Smart Control", {}, False)
        self.assertNotIn("123 COM Smart Control", self.settings.mappings)


if __name__ == "__main__":
    unittest.main()
