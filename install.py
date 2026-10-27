#!/usr/bin/env python3
"""Script de instalação e build para o AppLauncher.

O build é nativo por padrão: a arquitetura do binário é a do host, que pode
ser ``x86_64`` (desktop) ou ``aarch64`` (Raspberry Pi). Em um host x86_64,
``build --arch aarch64`` delega para ``build-arm64.sh`` (Docker + QEMU) e
gera o binário do Pi. Os artefatos ficam em ``dist/app_launcher-<arch>`` e o
script valida o ``e_machine`` do ELF antes de instalar ou reiniciar o app.
"""

import argparse
import os
import platform
import pwd
import shutil
import subprocess
import sys
import time

SCRIPT_DIR = os.path.abspath(os.path.dirname(__file__))

SUPPORTED_ARCHES = ("x86_64", "aarch64")

# e_machine do cabeçalho ELF -> nome canônico usado nos artefatos.
_ELF_MACHINES = {62: "x86_64", 183: "aarch64"}

_ARCH_ALIASES = {
    "x86_64": "x86_64",
    "amd64": "x86_64",
    "aarch64": "aarch64",
    "arm64": "aarch64",
}

CROSS_BUILD_SCRIPT = "build-arm64.sh"


def normalize_arch(value: str) -> str | None:
    """Normaliza x86_64/amd64 e aarch64/arm64 para o nome canônico."""
    return _ARCH_ALIASES.get(value.strip().lower())


def host_arch() -> str:
    """Arquitetura da máquina atual, no nome canônico."""
    arch = normalize_arch(platform.machine())
    if arch is None:
        print(f"Arquitetura não suportada: {platform.machine()!r}")
        print(f"Suportadas: {', '.join(SUPPORTED_ARCHES)}")
        sys.exit(1)
    return arch


def artifact_name(arch: str) -> str:
    """Nome do binário gerado em dist/ para a arquitetura informada."""
    return f"app_launcher-{arch}"


def artifact_path(arch: str) -> str:
    return os.path.join(SCRIPT_DIR, "dist", artifact_name(arch))


def binary_arch(path: str) -> str | None:
    """Arquitetura de um ELF lida do cabeçalho, ou None se não for ELF."""
    try:
        with open(path, "rb") as f:
            header = f.read(20)
    except OSError:
        return None

    if len(header) < 20 or header[:4] != b"\x7fELF":
        return None

    byteorder = "little" if header[5] == 1 else "big"
    machine = int.from_bytes(header[18:20], byteorder)
    return _ELF_MACHINES.get(machine)


def ensure_binary_arch(path: str, expected: str) -> None:
    """Aborta quando o binário não é da arquitetura esperada.

    Evita repetir o problema de instalar/copiar um binário do Pi (aarch64) em
    um desktop x86_64 (ou o contrário): o ``exec`` falharia com "Exec format
    error" e o app simplesmente não subiria.
    """
    detected = binary_arch(path)
    if detected == expected:
        return

    print(
        f"Erro: {path} é {detected or 'de arquitetura desconhecida'}, "
        f"esperado {expected}."
    )
    print("Gere o artefato da arquitetura correta:")
    print(f"  python install.py build --arch {expected}")
    sys.exit(1)


def uv_command() -> str:
    """Caminho do uv, incluindo a instalação local em ~/.local/bin."""
    uv = shutil.which("uv") or os.path.expanduser("~/.local/bin/uv")
    if not os.path.isfile(uv) or not os.access(uv, os.X_OK):
        print("Erro: uv não encontrado no PATH.")
        print("Instale com: curl -LsSf https://astral.sh/uv/install.sh | sh")
        sys.exit(1)
    return uv


