from __future__ import annotations

import unittest
from datetime import datetime, timezone
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from journal_maintainer.config import load_config
from journal_maintainer.gitops import GitError
from journal_maintainer.models import RunOutcome, SourceClass, SourceStatus
from journal_maintainer.publication import rebuild_publication_indexes
from journal_maintainer.render import render_entry
from journal_maintainer.run import (
    _open_or_update_managed_pull_request,
    _select_publication_branch,
    execute_run,
)
from journal_maintainer.validate import validate_draft, validate_journal
from tests.helpers import evidence_item, make_atlas_tree, write_evidence


NOW = datetime(2026, 8, 21, 19, 0, tzinfo=timezone.utc)


class RunTests(unittest.TestCase):
    def _run(self, root: Path, sources: list[dict], **kwargs):
        evidence = write_evidence(root / "evidence.json", sources)
        config = load_config(root, evidence_file=evidence)
        output = kwargs.pop("output_dir", root / "out")
        return execute_run(config, now=NOW, dry_run=True, output_dir=output, **kwargs)

    @staticmethod
    def _seed_publication(root: Path, number: int, *, published: str,
                          covered: tuple[str, str] | None = None) -> None:
        slug = (
            "bounded-journal-maintenance-met-small-repository-changes"
            if number == 12 else f"fixture-entry-{number:03d}"
        )
        title = (
            "Bounded journal maintenance met small repository changes"
            if number == 12 else f"Prior fixture journal entry {number:03d}"
        )
        filename = f"{published}-{slug}.html"
        canonical = f"https://epi13.github.io/mncs-atlas/journal/{filename}"
        metadata = ""
        disclosure = "This is a non-normative fixture journal record."
        if covered is not None:
            metadata = (
                f'  <meta name="mncs:journal-number" content="{number:03d}">\n'
                f'  <meta name="mncs:covered-start" content="{covered[0]}">\n'
                f'  <meta name="mncs:covered-end" content="{covered[1]}">\n'
                '  <meta name="mncs:maintainer" content="atlas-journal-maintainer">\n'
            )
            disclosure = (
                "This machine-maintained entry is a non-normative fixture record "
                "from Atlas Journal Maintainer."
            )
        html = f'''<!doctype html>
<html lang="en"><head>
  <meta charset="utf-8">
{metadata}  <meta property="article:published_time" content="{published}">
  <link rel="canonical" href="{canonical}">
  <title>{title}</title>
</head><body>
  <h1>Development Journal · {number:03d}: {title}</h1>
  <p>{disclosure} Non-normative.</p>
</body></html>
'''
        for relative in ("site/journal", "journal"):
            (root / relative / filename).write_text(html, encoding="utf-8")

    def test_normal_run_renders_machine_entry(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            run = self._run(
                root,
                [
                    {
                        "source_class": "owning-repository",
                        "status": "available",
                        "consulted": True,
                        "items": [
                            evidence_item(
                                item_id="pr-8",
                                title="Define bounded Atlas Journal Maintainer workflow",
                                summary="Contract for a recurring machine-maintained journal without new authority.",
                                files=["docs/JOURNAL_MAINTAINER.md"],
                            ),
                            evidence_item(
                                item_id="pr-9",
                                title="Document the Family Record Spine",
                                summary="Producer-owned records connected by identity rather than a universal schema.",
                                files=["docs/family-record-spine.md"],
                            ),
                        ],
                    },
                    {"source_class": "commons", "status": "unavailable", "consulted": False, "gap": "unconfigured", "items": []},
                    {"source_class": "experiment", "status": "unavailable", "consulted": False, "gap": "unconfigured", "items": []},
                ],
            )
            self.assertNotEqual(run.outcome, RunOutcome.NO_OP)
            self.assertNotEqual(run.outcome, RunOutcome.FAILED)
            self.assertIsNotNone(run.draft)
            self.assertIsNotNone(run.rendered)
            self.assertIn("Atlas Journal Maintainer", run.rendered.html)
            self.assertIn("Non-normative", run.rendered.html)
            self.assertIn("mncs:covered-start", run.rendered.html)
            self.assertIn("machine-maintained", run.rendered.html.lower())
            self.assertTrue((root / "out" / run.draft.filename).is_file())
            self.assertEqual(run.draft.number, 2)
            errors = validate_draft(run.draft, set())
            self.assertEqual(errors, [])

    def test_retry_without_existing_publication_has_no_retry_target(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            run = self._run(
                root,
                [
                    {
                        "source_class": "owning-repository",
                        "status": "available",
                        "consulted": True,
                        "items": [
                            evidence_item(
                                item_id="retry-source",
                                title="Retry follows an unpublished covered period",
                                summary="The current interval has no previously published article.",
                            )
                        ],
                    }
                ],
                retry=True,
            )

            self.assertEqual(run.outcome, RunOutcome.RETRY)
            self.assertIsNone(run.retry_of)
            self.assertIsNotNone(run.draft)
            self.assertIsNotNone(run.rendered)
            self.assertIsNone(run.failure)

    def test_backlog_recovery_publishes_consecutive_nonoverlapping_periods(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            prior_dates = [
                "2026-08-27", "2026-09-03", "2026-09-10", "2026-09-17",
                "2026-09-24", "2026-10-01", "2026-10-08", "2026-10-15",
                "2026-10-29", "2026-11-09",
            ]
            for number, published in enumerate(prior_dates, start=2):
                self._seed_publication(root, number, published=published)
            self._seed_publication(
                root, 12, published="2026-11-16",
                covered=("2026-11-10", "2026-11-16"),
            )
            rebuild_publication_indexes(root)

            expected = [
                (13, "2026-11-17", "2026-11-23"),
                (14, "2026-11-24", "2026-11-30"),
                (15, "2026-12-01", "2026-12-07"),
                (16, "2026-12-08", "2026-12-14"),
            ]
            published_entries = []
            for number, start, end in expected:
                evidence_file = write_evidence(
                    root / f"evidence-{number:03d}.json",
                    [
                        {
                            "source_class": "owning-repository",
                            "status": "available",
                            "consulted": True,
                            "items": [
                                evidence_item(
                                    item_id=f"backlog-{number:03d}",
                                    title=f"Verified implementation change for period {number:03d}",
                                    summary="A substantive period-specific fixture change.",
                                )
                            ],
                        }
                    ],
                )
                config = load_config(root, evidence_file=evidence_file)
                run = execute_run(
                    config,
                    now=datetime(2026, 12, 14, 23, 59, 59, tzinfo=timezone.utc),
                    dry_run=False,
                    publish=False,
                )

                self.assertIsNone(run.failure)
                self.assertTrue(run.publication.eligible)
                self.assertEqual(run.draft.number, number)
                self.assertEqual(run.covered.start_date.isoformat(), start)
                self.assertEqual(run.covered.end_date.isoformat(), end)
                published_entries.append(run.draft.filename)

            entries = validate_journal(root / "site" / "journal")
            self.assertEqual(entries, [])
            index = (root / "site" / "journal" / "index.html").read_text(encoding="utf-8")
            for filename in published_entries:
                self.assertIn(f'href="{filename}"', index)
                self.assertEqual(
                    (root / "site" / "journal" / filename).read_bytes(),
                    (root / "journal" / filename).read_bytes(),
                )

    def test_human_authored_journal_pr_gets_deterministic_app_recovery_branch(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            config = load_config(root)
            config.github_app_slug = "journal-maintainer"
            preferred = "journal/maintainer/2026-12-08-2026-12-14"
            human_pull = {
                "number": 43,
                "head": {
                    "ref": preferred,
                    "sha": "a" * 40,
                    "repo": {"full_name": "epi13/mncs-atlas"},
                },
                "user": {"login": "epi13", "type": "User"},
            }

            class Client:
                def __init__(self) -> None:
                    self.lookups: list[str] = []

                def find_pull_request(self, owner, repo, branch, base):
                    self.lookups.append(branch)
                    return human_pull if branch == preferred else None

            client = Client()

            def fake_git(_root, *args, check=True):
                code = 2 if args[0] == "ls-remote" else 0
                return CompletedProcess(["git", *args], code, "", "")

            with patch("journal_maintainer.run.run_git", side_effect=fake_git):
                branch = _select_publication_branch(config, client, preferred)

            self.assertEqual(branch, f"{preferred}-app-recovery")
            self.assertEqual(client.lookups, [preferred, f"{preferred}-app-recovery"])

    def test_human_authored_journal_pr_is_never_updated(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            config = load_config(root)
            config.github_app_slug = "journal-maintainer"
            branch = "journal/maintainer/2026-12-08-2026-12-14"

            class Client:
                def __init__(self) -> None:
                    self.updates: list[int] = []

                def find_pull_request(self, owner, repo, head, base):
                    return {
                        "number": 43,
                        "head": {
                            "ref": branch,
                            "sha": "a" * 40,
                            "repo": {"full_name": "epi13/mncs-atlas"},
                        },
                        "user": {"login": "epi13", "type": "User"},
                    }

                def update_pull_request(self, owner, repo, number, *, title, body):
                    self.updates.append(number)
                    return {}

            client = Client()
            with self.assertRaisesRegex(GitError, "refusing to update unverified"):
                _open_or_update_managed_pull_request(
                    client,
                    config,
                    branch=branch,
                    title="journal: recovery",
                    body="body",
                )

            self.assertEqual(client.updates, [])

    def test_existing_app_authored_journal_pr_keeps_its_branch(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            config = load_config(root)
            config.github_app_slug = "journal-maintainer"
            branch = "journal/maintainer/2026-12-08-2026-12-14"
            app_pull = {
                "number": 42,
                "head": {
                    "ref": branch,
                    "sha": "b" * 40,
                    "repo": {"full_name": "epi13/mncs-atlas"},
                },
                "user": {"login": "journal-maintainer[bot]", "type": "Bot"},
            }

            class Client:
                def find_pull_request(self, owner, repo, head, base):
                    return app_pull

            def fake_git(_root, *args, check=True):
                return CompletedProcess(["git", *args], 0, "", "")

            with patch("journal_maintainer.run.run_git", side_effect=fake_git) as git:
                selected = _select_publication_branch(config, Client(), branch)

            self.assertEqual(selected, branch)
            self.assertEqual(git.call_args.args[1:3], ("fetch", "origin"))

    def test_quiet_week_is_no_op(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            run = self._run(
                root,
                [
                    {
                        "source_class": "owning-repository",
                        "status": "available",
                        "consulted": True,
                        "items": [
                            evidence_item(
                                item_id="typo",
                                title="docs: typo",
                                summary="fixed a typo",
                                signal=0.2,
                                noise=True,
                                kind="commit",
                            )
                        ],
                    }
                ],
            )
            self.assertEqual(run.outcome, RunOutcome.NO_OP)
            self.assertIsNone(run.pull_request_url)

    def test_unavailable_github_fails_closed(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            run = self._run(
                root,
                [
                    {
                        "source_class": "owning-repository",
                        "status": "unavailable",
                        "consulted": True,
                        "gap": "GitHub 401",
                        "items": [],
                    }
                ],
            )
            self.assertEqual(run.outcome, RunOutcome.FAILED)
            self.assertEqual(run.failure.code, "EVIDENCE_UNAVAILABLE")

    def test_already_published_interval_is_idempotent(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            journal = root / "site" / "journal"
            source = (journal / "2026-08-20-starting-the-development-journal.html").read_text(encoding="utf-8")
            injected = source.replace(
                "<title>",
                '<meta name="mncs:journal-number" content="002">\n  <meta name="mncs:covered-start" content="2026-08-21">\n  <meta name="mncs:covered-end" content="2026-08-21">\n  <meta name="mncs:maintainer" content="atlas-journal-maintainer">\n  <title>',
            ).replace("Starting the MNCS Development Journal", "Covered interval already published")
            injected = injected.replace("Development Journal · 001", "Development Journal · 002")
            (journal / "2026-08-21-covered-interval-already-published.html").write_text(injected, encoding="utf-8")
            run = self._run(root, [{"source_class": "owning-repository", "status": "available", "items": []}])
            self.assertEqual(run.outcome, RunOutcome.ALREADY_PUBLISHED)

    def test_prepare_updates_index_and_mirror(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            evidence = write_evidence(
                root / "evidence.json",
                [
                    {
                        "source_class": "owning-repository",
                        "status": "available",
                        "consulted": True,
                        "items": [
                            evidence_item(
                                item_id="pr-8",
                                title="Define bounded Atlas Journal Maintainer workflow",
                                summary="Contract for a recurring machine-maintained journal.",
                                files=["docs/JOURNAL_MAINTAINER.md"],
                            ),
                            evidence_item(
                                item_id="pr-9",
                                title="Family Record Spine",
                                summary="Producer-owned records and CREs.",
                                files=["docs/family-record-spine.md"],
                            ),
                        ],
                    }
                ],
            )
            config = load_config(root, evidence_file=evidence)
            run = execute_run(config, now=NOW, dry_run=False, publish=False)
            self.assertIsNone(run.failure)
            self.assertIsNotNone(run.draft)
            entry = root / "site" / "journal" / run.draft.filename
            self.assertTrue(entry.is_file())
            index = (root / "site" / "journal" / "index.html").read_text(encoding="utf-8")
            self.assertIn(run.draft.filename, index)
            mirror = root / "journal" / run.draft.filename
            self.assertTrue(mirror.is_file())
            self.assertEqual(entry.read_bytes(), mirror.read_bytes())
            errors = validate_journal(root / "site" / "journal")
            self.assertEqual(errors, [])
            if run.path_check is not None:
                self.assertTrue(run.path_check.allowed)

    def test_github_unavailable_source_status_is_recorded(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            run = self._run(
                root,
                [
                    {
                        "source_class": "owning-repository",
                        "status": "unavailable",
                        "consulted": True,
                        "gap": "timeout",
                        "items": [],
                    }
                ],
            )
            source = run.source_status(SourceClass.OWNING_REPOSITORY)
            self.assertEqual(source.status, SourceStatus.UNAVAILABLE)


if __name__ == "__main__":
    unittest.main()
