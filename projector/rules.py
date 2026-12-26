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

from .native_policy import native_policy

LIFECYCLES = (
    "active",
    "incubating",
    "experimental",
    "orientation",
    "deprecated",
    "retired",
    "historical",
)

# Lifecycle vocabulary the projector accepts from any source.  Anything else
# is reported, never silently remapped.
LIFECYCLE_CODES = ("unknown", *LIFECYCLES)
KNOWN_LIFECYCLES = frozenset(LIFECYCLE_CODES)

# Native-migration states.  Only ``declared`` evidence may produce a state
# other than ``unknown``; file extensions or directory layout never do.
IMPLEMENTATION_CODES = (
    "unknown", "native-canonical", "host-canonical", "native-shadow",
    "bridge-adapter", "experimental", "migration-incomplete",
)
IMPLEMENTATION_STATES = frozenset(IMPLEMENTATION_CODES)


def normalize_lifecycle(value: Any) -> dict[str, str]:
    """Return ``{"lifecycle", "reason"}`` for a declared lifecycle value."""
    if isinstance(value, str) and value in KNOWN_LIFECYCLES:
        code = LIFECYCLE_CODES.index(value)
        native = native_policy("lifecycle", code)
        state = LIFECYCLE_CODES[code if native is None else native]
        return {"lifecycle": state, "reason": "declared"}
    if isinstance(value, str) and value:
        return {"lifecycle": "unknown", "reason": f"unrecognized lifecycle: {value}"}
    return {"lifecycle": "unknown", "reason": "no lifecycle declared"}


def authority_note(authority_class: Any) -> dict[str, str]:
    """Split authority class from maturity: never imply one from the other."""
    if isinstance(authority_class, str) and authority_class:
        return {"authority_class": authority_class, "reason": "declared"}
    return {"authority_class": "unknown", "reason": "no authority class declared"}


def maturity_note(maturity: Any) -> dict[str, str]:
    """Maturity is descriptive only; it grants nothing."""
    if isinstance(maturity, str) and maturity:
        return {"maturity": maturity, "reason": "declared"}
    return {"maturity": "unknown", "reason": "no maturity declared"}


def classify_implementation(evidence: Any) -> dict[str, str]:
    """Classify implementation state from declared evidence only.

    ``evidence`` is a mapping of declaration name -> truthy detail, or a
    pre-classified state string from an owning record.  Absence of evidence
    is ``unknown``, never a passing or failing state.
    """
    if isinstance(evidence, str) and evidence in IMPLEMENTATION_STATES:
        code = IMPLEMENTATION_CODES.index(evidence)
        native = native_policy("implementation", code)
        state = IMPLEMENTATION_CODES[code if native is None else native]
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
    if isinstance(record, dict):
        verdict = record.get("verdict", record.get("status"))
        code = 1 if verdict == "PASS" else 2 if verdict == "FAIL" else 0
        native = native_policy("verification", code)
        state = ("UNKNOWN", "PASS", "FAIL")[code if native is None else native]
        if state in ("PASS", "FAIL"):
            return {"state": state, "reason": "declared by owning verifier"}
        if verdict == "UNKNOWN":
            return {"state": "UNKNOWN", "reason": str(record.get("reason", "declared unknown"))}
        if "checks" in record or "surface" in record:
            return {"state": "UNKNOWN", "reason": "declaration without result feed"}
    return {"state": "UNKNOWN", "reason": "no verification evidence"}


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
    native = native_policy("freshness", readable, total)
    code = (0 if readable == 0 else 2 if readable == total else 1) if native is None else native
    if code == 2:
        return {"status": "complete",
                "reason": f"all {total} declared sources readable"}
    if code == 0:
        return {"status": "unavailable", "reason": "no declared source readable"}
    if code != 1:
        raise ValueError("invalid MNCS freshness classification")
    return {"status": "partial",
            "reason": f"{readable} of {total} declared sources readable"}


def stable_key(value: Any) -> str:
    """Best-effort stable identity fragment for sorting mixed records."""
    if isinstance(value, dict):
        for field in ("id", "identity", "contract_identity", "capability"):
            candidate = value.get(field)
            if isinstance(candidate, str) and candidate:
                return candidate
        return ""
    return value if isinstance(value, str) else ""
