"""Inspecao de repositorios locais: branch, remota, ahead/behind e arquivos alterados."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from . import paths
from .git_runner import GitResult, run_git

_SLUG_RE = re.compile(r"^[\w.-]+/[\w.-]+$")


_GITHUB_HOSTS = ("github.com", "www.github.com")


def parse_remote_slug(url: str | None) -> str | None:
    """Extrai 'owner/repo' de URLs https, ssh ou scp-like do GitHub.

    Retorna None para caminhos locais, file:// e hosts que nao sejam github.com.
    """
    if not url:
        return None
    raw = url.strip()
    if raw.startswith(("/", ".", "~", "file://")):
        return None
    if raw.startswith("git@") or ("://" not in raw and ":" in raw):
        # git@github.com:owner/repo.git
        host, _, tail = raw.partition(":")
        if host.split("@")[-1].lower() not in _GITHUB_HOSTS:
            return None
        parts = tail.strip("/").split("/")
    else:
        parsed = urlparse(raw)
        if (parsed.hostname or "").lower() not in _GITHUB_HOSTS:
            return None
        parts = parsed.path.strip("/").split("/")
    if len(parts) < 2:
        return None
    slug = f"{parts[-2]}/{parts[-1]}"
    if slug.endswith(".git"):
        slug = slug[:-4]
    return slug if _SLUG_RE.match(slug) else None


@dataclass(frozen=True)
class Change:
    status: str  # ex.: "M", "??", "A", "D", "R", "UU"
    path: str

    @property
    def label(self) -> str:
        return f"{self.status:>2}  {self.path}"


@dataclass
class RepoStatus:
    path: str
    name: str
    is_repo: bool = False
    branch: str = ""
    detached: bool = False
    upstream: str = ""
    remote_url: str = ""
    slug: str | None = None
    ahead: int = 0
    behind: int = 0
    dirty: list[Change] = field(default_factory=list)
    error: str = ""

    @property
    def has_upstream(self) -> bool:
        return bool(self.upstream)

    @property
    def summary(self) -> str:
        if not self.is_repo:
            return self.error or "nao e um repositorio git"
        bits = [self.branch or "HEAD"]
        if self.ahead:
            bits.append(f"↑{self.ahead}")
        if self.behind:
            bits.append(f"↓{self.behind}")
        if self.dirty:
            bits.append(f"●{len(self.dirty)}")
        return " ".join(bits)


def toplevel(path: str | Path) -> str | None:
    res = run_git(path, "rev-parse", "--show-toplevel")
    return res.out if res.ok and res.out else None


def get_remote_url(path: str | Path, remote: str = "origin") -> str | None:
    res = run_git(path, "remote", "get-url", remote)
    return res.out if res.ok and res.out else None


def parse_status_v2(text: str) -> dict:
    """Le a saida de 'git status --porcelain=v2 --branch'."""
    info: dict = {"branch": "", "upstream": "", "ahead": 0, "behind": 0, "dirty": []}
    for line in text.splitlines():
        if not line:
            continue
        if line.startswith("# "):
            key, _, value = line[2:].partition(" ")
            if key == "branch.head":
                info["branch"] = "" if value == "(detached)" else value
            elif key == "branch.upstream":
                info["upstream"] = value
            elif key == "branch.ab":
                m = re.match(r"\+(\d+) -(\d+)", value)
                if m:
                    info["ahead"], info["behind"] = int(m.group(1)), int(m.group(2))
            continue
        kind = line[0]
        if kind in ("1", "2"):
            parts = line.split(" ", 9 if kind == "2" else 8)
            xy = parts[1]
            # XY: usa X (index) e cai para Y (working tree) quando X e '.'
            status = xy[0] if xy[0] != "." else xy[1]
            path = parts[-1].split("\t", 1)[0]
            info["dirty"].append(Change(status=status, path=path))
        elif kind == "u":
            parts = line.split(" ", 10)
            info["dirty"].append(Change(status="UU", path=parts[-1].split("\t", 1)[0]))
        elif kind in ("?", "!"):
            path = line[2:]
            if kind == "?":
                info["dirty"].append(Change(status="??", path=path))
    return info


def inspect_repo(path: str | Path, remote: str = "origin") -> RepoStatus:
    path_str = str(Path(path).expanduser())
    status = RepoStatus(path=path_str, name=Path(path_str).name)
    if not Path(path_str).exists():
        status.error = "pasta nao existe"
        return status
    top = toplevel(path_str)
    if not top:
        status.error = "nao e um repositorio git"
        return status
    status.path = top
    status.name = Path(top).name
    status.is_repo = True

    res = run_git(top, "status", "--porcelain=v2", "--branch")
    if not res.ok:
        status.error = res.err or "falha ao ler status"
        return status
    info = parse_status_v2(res.stdout)
    status.branch = info["branch"]
    status.detached = not info["branch"]
    status.upstream = info["upstream"]
    status.ahead = info["ahead"]
    status.behind = info["behind"]
    status.dirty = info["dirty"]

    url = get_remote_url(top, remote)
    status.remote_url = url or ""
    status.slug = parse_remote_slug(url)
    return status


def list_branches(path: str | Path) -> list[dict]:
    """Branches locais e remotas: nome, atual, upstream e ultimo commit."""
    res = run_git(
        path,
        "for-each-ref",
        "--format=%(HEAD)|%(refname)|%(refname:short)|%(upstream:short)|%(objectname:short)|%(subject)",
        "refs/heads",
        "refs/remotes",
    )
    branches: list[dict] = []
    if not res.ok:
        return branches
    for line in res.stdout.splitlines():
        head, refname, name, upstream, sha, subject = (line.split("|", 5) + ["", "", "", "", "", ""])[:6]
        if name.endswith("/HEAD"):
            continue
        branches.append(
            {
                "current": head.strip() == "*",
                "name": name,
                "upstream": upstream,
                "sha": sha,
                "subject": subject,
                "remote": refname.startswith("refs/remotes/"),
            }
        )
    return branches


@dataclass
class CloneResult:
    ok: bool
    path: str = ""
    message: str = ""


def clone_repo(url: str, root: str | Path | None = None, name: str | None = None, timeout: int = 600) -> CloneResult:
    dest_root = Path(root) if root else paths.clone_root()
    dest_root.mkdir(parents=True, exist_ok=True)
    slug = parse_remote_slug(url)
    folder = name or (slug.split("/")[-1] if slug else Path(url.rstrip("/")).name.removesuffix(".git"))
    if not folder:
        return CloneResult(ok=False, message="nao consegui derivar o nome do repositorio a partir da URL")
    dest = dest_root / folder
    if dest.exists() and any(dest.iterdir()):
        return CloneResult(ok=False, message=f"destino ja existe e nao esta vazio: {dest}")
    res = run_git(dest_root, "clone", url, str(dest), timeout=timeout)
    if not res.ok:
        return CloneResult(ok=False, path=str(dest), message=res.err or res.out or "git clone falhou")
    return CloneResult(ok=True, path=str(dest), message="clonado")


# --- operacoes de branch ---------------------------------------------------


def validate_branch_name(path: str | Path, name: str) -> tuple[bool, str]:
    res = run_git(path, "check-ref-format", "--branch", name)
    if res.ok:
        return True, ""
    return False, res.err or res.out or "nome de branch invalido"


def current_branch(path: str | Path) -> str | None:
    res = run_git(path, "symbolic-ref", "--quiet", "--short", "HEAD")
    return res.out if res.ok and res.out else None


def create_branch(path: str | Path, name: str, start_point: str | None = None) -> GitResult:
    """Cria e ja troca para a branch nova (git switch -c)."""
    ok, message = validate_branch_name(path, name)
    if not ok:
        return GitResult(args=("switch", "-c", name), returncode=1, stdout="", stderr=message)
    args = ["switch", "-c", name]
    if start_point:
        args.append(start_point)
    return run_git(path, *args)


def switch_branch(path: str | Path, name: str) -> GitResult:
    return run_git(path, "switch", name)


def switch_to_remote_branch(path: str | Path, remote_branch: str, local_name: str | None = None) -> GitResult:
    """Cria branch local rastreando a remota: 'origin/feature' -> 'feature'."""
    local = local_name or remote_branch.split("/", 1)[-1]
    return run_git(path, "switch", "-c", local, "--track", remote_branch)


def delete_branch(path: str | Path, name: str, force: bool = False) -> GitResult:
    if current_branch(path) == name:
        return GitResult(
            args=("branch", "-d", name),
            returncode=1,
            stdout="",
            stderr=f"nao da para apagar a branch atual ({name}); troque de branch antes",
        )
    return run_git(path, "branch", "-D" if force else "-d", name)


def publish_branch(path: str | Path, name: str | None = None, remote: str = "origin") -> GitResult:
    """Publica a branch no remoto com upstream configurado (git push -u)."""
    branch = name or current_branch(path)
    if not branch:
        return GitResult(args=("push", "-u"), returncode=1, stdout="", stderr="HEAD destacado; nenhuma branch para publicar")
    return run_git(path, "push", "-u", remote, branch, timeout=300)


# --- diff de arquivo -------------------------------------------------------


def diff_for_file(path: str | Path, file_path: str, max_lines: int = 400) -> str:
    """Texto de diff de um arquivo contra o ultimo commit (ou conteudo, se nao rastreado)."""
    tracked = run_git(path, "ls-files", "--error-unmatch", "--", file_path)
    if not tracked.ok:
        full = Path(path) / file_path
        if full.is_dir():
            return f"(diretorio nao rastreado): {file_path}"
        try:
            text = full.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return f"(nao consegui ler {file_path}: {exc})"
        lines = text.splitlines()
        body = "\n".join(f"+{line}" for line in lines[:max_lines])
        extra = f"\n... (+{len(lines) - max_lines} linhas)" if len(lines) > max_lines else ""
        return f"novo arquivo (nao rastreado): {file_path}\n{body}{extra}"

    res = run_git(path, "diff", "--no-color", "HEAD", "--", file_path, timeout=60)
    if not res.ok:
        res = run_git(path, "diff", "--no-color", "--cached", "--", file_path, timeout=60)
    text = res.out
    if not text:
        return f"(sem diferencas contra o ultimo commit): {file_path}"
    lines = text.splitlines()
    if len(lines) > max_lines:
        return "\n".join(lines[:max_lines]) + f"\n... (+{len(lines) - max_lines} linhas)"
    return text


# --- historico de commits --------------------------------------------------


def _log_fields(line: str) -> list[str]:
    return (line.split("\x1f") + [""] * 7)[:7]


def commit_history(path: str | Path, limit: int = 60, ref: str = "HEAD") -> list[dict]:
    """Ultimos commits da ref (HEAD por padrao): sha, autor, data ISO, assunto e refs."""
    res = run_git(
        path,
        "log",
        f"-n{int(limit)}",
        "--date=iso-strict",
        "--format=%H%x1f%h%x1f%an%x1f%ae%x1f%aI%x1f%s%x1f%D",
        ref,
        "--",
    )
    commits: list[dict] = []
    if not res.ok:
        return commits
    for line in res.stdout.splitlines():
        if not line.strip():
            continue
        sha, short, author, email, date, subject, refs = _log_fields(line)
        commits.append(
            {
                "sha": sha,
                "short": short,
                "author": author,
                "email": email,
                "date": date,
                "subject": subject,
                "refs": [r.strip() for r in refs.split(",") if r.strip()],
            }
        )
    return commits


def commit_detail(path: str | Path, sha: str) -> dict:
    """Metadados, corpo e arquivos (status + linhas) de um commit."""
    res = run_git(
        path,
        "show",
        "-s",
        "--date=iso-strict",
        "--format=%H%x1f%h%x1f%an%x1f%ae%x1f%aI%x1f%s%x1f%b",
        sha,
    )
    if not res.ok:
        return {"sha": sha, "error": res.err or res.out or "commit nao encontrado", "files": []}
    full_sha, short, author, email, date, subject, body = _log_fields(res.stdout)
    detail = {
        "sha": full_sha or sha,
        "short": short,
        "author": author,
        "email": email,
        "date": date,
        "subject": subject,
        "body": body.strip(),
        "files": [],
    }
    names = run_git(path, "show", "--name-status", "-M", "--format=", sha)
    nums = run_git(path, "show", "--numstat", "-M", "--format=", sha)
    statuses: list[tuple[str, str]] = []
    if names.ok:
        for line in names.stdout.splitlines():
            if "\t" not in line:
                continue
            st, _, fname = line.partition("\t")
            statuses.append((st.split("\t")[0], fname))
    counts: list[tuple[int, int, bool]] = []
    if nums.ok:
        for line in nums.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            add, dele, fname = parts[0], parts[1], "\t".join(parts[2:])
            binary = add == "-" or dele == "-"
            counts.append((0 if binary else int(add or 0), 0 if binary else int(dele or 0), binary))
    for idx in range(max(len(statuses), len(counts))):
        st, fname = statuses[idx] if idx < len(statuses) else ("?", "?")
        additions, deletions, binary = counts[idx] if idx < len(counts) else (0, 0, False)
        detail["files"].append(
            {
                "status": st,
                "path": fname,
                "additions": additions,
                "deletions": deletions,
                "binary": binary,
            }
        )
    return detail


def commit_diff(path: str | Path, sha: str, file_path: str | None = None, max_lines: int = 1500) -> str:
    """Diff de um commit (inteiro ou de um arquivo) sem cor ANSI."""
    args = ["show", "--no-color", "--format=", "-M", sha]
    if file_path:
        args += ["--", file_path]
    res = run_git(path, *args, timeout=60)
    if not res.ok:
        return res.err or res.out or "falha ao gerar diff do commit"
    lines = res.stdout.splitlines()
    if len(lines) > max_lines:
        return "\n".join(lines[:max_lines]) + f"\n... (+{len(lines) - max_lines} linhas)"
    return res.stdout.rstrip("\n") or "(commit sem alteracoes de texto)"


# --- conflitos (rebase / merge) --------------------------------------------


def _git_dir(path: str | Path) -> Path | None:
    res = run_git(path, "rev-parse", "--git-dir")
    if not res.ok or not res.out:
        return None
    p = Path(res.out)
    return p if p.is_absolute() else (Path(path) / p)


def conflict_state(path: str | Path) -> dict:
    """O que esta em andamento: rebase, merge, arquivos em conflito."""
    top = toplevel(path) or str(path)
    git_dir = _git_dir(top)
    rebase = bool(git_dir and ((git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists()))
    merge = bool(git_dir and (git_dir / "MERGE_HEAD").exists())
    res = run_git(top, "diff", "--name-only", "--diff-filter=U", "-z")
    files = [name for name in res.stdout.split("\0") if name] if res.ok else []
    return {
        "rebase": rebase,
        "merge": merge,
        "in_progress": rebase or merge,
        "files": files,
    }


def read_working_file(path: str | Path, file_path: str) -> str:
    full = Path(toplevel(path) or path) / file_path
    try:
        return full.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return f"(nao consegui ler {file_path}: {exc})"


def _show_stage(top: str, stage: int, file_path: str) -> str | None:
    res = run_git(top, "show", f":{stage}:{file_path}")
    return res.stdout if res.ok else None


def conflict_sides(path: str | Path, file_path: str) -> dict:
    """Conteudo das tres versoes do conflito: base (:1), ours (:2), theirs (:3).

    Em rebase o git inverte os nomes: 'ours' e a branch de destino (HEAD) e
    'theirs' e o commit que esta sendo reaplicado.
    """
    top = toplevel(path) or str(path)
    return {
        "base": _show_stage(top, 1, file_path),
        "ours": _show_stage(top, 2, file_path),
        "theirs": _show_stage(top, 3, file_path),
    }


def has_conflict_markers(text: str) -> bool:
    for line in text.splitlines():
        if line.startswith("<<<<<<< ") or line == "<<<<<<<" or line.startswith(">>>>>>> ") or line == ">>>>>>>":
            return True
    return False


def resolve_conflict(path: str | Path, file_path: str, side: str) -> GitResult:
    """Resolve um arquivo escolhendo ours ou theirs e marca como resolvido (git add)."""
    if side not in ("ours", "theirs"):
        return GitResult(args=("checkout",), returncode=2, stdout="", stderr="lado invalido: use ours ou theirs")
    top = toplevel(path) or str(path)
    checkout = run_git(top, "checkout", f"--{side}", "--", file_path)
    if not checkout.ok:
        return checkout
    return run_git(top, "add", "--", file_path)


def save_resolution(path: str | Path, file_path: str, content: str) -> GitResult:
    """Grava o conteudo editado a mao e marca o arquivo como resolvido (git add)."""
    top = toplevel(path) or str(path)
    full = Path(top) / file_path
    try:
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(content, encoding="utf-8")
    except OSError as exc:
        return GitResult(args=("add", file_path), returncode=1, stdout="", stderr=f"nao consegui gravar {file_path}: {exc}")
    return run_git(top, "add", "--", file_path)


def continue_conflict_op(path: str | Path) -> GitResult:
    """Continuar rebase (core.editor=true) ou concluir merge com o commit pendente."""
    state = conflict_state(path)
    if state["rebase"]:
        return run_git(path, "-c", "core.editor=true", "rebase", "--continue", timeout=300)
    if state["merge"]:
        return run_git(path, "-c", "core.editor=true", "commit", "--no-edit", timeout=300)
    return GitResult(args=("rebase", "--continue"), returncode=1, stdout="", stderr="nenhum rebase ou merge em andamento")


def abort_conflict_op(path: str | Path) -> GitResult:
    state = conflict_state(path)
    if state["rebase"]:
        return run_git(path, "rebase", "--abort")
    if state["merge"]:
        return run_git(path, "merge", "--abort")
    return GitResult(args=("rebase", "--abort"), returncode=1, stdout="", stderr="nenhum rebase ou merge em andamento")


# --- sugestao de mensagem de commit (Conventional Commits) ---------------

_DOC_EXT = {".md", ".rst", ".adoc"}
_DOC_NAMES = {"license", "licence", "notice", "changelog", "readme"}
_BUILD_NAMES = {
    "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "makefile",
    "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
    "dockerfile", ".gitignore", ".gitattributes", ".dockerignore", ".editorconfig",
}
_TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs"}
_CI_PREFIXES = (".github/",)
_BUILD_PREFIXES = ("packaging/", "scripts/", "docker/")
_MAX_LISTED = 3


def _path_kind(change_path: str) -> str:
    norm = change_path.replace("\\", "/").lower()
    parts = [part for part in norm.split("/") if part]
    base = parts[-1] if parts else norm
    stem, dot, ext = base.rpartition(".")
    ext = f".{ext}" if dot else ""
    if any(norm.startswith(prefix) for prefix in _CI_PREFIXES):
        return "ci"
    if any(norm.startswith(prefix) for prefix in _BUILD_PREFIXES):
        return "build"
    if base in _BUILD_NAMES or base.startswith("requirements") or base.endswith((".lock", ".spec")):
        return "build"
    if "docs" in parts[:-1] or base in _DOC_NAMES or stem in _DOC_NAMES or ext in _DOC_EXT:
        return "docs"
    if any(part.lower() in _TEST_DIRS for part in parts[:-1]):
        return "test"
    if stem.startswith("test_") or stem.endswith(("_test", ".test", ".spec")):
        return "test"
    return "code"


def suggest_commit_message(changes: list[Change]) -> str:
    """Monta uma mensagem Conventional Commits a partir dos arquivos alterados.

    Ex.: "feat(ui): adiciona commit_edit.py, main_window.py, theme.py (+1)".
    Sem alteracoes, devolve string vazia.
    """
    if not changes:
        return ""
    kinds = {_path_kind(change.path) for change in changes}
    statuses = {change.status.upper() for change in changes}
    added = any(status in ("A", "??", "??") for status in statuses)
    deleted = all(status in ("D", "DD") for status in statuses)

    if kinds == {"docs"}:
        kind = "docs"
    elif kinds == {"ci"}:
        kind = "ci"
    elif kinds == {"build"}:
        kind = "build"
    elif kinds == {"test"}:
        kind = "test"
    elif "code" in kinds:
        kind = "refactor" if deleted else "feat"
    else:
        kind = "chore"

    paths = [change.path for change in changes]
    dirs = {str(Path(path).parent) for path in paths}
    scope = ""
    if len(dirs) == 1:
        parent = next(iter(dirs))
        if parent not in ("", "."):
            candidate = Path(parent).name
            # evita escopo redundante: ci(workflows), test(tests), docs(docs), build(packaging)...
            if candidate.lower() not in {kind, "tests", "test", "docs", "workflows", "packaging", "scripts", "github"}:
                scope = candidate

    verb = "remove" if deleted else ("adiciona" if added else "atualiza")
    listed = [Path(path).name if scope else path for path in paths[:_MAX_LISTED]]
    if len(paths) > _MAX_LISTED:
        listed_text = ", ".join(listed) + f" (+{len(paths) - _MAX_LISTED})"
    else:
        listed_text = ", ".join(listed)
    prefix = f"{kind}({scope})" if scope else kind
    message = f"{prefix}: {verb} {listed_text}"
    if len(message) > 72:
        message = message[:69].rstrip() + "..."
    return message
