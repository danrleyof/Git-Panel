"""Testes do commit manual e da sugestao de mensagem (Conventional Commits)."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from git_panel.core.config import AutoSync, RepoEntry
from git_panel.core.git_runner import run_git
from git_panel.core.repo import Change, inspect_repo, suggest_commit_message
from git_panel.core.sync import STATUS_ERROR, STATUS_NO_CHANGES, STATUS_OK, manual_commit, run_sync
from tests.git_support import clone_work, git, make_bare_with_remote, remote_subject


class SuggestMessageTests(unittest.TestCase):
    def test_empty_changes(self) -> None:
        self.assertEqual(suggest_commit_message([]), "")

    def test_docs_only(self) -> None:
        msg = suggest_commit_message([Change("M", "README.md"), Change("M", "docs/guia.md")])
        self.assertEqual(msg, "docs: atualiza README.md, docs/guia.md")

    def test_tests_only(self) -> None:
        msg = suggest_commit_message([Change("??", "tests/test_novo.py")])
        self.assertEqual(msg, "test: adiciona tests/test_novo.py")

    def test_ci_and_build(self) -> None:
        self.assertEqual(
            suggest_commit_message([Change("M", ".github/workflows/ci.yml")]),
            "ci: atualiza .github/workflows/ci.yml",
        )
        self.assertEqual(
            suggest_commit_message([Change("M", "packaging/build_windows.ps1")]),
            "build: atualiza packaging/build_windows.ps1",
        )
        self.assertEqual(
            suggest_commit_message([Change("M", "pyproject.toml")]),
            "build: atualiza pyproject.toml",
        )

    def test_new_code_file_gets_feat_with_scope(self) -> None:
        msg = suggest_commit_message(
            [
                Change("??", "git_panel/ui/commit_edit.py"),
                Change("M", "git_panel/ui/main_window.py"),
            ]
        )
        self.assertEqual(msg, "feat(ui): adiciona commit_edit.py, main_window.py")

    def test_modified_code_is_feat_and_lists_limit(self) -> None:
        changes = [Change("M", f"pkg/mod_{i}.py") for i in range(5)]
        msg = suggest_commit_message(changes)
        self.assertEqual(msg, "feat(pkg): atualiza mod_0.py, mod_1.py, mod_2.py (+2)")

    def test_deleted_code_is_refactor(self) -> None:
        msg = suggest_commit_message([Change("D", "pkg/old.py")])
        self.assertEqual(msg, "refactor(pkg): remove old.py")

    def test_mixed_kinds_fall_back_to_chore(self) -> None:
        msg = suggest_commit_message([Change("M", "README.md"), Change("M", "pyproject.toml")])
        self.assertEqual(msg, "chore: atualiza README.md, pyproject.toml")


class ManualCommitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gp-commit-"))
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        os.environ["XDG_CONFIG_HOME"] = str(self.tmp / "xdg-config")
        self.bare, self.seed = make_bare_with_remote(self.tmp)
        self.work = clone_work(self.bare, self.tmp / "work")
        self.entry = RepoEntry(path=str(self.work), name="work")

    def tearDown(self) -> None:
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_nothing_to_commit(self) -> None:
        res = manual_commit(self.entry)
        self.assertEqual(res.status, STATUS_NO_CHANGES)
        self.assertFalse(res.ok and res.status == STATUS_OK)

    def test_manual_message(self) -> None:
        (self.work / "README.md").write_text("# projeto\nlinha base\neditado\n", encoding="utf-8")
        (self.work / "novo.py").write_text("print('oi')\n", encoding="utf-8")
        res = manual_commit(self.entry, "feat: adiciona tela manual")
        self.assertEqual(res.status, STATUS_OK, res.detail)
        self.assertEqual(res.commit, git(self.work, "rev-parse", "--short", "HEAD"))
        self.assertEqual(git(self.work, "log", "-1", "--format=%s"), "feat: adiciona tela manual")
        self.assertEqual(inspect_repo(self.work).dirty, [])
        self.assertIn("feat: adiciona tela manual", res.actions[0])

    def test_generated_message_when_blank(self) -> None:
        (self.work / "src").mkdir()
        (self.work / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
        res = manual_commit(self.entry, "   ")
        self.assertEqual(res.status, STATUS_OK, res.detail)
        subject = git(self.work, "log", "-1", "--format=%s")
        self.assertTrue(subject.startswith("feat: adiciona src"), subject)

    def test_ignored_files_are_not_committed(self) -> None:
        (self.work / ".gitignore").write_text("*.log\n", encoding="utf-8")
        (self.work / "debug.log").write_text("ruido\n", encoding="utf-8")
        res = manual_commit(self.entry, "chore: ignora logs")
        self.assertEqual(res.status, STATUS_OK, res.detail)
        tracked = git(self.work, "ls-files").splitlines()
        self.assertIn(".gitignore", tracked)
        self.assertNotIn("debug.log", tracked)

    def test_detached_head_is_reported_and_work_tree_kept(self) -> None:
        git(self.work, "checkout", "--detach", "HEAD")
        (self.work / "README.md").write_text("# projeto\nlinha base\ndetached\n", encoding="utf-8")
        res = manual_commit(self.entry, "feat: em detached")
        # git commit funciona em detached HEAD; o commit manual nao bloqueia (quem bloqueia e o auto-sync)
        self.assertEqual(res.status, STATUS_OK, res.detail)
        self.assertIn("README.md", git(self.work, "show", "--name-only", "--format=", "HEAD"))

    def test_commit_then_manual_push_reaches_remote(self) -> None:
        (self.work / "README.md").write_text("# projeto\nlinha base\nRelease\n", encoding="utf-8")
        res = manual_commit(self.entry, "docs: atualiza README")
        self.assertEqual(res.status, STATUS_OK, res.detail)
        self.assertEqual(remote_subject(self.bare), "initial")
        push = run_git(self.work, "push", timeout=60)
        self.assertTrue(push.ok, push.err)
        self.assertEqual(remote_subject(self.bare), "docs: atualiza README")

    def test_after_manual_commit_auto_sync_only_pushes(self) -> None:
        (self.work / "README.md").write_text("# projeto\nlinha base\nlocal\n", encoding="utf-8")
        res = manual_commit(self.entry, "docs: commit manual")
        self.assertEqual(res.status, STATUS_OK, res.detail)
        entry = RepoEntry(
            path=str(self.work),
            name="work",
            auto_sync=AutoSync(enabled=True, time="18:00", mode="commit_push", pull_before_push=True),
        )
        synced = run_sync(entry, log_file=self.tmp / "sync.log")
        self.assertTrue(synced.ok, synced.detail)
        self.assertEqual(synced.commit, "")
        self.assertEqual(git(self.work, "log", "-2", "--format=%s").splitlines()[0], "docs: commit manual")
        self.assertEqual(remote_subject(self.bare), "docs: commit manual")
        self.assertEqual(git(self.work, "rev-list", "--count", "HEAD").strip(), "2")

    def test_not_a_repo(self) -> None:
        other = RepoEntry(path=str(self.tmp), name="nada")
        res = manual_commit(other, "x")
        self.assertEqual(res.status, STATUS_ERROR)


if __name__ == "__main__":
    unittest.main()
