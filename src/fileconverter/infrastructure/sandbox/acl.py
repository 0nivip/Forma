"""Grant / revoke explicit ACEs for an AppContainer SID on the sandbox's own job directories.

Guard rail: every ACL change is refused unless the path lies inside an explicitly
registered *allowed root* (Forma's sandbox directory). This makes it impossible for
the prototype to touch system-wide or user ACLs by mistake.
"""

from __future__ import annotations

import ctypes
import os
import threading
from pathlib import Path

from . import winapi as w

READ_EXECUTE = w.FILE_GENERIC_READ | w.FILE_GENERIC_EXECUTE  # 0x1200A9
MODIFY = w.FILE_GENERIC_READ | w.FILE_GENERIC_WRITE | w.FILE_GENERIC_EXECUTE | w.DELETE

_allowed_roots: set[Path] = set()
# DACL updates are read-modify-write (Get/SetEntriesInAcl/Set). Concurrent jobs granting on
# the same directory lost each other's ACEs (Phase 6.5.5, ISS-6.5.5-04), so updates are
# serialized within the process. Cross-process callers would need their own coordination.
_acl_lock = threading.Lock()


class AclPolicyError(RuntimeError):
    pass


def allow_root(path: Path) -> None:
    _allowed_roots.add(Path(os.path.realpath(path)))


def clear_roots() -> None:
    _allowed_roots.clear()


def _check_inside_allowed(path: Path) -> str:
    real = Path(os.path.realpath(path))
    for root in tuple(_allowed_roots):
        if real == root or root in real.parents:
            if real.is_symlink() or _is_reparse(real):
                raise AclPolicyError(f"refusing to change ACL of a reparse point: {real}")
            return str(real)
    raise AclPolicyError(f"ACL change outside the sandbox directory is forbidden: {real}")


def _is_reparse(p: Path) -> bool:
    try:
        return bool(os.lstat(p).st_file_attributes & 0x400)
    except OSError:
        return False


def _modify(path: Path, sid: str, mask: int, mode: int, inherit: int) -> None:
    with _acl_lock:
        _modify_locked(path, sid, mask, mode, inherit)


def _modify_locked(path: Path, sid: str, mask: int, mode: int, inherit: int) -> None:
    target = _check_inside_allowed(path)
    old_dacl = ctypes.c_void_p()
    sd = ctypes.c_void_p()
    err = w.GetNamedSecurityInfoW(
        target,
        w.SE_FILE_OBJECT,
        w.DACL_SECURITY_INFORMATION,
        None,
        None,
        ctypes.byref(old_dacl),
        None,
        ctypes.byref(sd),
    )
    if err:
        raise w.WinApiError("GetNamedSecurityInfoW", err)
    try:
        with w.OwnedSid(sid) as osid:
            ea = w.EXPLICIT_ACCESS_W()
            ea.grfAccessPermissions = mask
            ea.grfAccessMode = mode
            ea.grfInheritance = inherit
            ea.Trustee.TrusteeForm = w.TRUSTEE_IS_SID
            ea.Trustee.TrusteeType = w.TRUSTEE_IS_UNKNOWN
            ea.Trustee.ptstrName = osid.value
            new_dacl = ctypes.c_void_p()
            err = w.SetEntriesInAclW(1, ctypes.byref(ea), old_dacl, ctypes.byref(new_dacl))
            if err:
                raise w.WinApiError("SetEntriesInAclW", err)
            try:
                err = w.SetNamedSecurityInfoW(
                    target,
                    w.SE_FILE_OBJECT,
                    w.DACL_SECURITY_INFORMATION,
                    None,
                    None,
                    new_dacl,
                    None,
                )
                if err:
                    raise w.WinApiError("SetNamedSecurityInfoW", err)
            finally:
                w.LocalFree(new_dacl)
    finally:
        w.LocalFree(sd)


def grant(path: Path, sid: str, mask: int, inherit: bool = True) -> None:
    _modify(
        path,
        sid,
        mask,
        w.GRANT_ACCESS,
        w.SUB_CONTAINERS_AND_OBJECTS_INHERIT if inherit else w.NO_INHERITANCE,
    )


def revoke(path: Path, sid: str) -> None:
    """Remove every ACE for *sid* (explicit ones; inherited copies follow automatically)."""
    _modify(path, sid, 0, w.REVOKE_ACCESS, w.NO_INHERITANCE)


def sddl(path: Path) -> str:
    """The DACL of *path* as SDDL text (evidence for reports)."""
    sd = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    err = w.GetNamedSecurityInfoW(
        str(path),
        w.SE_FILE_OBJECT,
        w.DACL_SECURITY_INFORMATION | w.LABEL_SECURITY_INFORMATION,
        None,
        None,
        ctypes.byref(dacl),
        None,
        ctypes.byref(sd),
    )
    if err:
        raise w.WinApiError("GetNamedSecurityInfoW", err)
    try:
        out = w.wt.LPWSTR()
        n = w.wt.ULONG()
        w.check_bool(
            "ConvertSecurityDescriptorToStringSecurityDescriptorW",
            w.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                sd,
                w.SDDL_REVISION_1,
                w.DACL_SECURITY_INFORMATION | w.LABEL_SECURITY_INFORMATION,
                ctypes.byref(out),
                ctypes.byref(n),
            ),
        )
        try:
            return out.value or ""
        finally:
            w.LocalFree(out)
    finally:
        w.LocalFree(sd)
