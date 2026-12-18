from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class WorkflowPublicationTests(unittest.TestCase):
    def test_journal_dry_run_uses_read_only_workflow_token_without_weakening_scheduled_gate(
        self,
    ) -> None:
        workflow = (ROOT / ".github/workflows/journal-maintainer.yml").read_text(
            encoding="utf-8",
        )
        invocation = workflow.split("      - name: Run Journal Maintainer\n", 1)[1].split(
            "      - name: Record no-op / provenance in the job summary\n", 1
        )[0]

        self.assertIn(
            "MNCS_JOURNAL_READ_TOKEN: ${{ steps.family-read-token.outputs.token || secrets.MNCS_JOURNAL_READ_TOKEN || (github.event_name == 'workflow_dispatch' && inputs.dry_run && github.token) || '' }}",
            invocation,
        )
        self.assertIn(
            'if [ "${GITHUB_EVENT_NAME}" = "schedule" ] '
            '|| [ "${{ inputs.dry_run }}" = "false" ]; then',
            invocation,
        )
        self.assertIn(
            'test -n "$MNCS_JOURNAL_READ_TOKEN" || { echo '
            '"MNCS_JOURNAL_READ_TOKEN is required for complete family evidence collection"; exit 1; }',
            invocation,
        )
        self.assertIn(
            'test -n "$MNCS_JOURNAL_APP_TOKEN" || { echo '
            '"MNCS_JOURNAL_APP_TOKEN is required for unattended PR creation"; exit 1; }',
            invocation,
        )

    def test_badge_updates_use_a_scoped_app_token_and_protected_pr(self) -> None:
        workflow = (ROOT / ".github/workflows/mncs-family.yml").read_text(encoding="utf-8")
        self.assertIn("actions/create-github-app-token@f418cff399f7aef4c2f0ad47e25ca7a6abbdd6fc", workflow)
        self.assertIn("MNCS_JOURNAL_APP_ID", workflow)
        self.assertIn("MNCS_JOURNAL_APP_PRIVATE_KEY", workflow)
        self.assertIn("repositories: mncs-atlas", workflow)
        self.assertIn("permission-contents: write", workflow)
        self.assertIn("permission-pull-requests: write", workflow)
        self.assertIn("token: ${{ steps.badge-app-token.outputs.token }}", workflow)
        self.assertIn("GH_TOKEN: ${{ steps.badge-app-token.outputs.token }}", workflow)
        self.assertIn("gh pr create", workflow)
        self.assertIn('gh pr merge "$pull_request" --repo "$GITHUB_REPOSITORY" --auto --squash', workflow)
        self.assertIn("headRefOid", workflow)
        self.assertIn("statusCheckRollup", workflow)
        self.assertIn("'site-integrity' 'wasm-reproducibility' 'mncs / family-verify'", workflow)
        self.assertIn("deadline=$((SECONDS + 900))", workflow)
        self.assertIn("Required check '$check_name' concluded", workflow)
        self.assertNotIn("actions: write", workflow)
        self.assertNotIn("github.token", workflow)
        self.assertNotIn("gh workflow run", workflow)
        self.assertNotIn("--force", workflow)
        self.assertNotIn("git push origin HEAD:main", workflow)

    def test_badge_pr_checks_use_normal_pull_request_events(self) -> None:
        family = (ROOT / ".github/workflows/mncs-family.yml").read_text(encoding="utf-8")
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn("  pull_request:", family)
        self.assertIn("  pull_request:", ci)
        self.assertNotIn("workflow_dispatch:", family)
        self.assertNotIn("workflow_dispatch:", ci)

    def test_finalizer_ignores_non_journal_workflow_runs(self) -> None:
        workflow = (ROOT / ".github/workflows/journal-maintainer-finalizer.yml").read_text(encoding="utf-8")
        self.assertIn("github.event.workflow_run.event == 'pull_request'", workflow)
        self.assertIn("startsWith(github.event.workflow_run.head_branch, 'journal/maintainer/')", workflow)

    def test_failed_journal_ci_still_gets_an_explicit_finalizer_decision(self) -> None:
        workflow = (ROOT / ".github/workflows/journal-maintainer-finalizer.yml").read_text(encoding="utf-8")
        guard = workflow.split("  finalize:\n    if:", 1)[1].split("\n    runs-on:", 1)[0]
        self.assertNotIn("workflow_run.conclusion", guard)
        self.assertIn('python -m journal_maintainer finalize --pr-number "$number" --expected-head-sha "$exact_sha" --json', workflow)
        self.assertIn('if [ "$status" -eq 3 ]; then', workflow)
        self.assertIn("was evaluated and remains ineligible for automatic promotion", workflow)

    def test_pages_deployment_uses_attempt_specific_artifact_names(self) -> None:
        workflow = (ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8")
        self.assertIn("name: github-pages-${{ github.run_attempt }}", workflow)
        self.assertIn("artifact_name: github-pages-${{ github.run_attempt }}", workflow)


if __name__ == "__main__":
    unittest.main()
