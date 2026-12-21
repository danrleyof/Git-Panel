"""Registro do daemon para iniciar com o sistema: systemd --user no Linux, schtasks no Windows."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SERVICE_NAME = "git-panel.service"
TASK_NAME = "GitPanelAutoSync"


def _python_for_service() -> str:
    if sys.platform == "win32":
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        return str(pythonw if pythonw.exists() else Path(sys.executable))
    return sys.executable


def _linux_unit_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / "systemd" / "user" / SERVICE_NAME


def _daemon_command() -> str:
    """Linha de comando do daemon; no binario empacotado (PyInstaller) chama o proprio exe."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" daemon'
    return f'"{_python_for_service()}" -m git_panel daemon'


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=60)


def install_autostart() -> tuple[bool, str]:
    command = _daemon_command()
    if sys.platform == "win32":
        res = _run(["schtasks", "/Create", "/TN", TASK_NAME, "/TR", command, "/SC", "ONLOGON", "/RL", "LIMITED", "/F"])
        if res.returncode != 0:
            return False, (res.stderr or res.stdout).strip()
        return True, f"tarefa agendada criada: {TASK_NAME} (executa no logon)"

    unit = f"""[Unit]
Description=Git Panel - push automatico agendado
After=network-online.target

[Service]
Type=simple
ExecStart={command}
Restart=on-failure
RestartSec=15

[Install]
WantedBy=default.target
"""
    unit_path = _linux_unit_path()
    unit_path.parent.mkdir(parents=True, exist_ok=True)
    unit_path.write_text(unit, encoding="utf-8")
    reload_res = _run(["systemctl", "--user", "daemon-reload"])
    if reload_res.returncode != 0:
        return False, f"unidade escrita em {unit_path}, mas systemctl falhou: {(reload_res.stderr or reload_res.stdout).strip()}"
    enable_res = _run(["systemctl", "--user", "enable", "--now", SERVICE_NAME])
    if enable_res.returncode != 0:
        return False, f"unidade escrita em {unit_path}, mas enable falhou: {(enable_res.stderr or enable_res.stdout).strip()}"
    return True, f"servico systemd --user ativo: {SERVICE_NAME}"


def uninstall_autostart() -> tuple[bool, str]:
    if sys.platform == "win32":
        res = _run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"])
        if res.returncode != 0:
            return False, (res.stderr or res.stdout).strip()
        return True, f"tarefa removida: {TASK_NAME}"
    _run(["systemctl", "--user", "disable", "--now", SERVICE_NAME])
    unit_path = _linux_unit_path()
    try:
        unit_path.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        return False, str(exc)
    _run(["systemctl", "--user", "daemon-reload"])
    return True, f"servico removido: {SERVICE_NAME}"


def autostart_status() -> str:
    if sys.platform == "win32":
        res = _run(["schtasks", "/Query", "/TN", TASK_NAME])
        return "instalado" if res.returncode == 0 else "nao instalado"
    if not _linux_unit_path().exists():
        return "nao instalado"
    res = _run(["systemctl", "--user", "is-active", SERVICE_NAME])
    return f"instalado ({res.stdout.strip() or 'inativo'})"
