"""Smoke test da janela Qt em modo offscreen: carrega repo, salva agenda, executa sync."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QTime
    from PySide6.QtWidgets import QApplication

    HAVE_QT = True
except ImportError:  # pragma: no cover - ambiente sem PySide6
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 nao instalado")
class UiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self) -> None:
        from tests.git_support import clone_work, make_bare_with_remote

        self.tmp = Path(tempfile.mkdtemp(prefix="gp-ui-"))
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        os.environ["XDG_CONFIG_HOME"] = str(self.tmp / "xdg")
        self.bare, self.seed = make_bare_with_remote(self.tmp)
        self.work = clone_work(self.bare, self.tmp / "CloudHD")

        from git_panel.core.config import ConfigStore
        from git_panel.ui.main_window import MainWindow

        self.config_file = self.tmp / "config.json"
        store = ConfigStore(self.config_file)
        store.add_repo(self.work, name="CloudHD")
        store.save()
        self.window = MainWindow(store=ConfigStore(self.config_file))
        self.window.show()
        self.wait_idle()

    def tearDown(self) -> None:
        self.window.timer.stop()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg
        shutil.rmtree(self.tmp, ignore_errors=True)

    def wait_idle(self, timeout: float = 20.0) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.app.processEvents()
            if not self.window.busy:
                # mais dois ciclos para entregar sinais enfileirados
                self.app.processEvents()
                self.app.processEvents()
                if not self.window.busy:
                    return
            time.sleep(0.02)
        self.fail("worker nao terminou dentro do timeout")

    def test_window_loads_repo(self) -> None:
        from tests.git_support import git

        self.assertEqual(self.window.current_path, str(self.work))
        self.assertEqual(self.window.name_label.text(), "CloudHD")
        self.assertIn("branch main", self.window.status_label.text())
        (self.work / "solto.txt").write_text("novo\n", encoding="utf-8")
        self.window._load_repo(str(self.work))
        labels = [self.window.changes_list.item(i).text() for i in range(self.window.changes_list.count())]
        self.assertTrue(any("solto.txt" in text for text in labels), labels)
        self.assertEqual(git(self.work, "status", "--porcelain"), "?? solto.txt")

    def test_save_schedule_from_widgets(self) -> None:
        from git_panel.core.config import ConfigStore

        self.window.chk_enabled.setChecked(True)
        self.window.time_edit.setTime(QTime(18, 0))
        for idx, chk in enumerate(self.window.day_checks):
            chk.setChecked(idx <= 4)  # seg..sex
        self.window._save_schedule()

        reloaded = ConfigStore(self.config_file).get(str(self.work))
        assert reloaded is not None
        auto = reloaded.auto_sync
        self.assertTrue(auto.enabled)
        self.assertEqual(auto.time, "18:00")
        self.assertEqual(auto.days, (0, 1, 2, 3, 4))
        self.assertIn("Próximo:", self.window.next_label.text())

    def test_execute_now_pushes_and_logs(self) -> None:
        from git_panel.core.sync import read_log
        from tests.git_support import remote_subject

        (self.work / "feito.txt").write_text("pelo botao\n", encoding="utf-8")
        self.window._execute_now()
        self.wait_idle()
        self.assertTrue(remote_subject(self.bare).startswith("chore(auto-sync): "))
        self.assertIn("ok", self.window.log_view.toPlainText())
        records = read_log(limit=10)
        self.assertTrue(any(rec.get("status") == "ok" for rec in records))

    def test_tick_runs_due_schedule_once(self) -> None:
        from git_panel.core.config import AutoSync, ConfigStore
        from tests.git_support import remote_count

        store = ConfigStore(self.config_file)
        entry = store.get(str(self.work))
        assert entry is not None
        entry.auto_sync = AutoSync(enabled=True, time="00:00", days=(0, 1, 2, 3, 4, 5, 6), mode="commit_push")
        store.save()
        self.window.store.load()
        (self.work / "agendado.txt").write_text("18h\n", encoding="utf-8")

        self.window._tick_schedules()
        self.wait_idle()
        self.assertEqual(remote_count(self.bare), 2)
        self.assertIn("ok", self.window.log_view.toPlainText())

        self.window._tick_schedules()
        self.wait_idle()
        self.assertEqual(remote_count(self.bare), 2)

        saved = ConfigStore(self.config_file).get(str(self.work))
        assert saved is not None
        expected_slot = datetime.now().strftime("%Y-%m-%dT00:00")
        self.assertEqual(saved.auto_sync.last_slot, expected_slot)
        self.assertIsNotNone(saved.last_sync)
        self.assertEqual(saved.last_sync.get("status"), "ok")

    def _branch_item(self, name: str):
        from PySide6.QtCore import Qt

        for i in range(self.window.branches_list.count()):
            item = self.window.branches_list.item(i)
            data = item.data(Qt.ItemDataRole.UserRole) or {}
            if data.get("name") == name:
                return item
        return None

    def test_branch_ui_create_publish_switch_delete(self) -> None:
        from tests.git_support import git

        self.window.create_branch("feat/ui")
        self.wait_idle()
        self.assertEqual(git(self.work, "symbolic-ref", "--short", "HEAD"), "feat/ui")
        self.assertIsNotNone(self._branch_item("feat/ui"))
        feat_item = self._branch_item("feat/ui")
        assert feat_item is not None
        self.assertTrue(feat_item.text().startswith("● feat/ui"), feat_item.text())

        self.window.publish_branch("feat/ui")
        self.wait_idle()
        self.assertIn("publicar branch: ok", self.window.branches_status.text())
        self.assertEqual(
            git(self.bare, "rev-parse", "--verify", "feat/ui"),
            git(self.work, "rev-parse", "HEAD"),
        )

        main_item = self._branch_item("main")
        assert main_item is not None
        from PySide6.QtCore import Qt

        self.window.switch_branch(main_item.data(Qt.ItemDataRole.UserRole))
        self.wait_idle()
        self.assertEqual(git(self.work, "symbolic-ref", "--short", "HEAD"), "main")

        self.window.delete_branch("feat/ui")
        self.wait_idle()
        self.assertIsNone(self._branch_item("feat/ui"))
        self.assertIn("apagar branch: ok", self.window.branches_status.text())

    def test_diff_view_updates_on_change_selection(self) -> None:
        (self.work / "README.md").write_text("# projeto\nlinha editada\n", encoding="utf-8")
        self.window._load_repo(str(self.work))
        target = -1
        for i in range(self.window.changes_list.count()):
            if "README.md" in self.window.changes_list.item(i).text():
                target = i
                break
        self.assertGreaterEqual(target, 0)
        self.window.changes_list.setCurrentRow(target)
        self.app.processEvents()
        diff = self.window.diff_view.toPlainText()
        self.assertIn("-linha base", diff)
        self.assertIn("+linha editada", diff)

    def test_pr_tab_lists_details_and_merges(self) -> None:
        from unittest import mock

        from git_panel.core import github
        from tests.git_support import git

        git(self.work, "remote", "set-url", "origin", "https://github.com/octocat/Hello-World.git")
        pr = {
            "number": 7,
            "title": "Adiciona sync agendado",
            "body": "Corpo do PR",
            "user": {"login": "alice"},
            "head": {"ref": "feat/sync"},
            "base": {"ref": "main"},
        }
        detail = {
            "state": "open",
            "mergeable": True,
            "mergeable_state": "clean",
            "additions": 10,
            "deletions": 2,
            "changed_files": 1,
        }
        files = [{"filename": "src/app.py", "status": "modified", "additions": 10, "deletions": 2}]
        contribs = [{"login": "alice", "contributions": 3}]

        with (
            mock.patch.object(github, "resolve_token", return_value="tok"),
            mock.patch.object(github, "list_pulls", return_value=[pr]) as list_mock,
            mock.patch.object(github, "contributors", return_value=contribs),
            mock.patch.object(github, "pull_detail", return_value=detail),
            mock.patch.object(github, "pull_files", return_value=files),
            mock.patch.object(github, "merge_pull", return_value={"merged": True, "message": "Pull Request successfully merged"}) as merge_mock,
        ):
            self.window._refresh_pulls()
            self.wait_idle()
            self.wait_idle()  # worker de detalhes disparado apos a lista carregar

            list_mock.assert_called_once_with("octocat/Hello-World", "tok")
            self.assertEqual(self.window.pulls_list.count(), 1)
            item_text = self.window.pulls_list.item(0).text()
            self.assertIn("#7", item_text)
            self.assertIn("@alice", item_text)
            self.assertIn("feat/sync", item_text)
            contrib_text = self.window.contributors_list.item(0).text()
            self.assertIn("@alice", contrib_text)
            self.assertIn("3", contrib_text)
            pr_text = self.window.pr_detail.toPlainText()
            self.assertIn("mergeable: sim", pr_text)
            self.assertIn("checks: clean", pr_text)
            self.assertIn("src/app.py", pr_text)
            self.assertIn("Corpo do PR", pr_text)

            self.window.merge_combo.setCurrentIndex(self.window.merge_combo.findData("squash"))
            self.window.merge_pull(7, self.window.merge_combo.currentData())
            self.wait_idle()
            self.wait_idle()  # _refresh_pulls disparado apos o merge
            merge_mock.assert_called_once_with("octocat/Hello-World", "tok", 7, "squash")
            log_text = self.window.log_view.toPlainText()
            self.assertIn("PR #7 integrado (squash)", log_text)

    def test_pr_merge_failure_is_shown(self) -> None:
        from unittest import mock

        from git_panel.core import github
        from tests.git_support import git

        git(self.work, "remote", "set-url", "origin", "https://github.com/octocat/Hello-World.git")
        pr = {
            "number": 8,
            "title": "Conflitante",
            "user": {"login": "bob"},
            "head": {"ref": "feat/x"},
            "base": {"ref": "main"},
        }
        with (
            mock.patch.object(github, "resolve_token", return_value="tok"),
            mock.patch.object(github, "list_pulls", return_value=[pr]),
            mock.patch.object(github, "contributors", return_value=[]),
            mock.patch.object(github, "pull_detail", return_value={"state": "open", "mergeable": False, "mergeable_state": "dirty"}),
            mock.patch.object(github, "pull_files", return_value=[]),
            mock.patch.object(github, "merge_pull", side_effect=github.GitHubError("GitHub 405: Pull Request is not mergeable", status=405)),
        ):
            self.window._refresh_pulls()
            self.wait_idle()
            self.wait_idle()
            self.assertIn("mergeable: não (conflito)", self.window.pr_detail.toPlainText())
            self.window.merge_pull(8, "merge")
            self.wait_idle()
            self.assertIn("Merge não aceito", self.window.pr_detail.toPlainText())
            self.assertIn("merge falhou", self.window.log_view.toPlainText())

    def _make_rebase_conflict(self) -> None:
        from tests.git_support import git, git_try

        git(self.work, "switch", "-c", "feat")
        (self.work / "README.md").write_text("# projeto\nlinha feature\n", encoding="utf-8")
        git(self.work, "commit", "-am", "feat muda a linha")
        git(self.work, "switch", "main")
        (self.work / "README.md").write_text("# projeto\nlinha main\n", encoding="utf-8")
        git(self.work, "commit", "-am", "main muda a linha")
        proc = git_try(self.work, "rebase", "feat")
        self.assertNotEqual(proc.returncode, 0)

    def test_theme_switch_applies_and_persists(self) -> None:
        from git_panel.core.config import ConfigStore

        self.window.btn_theme_dark.click()
        self.app.processEvents()
        self.assertEqual(self.window.resolved_theme, "dark")
        self.assertIn("#202020", self.app.styleSheet())
        self.assertEqual(self.window.diff_view._colors["add_bg"], "#1B3326")
        self.assertEqual(self.window.commit_diff_view._colors["add_bg"], "#1B3326")
        self.assertEqual(ConfigStore(self.config_file).theme, "dark")

        self.window.btn_theme_light.click()
        self.app.processEvents()
        self.assertEqual(self.window.resolved_theme, "light")
        self.assertIn("#F3F3F3", self.app.styleSheet())
        self.assertEqual(ConfigStore(self.config_file).theme, "light")

    def test_history_tab_shows_commits_and_colored_diff(self) -> None:
        from tests.git_support import git

        (self.work / "README.md").write_text("# projeto\nlinha nova\n", encoding="utf-8")
        git(self.work, "commit", "-am", "segundo commit")

        self.window.tabs.setCurrentIndex(3)
        self.app.processEvents()
        self.wait_idle()
        self.wait_idle()  # worker do detalhe do commit selecionado

        self.assertEqual(self.window.commits_list.count(), 2)
        self.assertIn("segundo commit", self.window.commits_list.item(0).text())
        self.assertIn("initial", self.window.commits_list.item(1).text())
        meta = self.window.commit_meta.text()
        self.assertIn("segundo commit", meta)
        self.assertIn("Arquivos (1)", meta)
        self.assertIn("README.md", meta)

        diff_text = self.window.commit_diff_view.toPlainText()
        self.assertIn("+linha nova", diff_text)
        self.assertIn("-linha base", diff_text)
        self.assertIn("add", self.window.commit_diff_view.line_kinds)
        self.assertIn("del", self.window.commit_diff_view.line_kinds)
        self.assertTrue(self.window.commit_diff_view.extraSelections())

        self.window.commits_list.setCurrentRow(1)
        self.wait_idle()
        self.assertIn("initial", self.window.commit_meta.text())
        self.assertIn("+linha base", self.window.commit_diff_view.toPlainText())

    def test_conflict_tab_resolves_theirs_and_continues(self) -> None:
        from tests.git_support import git

        self._make_rebase_conflict()
        self.window._refresh_repos(select_path=str(self.work))
        self.app.processEvents()

        self.assertEqual(self.window.conflicts_list.count(), 1)
        self.assertEqual(self.window.conflicts_list.item(0).text(), "README.md")
        self.assertIn("Rebase em andamento", self.window.conflict_status.text())
        self.assertIn("<<<<<<<", self.window.conflict_edit.toPlainText())
        self.assertIn("conflict", self.window.conflict_edit.line_kinds)
        self.assertIn("ours:", self.window.conflict_info.text())
        self.assertIn("theirs:", self.window.conflict_info.text())
        self.assertTrue(self.window.btn_conf_ours.isEnabled())
        self.assertTrue(self.window.btn_conf_continue.isEnabled())

        self.window.resolve_selected_conflict("theirs")
        self.wait_idle()
        self.assertEqual(self.window.conflicts_list.count(), 0)
        self.assertIn("sem arquivos em conflito", self.window.conflict_status.text())
        self.assertIn("linha main", (self.work / "README.md").read_text(encoding="utf-8"))

        self.window.continue_conflict()
        self.wait_idle()
        self.assertIn("Nenhum rebase", self.window.conflict_status.text())
        self.assertIn("continuar:", self.window.log_view.toPlainText())
        self.assertEqual(git(self.work, "symbolic-ref", "--short", "HEAD"), "main")

    def test_conflict_save_blocks_markers_and_abort(self) -> None:
        from tests.git_support import git

        self._make_rebase_conflict()
        self.window._refresh_repos(select_path=str(self.work))
        self.app.processEvents()

        self.window.conflict_edit.setPlainText("<<<<<<< HEAD\na\n=======\nb\n>>>>>>> feat\n")
        self.window.save_conflict_resolution()
        self.app.processEvents()
        self.assertIn("Ainda há marcadores", self.window.conflict_status.text())
        self.assertFalse(self.window.busy)

        self.window.conflict_edit.setPlainText("resolvido à mão\n")
        self.window.save_conflict_resolution()
        self.wait_idle()
        self.assertEqual(self.window.conflicts_list.count(), 0)
        self.assertEqual((self.work / "README.md").read_text(encoding="utf-8"), "resolvido à mão\n")

        self.window.abort_conflict()
        self.wait_idle()
        self.assertIn("Nenhum rebase", self.window.conflict_status.text())
        self.assertEqual(git(self.work, "symbolic-ref", "--short", "HEAD"), "main")
        self.assertIn("linha main", (self.work / "README.md").read_text(encoding="utf-8"))

    def test_native_notifications_on_sync_outcomes(self) -> None:
        from unittest import mock

        from git_panel.core.sync import SyncResult

        with mock.patch("git_panel.ui.main_window.notify") as notif:
            self.window._on_sync_done(SyncResult(status="no_changes", detail="nada", at="2026-01-01T10:00"))
            notif.assert_not_called()
            self.window._on_sync_done(SyncResult(status="conflict", detail="conflito", at="2026-01-01T10:00"))
            notif.assert_called_once()
            args = notif.call_args.args
            self.assertEqual(args[1], "Git Panel")
            self.assertIn("conflict", args[2])
            self.assertEqual(args[3], "warn")

            notif.reset_mock()
            self.window._on_auto_sync_done(("CloudHD", SyncResult(status="error", detail="falhou", at="2026-01-01T10:00")))
            notif.assert_called_once()
            self.assertEqual(notif.call_args.args[3], "error")


    def test_commit_field_suggests_message_from_changes(self) -> None:
        (self.work / "README.md").write_text("# projeto\nlinha base\nmexida\n", encoding="utf-8")
        (self.work / "novo.py").write_text("print('novo')\n", encoding="utf-8")
        self.window._refresh_repos(select_path=str(self.work))
        self.app.processEvents()
        placeholder = self.window.commit_edit.placeholderText()
        self.assertTrue(placeholder.startswith("Sugestão: feat:"), placeholder)
        self.assertIn("README.md", placeholder)
        self.assertTrue(self.window.btn_commit.isEnabled())
        self.assertTrue(self.window.btn_commit_push.isEnabled())

    def test_manual_commit_with_typed_message(self) -> None:
        from tests.git_support import git

        (self.work / "README.md").write_text("# projeto\nlinha base\ncommit manual\n", encoding="utf-8")
        self.window._refresh_repos(select_path=str(self.work))
        self.app.processEvents()
        self.window.commit_edit.setText("feat: commit escrito na tela")
        self.window.btn_commit.click()
        self.wait_idle()
        self.assertEqual(git(self.work, "log", "-1", "--format=%s"), "feat: commit escrito na tela")
        self.assertEqual(self.window.commit_edit.text(), "")
        self.assertIn("(nenhuma alteração local)", self.window.changes_list.item(0).text())

    def test_manual_commit_blank_uses_suggestion_and_push_button_combo(self) -> None:
        from tests.git_support import git

        (self.work / "README.md").write_text("# projeto\nlinha base\nenviar\n", encoding="utf-8")
        self.window._refresh_repos(select_path=str(self.work))
        self.app.processEvents()
        self.window.commit_edit.setText("")
        self.window.btn_commit_push.click()
        self.wait_idle()
        subject = git(self.work, "log", "-1", "--format=%s")
        self.assertTrue(subject.startswith("docs: atualiza README.md"), subject)
        self.assertEqual(git(self.bare, "log", "-1", "--format=%s", "main"), subject)

    def test_push_with_uncommitted_changes_is_blocked_with_hint(self) -> None:
        from tests.git_support import git

        (self.work / "README.md").write_text("# projeto\nlinha base\npush sem commit\n", encoding="utf-8")
        self.window._refresh_repos(select_path=str(self.work))
        self.app.processEvents()
        self.window.btn_push.click()
        self.wait_idle()
        self.assertIn("Alterações sem commit", self.window.info_bar.title_label.text())
        self.assertEqual(git(self.bare, "log", "-1", "--format=%s", "main"), "initial")


if __name__ == "__main__":
    unittest.main()
