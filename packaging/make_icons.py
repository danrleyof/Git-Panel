"""Gera os icones do app (PNG 256px e ICO multi-tamanho) a partir do renderer isometrico."""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(ROOT))


def render_pngs(sizes: list[int]) -> dict[int, bytes]:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    _ = app
    from git_panel.ui.icons import _render_app_pixmap

    out: dict[int, bytes] = {}
    for size in sizes:
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        _render_app_pixmap("light", size).save(buf, "PNG")
        out[size] = bytes(buf.data())
    return out


def write_ico(path: Path, pngs: dict[int, bytes]) -> None:
    sizes = sorted(pngs)
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = b""
    data = b""
    for size in sizes:
        blob = pngs[size]
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
        data += blob
    path.write_bytes(header + entries + data)


def main() -> int:
    resources = ROOT / "git_panel" / "resources"
    pngs = render_pngs([16, 24, 32, 48, 64, 128, 256])
    (resources / "icon.png").write_bytes(pngs[256])
    write_ico(resources / "icon.ico", pngs)
    print("gerado:", resources / "icon.png", resources / "icon.ico")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
