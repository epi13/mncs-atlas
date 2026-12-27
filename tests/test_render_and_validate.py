from __future__ import annotations

import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from journal_maintainer.journal_html import load_journal_entries, parse_journal_entry
from journal_maintainer.models import CoveredInterval, DraftEntry, DraftSection, JournalRun, RunOutcome
from journal_maintainer.paths import classify_changed_paths
from journal_maintainer.publication import rebuild_publication_indexes
from journal_maintainer.render import render_entry, render_index, render_sitemap
from journal_maintainer.validate import validate_draft, validate_journal
from tests.helpers import ROOT, make_atlas_tree, write


class RenderAndValidateTests(unittest.TestCase):
    def test_parses_existing_opening_entry(self) -> None:
        path = ROOT / "site" / "journal" / "2026-08-20-starting-the-development-journal.html"
        parsed = parse_journal_entry(path)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed.number, 1)
        self.assertEqual(parsed.published.isoformat(), "2026-08-20")
        self.assertFalse(parsed.machine_maintained)
        self.assertIn("starting-the-development-journal", parsed.canonical_url)

    def test_duplicate_numbers_and_filenames_are_rejected(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            journal = root / "site" / "journal"
            original = journal / "2026-08-20-starting-the-development-journal.html"
            duplicate = journal / "2026-08-21-starting-the-development-journal.html"
            duplicate.write_bytes(original.read_bytes())
            errors = validate_journal(journal)
            self.assertTrue(any("duplicate journal numbers" in error for error in errors))

    def test_rendered_article_has_required_metadata(self) -> None:
        covered = CoveredInterval(
            start=datetime(2026, 8, 21, tzinfo=timezone.utc),
            end=datetime(2026, 8, 21, 23, 59, tzinfo=timezone.utc),
        )
        draft = DraftEntry(
            number=2,
            title="Family record spine, and the journal maintainer",
            slug="family-record-spine-and-the-journal-maintainer",
            lede="The project started turning developmental history into a machine-native journal.",
            sections=[
                DraftSection("What moved", ["The Journal Maintainer contract landed, still non-normative."]),
                DraftSection("What this entry is not", ["It is not a specification."]),
            ],
            disclosure="This entry was synthesized by the Atlas Journal Maintainer from inspectable MNCS project evidence. It is a dated developmental record, not a specification.",
            covered=covered,
            published=date(2026, 8, 21),
        )
        run = JournalRun("jm-test", datetime(2026, 8, 21, tzinfo=timezone.utc), RunOutcome.NORMAL, covered=covered)
        rendered = render_entry(draft, run)
        self.assertIn('name="mncs:journal-number" content="002"', rendered.html)
        self.assertIn("machine-maintained", rendered.html.lower())
        self.assertIn("Non-normative", rendered.html)
        self.assertIn("skip-link", rendered.html)
        self.assertIn("viewport", rendered.html)
        self.assertIn("journal-maintainer-provenance", rendered.html)
        self.assertEqual(validate_draft(draft, set()), [])

    def test_index_and_sitemap_include_new_entry(self) -> None:
        html = render_index(
            [
                ("2026-08-21-notes.html", "Notes", "A later entry.", date(2026, 8, 21), 2),
                ("2026-08-20-starting-the-development-journal.html", "Starting", "Opening.", date(2026, 8, 20), 1),
            ],
            "2026-08-21-notes.html",
        )
        self.assertIn("2026-08-21-notes.html", html)
        self.assertIn("Read the latest entry", html)
        self.assertIn('rel="prev" href="2026-08-20-starting-the-development-journal.html"', html)
        self.assertIn('rel="next" href="2026-08-21-notes.html"', html)
        self.assertIn("Previous entry: Starting", html)
        self.assertIn("Next entry: Notes", html)
        self.assertEqual(html.count('rel="prev"'), 1)
        self.assertEqual(html.count('rel="next"'), 1)
        single_entry = render_index(
            [("2026-08-21-notes.html", "Notes", "A later entry.", date(2026, 8, 21), 2)],
            "2026-08-21-notes.html",
        )
        self.assertNotIn('rel="prev"', single_entry)
        self.assertNotIn('rel="next"', single_entry)
        sitemap = render_sitemap("https://epi13.github.io/mncs-atlas/", [("2026-08-21-notes.html", date(2026, 8, 21))])
        self.assertIn("journal/2026-08-21-notes.html", sitemap)

    def test_published_journal_has_unique_numbers(self) -> None:
        errors = validate_journal(ROOT / "site" / "journal")
        self.assertFalse(
            [error for error in errors if "duplicate journal numbers" in error],
            f"published journal carries duplicate numbers: {errors}",
        )

    def test_journal_indexes_rebuild_and_detect_stale_navigation(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            journal = root / "site" / "journal"
            filename = "2026-08-21-follow-up.html"
            canonical = f"https://epi13.github.io/mncs-atlas/journal/{filename}"
            write(
                journal / filename,
                f'''<!doctype html>
<html lang="en"><head>
<meta name="mncs:journal-number" content="2">
<meta property="article:published_time" content="2026-08-21">
<link rel="canonical" href="{canonical}">
</head><body><h1>Follow-up</h1>
<p>Non-normative journal record, not a specification.</p></body></html>
''',
            )

            rebuild_publication_indexes(root)
            self.assertEqual(validate_journal(journal), [])
            index = (journal / "index.html").read_text(encoding="utf-8")
            self.assertIn('rel="prev" href="2026-08-20-starting-the-development-journal.html"', index)
            self.assertIn('rel="next" href="2026-08-21-follow-up.html"', index)

            (journal / "index.html").write_text(
                index.replace('rel="prev"', 'rel="obsolete"'), encoding="utf-8"
            )
            (journal.parent / "sitemap.xml").write_text("<urlset />", encoding="utf-8")
            errors = validate_journal(journal)
            self.assertIn("journal index is stale relative to the canonical renderer", errors)
            self.assertIn("journal sitemap is stale relative to the canonical renderer", errors)

    def _numbered_draft(self, number: int) -> DraftEntry:
        covered = CoveredInterval(
            start=datetime(2026, 8, 21, tzinfo=timezone.utc),
            end=datetime(2026, 8, 21, 23, 59, tzinfo=timezone.utc),
        )
        return DraftEntry(
            number=number,
            title="Number collision probe",
            slug="number-collision-probe",
            lede="A draft used only to exercise number uniqueness.",
            sections=[DraftSection("What moved", ["Nothing. It is not a specification."])],
            disclosure="Test draft synthesized by the Atlas Journal Maintainer. It is a dated developmental record, not a specification.",
            covered=covered,
            published=date(2026, 8, 21),
        )

    def test_draft_rejects_colliding_number(self) -> None:
        errors = validate_draft(self._numbered_draft(2), set(), {1, 2, 3})
        self.assertTrue(
            any("duplicate journal number" in error for error in errors),
            f"colliding draft number accepted: {errors}",
        )

    def test_draft_accepts_fresh_number(self) -> None:
        self.assertEqual(validate_draft(self._numbered_draft(4), set(), {1, 2, 3}), [])

    def test_invalid_filename_is_caught(self) -> None:
        with TemporaryDirectory() as tmp:
            journal = Path(tmp) / "journal"
            journal.mkdir()
            (journal / "notes.html").write_text("<html><h1>bad</h1></html>", encoding="utf-8")
            (journal / "index.html").write_text("<html></html>", encoding="utf-8")
            errors = validate_journal(journal)
            self.assertTrue(any("invalid journal filename" in error for error in errors))

    def test_unexpected_changed_path_detected_independently(self) -> None:
        authorized, unexpected = classify_changed_paths(Path("."), ["site/journal/x.html", "README.md"])
        self.assertEqual(unexpected, ["README.md"])
        self.assertEqual(authorized, ["site/journal/x.html"])


if __name__ == "__main__":
    unittest.main()