def compile_resources():
    """Compila icons.qrc para rc_icons.py se necessário."""
    qrc_path = os.path.join(SCRIPT_DIR, "src", "gui", "icons", "icons.qrc")
    output_path = os.path.join(SCRIPT_DIR, "src", "gui", "icons", "rc_icons.py")

    if not os.path.exists(qrc_path):
        print(f"QRC não encontrado em {qrc_path}, pulando compilação de recursos.")
        return

    needs_compile = not os.path.exists(output_path) or os.path.getmtime(
        qrc_path
    ) > os.path.getmtime(output_path)

    if needs_compile:
        print("Compilando recursos Qt (.qrc -> .py)...")
        try:
            # pyside6-rcc vem do .venv sincronizado pelo uv (o PATH do host
            # pode não tê-lo).
            subprocess.run(
                [
                    uv_command(),
                    "run",
                    "--no-sync",
                    "pyside6-rcc",
                    "-o",
                    output_path,
                    qrc_path,
                ],
                check=True,
                cwd=SCRIPT_DIR,
            )
            print("Recursos compilados com sucesso.")
        except subprocess.CalledProcessError as e:
            print(f"Erro ao compilar recursos: {e}")
            sys.exit(1)
    else:
        print("Recursos já estão atualizados, pulando.")


def get_user_home(uid=1000):
    try:
        return pwd.getpwuid(uid).pw_dir
    except KeyError:
        print(f"Não foi possível encontrar usuário com UID {uid}")
        sys.exit(1)


def backup_file(filepath):
    if os.path.exists(filepath) or os.path.islink(filepath):
        backup_path = filepath + ".bak"
        print(f"Realizando backup de {filepath} para {backup_path}")
        try:
            if os.path.exists(backup_path):
                os.remove(backup_path)
            shutil.move(filepath, backup_path)
        except Exception as e:
            print(f"Erro ao fazer backup de {filepath}: {e}")
            return False
    return True


def cross_build(arch: str) -> str:
    """Compila para outra arquitetura delegando ao script de cross build.

    Hoje existe apenas o caminho x86_64 -> aarch64 (build-arm64.sh com Docker
    + QEMU), que é o usado para gerar o binário do Raspberry Pi a partir do
    desktop. O caminho inverso não tem suporte: compile nativamente no host
    aarch64.
    """
    current = host_arch()

    if (current, arch) != ("x86_64", "aarch64"):
        print(f"Cross build {current} -> {arch} não é suportado.")
        print("Faça o build nativamente em uma máquina da arquitetura alvo.")
        sys.exit(1)

    script = os.path.join(SCRIPT_DIR, CROSS_BUILD_SCRIPT)
    if not os.path.exists(script):
        print(f"Erro: {script} não encontrado.")
        sys.exit(1)

    print("=== Cross build aarch64 (Docker + QEMU) ===\n")
    try:
        subprocess.run(["bash", script], check=True, cwd=SCRIPT_DIR)
    except subprocess.CalledProcessError as e:
        print("Erro durante o cross build:", e)
        sys.exit(1)

    binary_path = artifact_path(arch)
    if not os.path.exists(binary_path):
        print(f"Binário compilado não encontrado em {binary_path}")
        sys.exit(1)

    ensure_binary_arch(binary_path, arch)
    print(f"\nBinário aarch64 compilado com sucesso em: {binary_path}")
    return binary_path


