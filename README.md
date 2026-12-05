<div align="center">

<img src="docs/images/logo.png" width="112" alt="Forma logo">

# Forma

**Convert files right on your computer. Fast, private, free.**

Select files in Explorer, tap **Ctrl**, pick a format. Done.

<a href="https://apps.microsoft.com/detail/9P2K8Q14STX6?referrer=appbadge&mode=direct"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/microsoft-store-en-us-light.svg"><img src="docs/images/microsoft-store-en-us-dark.svg" width="200" alt="Download from the Microsoft Store"></picture></a>

[![Download for Windows](https://img.shields.io/badge/Download-for%20Windows-e11d2e?style=for-the-badge&logo=data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgZmlsbD0ibm9uZSIgc3Ryb2tlPSJ3aGl0ZSIgc3Ryb2tlLXdpZHRoPSIyLjQiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCI+PHBhdGggZD0iTTEyIDR2MTFtLTUtNSA1IDUgNS01TTUgMjBoMTQiLz48L3N2Zz4=)](https://github.com/0nivip/Forma/releases/latest/download/Forma-Setup.exe)

<sub>The Store version converts everything except Office files with their original layout.</sub>

[![License](https://img.shields.io/badge/license-PolyForm%20Noncommercial-8f101c)](LICENSE.md)
[![Latest release](https://img.shields.io/github/v/release/0nivip/Forma?color=8f101c&label=version)](https://github.com/0nivip/Forma/releases)
[![Stars](https://img.shields.io/github/stars/0nivip/Forma?color=8f101c)](https://github.com/0nivip/Forma/stargazers)

English · [Русский](README.ru.md)

<img src="docs/images/demo.gif" width="720" alt="Select files in Explorer, tap Ctrl, pick a format">

</div>

## Why Forma

- **One key.** Orbit, the radial menu, opens at the mouse pointer and shows only the formats your
  files can really become. Also works while you drag files.
- **Private.** Nothing is uploaded. No account, no statistics, no ads.
- **Careful.** Existing files are never overwritten, originals are kept, and Forma tells you when
  something would be lost.
- **Safe.** Office files are opened by LibreOffice in a sandbox without network and without access
  to your files.
- **Light.** It waits in the background without using the processor.
- **Yours.** Arrange Orbit, save presets, choose colours, and use it in 9 languages.

## Formats

| | Read and write | Engine |
|---|---|---|
| 🖼️ **Images** | PNG, JPEG, WebP, AVIF, GIF, BMP, TIFF, ICO, JPEG 2000, TGA, QOI, DDS, PCX, PPM, ICNS, SGI *(read: PSD, CUR)* | included |
| 📄 **PDF** | to images and text, from images and documents, join, choose pages | included |
| 📝 **Documents** | TXT, Markdown, HTML, PDF *(read: DOCX, ODT, EPUB, FB2)* | included |
| 📊 **Tables** | XLSX, CSV, JSON *(write: HTML, Markdown)* | included |
| 🗜️ **Archives** | ZIP, TAR, TGZ | included |
| 🎬 **Video** | MP4, MKV, WebM, MOV, AVI, M4V, WMV, FLV, MPEG, TS, 3GP *(write: GIF, sound only)* | FFmpeg, one click |
| 🎵 **Audio** | MP3, WAV, FLAC, AAC, M4A, OGG, Opus, WMA, AIFF, AC-3, MKA *(read: AMR)* | FFmpeg, one click |
| 💼 **Office** | DOCX, DOC, ODT, RTF, XLSX, XLS, ODS, PPTX, PPT, ODP and PDF with the original layout | LibreOffice 26.8, if installed |

Details and limits: [docs/DETAILS.md](docs/DETAILS.md)

## Install

**Microsoft Store** *(recommended: no Windows warning, updates by the Store)*: [Forma: File Converter](https://apps.microsoft.com/detail/9P2K8Q14STX6?referrer=appbadge&mode=direct), or in a terminal:

```powershell
winget install 9P2K8Q14STX6
```

The Store version does not convert Word, Excel and PowerPoint files with their original layout ([why](https://github.com/0nivip/Forma/issues/3)); everything else is the same. Install only one of the two versions.

**Installer from GitHub** *(all formats, including Office files through LibreOffice)*:

1. Download **[Forma-Setup.exe](https://github.com/0nivip/Forma/releases/latest/download/Forma-Setup.exe)**
   (Windows 10 version 1809 or newer, 64-bit).
2. Run it. No administrator rights are needed.
3. Select some files in Explorer and tap **Ctrl**.

Forma is not code-signed yet, so Windows may show *"Windows protected your PC"*. To check that the
file is the real one, compare its checksum with the SHA-256 shown next to it on the
[release page](https://github.com/0nivip/Forma/releases/latest):

```powershell
Get-FileHash "$env:USERPROFILE\Downloads\Forma-Setup.exe"
```

Then choose *More info → Run anyway*. To remove Forma: *Settings → Apps → Forma → Uninstall*.

**Package managers** *(coming soon, not available yet)*:

```powershell
winget install 0nivip.Forma
scoop bucket add 0nivip https://github.com/0nivip/scoop-bucket
scoop install 0nivip/forma
```

<div align="center">
<img src="docs/images/home.png" width="49%" alt="Home page">
<img src="docs/images/settings.png" width="49%" alt="Settings page">
</div>

## Forma or an online converter?

| | Forma | A typical online converter |
|---|---|---|
| Your files | stay on your computer | are uploaded to someone's server |
| Without internet | works | does not work |
| Many files at once | yes, no size limits of a service | often limited |
| Account, ads, waiting queue | none | often |
| Where it works | on Windows only | in any browser, on any system |
| Unusual formats | the formats listed above | sometimes more |

If you only need to convert one file on a phone, a website is fine. For private files, many files
or regular work on Windows, Forma is made for you.

## Support

Forma is free. If it helped you:

- ⭐ **give it a star** here on GitHub: it costs nothing and helps others find it
- ❤️ support it on [GitHub Sponsors](https://github.com/sponsors/0nivip),
  [Ko-fi](https://ko-fi.com/0nivip) or [Patreon](https://www.patreon.com/cw/0nivip)

## Ideas and contributions

Ideas and bug reports are welcome: [open an issue](https://github.com/0nivip/Forma/issues/new/choose).
Pull requests are reviewed too, for example faster code, new formats or better translations. See
[CONTRIBUTING.md](CONTRIBUTING.md) for how to run, test and build Forma.

## Made with Claude Code

Forma is developed by [0nivip](https://github.com/0nivip) together with
[Claude Code](https://claude.com/claude-code): ideas, decisions and testing by a human, much of the
code by AI. Nothing to hide: what counts is that it helps.

## License

Forma is free for personal and other noncommercial use under the
[PolyForm Noncommercial License 1.0.0](LICENSE.md). Commercial use needs a separate permission from
the author. Software by others that is part of Forma keeps its own licenses:
[THIRD_PARTY.md](THIRD_PARTY.md).
