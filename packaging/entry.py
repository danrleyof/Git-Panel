"""Ponto de entrada para o binario empacotado (PyInstaller)."""

import sys

import git_panel.ui.app  # noqa: F401 - import explicito para o PyInstaller coletar PySide6
from git_panel.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