def build(arch: str | None = None) -> str:
    """Compila o app com PyInstaller via uv para a arquitetura alvo.

    ``arch`` ausente significa build nativo (arquitetura do host). Um alvo
    diferente do host é delegado ao cross build (ver ``cross_build``).
    """
    target = arch or host_arch()

    if target != host_arch():
        return cross_build(target)

    print(f"=== Build do AppLauncher ({target}) ===\n")

    # O uv baixa o CPython do .python-version se preciso e resolve o lock para
    # a arquitetura do host (x86_64 ou aarch64, ver pyproject.toml).
    print("Sincronizando dependências com uv...")
    try:
        subprocess.run(
            [uv_command(), "sync", "--no-progress"],
            check=True,
            cwd=SCRIPT_DIR,
        )
    except subprocess.CalledProcessError as e:
        print("Erro ao sincronizar dependências:", e)
        sys.exit(1)

    compile_resources()

    sys.path.insert(0, SCRIPT_DIR)
    from src.version import write_build_version

    if write_build_version():
        print("Versão registrada no bundle.")

    main_py = os.path.join(SCRIPT_DIR, "main.py")

    if not os.path.exists(main_py):
        print(f"Erro: main.py não encontrado em {SCRIPT_DIR}")
        sys.exit(1)

    # Apenas imports que src/ realmente alcanca. requests, systemd.journal e
    # PySide6.QtOpenGL nao sao usados pelo bundle.
    hidden_imports = [
        "PySide6.QtWidgets",
        "PySide6.QtGui",
        "PySide6.QtCore",
        "src.gui.icons.rc_icons",
    ]

    icons_dir = os.path.join(SCRIPT_DIR, "icons")

    datas = []
    if os.path.exists(icons_dir):
        datas.append((icons_dir, "icons"))

    # O nome carrega a arquitetura para que os artefatos de x86_64 e aarch64
    # coexistam em dist/ (o nome do processo em execução é sempre
    # "app_launcher", porque o binário é copiado com esse nome na instalação).
    command = [
        uv_command(),
        "run",
        "--no-sync",
        "pyinstaller",
        "--onefile",
        "--clean",
        "--noconfirm",
        f"--name={artifact_name(target)}",
    ]

    for imp in hidden_imports:
        command.extend(["--hidden-import", imp])

    for data in datas:
        command.extend(["--add-data", f"{data[0]}:{data[1]}"])

    command.append(main_py)

    print("Executando PyInstaller via uv...")
    try:
        subprocess.run(command, check=True, cwd=SCRIPT_DIR)
    except subprocess.CalledProcessError as e:
        print("Erro durante a compilação:", e)
        sys.exit(1)

    binary_path = artifact_path(target)
    if not os.path.exists(binary_path):
        print(f"Binário compilado não encontrado em {binary_path}")
        sys.exit(1)

    ensure_binary_arch(binary_path, target)
    print(f"Binário {target} compilado com sucesso em: {binary_path}")
    return binary_path


def install(arch: str | None = None):
    """Build, instala, configura autostart, atalhos, permissões e reinicia."""
    print("=== Instalação completa do AppLauncher ===\n")

    target = arch or host_arch()
    current = host_arch()

    if target != current:
        print(
            f"Erro: não é possível instalar um binário {target} em um host {current}."
        )
        print("Gere o artefato e copie para a máquina alvo:")
        print(f"  python install.py build --arch {target}")
        print(f"  scp {artifact_path(target)} <host>:~/.local/bin/app_launcher")
        sys.exit(1)

    source_bin = build(target)

    user_home = get_user_home(1000)
    target_dir = os.path.join(user_home, ".local", "bin")
    target_bin = os.path.join(target_dir, "app_launcher")
    os.makedirs(target_dir, exist_ok=True)

    if os.path.exists(target_bin):
        backup_file(target_bin)

    try:
        shutil.copy(source_bin, target_bin)
        os.chmod(target_bin, 0o755)
        print(f"Binário {target} copiado para {target_bin}")
    except Exception as e:
        print("Erro ao copiar binário para destino:", e)
        sys.exit(1)

    print(f"Instalação concluída em: {target_bin}\n")

    desktop_shortcuts()
    print()
    autostart()
    print()

    permissions()
    print()

    print("=== Reiniciando AppLauncher ===\n")
    restart_app(target_bin)


