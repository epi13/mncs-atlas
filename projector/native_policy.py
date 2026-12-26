"""Explicit MNCS execution adapter for Atlas's bounded scalar policies.

The host retains JSON decoding, explanatory strings and datetime conversion.
Set MNCS_ATLAS_NATIVE_RULES to an approved mncs executable to select native
execution. A selected runtime failure propagates; there is no silent fallback.
The dependency-free Python path remains available for offline site builders.
"""

from __future__ import annotations

from functools import lru_cache
import json
import os
import subprocess
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "mncs" / "mncs_atlas" / "projection_policy.mncs"
MODULE = "mncs_atlas.projection_policy"
PIPELINE = json.loads((SOURCE.parents[1] / "pipeline-plan.json").read_text(encoding="utf-8"))
PLAN = json.loads((SOURCE.parents[2] / "site/assets/projection-plan.json").read_text(encoding="utf-8"))


def native_policy(function: str, *arguments: int) -> int | None:
    binary = os.environ.get("MNCS_ATLAS_NATIVE_RULES")
    if not binary:
        return None
    return _call(binary, function, arguments)


@lru_cache(maxsize=256)
def _call(binary: str, function: str, arguments: tuple[int, ...]) -> int:
    """Reuse identical pure calls within a command, never caching an error."""
    typed = [
        {"integer": {"value": argument, "type": {"bits": 64, "signed": True}}}
        for argument in arguments
    ]
    try:
        result = subprocess.run(
            [binary, "call", str(SOURCE), "--module", MODULE,
             "--function", function, "--args-json", json.dumps(typed), "--no-cache"],
            capture_output=True, text=True, timeout=60, check=False,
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
    return value


def decision(function: str, index: int, *arguments: int) -> int:
    """Use the compiled finite plan, checking a selected live execution against it."""
    key = function + "_codes"
    expected = (PIPELINE if key in PIPELINE else PLAN)[key][index]
    live = native_policy("verification_reason" if function == "reason" else function, *arguments)
    if live is not None and live != expected:
        raise RuntimeError("MNCS projection plan disagrees with runtime for " + function)
    return expected if live is None else live


def binary_decision(function: str, *facts: bool) -> int:
    """Pack boolean observations in the MNCS function's argument order."""
    index = 0
    for fact in facts:
        index = index * 2 + int(fact)
    return decision(function, index, *map(int, facts))
