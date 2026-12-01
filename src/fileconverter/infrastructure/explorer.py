"""Which files are selected in the foreground Explorer window (or on the desktop)?

Read-only COM automation through ctypes: no clipboard, no simulated key presses. The calls
go to another process (explorer.exe) and may block while it is busy, so call this from a
worker thread, never from the GUI thread.
"""

import ctypes
import logging
import os
import uuid
from ctypes import wintypes
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_FILES = 500  # more than this is better handled in the main window

_VT_EMPTY, _VT_I4, _VT_BSTR, _VT_DISPATCH, _VT_BOOL, _VT_BYREF = 0, 3, 8, 9, 11, 0x4000
_METHOD, _PROPERTY_GET = 1, 2
_CLSCTX_LOCAL_SERVER = 4
_SWC_DESKTOP, _SWFO_NEEDDISPATCH = 8, 1


def _guid(text: str) -> ctypes.Array:
    return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


_CLSID_SHELL_WINDOWS = _guid("9BA05972-F6A8-11CF-A442-00A0C90A8F39")
_IID_DISPATCH = _guid("00020400-0000-0000-C000-000000000046")
_IID_SERVICE_PROVIDER = _guid("6D5140C1-7436-11CE-8034-00AA006009FA")
_SID_TOP_LEVEL_BROWSER = _guid("4C96BE40-915C-11CF-99D3-00AA004AE837")
_IID_SHELL_BROWSER = _guid("000214E2-0000-0000-C000-000000000046")
_IID_NULL = (ctypes.c_ubyte * 16)()


class _Value(ctypes.Union):
    _fields_ = [
        ("lVal", ctypes.c_long),
        ("boolVal", ctypes.c_short),
        ("ptr", ctypes.c_void_p),
        ("_size", ctypes.c_void_p * 2),
    ]


class _Variant(ctypes.Structure):
    _anonymous_ = ("value",)
    _fields_ = [("vt", ctypes.c_ushort), ("_reserved", ctypes.c_ushort * 3), ("value", _Value)]


class _DispParams(ctypes.Structure):
    _fields_ = [
        ("args", ctypes.POINTER(_Variant)),
        ("named", ctypes.c_void_p),
        ("count", ctypes.c_uint),
        ("named_count", ctypes.c_uint),
    ]


def _check(hresult: int, what: str) -> None:
    if hresult < 0:
        raise OSError(f"{what} failed: 0x{hresult & 0xFFFFFFFF:08X}")


class _Com:
    """An owned COM interface pointer (released on close)."""

    def __init__(self, pointer: int) -> None:
        self.pointer = pointer

    def call(self, index: int, argtypes: tuple, *args) -> int:
        table = ctypes.cast(self.pointer, ctypes.POINTER(ctypes.c_void_p))[0]
        address = ctypes.cast(table, ctypes.POINTER(ctypes.c_void_p))[index]
        function = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(address)
        return function(self.pointer, *args)

    def query(self, iid: ctypes.Array) -> "_Com":
        out = ctypes.c_void_p()
        _check(self.call(0, (ctypes.c_void_p,) * 2, iid, ctypes.byref(out)), "QueryInterface")
        return _Com(out.value)

    def __enter__(self) -> "_Com":
        return self

    def __exit__(self, *exc) -> None:
        if self.pointer:
            self.call(2, ())
            self.pointer = None

    def get(self, name: str, *args: "_Variant | int"):
        """IDispatch property or method `name`; returns int, bool, str, _Com or None."""
        names = (ctypes.c_wchar_p * 1)(name)
        dispid = ctypes.c_long()
        _check(
            self.call(
                5,
                (
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_uint,
                    wintypes.DWORD,
                    ctypes.c_void_p,
                ),
                _IID_NULL,
                names,
                1,
                0,
                ctypes.byref(dispid),
            ),
            f"GetIDsOfNames({name})",
        )
        variants = (_Variant * max(1, len(args)))()
        for slot, arg in enumerate(reversed(args)):  # COM expects the last argument first
            if isinstance(arg, _Variant):
                variants[slot] = arg
            else:
                variants[slot].vt = _VT_I4
                variants[slot].lVal = arg
        params = _DispParams(variants, None, len(args), 0)
        result = _Variant()
        _check(
            self.call(
                6,
                (
                    ctypes.c_long,
                    ctypes.c_void_p,
                    wintypes.DWORD,
                    ctypes.c_ushort,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                ),
                dispid.value,
                _IID_NULL,
                0,
                _METHOD | _PROPERTY_GET,
                ctypes.byref(params),
                ctypes.byref(result),
                None,
                None,
            ),
            name,
        )
        if result.vt == _VT_DISPATCH:
            return _Com(result.ptr) if result.ptr else None  # ownership moves to the caller
        try:
            if result.vt == _VT_BSTR:
                return ctypes.wstring_at(result.ptr) if result.ptr else ""
            if result.vt == _VT_BOOL:
                return bool(result.boolVal)
            return result.lVal if result.vt != _VT_EMPTY else None
        finally:
            ctypes.windll.oleaut32.VariantClear(ctypes.byref(result))


