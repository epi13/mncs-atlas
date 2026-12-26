"""Native scalar policy boundary and cross-route equivalence."""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from projector import rules
from projector.discover import discover
from projector.native_policy import native_policy
from projector.project import project


POLICY_CASES = {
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


class NativePolicyTests(unittest.TestCase):
    def test_selected_unavailable_runtime_fails_closed(self):
        with patch.dict(os.environ, {"MNCS_ATLAS_NATIVE_RULES": "/missing/mncs"}):
            with self.assertRaisesRegex(RuntimeError, "runtime unavailable"):
                rules.freshness_state(["present"])

    @unittest.skipUnless(os.environ.get("MNCS_ATLAS_NATIVE_RULES"),
                         "explicit compatible MNCS runtime required")
    def test_native_policy_boundaries(self):
        for function, rows in POLICY_CASES.items():
            for arguments, expected in rows:
                with self.subTest(function=function, arguments=arguments):
                    self.assertEqual(native_policy(function, *arguments), expected)

    @unittest.skipUnless(os.environ.get("MNCS_ATLAS_NATIVE_RULES"),
                         "explicit compatible MNCS runtime required")
    def test_projection_matches_offline_route(self):
        bundle = discover()
        native = project(bundle)
        with patch.dict(os.environ, {"MNCS_ATLAS_NATIVE_RULES": ""}):
            offline = project(bundle)
        self.assertEqual(native, offline)


if __name__ == "__main__":
    unittest.main()
