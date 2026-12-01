"""Engines: installing FFmpeg, LibreOffice detection, and the sandbox under attack."""

import hashlib
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
import zipfile

import openpyxl
import pytest

from fileconverter.app import build_registry, reload_engines
from fileconverter.conversion import runner
from fileconverter.core.models import ConversionRequest, JobStatus
from fileconverter.infrastructure import engines, libreoffice
from helpers import docx_paragraph, make_docx, temp_files
from test_media import fake_tools

windows_only = pytest.mark.skipif(os.name != "nt", reason="Windows only")


# --- installing -------------------------------------------------------------------


def package(members):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return out.getvalue()


GOOD = {
    "ff-1/bin/ffmpeg.exe": b"program",
    "ff-1/bin/ffprobe.exe": b"probe",
    "ff-1/bin/ffplay.exe": b"not needed",
    "ff-1/bin/av.dll": b"library",
    "ff-1/LICENSE.txt": b"LGPL",
    "ff-1/doc/manual.html": b"not needed",
}


def item(data, **changes):
    values = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest(), **changes}
    return engines.Download("ffmpeg", engines.FFMPEG.version, "https://example.invalid/x", **values)


def install(data, download=None, **kwargs):
    return engines.install(
        download or item(data), opener=lambda request, timeout: io.BytesIO(data), **kwargs
    )


def test_install_unpacks_only_what_is_needed():
    seen = []
    data = package(GOOD)
    folder = install(data, progress=seen.append)
    assert folder == engines.ffmpeg_dir()
    names = {path.name for path in folder.iterdir()}
    assert names == {"ffmpeg.exe", "ffprobe.exe", "av.dll", "LICENSE.txt"}
    assert seen[-1] == 1.0
    assert [path.name for path in folder.parent.iterdir()] == [folder.name]
    install(data)  # again, over the first one
    engines.uninstall_ffmpeg()
    assert not folder.exists()
    engines.uninstall_ffmpeg()


@pytest.mark.parametrize("change", ["byte", "longer", "shorter", "size"])
def test_a_changed_download_is_never_unpacked(change):
    data = package(GOOD)
    wanted = item(data)
    if change == "byte":
        data = data[:50] + bytes([data[50] ^ 1]) + data[51:]
    elif change == "longer":
        data += b"x"
    elif change == "shorter":
        data = data[:-1]
    else:
        wanted = item(data, size=len(data) + 1)
    with pytest.raises(engines.InstallError, match="not the expected one"):
        install(data, wanted)
    assert list(engines.engines_dir().iterdir()) == []


@pytest.mark.parametrize(
    "members", [{"ff/bin/ffmpeg.exe": b"x"}, {**GOOD, "other/bin/av.dll": b"twice"}]
)
def test_unexpected_package_is_refused(members):
    with pytest.raises(engines.InstallError):
        install(package(members))
    assert list(engines.engines_dir().iterdir()) == []


def test_package_names_cannot_leave_the_folder():
    folder = install(package({**GOOD, "../../../bin/evil.dll": b"x", "C:/bin/evil2.dll": b"x"}))
    assert {p.name for p in folder.iterdir()} >= {"evil.dll"}  # flattened into our folder
    assert not (folder.parent.parent / "bin").exists()


def test_unpack_bomb_is_stopped(monkeypatch):
    monkeypatch.setattr(engines, "MAX_UNPACKED", 5)
    with pytest.raises(engines.InstallError):
        install(package(GOOD))


def test_cancel_leaves_nothing():
    with pytest.raises(engines.InstallCancelled):
        install(package(GOOD), cancelled=lambda: True)
    assert list(engines.engines_dir().iterdir()) == []


def test_network_error_is_reported():
    def broken(request, timeout):
        raise OSError("no network")

    with pytest.raises(engines.InstallError, match="failed"):
        engines.install(item(b"x"), opener=broken)


def test_redirect_to_http_is_refused():
    handler = engines._HttpsOnly()
    with pytest.raises(engines.InstallError, match="insecure"):
        handler.redirect_request(None, None, 302, "", {}, "http://example.invalid/x")


def test_pinned_download_is_https_and_has_a_hash():
    assert engines.FFMPEG.url.startswith("https://github.com/")
    assert len(bytes.fromhex(engines.FFMPEG.sha256)) == 32
    assert "lgpl" in engines.FFMPEG.url


def test_engines_can_appear_and_disappear_while_running(tmp_path):
    registry = build_registry(None)
    office = libreoffice.LibreOffice(tmp_path, "26.8.3.1")
    assert "mp3" not in {fmt.id for fmt in registry.targets_for("mp4")}
    reload_engines(registry, fake_tools(), office)
    assert "mp3" in {fmt.id for fmt in registry.targets_for("mp4")}
    assert {"pdf", "docx"} <= {fmt.id for fmt in registry.targets_for("doc")}
    assert registry.unavailable_reason("doc") is None
    reload_engines(registry, None, None)
    assert registry.targets_for("mp4") == [] and registry.targets_for("doc") == []
    assert "Engines" in registry.unavailable_reason("doc")
    assert "pdf" in {fmt.id for fmt in registry.targets_for("docx")}  # Forma's own


