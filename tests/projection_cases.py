"""Scalar ABI fixtures shared by compilation and execution tests."""

UNIT = 1 << 32
POLICY_CASES = {
    "card_enabled": [((7, 1), 1), ((7, -2), 0), ((8, -2), 1), ((8, 8), 1), ((9, 3), 0)],
    "json_scalar": [((0, 92), UNIT), ((UNIT, 110), 10), ((UNIT, 117), 2 * UNIT),
                    ((UNIT, 120), -1), ((2 * UNIT, 71), -1), ((0, 34), -1),
                    ((5 * UNIT + 0xD80, 48), 6 * UNIT), ((5 * UNIT + 0xDC0, 48), -1),
                    ((6 * UNIT, 92), 7 * UNIT), ((7 * UNIT, 117), 8 * UNIT),
                    ((11 * UNIT + 0xDE0, 48), 0x10200), ((11 * UNIT + 0xDBF, 70), -1)],
    "render_valid": [((1, 4), 1), ((2, 1), 1), ((2, 2), 1), ((2, 3), 0),
                     ((3, 3), 1), ((4, 5), 1), ((8, 9), 1), ((8, 8), 0), ((9, 10), 0)],
    "publication": [((0, 1, 1, 1, 1), 0), ((1, 0, 1, 1, 1), 0),
                    ((1, 1, 0, 1, 1), 1), ((1, 1, 1, 0, 0), 2),
                    ((1, 1, 1, 1, 0), 0), ((1, 1, 1, 1, 1), 3)],
    "manifest": [((0, 0, 0), 0), ((1, 0, 0), 1), ((1, 1, 0), 2), ((1, 1, 1), 3)],
    "claim": [((0, 5), 0), ((0, 6), 0), ((1, 6), 1), ((0, 1), 1), ((6, 0), 0)],
    "source_valid": [((0, 0), 1), ((1, 1), 1), ((2, 0), 0), ((2, 1), 1), ((3, 1), 0)],
    "report_count": [((2, 101, 100, 1), 101), ((2, 101, 101, 0), -1),
                     ((0, 101, 100, 1), -1), ((1, 101, 101, 0), 101)],
    "project_flags": [((1, 1, 1, 1), 7), ((0, 0, 0, 0), 8), ((1, 0, 0, 0), 9)],
    "metric": [((0, 0, 0), 0), ((3, 2, 0), -1), ((2, 3, 0), -1),
               ((101, 100, 1), 101), ((100, 100, 1), -1), ((101, 99, 1), -1)],
    "visible": [((1, -1, 1), 1), ((1, 0, 1), 0), ((1, 1, 0), 0),
                ((8, 0, 1), 1), ((2, 2, 1), 1)],
    "badge": [((i,), value) for i, value in enumerate([1, 3, 0, 0, 0, 2, 2, 2, 4, 0])],
    "verification_reason": [((i // 2, i % 2), value)
                            for i, value in enumerate([2, 2, 1, 1, 1, 1, 0, 3])],
    "freshness": [((0, 0), 0), ((0, 3), 0), ((1, 3), 1),
                  ((3, 3), 2), ((4, 3), 0), ((-1, 3), 0)],
    "verification": [((code,), code if code in (1, 2) else 0)
                     for code in range(-1, 5)],
    "lifecycle": [((code,), code if 1 <= code <= 7 else 0)
                  for code in range(-1, 10)],
    "implementation": [((code,), code if 1 <= code <= 6 else 0)
                       for code in range(-1, 9)],
    "journal_window": [((-1,), -1), ((0,), 0), ((1,), 1),
                       ((604798999999,), 604798999999),
                       ((604799000000,), 604799000000),
                       ((604799000001,), 604799000000)],
}

def policy_corpus():
    def integer(value):
        return {"integer": {"value": value, "type": {"bits": 64, "signed": True}}}

    cases = []
    for function, rows in POLICY_CASES.items():
        for index, (arguments, expected) in enumerate(rows):
            cases.append({
                "id": f"{function}-{index}",
                "request": {
                    "schema_version": "0.1",
                    "target": {"module": "mncs_atlas.projection_policy", "function": function},
                    "arguments": [integer(argument) for argument in arguments],
                    "step_budget": 4096,
                },
                "expected": [integer(expected)],
                "expected_status": "returned",
            })
    return {"schema_version": "0.1", "name": "atlas-projection-policy-v1", "cases": cases}
