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
    # Bind the MNCS source order to the owning inventory. Never derive
    # discovery paths from a guest checkout or from the dashboard data.
    inventory = json.loads((ROOT / ".mncs/projections.json").read_text())["projections"]
    by_id = {item["id"]: item for item in inventory}
    inputs = by_id["mncs-atlas:dashboard"]["subjects"]
    slots = {item["slot"]: item for item in inputs}
    if (len(slots) != len(inputs) or inputs != by_id["mncs-atlas:dashboard-noscript"]["subjects"]
            or set(slots) != set(plan["input_slots"].split())):
        raise ValueError("MNCS and ambient discovery contracts disagree")
    plan["inputs"] = [
        dict(id=name, slot=slot, repo=slots[slot].get("repository", "mncs-atlas"),
             path=slots[slot]["path"], format=slots[slot].get("format", "json"))
        for slot, name in zip(plan.pop("input_slots").split(), plan.pop("input_ids").split(), strict=True)
    ]
    plan["outputs"] = [by_id["mncs-atlas:" + key]["output"] for key in plan["outputs"].split()]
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
    private = {key: plan.pop(key) for key in (
        "inputs", "outputs", "refresh_steps", "count_valid_codes", "publication_codes", "manifest_codes",
        "source_valid_codes", "source_status", "source_fields", "public_projects", "sections",
        "claim_roles", "claim_codes", "edge_kinds", "catalog_lifecycles")}
    def encoded(value):
        return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    return {"site/assets/projection-plan.json": encoded(plan),
            "mncs/pipeline-plan.json": encoded(private),
            "site/assets/projection-policy.wasm": bytes.fromhex(report["artifact"]["bytes_hex"])}


if __name__ == "__main__":
    for name, data in build(sys.argv[1]).items():
        path = ROOT / name
        if "--check" in sys.argv:
            if path.read_bytes() != data:
                sys.exit(f"stale MNCS artifact: {name}")
        else:
            path.write_bytes(data)
