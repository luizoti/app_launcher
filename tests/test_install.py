"""Testes dos helpers de arquitetura do ``install.py``.

O instalador precisa funcionar igual em x86_64 e aarch64, gerar artefatos
por arquitetura e recusar instalar/copiar um binário da arquitetura errada.
"""

import pytest

import install


def _elf_header(machine: int, little_endian: bool = True) -> bytes:
    """Cabeçalho ELF mínimo (20 bytes) com o e_machine informado."""
    byteorder = "little" if little_endian else "big"
    return (
        b"\x7fELF"
        + bytes([2, 1 if little_endian else 2, 1])
        + b"\x00" * 9
        + b"\x00\x00"
        + machine.to_bytes(2, byteorder)
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("x86_64", "x86_64"),
        ("AMD64", "x86_64"),
        ("aarch64", "aarch64"),
        ("arm64", "aarch64"),
        ("  Arm64  ", "aarch64"),
        ("riscv64", None),
        ("", None),
    ],
)
def test_normalize_arch(value: str, expected: str | None) -> None:
    assert install.normalize_arch(value) == expected


def test_host_arch_is_supported() -> None:
    assert install.host_arch() in install.SUPPORTED_ARCHES


def test_host_arch_rejects_unknown(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(install.platform, "machine", lambda: "riscv64")

    with pytest.raises(SystemExit):
        install.host_arch()

    assert "Arquitetura não suportada" in capsys.readouterr().out


def test_artifact_name_per_arch() -> None:
    assert install.artifact_name("x86_64") == "app_launcher-x86_64"
    assert install.artifact_name("aarch64") == "app_launcher-aarch64"


@pytest.mark.parametrize(
    ("machine", "expected"),
    [(62, "x86_64"), (183, "aarch64")],
)
def test_binary_arch_reads_elf_machine(tmp_path, machine: int, expected: str) -> None:
    path = tmp_path / "app_launcher"
    path.write_bytes(_elf_header(machine))

    assert install.binary_arch(str(path)) == expected


def test_binary_arch_big_endian(tmp_path) -> None:
    path = tmp_path / "app_launcher"
    path.write_bytes(_elf_header(183, little_endian=False))

    assert install.binary_arch(str(path)) == "aarch64"


def test_binary_arch_unknown_or_invalid(tmp_path) -> None:
    path = tmp_path / "app_launcher"
    path.write_bytes(b"#!/bin/sh\n")
    assert install.binary_arch(str(path)) is None
    assert install.binary_arch(str(tmp_path / "missing")) is None

    path.write_bytes(_elf_header(3))
    assert install.binary_arch(str(path)) is None


def test_ensure_binary_arch_accepts_expected(tmp_path) -> None:
    path = tmp_path / "app_launcher"
    path.write_bytes(_elf_header(62))

    install.ensure_binary_arch(str(path), "x86_64")


def test_ensure_binary_arch_rejects_mismatch(
    tmp_path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "app_launcher"
    path.write_bytes(_elf_header(183))

    with pytest.raises(SystemExit):
        install.ensure_binary_arch(str(path), "x86_64")

    output = capsys.readouterr().out
    assert "esperado x86_64" in output
    assert "--arch x86_64" in output


def test_build_dispatches_to_cross_build(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(install, "host_arch", lambda: "x86_64")
    called: dict[str, str] = {}

    def fake_cross_build(arch: str) -> str:
        called["arch"] = arch
        return "/tmp/app_launcher-aarch64"

    monkeypatch.setattr(install, "cross_build", fake_cross_build)

    assert install.build("aarch64") == "/tmp/app_launcher-aarch64"
    assert called == {"arch": "aarch64"}


def test_cross_build_rejects_unsupported_direction(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(install, "host_arch", lambda: "aarch64")

    with pytest.raises(SystemExit):
        install.cross_build("x86_64")

    assert "não é suportado" in capsys.readouterr().out


def test_install_rejects_foreign_arch(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(install, "host_arch", lambda: "x86_64")

    with pytest.raises(SystemExit):
        install.install("aarch64")

    assert "não é possível instalar" in capsys.readouterr().out
