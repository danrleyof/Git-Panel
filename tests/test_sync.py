"""Testes do motor de push automatico com repositorios git reais em /tmp."""

from __future__ import annotations

import json
import os
import shutil
import stat
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from git_panel.core import daemon, scheduler, sync
from git_panel.core.config import AutoSync, ConfigStore, MODE_COMMIT_PUSH, MODE_PUSH_ONLY, RepoEntry
from git_panel.core.git_runner import run_git
from git_panel.core.repo import inspect_repo
from git_panel.core.sync import (
    STATUS_CONFLICT,
    STATUS_ERROR,
    STATUS_NO_CHANGES,
    STATUS_OK,
    STATUS_SKIPPED,
    run_sync,
)
from tests.git_support import clone_work, git, make_bare_with_remote, remote_count, remote_head, remote_subject

NOW = datetime(2026, 12, 21, 18, 0)


class SyncTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gp-sync-"))
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        os.environ["XDG_CONFIG_HOME"] = str(self.tmp / "xdg-config")
        self.bare, self.seed = make_bare_with_remote(self.tmp)
        self.work = clone_work(self.bare, self.tmp / "work")
        self.log_file = self.tmp / "sync.log"

    def tearDown(self) -> None:
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg
        shutil.rmtree(self.tmp, ignore_errors=True)

    def entry(self, mode: str = MODE_COMMIT_PUSH, **auto_kwargs) -> RepoEntry:
        auto = AutoSync(enabled=True, time="18:00", mode=mode, **auto_kwargs)
        return RepoEntry(path=str(self.work), name="work", auto_sync=auto)

    def sync(self, entry: RepoEntry | None = None, now: datetime = NOW):
        return run_sync(entry or self.entry(), now=now, log_file=self.log_file)

    def make_other_clone(self, name: str = "other") -> Path:
        return clone_work(self.bare, self.tmp / name)


class CommitPushTests(SyncTestBase):
    def test_commit_and_push_dirty_tree(self) -> None:
        (self.work / "README.md").write_text("# projeto\nlinha base\nlocal\n", encoding="utf-8")
        (self.work / "novo.txt").write_text("conteudo\n", encoding="utf-8")

        result = self.sync()

        self.assertEqual(result.status, STATUS_OK, result.detail)
        self.assertTrue(result.pushed)
        self.assertTrue(result.commit)
        self.assertEqual(remote_subject(self.bare), "chore(auto-sync): 2026-12-21 18:00")
        self.assertEqual(remote_count(self.bare), 2)
        status = inspect_repo(self.work)
        self.assertEqual(status.dirty, [])
        self.assertEqual((status.ahead, status.behind), (0, 0))

        lines = self.log_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        record = json.loads(lines[0])
        self.assertEqual(record["status"], STATUS_OK)
        self.assertEqual(record["path"], str(self.work))

    def test_nothing_to_do(self) -> None:
        result = self.sync()
        self.assertEqual(result.status, STATUS_NO_CHANGES)
        self.assertFalse(result.pushed)
        self.assertEqual(remote_count(self.bare), 1)

    def test_custom_commit_message_template(self) -> None:
        (self.work / "a.txt").write_text("a\n", encoding="utf-8")
        entry = self.entry(commit_message="backup {date} {time}")
        result = self.sync(entry)
        self.assertEqual(result.status, STATUS_OK, result.detail)
        self.assertEqual(remote_subject(self.bare), "backup 2026-12-21 18:00")

    def test_gitignored_files_are_not_committed(self) -> None:
        (self.work / ".gitignore").write_text("*.log\nsegredo.env\n", encoding="utf-8")
        (self.work / "debug.log").write_text("barulho\n", encoding="utf-8")
        (self.work / "segredo.env").write_text("TOKEN=x\n", encoding="utf-8")
        result = self.sync()
        # so o .gitignore entra no commit; os ignorados ficam de fora
        self.assertEqual(result.status, STATUS_OK, result.detail)
        tracked = git(self.work, "ls-files").splitlines()
        self.assertIn(".gitignore", tracked)
        self.assertNotIn("debug.log", tracked)
        self.assertNotIn("segredo.env", tracked)
        self.assertTrue((self.work / "debug.log").exists())
        self.assertTrue((self.work / "segredo.env").exists())
        self.assertEqual(inspect_repo(self.work).dirty, [])

    def test_detached_head_is_skipped(self) -> None:
        git(self.work, "checkout", "--detach", "HEAD")
        result = self.sync()
        self.assertEqual(result.status, STATUS_SKIPPED)
        self.assertIn("destacado", result.detail)
        self.assertEqual(remote_count(self.bare), 1)

    def test_branch_without_upstream_is_error(self) -> None:
        git(self.work, "checkout", "-b", "feature")
        result = self.sync()
        self.assertEqual(result.status, STATUS_ERROR)
        self.assertIn("upstream", result.detail)

    def test_failing_hook_blocks_and_skip_hooks_bypasses(self) -> None:
        hook = self.work / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\necho bloqueado pelo hook >&2\nexit 1\n", encoding="utf-8")
        hook.chmod(hook.stat().st_mode | stat.S_IXUSR)
        (self.work / "x.txt").write_text("x\n", encoding="utf-8")

        blocked = self.sync()
        self.assertEqual(blocked.status, STATUS_ERROR)
        self.assertIn("commit falhou", blocked.detail)
        self.assertEqual(remote_count(self.bare), 1)

        bypassed = self.sync(self.entry(skip_hooks=True))
        self.assertEqual(bypassed.status, STATUS_OK, bypassed.detail)
        self.assertEqual(remote_count(self.bare), 2)


