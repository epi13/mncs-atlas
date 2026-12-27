"""Native scalar policy boundary and cross-route equivalence."""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from projector import rules
from projector.discover import discover
from projector.native_policy import PLAN, native_policy
from projector.project import project
from tests.projection_cases import POLICY_CASES


class NativePolicyTests(unittest.TestCase):
    def test_publication_decisions(self):
        from itertools import product
        from projector.native_policy import binary_decision

        for facts in product((False, True), repeat=5):
            scoped, valid, changed, publish, attached = facts
            expected = 0
            if scoped and valid:
                if not changed:
                    expected = 1
                elif not publish:
                    expected = 2
                elif attached:
                    expected = 3
            self.assertEqual(binary_decision("publication", *facts), expected, facts)

    def test_reason_precedence(self):
        for code, expected in [(None, "declaration without result feed"),
                               ("UNKNOWN", "owner unavailable"),
                               ("PASS", "declared by owning verifier"),
                               ("FAIL", "declared by owning verifier"),
                               ("future", "declaration without result feed")]:
            result = rules.verification_state({"verdict": code, "surface": "x",
                                               "reason": "owner unavailable"})
            self.assertEqual(result["reason"], expected)
            self.assertEqual(result["state"], code if code in ("PASS", "FAIL") else "UNKNOWN")

    def test_offline_vocabulary_and_pressure_boundary(self):
        self.assertEqual(PLAN["pressure_limit"], 100)
        self.assertEqual(PLAN["journal_limit"], 604799000000)
        for label in PLAN["lifecycles"].split():
            self.assertEqual(rules.normalize_lifecycle(label)["lifecycle"], label)
        for label in PLAN["implementations"].split():
            self.assertEqual(rules.classify_implementation(label)["state"], label)
        self.assertEqual(rules.stable_key({"contract_identity": "later", "id": "first"}), "first")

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
            offline = project(discover())
        self.assertEqual(native, offline)


if __name__ == "__main__":
    unittest.main()
