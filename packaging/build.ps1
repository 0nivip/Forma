# Builds dist\Forma\Forma.exe, and with -Installer also dist\installer\Forma-Setup.exe.
# Run from the repository root. The installer needs Inno Setup 6.6 or newer: in
# .tools\innosetup (portable) or installed.
param([switch]$Installer)
$ErrorActionPreference = "Stop"
$python = ".\.venv\Scripts\python.exe"

& $python packaging\make_icon.py
if ($LASTEXITCODE -ne 0) { throw "Icon failed" }
$version = (& $python packaging\version_info.py build\version_info.txt).Trim()
if ($LASTEXITCODE -ne 0) { throw "Version failed" }
& $python -m PyInstaller --noconfirm --clean --onedir --windowed `
    --icon "$PWD\build\forma.ico" --version-file "$PWD\build\version_info.txt" `
    --name Forma --paths src --specpath build --distpath dist --workpath build `
    --collect-all pypdfium2 --collect-all pypdfium2_raw --collect-all winrt `
    --exclude-module tkinter --exclude-module pytest --exclude-module PySide6.QtQml `
    packaging\forma_gui.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Copy-Item LICENSE.md dist\Forma\LICENSE.md
& $python packaging\third_party.py dist\Forma\licenses
if ($LASTEXITCODE -ne 0) { throw "Licenses failed" }

if ($Installer) {
    $iscc = @(
        ".tools\innosetup\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $iscc) { throw "Inno Setup 6 was not found (https://jrsoftware.org/isdl.php)" }
    Copy-Item LICENSE.md build\license.txt
    & $iscc /Qp "/DAppVersion=$version" packaging\forma.iss
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
    $hash = (Get-FileHash dist\installer\Forma-Setup.exe -Algorithm SHA256).Hash.ToLower()
    "$hash  Forma-Setup.exe" | Set-Content dist\installer\Forma-Setup.exe.sha256 -Encoding ascii
}
