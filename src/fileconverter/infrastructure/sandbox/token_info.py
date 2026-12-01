"""Read the security identity of a process from its token (TokenIsAppContainer, SID, IL, caps).

EXPERIMENTAL research code. Used by the trusted parent to verify the identity of a
(suspended or running) child independently of the API call that created it.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes as wt
from dataclasses import asdict, dataclass, field

from . import winapi as w

INTEGRITY_NAMES = {
    0x0000: "Untrusted",
    0x1000: "Low",
    0x2000: "Medium",
    0x2100: "MediumPlus",
    0x3000: "High",
    0x4000: "System",
}


@dataclass
class TokenIdentity:
    pid: int
    is_appcontainer: bool
    appcontainer_sid: str | None
    appcontainer_number: int | None
    integrity_rid: int
    integrity_name: str
    capabilities: list[str] = field(default_factory=list)
    enabled_privileges: list[str] = field(default_factory=list)
    all_privileges: list[str] = field(default_factory=list)
    user_sid: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _get_info(token, cls: int) -> ctypes.Array:
    size = wt.DWORD()
    w.GetTokenInformation(token, cls, None, 0, ctypes.byref(size))
    if size.value == 0:
        raise w.WinApiError("GetTokenInformation(size)", ctypes.get_last_error())
    buf = (ctypes.c_byte * size.value)()
    w.check_bool(
        "GetTokenInformation",
        w.GetTokenInformation(token, cls, buf, size, ctypes.byref(size)),
    )
    return buf


def _dword(token, cls: int) -> int:
    val = wt.DWORD()
    ret = wt.DWORD()
    w.check_bool(
        "GetTokenInformation",
        w.GetTokenInformation(token, cls, ctypes.byref(val), 4, ctypes.byref(ret)),
    )
    return val.value


def _privileges(token) -> tuple[list[str], list[str]]:
    buf = _get_info(token, w.TokenPrivileges)
    count = ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[0]
    arr_type = w.LUID_AND_ATTRIBUTES * count
    arr = arr_type.from_address(ctypes.addressof(buf) + ctypes.sizeof(wt.DWORD))
    every, enabled = [], []
    for item in arr:
        name = ctypes.create_unicode_buffer(128)
        n = wt.DWORD(128)
        luid = w.LUID(item.Luid.LowPart, item.Luid.HighPart)
        if w.LookupPrivilegeNameW(None, ctypes.byref(luid), name, ctypes.byref(n)):
            every.append(name.value)
            if item.Attributes & w.SE_PRIVILEGE_ENABLED:
                enabled.append(name.value)
    return every, enabled


def _token_groups(token, cls: int) -> list[str]:
    buf = _get_info(token, cls)
    count = ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[0]
    # TOKEN_GROUPS: DWORD GroupCount; SID_AND_ATTRIBUTES Groups[] (aligned to pointer size)
    offset = ctypes.sizeof(ctypes.c_void_p)
    arr = (w.SID_AND_ATTRIBUTES * count).from_address(ctypes.addressof(buf) + offset)
    return [w.sid_to_string(item.Sid) for item in arr]


def read_token_identity(process_handle) -> TokenIdentity:
    """Read the identity from the primary token of *process_handle*.

    Works on a suspended process: the token exists before the first instruction runs.
    """
    token = wt.HANDLE()
    w.check_bool(
        "OpenProcessToken",
        w.OpenProcessToken(process_handle, w.TOKEN_QUERY, ctypes.byref(token)),
    )
    try:
        is_ac = bool(_dword(token, w.TokenIsAppContainer))
        ac_sid = None
        ac_number = None
        caps: list[str] = []
        if is_ac:
            buf = _get_info(token, w.TokenAppContainerSid)
            info = w.TOKEN_APPCONTAINER_INFORMATION.from_buffer(buf)
            ac_sid = w.sid_to_string(info.TokenAppContainer)
            ac_number = _dword(token, w.TokenAppContainerNumber)
            caps = _token_groups(token, w.TokenCapabilities)
        buf = _get_info(token, w.TokenIntegrityLevel)
        label = w.TOKEN_MANDATORY_LABEL.from_buffer(buf)
        il_sid = w.sid_to_string(label.Label.Sid)  # S-1-16-<rid>
        rid = int(il_sid.rsplit("-", 1)[1])
        user_buf = _get_info(token, w.TokenUser)
        user = w.SID_AND_ATTRIBUTES.from_buffer(user_buf)
        user_sid = w.sid_to_string(user.Sid)
        every, enabled = _privileges(token)
        return TokenIdentity(
            pid=w.GetProcessId(process_handle),
            is_appcontainer=is_ac,
            appcontainer_sid=ac_sid,
            appcontainer_number=ac_number,
            integrity_rid=rid,
            integrity_name=INTEGRITY_NAMES.get(rid, hex(rid)),
            capabilities=caps,
            enabled_privileges=enabled,
            all_privileges=every,
            user_sid=user_sid,
        )
    finally:
        w.CloseHandle(token)


def read_pid_identity(pid: int) -> TokenIdentity | None:
    """Identity of *pid*, or None if the process cannot be opened/queried."""
    h = w.OpenProcess(w.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None
    try:
        return read_token_identity(h)
    except OSError:
        return None
    finally:
        w.CloseHandle(h)


def list_processes() -> list[tuple[int, int, str]]:
    """(pid, parent_pid, exe_name) for every process in a Toolhelp snapshot."""
    snap = w.CreateToolhelp32Snapshot(w.TH32CS_SNAPPROCESS, 0)
    if snap == w.INVALID_HANDLE_VALUE or not snap:
        raise w.WinApiError("CreateToolhelp32Snapshot", ctypes.get_last_error())
    out = []
    try:
        entry = w.PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = w.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            out.append((entry.th32ProcessID, entry.th32ParentProcessID, entry.szExeFile))
            ok = w.Process32NextW(snap, ctypes.byref(entry))
    finally:
        w.CloseHandle(snap)
    return out


def processes_with_appcontainer_sid(sid: str) -> list[dict]:
    """Every process on the system (that we can query) whose token carries AppContainer *sid*.

    This is the independent "is this identity still in use?" check used before a
    profile is deleted, and the escape check for Job Object containment.
    """
    found = []
    for pid, ppid, exe in list_processes():
        if pid in (0, 4):
            continue
        ident = read_pid_identity(pid)
        if ident and ident.appcontainer_sid == sid:
            found.append({"pid": pid, "ppid": ppid, "exe": exe})
    return found
