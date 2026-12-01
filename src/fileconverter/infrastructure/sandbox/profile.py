"""Per-job AppContainer profile lifecycle with a crash-recovery ledger.

Rules implemented here (architecture contract, section "AppContainer identity"):

* Every job gets a fresh profile named ``<PREFIX><32 hex chars>``; the prefix is owned
  by this component, so recovery never touches another application's profile.
* The ledger entry is written *before* CreateAppContainerProfile so that a crash
  between creation and use still leaves a record for recovery.
* A profile is deleted only when no process on the system carries its SID
  (checked by reading every queryable process token), never while it may be in use.
* If an existing profile with the generated name is found, creation fails closed: a
  per-job identity must be fresh, an existing one is never adopted.
* If deletion fails, the error is recorded and the ledger entry kept.
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from . import winapi as w
from .token_info import processes_with_appcontainer_sid

PREFIX = "Forma.Sandbox.Job."
# Windows stores the moniker lower-cased, so matching is case-insensitive.
_NAME_RE = re.compile(r"^Forma\.Sandbox\.Job\.[0-9a-f]{32}$", re.IGNORECASE)
ERROR_ALREADY_EXISTS = 183


class ProfileError(RuntimeError):
    pass


class ProfileInUseError(ProfileError):
    pass


@dataclass
class AppContainerProfile:
    name: str
    sid: str
    folder: str | None
    ledger_file: Path | None


def is_component_name(name: str) -> bool:
    return bool(_NAME_RE.match(name))


def new_profile_name() -> str:
    return PREFIX + uuid.uuid4().hex


def derive_sid(name: str) -> str:
    psid = w.PSID()
    hr = w.DeriveAppContainerSidFromAppContainerName(name, ctypes.byref(psid))
    w.check_hresult("DeriveAppContainerSidFromAppContainerName", hr)
    try:
        return w.sid_to_string(psid)
    finally:
        w.FreeSid(psid)


def folder_path(sid: str) -> str | None:
    out = w.wt.LPWSTR()
    hr = w.GetAppContainerFolderPath(sid, ctypes.byref(out))
    if hr < 0:
        return None
    try:
        return out.value
    finally:
        w.CoTaskMemFree(out)


class ProfileLedger:
    """One JSON file per profile this component created and has not yet deleted."""

    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def _file(self, name: str) -> Path:
        return self.directory / f"{name}.json"

    def record(self, name: str, **data) -> Path:
        path = self._file(name)
        payload = {"name": name, "pid_of_creator": os.getpid(), "time": time.time(), **data}
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp, path)
        return path

    def update(self, name: str, **data) -> None:
        path = self._file(name)
        current = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        current.update(data)
        self.record(name, **{k: v for k, v in current.items() if k != "name"})

    def remove(self, name: str) -> None:
        self._file(name).unlink(missing_ok=True)

    def entries(self) -> list[dict]:
        out = []
        for p in sorted(self.directory.glob("*.json")):
            try:
                out.append(json.loads(p.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                out.append({"name": p.stem, "corrupt": True})
        return out


def create_profile(ledger: ProfileLedger, name: str | None = None) -> AppContainerProfile:
    """Create a fresh profile with no capabilities. Fails closed if the name exists."""
    name = name or new_profile_name()
    if not is_component_name(name):
        raise ProfileError(f"refusing to create a profile outside the component prefix: {name}")
    ledger_file = ledger.record(name, state="creating")
    psid = w.PSID()
    hr = w.CreateAppContainerProfile(
        name,
        "Forma converter job",
        "Per-job sandbox of Forma",
        None,  # no capabilities: no network, no libraries, no devices
        0,
        ctypes.byref(psid),
    )
    if hr < 0:
        code = w.hresult_win32_code(hr)
        if code == ERROR_ALREADY_EXISTS:
            # Not ours to adopt (could be a stale or foreign profile). Leave it alone and
            # keep the ledger entry only if we recorded it as ours earlier.
            ledger.update(name, state="create_failed_exists", hresult=hr & 0xFFFFFFFF)
            raise ProfileError(f"profile already exists: {name} (hr=0x{hr & 0xFFFFFFFF:08X})")
        ledger.remove(name)  # nothing was created
        w.check_hresult("CreateAppContainerProfile", hr)
    try:
        sid = w.sid_to_string(psid)
    finally:
        w.FreeSid(psid)
    if derive_sid(name) != sid:  # independent cross-check of the identity
        raise ProfileError("derived SID does not match the SID returned on creation")
    folder = folder_path(sid)
    ledger.update(name, state="created", sid=sid, folder=folder)
    return AppContainerProfile(name=name, sid=sid, folder=folder, ledger_file=ledger_file)


def delete_profile(ledger: ProfileLedger | None, name: str, sid: str | None = None) -> dict:
    """Delete a component-owned profile after verifying no process uses its SID."""
    if not is_component_name(name):
        raise ProfileError(f"refusing to delete a profile outside the component prefix: {name}")
    sid = sid or derive_sid(name)
    users = processes_with_appcontainer_sid(sid)
    if users:
        if ledger:
            ledger.update(name, state="delete_deferred_in_use", users=users)
        raise ProfileInUseError(f"profile {name} still used by {users}")
    hr = w.DeleteAppContainerProfile(name)
    result = {"name": name, "sid": sid, "hresult": hr & 0xFFFFFFFF, "ok": hr >= 0}
    if hr < 0:
        if ledger:
            ledger.update(name, state="delete_failed", hresult=hr & 0xFFFFFFFF)
        return result
    if ledger:
        ledger.remove(name)
    return result


def recover(ledger: ProfileLedger, include_registry_orphans: bool = True) -> list[dict]:
    """Clean up profiles left behind by a crashed parent.

    Sources: the ledger, plus (optionally) mapped profiles whose moniker matches the
    component-owned name pattern exactly (covers a lost ledger). Foreign profiles are
    never touched; profiles still used by any process are retained.
    """
    report = []
    entries = ledger.entries()
    if include_registry_orphans:
        known = {e.get("name", "").lower() for e in entries}
        for sid, moniker in list_component_profiles():
            if moniker.lower() not in known:
                entries.append({"name": moniker, "sid": sid, "source": "registry"})
    for entry in entries:
        name = entry.get("name", "")
        if not is_component_name(name):
            report.append({"name": name, "action": "ignored_foreign_name"})
            continue
        try:
            res = delete_profile(ledger, name, entry.get("sid"))
            report.append(
                {"name": name, "action": "deleted" if res["ok"] else "delete_failed", **res}
            )
        except ProfileInUseError as exc:
            report.append({"name": name, "action": "retained_in_use", "detail": str(exc)})
    return report


def profile_registry_exists(sid: str) -> bool:
    """Whether the per-user AppContainer mapping key for *sid* exists (read-only check)."""
    import winreg

    key = (
        r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion"
        r"\AppContainer\Mappings" + "\\" + sid
    )
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, key))
        return True
    except FileNotFoundError:
        return False


def list_component_profiles() -> list[tuple[str, str]]:
    """(sid, moniker) of every mapped profile whose moniker has the component prefix."""
    import winreg

    base = (
        r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion"
        r"\AppContainer\Mappings"
    )
    out = []
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, base)
    except FileNotFoundError:
        return out
    with root:
        i = 0
        while True:
            try:
                sid = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            try:
                with winreg.OpenKey(root, sid) as k:
                    moniker, _ = winreg.QueryValueEx(k, "Moniker")
            except OSError:
                continue
            if isinstance(moniker, str) and is_component_name(moniker):
                out.append((sid, moniker))
    return out
