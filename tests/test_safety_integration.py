from __future__ import annotations

import json
import subprocess
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlparse

from journal_maintainer.editorial import synthesize
from journal_maintainer.evidence.github import gather_github
from journal_maintainer.github_client import GitHubClient
from journal_maintainer.gitops import evaluate_auto_merge, evaluate_github_promotion
from journal_maintainer.http import HttpError
from journal_maintainer.models import CoveredInterval, FamilyProject, PathCheckResult
from journal_maintainer.paths import check_diff


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True)
    return result.stdout.strip()


def _repo(root: Path) -> tuple[Path, str]:
    root.mkdir(parents=True)
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "tests@example.invalid")
    _git(root, "config", "user.name", "tests")
    (root / "site/journal").mkdir(parents=True)
    baseline = _journal_html(12, "2026-08-13", "2026-08-20")
    (root / "site/journal/2026-08-20-old-entry.html").write_text(baseline, encoding="utf-8")
    (root / "site/journal/index.html").write_text("old index", encoding="utf-8")
    (root / "site/sitemap.xml").write_text("old sitemap", encoding="utf-8")
    (root / "journal").mkdir()
    (root / "journal/2026-08-20-old-entry.html").write_text("old", encoding="utf-8")
    (root / "journal/index.html").write_text("old index", encoding="utf-8")
    (root / "sitemap.xml").write_text("old sitemap", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "base")
    return root, _git(root, "rev-parse", "HEAD")


def _journal_html(number: int, start: str, end: str) -> str:
    return (
        "<!doctype html><html><head>"
        f'<meta name="mncs:journal-number" content="{number:03d}">'
        f'<meta name="mncs:covered-start" content="{start}">'
        f'<meta name="mncs:covered-end" content="{end}">'
        "</head><body>entry</body></html>\n"
    )


def _add_entries(root: Path, entries: list[tuple[int, str, str]]) -> None:
    for number, start, end in entries:
        filename = f"{end}-entry-{number:03d}.html"
        html = _journal_html(number, start, end)
        (root / "site/journal" / filename).write_text(html, encoding="utf-8")
        (root / "journal" / filename).write_text(html, encoding="utf-8")
    for relative in ("site/journal/index.html", "journal/index.html", "site/sitemap.xml", "sitemap.xml"):
        (root / relative).write_text("updated", encoding="utf-8")


