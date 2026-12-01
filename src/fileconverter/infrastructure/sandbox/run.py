"""Run one program on one file inside a fresh AppContainer.

The program has no capabilities: no network, and no access to the user's files. It sees a
copy of the input (read only) and its own output, profile and temp folders. The Job Object
limits memory and processes and kills everything when it is closed. The child is created
suspended and its identity is verified before its first instruction runs.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import stat
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import acl, launcher, profile, token_info
from . import winapi as w
from .job import JobConfig, JobObject

logger = logging.getLogger(__name__)

POLL_S = 0.1
MARKER = ".forma-job.json"
MAX_OUTPUT_CHARS = 4000
_recover_lock = threading.Lock()
_recovered: set[Path] = set()


class SandboxError(RuntimeError):
    """The sandbox could not be set up or verified; the program was not run."""


@dataclass(frozen=True)
class SandboxPaths:
    source: Path
    out: Path
    profile: Path
    tmp: Path


@dataclass(frozen=True)
class SandboxResult:
    exit_code: int | None
    output: str
    cancelled: bool
    timed_out: bool


def run(
    root: Path,
    source: Path,
    source_name: str,
    make_argv: Callable[[SandboxPaths], list[str]],
    collect: Callable[[Path], None],
    *,
    timeout_s: float,
    should_stop: Callable[[], bool] = lambda: False,
) -> SandboxResult:
    """`collect(out_folder)` is called only after every process of the job has ended."""
    root.mkdir(parents=True, exist_ok=True)
    acl.allow_root(root)
    recover(root)
    ledger = profile.ProfileLedger(root / "ledger")
    identity = profile.create_profile(ledger)
    job_dir = root / f"job-{uuid.uuid4().hex[:12]}"
    paths = SandboxPaths(
        job_dir / "c" / "in" / source_name,
        job_dir / "c" / "out",
        job_dir / "c" / "profile",
        job_dir / "c" / "tmp",
    )
    try:
        for folder in (paths.source.parent, paths.out, paths.profile, paths.tmp):
            folder.mkdir(parents=True)
        owner = {"sid": identity.sid, "pid": os.getpid()}
        (job_dir / MARKER).write_text(json.dumps(owner), encoding="utf-8")
        shutil.copyfile(source, paths.source)  # content only: no link to the original
        acl.grant(paths.source.parent, identity.sid, acl.READ_EXECUTE)
        for folder in (paths.out, paths.profile, paths.tmp):
            acl.grant(folder, identity.sid, acl.MODIFY)
        result = _execute(make_argv(paths), identity.sid, paths, timeout_s, should_stop)
        if not result.cancelled and not result.timed_out:
            collect(paths.out)
        return result
    finally:
        _clean(job_dir, ledger, identity)


def _execute(argv, sid, paths, timeout_s, should_stop) -> SandboxResult:
    with JobObject(JobConfig()) as job:
        process = launcher.launch(
            argv,
            appcontainer_sid=sid,
            cwd=str(paths.tmp),
            env=launcher.minimal_environment(str(paths.tmp)),
            job_handle=job.handle,
        )
        try:
            token = token_info.read_token_identity(process.process_handle)
            if (
                not token.is_appcontainer
                or token.appcontainer_sid != sid
                or token.integrity_name != "Low"
                or token.capabilities
                or not job.contains(process.process_handle)
            ):
                raise SandboxError("the identity of the sandboxed process is wrong")
            process.resume()
            deadline = time.monotonic() + timeout_s
            cancelled = timed_out = False
            while process.wait(POLL_S) is None:
                job.drain_events()
                if should_stop():
                    cancelled = True
                elif time.monotonic() > deadline:
                    timed_out = True
                if cancelled or timed_out:
                    break
            code = process.exit_code()
            job.terminate()  # also everything the program started
            if not job.wait_until_empty(15):
                raise SandboxError("the sandboxed program could not be stopped")
            output = process.output(5).decode("utf-8", "replace")[-MAX_OUTPUT_CHARS:]
            return SandboxResult(code, output, cancelled, timed_out)
        finally:
            with contextlib.suppress(OSError):
                job.terminate()
            process.close()


def _clean(job_dir: Path, ledger, identity) -> None:
    """Failures are logged and repaired by recover() later, never hidden as success."""
    try:
        _remove_tree(job_dir / "c")
        _remove_tree(job_dir)  # the marker last: an interrupted removal stays recoverable
    except OSError:
        logger.warning("Cannot remove the sandbox folder %s", job_dir, exc_info=True)
    try:
        profile.delete_profile(ledger, identity.name, identity.sid)
    except (OSError, profile.ProfileError):
        logger.warning("Cannot delete the sandbox profile %s", identity.name, exc_info=True)


def recover(root: Path) -> None:
    """Once per program start: remove what a crashed Forma left behind. Only profiles in
    our own ledger and folders with our marker, and only if their creator has ended."""
    with _recover_lock:
        if root in _recovered:
            return
        _recovered.add(root)
    ledger = profile.ProfileLedger(root / "ledger")
    for entry in ledger.entries():
        name, creator = entry.get("name", ""), entry.get("pid_of_creator")
        if not profile.is_component_name(name) or _alive(creator):
            continue
        with contextlib.suppress(OSError, profile.ProfileError):
            profile.delete_profile(ledger, name)
    for folder in root.glob("job-*"):
        try:
            owner = json.loads((folder / MARKER).read_text(encoding="utf-8"))
            if _alive(owner["pid"]) or token_info.processes_with_appcontainer_sid(owner["sid"]):
                continue
            _remove_tree(folder)
        except (OSError, ValueError, KeyError, TypeError):
            logger.warning("Left sandbox folder %s alone", folder)


def _alive(pid: object) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    if pid == os.getpid():
        return True
    handle = w.OpenProcess(w.PROCESS_QUERY_LIMITED_INFORMATION | w.SYNCHRONIZE, False, pid)
    if not handle:
        return False
    try:
        return w.WaitForSingleObject(handle, 0) == w.WAIT_TIMEOUT
    finally:
        w.CloseHandle(handle)


def _remove_tree(root: Path, attempts: int = 10) -> None:
    """Also removes read-only files and long paths; junctions are never followed."""

    def retry_writable(func, path, exc):
        if not isinstance(exc, PermissionError) or os.path.islink(path):
            raise exc
        os.chmod(path, stat.S_IWRITE)
        func(path)

    target = "\\\\?\\" + os.path.abspath(root)
    for attempt in range(attempts):
        try:
            shutil.rmtree(target, onexc=retry_writable)
            return
        except FileNotFoundError:
            return
        except OSError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.3)  # e.g. a virus scanner still has a new file open
