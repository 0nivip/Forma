"""Create a process inside an AppContainer via STARTUPINFOEX + SECURITY_CAPABILITIES.

Design points:

* The child is always created CREATE_SUSPENDED. The trusted parent verifies the token
  (AppContainer SID, integrity level, capabilities) and Job Object membership *before*
  the first instruction of the child runs, then resumes it.
* Optionally PROC_THREAD_ATTRIBUTE_JOB_LIST puts the process into the job atomically at
  creation time (no window in which it runs, or could even be resumed, outside the job).
* Handle inheritance is restricted with PROC_THREAD_ATTRIBUTE_HANDLE_LIST to exactly the
  stdout/stderr pipe; no other inheritable handle of the parent leaks into the child.
* The environment block is explicit and minimal; the parent's environment (which may
  hold tokens or paths) is never inherited.
* ``capabilities`` is always empty in this prototype: no internetClient, no
  privateNetworkClientServer, no library/document capabilities.
"""

from __future__ import annotations

import ctypes
import msvcrt
import os
import subprocess
import threading
from ctypes import wintypes as wt
from dataclasses import dataclass, field

from . import winapi as w


@dataclass
class LaunchedProcess:
    pid: int
    tid: int
    process_handle: int
    thread_handle: int | None
    _reader: threading.Thread | None = None
    _chunks: list[bytes] = field(default_factory=list)
    resumed: bool = False

    def resume(self) -> None:
        if self.thread_handle and not self.resumed:
            if w.ResumeThread(self.thread_handle) == 0xFFFFFFFF:
                raise w.WinApiError("ResumeThread", ctypes.get_last_error())
            self.resumed = True

    def wait(self, timeout_s: float | None) -> int | None:
        ms = w.INFINITE if timeout_s is None else int(timeout_s * 1000)
        r = w.WaitForSingleObject(self.process_handle, ms)
        if r == w.WAIT_TIMEOUT:
            return None
        return self.exit_code()

    def exit_code(self) -> int | None:
        code = wt.DWORD()
        w.check_bool(
            "GetExitCodeProcess", w.GetExitCodeProcess(self.process_handle, ctypes.byref(code))
        )
        return None if code.value == w.STILL_ACTIVE else code.value

    def output(self, join_timeout: float = 10.0) -> bytes:
        if self._reader:
            self._reader.join(join_timeout)
        return b"".join(self._chunks)

    def terminate(self, code: int = 1) -> None:
        w.TerminateProcess(self.process_handle, code)

    def close(self) -> None:
        if self.thread_handle:
            w.CloseHandle(self.thread_handle)
            self.thread_handle = None
        if self.process_handle:
            w.CloseHandle(self.process_handle)
            self.process_handle = 0


def environment_block(env: dict[str, str]) -> ctypes.Array:
    # Sorted, case-insensitively, as CreateProcess documents for Unicode blocks.
    items = sorted(env.items(), key=lambda kv: kv[0].upper())
    text = "".join(f"{k}={v}\0" for k, v in items) + "\0"
    return ctypes.create_unicode_buffer(text, len(text))


class _GUID(ctypes.Structure):
    _fields_ = [("d1", wt.DWORD), ("d2", wt.WORD), ("d3", wt.WORD), ("d4", ctypes.c_ubyte * 8)]


_FOLDERID_LOCAL_APPDATA = _GUID(
    0xF1B32785, 0x6FBA, 0x4FCF, (ctypes.c_ubyte * 8)(0x9D, 0x55, 0x7B, 0x8E, 0x7F, 0x15, 0x70, 0x91)
)


def local_appdata() -> str:
    """The user's real Local AppData folder from SHGetKnownFolderPath, ignoring the
    (possibly overridden) LOCALAPPDATA environment variable of the parent."""
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.SHGetKnownFolderPath.argtypes = [
        ctypes.POINTER(_GUID),
        wt.DWORD,
        wt.HANDLE,
        ctypes.POINTER(wt.LPWSTR),
    ]
    shell32.SHGetKnownFolderPath.restype = ctypes.c_long
    out = wt.LPWSTR()
    hr = shell32.SHGetKnownFolderPath(
        ctypes.byref(_FOLDERID_LOCAL_APPDATA), 0, None, ctypes.byref(out)
    )
    try:
        w.check_hresult("SHGetKnownFolderPath(LocalAppData)", hr)
        return out.value or ""
    finally:
        w.CoTaskMemFree(out)