def foreground_window() -> int:
    user32 = ctypes.WinDLL("user32")
    user32.GetForegroundWindow.restype = wintypes.HWND
    return user32.GetForegroundWindow() or 0


def is_explorer(hwnd: int) -> bool:
    """Whether this is an Explorer window or the desktop."""
    return bool(hwnd) and _class_name(hwnd) in ("CabinetWClass", "Progman", "WorkerW")


def _class_name(hwnd: int) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    ctypes.WinDLL("user32").GetClassNameW(wintypes.HWND(hwnd), buffer, 256)
    return buffer.value


def _active_tab(hwnd: int) -> int:
    """The visible tab of an Explorer window (first in z-order); 0 before Windows 11 tabs."""
    user32 = ctypes.WinDLL("user32")
    user32.FindWindowExW.restype = wintypes.HWND
    user32.FindWindowExW.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
    ]
    return user32.FindWindowExW(hwnd, None, "ShellTabWindowClass", None) or 0


def _tab_of(browser: _Com) -> int:
    with browser.query(_IID_SERVICE_PROVIDER) as services:
        out = ctypes.c_void_p()
        _check(
            services.call(
                3,
                (ctypes.c_void_p,) * 3,
                _SID_TOP_LEVEL_BROWSER,
                _IID_SHELL_BROWSER,
                ctypes.byref(out),
            ),
            "QueryService",
        )
    with _Com(out.value) as shell_browser:
        tab = wintypes.HWND()
        _check(shell_browser.call(3, (ctypes.c_void_p,), ctypes.byref(tab)), "GetWindow")
        return tab.value or 0


def _find_browser(windows: _Com, hwnd: int) -> _Com | None:
    if _class_name(hwnd) in ("Progman", "WorkerW"):
        found = ctypes.c_long()
        by_ref = _Variant()
        by_ref.vt = _VT_I4 | _VT_BYREF
        by_ref.ptr = ctypes.addressof(found)
        empty = _Variant()
        return windows.get("FindWindowSW", 0, empty, _SWC_DESKTOP, by_ref, _SWFO_NEEDDISPATCH)
    active_tab = _active_tab(hwnd)
    for index in range(windows.get("Count") or 0):
        browser = windows.get("Item", index)
        if browser is None:
            continue
        try:
            # All tabs of one window share its HWND: only the visible tab is meant.
            if (browser.get("HWND") & 0xFFFFFFFF) == (hwnd & 0xFFFFFFFF) and (
                not active_tab or _tab_of(browser) == active_tab
            ):
                return browser
        except OSError:
            logger.debug("Skipping a shell window", exc_info=True)
        browser.__exit__()
    return None


def _selected_paths(browser: _Com) -> list[Path]:
    paths = []
    with browser.get("Document") as view, view.get("SelectedItems") as items:
        for index in range(min(items.get("Count") or 0, MAX_FILES)):
            with items.get("Item", index) as item:
                if item.get("IsFileSystem"):
                    paths.append(Path(item.get("Path")))
    return [path for path in paths if path.is_file()]


def selected_files(hwnd: int) -> list[Path]:
    """Files selected in the Explorer window `hwnd`; [] if it is anything else."""
    if os.name != "nt" or not is_explorer(hwnd):
        return []
    ole32 = ctypes.WinDLL("ole32")
    initialized = ole32.CoInitializeEx(None, 2) >= 0  # single-threaded apartment
    try:
        out = ctypes.c_void_p()
        _check(
            ole32.CoCreateInstance(
                _CLSID_SHELL_WINDOWS, None, _CLSCTX_LOCAL_SERVER, _IID_DISPATCH, ctypes.byref(out)
            ),
            "ShellWindows",
        )
        with _Com(out.value) as windows:
            browser = _find_browser(windows, hwnd)
            if browser is None:
                return []
            with browser:
                return _selected_paths(browser)
    except (OSError, AttributeError, TypeError):  # AttributeError/TypeError: a view is gone
        logger.warning("Cannot read the Explorer selection", exc_info=True)
        return []
    finally:
        if initialized:
            ole32.CoUninitialize()
