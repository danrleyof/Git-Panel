"""Daemon headless: verifica a agenda e dispara o sync dos repositorios vencidos."""

from __future__ import annotations

import os
import signal
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from . import paths, scheduler
from .config import ConfigStore, RepoEntry
from .sync import SyncResult, run_sync


def read_daemon_pid() -> int | None:
    try:
        raw = paths.daemon_pid_file().read_text(encoding="utf-8").strip()
        return int(raw)
    except (OSError, ValueError):
        return None


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def daemon_alive() -> bool:
    pid = read_daemon_pid()
    return pid is not None and _pid_alive(pid) and pid != os.getpid()


def run_due(store: ConfigStore, now: datetime | None = None, log_file: Path | None = None) -> list[tuple[RepoEntry, SyncResult]]:
    """Roda o sync de todos os repositorios cuja agenda venceu e ainda nao foi executada."""
    now = now or datetime.now()
    done: list[tuple[RepoEntry, SyncResult]] = []
    for entry in list(store.repos):
        auto = entry.auto_sync
        if not scheduler.is_due(auto, now):
            continue
        slot = scheduler.last_slot_before(auto, now)
        if slot is None:
            continue
        if not store.claim_slot(entry.path, scheduler.slot_id(slot)):
            continue
        result = run_sync(entry, now=now, log_file=log_file, store=store)
        done.append((entry, result))
    return done


def daemon_loop(tick_seconds: float = 20.0, once: bool = False, log_file: Path | None = None) -> int:
    stop = threading.Event()

    def _handle(_signum, _frame):
        stop.set()

    if not once:
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, _handle)
            except (ValueError, OSError):
                pass
        pid_file = paths.daemon_pid_file()
        pid_file.parent.mkdir(parents=True, exist_ok=True)
        existing = read_daemon_pid()
        if existing and existing != os.getpid() and _pid_alive(existing):
            print(f"git-panel daemon ja rodando (pid {existing})", file=sys.stderr)
            return 1
        pid_file.write_text(str(os.getpid()), encoding="utf-8")

    try:
        while True:
            store = ConfigStore()
            for entry, result in run_due(store, log_file=log_file):
                print(f"[{result.at}] {entry.name}: {result.status} - {result.detail}", flush=True)
            if once or stop.is_set():
                break
            stop.wait(tick_seconds)
    finally:
        if not once:
            try:
                if read_daemon_pid() == os.getpid():
                    paths.daemon_pid_file().unlink()
            except OSError:
                pass
    return 0
