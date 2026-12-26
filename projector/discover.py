"""Host-boundary source discovery for the Atlas projector.

This is the only module (besides ``render``) allowed to touch the
filesystem, network, or environment.  It decodes external data into a
typed source bundle and hands it to the pure ``project`` stage.  Every
source records a content identity and an availability status so missing
or unreadable inputs become explicit UNKNOWN downstream, never silent
gaps or fabricated facts.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .native_policy import PIPELINE, binary_decision


@dataclass
class Source:
    """One discovered input: identity, availability, and parsed payload."""

    id: str
    display_path: str
    content_sha256: str | None
    status: str  # present | missing | invalid
    reason: str
    payload: Any = None


@dataclass
class SourceBundle:
    """Everything the pure projection stage may consume."""

    atlas_root: Path
    workspace_root: Path
    commons_root: Path | None
    store_root: Path | None
    sources: list[Source] = field(default_factory=list)

    def by_id(self, source_id: str) -> Source | None:
        for source in self.sources:
            if source.id == source_id:
                return source
        return None


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _read_json_file(path: Path, source_id: str, display: str) -> Source:
    try:
        raw = path.read_bytes()
    except OSError:
        return Source(source_id, display, None, "missing", "file not present")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        return Source(
            source_id, display, sha256_bytes(raw), "invalid", f"unparseable: {error}"
        )
    return Source(source_id, display, sha256_bytes(raw), "present", "readable", payload)


def _read_json_dir(
    directory: Path, source_id: str, display: str, suffix: str = ".json"
) -> Source:
    """Read a directory of JSON records as one hashed source."""
    if not directory.is_dir():
        return Source(source_id, display, None, "missing", "directory not present")
    files = sorted(
        path for path in directory.iterdir() if path.is_file() and path.name.endswith(suffix)
    )
    records: list[dict[str, Any]] = []
    digest = hashlib.sha256()
    invalid = 0
    for path in files:
        try:
            raw = path.read_bytes()
            records.append({"file": path.name, "record": json.loads(raw.decode("utf-8"))})
            digest.update(path.name.encode("utf-8"))
            digest.update(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            invalid += 1
    reason = f"{len(records)} records"
    if invalid:
        reason += f"; {invalid} unreadable (excluded, not fabricated)"
    return Source(source_id, display, digest.hexdigest(), "present", reason, records)


def _default_roots(atlas_root: Path) -> tuple[Path, Path | None, Path | None]:
    workspace_default = _owning_checkout(atlas_root).parent
    workspace = Path(os.environ.get("MNCS_WORKSPACE_ROOT", workspace_default)).resolve()
    commons = Path(os.environ.get("MNCS_COMMONS_ROOT", workspace / "MNCS-Commons"))
    store = Path(os.environ.get("MNCS_STORE_ROOT", workspace / "mncs-store"))
    return (
        workspace,
        commons if commons.is_dir() else None,
        store if store.is_dir() else None,
    )


def _owning_checkout(atlas_root: Path) -> Path:
    """Resolve the owning checkout for both primary and linked checkouts.

    A linked worktree lives below ``.worktrees`` and therefore cannot use its
    immediate parent as the family workspace. The one-line ``.git`` pointer
    identifies the shared Git directory and the owning checkout without a
    recursive scan or a subprocess.
    """

    marker = atlas_root / ".git"
    if marker.is_file():
        try:
            value = marker.read_text(encoding="utf-8").strip()
        except OSError:
            value = ""
        if value.startswith("gitdir:"):
            raw = Path(value.split(":", 1)[1].strip())
            git_dir = (atlas_root / raw).resolve() if not raw.is_absolute() else raw.resolve()
            worktrees_dir = git_dir.parent
            common_git_dir = worktrees_dir.parent
            checkout = common_git_dir.parent
            if worktrees_dir.name == "worktrees" and common_git_dir.name == ".git":
                return checkout
    return atlas_root


def _workspace_manifests(workspace: Path, atlas_root: Path, relative: str = ".mncs/project.json") -> Source:
    """Discover sibling repository manifests without recursion.

    Top-level directories only, sorted by name: deterministic and bounded.
    A manifest that fails to parse is reported invalid; the repository is
    still listed as observed so the dashboard never hides it silently.
    For the owning Atlas checkout, observe the selected linked worktree's
    manifest, since the primary checkout may be on an older branch.
    """
    entries: list[dict[str, Any]] = []
    digest = hashlib.sha256()
    try:
        candidates = sorted(path for path in workspace.iterdir() if path.is_dir())
    except OSError as error:
        return Source(
            "workspace-manifests", workspace.name, None, "invalid", f"unlistable: {error}"
        )
    atlas_checkout = _owning_checkout(atlas_root)
    for candidate in candidates:
        checkout = atlas_root if candidate.resolve() == atlas_checkout else candidate
        manifest = checkout / relative
        try:
            raw = manifest.read_bytes()
        except OSError:
            continue
        digest.update(candidate.name.encode("utf-8"))
        digest.update(raw)
        error = None
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            error, payload = str(exc), None
        code = binary_decision("manifest", True, error is None, isinstance(payload, dict))
        entries.append({
            "checkout": candidate.name,
            "status": "present" if code == 3 else "invalid",
            "reason": ("missing", f"unparseable manifest: {error}", "manifest is not a JSON object",
                       "repository-owned manifest")[code],
            "manifest": payload if code == 3 else None,
        })
    return Source(
        "workspace-manifests",
        f"{workspace.name}/*/{relative}",
        digest.hexdigest(),
        "present",
        f"{len(entries)} manifests discovered",
        entries,
    )


def journal_head(names) -> Source:
    entries = sorted(name for name in names if isinstance(name, str)
                     and name.startswith("je-") and name.endswith(".json"))
    digest = hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()
    latest = entries[-1] if entries else None
    return Source(
        "journal-head",
        "mncs-atlas/journal-events",
        digest,
        "present" if entries else "missing",
        f"{len(entries)} events" if entries else "no journal events published",
        {"count": len(entries), "latest": latest},
    )


def discover(
    atlas_root: Path | None = None,
    workspace_root: Path | None = None,
    commons_root: Path | None = None,
    store_root: Path | None = None,
) -> SourceBundle:
    """Collect every projection input with identity and availability."""
    atlas = (atlas_root or Path(__file__).resolve().parents[1]).resolve()
    default_workspace, default_commons, default_store = _default_roots(atlas)
    workspace = (workspace_root or default_workspace).resolve()
    commons = commons_root.resolve() if commons_root else default_commons
    store = store_root.resolve() if store_root else default_store

    bundle = SourceBundle(
        atlas_root=atlas,
        workspace_root=workspace,
        commons_root=commons,
        store_root=store,
    )
    roots = {"mncs-atlas": atlas, "MNCS-Commons": commons, "mncs-store": store}
    for spec in PIPELINE["inputs"]:
        repo, relative, name = spec["repo"], spec["path"], spec["id"]
        if Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise ValueError("input outside declared repository")
        if repo == "*":
            bundle.sources.append(_workspace_manifests(workspace, atlas, relative))
            continue
        display = f"{repo}/{relative}"
        root = roots[repo]
        if root is None:
            source = Source(name, display, None, "missing", name.split("-")[0] + " checkout not found")
        elif (os.environ.get("MNCS_ATLAS_NATIVE_RULES") and spec["slot"] in ("catalog", "participation")
              and (root / relative).is_file()):
            from .native_records import read_input

            identity, payload = read_input(root, spec)
            source = Source(name, display, identity, "present", "readable", payload)
        elif spec["slot"] == "journal":
            events = root / relative
            source = journal_head(path.name for path in events.iterdir() if path.is_file()) if events.is_dir() else journal_head(())
        else:
            reader = {"json": _read_json_file, "json-dir": _read_json_dir}[spec["format"]]
            source = reader(root / relative, name, display)
        bundle.sources.append(source)
    return bundle
