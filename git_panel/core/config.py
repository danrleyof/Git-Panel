"""Configuracao persistida: repositorios monitorados e agenda de push automatico."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import paths

CONFIG_VERSION = 1

MODE_COMMIT_PUSH = "commit_push"
MODE_PUSH_ONLY = "push_only"
VALID_MODES = (MODE_COMMIT_PUSH, MODE_PUSH_ONLY)

DEFAULT_COMMIT_MESSAGE = "chore(auto-sync): {date} {time}"

THEME_SYSTEM = "system"
THEME_LIGHT = "light"
THEME_DARK = "dark"
VALID_THEMES = (THEME_SYSTEM, THEME_LIGHT, THEME_DARK)


@dataclass
class AutoSync:
    enabled: bool = False
    time: str = "18:00"
    days: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)  # 0=segunda ... 6=domingo (datetime.weekday)
    mode: str = MODE_COMMIT_PUSH
    commit_message: str = DEFAULT_COMMIT_MESSAGE
    pull_before_push: bool = True
    skip_hooks: bool = False
    last_slot: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["days"] = list(self.days)
        return data

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> "AutoSync":
        raw = raw or {}
        days = raw.get("days", (0, 1, 2, 3, 4, 5, 6))
        mode = raw.get("mode", MODE_COMMIT_PUSH)
        return cls(
            enabled=bool(raw.get("enabled", False)),
            time=str(raw.get("time", "18:00")),
            days=tuple(int(d) for d in days if 0 <= int(d) <= 6) or (0, 1, 2, 3, 4, 5, 6),
            mode=mode if mode in VALID_MODES else MODE_COMMIT_PUSH,
            commit_message=str(raw.get("commit_message") or DEFAULT_COMMIT_MESSAGE),
            pull_before_push=bool(raw.get("pull_before_push", True)),
            skip_hooks=bool(raw.get("skip_hooks", False)),
            last_slot=raw.get("last_slot"),
        )


@dataclass
class RepoEntry:
    path: str
    name: str
    remote: str = "origin"
    auto_sync: AutoSync = field(default_factory=AutoSync)
    last_sync: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "name": self.name,
            "remote": self.remote,
            "auto_sync": self.auto_sync.to_dict(),
            "last_sync": self.last_sync,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "RepoEntry":
        return cls(
            path=str(raw["path"]),
            name=str(raw.get("name") or Path(raw["path"]).name),
            remote=str(raw.get("remote") or "origin"),
            auto_sync=AutoSync.from_dict(raw.get("auto_sync")),
            last_sync=raw.get("last_sync"),
        )


class ConfigStore:
    """Le e grava o config.json de forma atomica (tmp + replace)."""

    def __init__(self, file: Path | None = None) -> None:
        self.file = file or paths.config_file()
        self.repos: list[RepoEntry] = []
        self.theme: str = THEME_SYSTEM
        self.load()

    def load(self) -> None:
        self.repos = []
        self.theme = THEME_SYSTEM
        if not self.file.exists():
            return
        try:
            raw = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        theme = raw.get("theme")
        if theme in VALID_THEMES:
            self.theme = theme
        for item in raw.get("repos", []):
            try:
                self.repos.append(RepoEntry.from_dict(item))
            except (KeyError, TypeError, ValueError):
                continue

    def set_theme(self, mode: str) -> str:
        self.theme = mode if mode in VALID_THEMES else THEME_SYSTEM
        self.save()
        return self.theme

    def save(self) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": CONFIG_VERSION, "theme": self.theme, "repos": [r.to_dict() for r in self.repos]}
        fd, tmp = tempfile.mkstemp(dir=self.file.parent, prefix=".config-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, ensure_ascii=False)
                fh.write("\n")
            os.replace(tmp, self.file)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def get(self, path: str) -> RepoEntry | None:
        key = str(Path(path).expanduser().resolve())
        for repo in self.repos:
            if str(Path(repo.path).resolve()) == key:
                return repo
        return None

    def add_repo(self, path: str, name: str | None = None) -> RepoEntry:
        resolved = str(Path(path).expanduser().resolve())
        existing = self.get(resolved)
        if existing is not None:
            return existing
        entry = RepoEntry(path=resolved, name=name or Path(resolved).name)
        self.repos.append(entry)
        self.save()
        return entry

    def remove_repo(self, path: str) -> bool:
        entry = self.get(path)
        if entry is None:
            return False
        self.repos.remove(entry)
        self.save()
        return True

    def update_last_sync(self, path: str, result: dict[str, Any]) -> None:
        entry = self.get(path)
        if entry is None:
            return
        entry.last_sync = result
        self.save()

    def claim_slot(self, path: str, slot: str) -> bool:
        """Marca o slot como executado antes de rodar, para nao repetir em caso de crash."""
        entry = self.get(path)
        if entry is None:
            return False
        entry.auto_sync.last_slot = slot
        self.save()
        return True