def minimal_environment(tmp_dir: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    """Explicit environment for the child.

    Verified behaviour (experiment 1): for an AppContainer child, CreateProcessW fails
    with ERROR_ENVVAR_NOT_FOUND (203) unless LOCALAPPDATA is present, and Windows then
    *rewrites* LOCALAPPDATA, TEMP and TMP to the per-profile folder
    ``%LOCALAPPDATA%\\Packages\\<moniker>\\AC`` (and ``...\\AC\\Temp``). The values given
    here for TEMP/TMP are therefore only effective for non-AppContainer control runs.
    """
    sysroot = os.environ.get("SYSTEMROOT", r"C:\Windows")
    env = {
        # Windows derives the AppContainer's LOCALAPPDATA/TEMP/TMP from this value
        # (<value>\Packages\<moniker>\AC). A wrong parent value (e.g. pytest's conftest
        # override) gives the converter a non-existent TEMP and LibreOffice's PDF store
        # fails with "Io Write Code 16" (ISS-6.5.4-02). Use the real known folder.
        "LOCALAPPDATA": local_appdata(),
        "SystemRoot": sysroot,
        "SystemDrive": sysroot[:2],
        "windir": sysroot,
        "PATH": rf"{sysroot}\System32;{sysroot}",
        "TEMP": tmp_dir,
        "TMP": tmp_dir,
        "PATHEXT": ".COM;.EXE",
    }
    if extra:
        env.update(extra)
    return env


def launch(
    argv: list[str],
    *,
    appcontainer_sid: str | None,
    cwd: str,
    env: dict[str, str],
    job_handle: int | None = None,
    use_job_list: bool = True,
    capture_output: bool = True,
    lpac: bool = False,
    extra_flags: int = 0,
) -> LaunchedProcess:
    """Create *argv* suspended. With ``appcontainer_sid=None`` a normal (control) process.

    The caller must verify identity/membership and then call ``resume()``.
    """
    n_attrs = 1  # handle list (always present, possibly empty -> no inheritance)
    if appcontainer_sid:
        n_attrs += 1
        if lpac:
            n_attrs += 1
    if job_handle and use_job_list:
        n_attrs += 1

    size = w.SIZE_T()
    w.InitializeProcThreadAttributeList(None, n_attrs, 0, ctypes.byref(size))
    attr_buf = (ctypes.c_byte * size.value)()
    w.check_bool(
        "InitializeProcThreadAttributeList",
        w.InitializeProcThreadAttributeList(attr_buf, n_attrs, 0, ctypes.byref(size)),
    )
    keep_alive: list = []
    read_fd = write_fd = None
    try:
        si = w.STARTUPINFOEXW()
        si.StartupInfo.cb = ctypes.sizeof(si)
        si.lpAttributeList = ctypes.addressof(attr_buf)
        inherit = False
        if capture_output:
            read_fd, write_fd = os.pipe()
            hwrite = msvcrt.get_osfhandle(write_fd)
            os.set_handle_inheritable(hwrite, True)
            si.StartupInfo.dwFlags |= w.STARTF_USESTDHANDLES
            si.StartupInfo.hStdInput = None
            si.StartupInfo.hStdOutput = hwrite
            si.StartupInfo.hStdError = hwrite
            handles = (wt.HANDLE * 1)(hwrite)
            keep_alive.append(handles)
            w.check_bool(
                "UpdateProcThreadAttribute(HANDLE_LIST)",
                w.UpdateProcThreadAttribute(
                    attr_buf,
                    0,
                    w.PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                    handles,
                    ctypes.sizeof(handles),
                    None,
                    None,
                ),
            )
            inherit = True
        if appcontainer_sid:
            osid = w.OwnedSid(appcontainer_sid)
            keep_alive.append(osid)
            caps = w.SECURITY_CAPABILITIES()
            caps.AppContainerSid = osid.value
            caps.Capabilities = None
            caps.CapabilityCount = 0
            keep_alive.append(caps)
            w.check_bool(
                "UpdateProcThreadAttribute(SECURITY_CAPABILITIES)",
                w.UpdateProcThreadAttribute(
                    attr_buf,
                    0,
                    w.PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES,
                    ctypes.byref(caps),
                    ctypes.sizeof(caps),
                    None,
                    None,
                ),
            )
            if lpac:
                policy = wt.DWORD(w.PROCESS_CREATION_ALL_APPLICATION_PACKAGES_OPT_OUT)
                keep_alive.append(policy)
                w.check_bool(
                    "UpdateProcThreadAttribute(ALL_APPLICATION_PACKAGES_POLICY)",
                    w.UpdateProcThreadAttribute(
                        attr_buf,
                        0,
                        w.PROC_THREAD_ATTRIBUTE_ALL_APPLICATION_PACKAGES_POLICY,
                        ctypes.byref(policy),
                        ctypes.sizeof(policy),
                        None,
                        None,
                    ),
                )
        if job_handle and use_job_list:
            jobs = (wt.HANDLE * 1)(job_handle)
            keep_alive.append(jobs)
            w.check_bool(
                "UpdateProcThreadAttribute(JOB_LIST)",
                w.UpdateProcThreadAttribute(
                    attr_buf,
                    0,
                    w.PROC_THREAD_ATTRIBUTE_JOB_LIST,
                    jobs,
                    ctypes.sizeof(jobs),
                    None,
                    None,
                ),
            )

        env_block = environment_block(env)
        cmdline = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
        pi = w.PROCESS_INFORMATION()
        flags = (
            w.EXTENDED_STARTUPINFO_PRESENT
            | w.CREATE_SUSPENDED
            | w.CREATE_UNICODE_ENVIRONMENT
            | w.CREATE_NO_WINDOW
            | extra_flags
        )
        ok = w.CreateProcessW(
            argv[0],
            cmdline,
            None,
            None,
            inherit,
            flags,
            env_block,
            cwd,
            ctypes.byref(si),
            ctypes.byref(pi),
        )
        if not ok:
            raise w.WinApiError("CreateProcessW", ctypes.get_last_error())
        proc = LaunchedProcess(
            pid=pi.dwProcessId,
            tid=pi.dwThreadId,
            process_handle=pi.hProcess,
            thread_handle=pi.hThread,
        )
        if capture_output:
            os.close(write_fd)
            write_fd = None
            rfd = read_fd
            read_fd = None

            def _pump() -> None:
                with os.fdopen(rfd, "rb", closefd=True) as f:
                    while True:
                        data = f.read(65536)
                        if not data:
                            break
                        proc._chunks.append(data)

            proc._reader = threading.Thread(target=_pump, daemon=True)
            proc._reader.start()
        return proc
    finally:
        w.DeleteProcThreadAttributeList(attr_buf)
        for item in keep_alive:
            if isinstance(item, w.OwnedSid):
                item.close()
        if write_fd is not None:
            os.close(write_fd)
        if read_fd is not None:
            os.close(read_fd)
