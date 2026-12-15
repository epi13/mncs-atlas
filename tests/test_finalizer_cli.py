from __future__ import annotations

import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from journal_maintainer.cli import main
from journal_maintainer.models import AutoMergeEligibility, PathCheckResult


class FinalizerCliTests(unittest.TestCase):
    def test_missing_app_token_is_an_operational_failure(self) -> None:
        with patch("journal_maintainer.cli.load_config", return_value=SimpleNamespace(github_app_token=None)):
            with patch.dict(os.environ, {"MNCS_JOURNAL_APP_TOKEN": "", "MNCS_JOURNAL_GITHUB_APP_TOKEN": ""}):
                self.assertEqual(main(["--root", ".", "finalize", "--pr-number", "1", "--json"]), 2)

    def test_auto_merge_mutation_failure_is_not_reported_as_success(self) -> None:
        config = SimpleNamespace(
            github_app_token="opaque-test-token",
            github_api="https://api.github.com",
            user_agent="tests",
            owner="epi13",
            atlas_repo="mncs-atlas",
        )
        pull = {
            "number": 1,
            "node_id": "PR_test",
            "title": "journal entry",
            "body": "old body",
            "base": {"sha": "base"},
            "head": {"sha": "head"},
        }
        calls = []

        class Client:
            def __init__(self, *_args, **_kwargs): pass
            def get_pull(self, *_args, **_kwargs): return pull
            def pull_status(self, *_args, **_kwargs): return pull
            def enable_auto_merge(self, *_args, **_kwargs):
                calls.append("enable-auto-merge")
                return False, "GitHub rejected auto-merge"
            def update_pull_request(self, _owner, _repo, _number, *, title, body):
                calls.append(("record-decision", body))
                return {"number": 1}

        with patch("journal_maintainer.cli.load_config", return_value=config):
            with patch("journal_maintainer.github_client.GitHubClient", Client):
                with patch("journal_maintainer.cli.check_changed_paths", return_value=PathCheckResult(True, [], [], [])):
                    with patch("journal_maintainer.cli.evaluate_github_promotion", return_value=AutoMergeEligibility(True, [])):
                        self.assertEqual(main(["--root", ".", "finalize", "--pr-number", "1", "--json"]), 2)
        self.assertEqual(calls[0][0], "record-decision")
        self.assertIn("Automatic promotion eligible: `True`", calls[0][1])
        self.assertEqual(calls[1], "enable-auto-merge")
        self.assertEqual(calls[2][0], "record-decision")
        self.assertIn("Auto-merge request result: failed", calls[2][1])


if __name__ == "__main__":
    unittest.main()
