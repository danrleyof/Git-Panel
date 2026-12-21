"""Notificacoes nativas via bandeja do sistema, com nivel visual."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QSystemTrayIcon

_ICONS = {
    "info": QSystemTrayIcon.MessageIcon.Information,
    "warn": QSystemTrayIcon.MessageIcon.Warning,
    "error": QSystemTrayIcon.MessageIcon.Critical,
}


def notify(window: Any, title: str, body: str, level: str = "info", ms: int = 7000) -> bool:
    """Mostra notificacao nativa se houver bandeja; devolve se conseguiu."""
    tray = getattr(window, "tray", None)
    if tray is None:
        return False
    tray.showMessage(title, body, _ICONS.get(level, _ICONS["info"]), ms)
    return True
