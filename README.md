# App Launcher

## 📌 Project Idea

**App Launcher** is a desktop application developed in **Python using PySide6** designed to be a **controller-friendly application launcher**.

The main idea of the project is to allow users to **use and map any joystick or keyboard** to fully control the launcher. This makes it especially useful for **HTPCs (Home Theater PCs)** or living‑room setups, where users interact directly with a graphical desktop environment such as **KDE, GNOME, or similar** using a game controller instead of a mouse and keyboard.

With App Launcher, the user can:

- Map **any joystick or keyboard button** to launcher actions
- Use controller buttons to **navigate the interface**, launch applications, and trigger system actions
- Assign special buttons (e.g. **PlayStation / Home button**) to **show or hide the launcher interface** at any time
- Seamlessly access the desktop environment without leaving the couch

This approach turns the launcher into a **bridge between traditional desktop environments and game‑console‑like interaction**, improving usability in media centers and controller‑based setups.

---

## ⚙️ General Functionality

When the application starts:

1. The system checks if another instance is already running using a **PID file**.
2. If an active instance is found, the new execution is automatically terminated.
3. If no instance is running, the main graphical interface is loaded.
4. The user interacts with a main window containing buttons, an application grid, and context menus.
5. The application can be minimized to the **system tray**, remaining active in the background.

---

## 🧠 Project Architecture

The project follows a modular structure to make maintenance and future improvements easier:

```
app_launcher/
├── main.py                 # Application entry point
├── pyproject.toml          # Project metadata and dependencies
├── uv.lock                 # Locked dependency versions
├── settings.json           # Application settings
├── assets/                 # Icons and images
├── src/
│   ├── gui/
│   │   ├── app.py          # Main window
│   │   ├── action_manager.py
│   │   ├── centralized_resolution.py
│   │   └── components/     # Reusable UI components
│   │       ├── grid.py
│   │       ├── tray_icon.py
│   │       ├── context_menu.py
│   │       ├── custom_button.py
│   │       └── device_monitor.py
│   └── insancie.py         # Single-instance control (PID)
└── tests/                  # Automated tests
```

---

## 🪟 Graphical Interface

The interface is built with **PySide6** and uses custom components such as:

- **Application grid**: visually organizes application shortcuts
- **Custom buttons**: configurable actions with icons
- **Context menus**: quick actions via right-click
- **System tray integration**: allows the app to run in the background

---

## 🔒 Single Instance Control

The single-instance mechanism works by:

- Writing the current process PID to a file
- Checking whether the stored PID is still active
- Automatically blocking multiple executions

This ensures that only one instance of the launcher runs at a time.

---

## 🧪 Testing

The project includes automated tests to validate critical features, such as checking whether processes are running.

---

## 🚀 How to Run

