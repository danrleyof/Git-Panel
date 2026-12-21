"""Testes do historico de commits e do fluxo de conflitos (ours/theirs/continuar/abortar)."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from git_panel.core.repo import (
    abort_conflict_op,
    commit_detail,
    commit_diff,
    commit_history,
    conflict_sides,
    conflict_state,
    continue_conflict_op,
    current_branch,
    has_conflict_markers,
    read_working_file,
    resolve_conflict,
    save_resolution,
)
from tests.git_support import clone_work, git, git_try, make_bare_with_remote


class HistoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gp-hist-"))
        self.bare, self.seed = make_bare_with_remote(self.tmp)
        self.work = clone_work(self.bare, self.tmp / "work")
        (self.work / "README.md").write_text("# projeto\nlinha base\nmais uma\n", encoding="utf-8")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-m", "segundo commit")
        (self.work / "novo.py").write_text("print('oi')\n", encoding="utf-8")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-m", "terceiro commit", "-m", "corpo explicando o terceiro")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_commit_history_order_and_fields(self) -> None:
        commits = commit_history(self.work)
        self.assertEqual(len(commits), 3)
        self.assertEqual(commits[0]["subject"], "terceiro commit")
        self.assertEqual(commits[1]["subject"], "segundo commit")
        self.assertEqual(commits[2]["subject"], "initial")
        first = commits[0]
        self.assertEqual(len(first["sha"]), 40)
        self.assertTrue(first["short"])
        self.assertEqual(first["author"], "Teste")
        self.assertIn("T", first["date"])
        self.assertTrue(any("HEAD" in ref for ref in first["refs"]))
        self.assertEqual(len(commit_history(self.work, limit=1)), 1)

    def test_commit_detail_files_and_body(self) -> None:
        commits = commit_history(self.work, limit=1)
        detail = commit_detail(self.work, commits[0]["sha"])
        self.assertEqual(detail["subject"], "terceiro commit")
        self.assertEqual(detail["body"], "corpo explicando o terceiro")
        self.assertEqual(len(detail["files"]), 1)
        f = detail["files"][0]
        self.assertEqual(f["status"], "A")
        self.assertEqual(f["path"], "novo.py")
        self.assertEqual(f["additions"], 1)
        self.assertEqual(f["deletions"], 0)

        second = commit_detail(self.work, commit_history(self.work)[1]["sha"])
        f2 = second["files"][0]
        self.assertEqual(f2["status"], "M")
        self.assertEqual(f2["path"], "README.md")
        self.assertEqual(f2["additions"], 1)
        self.assertEqual(f2["deletions"], 0)

    def test_commit_diff_whole_and_filtered(self) -> None:
        newest = commit_history(self.work, limit=1)[0]["sha"]
        diff = commit_diff(self.work, newest)
        self.assertIn("+print('oi')", diff)
        self.assertNotIn("linha base", diff)
        old = commit_history(self.work)[1]["sha"]
        only_readme = commit_diff(self.work, old, file_path="README.md")
        self.assertIn("+mais uma", only_readme)
        missing = commit_diff(self.work, "0" * 40)
        self.assertTrue(missing)


class ConflictTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gp-conf-"))
        self.bare, self.seed = make_bare_with_remote(self.tmp)
        self.work = clone_work(self.bare, self.tmp / "work")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _make_rebase_conflict(self) -> None:
        git(self.work, "switch", "-c", "feat")
        (self.work / "README.md").write_text("# projeto\nlinha feature\n", encoding="utf-8")
        git(self.work, "commit", "-am", "feat muda a linha")
        git(self.work, "switch", "main")
        (self.work / "README.md").write_text("# projeto\nlinha main\n", encoding="utf-8")
        git(self.work, "commit", "-am", "main muda a linha")
        proc = git_try(self.work, "rebase", "feat")
        self.assertNotEqual(proc.returncode, 0)

    def _make_merge_conflict(self) -> None:
        git(self.work, "switch", "-c", "feat")
        (self.work / "README.md").write_text("# projeto\nlinha feature\n", encoding="utf-8")
        git(self.work, "commit", "-am", "feat muda a linha")
        git(self.work, "switch", "main")
        (self.work / "README.md").write_text("# projeto\nlinha main\n", encoding="utf-8")
        git(self.work, "commit", "-am", "main muda a linha")
        proc = git_try(self.work, "merge", "feat")
        self.assertNotEqual(proc.returncode, 0)

    def test_clean_repo_has_no_conflict(self) -> None:
        state = conflict_state(self.work)
        self.assertFalse(state["in_progress"])
        self.assertEqual(state["files"], [])
        self.assertFalse(continue_conflict_op(self.work).ok)
        self.assertFalse(abort_conflict_op(self.work).ok)

    def test_rebase_conflict_state_sides_and_theirs(self) -> None:
        self._make_rebase_conflict()
        state = conflict_state(self.work)
        self.assertTrue(state["rebase"])
        self.assertFalse(state["merge"])
        self.assertTrue(state["in_progress"])
        self.assertEqual(state["files"], ["README.md"])

        working = read_working_file(self.work, "README.md")
        self.assertTrue(has_conflict_markers(working))
        self.assertIn("<<<<<<<", working)

        sides = conflict_sides(self.work, "README.md")
        # em rebase, ours = branch de destino (feat, HEAD), theirs = commit reaplicado (main)
        self.assertIn("linha feature", sides["ours"])
        self.assertIn("linha main", sides["theirs"])
        self.assertIn("linha base", sides["base"])

        res = resolve_conflict(self.work, "README.md", "theirs")
        self.assertTrue(res.ok, res.err)
        self.assertEqual(conflict_state(self.work)["files"], [])
        self.assertNotIn("<<<<<<<", read_working_file(self.work, "README.md"))
        self.assertIn("linha main", read_working_file(self.work, "README.md"))

        cont = continue_conflict_op(self.work)
        self.assertTrue(cont.ok, cont.err)
        state = conflict_state(self.work)
        self.assertFalse(state["in_progress"])
        self.assertEqual(current_branch(self.work), "main")
        log = git(self.work, "log", "--format=%s", "-3")
        self.assertIn("main muda a linha", log)
        self.assertIn("feat muda a linha", log)

    def test_rebase_ours_then_abort(self) -> None:
        self._make_rebase_conflict()
        self.assertTrue(resolve_conflict(self.work, "README.md", "ours").ok)
        self.assertIn("linha feature", read_working_file(self.work, "README.md"))
        aborted = abort_conflict_op(self.work)
        self.assertTrue(aborted.ok, aborted.err)
        self.assertFalse(conflict_state(self.work)["in_progress"])
        self.assertEqual(current_branch(self.work), "main")
        self.assertIn("linha main", read_working_file(self.work, "README.md"))

    def test_manual_resolution_save_and_continue(self) -> None:
        self._make_rebase_conflict()
        merged_text = "# projeto\nlinha feature\nlinha main\n"
        saved = save_resolution(self.work, "README.md", merged_text)
        self.assertTrue(saved.ok, saved.err)
        self.assertEqual(conflict_state(self.work)["files"], [])
        self.assertTrue(continue_conflict_op(self.work).ok)
        self.assertEqual(read_working_file(self.work, "README.md"), merged_text)

    def test_resolve_rejects_invalid_side(self) -> None:
        self._make_rebase_conflict()
        self.assertFalse(resolve_conflict(self.work, "README.md", "both").ok)
        abort_conflict_op(self.work)

    def test_merge_conflict_continue_commits(self) -> None:
        self._make_merge_conflict()
        state = conflict_state(self.work)
        self.assertTrue(state["merge"])
        self.assertFalse(state["rebase"])
        sides = conflict_sides(self.work, "README.md")
        self.assertIn("linha main", sides["ours"])
        self.assertIn("linha feature", sides["theirs"])

        self.assertTrue(resolve_conflict(self.work, "README.md", "theirs").ok)
        cont = continue_conflict_op(self.work)
        self.assertTrue(cont.ok, cont.err)
        self.assertFalse(conflict_state(self.work)["in_progress"])
        parents = git(self.work, "log", "-1", "--format=%P").split()
        self.assertEqual(len(parents), 2)
        self.assertIn("linha feature", read_working_file(self.work, "README.md"))


if __name__ == "__main__":
    unittest.main()
