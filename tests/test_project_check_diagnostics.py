from __future__ import annotations

import importlib.util
import subprocess
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "mncs-project-check.py"
SPEC = importlib.util.spec_from_file_location("mncs_project_check", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
PROJECT_CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROJECT_CHECK)


class ProjectCheckDiagnosticsTests(unittest.TestCase):
    def test_unit_failure_summary_keeps_test_names_and_assertion(self) -> None:
        completed = subprocess.CompletedProcess(
            args=["python", "-m", "unittest"],
            returncode=1,
            stdout=(
                "FAIL: test_manifest_resolution (tests.test_registry.RegistryTests)\n"
                "AssertionError: pinned snapshot was used\n"
            ),
            stderr="FAILED (failures=1, skipped=2)\n",
        )

        detail = PROJECT_CHECK.failure_detail("unit suite", completed)

        self.assertIn("test_manifest_resolution", detail)
        self.assertIn("pinned snapshot was used", detail)


if __name__ == "__main__":
    unittest.main()
