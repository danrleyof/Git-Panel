"""Cliente minimo da API REST do GitHub. Token vem do gh CLI, do ambiente ou de arquivo 0600."""

from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from typing import Any

from . import paths

API_BASE = "https://api.github.com"
TIMEOUT = 30


class GitHubError(RuntimeError):
    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


def _token_file():
    return paths.config_dir() / "token"


def load_saved_token() -> str | None:
    path = _token_file()
    if not path.exists():
        return None
    try:
        token = path.read_text(encoding="utf-8").strip()
        return token or None
    except OSError:
        return None


def save_token(token: str) -> None:
    path = _token_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(token.strip())
    if os.name != "nt":
        os.chmod(path, 0o600)


def resolve_token() -> str | None:
    """Ordem: variavel de ambiente, token salvo pelo painel, gh auth token."""
    for env_name in ("GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(env_name)
        if value and value.strip():
            return value.strip()
    saved = load_saved_token()
    if saved:
        return saved
    try:
        res = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            timeout=10,
            stdin=subprocess.DEVNULL,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    token = res.stdout.strip()
    return token if res.returncode == 0 and token else None


def api_request(method: str, path: str, token: str | None, body: dict[str, Any] | None = None) -> Any:
    if not token:
        raise GitHubError("sem token do GitHub (rode 'gh auth login' ou conecte pelo painel)")
    url = path if path.startswith("http") else f"{API_BASE}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method.upper())
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "git-panel/0.1")
    req.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            payload = json.loads(exc.read().decode("utf-8"))
            detail = payload.get("message", "")
        except (ValueError, OSError):
            pass
        raise GitHubError(f"GitHub {exc.code}: {detail or exc.reason}", status=exc.code) from exc
    except urllib.error.URLError as exc:
        raise GitHubError(f"falha de rede: {exc.reason}") from exc


def fetch_bytes(url: str, token: str | None = None, limit: int = 4_000_000) -> bytes:
    """Baixa um recurso binario (ex.: avatar do usuario) com User-Agent do painel."""
    if not url:
        raise GitHubError("url vazia")
    req = urllib.request.Request(url, headers={"User-Agent": "git-panel/0.1"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.read(limit)
    except urllib.error.URLError as exc:
        raise GitHubError(f"falha de rede: {exc.reason}") from exc
    except OSError as exc:
        raise GitHubError(f"falha ao baixar recurso: {exc}") from exc


def current_user(token: str | None) -> dict:
    return api_request("GET", "/user", token)


def repo_info(slug: str, token: str | None) -> dict:
    return api_request("GET", f"/repos/{slug}", token)


def list_pulls(slug: str, token: str | None, state: str = "open") -> list[dict]:
    return api_request("GET", f"/repos/{slug}/pulls?state={state}&per_page=50", token)


def pull_detail(slug: str, token: str | None, number: int) -> dict:
    return api_request("GET", f"/repos/{slug}/pulls/{number}", token)


def pull_files(slug: str, token: str | None, number: int) -> list[dict]:
    return api_request("GET", f"/repos/{slug}/pulls/{number}/files?per_page=100", token)


def contributors(slug: str, token: str | None) -> list[dict]:
    return api_request("GET", f"/repos/{slug}/contributors?per_page=30", token)


def merge_pull(slug: str, token: str | None, number: int, method: str = "merge") -> dict:
    if method not in ("merge", "squash", "rebase"):
        raise ValueError(f"metodo de merge invalido: {method}")
    return api_request("PUT", f"/repos/{slug}/pulls/{number}/merge", token, {"merge_method": method})
