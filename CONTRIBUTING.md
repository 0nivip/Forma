# Contributing to Forma

Thank you for wanting to improve Forma. Everything is considered: ideas, bug reports, faster code,
new formats, design and translations.

## Ideas and bugs

Open an [issue](https://github.com/0nivip/Forma/issues/new/choose). For a bug, please say which
file format was involved and what happened. Do not attach private files. Report security problems
privately (*Security → Report a vulnerability*, if available) instead of in a public issue.

## Run it from source

Windows 10/11, Python 3.14 (3.13 also works), PowerShell:

```powershell
git clone https://github.com/0nivip/Forma.git
cd Forma
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m fileconverter.gui
```

## Test it

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

Tests that need FFmpeg or LibreOffice are skipped if they are not installed.

## Build it

The results (`build`, `dist`) are not part of the repository: releases are published on GitHub.

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
powershell -ExecutionPolicy Bypass -File packaging\build.ps1             # dist\Forma\Forma.exe
powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Installer  # needs Inno Setup 6.6+
.\.venv\Scripts\python.exe packaging\smoke_test.py
```

## Where things are

| Folder | Contents |
|---|---|
| `src/fileconverter/core` | formats, routes, errors; no Qt |
| `src/fileconverter/conversion` | the runner and one module per engine |
| `src/fileconverter/infrastructure` | FFmpeg, LibreOffice, sandbox, Explorer, settings |
| `src/fileconverter/gui` | window, Orbit, pages, translations (`languages`) |
| `packaging` | program, installer, licenses |

## Pull requests

- Open an issue first if the change is large.
- Keep one topic per pull request, and add tests for what it changes.
- Forma's promises must stay true: files are never uploaded, existing files are never overwritten,
  originals are never deleted directly, untrusted documents are never opened without protection.
- New texts need an entry in every language file. A wrong or unnatural translation is a good first
  pull request.
- New dependencies need a good reason and a license that fits.

By opening a pull request you confirm that you wrote the change (or may contribute it), and you
allow the author of Forma to use, change and distribute it as part of Forma under any license,
including commercial ones. You keep the copyright of your work.
