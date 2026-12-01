# Details and limits

What Forma does exactly, for those who want to know. Overview: [README](../README.md).

## What it converts

| Kind | Formats | Engine |
|---|---|---|
| Images | PNG, JPEG, WebP, AVIF, GIF (incl. animated), BMP, TIFF, ICO, JPEG 2000, TGA, QOI, DDS, PCX, PPM, ICNS, SGI; read only: PSD (the finished picture), CUR | Pillow (bundled Python dependency) |
| Video | MP4, MKV, WebM, MOV, AVI, M4V, WMV, FLV, MPEG, MPEG-TS, 3GP; → GIF, → sound only | FFmpeg (one click on the *Engines* page) |
| Audio | MP3, WAV, FLAC, AAC, M4A, OGG, Opus, WMA, AIFF, AC-3, MKA; read only: AMR | FFmpeg |
| Office | DOCX, DOC, ODT, RTF; XLSX, XLS, ODS; PPTX, PPT, ODP ↔ each other and → PDF | LibreOffice 26.8 (if installed), in a sandbox |
| Documents | DOCX, ODT, EPUB, FB2, TXT, Markdown, HTML → PDF, HTML, TXT, Markdown | mammoth, Forma's own readers, Qt (bundled) |
| Tables | CSV, JSON, XLSX ↔ each other; → HTML, Markdown | openpyxl (bundled), Forma |
| Archives | ZIP, TAR, TGZ ↔ each other | Python (bundled) |
| PDF | PDF → PNG / JPEG / WebP / TXT, PDF → PDF (chosen pages, joining), images → PDF | pypdfium2 / PDFium (bundled) |

LibreOffice is optional and runs only inside an AppContainer without capabilities: no
network, no access to the user's files, limited memory, macros off. If the sandbox cannot
be set up, nothing is opened. Without LibreOffice, documents → PDF shows text, lists, tables and embedded pictures but does **not** reproduce the original page
layout (fonts, columns, headers).

Text files are recognised by extension, and only if the beginning of the file looks like
text; every other file is recognised by content. TGA has no signature and is recognised
by extension. Documents never load files or network addresses they refer to. Archives
are converted in a stream without being unpacked as files: entries with unsafe names are
refused, links are left out, and the size is limited to 4 GiB and 100,000 entries. Text
files are limited to 20 MiB, tables to 5 million cells.

### Images

Every image format converts to every other one (and to PDF).

- **AVIF** uses the libavif codecs bundled in Pillow's wheels (dav1d for reading, aom
  for writing). At startup Forma checks that it can really read and write a tiny AVIF;
  AVIF routes are offered only for what works, otherwise the GUI and CLI explain what
  is missing (e.g. "cannot write AVIF … update Pillow"). Files with the `avif`/`avis`
  brands, or `mif1` listing AVIF as compatible, are recognised; HEIC is not supported.
- **Animation** (animated GIF, WebP, APNG, AVIF sources): converted to GIF, WebP, PNG
  (as APNG) or AVIF, every frame is kept with its duration, the loop count and
  transparency. Loop counts are translated between formats (a GIF "loop" counts
  repeats, WebP/APNG count total plays). Pillow cannot read the loop count of AVIF
  files: an animated AVIF source is converted as looping forever, and a finite loop
  written to AVIF cannot be verified (warnings say so). Converted to JPEG, BMP, TIFF
  or ICO, only the first frame is kept and the job warns that the animation was lost.
  Animations above 2000 frames or 64 megapixels in total are refused rather than
  loaded into memory. Animated WebP with transparency is written with every frame as
  a key frame, because libwebp otherwise drops the alpha channel (larger files).
- **GIF** output: at most 256 colours and only on/off transparency (a warning reports
  semi-transparent pixels).
