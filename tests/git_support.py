"""Fixtures de git de verdade em diretorio temporario (bare + clones)."""

from __future__ import annotations

import subprocess
from pathlib import Path


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        env={
            "PATH": __import__("os").environ.get("PATH", ""),
            "HOME": str(cwd),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Teste",
            "GIT_AUTHOR_EMAIL": "teste@example.com",
            "GIT_COMMITTER_NAME": "Teste",
            "GIT_COMMITTER_EMAIL": "teste@example.com",
            "LC_ALL": "C",
        },
        timeout=60,
    )
    if proc.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} falhou em {cwd}: {proc.stderr or proc.stdout}")
    return proc.stdout.strip()


def make_bare_with_remote(tmp: Path, branch: str = "main") -> tuple[Path, Path]:
    """Cria bare remote.git + seed com um commit inicial e push para main."""
    bare = tmp / "remote.git"
    git(tmp, "init", "--bare", "-b", branch, str(bare))
    seed = tmp / "seed"
    git(tmp, "clone", str(bare), str(seed))
    git(seed, "checkout", "-b", branch)
    (seed / "README.md").write_text("# projeto\nlinha base\n", encoding="utf-8")
    git(seed, "add", "-A")
    git(seed, "commit", "-m", "initial")
    git(seed, "push", "-u", "origin", branch)
    return bare, seed


def clone_work(bare: Path, dest: Path) -> Path:
    git(dest.parent, "clone", str(bare), str(dest))
    git(dest, "config", "user.email", "teste@example.com")
    git(dest, "config", "user.name", "Teste")
    return dest


def remote_subject(bare: Path, branch: str = "main") -> str:
    return git(bare, "log", "-1", "--format=%s", branch)


def remote_head(bare: Path, branch: str = "main") -> str:
    return git(bare, "rev-parse", branch)


def remote_count(bare: Path, branch: str = "main") -> int:
    return int(git(bare, "rev-list", "--count", branch))


def git_try(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    """Roda git permitindo falha (ex.: rebase/merge que para em conflito)."""
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        env={
            "PATH": __import__("os").environ.get("PATH", ""),
            "HOME": str(cwd),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Teste",
            "GIT_AUTHOR_EMAIL": "teste@example.com",
            "GIT_COMMITTER_NAME": "Teste",
            "GIT_COMMITTER_EMAIL": "teste@example.com",
            "GIT_EDITOR": "true",
            "LC_ALL": "C",
        },
        timeout=60,
    )