Dependencies are managed with [uv](https://docs.astral.sh/uv/); there is no
`requirements.txt`. The lockfile pins CPython 3.10.8 and resolves for both
Linux architectures in use — `x86_64` (desktop) and `aarch64` (Raspberry Pi),
see `tool.uv.required-environments` in `pyproject.toml`. `uv` downloads the
matching interpreter for the host automatically. Requires `uv` 0.11 or newer
(the lockfile revision used here).

1. Install dependencies and create the virtualenv:

```bash
uv sync
```

2. Run the application:

```bash
uv run python main.py
```

---

## 🎮 Mapeamento de Dispositivos (teclado, gamepad, controle remoto)

O app só abre um dispositivo de entrada cujo **nome** casa com uma chave de
`settings.mappings` (comparação por substring, sem diferenciar maiúsculas).
Sem essa correspondência o `/dev/input/eventX` **nunca é aberto** e nenhum
botão do aparelho é lido.

Para mapear um teclado novo (ex.: **Rii Mini i25**), o nome precisa ser o
que o kernel reporta — não o nome comercial do produto. O Rii Mini i25, pelo
dongle USB, aparece como `123 COM Smart Control` (fabricante `Nordic
Semiconductor`), e se divide em 4 interfaces:

```
123 COM Smart Control                  /dev/input/event4   ← teclado genérico
123 COM Smart Control Mouse            /dev/input/event5   ← air mouse
123 COM Smart Control Consumer Control /dev/input/event6   ← mídia/volume
123 COM Smart Control System Control   /dev/input/event7   ← botão power/sleep
```

O botão de **esconder/mostrar o launcher** é o de power/sleep, que reporta
`code=142` (`KEY_SLEEP`) na interface *System Control*.

### Mapeador interativo

`scripts/discover_keys.py` faz o trabalho todo: lista os aparelhos (agrupados
por dispositivo físico), pergunta a ação, espera você apertar o botão, grava o
código e no fim imprime o trecho no **formato exato** do `settings.json`.

```bash
uv run python scripts/discover_keys.py           # mapeador interativo
uv run python scripts/discover_keys.py --list    # só lista os aparelhos
uv run python scripts/discover_keys.py --apply   # grava no settings.json
```

```
==============================================================================
 AppLauncher — dispositivos de entrada detectados
==============================================================================

  123 COM Smart Control   [já mapeado como '123 COM Smart Control']
      123 COM Smart Control System Control           /dev/input/event7
      123 COM Smart Control Consumer Control         /dev/input/event6
      123 COM Smart Control Mouse                    /dev/input/event5
      123 COM Smart Control                          /dev/input/event4

Escolha o aparelho que deseja mapear:
  [1] 123 COM Smart Control
      ...

Número do aparelho (ou 'sair'): 1

Mapeando '123 COM Smart Control'

Ação do próximo botão:
  up, down, left, right, enter, toggle_view
  ('sair' encerra o mapeamento)
>
Pressione o botão para 'toggle_view' (espera 30s)...
  123 COM Smart Control System Control: code=142 (KEY_SLEEP)
  registrado: 142 -> toggle_view

Contar como 'conectado' no ícone da bandeja? [S/n]:

Mapeamento gerado (formato da config do projeto):
{
  "mappings": {
    "123 COM Smart Control": {
      "buttons": {
        "142": "toggle_view"
      },
      "tray": true
    }
  }
}
```

Com `--apply` o trecho é gravado direto em `~/.config/app_launcher/settings.json`
(é feito um `.bak` antes) — depois é só `python install.py restart`.

A entrada gerada fica no formato do projeto:

```json
{
  "mappings": {
    "123 COM Smart Control": {
      "buttons": {
        "142": "toggle_view",
        "28": "enter",
        "103": "up",
        "105": "left",
        "106": "right",
        "108": "down",
        "272": "enter"
      },
      "tray": true
    }
  }
}
```

- **Chave** = nome do dispositivo como aparece no `discover_keys.py`.
- **`buttons`** = `{ código evdev: ação }`. Ações: `up`, `down`, `left`,
  `right`, `enter`, `toggle_view`.
- **`tray`** = `true` quando o aparelho deve contar como "conectado" para o
  ícone da bandeja.

> A correspondência é por **substring**: a chave `"123 COM Smart Control"`
> casa com todas as 4 interfaces acima. Coloque sempre a chave **mais
> específica primeiro** no JSON (ex.: `"... Keyboard"` antes de `"..."`).

### Descobrir o código pelo log do app

Todo código sem mapeamento é registrado **uma vez** em
`~/.config/app_launcher/app_launcher.log`:

```
No mapping for code 172 (KEY_HOMEPAGE) on Compx 2.4G Wireless Receiver Keyboard
```

Ou seja: conecte o aparelho, aperte o botão e leia o log — o número que
aparecer é o que vai em `buttons`.

> O `toggle_view` (esconder/mostrar o launcher) **nunca** é bloqueado por
> `block_if_running`, ao contrário das ações que abrem aplicativos.

---

## 🏗️ Build (PyInstaller)

The build is architecture-aware: `install.py` detects the host (`x86_64` or
`aarch64`) and writes `dist/app_launcher-<arch>`. Both artifacts can coexist
in `dist/`.

### Native build (x86_64 desktop or aarch64 Raspberry Pi)

```bash
uv run python install.py build
```

The binary is written to `dist/app_launcher-x86_64` on a PC or
`dist/app_launcher-aarch64` on the Pi. `uv sync` downloads the pinned CPython
3.10.8 for the host and resolves the lock for that architecture.

### Install on the current machine

```bash
uv run python install.py install
```

This builds for the host, copies the binary to `~/.local/bin/app_launcher`,
creates the menu shortcuts and the XDG autostart entry, configures input
permissions and restarts the app. Installing an artifact from another
architecture is refused with an explicit message; use `scp` for that.

### Cross build (x86_64 host, ARM64 output)

`./build-arm64.sh` builds the Pi binary through Docker + QEMU, so no ARM64
machine is needed:

```bash
./build-arm64.sh                                   # uses the Docker layer cache
./build-arm64.sh --no-cache                        # full rebuild
uv run python install.py build --arch aarch64      # same thing from install.py
```

How it works:

- `Dockerfile.build` uses `python:3.10-slim-bookworm`, which matches the
  target's glibc 2.36 and the pinned CPython 3.10.8.
- The build runs as `linux/arm64` so `uv sync --frozen` pulls the aarch64
  wheels (the lock resolves for both architectures).
- `uv sync --frozen` installs exactly what `uv.lock` pins, without rewriting it.
- Qt/X11 runtime libraries (`libgl1`, `libegl1`, `libxkbcommon0`, …) are
  installed because PySide6 wheels do not bundle them; without them
  PyInstaller cannot resolve `PySide6.QtGui`'s dependencies.
- The build finishes with a check that the output really is ARM aarch64,
  because the lock no longer fails early on a wrong-architecture host.

`.dockerignore` excludes `.venv`, since its absolute paths point at the build
machine and would break `uv sync` inside the image.

The cross-built artifact is `dist/app_launcher-aarch64`, the same name a
native aarch64 build produces.

### Build Command

The flags used by both builds, kept in sync with `install.py build()`
(`<arch>` is `x86_64` or `aarch64`):

```bash
uv run --no-sync pyinstaller \
  --onefile \
  --clean \
  --noconfirm \
  --name=app_launcher-<arch> \
  --hidden-import=PySide6.QtCore \
  --hidden-import=PySide6.QtGui \
  --hidden-import=PySide6.QtWidgets \
  --hidden-import=src.gui.icons.rc_icons \
  --add-data=icons:icons \
  main.py
```

After the build completes, the binary will be available in `dist/`.

Deploy to the Pi with (the installed binary is always named `app_launcher`):

```bash
scp ./dist/app_launcher-aarch64 home:~/.local/bin/app_launcher
```

### Auto-start Installation (RetroPie Example)

To copy the generated binary to RetroPie autostart:

```bash
cp ./dist/app_launcher-aarch64 /opt/retropie/configs/all/autostart
```

This allows the launcher to start automatically when the system boots.

---

## 🔧 Possible Improvements

- Visual editor for application configuration
- Support for multiple profiles
- Customizable themes
- Global keyboard shortcuts

---

## 📄 License

This project is free to use for educational and personal purposes.

---

If you want, I can adapt this README for a more **professional**, **commercial**, or **open-source** tone.
