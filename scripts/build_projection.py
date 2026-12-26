"""Materialize the MNCS plan and scalar module for both Atlas clients."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.projection_cases import policy_corpus


def decode(value):
    if "sequence" in value:
        items = value["sequence"]["values"]
        if items and "byte" in items[0]:
            return bytes(item["byte"]["value"] for item in items).decode()
        return [decode(item) for item in items]
    if "record" in value:
        return {k: decode(v) for k, v in value["record"]["fields"]}
    return value["integer"]["value"]


def build(binary):
    def run(*args):
        return json.loads(subprocess.check_output([binary, *args], cwd=ROOT))

    result = run("call", "mncs/atlas_projection_plan.mncs", "--library", "mncs",
                 "--module", "mncs_atlas.projection_plan", "--function", "projection_plan",
                 "--args-json", "[]", "--no-cache")
    (returned,) = result["call"]["returned"]
    plan = decode(returned)
    with tempfile.TemporaryDirectory() as directory:
        corpus = Path(directory) / "cases.json"
        cases = policy_corpus()
        corpus.write_text(json.dumps(cases))
        report = run("experiment", "run", "mncs/mncs_atlas/projection_policy.mncs",
                     "--backend", "mncs-portable-wasm-mvp", "--corpus", corpus,
                     "--validation-profile", "artifact-build")
    if len(report["cases"]) != len(cases["cases"]) or not all(
            case["expectation_met"] for case in report["cases"]):
        raise ValueError("MNCS projection policy corpus failed")
    return {"projection-plan.json": (json.dumps(plan, indent=2, sort_keys=True) + "\n").encode(),
            "projection-policy.wasm": bytes.fromhex(report["artifact"]["bytes_hex"])}


if __name__ == "__main__":
    for name, data in build(sys.argv[1]).items():
        path = ROOT / "site/assets" / name
        if "--check" in sys.argv:
            if path.read_bytes() != data:
                sys.exit(f"stale MNCS artifact: {name}")
        else:
            path.write_bytes(data)