- **ICO** output: icons are square, so a non-square image is centred on a transparent
  square (never stretched); anything above 256 × 256 is scaled down to 256 × 256 (both
  reported as warnings). The icon contains the standard sizes 16, 24, 32, 48, 64, 128
  and 256 up to the image size (plus the image's own size). ICO input uses the
  largest size in the file.
- **Quality** (GUI field / CLI `--quality`): JPEG 1–95 (default 90), WebP 1–100
  (default 90), AVIF 1–100 (default 75, Pillow's default). Shown only for those
  targets; other targets reject the option.
- **Presets** (GUI *Preset* / CLI `--preset`) for the same targets (and PDF → JPEG)
  set the encoder quality to fixed, per-codec values. The numbers differ because the
  codecs' scales are not comparable:

  | Preset | JPEG | WebP | AVIF |
  |---|---|---|---|
  | High quality (`high`) | 92 | 90 | 85 |
  | Balanced (`balanced`) | 82 | 80 | 65 |
  | Smaller file (`small`) | 65 | 60 | 45 |

  The default preset is **Custom** (`custom`): the Quality value decides, exactly as
  before presets existed. In the GUI, choosing a preset fills in Quality; changing
  Quality yourself switches the preset back to Custom. In the CLI, a preset together
  with a different `--quality` is rejected as contradictory. Lossless and palette
  formats (PNG, GIF, BMP, TIFF, ICO) have no preset or quality.

## Radial menu and background mode (Windows)

Select files in Explorer or on the desktop and tap **Ctrl**: a circular menu
opens at the mouse pointer with the formats that all selected files can become. Click a
format (or use the arrows and Enter); the result is saved next to each original, with
default options. Wheel or Tab shows more formats, Esc closes, a click in the centre opens
the main window. Files can also be dropped on a format; originals are never moved.

While dragging files in Explorer, press the key and drop them on a format. The *Shortcuts*
page offers Ctrl, Shift or an own combination.

*Settings* decides where results go, what is appended to their names and whether originals
are kept (default) or moved to the Recycle Bin. They are moved only after a successful
conversion without warnings into exactly one file of the same kind, if the original did not
change meanwhile, no other job needs it and it is on a local disk; never deleted directly.

The interface is available in English, Chinese (simplified), Spanish, Portuguese (Brazil),
Russian, German, French, Japanese and Korean (see `gui/languages`); the language changes at
once.

*Orbit* arranges the segments for every kind of file, *Presets* are formats with
your own options, *Theme* changes the colours. In the open wheel, 1-8 choose a segment.

Closing the window keeps Forma running in the notification area (or quits, see *Settings*).
Only one instance runs per user. The selection is read through Explorer's COM interface (the
clipboard is not used). There is no keyboard hook: a single key is read with Raw Input, which
cannot delay or swallow keys, and only while an Explorer window or the desktop is in front;
combinations use `RegisterHotKey`. Nothing runs while Forma is idle. At most 500
files are read at once; the list keeps the last 200 results of quick conversions.

## Batches, retrying and output names

- Any number of files can be added at once or later, by *Add Files…* or drag and
  drop. A file that is still waiting, queued or being converted is not added twice
  (the status bar says how many were skipped); a finished file can be added again.
- Every job keeps its own status, progress, output file(s) and error message. A failed
  job does not stop the others. Jobs that have not started yet can be removed with
  *Remove Selected*; running jobs are stopped with *Cancel Selected*.
- **Retry Failed** runs the selected failed jobs again (all failed jobs if nothing is
  selected) as new attempts listed under the original, e.g. "photo.png (attempt 2)".
  The retry uses the original input, target, options, output folder and metadata
  choice — not what the window shows now. Before retrying, Forma checks that the file
  still exists, is still a supported format, and that the output folder exists;
  otherwise it explains why and starts nothing. The earlier attempt stays in the list
  as "Failed (retried)" and cannot be retried again, so the same job never runs
  twice. Successful and cancelled jobs are never rerun.
- **Output names** are chosen when jobs are queued, in list order: the first job
  gets `photo.jpg`; if that file exists, or another job of the batch (or one already
  queued) wants the same name, the next free one is used (`photo (1).jpg`,
  `photo (2).jpg`, … — case-insensitive, as Windows compares names). The result does
  not depend on which job happens to finish first. Multi-file outputs reserve their
  base name the same way (`doc_page_001.png`, or `doc (1)_page_001.png`), and every
  single file is again checked for collisions when it is saved. Existing files and
  the source file are never overwritten; a retry therefore never replaces an earlier
  result.

Video files can be converted to other video containers or to any audio format
(audio extraction). Audio files can be converted to other audio formats.

Default codecs per target (the first one available in the installed FFmpeg is used):

| Target | Video codec | Audio codec |
|---|---|---|
| MP4, MOV | H.264 (libx264), else MPEG-4 Part 2 | AAC |
| MKV | H.264, else VP9, else MPEG-4 Part 2 | AAC, else Opus / Vorbis / FLAC |
| WebM | VP9, else VP8 | Opus, else Vorbis |
| AVI | MPEG-4 Part 2 | MP3, else AC-3 |
| MP3 / WAV / FLAC | – | MP3 (LAME) / PCM 16-bit / FLAC |
| AAC / M4A | – | AAC (raw ADTS / in an M4A container) |
| OGG / Opus | – | Vorbis (else Opus) / Opus |

A target is offered only if the installed FFmpeg build has its container and a
suitable encoder; otherwise the application explains what is missing.

### Current audio/video limitations

- Everything is re-encoded (no lossless stream copy yet); lossy targets lose some quality.
- Only the first video and the first audio track are kept; subtitles, extra tracks
  and attachments are dropped (a warning is shown). Cover art is not copied to audio outputs.
- Video is converted to 8-bit 4:2:0 (yuv420p) for compatibility; HDR/10-bit is not preserved.
  Odd frame sizes are reduced by one pixel to even values.
- Metadata (tags, chapters) follows the *Preserve metadata* setting (see below).
- No quality/bitrate settings in the UI yet.

## Metadata and privacy

One setting, **Preserve metadata (may include personal information)**, is off by
default (GUI checkbox; CLI `--preserve-metadata`; stored as `preserve_metadata` in
`settings.json`, older settings files without it count as off). It applies to the
next conversion without a restart. Removal is best effort: only the items listed as
verified below are covered by tests, and format-specific information may remain.

| Backend | Off (default) | On |
|---|---|---|
| Images (Pillow) | EXIF (incl. GPS), XMP, ICC profile and JPEG comments are not written. Verified for JPEG/PNG/WebP sources → JPEG/PNG/WebP/TIFF/BMP, and for JPEG → AVIF. | EXIF (incl. GPS) and ICC are kept for JPEG/PNG/WebP/TIFF/AVIF targets; XMP only for JPEG/WebP/AVIF targets (Pillow limitation). GIF, BMP and ICO cannot hold them. Animations never carry metadata (a warning says so when preserving). JPEG comments, PNG text chunks and EXIF of TIFF sources are not kept. A TIFF with EXIF sub-blocks (e.g. GPS) is saved uncompressed, because the compressing writer cannot store them (a warning says so). |
| Audio/video (FFmpeg) | `-map_metadata -1 -map_metadata:s -1 -map_chapters -1`: global tags (title, artist, location, …), stream tags (titles, languages) and chapters are dropped, including for audio extraction. FFmpeg's own technical tags (encoder name, handler names) remain. | Tags and chapters are copied as FFmpeg does by default. |
| Images → PDF | JPEGs are embedded without EXIF/XMP/ICC/comment segments and without trailing data such as preview images; other images carry no metadata. No author/title is set on the PDF. | JPEGs are embedded byte for byte (their metadata stays inside the image stream, where PDF readers do not show it); metadata of other images cannot be stored in the PDF (a warning says so). |
| Documents, PDF → images | Not affected: these routes do not copy source metadata. | Same. |

In every mode the EXIF orientation is applied to the pixels (or, for JPEGs in a PDF,
to the page placement) exactly once; an orientation tag is never written back.
Without colour profiles, wide-gamut photos may look slightly less saturated.

## Documents and PDF

Some conversions create **several files**; one job owns all of them. The files are
first written to a hidden temporary folder and only moved into place after all of
them were produced; if moving fails half-way, the files already moved are removed
again, and a cancelled or failed job leaves no files behind. Existing files are never
overwritten (`name (1).ext` is used instead).

**DOCX → TXT** (UTF-8, no BOM, LF line endings, final newline):
- Each paragraph or heading is one line; blocks are separated by one blank line;
  empty paragraphs are skipped.
- List items are consecutive lines with `- ` or `1. ` prefixes, nested lists indented
  by two spaces. Table rows are one line each, cells separated by a TAB.
- Images are omitted; footnotes appear as a numbered list at the end.
- A document without any text is reported as "nothing to convert" (no empty file).

**DOCX → HTML** (UTF-8): semantic HTML (headings, paragraphs, lists, tables, links,
bold/italic, images embedded as `data:` URIs). The output is re-written through an
allow-list: only `http`, `https`, `mailto` and in-page links are kept (e.g.
`javascript:` links are removed), and the page carries a Content-Security-Policy that
blocks scripts and any network access. Word layout (fonts, sizes, page setup) is not
reproduced.

DOCX limitations: text boxes, shapes, headers/footers, comments, complex fields and
EMF/WMF images may be missing or simplified; converter warnings are summarised in the
job status and listed in the log. Password-protected (encrypted) and legacy `.doc`
files are not supported.

DOCX time limit and cancellation: mammoth cannot be interrupted, so each DOCX is
parsed in a short-lived child process (Python `multiprocessing`, "spawn"). Cancelling
the job or exceeding the time limit (120 seconds) kills that process; it never writes
files itself, so nothing partial can be left behind, and the job is reported as
cancelled or failed ("took longer than … seconds"). Starting the process costs about
0.2 s per document. If Forma itself is killed, the child (a daemon process) ends with
it on a normal exit, but not necessarily on a hard kill.

**XLSX → CSV** — one CSV per worksheet (`book_<sheet>.csv`, or `book.csv` if the
workbook has a single worksheet). Options: one worksheet by number or name; delimiter;
decimal separator; handling of formula-like text. GUI and CLI use the same options and
defaults (CLI: `--sheet`, `--delimiter`, `--decimal`, `--formulas`).
- Encoding: UTF-8 **with BOM** (so Excel detects the encoding). Line endings CRLF
  (RFC 4180); line breaks inside a cell are kept inside double quotes.
- Delimiter: **semicolon (default**, as expected by e.g. German Excel), comma, or tab —
  the same for every worksheet of an export. Fields are quoted only when they contain
  the delimiter, a quote or a line break; quotes inside are doubled.
- Values: the results Excel last saved. Formula cells without a saved result (files
  never recalculated in Excel) are exported as their formula text, with a warning.
  Numbers as stored (not as displayed, full precision, no thousands separators),
  dates as ISO 8601, booleans as TRUE/FALSE.
- Decimal separator: **comma (default**, `1.5` → `1,5`, to match the semicolon
  delimiter of German Excel) or dot (`--decimal dot`). It is applied only to cells
  that the workbook stores as numbers (including saved formula results); text cells
  stay exactly as stored even when they look numeric (`"1.5"`, `"001.50"`,
  `"Product 1.5"`), and dates, times and exported formula text are never changed.
  Very large or small numbers keep their exponent form (`1,5e+20`). With comma as
  both delimiter and decimal separator, such numbers are quoted (`"1,5"`) — valid CSV,
  but the semicolon delimiter is the better match. CSV does not record cell types:
  whether a program reads `1,5` as a number depends on its regional settings.
- Sheet names are made safe for Windows file names (`<>:"/\|?*`, reserved names
  such as `CON`) and de-duplicated (`_2`, `_3`, ...).
- Not exported: formatting, charts, comments, merged-cell layout, or several
  worksheets in one file.

**Formula injection.** Spreadsheet programs run cell text such as `=HYPERLINK(...)`
or `+cmd|...` as a formula when they open a CSV, and quoting does not prevent it. In
the default **protect** mode, a `'` is put in front of a text cell when its first
non-blank character is `=`, `+`, `-` or `@` (also the full-width forms), or when it
starts with a tab or carriage return; the job reports how many cells were changed.
Numeric cells and text that is just a number (`-5`, `+1,5`) are never changed. This
also turns exported formula text (see above) into plain text. Trade-off: protected
cells differ from the stored value, and some programs show the `'`. The **raw** mode
(`--formulas raw`) writes every value unchanged — only use it for files you trust or
that are not opened in a spreadsheet program.

**PDF → PNG / JPEG** — one image per page (`doc_page_001.png`, ...). Options: page
range (e.g. `1-3, 5`, default all) and resolution (36–600 DPI, default 150). At most
1000 pages per job; pages above ~60 megapixels are rendered at a lower resolution
(with a warning). The images are raster renderings, not editable text or vectors.
Password-protected PDFs are reported as such and not opened.

**Images → PDF** — one page per image at the image's resolution (96 DPI if unknown).
Several images can be combined into one PDF in the given order (GUI: select them and
press *Combine into One PDF*; CLI: `--combine`). JPEGs are embedded without
re-compression; other images are stored losslessly. EXIF orientation is applied;
transparency is flattened onto white; metadata follows the *Preserve metadata*
setting (see above). Colour profiles (ICC) are not applied. Multi-frame images
contribute their first frame.

PDFium is not thread-safe, so PDF jobs run one at a time even when several jobs are
queued.

## FFmpeg

Audio and video need **both `ffmpeg` and `ffprobe`**. Forma does **not** bundle FFmpeg.

The executables are searched in this order (the first working pair wins):

1. The folder in the `FORMA_FFMPEG_DIR` environment variable.
2. An `ffmpeg\` or `ffmpeg\bin\` folder next to a packaged application (reserved
   for a possible future bundled build; unused in development).
3. `PATH`. On Windows only real `.exe` files are accepted (no `.bat`/`.cmd` wrappers).

The *Engines* page installs a fixed LGPL build into `%LOCALAPPDATA%\FileConverter\engines`
(only when asked; size and SHA-256 are checked before anything is unpacked). An FFmpeg on
PATH is found at startup or with *Check again*.

Installation on Windows (one option; ffmpeg.org lists the available builds at
<https://ffmpeg.org/download.html>):

```powershell
winget install --id Gyan.FFmpeg.Essentials --exact
```

### Licensing note

This is not legal advice. Summary of the official sources
(<https://ffmpeg.org/legal.html>, <https://ffmpeg.org/download.html>):

- FFmpeg is LGPL 2.1+ by default; if GPL-only parts are enabled (e.g. libx264,
  libx265), the GPL applies to that FFmpeg build. `--enable-nonfree` builds are not
  redistributable.
- ffmpeg.org itself ships only source code. Windows binaries come from third parties;
  for example, the gyan.dev builds are licensed GPLv3, and BtbN offers both GPL and
  LGPL variants (the LGPL ones lack libx264/libx265).
- Forma runs FFmpeg as a separate program and does not link or ship it, so today it
  does not redistribute any FFmpeg code. **Shipping FFmpeg with Forma is an open
  decision**: it would mean complying with that build's license (for an LGPL build,
  the checklist on ffmpeg.org/legal.html; for a GPL build, the GPL), and codec patent
  questions (H.264, AAC, ...) need separate legal review for commercial distribution.

## Debugging CLI

```powershell
.\.venv\Scripts\python.exe -m fileconverter formats
.\.venv\Scripts\python.exe -m fileconverter convert photo.png --to jpeg --quality 85 --out-dir out
.\.venv\Scripts\python.exe -m fileconverter convert photo.jpg --to avif --quality 60
.\.venv\Scripts\python.exe -m fileconverter convert spinner.gif --to webp          # keeps the animation
.\.venv\Scripts\python.exe -m fileconverter convert logo.png --to ico
.\.venv\Scripts\python.exe -m fileconverter convert "my song.wav" --to mp3
.\.venv\Scripts\python.exe -m fileconverter convert report.docx --to txt
.\.venv\Scripts\python.exe -m fileconverter convert report.docx --to html --out-dir out
.\.venv\Scripts\python.exe -m fileconverter convert book.xlsx --to csv                # every sheet
.\.venv\Scripts\python.exe -m fileconverter convert book.xlsx --to csv --sheet "Q1"   # one sheet
.\.venv\Scripts\python.exe -m fileconverter convert book.xlsx --to csv --delimiter comma --decimal dot --formulas raw
.\.venv\Scripts\python.exe -m fileconverter convert photo.jpg --to png --preserve-metadata
.\.venv\Scripts\python.exe -m fileconverter convert doc.pdf --to png --pages 1-3 --dpi 300
.\.venv\Scripts\python.exe -m fileconverter convert doc.pdf --to jpeg --quality 85
.\.venv\Scripts\python.exe -m fileconverter convert a.jpg b.png c.jpg --to pdf --combine
.\.venv\Scripts\python.exe -m fileconverter convert a.jpg b.png --to pdf             # one PDF each
```
