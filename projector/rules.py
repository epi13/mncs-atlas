"""Atlas projection rules over decoded declarations.

The explicit native execution route uses a bounded MNCS scalar policy through
the host adapter. The dependency-free route preserves offline projection.
Unrecognized or missing input yields an explicit
``unknown`` state with a reason instead of a fabricated fact.  Authority,
maturity, lifecycle/topology, and implementation status are kept as
separate concepts on purpose; callers must not collapse them.
"""

from __future__ import annotations

from typing import Any

from .native_policy import PLAN, decision

LIFECYCLE_CODES = PLAN["lifecycles"].split()
IMPLEMENTATION_CODES = PLAN["implementations"].split()
VERDICTS = PLAN["verdicts"].split()


def normalize_lifecycle(value: Any) -> dict[str, str]:
    """Return ``{"lifecycle", "reason"}`` for a declared lifecycle value."""
    if isinstance(value, str) and value in LIFECYCLE_CODES:
        code = LIFECYCLE_CODES.index(value)
        state = LIFECYCLE_CODES[decision("lifecycle", code, code)]
        return {"lifecycle": state, "reason": "declared"}
    if isinstance(value, str) and value:
        return {"lifecycle": "unknown", "reason": f"unrecognized lifecycle: {value}"}
    return {"lifecycle": "unknown", "reason": "no lifecycle declared"}


def classify_implementation(evidence: Any) -> dict[str, str]:
    """Classify implementation state from declared evidence only.

    ``evidence`` is a mapping of declaration name -> truthy detail, or a
    pre-classified state string from an owning record.  Absence of evidence
    is ``unknown``, never a passing or failing state.
    """
    if isinstance(evidence, str) and evidence in IMPLEMENTATION_CODES:
        code = IMPLEMENTATION_CODES.index(evidence)
        state = IMPLEMENTATION_CODES[decision("implementation", code, code)]
        if state == "unknown":
            return {"state": state, "reason": "owning record reports unknown"}
        return {"state": state, "reason": "declared by owning record"}
    if isinstance(evidence, str) and evidence:
        return {"state": "unknown", "reason": f"unrecognized state: {evidence}"}
    if isinstance(evidence, dict) and evidence:
        kinds = sorted(str(key) for key, detail in evidence.items() if detail)
        if kinds:
            return {"state": "unknown", "reason": "undeclared mapping: " + ",".join(kinds)}
    return {"state": "unknown", "reason": "no implementation declaration"}


def verification_state(record: Any) -> dict[str, str]:
    """Map a verification record to PASS / FAIL / UNKNOWN.

    Missing evidence is never PASS.  Records that declare checks without
    carrying results are UNKNOWN with an explicit reason.
    """
    data = record if isinstance(record, dict) else {}
    verdict = data.get("verdict", data.get("status"))
    code = VERDICTS.index(verdict) if verdict in VERDICTS else len(VERDICTS)
    declared = int("checks" in data or "surface" in data)
    reason = decision("reason", code * 2 + declared, code, declared)
    return {"state": VERDICTS[decision("verification", code, code)],
            "reason": ("no verification evidence", "declared by owning verifier",
                       str(data.get("reason", "declared unknown")),
                       "declaration without result feed")[reason]}


def freshness_state(source_statuses: list[str]) -> dict[str, str]:
    """Summarize source availability; never assert currency.

    A static artifact cannot know whether its sources have advanced since
    it was rendered, so this vocabulary reports only what was observed:
    complete (every declared source readable), partial (some readable),
    or unavailable (none readable). Currency verdicts (current/stale)
    belong to ambient reconciliation and Doctor, which compare the
    recorded observed epoch against live source state.
    """
    if not source_statuses:
        return {"status": "unavailable", "reason": "no sources examined"}
    readable = sum(1 for status in source_statuses if status == "present")
    total = len(source_statuses)
    # Finite partition of the input counts: none, some, all.
    index = int(readable > 0) + int(readable == total)
    code = decision("freshness", index, readable, total)
    return {"status": PLAN["availability"].split()[code],
            "reason": ("no declared source readable",
                       f"{readable} of {total} declared sources readable",
                       f"all {total} declared sources readable")[code]}


def stable_key(value: Any) -> str:
    """Best-effort stable identity fragment for sorting mixed records."""
    if isinstance(value, dict):
        for field in PLAN["identity_fields"].split():
            candidate = value.get(field)
            if isinstance(candidate, str) and candidate:
                return candidate
        return ""
    return value if isinstance(value, str) else ""
