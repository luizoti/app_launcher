#!/usr/bin/env python3
"""Interactive mapper for the input devices used by AppLauncher.

The launcher only opens an input device whose *name* matches a key in
``settings.mappings`` (see ``src/default_settings.py``), and every button is
mapped by its raw evdev code.

This helper is a thin command line front-end of the modules the app itself
uses (:mod:`src.input.discovery`, :mod:`src.input.actions`,
:mod:`src.input.draft` and :mod:`src.input.mapping_store`), so a button
behaves exactly the same here, on the configuration screen of the app and
while the launcher is running.

The same mapping can also be made from inside the app: open the launcher and
press the *Settings* button (or use "Settings" in the tray menu).

Usage:
    python scripts/discover_keys.py              # interactive mapper
    python scripts/discover_keys.py --list       # only list the devices
    python scripts/discover_keys.py --apply      # write to settings.json
"""

import argparse
import json
import os
import select
import sys
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from src.input.actions import (  # noqa: E402
    ACTIONS,
    code_name,
    key_press_code,
)
from src.input.discovery import DeviceGroup, discover_groups  # noqa: E402
from src.input.draft import MappingDraft  # noqa: E402
from src.input.mapping_store import (  # noqa: E402
    config_path,
    write_mapping,
)
from src.settings import get_settings  # noqa: E402
from src.types.protocols.device import (  # noqa: E402
    InputDeviceEvDevProtocol,
)

# Words that finish the mapping loop.
QUIT_WORDS = ("q", "quit", "sair", "exit", "fim")


def _print_devices(groups: list[DeviceGroup]) -> None:
    """Show the detected devices and the mappings already in place."""
    settings = get_settings()
    print("=" * 78)
    print(" AppLauncher — dispositivos de entrada detectados")
    print("=" * 78)
    for group in groups:
        known = _known_key(group.key)
        state = f"já mapeado como '{known}'" if known else "sem mapeamento"
        print(f"\n  {group.key}   [{state}]")
        for device in group.devices:
            print(f"      {device.name:<46} {device.path}")

    print("\nChaves já existentes em settings.mappings:")
    for key in settings.mappings:
        print(f"  - {key}")


def _known_key(device_name: str) -> str | None:
    """Mapping key that covers a device name (longest match wins)."""
    device_lower = device_name.lower()
    matches = [
        key for key in get_settings().mappings if key.lower() in device_lower
    ]
    if not matches:
        return None
    return max(matches, key=len)


def _ask(prompt: str) -> str | None:
    """Read one line from the user. None on EOF or Ctrl-C."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def _choose_group(groups: list[DeviceGroup]) -> DeviceGroup | None:
    """Ask which physical device should be mapped."""
    print("\nEscolha o aparelho que deseja mapear:")
    for index, group in enumerate(groups, start=1):
        print(f"\n  [{index}] {group.key}")
        for device in group.devices:
            print(f"        {device.name:<46} {device.path}")
    while True:
        answer = _ask("\nNúmero do aparelho (ou 'sair'): ")
        if answer is None or answer.lower() in QUIT_WORDS:
            return None
        try:
            index = int(answer)
        except ValueError:
            print("  digite um número da lista")
            continue
        if 1 <= index <= len(groups):
            return groups[index - 1]
        print(f"  escolha entre 1 e {len(groups)}")


def _ask_action() -> str | None:
    """Ask which action the next button triggers. None finishes the mapping."""
    print("\nAção do próximo botão:")
    print(f"  {', '.join(ACTIONS)}")
    print("  ('sair' encerra o mapeamento)")
    while True:
        answer = _ask("> ")
        if answer is None:
            return None
        answer = answer.lower()
        if answer in QUIT_WORDS:
            return None
        if answer in ACTIONS:
            return answer
        print(f"  ação inválida, use: {', '.join(ACTIONS)}")


def _capture_press(
    group: DeviceGroup, timeout: float
) -> tuple[str, int] | None:
    """Wait for a button press on any interface of the device.

    Returns the device name and the evdev code, or None on timeout.
    """
    deadline = time.monotonic() + timeout
    handles: dict[int, InputDeviceEvDevProtocol] = {}
    for info in group.devices:
        try:
            handles[info.device.fd] = info.device
        except OSError:
            continue
    while time.monotonic() < deadline:
        try:
            readable, _, _ = select.select(list(handles), [], [], 0.25)
        except (OSError, ValueError):
            return None
        for fd in readable:
            device = handles[fd]
            try:
                events = list(device.read())
            except OSError:
                continue
            for event in events:
                code = key_press_code(event)
                if code is None:
                    continue
                return device.name, int(code)
    return None


def _ask_tray() -> bool:
    """Ask whether the device should count as connected for the tray icon."""
    answer = _ask("\nContar como 'conectado' no ícone da bandeja? [S/n]: ")
    if answer is None:
        return True
    return answer.lower() not in ("n", "nao", "não", "no")


def _build_snippet(key: str, buttons: dict[str, str], tray: bool) -> str:
    """Render the mapping exactly as it is written in settings.json."""
    payload = {
        "mappings": {
            key: {
                "buttons": dict(
                    sorted(buttons.items(), key=lambda item: int(item[0]))
                ),
                "tray": tray,
            }
        }
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def interactive_mapper(timeout: float, apply_changes: bool) -> None:
    """Ask the user for a device and for every button, then print the result."""
    groups = discover_groups()
    if not groups:
        print("Nenhum dispositivo de entrada encontrado.")
        return

    _print_devices(groups)

    group = _choose_group(groups)
    if group is None:
        print("\nMapeamento cancelado.")
        return

    print(f"\nMapeando '{group.key}'")
    print(f"Interfaces: {', '.join(device.name for device in group.devices)}")

    draft = MappingDraft(group.key)
    while True:
        action = _ask_action()
        if action is None:
            break
        print(f"\nPressione o botão para '{action}' (espera {timeout:.0f}s)...")
        captured = _capture_press(group, timeout)
        if captured is None:
            print(
                "  nada pressionado (o botão precisa ser do aparelho escolhido), "
                "tentando de novo"
            )
            continue
        device_name, code = captured
        print(f"  {device_name}: code={code} ({code_name(str(code))})")
        draft.add_code(str(code), action)
        print(f"  registrado: {code} -> {action}")

    if not draft.buttons:
        print("\nNenhum botão mapeado.")
        return

    tray = _ask_tray()
    draft.tray = tray
    print("\nMapeamento gerado (formato da config do projeto):")
    print(_build_snippet(group.key, draft.buttons, tray))
    print(
        "\n> A correspondência é por substring e a chave mais específica tem "
        "a preferência,\n  não importa a ordem no settings.json."
    )

    if apply_changes:
        write_mapping(group.key, draft.buttons, tray)
        print(f"\nConfig atualizado: {config_path()}")
        print("Reinicie o app para a mudança valer:")
        print("    python install.py restart")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--list",
        action="store_true",
        help="Only list the detected devices and the current mappings",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write the generated mapping into settings.json",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="Seconds to wait for each button press (default: 30)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.list:
        groups = discover_groups()
        if not groups:
            print("Nenhum dispositivo de entrada encontrado.")
            return
        _print_devices(groups)
        return
    interactive_mapper(args.timeout, args.apply)


if __name__ == "__main__":
    main()
