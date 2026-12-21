"""Executa o binario git como subprocesso e devolve resultado tipado. Nunca usa shell."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GitResult:
    args: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    @property
    def out(self) -> str:
        return self.stdout.strip()

    @property
    def err(self) -> str:
        return self.stderr.strip()


def _base_env() -> dict[str, str]:
    env = os.environ.copy()
    # Nunca deixa o git abrir prompt interativo no meio de um sync agendado.
    env["GIT_TERMINAL_PROMPT"] = "0"
    # Mensagens sempre em ingles para os parsers nao dependerem do locale.
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    return env


def run_git(cwd: str | Path, *args: str, timeout: int = 120) -> GitResult:
    cwd_path = Path(cwd)
    if not cwd_path.exists():
        return GitResult(args=tuple(args), returncode=127, stdout="", stderr=f"caminho nao existe: {cwd_path}")
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(cwd_path),
            env=_base_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        return GitResult(args=tuple(args), returncode=127, stdout="", stderr="git nao encontrado no PATH")
    except subprocess.TimeoutExpired:
        return GitResult(args=tuple(args), returncode=124, stdout="", stderr=f"git {' '.join(args)} excedeu {timeout}s")
    return GitResult(args=tuple(args), returncode=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)
