# Gera dist\Git-Panel.exe (onefile, sem console) no Windows. Roda da raiz do projeto.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
New-Item -ItemType Directory -Force -Path "$Root\build" | Out-Null

python -m PyInstaller --noconfirm --clean --windowed --onefile --name Git-Panel `
    --icon "$Root\git_panel\resources\icon.ico" `
    --paths "$Root" `
    --distpath "$Root\build\dist-win" --workpath "$Root\build\pyi-win" --specpath "$Root\build" `
    --add-data "$Root\git_panel\resources;git_panel\resources" `
    --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.QtWebEngineQuick --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtQml --exclude-module PySide6.QtPdf `
    "$Root\packaging\entry.py"

New-Item -ItemType Directory -Force -Path "$Root\dist" | Out-Null
Copy-Item "$Root\build\dist-win\Git-Panel.exe" "$Root\dist\Git-Panel.exe" -Force
Get-Item "$Root\dist\Git-Panel.exe" | Select-Object Name, Length
