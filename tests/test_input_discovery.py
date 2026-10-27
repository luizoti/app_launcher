import unittest
from unittest.mock import MagicMock

from src.input.discovery import DeviceGroup, DeviceInfo, family_key, group_key


def _device(name: str, phys: str) -> MagicMock:
    device = MagicMock()
    device.name = name
    device.phys = phys
    device.path = f"/dev/input/eventX ({name})"
    return device


class GroupKeyTest(unittest.TestCase):
    def test_interfaces_of_the_same_dongle_share_the_key(self) -> None:
        first = _device("123 COM Smart Control", "usb-0000:00:14.0-2/input0")
        second = _device(
            "123 COM Smart Control System Control",
            "usb-0000:00:14.0-2/input3",
        )
        self.assertEqual(group_key(first), group_key(second))

    def test_different_dongles_get_different_keys(self) -> None:
        first = _device("Keyboard", "usb-0000:00:14.0-2/input0")
        second = _device("Mouse", "usb-0000:00:14.0-3/input1")
        self.assertNotEqual(group_key(first), group_key(second))

    def test_device_without_topology_falls_back_to_the_name(self) -> None:
        device = _device("ALSA Jack", "")
        self.assertEqual(group_key(device), "name:ALSA Jack")

    def test_alsa_topology_falls_back_to_the_name(self) -> None:
        device = _device("ALSA Jack", "alsa/ALSA Jack")
        self.assertEqual(group_key(device), "name:ALSA Jack")


class FamilyKeyTest(unittest.TestCase):
    def test_a_single_name_is_its_own_key(self) -> None:
        self.assertEqual(family_key(["Keyboard"]), "Keyboard")

    def test_the_common_prefix_covers_every_interface(self) -> None:
        names = [
            "123 COM Smart Control",
            "123 COM Smart Control Mouse",
            "123 COM Smart Control System Control",
        ]
        key = family_key(names)
        for name in names:
            self.assertIn(key, name)

    def test_the_key_does_not_split_a_word(self) -> None:
        names = ["Rii Remote Keyboard", "Rii Remote Mouse"]
        key = family_key(names)
        self.assertEqual(key, "Rii Remote")

    def test_names_without_a_common_prefix(self) -> None:
        # Two interfaces with nothing in common cannot share a key: the
        # first name is used, the user can rename it on the settings screen.
        names = ["Keyboard", "Mouse"]
        key = family_key(names)
        self.assertIn(key, names)


class DeviceGroupTest(unittest.TestCase):
    def test_names_and_paths(self) -> None:
        group = DeviceGroup(key="123 COM Smart Control")
        group.devices.append(
            DeviceInfo(
                name="123 COM Smart Control",
                path="/dev/input/event4",
                group="usb:x",
                device=MagicMock(),
            )
        )
        self.assertEqual(group.names, ["123 COM Smart Control"])
        self.assertEqual(group.paths, ["/dev/input/event4"])


if __name__ == "__main__":
    unittest.main()
