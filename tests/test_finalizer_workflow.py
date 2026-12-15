from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class FinalizerWorkflowTests(unittest.TestCase):
    def test_finalizer_avoids_public_pull_request_target_policy(self) -> None:
        workflow = (ROOT / ".github/workflows/journal-maintainer-finalizer.yml").read_text(encoding="utf-8")
        self.assertNotIn("pull_request_target", workflow)
        self.assertIn('workflows: ["Atlas CI", "mncs-family"]', workflow)

    def test_finalizer_is_exact_head_and_does_not_mask_failures(self) -> None:
        workflow = (ROOT / ".github/workflows/journal-maintainer-finalizer.yml").read_text(encoding="utf-8")
        self.assertIn("headRefOid", workflow)
        self.assertIn('git fetch --no-tags origin "refs/pull/$number/head"', workflow)
        self.assertIn('fetched_sha=$(git rev-parse FETCH_HEAD)', workflow)
        self.assertIn("--expected-head-sha", workflow)
        self.assertNotIn("|| true", workflow)
        self.assertIn("MNCS_JOURNAL_APP_TOKEN is absent", workflow)
        self.assertIn('exit 1;', workflow)
        self.assertIn("steps.app-token.outputs.app-slug", workflow)


if __name__ == "__main__":
    unittest.main()
