"""Entry point of the packaged application (see packaging/build.ps1)."""

import os
import sys


def smoke_test(spec_text: str) -> int:
    """Run the conversions requested by packaging/smoke_test.py, without any window."""
    import json
    from pathlib import Path

    from fileconverter.app import build_registry
    from fileconverter.conversion.runner import run_job
    from fileconverter.core.models import ConversionRequest, JobStatus
    from fileconverter.infrastructure.ffmpeg import find_ffmpeg
    from fileconverter.infrastructure.libreoffice import find_libreoffice

    spec = json.loads(spec_text)
    folder, registry = Path(spec["folder"]), build_registry(find_ffmpeg(), find_libreoffice())
    outcome = {}
    for name, target in spec["jobs"]:
        result = run_job(ConversionRequest(folder / name, target, folder), registry)
        ok = result.status is JobStatus.SUCCEEDED
        outcome[f"{name} -> {target}"] = "OK" if ok else str(result)
    Path(spec["result"]).write_text(json.dumps(outcome), encoding="utf-8")
    return 0


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()  # the DOCX worker process starts this program again

    if "FORMA_SMOKE_TEST" in os.environ:
        sys.exit(smoke_test(os.environ.pop("FORMA_SMOKE_TEST")))

    from fileconverter.gui.app import main

    sys.exit(main())
