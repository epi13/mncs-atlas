from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from projector.discover import _default_roots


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

    def test_primary_checkout_keeps_its_projects_parent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp) / "Projects"
            atlas = projects / "mncs-atlas"
            atlas.mkdir(parents=True)
            workspace, _commons, _store = _default_roots(atlas)

        self.assertEqual(workspace, projects.resolve())


if __name__ == "__main__":
    unittest.main()
