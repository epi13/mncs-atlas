from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from journal_maintainer.config import load_config, load_family_projects
from journal_maintainer.evidence.gather import gather_evidence


ROOT = Path(__file__).resolve().parents[1]


class SourceInventoryTests(unittest.TestCase):
    def test_family_sources_are_unioned_and_deduplicated_by_repository(self) -> None:
        projects = load_family_projects(load_config(ROOT, allow_gh_cli_token=False))
        identities = {f"{project.owner}/{project.repo}".lower() for project in projects}

        self.assertEqual(len(identities), len(projects))
        for repository in (
            "epi13/mncs-compiler",
            "epi13/mncs-environment",
            "epi13/mncs-vm",
            "epi13/mncs-platform",
            "epi13/mncs-control-mcp",
        ):
            self.assertIn(repository.lower(), identities)
        control = next(project for project in projects if project.repo.lower() == "mncs-control-mcp")
        self.assertTrue(control.operator)

    def test_empty_repositories_remain_in_the_attempt_receipt(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "site/journal").mkdir(parents=True)
            evidence = root / "evidence.json"
            evidence.write_text(
                json.dumps(
                    {
                        "sources": [
                            {
                                "source_class": "owning-repository",
                                "status": "empty",
                                "consulted": True,
                                "repository_statuses": {"epi13/no-events": "empty"},
                                "items": [],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            config = load_config(root, evidence_file=evidence, allow_gh_cli_token=False)
            sources, items, repositories = gather_evidence(config, _interval())

        self.assertEqual(items, [])
        self.assertEqual(repositories, ["epi13/no-events"])
        self.assertEqual(sources[0].repository_statuses["epi13/no-events"].value, "empty")

    def test_central_manifest_adds_identity_missing_from_catalog_and_map(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "registry").mkdir()
            (root / "site").mkdir()
            (root / "registry/project-catalog.json").write_text(
                json.dumps({"projects": [{
                    "id": "mncs-base",
                    "name": "Base",
                    "repository": "https://github.com/epi13/mncs-base",
                    "role": "base",
                }]}),
                encoding="utf-8",
            )
            (root / "registry/manifest-snapshot.json").write_text(
                json.dumps({"manifests": [{"repository": "mncs-extra"}]}),
                encoding="utf-8",
            )
            (root / "site/atlas.json").write_text(
                json.dumps({"projects": [], "operator_components": []}),
                encoding="utf-8",
            )

            projects = load_family_projects(load_config(root, allow_gh_cli_token=False))

        identities = {f"{project.owner}/{project.repo}" for project in projects}
        self.assertEqual(identities, {"epi13/mncs-base", "epi13/mncs-extra"})


def _interval():
    from datetime import datetime, timezone

    from journal_maintainer.models import CoveredInterval

    return CoveredInterval(
        datetime(2026, 12, 1, tzinfo=timezone.utc),
        datetime(2026, 12, 7, 23, 59, tzinfo=timezone.utc),
    )


if __name__ == "__main__":
    unittest.main()
