"""Checks the packaged program's engines: Forma.exe is started with a copy of this
environment variable set, runs one conversion per engine and exits.

usage: .venv\\Scripts\\python.exe packaging/smoke_test.py [path to Forma.exe]
"""

import json
import os
import subprocess
import sys
import tempfile
import wave
import zipfile
from pathlib import Path

import openpyxl
from PIL import Image

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org"
DOCX = {
    "[Content_Types].xml": f'<Types xmlns="{R}/package/2006/content-types">'
    '<Default Extension="rels" '
    'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.wordprocessingml.document.main+xml"/></Types>',
    "_rels/.rels": f'<Relationships xmlns="{R}/package/2006/relationships"><Relationship '
    f'Id="rId1" Type="{R}/officeDocument/2006/relationships/officeDocument" '
    'Target="word/document.xml"/></Relationships>',
    "word/document.xml": f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>Hello</w:t>'
    "</w:r></w:p></w:body></w:document>",
}


def main() -> int:
    exe = Path(sys.argv[1] if len(sys.argv) > 1 else "dist/Forma/Forma.exe").resolve()
    with tempfile.TemporaryDirectory(prefix="forma-smoke-") as name:
        folder = Path(name)
        Image.new("RGB", (40, 30), "red").save(folder / "a.png")
        Image.new("RGB", (40, 30), "red").save(folder / "p.pdf")
        book = openpyxl.Workbook()
        book.active["A1"] = "x"
        book.save(folder / "b.xlsx")
        with zipfile.ZipFile(folder / "c.docx", "w") as archive:
            for part, text in DOCX.items():
                archive.writestr(part, text)
        jobs = [["a.png", t] for t in ("jpeg", "webp", "avif", "gif", "ico", "tiff", "pdf")]
        jobs += [["p.pdf", "png"], ["b.xlsx", "csv"], ["c.docx", "txt"], ["c.docx", "html"]]
        (folder / "t.md").write_text("# Hello\n\ntext", encoding="utf-8")
        (folder / "d.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        (folder / "j.json").write_text('[{"a": 1}]', encoding="utf-8")
        with zipfile.ZipFile(folder / "z.zip", "w") as archive:
            archive.writestr("x.txt", "x")
        jobs += [["a.png", t] for t in ["jp2", "tga", "qoi", "dds", "pcx", "ppm", "icns", "sgi"]]
        jobs += [["t.md", t] for t in ("pdf", "html", "txt")] + [["c.docx", "pdf"]]
        jobs += [["d.csv", t] for t in ("xlsx", "json", "html", "md")]
        jobs += [["j.json", "csv"], ["b.xlsx", "json"], ["z.zip", "tgz"], ["z.zip", "tar"]]
        jobs += [["p.pdf", "pdf"], ["p.pdf", "webp"], ["t.pdf", "txt"]]
        if len(sys.argv) > 2:  # with engines: folder of FFmpeg, and an installed LibreOffice
            with wave.open(str(folder / "s.wav"), "wb") as sound:
                sound.setparams((1, 2, 8000, 0, "NONE", ""))
                sound.writeframes(bytes(16000))
            jobs += [["s.wav", t] for t in ("mp3", "flac", "ogg", "wma")]
            jobs += [["c.docx", "odt"], ["c.docx", "doc"], ["b.xlsx", "pdf"], ["b.xlsx", "ods"]]
        result = folder / "result.json"
        spec = {"folder": name, "jobs": jobs, "result": str(result)}
        env = {**os.environ, "FORMA_SMOKE_TEST": json.dumps(spec), "APPDATA": name}
        env["LOCALAPPDATA"] = name
        if len(sys.argv) > 2:
            env["FORMA_FFMPEG_DIR"] = sys.argv[2]
        code = subprocess.run([str(exe)], env=env, timeout=180).returncode
        outcome = json.loads(result.read_text(encoding="utf-8")) if result.exists() else {}
    for job, text in outcome.items():
        print(f"{job:16} {text}")
    failed = code != 0 or len(outcome) != len(jobs) or any(v != "OK" for v in outcome.values())
    print("exit code", code, "FAILED" if failed else "all engines work")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