def test_other_libreoffice_versions_are_not_used(monkeypatch, tmp_path):
    office = libreoffice.LibreOffice(tmp_path, "25.2.1.1")
    monkeypatch.setattr(libreoffice, "installed_libreoffice", lambda: office)
    assert libreoffice.find_libreoffice() is None


# --- sandbox --------------------------------------------------------------------

PROBE = r"""
import json, os, socket, subprocess, sys
secret, port, out, source, marker = sys.argv[1:6]
result = {}
def attempt(name, action):
    try:
        action(); result[name] = "ALLOWED"
    except Exception as exc:
        result[name] = type(exc).__name__
def write(path):
    with open(path, "w") as f:
        f.write("x")
attempt("read_input", lambda: open(source).read())
attempt("write_output", lambda: write(os.path.join(out, "ok.txt")))
attempt("read_secret", lambda: open(secret).read())
attempt("write_secret", lambda: write(secret))
attempt("write_input", lambda: write(source))
attempt("list_home", lambda: os.listdir(os.path.dirname(secret)))
attempt("list_job", lambda: os.listdir(os.path.dirname(os.path.dirname(source))))
attempt("read_marker", lambda: open(marker).read())
attempt("network", lambda: socket.create_connection(("127.0.0.1", int(port)), 3))
print(json.dumps(result))
"""


def sandbox_python():
    office = libreoffice.installed_libreoffice()
    return office.python if office else None


needs_office = pytest.mark.skipif(
    os.name != "nt" or libreoffice.find_libreoffice() is None, reason="LibreOffice not installed"
)


@needs_office
def test_sandbox_denies_files_and_network_but_allows_its_own(tmp_path):
    from fileconverter.infrastructure.sandbox import run as sandbox

    secret = tmp_path / "private" / "secret.txt"
    secret.parent.mkdir()
    secret.write_text("private")
    source = tmp_path / "input.txt"
    source.write_text("content")
    collected = []
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = str(server.getsockname()[1])

        def argv(paths):
            marker = paths.source.parents[2] / sandbox.MARKER
            assert marker.is_file()
            head = [str(sandbox_python()), "-I", "-c", PROBE, str(secret), port]
            return [*head, str(paths.out), str(paths.source), str(marker)]

        # Control: without the sandbox the same program may do all of it.
        control_out = tmp_path / "control"
        control_out.mkdir()
        copy = tmp_path / "copy" / "in" / "x.txt"
        copy.parent.mkdir(parents=True)
        copy.write_text("x")
        control = subprocess.run(
            [str(sandbox_python()), "-I", "-c", PROBE, str(secret), port]
            + [str(control_out), str(copy), str(copy)],
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
        )
        assert set(json.loads(control.stdout).values()) == {"ALLOWED"}
        secret.write_text("private")
        result = sandbox.run(
            tmp_path / "sb",
            source,
            "input.txt",
            argv,
            lambda out: collected.extend(path.name for path in out.iterdir()),
            timeout_s=60,
        )
    outcome = json.loads(result.output.strip().splitlines()[-1])
    assert result.exit_code == 0 and collected == ["ok.txt"]
    allowed = {name for name, value in outcome.items() if value == "ALLOWED"}
    assert allowed == {"read_input", "write_output"}, outcome
    assert secret.read_text() == "private" and source.read_text() == "content"
    assert [p for p in (tmp_path / "sb").rglob("*") if p.is_file()] == []


def run_code(tmp_path, code, **kwargs):
    from fileconverter.infrastructure.sandbox import run as sandbox

    source = tmp_path / "input.txt"
    source.write_text("x")
    command = [str(sandbox_python()), "-I", "-c", code]
    result = sandbox.run(
        tmp_path / "sb", source, "input.txt", lambda p: command, lambda out: None, **kwargs
    )
    assert [p for p in (tmp_path / "sb").rglob("*") if p.is_file()] == []
    return result


@needs_office
def test_sandbox_timeout_and_cancel_also_end_child_processes(tmp_path):
    # LibreOffice's python.exe is a launcher: the endless loop runs in its child process.
    # run() itself fails if the job is not empty afterwards.
    code = "while True: pass"
    start = time.monotonic()
    assert run_code(tmp_path, code, timeout_s=3).timed_out
    stop = threading.Event()
    threading.Timer(1, stop.set).start()
    assert run_code(tmp_path, code, timeout_s=60, should_stop=stop.is_set).cancelled
    assert time.monotonic() - start < 40


@needs_office
def test_sandbox_memory_is_limited(tmp_path):
    result = run_code(tmp_path, "x = bytearray(3 * 1024**3); print('got', 'it')", timeout_s=60)
    assert "got it" not in result.output and result.exit_code != 0


