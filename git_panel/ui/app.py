"""Ponto de entrada da interface Qt."""

from __future__ import annotations

import os
import signal
import sys

from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from ..core.config import ConfigStore
from .main_window import MainWindow
from .theme import apply_theme

SERVER_NAME = "git-panel-single-instance"


def _notify_running_instance() -> bool:
    """Se ja existe um Git-Panel aberto, pede para ele mostrar a janela e devolve True."""
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if not sock.waitForConnected(120):
        return False
    sock.write(b"show")
    sock.flush()
    sock.waitForBytesWritten(120)
    sock.disconnectFromServer()
    return True


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Git-Panel")
    app.setOrganizationName("GitPanel")
    app.setStyle("Fusion")
    # Alt+F4 esconde a janela para a bandeja; o processo continua rodando.
    app.setQuitOnLastWindowClosed(False)

    if _notify_running_instance():
        return 0

    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    server.listen(SERVER_NAME)

    apply_theme(app, ConfigStore().theme)

    window = MainWindow()
    window.show()

    def on_connection() -> None:
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            if conn is not None:
                conn.readAll()
                conn.disconnectFromServer()
                window._show_from_tray()

    server.newConnection.connect(on_connection)

    # Ctrl+C / SIGTERM encerram na hora (o handler antigo so chamava app.quit() e travava).
    def hard_exit(code: int) -> None:
        try:
            window.tray.hide() if window.tray is not None else None
            window.hide()
            server.close()
            QLocalServer.removeServer(SERVER_NAME)
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(code)

    signal.signal(signal.SIGINT, lambda *_: hard_exit(130))
    signal.signal(signal.SIGTERM, lambda *_: hard_exit(143))
    heartbeat = QTimer()
    heartbeat.timeout.connect(lambda: None)
    heartbeat.start(400)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
