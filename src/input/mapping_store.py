"""Read and write the device mappings stored in the settings file.

The settings file is the source of truth for ``settings.mappings``; the
running app reads it on start. The configuration screen writes it back and
updates the in-memory settings so a new mapping works without a restart.
"""

import json
import logging
import shutil
import typing
from pathlib import Path

from src.settings import (
    CONFIG_FILE_NAME,
    Settings,
    get_config_directory,
    get_settings,
)
from src.types.schemas import DeviceMappingsModel

logger: logging.Logger = logging.getLogger(__name__)


def config_path() -> Path:
    """Path of the user settings file."""
    return get_config_directory().joinpath(CONFIG_FILE_NAME)


def load_config() -> dict[str, typing.Any]:
    """Raw content of the settings file."""
    path = config_path()
    if not path.exists():
        return {}
    try:
        with open(path) as config:
            data = json.load(config)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error(f"Could not read {path}: {exc}")
        return {}
    if not isinstance(data, dict):
        return {}
    return typing.cast(dict[str, typing.Any], data)


def save_config(data: dict[str, typing.Any]) -> None:
    """Write the settings file, keeping a backup of the previous content."""
    path = config_path()
    if path.exists():
        shutil.copy2(path, path.with_suffix(".json.bak"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as config:
        json.dump(data, config, indent=2, ensure_ascii=False)
        config.write("\n")
    logger.info(f"Settings written to {path}")


def _mappings_of(data: dict[str, typing.Any]) -> dict[str, typing.Any]:
    """The ``mappings`` section of the settings file, as plain dictionaries."""
    raw = data.get("mappings")
    if not isinstance(raw, dict):
        raw = {}
        data["mappings"] = raw
    mappings: dict[str, typing.Any] = {}
    for name, entry in typing.cast(dict[object, object], raw).items():
        mappings[str(name)] = entry
    return mappings


def read_mapping(key: str) -> tuple[dict[str, str], bool]:
    """Buttons and tray flag of a mapping, as stored in the settings file."""
    mappings = _mappings_of(load_config())
    entry = mappings.get(key)
    if not isinstance(entry, dict):
        return {}, False
    casted = typing.cast(dict[object, object], entry)
    raw_buttons = casted.get("buttons")
    buttons: dict[str, str] = {}
    if isinstance(raw_buttons, dict):
        for code, action in typing.cast(dict[object, object], raw_buttons).items():
            buttons[str(code)] = str(action)
    return buttons, bool(casted.get("tray", False))


def write_mapping(key: str, buttons: dict[str, str], tray: bool) -> None:
    """Merge a mapping into the settings file and into the running settings."""
    data = load_config()
    mappings = _mappings_of(data)
    entry = mappings.get(key)
    casted: dict[str, typing.Any] = {}
    if isinstance(entry, dict):
        for name, value in typing.cast(dict[object, object], entry).items():
            casted[str(name)] = value
    casted["buttons"] = dict(buttons)
    casted["tray"] = tray
    mappings[key] = casted
    data["mappings"] = mappings
    save_config(data)
    apply_to_settings(key, buttons, tray)


def remove_mapping(key: str) -> None:
    """Drop a mapping from the settings file and from the running settings."""
    data = load_config()
    mappings = _mappings_of(data)
    if key in mappings:
        del mappings[key]
        data["mappings"] = mappings
        save_config(data)
    apply_to_settings(key, {}, False)
    settings = get_settings()
    settings.mappings.pop(key, None)


def apply_to_settings(key: str, buttons: dict[str, str], tray: bool) -> None:
    """Update the in-memory settings so the running app uses the mapping."""
    settings: Settings = get_settings()
    if buttons:
        settings.mappings[key] = DeviceMappingsModel(
            buttons=dict(buttons), tray=tray
        )
    else:
        settings.mappings.pop(key, None)
