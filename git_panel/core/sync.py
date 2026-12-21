"""Motor do push automatico: fetch, commit opcional, rebase e push sem force."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from . import paths
from .config import (
    DEFAULT_COMMIT_MESSAGE,
    MODE_COMMIT_PUSH,
    MODE_PUSH_ONLY,
    AutoSync,
    ConfigStore,
    RepoEntry,
)
from .git_runner import run_git
from .repo import Change, parse_status_v2, suggest_commit_message

STATUS_OK = "ok"
STATUS_NO_CHANGES = "no_changes"
STATUS_SKIPPED = "skipped"
STATUS_CONFLICT = "conflict"
STATUS_ERROR = "error"

LOCK_STALE_SECONDS = 2 * 60 * 60


@dataclass
class SyncResult:
    status: str
    detail: str
    at: str
    actions: list[str] = field(default_factory=list)
    commit: str = ""
    ahead: int = 0
    behind: int = 0
    pushed: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def ok(self) -> bool:
        return self.status in (STATUS_OK, STATUS_NO_CHANGES)

    @property
    def label(self) -> str:
        when = self.at.replace("T", " ")[:16]
        return f"{when}  {self.status}: {self.detail}"


# --- lock por repositorio -------------------------------------------------


def _lock_path(repo_path: str) -> Path:
    digest = hashlib.sha1(str(Path(repo_path).resolve()).encode("utf-8")).hexdigest()[:16]
    return paths.locks_dir() / f"{digest}.lock"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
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


def _try_acquire_lock(repo_path: str) -> Path | None:
    lock = _lock_path(repo_path)
    lock.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if _lock_is_stale(lock):
                try:
                    lock.unlink()
                except OSError:
                    pass
                continue
            return None
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"pid": os.getpid(), "at": time.time()}))
        return lock
    return None


def _lock_is_stale(lock: Path) -> bool:
    try:
        age = time.time() - lock.stat().st_mtime
        if age > LOCK_STALE_SECONDS:
            return True
        raw = json.loads(lock.read_text(encoding="utf-8") or "{}")
        pid = int(raw.get("pid", 0))
        return not _pid_alive(pid)
    except (OSError, ValueError, json.JSONDecodeError):
        return True


def _release_lock(lock: Path | None) -> None:
    if lock is None:
        return
    try:
        lock.unlink()
    except OSError:
        pass


# --- helpers ---------------------------------------------------------------


def _refresh_status(path: str) -> dict | None:
    res = run_git(path, "status", "--porcelain=v2", "--branch")
    if not res.ok:
        return None
    return parse_status_v2(res.stdout)


def _format_commit_message(auto: AutoSync, now: datetime) -> str:
    template = auto.commit_message or DEFAULT_COMMIT_MESSAGE
    try:
        msg = template.format(date=now.date().isoformat(), time=now.strftime("%H:%M"))
    except (KeyError, IndexError, ValueError):
        msg = DEFAULT_COMMIT_MESSAGE.format(date=now.date().isoformat(), time=now.strftime("%H:%M"))
    return msg.strip() or f"chore(auto-sync): {now.date().isoformat()} {now.strftime('%H:%M')}"


def _append_log(entry: RepoEntry, result: SyncResult, log_file: Path | None) -> None:
    target = log_file or paths.sync_log_file()
    record = {"path": entry.path, "name": entry.name, **result.to_dict()}
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def read_log(limit: int = 200, log_file: Path | None = None) -> list[dict]:
    target = log_file or paths.sync_log_file()
    if not target.exists():
        return []
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]
    out: list[dict] = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


# --- motor -----------------------------------------------------------------


def run_sync(
    entry: RepoEntry,
    *,
    now: datetime | None = None,
    log_file: Path | None = None,
    store: ConfigStore | None = None,
) -> SyncResult:
    """Sincroniza um repositorio: fetch -> (commit) -> (rebase) -> push.

    Nunca usa --force, nunca commita em HEAD destacado, nunca toca arquivos ignorados.
    """
    now = now or datetime.now()
    auto = entry.auto_sync
    at = now.isoformat(timespec="seconds")

    def finish(result: SyncResult) -> SyncResult:
        _append_log(entry, result, log_file)
        if store is not None:
            store.update_last_sync(entry.path, result.to_dict())
        return result

    path = entry.path
    if not Path(path).is_dir():
        return finish(SyncResult(STATUS_ERROR, f"pasta nao existe: {path}", at))

    top = run_git(path, "rev-parse", "--show-toplevel")
    if not top.ok:
        return finish(SyncResult(STATUS_ERROR, "nao e um repositorio git", at))

    lock = _try_acquire_lock(path)
    if lock is None:
        return finish(SyncResult(STATUS_SKIPPED, "ja existe um sync rodando para este repositorio", at))
    try:
        return finish(_sync_locked(entry, auto, now, at))
    finally:
        _release_lock(lock)


def _sync_locked(entry: RepoEntry, auto: AutoSync, now: datetime, at: str) -> SyncResult:
    path = entry.path
    actions: list[str] = []

    branch_res = run_git(path, "symbolic-ref", "--quiet", "--short", "HEAD")
    if not branch_res.ok or not branch_res.out:
        return SyncResult(STATUS_SKIPPED, "HEAD destacado; nenhum push feito", at)
    branch = branch_res.out

    upstream_res = run_git(path, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if not upstream_res.ok or not upstream_res.out:
        return SyncResult(STATUS_ERROR, f"branch '{branch}' nao tem upstream configurado", at)
    upstream = upstream_res.out
    remote_name = upstream.split("/", 1)[0]

    fetch = run_git(path, "fetch", "--prune", remote_name, timeout=180)
    if not fetch.ok:
        return SyncResult(STATUS_ERROR, f"fetch falhou: {fetch.err or fetch.out}", at, actions=actions)

    info = _refresh_status(path)
    if info is None:
        return SyncResult(STATUS_ERROR, "nao consegui ler o status depois do fetch", at, actions=actions)

    dirty = info["dirty"]
    if dirty and auto.mode == MODE_PUSH_ONLY:
        return SyncResult(
            STATUS_SKIPPED,
            f"{len(dirty)} alteracao(oes) local(is) sem commit (modo so push)",
            at,
            actions=actions,
            ahead=info["ahead"],
            behind=info["behind"],
        )

    commit_sha = ""
    if dirty and auto.mode == MODE_COMMIT_PUSH:
        add = run_git(path, "add", "-A")
        if not add.ok:
            return SyncResult(STATUS_ERROR, f"git add falhou: {add.err or add.out}", at, actions=actions)
        staged = run_git(path, "diff", "--cached", "--quiet")
        if staged.returncode not in (0, 1):
            return SyncResult(STATUS_ERROR, f"git diff falhou: {staged.err}", at, actions=actions)
        if staged.returncode == 1:
            msg = _format_commit_message(auto, now)
            commit_args = ["commit", "-m", msg]
            if auto.skip_hooks:
                commit_args.append("--no-verify")
            commit = run_git(path, *commit_args, timeout=180)
            if not commit.ok:
                return SyncResult(
                    STATUS_ERROR,
                    f"commit falhou: {commit.err or commit.out}".strip()[:500],
                    at,
                    actions=actions,
                )
            sha = run_git(path, "rev-parse", "--short", "HEAD")
            commit_sha = sha.out if sha.ok else ""
            actions.append(f"commit {commit_sha}: {msg}")
            info = _refresh_status(path) or info

    if info["behind"] > 0:
        if not auto.pull_before_push:
            return SyncResult(
                STATUS_SKIPPED,
                f"remoto esta {info['behind']} commit(s) a frente e o pull automatico esta desligado",
                at,
                actions=actions,
                ahead=info["ahead"],
                behind=info["behind"],
            )
        pull = run_git(path, "pull", "--rebase", "--autostash", timeout=300)
        if not pull.ok:
            unmerged = run_git(path, "diff", "--name-only", "--diff-filter=U")
            conflicted = [line for line in unmerged.stdout.splitlines() if line.strip()]
            run_git(path, "rebase", "--abort")
            detail = "conflito no rebase" + (": " + ", ".join(conflicted[:8]) if conflicted else f": {pull.err or pull.out}"[:400])
            return SyncResult(STATUS_CONFLICT, detail, at, actions=actions, commit=commit_sha)
        actions.append("pull --rebase")
        info = _refresh_status(path) or info

    if info["ahead"] == 0:
        return SyncResult(
            STATUS_NO_CHANGES,
            "tudo igual ao GitHub",
            at,
            actions=actions,
            commit=commit_sha,
            ahead=0,
            behind=info["behind"],
        )

    push = run_git(path, "push", timeout=300)
    if not push.ok:
        # Corrida: alguem empurrou entre o fetch e o push. Um unico retry com rebase.
        refetch = run_git(path, "fetch", "--prune", remote_name, timeout=180)
        retry_ok = False
        if refetch.ok:
            pull = run_git(path, "pull", "--rebase", "--autostash", timeout=300)
            if pull.ok:
                push = run_git(path, "push", timeout=300)
                retry_ok = push.ok
                if retry_ok:
                    actions.append("pull --rebase (retry)")
            else:
                unmerged = run_git(path, "diff", "--name-only", "--diff-filter=U")
                conflicted = [line for line in unmerged.stdout.splitlines() if line.strip()]
                run_git(path, "rebase", "--abort")
                detail = "conflito no rebase" + (": " + ", ".join(conflicted[:8]) if conflicted else "")
                return SyncResult(STATUS_CONFLICT, detail, at, actions=actions, commit=commit_sha)
        if not push.ok:
            return SyncResult(
                STATUS_ERROR,
                f"push falhou: {(push.err or push.out).strip()[:500]}",
                at,
                actions=actions,
                commit=commit_sha,
            )
        if not retry_ok:
            return SyncResult(STATUS_ERROR, "push falhou apos retry", at, actions=actions, commit=commit_sha)

    actions.append(f"push {branch} -> {upstream}")
    after = _refresh_status(path) or info
    return SyncResult(
        STATUS_OK,
        f"enviado para {upstream}",
        at,
        actions=actions,
        commit=commit_sha,
        ahead=after["ahead"],
        behind=after["behind"],
        pushed=True,
    )


# --- commit manual ---------------------------------------------------------


def manual_commit(
    entry: RepoEntry,
    message: str = "",
    *,
    now: datetime | None = None,
    skip_hooks: bool = False,
) -> SyncResult:
    """Faz commit de todas as alteracoes nao ignoradas (git add -A).

    Se `message` vier vazio, a mensagem e gerada a partir dos arquivos alterados
    (Conventional Commits, ex.: "feat(ui): adiciona main_window.py"). Nunca faz
    push; para isso use o botao Push ou Commit + Push.
    """
    now = now or datetime.now()
    at = now.isoformat(timespec="seconds")
    path = entry.path
    if not Path(path).is_dir():
        return SyncResult(STATUS_ERROR, f"pasta nao existe: {path}", at)
    top = run_git(path, "rev-parse", "--show-toplevel")
    if not top.ok:
        return SyncResult(STATUS_ERROR, "nao e um repositorio git", at)

    lock = _try_acquire_lock(path)
    if lock is None:
        return SyncResult(STATUS_SKIPPED, "ja existe um sync rodando para este repositorio", at)
    try:
        return _manual_commit_locked(entry, message, at, skip_hooks)
    finally:
        _release_lock(lock)


def _manual_commit_locked(entry: RepoEntry, message: str, at: str, skip_hooks: bool) -> SyncResult:
    path = entry.path
    info = _refresh_status(path)
    if info is None:
        return SyncResult(STATUS_ERROR, "nao consegui ler o status do repositorio", at)
    changes: list[Change] = list(info["dirty"])
    if not changes:
        return SyncResult(STATUS_NO_CHANGES, "nada para commitar", at)

    add = run_git(path, "add", "-A")
    if not add.ok:
        return SyncResult(STATUS_ERROR, f"git add falhou: {add.err or add.out}", at)
    staged = run_git(path, "diff", "--cached", "--quiet")
    if staged.returncode not in (0, 1):
        return SyncResult(STATUS_ERROR, f"git diff falhou: {staged.err}", at)
    if staged.returncode == 0:
        return SyncResult(STATUS_NO_CHANGES, "nada para commitar", at)

    msg = message.strip() or suggest_commit_message(changes)
    commit_args = ["commit", "-m", msg]
    if skip_hooks:
        commit_args.append("--no-verify")
    commit = run_git(path, *commit_args, timeout=180)
    if not commit.ok:
        return SyncResult(STATUS_ERROR, f"commit falhou: {(commit.err or commit.out).strip()[:500]}", at)
    sha_res = run_git(path, "rev-parse", "--short", "HEAD")
    sha = sha_res.out if sha_res.ok else ""
    after = _refresh_status(path) or info
    return SyncResult(
        STATUS_OK,
        msg,
        at,
        actions=[f"commit {sha}: {msg}".strip()],
        commit=sha,
        ahead=after["ahead"],
        behind=after["behind"],
    )
