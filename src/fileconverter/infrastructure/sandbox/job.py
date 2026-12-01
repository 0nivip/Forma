"""Job Object wrapper for supervising an untrusted converter process tree.

Completion semantics: a job is finished only when the Job Object reports zero active
processes (JOB_OBJECT_MSG_ACTIVE_PROCESS_ZERO on the completion port, cross-checked with
JobObjectBasicAccountingInformation.ActiveProcesses == 0). The exit of the initial
launcher process is *not* completion.
"""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes as wt
from dataclasses import dataclass, field

from . import winapi as w

MSG_NAMES = {
    w.JOB_OBJECT_MSG_END_OF_JOB_TIME: "END_OF_JOB_TIME",
    w.JOB_OBJECT_MSG_END_OF_PROCESS_TIME: "END_OF_PROCESS_TIME",
    w.JOB_OBJECT_MSG_ACTIVE_PROCESS_LIMIT: "ACTIVE_PROCESS_LIMIT",
    w.JOB_OBJECT_MSG_ACTIVE_PROCESS_ZERO: "ACTIVE_PROCESS_ZERO",
    w.JOB_OBJECT_MSG_NEW_PROCESS: "NEW_PROCESS",
    w.JOB_OBJECT_MSG_EXIT_PROCESS: "EXIT_PROCESS",
    w.JOB_OBJECT_MSG_ABNORMAL_EXIT_PROCESS: "ABNORMAL_EXIT_PROCESS",
    w.JOB_OBJECT_MSG_PROCESS_MEMORY_LIMIT: "PROCESS_MEMORY_LIMIT",
    w.JOB_OBJECT_MSG_JOB_MEMORY_LIMIT: "JOB_MEMORY_LIMIT",
}

DEFAULT_UI_LIMITS = (
    w.JOB_OBJECT_UILIMIT_DESKTOP
    | w.JOB_OBJECT_UILIMIT_DISPLAYSETTINGS
    | w.JOB_OBJECT_UILIMIT_EXITWINDOWS
    | w.JOB_OBJECT_UILIMIT_GLOBALATOMS
    | w.JOB_OBJECT_UILIMIT_HANDLES
    | w.JOB_OBJECT_UILIMIT_READCLIPBOARD
    | w.JOB_OBJECT_UILIMIT_WRITECLIPBOARD
    | w.JOB_OBJECT_UILIMIT_SYSTEMPARAMETERS
)


@dataclass
class JobConfig:
    kill_on_close: bool = True
    active_process_limit: int | None = 16
    job_memory_limit: int | None = 2 * 1024**3
    die_on_unhandled_exception: bool = True
    ui_limits: int = DEFAULT_UI_LIMITS
    # Never set by the supervisor; only exposed so tests can demonstrate the difference.
    breakaway_ok: bool = False
    silent_breakaway_ok: bool = False


@dataclass
class JobEvent:
    t: float
    msg: str
    pid: int | None


@dataclass
class ExternalJobState:
    in_job: bool
    limit_flags: int | None = None
    flags: list[str] = field(default_factory=list)
    active_process_limit: int | None = None
    query_error: int | None = None


FLAG_NAMES = {
    w.JOB_OBJECT_LIMIT_ACTIVE_PROCESS: "ACTIVE_PROCESS",
    w.JOB_OBJECT_LIMIT_PROCESS_MEMORY: "PROCESS_MEMORY",
    w.JOB_OBJECT_LIMIT_JOB_MEMORY: "JOB_MEMORY",
    w.JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION: "DIE_ON_UNHANDLED_EXCEPTION",
    w.JOB_OBJECT_LIMIT_BREAKAWAY_OK: "BREAKAWAY_OK",
    w.JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK: "SILENT_BREAKAWAY_OK",
    w.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE: "KILL_ON_JOB_CLOSE",
}


def describe_flags(value: int) -> list[str]:
    names = [n for bit, n in FLAG_NAMES.items() if value & bit]
    rest = value & ~sum(FLAG_NAMES)
    if rest:
        names.append(f"0x{rest:X}")
    return names


def process_in_job(process_handle, job_handle=None) -> bool:
    res = wt.BOOL()
    w.check_bool("IsProcessInJob", w.IsProcessInJob(process_handle, job_handle, ctypes.byref(res)))
    return bool(res.value)


