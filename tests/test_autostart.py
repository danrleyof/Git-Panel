"""Testes do autostart sem tocar no systemd real (subprocess mockado)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from git_panel.core import autostart


class AutostartTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gp-auto-"))
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        os.environ["XDG_CONFIG_HOME"] = str(self.tmp / "xdg")
        self.calls: list[list[str]] = []
        self._orig_run = autostart._run

        def fake_run(cmd: list[str]) -> subprocess.CompletedProcess:
            self.calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "", "")

        autostart._run = fake_run  # type: ignore[assignment]

    def tearDown(self) -> None:
        autostart._run = self._orig_run  # type: ignore[assignment]
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg
        shutil.rmtree(self.tmp, ignore_errors=True)

    @unittest.skipIf(sys.platform == "win32", "unit systemd e Linux")
    def test_install_status_uninstall_linux(self) -> None:
        ok, msg = autostart.install_autostart()
        self.assertTrue(ok, msg)
        unit = autostart._linux_unit_path()
        self.assertTrue(unit.exists())
        content = unit.read_text(encoding="utf-8")
        self.assertIn("ExecStart=", content)
        self.assertIn("-m git_panel daemon", content)
        self.assertIn("WantedBy=default.target", content)
        self.assertTrue(any("daemon-reload" in cmd for cmd in self.calls))
        self.assertTrue(any("enable" in cmd and "--now" in cmd for cmd in self.calls))

        self.assertTrue(autostart.autostart_status().startswith("instalado"))

        ok, msg = autostart.uninstall_autostart()
        self.assertTrue(ok, msg)
        self.assertFalse(unit.exists())
        self.assertTrue(any("disable" in cmd for cmd in self.calls))

    @unittest.skipIf(sys.platform == "win32", "unit systemd e Linux")
    def test_failure_in_systemctl_is_reported(self) -> None:
        def failing(cmd: list[str]) -> subprocess.CompletedProcess:
            self.calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 1, "", "systemd indisponivel")

        autostart._run = failing  # type: ignore[assignment]
        ok, msg = autostart.install_autostart()
        self.assertFalse(ok)
        self.assertIn("systemctl falhou", msg)
        self.assertTrue(autostart._linux_unit_path().exists())


if __name__ == "__main__":
    unittest.main()
