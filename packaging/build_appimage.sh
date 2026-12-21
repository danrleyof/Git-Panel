#!/bin/sh
# Gera dist/Git-Panel-x86_64.AppImage (roda de dentro da raiz do projeto).
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [ -x "$ROOT/.venv/bin/python" ]; then
    PY="$ROOT/.venv/bin/python"
else
    PY="$(command -v python3)"
fi
mkdir -p "$ROOT/build"

echo "[1/4] icones"
if [ ! -f "$ROOT/git_panel/resources/icon.png" ] || [ ! -f "$ROOT/git_panel/resources/icon.ico" ]; then
    QT_QPA_PLATFORM=offscreen "$PY" "$ROOT/packaging/make_icons.py"
fi

echo "[2/4] PyInstaller (onedir)"
"$PY" -m PyInstaller --noconfirm --clean --windowed --name git-panel \
    --paths "$ROOT" \
    --distpath "$ROOT/build/dist" --workpath "$ROOT/build/pyi" --specpath "$ROOT/build" \
    --add-data "$ROOT/git_panel/resources:git_panel/resources" \
    --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets \
    --exclude-module PySide6.QtWebEngineQuick --exclude-module PySide6.QtQuick \
    --exclude-module PySide6.QtQml --exclude-module PySide6.QtPdf \
    "$ROOT/packaging/entry.py"

echo "[3/4] montando AppDir"
APPDIR="$ROOT/build/Git-Panel.AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/lib"
cp -r "$ROOT/build/dist/git-panel" "$APPDIR/usr/lib/git-panel"
cp "$ROOT/packaging/AppRun" "$APPDIR/AppRun"
chmod +x "$APPDIR/AppRun"
cp "$ROOT/packaging/git-panel.desktop" "$APPDIR/git-panel.desktop"
cp "$ROOT/git_panel/resources/icon.png" "$APPDIR/git-panel.png"
cp "$ROOT/git_panel/resources/icon.png" "$APPDIR/.DirIcon"
ln -sf usr/lib/git-panel/git-panel "$APPDIR/usr/bin/git-panel"

echo "[4/4] appimagetool"
TOOL="$ROOT/build/appimagetool-runtime/AppRun"
if [ ! -x "$TOOL" ]; then
    mkdir -p "$ROOT/build/tool"
    curl -fsSL -o "$ROOT/build/appimagetool.AppImage" \
        "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
    chmod +x "$ROOT/build/appimagetool.AppImage"
    (cd "$ROOT/build/tool" && "$ROOT/build/appimagetool.AppImage" --appimage-extract >/dev/null)
    cp -r "$ROOT/build/tool/squashfs-root" "$ROOT/build/appimagetool-runtime"
    chmod +x "$ROOT/build/appimagetool-runtime/AppRun"
fi
mkdir -p "$ROOT/dist"
ARCH=x86_64 "$TOOL" "$APPDIR" "$ROOT/dist/Git-Panel-x86_64.AppImage"
ls -lh "$ROOT/dist/Git-Panel-x86_64.AppImage"