class SafetyIntegrationTests(unittest.TestCase):
    def test_clean_checkout_detects_committed_unauthorized_pr_diff(self) -> None:
        with TemporaryDirectory() as tmp:
            root, base = _repo(Path(tmp) / "repo")
            (root / "README.md").write_text("unauthorized", encoding="utf-8")
            _git(root, "add", "README.md")
            _git(root, "commit", "-qm", "forged")
            result = check_diff(root, base=base, head="HEAD")
            self.assertFalse(result.allowed)
            self.assertIn("README.md", result.unexpected)

    def test_old_entry_modification_and_deletion_are_rejected(self) -> None:
        with TemporaryDirectory() as tmp:
            root, base = _repo(Path(tmp) / "repo")
            (root / "site/journal/2026-08-20-old-entry.html").write_text("rewritten", encoding="utf-8")
            (root / "journal/2026-08-20-old-entry.html").unlink()
            _git(root, "add", "-A")
            _git(root, "commit", "-qm", "historical correction")
            result = check_diff(root, base=base)
            self.assertFalse(result.append_only)
            self.assertTrue(any("historical journal article" in error for error in result.history_errors))

    def test_one_new_entry_index_sitemap_and_mirror_is_accepted(self) -> None:
        with TemporaryDirectory() as tmp:
            root, base = _repo(Path(tmp) / "repo")
            _add_entries(root, [(13, "2026-08-21", "2026-08-21")])
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "routine journal")
            result = check_diff(root, base=base)
            self.assertTrue(result.allowed, result.history_errors)

    def test_four_missed_periods_reconcile_in_one_append_only_backlog_pr(self) -> None:
        with TemporaryDirectory() as tmp:
            root, base = _repo(Path(tmp) / "repo")
            _add_entries(root, [
                (13, "2026-08-21", "2026-08-27"),
                (14, "2026-08-28", "2026-09-03"),
                (15, "2026-09-04", "2026-09-10"),
                (16, "2026-09-11", "2026-09-17"),
            ])
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "reconcile four missed journal periods")
            result = check_diff(root, base=base)
            self.assertTrue(result.allowed, result.history_errors)

    def test_backlog_recovery_rejects_a_gap_between_periods(self) -> None:
        with TemporaryDirectory() as tmp:
            root, base = _repo(Path(tmp) / "repo")
            _add_entries(root, [
                (13, "2026-08-21", "2026-08-27"),
                (14, "2026-08-29", "2026-09-03"),
            ])
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "gapped journal recovery")
            result = check_diff(root, base=base)
            self.assertFalse(result.allowed)
            self.assertTrue(any("contiguous and non-overlapping" in error for error in result.history_errors))

    def test_backlog_recovery_is_bounded_to_sixteen_entries(self) -> None:
        with TemporaryDirectory() as tmp:
            root, base = _repo(Path(tmp) / "repo")
            entries: list[tuple[int, str, str]] = []
            start = date(2026, 8, 21)
            for number in range(13, 30):
                end = start + timedelta(days=6)
                entries.append((number, start.isoformat(), end.isoformat()))
                start = end + timedelta(days=1)
            _add_entries(root, entries)
            _git(root, "add", ".")
            _git(root, "commit", "-qm", "oversized journal recovery")
            result = check_diff(root, base=base)
            self.assertFalse(result.allowed)
            self.assertTrue(any("bounded to 16 new articles" in error for error in result.history_errors))

    def test_unknown_mergeability_and_changed_head_block_promotion(self) -> None:
        path = PathCheckResult(True, [], [], [])
        result = evaluate_auto_merge(
            originated_from_maintainer=True,
            path_check=path,
            validation_ok=True,
            ambiguity=False,
            mergeable_state=None,
            reviews_request_changes=False,
            repo_allows_auto_merge=True,
            human_hold=False,
            required_checks_ok=None,
            head_sha="new",
            evaluated_head_sha="old",
        )
        self.assertFalse(result.eligible)
        self.assertTrue(any("UNKNOWN" in reason for reason in result.reasons))
        self.assertTrue(any("head SHA" in reason for reason in result.reasons))

    def test_editor_draft_requires_real_editor_and_bundle(self) -> None:
        interval = CoveredInterval(
            datetime(2026, 8, 21, tzinfo=timezone.utc),
            datetime(2026, 8, 21, 23, 59, tzinfo=timezone.utc),
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "draft.json"
            path.write_text(json.dumps({"title": "fake", "sections": []}), encoding="utf-8")
            with self.assertRaises(ValueError):
                synthesize(items=[], sources=[], covered=interval, previous=None, existing_entries=[], published=interval.end_date, synthesizer="editor-draft", draft_file=path, evidence_bundle_id="eb-test")

    def test_total_github_outage_is_unavailable_but_partial_is_explicit(self) -> None:
        interval = CoveredInterval(datetime(2026, 8, 21, tzinfo=timezone.utc), datetime(2026, 8, 21, 23, 59, tzinfo=timezone.utc))
        project = FamilyProject("p", "p", "https://github.com/o/r", "o", "r", "role")

        class Outage:
            def __getattr__(self, _name):
                def fail(*_args, **_kwargs):
                    raise HttpError("HTTP_ERROR", "HTTP 503", status=503)
                return fail

        total = gather_github(Outage(), [project], interval)
        self.assertEqual(total.status.value, "unavailable")
        self.assertEqual(total.repository_statuses["o/r"].value, "unavailable")

        class Partial(Outage):
            def list_issue_activity(self, *_args, **_kwargs): return []
            def list_commits(self, *_args, **_kwargs): return []
            def list_releases(self, *_args, **_kwargs): raise HttpError("HTTP_ERROR", "HTTP 503", status=503)

        partial = gather_github(Partial(), [project], interval)
        self.assertEqual(partial.status.value, "partial")
        self.assertEqual(partial.repository_statuses["o/r"].value, "partial")

    def test_pull_file_retrieval_failure_downgrades_repository_completeness(self) -> None:
        interval = CoveredInterval(datetime(2026, 8, 21, tzinfo=timezone.utc), datetime(2026, 8, 21, 23, 59, tzinfo=timezone.utc))
        project = FamilyProject("p", "p", "https://github.com/o/r", "o", "r", "role")

        class FileFailure:
            def list_issue_activity(self, *_args, **_kwargs):
                return [{
                    "number": 3,
                    "title": "Implement a substantive feature",
                    "body": "bounded implementation",
                    "state": "closed",
                    "created_at": "2026-08-21T10:00:00Z",
                    "updated_at": "2026-08-21T12:00:00Z",
                    "closed_at": "2026-08-21T12:00:00Z",
                    "pull_request": {"url": "https://api.github.com/repos/o/r/pulls/3"},
                    "html_url": "https://github.com/o/r/pull/3",
                    "labels": [],
                }]

            def get_pull(self, *_args, **_kwargs):
                return {
                    "number": 3,
                    "title": "Implement a substantive feature",
                    "body": "bounded implementation",
                    "state": "closed",
                    "merged_at": "2026-08-21T12:00:00Z",
                    "html_url": "https://github.com/o/r/pull/3",
                    "labels": [],
                }

            def list_commits(self, *_args, **_kwargs): return []
            def list_releases(self, *_args, **_kwargs): return []
            def pull_file_details(self, *_args, **_kwargs):
                raise HttpError("HTTP_ERROR", "HTTP 403", status=403)

        result = gather_github(FileFailure(), [project], interval)
        self.assertEqual(result.status.value, "partial")
        self.assertEqual(result.repository_statuses["o/r"].value, "partial")
        self.assertIn("pull files", result.detail or "")

    def test_malformed_pull_detail_downgrades_repository_completeness(self) -> None:
        interval = CoveredInterval(datetime(2026, 8, 21, tzinfo=timezone.utc), datetime(2026, 8, 21, 23, 59, tzinfo=timezone.utc))
        project = FamilyProject("p", "p", "https://github.com/o/r", "o", "r", "role")

        class MissingMergeField:
            def list_issue_activity(self, *_args, **_kwargs):
                return [{
                    "number": 8,
                    "title": "Close a substantive pull request",
                    "state": "closed",
                    "created_at": "2026-08-20T10:00:00Z",
                    "updated_at": "2026-08-21T12:00:00Z",
                    "closed_at": "2026-08-21T12:00:00Z",
                    "pull_request": {"url": "https://api.github.com/repos/o/r/pulls/8"},
                }]

            def get_pull(self, *_args, **_kwargs): return {"number": 8, "state": "closed"}
            def list_commits(self, *_args, **_kwargs): return []
            def list_releases(self, *_args, **_kwargs): return []

        result = gather_github(MissingMergeField(), [project], interval)
        self.assertEqual(result.status.value, "partial")
        self.assertEqual(result.repository_statuses["o/r"].value, "partial")
        self.assertIn("pull details", result.detail or "")

    def test_issue_activity_paginates_past_old_history_page_cap(self) -> None:
        seen_pages: list[str] = []
        seen_since: list[str] = []

        def fetcher(url, **_kwargs):
            query = parse_qs(urlparse(url).query)
            page = query.get("page", ["1"])[0]
            seen_pages.append(page)
            seen_since.extend(query.get("since", []))
            if page == "6":
                return [{"id": 501}]
            return [{"id": (int(page) - 1) * 100 + offset} for offset in range(100)]

        client = GitHubClient("token", fetcher=fetcher)
        boundary = datetime(2026, 11, 17, tzinfo=timezone.utc)
        records = client.list_issue_activity("o", "r", since=boundary)

        self.assertEqual(len(records), 501)
        self.assertEqual(seen_pages, ["1", "2", "3", "4", "5", "6"])
        self.assertEqual(set(seen_since), {"2026-11-17T00:00:00Z"})

    def test_journal_backlog_prs_do_not_become_period_history(self) -> None:
        interval = CoveredInterval(datetime(2026, 8, 21, tzinfo=timezone.utc), datetime(2026, 8, 21, 23, 59, tzinfo=timezone.utc))
        project = FamilyProject("atlas", "Atlas", "https://github.com/epi13/mncs-atlas", "epi13", "mncs-atlas", "family-orientation")

        class JournalBacklog:
            def list_issue_activity(self, *_args, **_kwargs):
                return [{
                    "number": 42,
                    "title": "journal: an old period remains open",
                    "body": "publication backlog",
                    "state": "open",
                    "created_at": "2026-08-21T10:00:00Z",
                    "updated_at": "2026-08-21T12:00:00Z",
                    "pull_request": {"url": "https://api.github.com/repos/epi13/mncs-atlas/pulls/42"},
                }]

            def list_commits(self, *_args, **_kwargs): return []
            def list_releases(self, *_args, **_kwargs): return []

        result = gather_github(JournalBacklog(), [project], interval)
        self.assertEqual(result.status.value, "empty")
        self.assertEqual(result.items, [])

    def test_requested_changes_and_hold_block_current_head(self) -> None:
        class Client:
            def pull_status(self, *_args, **_kwargs):
                return {"number": 1, "state": "open", "draft": False, "base": {"ref": "main", "sha": "base"}, "head": {"sha": "abc", "ref": "journal/maintainer/x", "repo": {"full_name": "o/r"}}, "user": {"login": "maintainer[bot]", "type": "Bot"}, "labels": [{"name": "journal-maintainer"}, {"name": "human-hold"}], "mergeable_state": "clean"}
            def pull_reviews(self, *_args, **_kwargs): return [{"state": "CHANGES_REQUESTED"}]
            def check_runs(self, *_args, **_kwargs): return [{"status": "completed", "conclusion": "success"}]
            def combined_status(self, *_args, **_kwargs): return {"state": "success", "statuses": [{"context": "Atlas CI / site-integrity"}]}
            def branch_protection(self, *_args, **_kwargs): return {"required_status_checks": {"contexts": ["Atlas CI / site-integrity"]}}
            def repo_settings(self, *_args, **_kwargs): return {"allow_auto_merge": True}

        class Config:
            owner = "o"; atlas_repo = "r"; github_app_slug = "maintainer"

        pull = {"number": 1, "base": {"sha": "base"}, "head": {"sha": "abc"}}
        result = evaluate_github_promotion(Client(), Config(), pull, path_check=PathCheckResult(True, [], [], []), validation_ok=True, ambiguity=False)
        self.assertFalse(result.eligible)
        self.assertTrue(any("requested changes" in reason for reason in result.reasons))
        self.assertTrue(any("human hold" in reason for reason in result.reasons))

    def test_missing_or_pending_required_checks_block_promotion(self) -> None:
        class Client:
            def pull_status(self, *_args, **_kwargs):
                return {"number": 1, "state": "open", "draft": False, "base": {"ref": "main", "sha": "base"}, "head": {"sha": "abc", "ref": "journal/maintainer/x", "repo": {"full_name": "o/r"}}, "user": {"login": "maintainer[bot]", "type": "Bot"}, "labels": [{"name": "journal-maintainer"}], "mergeable_state": "clean"}
            def pull_reviews(self, *_args, **_kwargs): return []
            def check_runs(self, *_args, **_kwargs): return [{"name": "Atlas CI / site-integrity", "status": "in_progress", "conclusion": None}]
            def combined_status(self, *_args, **_kwargs): return {"state": "pending", "statuses": []}
            def branch_protection(self, *_args, **_kwargs): return {"required_status_checks": {"contexts": ["Atlas CI / site-integrity"]}}
            def repo_settings(self, *_args, **_kwargs): return {"allow_auto_merge": True}

        class Config:
            owner = "o"; atlas_repo = "r"; base_branch = "main"; github_app_slug = "maintainer"

        pull = {"number": 1, "base": {"sha": "base"}, "head": {"sha": "abc"}}
        result = evaluate_github_promotion(Client(), Config(), pull, path_check=PathCheckResult(True, [], [], []), validation_ok=True, ambiguity=False)
        self.assertFalse(result.eligible)
        self.assertTrue(any("required Atlas checks" in reason for reason in result.reasons))

    def test_maintainer_label_and_branch_do_not_forge_app_provenance(self) -> None:
        from journal_maintainer.gitops import verify_maintainer_provenance
        pull = {"head": {"sha": "abc", "ref": "journal/maintainer/forged", "repo": {"full_name": "o/r"}}, "user": {"login": "human"}}
        self.assertFalse(verify_maintainer_provenance(pull, owner="o", repo="r", branch="journal/maintainer/forged"))

    def test_arbitrary_bot_cannot_stand_in_for_the_journal_app(self) -> None:
        from journal_maintainer.gitops import verify_maintainer_provenance

        pull = {
            "head": {"sha": "abc", "ref": "journal/maintainer/x", "repo": {"full_name": "o/r"}},
            "user": {"login": "other-bot[bot]", "type": "Bot"},
        }
        self.assertFalse(verify_maintainer_provenance(pull, owner="o", repo="r", branch="journal/maintainer/x"))
        self.assertFalse(verify_maintainer_provenance(pull, owner="o", repo="r", branch="journal/maintainer/x", app_slug="maintainer"))

    def test_provenance_requires_repository_identity_not_an_owner_branch_label(self) -> None:
        from journal_maintainer.gitops import verify_maintainer_provenance

        pull = {
            "head": {
                "sha": "abc",
                "ref": "journal/maintainer/x",
                "label": "o:journal/maintainer/x",
            },
            "user": {"login": "maintainer[bot]", "type": "Bot"},
        }
        self.assertFalse(
            verify_maintainer_provenance(
                pull, owner="o", repo="r", branch="journal/maintainer/x",
                app_slug="maintainer",
            )
        )

    def test_closed_or_draft_pull_requests_are_ineligible(self) -> None:
        class Config:
            owner = "o"; atlas_repo = "r"; base_branch = "main"; github_app_slug = "maintainer"

        for state, draft, expected_reason in (
            ("closed", False, "not open"),
            ("open", True, "draft state"),
        ):
            class Client:
                def pull_status(self, *_args, state=state, draft=draft, **_kwargs):
                    return {
                        "number": 1,
                        "state": state,
                        "draft": draft,
                        "base": {"ref": "main", "sha": "base"},
                        "head": {
                            "sha": "abc", "ref": "journal/maintainer/x",
                            "repo": {"full_name": "o/r"},
                        },
                    }

            result = evaluate_github_promotion(
                Client(), Config(), {"number": 1, "base": {"sha": "base"}, "head": {"sha": "abc"}},
                path_check=PathCheckResult(True, [], [], []),
                validation_ok=True,
                ambiguity=False,
            )
            self.assertFalse(result.eligible)
            self.assertTrue(any(expected_reason in reason for reason in result.reasons))

    def test_checks_api_success_does_not_require_legacy_status_rows(self) -> None:
        class Client:
            def pull_status(self, *_args, **_kwargs):
                return {"number": 1, "state": "open", "draft": False, "base": {"ref": "main", "sha": "base"}, "head": {"sha": "abc", "ref": "journal/maintainer/x", "repo": {"full_name": "o/r"}}, "user": {"login": "maintainer[bot]", "type": "Bot"}, "labels": [{"name": "journal-maintainer"}], "mergeable_state": "clean"}
            def pull_reviews(self, *_args, **_kwargs): return []
            def check_runs(self, *_args, **_kwargs): return [{"name": "Atlas CI / site-integrity", "status": "completed", "conclusion": "success", "app": {"id": 7}}]
            def combined_status(self, *_args, **_kwargs): return {"state": "pending", "statuses": []}
            def branch_protection(self, *_args, **_kwargs): return {"required_status_checks": {"contexts": ["Atlas CI / site-integrity"]}}
            def repo_settings(self, *_args, **_kwargs): return {"allow_auto_merge": True}

        class Config:
            owner = "o"; atlas_repo = "r"; base_branch = "main"; github_app_slug = "maintainer"

        pull = {"number": 1, "base": {"sha": "base"}, "head": {"sha": "abc"}}
        result = evaluate_github_promotion(Client(), Config(), pull, path_check=PathCheckResult(True, [], [], []), validation_ok=True, ambiguity=False)
        self.assertTrue(result.eligible, result.reasons)

    def test_optional_skipped_check_and_superseded_attempt_do_not_block_required_success(self) -> None:
        required_context = "site-integrity"

        class Client:
            def pull_status(self, *_args, **_kwargs):
                return {
                    "number": 1,
                    "state": "open",
                    "draft": False,
                    "base": {"ref": "main", "sha": "base"},
                    "head": {"sha": "abc", "ref": "journal/maintainer/x", "repo": {"full_name": "o/r"}},
                    "user": {"login": "maintainer[bot]", "type": "Bot"},
                    "labels": [{"name": "journal-maintainer"}],
                    "mergeable_state": "clean",
                }

            def pull_reviews(self, *_args, **_kwargs): return []

            def check_runs(self, *_args, **_kwargs):
                return [
                    {"id": 1, "name": required_context, "status": "completed", "conclusion": "failure", "created_at": "2026-12-14T10:00:00Z"},
                    {"id": 2, "name": required_context, "status": "completed", "conclusion": "success", "created_at": "2026-12-14T10:01:00Z"},
                    {"id": 3, "name": "optional badge publication", "status": "completed", "conclusion": "skipped"},
                ]

            def combined_status(self, *_args, **_kwargs): return {"state": "pending", "statuses": []}
            def branch_protection(self, *_args, **_kwargs): return {"required_status_checks": {"contexts": [required_context]}}
            def repo_settings(self, *_args, **_kwargs): return {"allow_auto_merge": True}

        class Config:
            owner = "o"; atlas_repo = "r"; base_branch = "main"; github_app_slug = "maintainer"

        pull = {"number": 1, "base": {"sha": "base"}, "head": {"sha": "abc"}}
        result = evaluate_github_promotion(Client(), Config(), pull, path_check=PathCheckResult(True, [], [], []), validation_ok=True, ambiguity=False)
        self.assertTrue(result.eligible, result.reasons)

    def test_latest_required_check_failure_blocks_optional_success(self) -> None:
        class Client:
            def pull_status(self, *_args, **_kwargs):
                return {"number": 1, "state": "open", "draft": False, "base": {"ref": "main", "sha": "base"}, "head": {"sha": "abc", "ref": "journal/maintainer/x", "repo": {"full_name": "o/r"}}, "user": {"login": "maintainer[bot]", "type": "Bot"}, "labels": [{"name": "journal-maintainer"}], "mergeable_state": "clean"}
            def pull_reviews(self, *_args, **_kwargs): return []
            def check_runs(self, *_args, **_kwargs): return [
                {"id": 1, "name": "required-ci", "status": "completed", "conclusion": "failure"},
                {"id": 2, "name": "optional-check", "status": "completed", "conclusion": "success"},
            ]
            def combined_status(self, *_args, **_kwargs): return {"state": "success", "statuses": []}
            def branch_protection(self, *_args, **_kwargs): return {"required_status_checks": {"contexts": ["required-ci"]}}
            def repo_settings(self, *_args, **_kwargs): return {"allow_auto_merge": True}

        class Config:
            owner = "o"; atlas_repo = "r"; base_branch = "main"; github_app_slug = "maintainer"

        pull = {"number": 1, "base": {"sha": "base"}, "head": {"sha": "abc"}}
        result = evaluate_github_promotion(Client(), Config(), pull, path_check=PathCheckResult(True, [], [], []), validation_ok=True, ambiguity=False)
        self.assertFalse(result.eligible)
        self.assertTrue(any("required contexts are not successful" in reason for reason in result.reasons))

    def test_legacy_status_only_required_context_is_supported(self) -> None:
        class Client:
            def pull_status(self, *_args, **_kwargs):
                return {"number": 1, "state": "open", "draft": False, "base": {"ref": "main", "sha": "base"}, "head": {"sha": "abc", "ref": "journal/maintainer/x", "repo": {"full_name": "o/r"}}, "user": {"login": "maintainer[bot]", "type": "Bot"}, "labels": [{"name": "journal-maintainer"}], "mergeable_state": "clean"}
            def pull_reviews(self, *_args, **_kwargs): return []
            def check_runs(self, *_args, **_kwargs): return []
            def combined_status(self, *_args, **_kwargs): return {"state": "success", "statuses": [{"context": "legacy-required", "state": "success"}]}
            def branch_protection(self, *_args, **_kwargs): return {"required_status_checks": {"contexts": ["legacy-required"]}}
            def repo_settings(self, *_args, **_kwargs): return {"allow_auto_merge": True}

        class Config:
            owner = "o"; atlas_repo = "r"; base_branch = "main"; github_app_slug = "maintainer"

        pull = {"number": 1, "base": {"sha": "base"}, "head": {"sha": "abc"}}
        result = evaluate_github_promotion(Client(), Config(), pull, path_check=PathCheckResult(True, [], [], []), validation_ok=True, ambiguity=False)
        self.assertTrue(result.eligible, result.reasons)

    def test_required_app_identity_cannot_fall_back_to_a_legacy_status(self) -> None:
        class Client:
            def pull_status(self, *_args, **_kwargs):
                return {
                    "number": 1,
                    "state": "open",
                    "draft": False,
                    "base": {"ref": "main", "sha": "base"},
                    "head": {
                        "sha": "abc", "ref": "journal/maintainer/x",
                        "repo": {"full_name": "o/r"},
                    },
                    "user": {"login": "maintainer[bot]", "type": "Bot"},
                    "labels": [{"name": "journal-maintainer"}],
                    "mergeable_state": "clean",
                }

            def pull_reviews(self, *_args, **_kwargs): return []
            def check_runs(self, *_args, **_kwargs):
                return [{"name": "required-ci", "status": "completed", "conclusion": "success", "app": {"id": 7}}]
            def combined_status(self, *_args, **_kwargs):
                return {"state": "success", "statuses": [{"context": "required-ci", "state": "success"}]}
            def branch_protection(self, *_args, **_kwargs):
                return {"required_status_checks": {"checks": [{"context": "required-ci", "app_id": 99}]}}
            def repo_settings(self, *_args, **_kwargs): return {"allow_auto_merge": True}

        class Config:
            owner = "o"; atlas_repo = "r"; base_branch = "main"; github_app_slug = "maintainer"

        result = evaluate_github_promotion(
            Client(), Config(), {"number": 1, "base": {"sha": "base"}, "head": {"sha": "abc"}},
            path_check=PathCheckResult(True, [], [], []),
            validation_ok=True,
            ambiguity=False,
        )
        self.assertFalse(result.eligible)
        self.assertTrue(any("required contexts are absent" in reason for reason in result.reasons))

    def test_check_run_and_commit_status_pages_cover_reported_totals(self) -> None:
        seen: dict[str, list[str]] = {"check_runs": [], "statuses": []}

        def fetcher(url, **_kwargs):
            page = parse_qs(urlparse(url).query).get("page", ["1"])[0]
            if "check-runs" in url:
                seen["check_runs"].append(page)
                key = "check_runs"
            else:
                seen["statuses"].append(page)
                key = "statuses"
            batch = ([{"id": int(page) * 100 + index} for index in range(100)]
                     if page == "1" else [{"id": 101}])
            return {"total_count": 101, "state": "success", key: batch}

        client = GitHubClient("token", fetcher=fetcher)
        check_runs = client.check_runs("o", "r", "abc")
        statuses = client.combined_status("o", "r", "abc")["statuses"]
        self.assertEqual(len(check_runs), 101)
        self.assertEqual(len(statuses), 101)
        self.assertEqual(seen, {"check_runs": ["1", "2"], "statuses": ["1", "2"]})

    def test_check_run_pagination_cap_fails_closed(self) -> None:
        seen_pages: list[str] = []

        def fetcher(url, **_kwargs):
            page = parse_qs(urlparse(url).query).get("page", ["1"])[0]
            seen_pages.append(page)
            return {
                "total_count": 2001,
                "check_runs": [{"id": int(page) * 100 + index} for index in range(100)],
            }

        client = GitHubClient("token", fetcher=fetcher)
        with self.assertRaises(HttpError) as raised:
            client.check_runs("o", "r", "abc")
        self.assertEqual(raised.exception.code, "PAGINATION_LIMIT")
        self.assertEqual(len(seen_pages), GitHubClient.CHECK_RUNS_MAX_PAGES)

    def test_disable_auto_merge_requires_github_confirmation(self) -> None:
        def fetcher(_url, *, payload, **_kwargs):
            self.assertIn("disablePullRequestAutoMerge", payload["query"])
            return {
                "data": {
                    "disablePullRequestAutoMerge": {
                        "pullRequest": {"number": 1, "autoMergeRequest": None},
                    },
                },
            }

        disabled, message = GitHubClient("token", fetcher=fetcher).disable_auto_merge("PR_test")
        self.assertTrue(disabled)
        self.assertEqual(message, "auto-merge disabled")

    def test_required_context_match_is_exact_and_head_change_blocks(self) -> None:
        class Client:
            current_sha = "new"
            def pull_status(self, *_args, **_kwargs):
                return {"number": 1, "state": "open", "draft": False, "base": {"ref": "main", "sha": "base"}, "head": {"sha": self.current_sha, "ref": "journal/maintainer/x", "repo": {"full_name": "o/r"}}, "user": {"login": "maintainer[bot]", "type": "Bot"}, "labels": [{"name": "journal-maintainer"}], "mergeable_state": "clean"}
            def pull_reviews(self, *_args, **_kwargs): return []
            def check_runs(self, *_args, **_kwargs): return [{"name": "Atlas CI / site-integrity", "status": "completed", "conclusion": "success"}]
            def combined_status(self, *_args, **_kwargs): return {"state": "pending", "statuses": []}
            def branch_protection(self, *_args, **_kwargs): return {"required_status_checks": {"contexts": ["Atlas CI"]}}
            def repo_settings(self, *_args, **_kwargs): return {"allow_auto_merge": True}

        class Config:
            owner = "o"; atlas_repo = "r"; base_branch = "main"; github_app_slug = "maintainer"

        pull = {"number": 1, "base": {"sha": "base"}, "head": {"sha": "old"}}
        result = evaluate_github_promotion(Client(), Config(), pull, path_check=PathCheckResult(True, [], [], []), validation_ok=True, ambiguity=False)
        self.assertFalse(result.eligible)
        self.assertTrue(any("head SHA changed" in reason for reason in result.reasons))

        Client.current_sha = "old"
        exact = evaluate_github_promotion(Client(), Config(), pull, path_check=PathCheckResult(True, [], [], []), validation_ok=True, ambiguity=False)
        self.assertFalse(exact.eligible)
        self.assertTrue(any("required Atlas checks" in reason for reason in exact.reasons))

    def test_github_pagination_covers_delayed_active_repository(self) -> None:
        seen_pages: list[str] = []
        def fetcher(url, **_kwargs):
            page = parse_qs(urlparse(url).query).get("page", ["1"])[0]
            seen_pages.append(page)
            return ([{"sha": str(index)} for index in range(100)] if page == "1" else [{"sha": "last"}])
        client = GitHubClient("token", fetcher=fetcher)
        interval = CoveredInterval(datetime(2026, 8, 1, tzinfo=timezone.utc), datetime(2026, 8, 21, 23, 59, tzinfo=timezone.utc))
        records = client.list_commits("o", "r", since=interval.start, until=interval.end)
        self.assertEqual(len(records), 101)
        self.assertEqual(seen_pages, ["1", "2"])

    def test_github_pagination_cap_fails_closed(self) -> None:
        client = GitHubClient(
            "token",
            fetcher=lambda *_args, **_kwargs: [{"id": i} for i in range(50)],
        )
        with self.assertRaises(HttpError) as raised:
            client.list_pulls("o", "r")
        self.assertEqual(raised.exception.code, "PAGINATION_LIMIT")

    def test_github_paged_response_shape_must_be_a_list_of_objects(self) -> None:
        client = GitHubClient("token", fetcher=lambda *_args, **_kwargs: {"message": "rate limited"})
        with self.assertRaises(HttpError) as raised:
            client.list_pulls("o", "r")
        self.assertEqual(raised.exception.code, "INVALID_RESPONSE")

    def test_auto_merge_requires_github_confirmation(self) -> None:
        client = GitHubClient("token")
        client.graphql = lambda *_args, **_kwargs: {
            "data": {
                "enablePullRequestAutoMerge": {
                    "pullRequest": {"number": 7, "autoMergeRequest": {"enabledAt": "2026-12-14T12:00:00Z"}}
                }
            }
        }
        self.assertEqual(client.enable_auto_merge("PR_node"), (True, "auto-merge enabled"))

        client.graphql = lambda *_args, **_kwargs: {"data": {"enablePullRequestAutoMerge": {"pullRequest": None}}}
        self.assertEqual(
            client.enable_auto_merge("PR_node"),
            (False, "GitHub did not confirm that auto-merge was enabled"),
        )

    def test_auto_merge_graphql_errors_are_reported(self) -> None:
        client = GitHubClient("token")
        client.graphql = lambda *_args, **_kwargs: {"errors": [{"message": "permission denied"}]}
        self.assertEqual(client.enable_auto_merge("PR_node"), (False, "permission denied"))


if __name__ == "__main__":
    unittest.main()
