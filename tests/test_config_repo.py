"""Testes de config, parsing de URL/status e clone."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from git_panel.core.config import AutoSync, ConfigStore, MODE_PUSH_ONLY, RepoEntry
from git_panel.core.repo import clone_repo, parse_remote_slug, parse_status_v2
from tests.git_support import make_bare_with_remote


class ConfigStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gp-cfg-"))
        self.file = self.tmp / "config.json"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_roundtrip_and_claim_slot(self) -> None:
        store = ConfigStore(self.file)
        entry = store.add_repo(self.tmp / "proj")
        entry.auto_sync = AutoSync(enabled=True, time="18:00", days=(0, 4), mode=MODE_PUSH_ONLY)
        store.save()

        reloaded = ConfigStore(self.file)
        self.assertEqual(len(reloaded.repos), 1)
        got = reloaded.get(entry.path)
        assert got is not None
        self.assertTrue(got.auto_sync.enabled)
        self.assertEqual(got.auto_sync.time, "18:00")
        self.assertEqual(got.auto_sync.days, (0, 4))
        self.assertEqual(got.auto_sync.mode, MODE_PUSH_ONLY)

        self.assertTrue(reloaded.claim_slot(got.path, "2026-12-21T18:00"))
        again = ConfigStore(self.file).get(got.path)
        assert again is not None
        self.assertEqual(again.auto_sync.last_slot, "2026-12-21T18:00")

        self.assertTrue(reloaded.remove_repo(got.path))
        self.assertEqual(ConfigStore(self.file).repos, [])

    def test_corrupt_file_does_not_crash(self) -> None:
        self.file.write_text("{not json", encoding="utf-8")
        store = ConfigStore(self.file)
        self.assertEqual(store.repos, [])

    def test_add_is_idempotent(self) -> None:
        store = ConfigStore(self.file)
        a = store.add_repo(self.tmp / "x")
        b = store.add_repo(self.tmp / "x")
        self.assertEqual(a.path, b.path)
        self.assertEqual(len(store.repos), 1)


class ParsingTests(unittest.TestCase):
    def test_remote_slugs(self) -> None:
        self.assertEqual(parse_remote_slug("https://github.com/octocat/Hello-World.git"), "octocat/Hello-World")
        self.assertEqual(parse_remote_slug("https://github.com/octocat/Hello-World"), "octocat/Hello-World")
        self.assertEqual(parse_remote_slug("git@github.com:octocat/Hello-World.git"), "octocat/Hello-World")
        self.assertEqual(parse_remote_slug("ssh://git@github.com/octocat/Hello-World.git"), "octocat/Hello-World")
        self.assertIsNone(parse_remote_slug(""))
        self.assertIsNone(parse_remote_slug("https://example.com/only-one"))
        self.assertIsNone(parse_remote_slug(None))
        self.assertIsNone(parse_remote_slug("/tmp/remote.git"))
        self.assertIsNone(parse_remote_slug("file:///tmp/remote.git"))
        self.assertIsNone(parse_remote_slug("https://gitlab.com/owner/repo.git"))
        self.assertIsNone(parse_remote_slug("git@gitlab.com:owner/repo.git"))

    def test_status_v2(self) -> None:
        sample = "\n".join(
            [
                "# branch.oid abc123",
                "# branch.head main",
                "# branch.upstream origin/main",
                "# branch.ab +2 -1",
                "1 .M N... 100644 100644 100644 aaa bbb src/app.py",
                "1 A. N... 000000 100644 100644 000 ccc novo arquivo.txt",
                "2 R. N... 100644 100644 100644 aaa bbb R100 novo.py\tvelho.py",
                "u UU N... 100644 100644 100644 100644 aaa bbb ccc conflito.py",
                "? solto.txt",
                "! ignorado.log",
            ]
        )
        info = parse_status_v2(sample)
        self.assertEqual(info["branch"], "main")
        self.assertEqual(info["upstream"], "origin/main")
        self.assertEqual((info["ahead"], info["behind"]), (2, 1))
        labels = [(c.status, c.path) for c in info["dirty"]]
        self.assertEqual(
            labels,
            [
                ("M", "src/app.py"),
                ("A", "novo arquivo.txt"),
                ("R", "novo.py"),
                ("UU", "conflito.py"),
                ("??", "solto.txt"),
            ],
        )

    def test_detached_head(self) -> None:
        info = parse_status_v2("# branch.head (detached)\n")
        self.assertEqual(info["branch"], "")


class CloneTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gp-clone-"))
        self.bare, self.seed = make_bare_with_remote(self.tmp)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_clone_into_root(self) -> None:
        root = self.tmp / "root"
        result = clone_repo(str(self.bare), root=root, name="cloned")
        self.assertTrue(result.ok, result.message)
        self.assertEqual(Path(result.path), root / "cloned")
        self.assertTrue((root / "cloned" / "README.md").exists())

    def test_clone_refuses_non_empty_destination(self) -> None:
        root = self.tmp / "root"
        self.assertTrue(clone_repo(str(self.bare), root=root, name="cloned").ok)
        second = clone_repo(str(self.bare), root=root, name="cloned")
        self.assertFalse(second.ok)
        self.assertIn("ja existe", second.message)


if __name__ == "__main__":
    unittest.main()
