"""Testes de branches (criar, trocar, publicar, apagar) e diff por arquivo."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from git_panel.core.repo import (
    create_branch,
    current_branch,
    delete_branch,
    diff_for_file,
    list_branches,
    publish_branch,
    switch_branch,
    switch_to_remote_branch,
    validate_branch_name,
)
from tests.git_support import clone_work, git, make_bare_with_remote


class BranchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gp-br-"))
        self.bare, self.seed = make_bare_with_remote(self.tmp)
        self.work = clone_work(self.bare, self.tmp / "work")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_validate_branch_name(self) -> None:
        ok, _ = validate_branch_name(self.work, "feat/nova-coisa")
        self.assertTrue(ok)
        for bad in ("nome com espaco", "a..b", "termina/", "-comeca", "HEAD", ""):
            ok, message = validate_branch_name(self.work, bad)
            self.assertFalse(ok, bad)
            self.assertTrue(message)

    def test_create_switch_and_list(self) -> None:
        res = create_branch(self.work, "feat/login")
        self.assertTrue(res.ok, res.err)
        self.assertEqual(current_branch(self.work), "feat/login")

        names = {b["name"]: b for b in list_branches(self.work)}
        self.assertTrue(names["feat/login"]["current"])
        self.assertFalse(names["feat/login"]["remote"])
        self.assertFalse(names["main"]["current"])

        res = switch_branch(self.work, "main")
        self.assertTrue(res.ok, res.err)
        self.assertEqual(current_branch(self.work), "main")

    def test_create_invalid_name_does_not_change_branch(self) -> None:
        res = create_branch(self.work, "nome invalido")
        self.assertFalse(res.ok)
        self.assertEqual(current_branch(self.work), "main")

    def test_publish_sets_upstream_and_remote_branch(self) -> None:
        self.assertTrue(create_branch(self.work, "feat/api").ok)
        (self.work / "api.txt").write_text("api\n", encoding="utf-8")
        git(self.work, "add", "-A")
        git(self.work, "commit", "-m", "api pronta")

        res = publish_branch(self.work)
        self.assertTrue(res.ok, res.err)
        self.assertEqual(git(self.work, "rev-parse", "--abbrev-ref", "@{u}"), "origin/feat/api")
        self.assertEqual(git(self.bare, "rev-parse", "--verify", "feat/api"), git(self.work, "rev-parse", "HEAD"))

    def test_switch_to_remote_branch_creates_tracking_branch(self) -> None:
        self.assertTrue(create_branch(self.work, "feat/remota").ok)
        self.assertTrue(publish_branch(self.work).ok)
        self.assertTrue(switch_branch(self.work, "main").ok)

        other = clone_work(self.bare, self.tmp / "other")
        git(other, "fetch", "origin")
        remote_names = {b["name"] for b in list_branches(other) if b["remote"]}
        self.assertIn("origin/feat/remota", remote_names)

        res = switch_to_remote_branch(other, "origin/feat/remota")
        self.assertTrue(res.ok, res.err)
        self.assertEqual(current_branch(other), "feat/remota")
        self.assertEqual(git(other, "rev-parse", "--abbrev-ref", "@{u}"), "origin/feat/remota")

    def test_delete_rules(self) -> None:
        self.assertTrue(create_branch(self.work, "feat/apagar").ok)
        self.assertTrue(switch_branch(self.work, "main").ok)

        res = delete_branch(self.work, "main")
        self.assertFalse(res.ok)
        self.assertIn("atual", res.err)

        # branch com commit nao mesclado: -d recusa, -D forca
        (self.work / "x.txt").write_text("x\n", encoding="utf-8")
        self.assertTrue(switch_branch(self.work, "feat/apagar").ok)
        git(self.work, "add", "-A")
        git(self.work, "commit", "-m", "nao mesclado")
        self.assertTrue(switch_branch(self.work, "main").ok)

        refused = delete_branch(self.work, "feat/apagar")
        self.assertFalse(refused.ok)
        forced = delete_branch(self.work, "feat/apagar", force=True)
        self.assertTrue(forced.ok, forced.err)
        self.assertNotIn("feat/apagar", {b["name"] for b in list_branches(self.work)})


class DiffForFileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gp-diff-"))
        self.bare, self.seed = make_bare_with_remote(self.tmp)
        self.work = clone_work(self.bare, self.tmp / "work")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_modified_tracked_file(self) -> None:
        (self.work / "README.md").write_text("# projeto\nlinha nova\n", encoding="utf-8")
        text = diff_for_file(self.work, "README.md")
        self.assertIn("diff --git", text)
        self.assertIn("-linha base", text)
        self.assertIn("+linha nova", text)

    def test_untracked_file_shows_content_as_additions(self) -> None:
        (self.work / "novo.txt").write_text("primeira\nsegunda\n", encoding="utf-8")
        text = diff_for_file(self.work, "novo.txt")
        self.assertIn("novo arquivo", text)
        self.assertIn("+primeira", text)
        self.assertIn("+segunda", text)

    def test_unchanged_file(self) -> None:
        text = diff_for_file(self.work, "README.md")
        self.assertIn("sem diferencas", text)

    def test_staged_change_is_visible(self) -> None:
        (self.work / "README.md").write_text("# projeto\nlinha base\nstaged\n", encoding="utf-8")
        git(self.work, "add", "README.md")
        text = diff_for_file(self.work, "README.md")
        self.assertIn("+staged", text)


if __name__ == "__main__":
    unittest.main()
