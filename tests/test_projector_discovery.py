from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from projector.discover import _default_roots, _workspace_manifests


class ProjectorDiscoveryTests(unittest.TestCase):
    def test_linked_atlas_worktree_resolves_family_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp) / "Projects"
            checkout = projects / "mncs-atlas"
            common_git = checkout / ".git"
            linked_git = common_git / "worktrees" / "campaign"
            linked_checkout = checkout / ".worktrees" / "campaign"
            linked_git.mkdir(parents=True)
            linked_checkout.mkdir(parents=True)
            (linked_checkout / ".git").write_text(f"gitdir: {linked_git}\n", encoding="utf-8")

            workspace, _commons, _store = _default_roots(linked_checkout)

        self.assertEqual(workspace, projects.resolve())

    def test_manifest_discovery_uses_selected_atlas_worktree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp) / "Projects"
            primary = projects / "mncs-atlas"
            gitdir = primary / ".git" / "worktrees" / "campaign"
            linked = primary / ".worktrees" / "campaign"
            gitdir.mkdir(parents=True)
            for checkout, revision in ((primary, "old"), (linked, "selected")):
                manifest = checkout / ".mncs" / "project.json"
                manifest.parent.mkdir(parents=True)
                manifest.write_text(json.dumps({
                    "repository": "mncs-atlas", "revision": revision,
                }), encoding="utf-8")
            (linked / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
            source = _workspace_manifests(projects, linked)
            self.assertEqual(len(source.payload), 1)
            self.assertEqual(source.payload[0]["checkout"], "mncs-atlas")
            self.assertEqual(source.payload[0]["manifest"]["revision"], "selected")

    def test_primary_checkout_keeps_its_projects_parent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp) / "Projects"
            atlas = projects / "mncs-atlas"
            atlas.mkdir(parents=True)
            workspace, _commons, _store = _default_roots(atlas)

        self.assertEqual(workspace, projects.resolve())


if __name__ == "__main__":
    unittest.main()
