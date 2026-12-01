"""Source text run by LibreOffice's own python.exe inside the sandbox (via -c).

Arguments: program folder, source URL, output URL, profile URL, supported version prefix,
output format, expected document type. One JSON line is printed. Every LibreOfficeKit
struct is checked before use and the version is checked before a document is loaded.
"""

SOURCE = r'''
import ctypes
import json
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request

EXIT_OK, EXIT_INIT, EXIT_LOAD, EXIT_SAVE = 0, 2, 3, 4
EXIT_VERSION, EXIT_ABI, EXIT_DOCTYPE, EXIT_INTERNAL = 5, 6, 7, 9
PTR = ctypes.sizeof(ctypes.c_void_p)
VP = ctypes.POINTER(ctypes.c_void_p)
DESTROY = ctypes.CFUNCTYPE(None, ctypes.c_void_p)
MAX_STRUCT = 4096  # plausibility bound for nSize (current structs are a few hundred bytes)
MAX_STR = 1 << 20

# Slot indices of the public LibreOfficeKit.h structs (append-only ABI).
KIT = {
    "destroy": 1,
    "documentLoad": 2,
    "getError": 3,
    "documentLoadWithOptions": 4,
    "freeError": 5,
    "registerCallback": 6,
    "getFilterTypes": 7,
    "setOptionalFeatures": 8,
    "setDocumentPassword": 9,
    "getVersionInfo": 10,
}
DOC = {"destroy": 1, "saveAs": 2, "getDocumentType": 3}

report = {"driver": "lok_driver/3", "stage": "start", "ptr_size": PTR}

_URL = re.compile(r"(?:file|vnd\.sun\.star\.[a-z.]+):/{0,3}[^\s<>\"']*", re.IGNORECASE)
_PATH = re.compile(r"(?:[A-Za-z]:|\\\\\?\\)[\\/][^\s<>\"']*")


def redact(text):
    return _PATH.sub("<path>", _URL.sub("<url>", text)) if text else text


_k32 = ctypes.WinDLL("kernel32")
_k32.GetCurrentProcess.restype = ctypes.c_void_p
_k32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]


def emit(code, **kw):
    """Print the single JSON result line and end the process immediately.

    TerminateProcess(self) instead of os._exit: os._exit -> ExitProcess runs
    DLL_PROCESS_DETACH for every LibreOffice DLL, which hung once after document destroy
    (corpus v2_run1, c5_long_run: result printed, process alive until the job timeout).
    """
    report.update(kw)
    report["exit"] = code
    sys.stdout.write(json.dumps(report) + "\n")
    sys.stdout.flush()
    _k32.TerminateProcess(_k32.GetCurrentProcess(), code)
    os._exit(code)  # not reached


try:
    prog, src_url, out_url, profile_url, expected, out_format, wanted_type = sys.argv[1:8]
    ucrt = ctypes.CDLL("ucrtbase")
    ucrt.strnlen.restype = ctypes.c_size_t
    ucrt.strnlen.argtypes = [ctypes.c_void_p, ctypes.c_size_t]

    def read_cstr(ptr):
        if not ptr:
            return None
        n = ucrt.strnlen(ptr, MAX_STR)
        return ctypes.string_at(ptr, n).decode("utf-8", "replace") + ("…" if n == MAX_STR else "")

    def class_of(instance, what):
        if not instance:
            emit(EXIT_ABI, stage=what, error=f"{what}: NULL instance")
        cls = ctypes.cast(instance, VP)[0]
        if not cls:
            emit(EXIT_ABI, stage=what, error=f"{what}: NULL class pointer")
        nsize = ctypes.cast(cls, ctypes.POINTER(ctypes.c_size_t))[0]
        if nsize < 2 * PTR or nsize > MAX_STRUCT or nsize % PTR:
            emit(EXIT_ABI, stage=what, error=f"{what}: implausible nSize {nsize}")
        return cls, nsize

    def fn(cls, nsize, index, name, proto):
        if nsize < (index + 1) * PTR:
            emit(EXIT_ABI, stage=name, error=f"{name} absent: nSize={nsize}")
        fp = ctypes.cast(cls, VP)[index]
        if not fp:
            emit(EXIT_ABI, stage=name, error=f"{name}: NULL function pointer")
        return proto(fp)

    os.add_dll_directory(prog)
    report["stage"] = "init"
    dll = ctypes.CDLL(os.path.join(prog, "mergedlo.dll"), winmode=0x8)
    hook = dll.libreofficekit_hook_2
    hook.restype = ctypes.c_void_p
    hook.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
    kit = hook(prog.encode("utf-8"), profile_url.encode("utf-8"))
    if not kit:
        emit(EXIT_INIT, error="libreofficekit_hook_2 returned NULL")
    kcls, knsize = class_of(kit, "office")
    report["office_nSize"] = knsize
    c_str_fn = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)
    get_error = fn(kcls, knsize, KIT["getError"], "getError", c_str_fn)
    free_error = fn(
        kcls, knsize, KIT["freeError"], "freeError", ctypes.CFUNCTYPE(None, ctypes.c_void_p)
    )
    get_version = fn(kcls, knsize, KIT["getVersionInfo"], "getVersionInfo", c_str_fn)

    def take(ptr):
        """Read a LOK-owned string and release it with LibreOffice's freeError."""
        if not ptr:
            return None
        try:
            return read_cstr(ptr)
        finally:
            free_error(ptr)

    def last_error():
        return redact(take(get_error(kit)) or "")

    # --- version gate: before any document is touched ---
    report["stage"] = "version"
    raw = take(get_version(kit))
    try:
        info = json.loads(raw) if raw else {}
    except ValueError:
        emit(EXIT_VERSION, error="getVersionInfo is not JSON", raw=redact(raw)[:200])
    version = f"{info.get('ProductVersion', '')}{info.get('ProductExtension', '')}"
    report["version"] = {
        "product": info.get("ProductName"),
        "version": version,
        "build_id": info.get("BuildId"),
    }
    if not expected or not version.startswith(expected):
        emit(
            EXIT_VERSION,
            error=f"unsupported LibreOffice version {version!r}",
            expected=expected,
        )

    def work():
        # --- load ---
        report["stage"] = "load"
        document_load = fn(
            kcls,
            knsize,
            KIT["documentLoad"],
            "documentLoad",
            ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p),
        )
        doc = document_load(kit, src_url.encode("utf-8"))
        if not doc:
            emit(EXIT_LOAD, error=last_error() or "documentLoad returned NULL")
        dcls, dnsize = class_of(doc, "document")
        report["document_nSize"] = dnsize
        get_type = fn(
            dcls,
            dnsize,
            DOC["getDocumentType"],
            "getDocumentType",
            ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p),
        )
        doc_type = get_type(doc)
        report["document_type"] = doc_type
        if doc_type != int(wanted_type):
            emit(EXIT_DOCTYPE, error=f"document type {doc_type} is not {wanted_type}")

        # --- export ---
        report["stage"] = "save"
        save_as = fn(
            dcls,
            dnsize,
            DOC["saveAs"],
            "saveAs",
            ctypes.CFUNCTYPE(
                ctypes.c_int, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p
            ),
        )
        rc = save_as(doc, out_url.encode("utf-8"), out_format.encode("ascii"), None)
        if not rc:
            emit(EXIT_SAVE, error=last_error() or "saveAs returned 0")
        out_path = urllib.request.url2pathname(urllib.parse.urlparse(out_url).path)
        out_size = os.path.getsize(out_path) if os.path.exists(out_path) else -1
        if out_size <= 0:
            emit(EXIT_SAVE, error="saveAs reported success but the output is missing or empty")
        report["output_size"] = out_size

        # --- document teardown under a watchdog (office teardown deliberately skipped) ---
        report["stage"] = "destroy"
        doc_destroy = fn(
            dcls, dnsize, DOC["destroy"], "document.destroy", DESTROY
        )
        done = threading.Event()

        def watchdog():
            if not done.wait(15):
                emit(EXIT_OK, document_destroy="timeout_15s")

        threading.Thread(target=watchdog, daemon=True).start()
        t0 = time.monotonic()
        doc_destroy(doc)
        done.set()
        emit(EXIT_OK, stage="done", document_destroy=f"ok_{time.monotonic() - t0:.2f}s")
    # LibreOffice creates windows on its own main thread. A document loaded from this thread
    # deadlocks there for spreadsheets and presentations (both threads wait for each other),
    # so the work is done on that thread, in a message hook of this process.
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    LR = ctypes.c_ssize_t
    HOOK = ctypes.WINFUNCTYPE(LR, ctypes.c_int, ctypes.c_size_t, LR)
    u32.SetWindowsHookExW.restype = ctypes.c_void_p
    u32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOK, ctypes.c_void_p, ctypes.c_uint]
    u32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
    u32.CallNextHookEx.restype = LR
    u32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t, LR]
    u32.FindWindowExW.restype = ctypes.c_void_p
    u32.FindWindowExW.argtypes = [ctypes.c_void_p] * 2 + [ctypes.c_wchar_p] * 2
    u32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    u32.PostThreadMessageW.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_size_t, LR]
    def vcl_thread():
        for parent in (None, ctypes.c_void_p(-3)):
            hwnd = None
            while True:
                hwnd = u32.FindWindowExW(parent, hwnd, "SALCOMWND", None)
                if not hwnd:
                    break
                pid = ctypes.c_uint()
                tid = u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value == os.getpid():
                    return tid
        return 0
    deadline = time.monotonic() + 20
    tid = 0
    while not tid and time.monotonic() < deadline:
        tid = vcl_thread()
        time.sleep(0.02)
    if not tid:
        emit(EXIT_INIT, error="LibreOffice's main thread was not found")
    started = []
    def on_message(code, wparam, lparam):
        if code >= 0 and not started:
            started.append(1)
            try:
                work()
            except BaseException as exc:
                emit(EXIT_INTERNAL, error=f"{type(exc).__name__}: {redact(str(exc))[:300]}")
        return u32.CallNextHookEx(None, code, wparam, lparam)
    hook_proc = HOOK(on_message)
    if not u32.SetWindowsHookExW(3, hook_proc, None, tid):
        emit(EXIT_INIT, error="SetWindowsHookEx failed")
    while not started:
        u32.PostThreadMessageW(tid, 0, 0, 0)
        time.sleep(0.05)
    threading.Event().wait()
except SystemExit:
    raise
except BaseException as exc:  # never leak a traceback with paths
    emit(EXIT_INTERNAL, error=f"{type(exc).__name__}: {redact(str(exc))[:300]}")
'''