@needs_office
def test_failed_start_cleans_up(tmp_path):
    from fileconverter.infrastructure.sandbox import run as sandbox

    source = tmp_path / "input.txt"
    source.write_text("x")
    with pytest.raises(OSError):
        sandbox.run(
            tmp_path / "sb",
            source,
            "input.txt",
            lambda p: [str(tmp_path / "missing.exe")],
            lambda out: None,
            timeout_s=5,
        )
    assert [p for p in (tmp_path / "sb").rglob("*") if p.is_file()] == []


@windows_only
def test_recovery_only_removes_its_own_folders_of_ended_programs(tmp_path):
    from fileconverter.infrastructure.sandbox import run as sandbox

    ended = subprocess.Popen([sys.executable, "-c", "pass"])
    ended.wait()
    sid = "S-1-15-2-1-2-3-4-5-6-7"
    for name, marker in (
        ("job-ended", {"pid": ended.pid, "sid": sid}),
        ("job-running", {"pid": os.getpid(), "sid": sid}),
        ("job-foreign", None),
        ("other", {"pid": ended.pid, "sid": sid}),
    ):
        (tmp_path / name).mkdir()
        (tmp_path / name / "file").write_text("x")
        if marker:
            (tmp_path / name / sandbox.MARKER).write_text(json.dumps(marker))
    sandbox.recover(tmp_path)
    left = {path.name for path in tmp_path.iterdir()}
    assert left == {"job-running", "job-foreign", "other", "ledger"}


# --- LibreOffice ------------------------------------------------------------------


@pytest.fixture
def office_registry():
    return build_registry(None, libreoffice.find_libreoffice())


def convert(registry, source, target, cancel=None):
    request = ConversionRequest(source, target, source.parent)
    return runner.run_job(request, registry, cancel)


@needs_office
def test_office_documents(office_registry, tmp_path):
    source = make_docx(tmp_path / "отчёт.docx", docx_paragraph("Привет Größe"))
    before = source.read_bytes()
    pdf = convert(office_registry, source, "pdf")
    assert pdf.status is JobStatus.SUCCEEDED, pdf.error
    text = convert(office_registry, pdf.output_paths[0], "txt")
    assert "Привет Größe" in text.output_paths[0].read_text("utf-8")
    doc = convert(office_registry, source, "doc")
    assert office_registry.detect_format(doc.output_paths[0]).id == "doc"
    assert source.read_bytes() == before
    book = openpyxl.Workbook()
    book.active["A1"] = "x"
    book.save(tmp_path / "b.xlsx")
    for target in ("pdf", "ods"):  # spreadsheets used to deadlock
        result = convert(office_registry, tmp_path / "b.xlsx", target)
        assert result.status is JobStatus.SUCCEEDED, result.error
    assert not temp_files(tmp_path)


@needs_office
@pytest.mark.parametrize("name", ["a.doc", "b.docx", "c.rtf"])
def test_damaged_office_file_never_leaves_a_result(office_registry, tmp_path, name):
    path = tmp_path / name
    if name.endswith("docx"):
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", "<broken")
    elif name.endswith("doc"):
        path.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\xff" * 3000)
    else:
        path.write_bytes(b"{\\rtf1 {{{{\\bin9999999 " + b"\x00" * 100)
    result = convert(office_registry, path, "pdf")
    if result.status is JobStatus.FAILED:
        assert [p.name for p in tmp_path.iterdir()] == [name]
        assert "unexpected" not in str(result.error).lower()


@needs_office
def test_office_conversion_can_be_cancelled(office_registry, tmp_path):
    source = make_docx(tmp_path / "a.docx", docx_paragraph("x"))
    cancel = threading.Event()
    threading.Timer(1.0, cancel.set).start()
    result = convert(office_registry, source, "pdf", cancel)
    assert result.status is JobStatus.CANCELLED
    assert [p.name for p in tmp_path.iterdir()] == ["a.docx"]


@needs_office
def test_two_office_conversions_at_once(office_registry, tmp_path):
    results = []

    def work(name):
        source = make_docx(tmp_path / f"{name}.docx", docx_paragraph(name))
        results.append(convert(office_registry, source, "pdf").status)

    threads = [threading.Thread(target=work, args=(name,)) for name in ("a", "b", "c")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(170)
    assert results == [JobStatus.SUCCEEDED] * 3


@needs_office
def test_without_sandbox_nothing_is_opened(office_registry, tmp_path, monkeypatch):
    from fileconverter.infrastructure.sandbox import run as sandbox

    def refuse(*args, **kwargs):
        raise sandbox.SandboxError("no")

    monkeypatch.setattr(sandbox, "run", refuse)
    source = make_docx(tmp_path / "a.docx", docx_paragraph("x"))
    result = convert(office_registry, source, "pdf")
    assert result.status is JobStatus.FAILED and "not opened" in str(result.error)
