"""Discovery and grouping of the input devices reported by the kernel.

The launcher only opens a device whose name matches a key of
``settings.mappings`` (compared by substring), so a remote that exposes four
interfaces has to be mapped with a single key that covers all of them. The
physical topology reported by evdev (``phys``) is what tells those interfaces
apart from other devices.
"""

import os
import typing
from dataclasses import dataclass, field

from evdev.device import InputDevice
from evdev.util import list_devices  # type: ignore[import]

from src.types.protocols.device import InputDeviceEvDevProtocol


@dataclass
class DeviceInfo:
    """An input device the kernel reports."""

    name: str
    path: str
    group: str
    device: InputDeviceEvDevProtocol


@dataclass
class DeviceGroup:
    """Every interface of the same physical device."""

    key: str
    devices: list[DeviceInfo] = field(default_factory=list[DeviceInfo])

    @property
    def names(self) -> list[str]:
        return [device.name for device in self.devices]

    @property
    def paths(self) -> list[str]:
        return [device.path for device in self.devices]


def group_key(device: InputDeviceEvDevProtocol) -> str:
    """Identifier of the physical device behind an input interface.

    ``phys`` carries the USB topology, so every interface of the same dongle
    ("123 COM Smart Control", "... Mouse", "... System Control") shares the
    same prefix. Devices without a usable topology (ALSA jacks, virtual
    devices) fall back to their own name.
    """
    phys = (device.phys or "").strip()
    base = phys.split("/input")[0].strip()
    if not base or base.upper() == "ALSA" or base.lower().startswith("alsa"):
        return f"name:{device.name}"
    return f"usb:{base}"


def family_key(names: list[str]) -> str:
    """Mapping key that covers every interface of a physical device.

    The launcher matches the mapping key against the device name by
    substring, so the shortest common prefix of the group is exactly what
    opens all of its interfaces at once.
    """
    unique = sorted(set(names))
    if len(unique) == 1:
        return unique[0]
    prefix = os.path.commonprefix(unique).rstrip()
    if prefix and all(prefix in name for name in unique):
        return prefix
    # The prefix is not usable: fall back to the first word of every name.
    words = [name.split(" ")[0] for name in unique]
    common = os.path.commonprefix(words).rstrip()
    return common or unique[0]


def open_devices() -> list[DeviceInfo]:
    """Every input device the kernel currently reports."""
    infos: list[DeviceInfo] = []
    for path in list_devices():
        try:
            device = typing.cast(InputDeviceEvDevProtocol, InputDevice(path))
        except OSError:
            continue
        infos.append(
            DeviceInfo(
                name=device.name,
                path=device.path,
                group=group_key(device),
                device=device,
            )
        )
    return infos


def discover_groups() -> list[DeviceGroup]:
    """Group the detected interfaces by physical device."""
    groups: dict[str, DeviceGroup] = {}
    for info in open_devices():
        group = groups.setdefault(info.group, DeviceGroup(key=info.group))
        group.devices.append(info)

    result: list[DeviceGroup] = []
    for group in groups.values():
        group.key = family_key(group.names)
        result.append(group)
    result.sort(key=lambda group: group.key.lower())
    return result