def external_job_state() -> ExternalJobState:
    """Job state of the *current* process (e.g. the VS Code / terminal job)."""
    in_job = process_in_job(w.GetCurrentProcess(), None)
    if not in_job:
        return ExternalJobState(in_job=False)
    info = w.JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    ok = w.QueryInformationJobObject(
        None, w.JobObjectExtendedLimitInformation, ctypes.byref(info), ctypes.sizeof(info), None
    )
    if not ok:
        return ExternalJobState(in_job=True, query_error=ctypes.get_last_error())
    flags = info.BasicLimitInformation.LimitFlags
    return ExternalJobState(
        in_job=True,
        limit_flags=flags,
        flags=describe_flags(flags),
        active_process_limit=(
            info.BasicLimitInformation.ActiveProcessLimit
            if flags & w.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            else None
        ),
    )


class JobObject:
    def __init__(self, config: JobConfig | None = None) -> None:
        self.config = config or JobConfig()
        self.handle = w.CreateJobObjectW(None, None)  # unnamed: not openable by name
        if not self.handle:
            raise w.WinApiError("CreateJobObjectW", ctypes.get_last_error())
        self.port = None
        self.events: list[JobEvent] = []
        self._zero_seen = False
        try:
            self._configure()
            self._attach_port()
        except Exception:
            self.close()
            raise

    # --- configuration ---
    def _configure(self) -> None:
        c = self.config
        info = w.JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        flags = 0
        if c.kill_on_close:
            flags |= w.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if c.active_process_limit:
            flags |= w.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            info.BasicLimitInformation.ActiveProcessLimit = c.active_process_limit
        if c.job_memory_limit:
            flags |= w.JOB_OBJECT_LIMIT_JOB_MEMORY
            info.JobMemoryLimit = c.job_memory_limit
        if c.die_on_unhandled_exception:
            flags |= w.JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION
        if c.breakaway_ok:
            flags |= w.JOB_OBJECT_LIMIT_BREAKAWAY_OK
        if c.silent_breakaway_ok:
            flags |= w.JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK
        info.BasicLimitInformation.LimitFlags = flags
        w.check_bool(
            "SetInformationJobObject(ExtendedLimit)",
            w.SetInformationJobObject(
                self.handle,
                w.JobObjectExtendedLimitInformation,
                ctypes.byref(info),
                ctypes.sizeof(info),
            ),
        )
        if c.ui_limits:
            ui = w.JOBOBJECT_BASIC_UI_RESTRICTIONS(c.ui_limits)
            w.check_bool(
                "SetInformationJobObject(UI)",
                w.SetInformationJobObject(
                    self.handle, w.JobObjectBasicUIRestrictions, ctypes.byref(ui), ctypes.sizeof(ui)
                ),
            )

    def _attach_port(self) -> None:
        self.port = w.CreateIoCompletionPort(w.INVALID_HANDLE_VALUE, None, 0, 1)
        if not self.port:
            raise w.WinApiError("CreateIoCompletionPort", ctypes.get_last_error())
        assoc = w.JOBOBJECT_ASSOCIATE_COMPLETION_PORT(self.handle, self.port)
        w.check_bool(
            "SetInformationJobObject(CompletionPort)",
            w.SetInformationJobObject(
                self.handle,
                w.JobObjectAssociateCompletionPortInformation,
                ctypes.byref(assoc),
                ctypes.sizeof(assoc),
            ),
        )

    def limit_flags(self) -> int:
        info = w.JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        w.check_bool(
            "QueryInformationJobObject",
            w.QueryInformationJobObject(
                self.handle,
                w.JobObjectExtendedLimitInformation,
                ctypes.byref(info),
                ctypes.sizeof(info),
                None,
            ),
        )
        return info.BasicLimitInformation.LimitFlags

    # --- membership / accounting ---
    def assign(self, process_handle) -> None:
        w.check_bool(
            "AssignProcessToJobObject", w.AssignProcessToJobObject(self.handle, process_handle)
        )

    def contains(self, process_handle) -> bool:
        return process_in_job(process_handle, self.handle)

    def accounting(self) -> dict:
        info = w.JOBOBJECT_BASIC_ACCOUNTING_INFORMATION()
        w.check_bool(
            "QueryInformationJobObject(Accounting)",
            w.QueryInformationJobObject(
                self.handle,
                w.JobObjectBasicAccountingInformation,
                ctypes.byref(info),
                ctypes.sizeof(info),
                None,
            ),
        )
        return {
            "total_processes": info.TotalProcesses,
            "active_processes": info.ActiveProcesses,
            "total_terminated": info.TotalTerminatedProcesses,
        }

    def resource_usage(self) -> dict:
        """Peak memory (JobObjectExtendedLimitInformation), CPU time and I/O of the whole job.

        Values are cumulative over every process that was ever in the job, so they remain
        valid after all processes exited (as long as the job handle is open).
        """
        ext = w.JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        w.check_bool(
            "QueryInformationJobObject(ExtendedLimit)",
            w.QueryInformationJobObject(
                self.handle,
                w.JobObjectExtendedLimitInformation,
                ctypes.byref(ext),
                ctypes.sizeof(ext),
                None,
            ),
        )

        class _BasicAndIo(ctypes.Structure):
            _fields_ = [
                ("Basic", w.JOBOBJECT_BASIC_ACCOUNTING_INFORMATION),
                ("Io", w.IO_COUNTERS),
            ]

        acc = _BasicAndIo()
        w.check_bool(
            "QueryInformationJobObject(BasicAndIoAccounting)",
            w.QueryInformationJobObject(
                self.handle, 8, ctypes.byref(acc), ctypes.sizeof(acc), None
            ),
        )
        return {
            "peak_job_memory_bytes": ext.PeakJobMemoryUsed,
            "peak_process_memory_bytes": ext.PeakProcessMemoryUsed,
            "user_cpu_s": acc.Basic.TotalUserTime / 1e7,
            "kernel_cpu_s": acc.Basic.TotalKernelTime / 1e7,
            "total_processes": acc.Basic.TotalProcesses,
            "io_read_bytes": acc.Io.ReadTransferCount,
            "io_write_bytes": acc.Io.WriteTransferCount,
            "io_other_bytes": acc.Io.OtherTransferCount,
        }

    def pids(self) -> list[int]:
        n = 256
        while True:

            class _List(ctypes.Structure):
                _fields_ = [("Assigned", wt.DWORD), ("InList", wt.DWORD), ("Ids", w.ULONG_PTR * n)]

            lst = _List()
            ok = w.QueryInformationJobObject(
                self.handle,
                w.JobObjectBasicProcessIdList,
                ctypes.byref(lst),
                ctypes.sizeof(lst),
                None,
            )
            if ok:
                return [int(lst.Ids[i]) for i in range(lst.InList)]
            err = ctypes.get_last_error()
            if err == 234 and n < 65536:  # ERROR_MORE_DATA
                n *= 4
                continue
            raise w.WinApiError("QueryInformationJobObject(ProcessIdList)", err)

    # --- events / completion ---
    def drain_events(self, timeout_ms: int = 0) -> list[JobEvent]:
        """Read completion-port messages; returns those read in this call."""
        got = []
        while True:
            msg = wt.DWORD()
            key = w.ULONG_PTR()
            ov = ctypes.c_void_p()
            ok = w.GetQueuedCompletionStatus(
                self.port, ctypes.byref(msg), ctypes.byref(key), ctypes.byref(ov), timeout_ms
            )
            if not ok:
                break
            ev = JobEvent(time.time(), MSG_NAMES.get(msg.value, str(msg.value)), ov.value)
            if msg.value == w.JOB_OBJECT_MSG_ACTIVE_PROCESS_ZERO:
                self._zero_seen = True
            got.append(ev)
            self.events.append(ev)
            timeout_ms = 0
        return got

    def wait_until_empty(self, timeout_s: float) -> bool:
        """True when the job reached zero active processes (port message + accounting)."""
        deadline = time.monotonic() + timeout_s
        while True:
            remaining = deadline - time.monotonic()
            if self._zero_seen and self.accounting()["active_processes"] == 0:
                return True
            if remaining <= 0:
                return self.accounting()["active_processes"] == 0 and self._zero_seen
            self.drain_events(timeout_ms=int(min(remaining, 0.25) * 1000) or 1)

    def terminate(self, exit_code: int = 0xDEAD) -> None:
        w.check_bool("TerminateJobObject", w.TerminateJobObject(self.handle, exit_code))

    def close(self) -> None:
        if self.handle:
            w.CloseHandle(self.handle)
            self.handle = None
        if self.port:
            w.CloseHandle(self.port)
            self.port = None

    def __enter__(self) -> JobObject:
        return self

    def __exit__(self, *exc) -> None:
        self.close()
