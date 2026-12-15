from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WorkflowPublicationTests(unittest.TestCase):
    def test_badge_updates_use_a_protected_pr_and_dispatched_checks(self) -> None:
        workflow = (ROOT / ".github/workflows/mncs-family.yml").read_text(encoding="utf-8")
        self.assertIn("pull-requests: write", workflow)
        self.assertIn("actions: write", workflow)
        self.assertIn("gh pr create", workflow)
        self.assertIn('gh workflow run ci.yml --repo "$GITHUB_REPOSITORY" --ref "$branch"', workflow)
        self.assertIn('gh workflow run mncs-family.yml --repo "$GITHUB_REPOSITORY" --ref "$branch"', workflow)
        self.assertIn('gh pr merge "$pull_request" --repo "$GITHUB_REPOSITORY" --auto --squash', workflow)
        self.assertNotIn("git push origin HEAD:main", workflow)

    def test_atlas_ci_accepts_explicit_check_runs_for_automation_prs(self) -> None:
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn("  workflow_dispatch:", workflow)

    def test_finalizer_ignores_non_journal_workflow_runs(self) -> None:
        workflow = (ROOT / ".github/workflows/journal-maintainer-finalizer.yml").read_text(encoding="utf-8")
        self.assertIn("github.event.workflow_run.conclusion == 'success'", workflow)
        self.assertIn("startsWith(github.event.workflow_run.head_branch, 'journal/maintainer/')", workflow)


if __name__ == "__main__":
    unittest.main()
