from __future__ import annotations

import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from journal_maintainer.config import load_config
from journal_maintainer.editorial import cluster_topics, meaningful_development, synthesize
from journal_maintainer.evidence.github import _from_commit
from journal_maintainer.evidence.experiments import gather_experiments
from journal_maintainer.evidence.gather import _item_from_dict, gather_evidence
from journal_maintainer.models import CoveredInterval, FamilyProject, SourceClass, utcnow
from journal_maintainer.render import render_entry
from tests.helpers import evidence_item, make_atlas_tree, write_evidence


def _interval() -> CoveredInterval:
    return CoveredInterval(
        start=datetime(2026, 8, 21, tzinfo=timezone.utc),
        end=datetime(2026, 8, 21, 23, 59, tzinfo=timezone.utc),
    )


class EditorialTests(unittest.TestCase):
    def test_normal_weekly_story_is_not_a_changelog(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            evidence = write_evidence(
                Path(tmp) / "evidence.json",
                [
                    {
                        "source_class": "owning-repository",
                        "status": "available",
                        "consulted": True,
                        "items": [
                            evidence_item(
                                item_id="pr-8",
                                title="Define bounded Atlas Journal Maintainer workflow",
                                summary="Atlas now owns a recurring journal maintainer contract without becoming an authority layer.",
                                files=["docs/JOURNAL_MAINTAINER.md"],
                            ),
                            evidence_item(
                                item_id="pr-9",
                                title="Document the Family Record Spine and Concept Reconstruction Experiment flow",
                                summary="Producer-owned records stay in their native semantics; Commons indexes rather than owns truth.",
                                files=["docs/family-record-spine.md"],
                            ),
                            evidence_item(
                                item_id="deps",
                                title="chore(deps): bump urllib3",
                                summary="Routine dependency bump.",
                                signal=0.2,
                                noise=True,
                                files=["requirements.txt"],
                            ),
                        ],
                    },
                    {
                        "source_class": "commons",
                        "status": "unavailable",
                        "consulted": False,
                        "gap": "Commons not configured",
                        "items": [],
                    },
                    {
                        "source_class": "experiment",
                        "status": "unavailable",
                        "consulted": False,
                        "gap": "no snapshot",
                        "items": [],
                    },
                ],
            )
            config = load_config(root, evidence_file=evidence)
            sources, items, _repos = gather_evidence(config, _interval())
            clusters, draft = synthesize(
                items=items,
                sources=sources,
                covered=_interval(),
                previous=None,
                existing_entries=[],
                published=_interval().end_date,
            )
            self.assertTrue(meaningful_development(clusters, items))
            self.assertNotIn("37 commits", draft.lede.lower())
            self.assertIn("machine-maintained", draft.disclosure.lower())
            used = " ".join(item.title for cluster in clusters if not cluster.omitted for item in cluster.items)
            self.assertNotIn("bump urllib3", used)
            self.assertTrue(any("Journal" in cluster.title or "spine" in cluster.title.lower() for cluster in clusters if not cluster.omitted))

    def test_concrete_compiler_work_is_classified_and_summarized_once(self) -> None:
        subject = "Emit concrete Nat generics, byte views, and nominal records from Project SSA"
        converted = _from_commit(
            {"sha": "a" * 40, "commit": {"message": subject}},
            project=FamilyProject("mncs-compiler", "Compiler", "https://github.com/epi13/mncs-compiler", "epi13", "mncs-compiler", "compiler"),
            retrieved=utcnow(),
        )
        self.assertIsNotNone(converted)
        self.assertEqual(converted.summary, "")
        item = _item_from_dict(
            evidence_item(
                item_id="compiler-concrete-generics",
                title=subject,
                summary=subject,
                kind="commit",
                repository="epi13/mncs-compiler",
                signal=12,
            ),
            SourceClass.OWNING_REPOSITORY,
        )
        clusters = cluster_topics([item], None)
        self.assertEqual([cluster.topic_id for cluster in clusters], ["language-and-compiler"])

        _clusters, draft = synthesize(
            items=[item],
            sources=[],
            covered=_interval(),
            previous=None,
            existing_entries=[],
            published=_interval().end_date,
        )
        self.assertEqual(draft.title, "Language and compiler")
        article_text = " ".join(paragraph for section in draft.sections for paragraph in section.paragraphs)
        self.assertEqual(article_text.lower().count(subject.lower()), 1)
        self.assertNotIn("work centered on compiler:", article_text.lower())
        self.assertNotIn(",,", draft.title)
        self.assertEqual(draft.sections[0].evidence_ids, ["compiler-concrete-generics"])
        self.assertEqual(draft.sections[0].sources[0]["url"], "https://github.com/epi13/mncs-compiler/pull/1")
        rendered = render_entry(draft)
        self.assertIn('href="https://github.com/epi13/mncs-compiler/pull/1"', rendered.html)

    def test_no_meaningful_activity_is_a_no_op(self) -> None:
        with TemporaryDirectory() as tmp:
            root = make_atlas_tree(Path(tmp))
            evidence = write_evidence(
                Path(tmp) / "quiet.json",
                [
                    {
                        "source_class": "owning-repository",
                        "status": "available",
                        "consulted": True,
                        "items": [
                            evidence_item(
                                item_id="fmt",
                                title="style: prettier",
                                summary="formatting only",
                                signal=0.1,
                                noise=True,
                                files=["src/foo.py"],
                                kind="commit",
                            )
                        ],
                    }
                ],
            )
            config = load_config(root, evidence_file=evidence)
            sources, items, _ = gather_evidence(config, _interval())
            clusters, _draft = synthesize(
                items=items,
                sources=sources,
                covered=_interval(),
                previous=None,
                existing_entries=[],
                published=_interval().end_date,
            )
            self.assertFalse(meaningful_development(clusters, items))

    def test_related_medium_signal_compiler_commits_form_a_development(self) -> None:
        items = [
            _item_from_dict(
                evidence_item(
                    item_id="compiler-prove-unit",
                    title="VM-hosted compiler proves units",
                    summary="The compiler proof stage now runs in the VM-hosted pipeline.",
                    kind="commit",
                    repository="epi13/mncs-compiler",
                    signal=4.5,
                ),
                SourceClass.OWNING_REPOSITORY,
            ),
            _item_from_dict(
                evidence_item(
                    item_id="compiler-lower-flow",
                    title="VM-hosted compiler lowers flow units",
                    summary="The flow lowering stage now runs in the VM-hosted pipeline.",
                    kind="commit",
                    repository="epi13/mncs-compiler",
                    signal=4.0,
                ),
                SourceClass.OWNING_REPOSITORY,
            ),
        ]

        clusters = cluster_topics(items, None)
        selected = [cluster for cluster in clusters if not cluster.omitted]

        self.assertTrue(meaningful_development(clusters, items))
        self.assertEqual([cluster.topic_id for cluster in selected], ["language-and-compiler"])
        self.assertIn("VM-hosted compiler proves units", selected[0].summary)
        self.assertIn("VM-hosted compiler lowers flow units", selected[0].summary)

    def test_compiler_story_headlines_follow_the_cited_stage_evidence(self) -> None:
        cases = [
            (
                [
                    ("prove-unit", "Complete VM-hosted decl::prove_unit and flow::lower_unit self-consumption under bounded 30M-cell compiler profile", 4.5),
                    ("lower-ssa", "Complete VM-hosted ssa::lower_flow_unit_value_ssa self-consumption", 4.0),
                ],
                "VM-hosted compiler stages advanced under bounded cell profiles",
            ),
            (
                [
                    ("cli-parity", "Phase 3 CLI production parity: resolve compiler gaps and verify app::dispatch parity", 4.5),
                    ("stage-two", "Verify byte-identical fixed point with production parity", 4.5),
                ],
                "Compiler CLI parity advanced alongside a Stage-2 fixed point",
            ),
            (
                [
                    ("nested-sequence", "Resolve generic nested sequence Call return types", 4.5),
                    ("transitive-nominals", "Resolve transitive nominal types preserving declaring-module identity", 4.0),
                ],
                "Type resolution widened as compiler stages entered the canonical VM",
            ),
            (
                [
                    ("verified-emitter", "Add bounded native MNCS VM artifact emitter from verified Value SSA", 4.5),
                    ("project-ssa", "Connect native Project SSA closure selection to MNCS VM emitter", 4.0),
                ],
                "Native VM emission followed verified project SSA",
            ),
        ]
        for pairs, expected_title in cases:
            with self.subTest(expected_title=expected_title):
                items = [
                    _item_from_dict(
                        evidence_item(
                            item_id=item_id,
                            title=title,
                            summary=title,
                            kind="commit",
                            repository="epi13/mncs-compiler",
                            signal=signal,
                        ),
                        SourceClass.OWNING_REPOSITORY,
                    )
                    for item_id, title, signal in pairs
                ]
                _clusters, draft = synthesize(
                    items=items,
                    sources=[],
                    covered=_interval(),
                    previous=None,
                    existing_entries=[],
                    published=_interval().end_date,
                )
                self.assertEqual(draft.title, expected_title)
                self.assertIn("source record centers", draft.lede)

    def test_single_medium_signal_commit_remains_a_no_op(self) -> None:
        item = _item_from_dict(
            evidence_item(
                item_id="compiler-one-medium-change",
                title="Compiler adjusts one internal helper",
                summary="One medium-signal internal change without related evidence.",
                kind="commit",
                repository="epi13/mncs-compiler",
                signal=4.5,
            ),
            SourceClass.OWNING_REPOSITORY,
        )

        clusters = cluster_topics([item], None)

        self.assertFalse(meaningful_development(clusters, [item]))
        self.assertTrue(clusters)
        self.assertTrue(clusters[0].omitted)

    def test_replayed_badge_refresh_cannot_revive_as_journal_evidence(self) -> None:
        item = _item_from_dict(
            evidence_item(
                item_id="language-badge-refresh",
                title="chore: refresh MNCS language badge",
                summary="Routine badge synchronization.",
                kind="commit",
                repository="epi13/mncs-language",
                signal=6,
            ),
            SourceClass.OWNING_REPOSITORY,
        )

        clusters = cluster_topics([item], None)

        self.assertTrue(item.noise)
        self.assertFalse(meaningful_development(clusters, [item]))

    def test_negative_results_are_preserved(self) -> None:
        item = _item_from_dict(
            evidence_item(
                item_id="fail",
                title="Experiment failed to reconstruct the tri-state lattice",
                summary="The language candidate could not express FAIL dominating UNKNOWN.",
                negative=True,
                kind="failure",
                repository="epi13/mncs-language",
                signal=9,
                files=["spec/result-lattice.md"],
            ),
            SourceClass.EXPERIMENT,
        )
        clusters = cluster_topics([item], None)
        self.assertTrue(any(cluster.negative and not cluster.omitted for cluster in clusters))

    def test_malformed_experiment_snapshot_is_a_gap(self) -> None:
        with TemporaryDirectory() as tmp:
            bad = Path(tmp) / "experiments.json"
            bad.write_text("{not-json", encoding="utf-8")
            result = gather_experiments(bad, _interval())
            self.assertEqual(result.status.value, "malformed")
            self.assertIsNotNone(result.gap)

    def test_missing_commons_is_unavailable_not_invented(self) -> None:
        from journal_maintainer.evidence.commons import gather_commons

        result = gather_commons(base_url=None, interval=_interval())
        self.assertEqual(result.status.value, "unavailable")
        self.assertFalse(result.consulted)
        self.assertEqual(result.items, [])


if __name__ == "__main__":
    unittest.main()
