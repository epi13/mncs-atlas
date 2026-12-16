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
        self.assertIn('cron: "17 23 * * *"', workflow)
        self.assertIn("1000-result bound; completeness is unknown", workflow)
        self.assertNotIn("|| true", workflow)
        self.assertIn("MNCS_JOURNAL_APP_TOKEN is absent", workflow)
        self.assertIn('exit 1;', workflow)
        self.assertIn("steps.app-token.outputs.app-slug", workflow)

    def test_producer_uses_catalog_derived_read_token_and_atlas_writer_token(self) -> None:
        workflow = (ROOT / ".github/workflows/journal-maintainer.yml").read_text(encoding="utf-8")
        self.assertIn("load_family_projects", workflow)
        self.assertIn("id: family-read-token", workflow)
        self.assertIn("permission-contents: read", workflow)
        self.assertIn("permission-pull-requests: read", workflow)
        self.assertIn("MNCS_JOURNAL_READ_TOKEN:", workflow)
        self.assertIn("MNCS_JOURNAL_APP_TOKEN:", workflow)
        self.assertIn("MNCS_JOURNAL_READ_TOKEN is required", workflow)


if __name__ == "__main__":
    unittest.main()
