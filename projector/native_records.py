"""Typed transport for bounded Atlas records. Live failures are terminal."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MODULES = ROOT / "mncs/mncs_atlas"


def library():
    from .discover import _owning_checkout

    return Path(os.environ.get("MNCS_ATLAS_LIBRARY",
                               _owning_checkout(ROOT).parent / "mncs-stdlib/library")).resolve()


def invoke(module, function, root, arguments, *grants, binary=None):
    target = "mncs_atlas." + module
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "arguments.json"
        path.write_text(json.dumps(arguments))
        result = subprocess.run(
            [binary or os.environ["MNCS_ATLAS_NATIVE_RULES"], "call", str(MODULES / (module + ".mncs")),
             "--module", target, "--function", function, "--args", str(path),
             "--step-budget", "3000000", "--no-cache", *grants],
            cwd=root, capture_output=True, timeout=90)
    report = json.loads(result.stdout)
    call = report.get("call", {})
    if (result.returncode or report.get("schema_version") != "mncs.application-call/1"
            or report.get("module") != target or report.get("function") != function
            or report.get("status") != "returned" or call.get("status") != "returned"):
        raise RuntimeError(f"MNCS {target}.{function} failed: {call.get('failure_reason', report.get('status'))}")
    value, = call["returned"]
    return value, call.get("effects", [])


def decode(value, field=""):
    if "record" in value:
        return {k: decode(v, k) for k, v in value["record"]["fields"]}
    if "integer" in value:
        return value["integer"]["value"]
    items = value["sequence"]["values"]
    if (not items and field in ("projects", "dependencies", "rows")) or (items and "byte" not in items[0]):
        return [decode(item) for item in items]
    return bytes(item["byte"]["value"] for item in items).decode("utf-8")


def read_input(root, spec):
    value, effects = invoke("inputs", spec["slot"], root, [], "--grant-structured", "atlas_input")
    effect, = effects
    identity = effect["provenance"].rsplit(" sha256:", 1)[-1]
    if (effect["kind"] != "structured_read" or effect["capability"] != "atlas_input"
            or effect["target"] != spec["path"] or len(identity) != 64
            or len(bytes.fromhex(identity)) != 32):
        raise ValueError("invalid MNCS input receipt")
    return identity, decode(value)


def join(rows):
    def vector(values):
        return {"sequence": {"values": list(values)}}

    def octets(data):
        return vector({"byte": {"value": b}} for b in data)

    keys = vector(octets(key.encode()) for key, _, _ in rows)
    kinds = octets(kind for _, kind, _ in rows)
    value, effects = invoke("join", "merge", ROOT, [keys, kinds], "--library", str(library()))
    if effects:
        raise ValueError("unexpected effects in pure join")
    matches = decode(value, "rows")
    if not matches and any(kind != 2 for _, kind, _ in rows):
        raise ValueError("MNCS join rejected project rows")
    for match in matches:
        positions = [match[k] for k in ("catalog", "checkout", "participation")]
        if any(i and not (1 <= i <= len(rows) and rows[i - 1][1] == kind)
               for kind, i in enumerate(positions)):
            raise ValueError("invalid MNCS join position")
        yield tuple(rows[i - 1][2] if i else None for i in positions)
