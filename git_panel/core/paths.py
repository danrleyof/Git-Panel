"""Resolve a raiz de clone e o diretorio de configuracao em Linux e Windows."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

APP_DIR_NAME = "git-panel"


def _dir_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path, prefix=".git-panel-probe-", delete=True):
            return True
    except OSError:
        return False


def clone_root() -> Path:
    """Pasta onde os clones caem.

    Linux/macOS: pasta do usuario (Path.home()).
    Windows: raiz do disco onde o Windows esta (C:\\). A raiz de C: costuma
    exigir elevacao; se nao der para escrever, cai para a pasta do usuario.
    """
    home = Path.home()
    if sys.platform != "win32":
        return home
    drive = os.environ.get("SystemDrive", "C:")
    root = Path(drive + "\\")
    return root if _dir_writable(root) else home


def config_dir() -> Path:
    """~/.config/git-panel no Linux, %APPDATA%\\git-panel no Windows."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / APP_DIR_NAME


def config_file() -> Path:
    return config_dir() / "config.json"


def locks_dir() -> Path:
    return config_dir() / "locks"


def sync_log_file() -> Path:
    return config_dir() / "sync.log"


def daemon_pid_file() -> Path:
    return config_dir() / "daemon.pid"