def restart_app(binary_path: str) -> None:
    """Mata instância atual e reinicia o app_launcher destacado."""
    # Um binário da arquitetura errada falharia no exec (sem mensagem, porque
    # o Popen usa DEVNULL); melhor abortar com o motivo explícito.
    ensure_binary_arch(binary_path, host_arch())

    print("Encerrando instância atual do app_launcher...")
    # `-x` casa o nome do processo (comm) exatamente. `-f "^app_launcher"`
    # não funciona: a linha de comando é "/home/.../app_launcher" e o
    # ^ ancorava no "/home/...".
    subprocess.run(
        ["pkill", "-x", "app_launcher"],
        capture_output=True,
    )
    # Espera o processo antigo realmente morrer antes de subir o novo,
    # senão o PID file trava a nova instância (main.py aborta se o PID
    # do arquivo ainda estiver vivo).
    for _ in range(30):
        if (
            subprocess.run(
                ["pgrep", "-x", "app_launcher"], capture_output=True
            ).returncode
            != 0
        ):
            break
        time.sleep(0.2)
    else:
        subprocess.run(["pkill", "-9", "-x", "app_launcher"], capture_output=True)
        time.sleep(0.5)
    pid_file = os.path.join(get_user_home(1000), ".config", "app_launcher.pid")
    if os.path.exists(pid_file):
        os.remove(pid_file)

    print(f"Iniciando {binary_path}...")
    subprocess.Popen(
        [binary_path],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print("AppLauncher reiniciado.")


def autostart(skip_bin_check: bool = False):
    """Cria arquivo XDG autostart em ~/.config/autostart/."""
    print("=== Configuração de Autostart ===\n")

    user_home = get_user_home(1000)
    target_bin = os.path.join(user_home, ".local", "bin", "app_launcher")
    autostart_dir = os.path.join(user_home, ".config", "autostart")
    autostart_file = os.path.join(autostart_dir, "app_launcher.desktop")

    if not skip_bin_check and not os.path.exists(target_bin):
        print(f"Erro: binário não encontrado em {target_bin}")
        print("Execute 'install.py install' primeiro.")
        sys.exit(1)

    os.makedirs(autostart_dir, exist_ok=True)

    desktop_entry = f"""[Desktop Entry]
Type=Application
Name=AppLauncher
Exec={target_bin}
Hidden=false
NoDisplay=false
X-GNOME-Autostart-enabled=true
"""

    if os.path.exists(autostart_file):
        backup_file(autostart_file)

    try:
        with open(autostart_file, "w") as f:
            f.write(desktop_entry)
        os.chmod(autostart_file, 0o644)
        print(f"Arquivo de autostart criado: {autostart_file}")
    except Exception as e:
        print("Erro ao criar arquivo de autostart:", e)
        sys.exit(1)

    print("Autostart configurado com XDG (sem sudo)")


def desktop_shortcuts(skip_bin_check: bool = False):
    """Cria atalhos .desktop em ~/.local/share/applications/."""
    print("=== Atalhos de Menu ===\n")

    user_home = get_user_home(1000)
    target_bin = os.path.join(user_home, ".local", "bin", "app_launcher")
    apps_dir = os.path.join(user_home, ".local", "share", "applications")

    if not skip_bin_check and not os.path.exists(target_bin):
        print(f"Erro: binário não encontrado em {target_bin}")
        print("Execute 'install.py install' primeiro.")
        sys.exit(1)

    os.makedirs(apps_dir, exist_ok=True)

    entries = [
        {
            "filename": "app_launcher.desktop",
            "name": "AppLauncher",
            "comment": "Iniciador de aplicativos para games",
            "exec": target_bin,
            "terminal": False,
        },
        {
            "filename": "app_launcher-cli.desktop",
            "name": "AppLauncher (Terminal)",
            "comment": "Iniciador de aplicativos com saída no terminal",
            "exec": target_bin,
            "terminal": True,
        },
    ]

    for entry in entries:
        filepath = os.path.join(apps_dir, entry["filename"])
        content = f"""[Desktop Entry]
Type=Application
Version=1.0
Name={entry["name"]}
Comment={entry["comment"]}
Exec={entry["exec"]}
Terminal={"true" if entry["terminal"] else "false"}
Categories=Utility;Game;X-XFCE;
"""

        if os.path.exists(filepath):
            backup_file(filepath)

        try:
            with open(filepath, "w") as f:
                f.write(content)
            os.chmod(filepath, 0o644)
            print(f"Atalho criado: {filepath}")
        except Exception as e:
            print(f"Erro ao criar atalho {filepath}: {e}")

    print("\nAtalhos disponíveis no menu iniciar.")


def permissions():
    """Configura permissões para acesso a dispositivos de input (hotplug)."""
    import grp

    print("=== Configuração de Permissões para Hotplug ===\n")

    running_as_root = is_running_as_root()
    sudo = "sudo " if not running_as_root else ""

    user = os.getenv("SUDO_USER") if running_as_root else os.getenv("USER")
    if not user:
        print("Erro: Não foi possível determinar o usuário atual.")
        sys.exit(1)

    print(f"Usuário: {user}")

    groups_needed = ["input", "plugdev"]
    current_groups = [g.gr_name for g in grp.getgrall() if user in g.gr_mem]
    try:
        current_groups.append(grp.getgrgid(os.getgid()).gr_name)
    except KeyError:
        pass

    for group in groups_needed:
        if group in current_groups:
            print(f"  [OK] Já no grupo: {group}")
            continue

        print(f"  [+] Adicionando ao grupo: {group}")
        try:
            subprocess.run(
                (
                    ["sudo", "usermod", "-aG", group, user]
                    if not running_as_root
                    else ["usermod", "-aG", group, user]
                ),
                check=True,
            )
            print(f"  [OK] Adicionado ao grupo {group}")
            print("       Você precisará reiniciar a sessão para aplicar.")
        except subprocess.CalledProcessError as e:
            print(f"  [ERRO] Falha ao adicionar ao grupo {group}: {e}")
            cmd = f"{sudo}usermod -aG {group} {user}"
            print(f"         Execute manualmente: {cmd}")

    print("\n--- Configurando regras udev ---")
    udev_rule = (
        'SUBSYSTEM=="input", MODE="0660", GROUP="input", '
        'OPTIONS+="static_node=\\S*", TAG+="uaccess"\n'
    )
    udev_rule += (
        'SUBSYSTEM=="input", ENV{ID_INPUT_JOYSTICK}=="1", MODE="0660", GROUP="input"\n'
    )
    udev_rules_path = "/etc/udev/rules.d/99-input-permissions.rules"

    if os.path.exists(udev_rules_path):
        with open(udev_rules_path) as f:
            existing = f.read()
        if udev_rule.strip() in existing:
            print(f"  [OK] Regra udev já existe: {udev_rules_path}")
        else:
            print("  [+] Adicionando regra udev...")
            try:
                _write_udev_rule(udev_rules_path, udev_rule, append=True)
                print("  [OK] Regra udev adicionada")
            except subprocess.CalledProcessError:
                print("  [ERRO] Falha ao criar regra udev")
                print(
                    f"         Execute manualmente: {sudo}sh -c 'cat >> "
                    f"{udev_rules_path}' <<'EOF'\n{udev_rule}EOF"
                )
    else:
        print(f"  [+] Criando regra udev: {udev_rules_path}")
        try:
            _write_udev_rule(udev_rules_path, udev_rule, append=False)
            print("  [OK] Regra udev criada")
        except subprocess.CalledProcessError:
            print("  [ERRO] Falha ao criar regra udev")
            print(
                f"         Execute manualmente: {sudo}sh -c 'cat > "
                f"{udev_rules_path}' <<'EOF'\n{udev_rule}EOF"
            )
    print("\n--- Recarregando regras udev ---")
    try:
        subprocess.run(
            (
                ["sudo", "udevadm", "control", "--reload-rules"]
                if not running_as_root
                else ["udevadm", "control", "--reload-rules"]
            ),
            check=True,
        )
        subprocess.run(
            (
                ["sudo", "udevadm", "trigger"]
                if not running_as_root
                else ["udevadm", "trigger"]
            ),
            check=True,
        )
        print("  [OK] Regras udev recarregadas")
    except subprocess.CalledProcessError:
        print("  [!] Não foi possível recarregar regras (pode precisar reiniciar)")

    print("\n=== Configuração de permissões concluída ===")
    print("\nIMPORTANTE: Você precisa:")
    print("  1. Fazer logout e login novamente (ou reiniciar)")
    print("  2. Reconectar os dispositivos de input")
    print("\nPara verificar: groups $USER")


def remove():
    """Remove binário e configuração de autostart."""
    print("=== Remoção do AppLauncher ===\n")

    user_home = get_user_home(1000)

    print("--- Removendo binário instalado ---")
    target_bin = os.path.join(user_home, ".local", "bin", "app_launcher")
    bin_backup = os.path.join(user_home, ".local", "bin", "app_launcher.bak")

    if os.path.exists(target_bin):
        os.remove(target_bin)
        print(f"Removido: {target_bin}")
    else:
        print(f"Não encontrado: {target_bin}")

    if os.path.exists(bin_backup):
        os.remove(bin_backup)
        print(f"Removido backup: {bin_backup}")

    print("\n--- Removendo configuração de autostart ---")
    autostart_file = os.path.join(
        user_home, ".config", "autostart", "app_launcher.desktop"
    )
    autostart_backup = autostart_file + ".bak"

    if os.path.exists(autostart_file):
        os.remove(autostart_file)
        print(f"Removido: {autostart_file}")
    else:
        print(f"Não encontrado: {autostart_file}")

    if os.path.exists(autostart_backup):
        os.remove(autostart_backup)
        print(f"Removido backup: {autostart_backup}")

    print("\n=== Remoção concluída ===")


def is_running_as_root() -> bool:
    return os.geteuid() == 0


def _write_udev_rule(path: str, rule: str, append: bool = False) -> None:
    """Escreve uma regra udev usando heredoc.

    `echo "..."` com aspas escapadas quebrava porque a string era passada
    por `str.split()` para o shell. O heredoc com quoted delimiter não
    interpreta nada, então a regra chega intacta.
    """
    redirect = ">>" if append else ">"
    script = f"cat {redirect} {path} <<'UDEV_EOF'\n{rule}UDEV_EOF\n"
    command = (
        ["sh", "-c", script] if is_running_as_root() else ["sudo", "sh", "-c", script]
    )
    subprocess.run(command, check=True)


def _arch_arg(value: str) -> str:
    """Converte --arch para o nome canônico ou falha no argparse."""
    arch = normalize_arch(value)
    if arch is None:
        raise argparse.ArgumentTypeError(
            f"arquitetura inválida: {value!r} (use x86_64 ou aarch64)"
        )
    return arch


def main():
    parser = argparse.ArgumentParser(
        description="Script de instalação e build para o AppLauncher"
    )
    parser.add_argument(
        "command",
        nargs="?",
        default=None,
        choices=[
            "build",
            "install",
            "autostart",
            "permissions",
            "remove",
            "desktop",
            "restart",
        ],
        help="Comando a executar (padrão: instalação completa automática)",
    )
    parser.add_argument(
        "--arch",
        type=_arch_arg,
        default=None,
        metavar="ARCH",
        help=(
            "Arquitetura alvo de 'build'/'install' (padrão: arquitetura do "
            "host). Em um host x86_64, '--arch aarch64' usa o cross build via "
            "Docker."
        ),
    )
    args = parser.parse_args()

    command = args.command
    arch = args.arch

    if arch is not None and command not in (None, "build", "install"):
        parser.error("--arch só se aplica aos comandos 'build' e 'install'")

    if command is None:
        install(arch)
    elif command == "build":
        build(arch)
    elif command == "install":
        install(arch)
    elif command == "autostart":
        autostart()
    elif command == "desktop":
        desktop_shortcuts()
    elif command == "permissions":
        permissions()
    elif command == "restart":
        target_bin = os.path.join(get_user_home(1000), ".local", "bin", "app_launcher")
        if not os.path.exists(target_bin):
            print(f"Erro: binário não encontrado em {target_bin}")
            sys.exit(1)
        restart_app(target_bin)
    elif command == "remove":
        remove()


if __name__ == "__main__":
    main()