class PushOnlyModeTests(SyncTestBase):
    def test_dirty_tree_is_skipped(self) -> None:
        (self.work / "solto.txt").write_text("nao commitado\n", encoding="utf-8")
        result = self.sync(self.entry(mode=MODE_PUSH_ONLY))
        self.assertEqual(result.status, STATUS_SKIPPED)
        self.assertIn("sem commit", result.detail)
        self.assertEqual(remote_count(self.bare), 1)
        self.assertTrue((self.work / "solto.txt").exists())

    def test_existing_commits_are_pushed(self) -> None:
        (self.work / "feito.txt").write_text("pronto\n", encoding="utf-8")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-m", "trabalho manual")
        result = self.sync(self.entry(mode=MODE_PUSH_ONLY))
        self.assertEqual(result.status, STATUS_OK, result.detail)
        self.assertEqual(remote_subject(self.bare), "trabalho manual")
        self.assertEqual(remote_count(self.bare), 2)


class DivergenceTests(SyncTestBase):
    def test_behind_does_rebase_then_push(self) -> None:
        other = self.make_other_clone()
        (other / "remoto.txt").write_text("veio do remoto\n", encoding="utf-8")
        git(other, "add", "-A")
        git(other, "commit", "-m", "commit remoto")
        git(other, "push")

        (self.work / "local.txt").write_text("feito aqui\n", encoding="utf-8")
        result = self.sync()

        self.assertEqual(result.status, STATUS_OK, result.detail)
        self.assertIn("pull --rebase", " ".join(result.actions))
        self.assertEqual(remote_count(self.bare), 3)
        log = git(self.bare, "log", "--format=%s", "main").splitlines()
        self.assertIn("commit remoto", log)
        self.assertIn("chore(auto-sync): 2026-12-21 18:00", log)
        self.assertTrue((self.work / "remoto.txt").exists())

    def test_conflict_aborts_rebase_and_does_not_push(self) -> None:
        other = self.make_other_clone()
        (other / "README.md").write_text("# projeto\nlinha remota\n", encoding="utf-8")
        git(other, "add", "-A")
        git(other, "commit", "-m", "mudanca remota")
        git(other, "push")
        before = remote_head(self.bare)

        (self.work / "README.md").write_text("# projeto\nlinha local\n", encoding="utf-8")
        result = self.sync()

        self.assertEqual(result.status, STATUS_CONFLICT, result.detail)
        self.assertFalse(result.pushed)
        self.assertIn("README.md", result.detail)
        self.assertEqual(remote_head(self.bare), before)
        self.assertFalse((self.work / ".git" / "rebase-merge").exists())
        self.assertFalse((self.work / ".git" / "rebase-apply").exists())
        # o commit local continua la, integro
        self.assertEqual(git(self.work, "log", "-1", "--format=%s"), "chore(auto-sync): 2026-12-21 18:00")
        self.assertIn("linha local", (self.work / "README.md").read_text(encoding="utf-8"))

    def test_behind_with_pull_disabled_is_skipped(self) -> None:
        other = self.make_other_clone()
        (other / "remoto.txt").write_text("remoto\n", encoding="utf-8")
        git(other, "add", "-A")
        git(other, "commit", "-m", "remoto")
        git(other, "push")

        (self.work / "local.txt").write_text("local\n", encoding="utf-8")
        result = self.sync(self.entry(pull_before_push=False))

        self.assertEqual(result.status, STATUS_SKIPPED)
        self.assertIn("a frente", result.detail)
        self.assertEqual(remote_count(self.bare), 2)


