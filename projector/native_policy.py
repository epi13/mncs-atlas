"""Explicit MNCS execution adapter for Atlas's bounded scalar policies.

The host retains JSON decoding, explanatory strings and datetime conversion.
Set MNCS_ATLAS_NATIVE_RULES to an approved mncs executable to select native
execution. A selected runtime failure propagates; there is no silent fallback.
The dependency-free Python path remains available for offline site builders.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "mncs" / "atlas_projection_policy.mncs"
MODULE = "mncs_atlas.projection_policy"


def native_policy(function: str, *arguments: int) -> int | None:
    binary = os.environ.get("MNCS_ATLAS_NATIVE_RULES")
    if not binary:
        return None
    if "/" in binary:
        binary = str(Path(binary).resolve())
    return _call(binary, function, arguments)


def _call(binary: str, function: str, arguments: tuple[int, ...]) -> int:
    typed = [
        {"integer": {"value": argument, "type": {"bits": 64, "signed": True}}}
        for argument in arguments
    ]
    with tempfile.TemporaryDirectory(prefix="atlas-policy-") as directory:
        path = Path(directory) / "arguments.json"
        path.write_text(json.dumps(typed), encoding="utf-8")
        try:
            result = subprocess.run(
                [binary, "call", str(SOURCE), "--module", MODULE,
                 "--function", function, "--args", str(path)],
                cwd=directory, capture_output=True, text=True, timeout=60, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise RuntimeError("MNCS Atlas policy runtime unavailable for " + function) from error
    if result.returncode:
        raise RuntimeError("MNCS Atlas policy execution failed for " + function)
    try:
        report = json.loads(result.stdout)
        call = report["call"]
        returned = call["returned"]
        integer = returned[0]["integer"]
        value = integer["value"]
        if (report["schema_version"] != "mncs.application-call/1"
                or report["module"] != MODULE or report["function"] != function
                or report["status"] != "returned" or call["status"] != "returned"
                or len(returned) != 1 or type(value) is not int
                or integer["type"] != {"bits": 64, "signed": True}):
            raise ValueError("invalid result shape")
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise RuntimeError("MNCS Atlas policy result is invalid for " + function) from error
    if function == "freshness" and not 0 <= value <= 2:
        raise RuntimeError("invalid MNCS availability classification")
    if function == "verification" and not 0 <= value <= 2:
        raise RuntimeError("invalid MNCS verification classification")
    if function == "lifecycle" and not 0 <= value <= 7:
        raise RuntimeError("invalid MNCS lifecycle classification")
    if function == "implementation" and not 0 <= value <= 6:
        raise RuntimeError("invalid MNCS implementation classification")
    return value
