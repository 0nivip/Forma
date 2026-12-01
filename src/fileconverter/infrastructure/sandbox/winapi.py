"""Minimal ctypes bindings for the documented Windows APIs used by the sandbox.

Only documented, public Win32 APIs are bound here (kernel32, advapi32, userenv).
Every function sets ``use_last_error`` so that callers can report the exact Windows
error code of a failure instead of a generic exception.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes as wt

if sys.platform != "win32":  # pragma: no cover - research code is Windows-only
    raise ImportError("the sandbox requires Windows")

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
userenv = ctypes.WinDLL("userenv", use_last_error=True)
ole32 = ctypes.WinDLL("ole32", use_last_error=True)

PSID = ctypes.c_void_p
HRESULT = ctypes.c_long
SIZE_T = ctypes.c_size_t
ULONG_PTR = ctypes.c_size_t
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

# --- error helpers -------------------------------------------------------------------


class WinApiError(OSError):
    """A Win32 call failed. ``winerror`` holds the exact Windows error code."""

    def __init__(self, func: str, winerror: int, hresult: int | None = None) -> None:
        self.func = func
        self.hresult = hresult
        msg = ctypes.FormatError(winerror).strip() if winerror else "unknown error"
        text = f"{func} failed: winerror={winerror} ({msg})"
        if hresult is not None:
            text += f" hresult=0x{hresult & 0xFFFFFFFF:08X}"
        super().__init__(None, text, None, winerror)
        self.winerror = winerror  # OSError sets it only on Windows-mapped errors

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return self.args[1] if len(self.args) > 1 else super().__str__()


def check_bool(func_name: str, result: int) -> int:
    if not result:
        raise WinApiError(func_name, ctypes.get_last_error())
    return result


def check_hresult(func_name: str, hr: int) -> None:
    if hr < 0:
        # HRESULT_FROM_WIN32: 0x8007xxxx -> xxxx is the Win32 code.
        raise WinApiError(func_name, hresult_win32_code(hr) or 0, hresult=hr)


def hresult_win32_code(hr: int) -> int | None:
    if hr < 0 and ((hr & 0xFFFFFFFF) >> 16) == 0x8007:
        return hr & 0xFFFF
    return None


# --- structures ----------------------------------------------------------------------


class SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Sid", PSID), ("Attributes", wt.DWORD)]


class SECURITY_CAPABILITIES(ctypes.Structure):
    _fields_ = [
        ("AppContainerSid", PSID),
        ("Capabilities", ctypes.POINTER(SID_AND_ATTRIBUTES)),
        ("CapabilityCount", wt.DWORD),
        ("Reserved", wt.DWORD),
    ]


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wt.DWORD),
        ("lpReserved", wt.LPWSTR),
        ("lpDesktop", wt.LPWSTR),
        ("lpTitle", wt.LPWSTR),
        ("dwX", wt.DWORD),
        ("dwY", wt.DWORD),
        ("dwXSize", wt.DWORD),
        ("dwYSize", wt.DWORD),
        ("dwXCountChars", wt.DWORD),
        ("dwYCountChars", wt.DWORD),
        ("dwFillAttribute", wt.DWORD),
        ("dwFlags", wt.DWORD),
        ("wShowWindow", wt.WORD),
        ("cbReserved2", wt.WORD),
        ("lpReserved2", ctypes.c_void_p),
        ("hStdInput", wt.HANDLE),
        ("hStdOutput", wt.HANDLE),
        ("hStdError", wt.HANDLE),
    ]


class STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [("StartupInfo", STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wt.HANDLE),
        ("hThread", wt.HANDLE),
        ("dwProcessId", wt.DWORD),
        ("dwThreadId", wt.DWORD),
    ]


class TOKEN_MANDATORY_LABEL(ctypes.Structure):
    _fields_ = [("Label", SID_AND_ATTRIBUTES)]


class TOKEN_APPCONTAINER_INFORMATION(ctypes.Structure):
    _fields_ = [("TokenAppContainer", PSID)]


class LUID(ctypes.Structure):
    _fields_ = [("LowPart", wt.DWORD), ("HighPart", wt.LONG)]


class LUID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Luid", LUID), ("Attributes", wt.DWORD)]


class TRUSTEE_W(ctypes.Structure):
    _fields_ = [
        ("pMultipleTrustee", ctypes.c_void_p),
        ("MultipleTrusteeOperation", ctypes.c_int),
        ("TrusteeForm", ctypes.c_int),
        ("TrusteeType", ctypes.c_int),
        ("ptstrName", ctypes.c_void_p),  # PSID when TrusteeForm == TRUSTEE_IS_SID
    ]


class EXPLICIT_ACCESS_W(ctypes.Structure):
    _fields_ = [
        ("grfAccessPermissions", wt.DWORD),
        ("grfAccessMode", ctypes.c_int),
        ("grfInheritance", wt.DWORD),
        ("Trustee", TRUSTEE_W),
    ]


class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wt.DWORD),
        ("MinimumWorkingSetSize", SIZE_T),
        ("MaximumWorkingSetSize", SIZE_T),
        ("ActiveProcessLimit", wt.DWORD),
        ("Affinity", ULONG_PTR),
        ("PriorityClass", wt.DWORD),
        ("SchedulingClass", wt.DWORD),
    ]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        (name, ctypes.c_uint64)
        for name in (
            "ReadOperationCount",
            "WriteOperationCount",
            "OtherOperationCount",
            "ReadTransferCount",
            "WriteTransferCount",
            "OtherTransferCount",
        )
    ]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", IO_COUNTERS),
        ("ProcessMemoryLimit", SIZE_T),
        ("JobMemoryLimit", SIZE_T),
        ("PeakProcessMemoryUsed", SIZE_T),
        ("PeakJobMemoryUsed", SIZE_T),
    ]


class JOBOBJECT_BASIC_ACCOUNTING_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("TotalUserTime", ctypes.c_int64),
        ("TotalKernelTime", ctypes.c_int64),
        ("ThisPeriodTotalUserTime", ctypes.c_int64),
        ("ThisPeriodTotalKernelTime", ctypes.c_int64),
        ("TotalPageFaultCount", wt.DWORD),
        ("TotalProcesses", wt.DWORD),
        ("ActiveProcesses", wt.DWORD),
        ("TotalTerminatedProcesses", wt.DWORD),
    ]


class JOBOBJECT_BASIC_UI_RESTRICTIONS(ctypes.Structure):
    _fields_ = [("UIRestrictionsClass", wt.DWORD)]


class JOBOBJECT_ASSOCIATE_COMPLETION_PORT(ctypes.Structure):
    _fields_ = [("CompletionKey", ctypes.c_void_p), ("CompletionPort", wt.HANDLE)]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ULONG_PTR),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", wt.LONG),
        ("dwFlags", wt.DWORD),
        ("szExeFile", wt.WCHAR * 260),
    ]


# --- constants -----------------------------------------------------------------------

# process creation
CREATE_SUSPENDED = 0x00000004
CREATE_UNICODE_ENVIRONMENT = 0x00000400
CREATE_NO_WINDOW = 0x08000000
CREATE_BREAKAWAY_FROM_JOB = 0x01000000
EXTENDED_STARTUPINFO_PRESENT = 0x00080000
STARTF_USESTDHANDLES = 0x00000100

PROC_THREAD_ATTRIBUTE_HANDLE_LIST = 0x00020002
PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES = 0x00020009
PROC_THREAD_ATTRIBUTE_JOB_LIST = 0x0002000D
PROC_THREAD_ATTRIBUTE_ALL_APPLICATION_PACKAGES_POLICY = 0x0002000F
PROCESS_CREATION_ALL_APPLICATION_PACKAGES_OPT_OUT = 0x01

# access rights
SYNCHRONIZE = 0x00100000
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 0x102
INFINITE = 0xFFFFFFFF
STILL_ACTIVE = 259

# token information classes
TokenUser = 1
TokenPrivileges = 3
TokenIntegrityLevel = 25
TokenIsAppContainer = 29
TokenCapabilities = 30
TokenAppContainerSid = 31
TokenAppContainerNumber = 32
SE_PRIVILEGE_ENABLED = 0x00000002

# ACL
SE_FILE_OBJECT = 1
DACL_SECURITY_INFORMATION = 0x00000004
LABEL_SECURITY_INFORMATION = 0x00000010
GRANT_ACCESS = 1
SET_ACCESS = 2
REVOKE_ACCESS = 4
NO_INHERITANCE = 0
SUB_CONTAINERS_AND_OBJECTS_INHERIT = 0x3
TRUSTEE_IS_SID = 0
TRUSTEE_IS_UNKNOWN = 0
SDDL_REVISION_1 = 1

FILE_GENERIC_READ = 0x00120089
FILE_GENERIC_WRITE = 0x00120116
FILE_GENERIC_EXECUTE = 0x001200A0
DELETE = 0x00010000

# jobs
JobObjectBasicAccountingInformation = 1
JobObjectBasicProcessIdList = 3
JobObjectBasicUIRestrictions = 4
JobObjectAssociateCompletionPortInformation = 7
JobObjectExtendedLimitInformation = 9

JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
JOB_OBJECT_LIMIT_JOB_MEMORY = 0x00000200
JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x00000400
JOB_OBJECT_LIMIT_BREAKAWAY_OK = 0x00000800
JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK = 0x00001000
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000

JOB_OBJECT_UILIMIT_HANDLES = 0x0001
JOB_OBJECT_UILIMIT_READCLIPBOARD = 0x0002
JOB_OBJECT_UILIMIT_WRITECLIPBOARD = 0x0004
JOB_OBJECT_UILIMIT_SYSTEMPARAMETERS = 0x0008
JOB_OBJECT_UILIMIT_DISPLAYSETTINGS = 0x0010
JOB_OBJECT_UILIMIT_GLOBALATOMS = 0x0020
JOB_OBJECT_UILIMIT_DESKTOP = 0x0040
JOB_OBJECT_UILIMIT_EXITWINDOWS = 0x0080

JOB_OBJECT_MSG_END_OF_JOB_TIME = 1
JOB_OBJECT_MSG_END_OF_PROCESS_TIME = 2
JOB_OBJECT_MSG_ACTIVE_PROCESS_LIMIT = 3
JOB_OBJECT_MSG_ACTIVE_PROCESS_ZERO = 4
JOB_OBJECT_MSG_NEW_PROCESS = 6
JOB_OBJECT_MSG_EXIT_PROCESS = 7
JOB_OBJECT_MSG_ABNORMAL_EXIT_PROCESS = 8
JOB_OBJECT_MSG_PROCESS_MEMORY_LIMIT = 9
JOB_OBJECT_MSG_JOB_MEMORY_LIMIT = 10

TH32CS_SNAPPROCESS = 0x00000002

# --- prototypes ----------------------------------------------------------------------


def _proto(dll, name, restype, *argtypes):
    fn = getattr(dll, name)
    fn.restype = restype
    fn.argtypes = list(argtypes)
    return fn


LPPSID = ctypes.POINTER(PSID)

CreateAppContainerProfile = _proto(
    userenv,
    "CreateAppContainerProfile",
    HRESULT,
    wt.LPCWSTR,
    wt.LPCWSTR,
    wt.LPCWSTR,
    ctypes.POINTER(SID_AND_ATTRIBUTES),
    wt.DWORD,
    LPPSID,
)
DeleteAppContainerProfile = _proto(userenv, "DeleteAppContainerProfile", HRESULT, wt.LPCWSTR)
DeriveAppContainerSidFromAppContainerName = _proto(
    userenv, "DeriveAppContainerSidFromAppContainerName", HRESULT, wt.LPCWSTR, LPPSID
)
GetAppContainerFolderPath = _proto(
    userenv, "GetAppContainerFolderPath", HRESULT, wt.LPCWSTR, ctypes.POINTER(wt.LPWSTR)
)
CoTaskMemFree = _proto(ole32, "CoTaskMemFree", None, ctypes.c_void_p)

FreeSid = _proto(advapi32, "FreeSid", ctypes.c_void_p, PSID)
ConvertSidToStringSidW = _proto(
    advapi32, "ConvertSidToStringSidW", wt.BOOL, PSID, ctypes.POINTER(wt.LPWSTR)
)
ConvertStringSidToSidW = _proto(advapi32, "ConvertStringSidToSidW", wt.BOOL, wt.LPCWSTR, LPPSID)
GetLengthSid = _proto(advapi32, "GetLengthSid", wt.DWORD, PSID)
EqualSid = _proto(advapi32, "EqualSid", wt.BOOL, PSID, PSID)
OpenProcessToken = _proto(
    advapi32, "OpenProcessToken", wt.BOOL, wt.HANDLE, wt.DWORD, ctypes.POINTER(wt.HANDLE)
)
GetTokenInformation = _proto(
    advapi32,
    "GetTokenInformation",
    wt.BOOL,
    wt.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wt.DWORD,
    ctypes.POINTER(wt.DWORD),
)
LookupPrivilegeNameW = _proto(
    advapi32,
    "LookupPrivilegeNameW",
    wt.BOOL,
    wt.LPCWSTR,
    ctypes.POINTER(LUID),
    wt.LPWSTR,
    ctypes.POINTER(wt.DWORD),
)
GetNamedSecurityInfoW = _proto(
    advapi32,
    "GetNamedSecurityInfoW",
    wt.DWORD,
    wt.LPCWSTR,
    ctypes.c_int,
    wt.DWORD,
    ctypes.POINTER(PSID),
    ctypes.POINTER(PSID),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(ctypes.c_void_p),
)
SetNamedSecurityInfoW = _proto(
    advapi32,
    "SetNamedSecurityInfoW",
    wt.DWORD,
    wt.LPWSTR,
    ctypes.c_int,
    wt.DWORD,
    PSID,
    PSID,
    ctypes.c_void_p,
    ctypes.c_void_p,
)
SetEntriesInAclW = _proto(
    advapi32,
    "SetEntriesInAclW",
    wt.DWORD,
    wt.ULONG,
    ctypes.POINTER(EXPLICIT_ACCESS_W),
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_void_p),
)
ConvertSecurityDescriptorToStringSecurityDescriptorW = _proto(
    advapi32,
    "ConvertSecurityDescriptorToStringSecurityDescriptorW",
    wt.BOOL,
    ctypes.c_void_p,
    wt.DWORD,
    wt.DWORD,
    ctypes.POINTER(wt.LPWSTR),
    ctypes.POINTER(wt.ULONG),
)
LocalFree = _proto(kernel32, "LocalFree", ctypes.c_void_p, ctypes.c_void_p)

InitializeProcThreadAttributeList = _proto(
    kernel32,
    "InitializeProcThreadAttributeList",
    wt.BOOL,
    ctypes.c_void_p,
    wt.DWORD,
    wt.DWORD,
    ctypes.POINTER(SIZE_T),
)
UpdateProcThreadAttribute = _proto(
    kernel32,
    "UpdateProcThreadAttribute",
    wt.BOOL,
    ctypes.c_void_p,
    wt.DWORD,
    ULONG_PTR,
    ctypes.c_void_p,
    SIZE_T,
    ctypes.c_void_p,
    ctypes.c_void_p,
)
DeleteProcThreadAttributeList = _proto(
    kernel32, "DeleteProcThreadAttributeList", None, ctypes.c_void_p
)
CreateProcessW = _proto(
    kernel32,
    "CreateProcessW",
    wt.BOOL,
    wt.LPCWSTR,
    wt.LPWSTR,
    ctypes.c_void_p,
    ctypes.c_void_p,
    wt.BOOL,
    wt.DWORD,
    ctypes.c_void_p,
    wt.LPCWSTR,
    ctypes.POINTER(STARTUPINFOEXW),
    ctypes.POINTER(PROCESS_INFORMATION),
)
ResumeThread = _proto(kernel32, "ResumeThread", wt.DWORD, wt.HANDLE)
CloseHandle = _proto(kernel32, "CloseHandle", wt.BOOL, wt.HANDLE)
WaitForSingleObject = _proto(kernel32, "WaitForSingleObject", wt.DWORD, wt.HANDLE, wt.DWORD)
GetExitCodeProcess = _proto(
    kernel32, "GetExitCodeProcess", wt.BOOL, wt.HANDLE, ctypes.POINTER(wt.DWORD)
)
TerminateProcess = _proto(kernel32, "TerminateProcess", wt.BOOL, wt.HANDLE, wt.UINT)
OpenProcess = _proto(kernel32, "OpenProcess", wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
GetCurrentProcess = _proto(kernel32, "GetCurrentProcess", wt.HANDLE)
GetProcessId = _proto(kernel32, "GetProcessId", wt.DWORD, wt.HANDLE)

CreateJobObjectW = _proto(kernel32, "CreateJobObjectW", wt.HANDLE, ctypes.c_void_p, wt.LPCWSTR)
SetInformationJobObject = _proto(
    kernel32, "SetInformationJobObject", wt.BOOL, wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD
)
QueryInformationJobObject = _proto(
    kernel32,
    "QueryInformationJobObject",
    wt.BOOL,
    wt.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wt.DWORD,
    ctypes.POINTER(wt.DWORD),
)
AssignProcessToJobObject = _proto(
    kernel32, "AssignProcessToJobObject", wt.BOOL, wt.HANDLE, wt.HANDLE
)
TerminateJobObject = _proto(kernel32, "TerminateJobObject", wt.BOOL, wt.HANDLE, wt.UINT)
IsProcessInJob = _proto(
    kernel32, "IsProcessInJob", wt.BOOL, wt.HANDLE, wt.HANDLE, ctypes.POINTER(wt.BOOL)
)
CreateIoCompletionPort = _proto(
    kernel32, "CreateIoCompletionPort", wt.HANDLE, wt.HANDLE, wt.HANDLE, ULONG_PTR, wt.DWORD
)
GetQueuedCompletionStatus = _proto(
    kernel32,
    "GetQueuedCompletionStatus",
    wt.BOOL,
    wt.HANDLE,
    ctypes.POINTER(wt.DWORD),
    ctypes.POINTER(ULONG_PTR),
    ctypes.POINTER(ctypes.c_void_p),
    wt.DWORD,
)
CreateToolhelp32Snapshot = _proto(
    kernel32, "CreateToolhelp32Snapshot", wt.HANDLE, wt.DWORD, wt.DWORD
)
Process32FirstW = _proto(
    kernel32, "Process32FirstW", wt.BOOL, wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)
)
Process32NextW = _proto(
    kernel32, "Process32NextW", wt.BOOL, wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)
)
QueryFullProcessImageNameW = _proto(
    kernel32,
    "QueryFullProcessImageNameW",
    wt.BOOL,
    wt.HANDLE,
    wt.DWORD,
    wt.LPWSTR,
    ctypes.POINTER(wt.DWORD),
)


# --- small helpers -------------------------------------------------------------------


def sid_to_string(psid: int | None) -> str:
    out = wt.LPWSTR()
    check_bool("ConvertSidToStringSidW", ConvertSidToStringSidW(psid, ctypes.byref(out)))
    try:
        return out.value or ""
    finally:
        LocalFree(out)


class OwnedSid:
    """A SID allocated by ConvertStringSidToSidW (freed with LocalFree)."""

    def __init__(self, text: str) -> None:
        self._psid = PSID()
        check_bool("ConvertStringSidToSidW", ConvertStringSidToSidW(text, ctypes.byref(self._psid)))

    @property
    def value(self) -> int:
        return self._psid.value or 0

    def close(self) -> None:
        if self._psid.value:
            LocalFree(self._psid)
            self._psid = PSID()

    def __enter__(self) -> OwnedSid:
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def close_handle(h) -> None:
    if h:
        CloseHandle(h)