class LockTests(SyncTestBase):
    def test_concurrent_sync_is_blocked(self) -> None:
        (self.work / "a.txt").write_text("a\n", encoding="utf-8")
        lock = sync._try_acquire_lock(str(self.work))
        self.assertIsNotNone(lock)
        try:
            result = self.sync()
            self.assertEqual(result.status, STATUS_SKIPPED)
            self.assertIn("sync rodando", result.detail)
        finally:
            sync._release_lock(lock)

        again = self.sync()
        self.assertEqual(again.status, STATUS_OK, again.detail)

    def test_stale_lock_is_cleaned(self) -> None:
        lock_path = sync._lock_path(str(self.work))
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path.write_text(json.dumps({"pid": 999999999, "at": 0}), encoding="utf-8")
        (self.work / "b.txt").write_text("b\n", encoding="utf-8")
        result = self.sync()
        self.assertEqual(result.status, STATUS_OK, result.detail)


class DaemonDueTests(SyncTestBase):
    def test_run_due_executes_once_per_slot(self) -> None:
        store = ConfigStore(self.tmp / "config.json")
        entry = store.add_repo(self.work)
        entry.auto_sync = AutoSync(enabled=True, time="18:00", days=(0, 1, 2, 3, 4, 5, 6), mode=MODE_COMMIT_PUSH)
        store.save()
        (self.work / "auto.txt").write_text("automatico\n", encoding="utf-8")

        first = daemon.run_due(store, now=datetime(2026, 12, 21, 18, 0, 5), log_file=self.log_file)
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0][1].status, STATUS_OK, first[0][1].detail)
        self.assertEqual(remote_subject(self.bare), "chore(auto-sync): 2026-12-21 18:00")

        second = daemon.run_due(store, now=datetime(2026, 12, 21, 18, 0, 30), log_file=self.log_file)
        self.assertEqual(second, [])
        self.assertEqual(remote_count(self.bare), 2)

        reloaded = ConfigStore(self.tmp / "config.json").get(str(self.work))
        assert reloaded is not None
        self.assertEqual(reloaded.auto_sync.last_slot, "2026-12-21T18:00")
        self.assertEqual(reloaded.last_sync["status"], STATUS_OK)

    def test_disabled_repo_never_runs(self) -> None:
        store = ConfigStore(self.tmp / "config.json")
        entry = store.add_repo(self.work)
        entry.auto_sync = AutoSync(enabled=False, time="18:00")
        store.save()
        (self.work / "auto.txt").write_text("x\n", encoding="utf-8")
        self.assertEqual(daemon.run_due(store, now=NOW, log_file=self.log_file), [])
        self.assertEqual(remote_count(self.bare), 1)


if __name__ == "__main__":
    unittest.main()
