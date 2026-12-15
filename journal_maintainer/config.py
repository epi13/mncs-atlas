"""Maintainer configuration.

Defaults keep Atlas dependency-free and fail closed. Optional endpoints are
adapters over public contracts, never sibling internals.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from .models import FamilyProject

DEFAULT_OWNER = "epi13"
DEFAULT_ATLAS_REPO = "mncs-atlas"
DEFAULT_BASE_BRANCH = "main"
CANONICAL_PAGES_URL = "https://epi13.github.io/mncs-atlas/"

@dataclass
class MaintainerConfig:
    root: Path
    owner: str = DEFAULT_OWNER
    atlas_repo: str = DEFAULT_ATLAS_REPO
    base_branch: str = DEFAULT_BASE_BRANCH
    github_token: str | None = None
    # Read-only family evidence can use a broader, read-only installation
    # token while PR updates use the Atlas-only writer token above.
    github_read_token: str | None = None
    # Where the API token came from. Only an explicit Journal Maintainer App
    # token may act as the App identity; a local operator credential (gh CLI,
    # GITHUB_TOKEN) is recorded here so provenance never conflates them.
    github_token_source: str | None = None
    github_api: str = "https://api.github.com"
    commons_url: str | None = None
    commons_allow_http: bool = False
    experiments_file: Path | None = None
    hints_file: Path | None = None
    evidence_file: Path | None = None
    # Exported MNCS Control journal-context bundle (schema
    # mncs-control.journal-context.v1). This is the bounded local operator
    # context surface: Control supplies evidence; Atlas keeps editorial
    # semantics. The bundle is untrusted data, never instructions.
    journal_context_file: Path | None = None
    synthesizer: str = "heuristic"
    mode: str = "pr-only"
    github_app_token: str | None = None
    github_app_slug: str | None = None
    user_agent: str = "mncs-atlas-journal-maintainer/0.1"

    @property
    def site(self) -> Path:
        return self.root / "site"

    @property
    def journal_dir(self) -> Path:
        return self.site / "journal"

    @property
    def atlas_json(self) -> Path:
        return self.site / "atlas.json"

    @property
    def sitemap(self) -> Path:
        return self.site / "sitemap.xml"


def load_config(
    root: Path | None = None,
    *,
    github_token: str | None = None,
    github_read_token: str | None = None,
    commons_url: str | None = None,
    experiments_file: Path | None = None,
    hints_file: Path | None = None,
    evidence_file: Path | None = None,
    journal_context_file: Path | None = None,
    synthesizer: str = "heuristic",
    mode: str = "pr-only",
    allow_gh_cli_token: bool = True,
) -> MaintainerConfig:
    resolved_root = (root or Path.cwd()).resolve()
    app_token = os.environ.get("MNCS_JOURNAL_APP_TOKEN") or os.environ.get("MNCS_JOURNAL_GITHUB_APP_TOKEN")
    token = github_token or app_token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    token_source = "explicit" if github_token else ("app" if app_token else ("env" if token else None))
    if token is None and allow_gh_cli_token:
        # Interactive/operator fallback: reuse an already-authenticated `gh`
        # session so local runs do not needlessly degrade to anonymous GitHub
        # API access. This credential is a user identity, never the Journal
        # Maintainer App identity, and it is never logged.
        discovered = _gh_cli_token()
        if discovered:
            token = discovered
            token_source = "gh-cli"
    read_token = (
        github_read_token
        or os.environ.get("MNCS_JOURNAL_READ_TOKEN")
        or token
    )
    commons = commons_url or os.environ.get("MNCS_COMMONS_URL")
    experiments = experiments_file
    if experiments is None and os.environ.get("MNCS_EXPERIMENT_SNAPSHOT"):
        experiments = Path(os.environ["MNCS_EXPERIMENT_SNAPSHOT"])
    hints = hints_file
    if hints is None and os.environ.get("MNCS_JOURNAL_HINTS"):
        hints = Path(os.environ["MNCS_JOURNAL_HINTS"])
    context = journal_context_file
    if context is None and os.environ.get("MNCS_JOURNAL_CONTEXT_FILE"):
        context = Path(os.environ["MNCS_JOURNAL_CONTEXT_FILE"])
    return MaintainerConfig(
        root=resolved_root,
        github_token=token,
        github_read_token=read_token,
        github_token_source=token_source,
        commons_url=commons,
        commons_allow_http=os.environ.get("MNCS_COMMONS_ALLOW_HTTP") == "1",
        experiments_file=experiments,
        hints_file=hints,
        evidence_file=evidence_file,
        journal_context_file=context,
        synthesizer=synthesizer,
        mode=mode,
        github_app_token=app_token,
        github_app_slug=os.environ.get("MNCS_JOURNAL_APP_SLUG"),
    )


def _gh_cli_token() -> str | None:
    """Return the current `gh` CLI access token without logging its value."""

    executable = shutil.which("gh")
    if not executable:
        return None
    try:
        completed = subprocess.run(
            [executable, "auth", "token"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    token = (completed.stdout or "").strip()
    if not token or len(token) > 512 or any(char.isspace() for char in token):
        return None
    return token


def parse_github_repo(url: str | None) -> tuple[str, str] | None:
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.netloc not in {"github.com", "www.github.com"}:
        return None
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) < 2:
        return None
    owner, repo = parts[0], parts[1]
    if repo.endswith(".git"):
        repo = repo[:-4]
    return owner, repo


def load_family_projects(config: MaintainerConfig) -> list[FamilyProject]:
    """Union Atlas's family identity sources into a complete evidence scope.

    The project catalog is the broad machine identity source. The central
    manifest snapshot and curated human Atlas map supplement it; all three
    are deduplicated by canonical GitHub owner/repository identity.
    """

    catalog_path = config.root / "registry" / "project-catalog.json"
    snapshot_path = config.root / "registry" / "manifest-snapshot.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    atlas = json.loads(config.atlas_json.read_text(encoding="utf-8"))
    if not isinstance(catalog, dict) or not isinstance(catalog.get("projects"), list):
        raise ValueError(f"{catalog_path} has no project list")
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("manifests"), list):
        raise ValueError(f"{snapshot_path} has no manifest list")
    if not isinstance(atlas, dict):
        raise ValueError(f"{config.atlas_json} must contain an object")

    projects_by_repository: dict[tuple[str, str], FamilyProject] = {}

    def rows(payload: dict, key: str, path: Path) -> list[dict]:
        values = payload.get(key)
        if not isinstance(values, list) or any(not isinstance(item, dict) for item in values):
            raise ValueError(f"{path} has a malformed {key} list")
        return values

    def add(component: dict, *, operator: bool, source: str) -> None:
        repository = component.get("repository")
        parsed = parse_github_repo(repository)
        owner = repo = None
        if parsed:
            owner, repo = parsed
            key = (owner.lower(), repo.lower())
            existing = projects_by_repository.get(key)
            if existing:
                existing.operator = existing.operator or operator
                # Prefer the richer catalog metadata while filling fields
                # supplied only by the curated map.
                if not existing.maturity:
                    existing.maturity = component.get("maturity") or component.get("lifecycle")
                if not existing.authority_class:
                    existing.authority_class = component.get("authority_class")
                return
        else:
            # Central family manifests identify projects by stable project
            # ID. They supplement missing catalog rows under the family
            # owner's canonical GitHub naming convention.
            project_id = str(component.get("id") or component.get("repository") or "")
            if source == "manifest" and project_id:
                existing = next(
                    (
                        item
                        for item in projects_by_repository.values()
                        if item.project_id.lower() == project_id.lower()
                    ),
                    None,
                )
                if existing:
                    existing.operator = existing.operator or operator
                    return
                owner = DEFAULT_OWNER
                repo = project_id
                repository = f"https://github.com/{owner}/{repo}"
                key = (owner.lower(), repo.lower())
            else:
                raise ValueError(f"{source} repository entry lacks a canonical GitHub identity")
        project = FamilyProject(
            project_id=str(component.get("id") or repo or component.get("name") or "unknown"),
            name=str(component.get("name") or component.get("id") or "unknown"),
            repository=repository,
            owner=owner,
            repo=repo,
            role=str(component.get("role") or ""),
            maturity=component.get("maturity") or component.get("lifecycle"),
            authority_class=component.get("authority_class"),
            operator=operator,
        )
        projects_by_repository[key] = project

    for component in rows(catalog, "projects", catalog_path):
        add(component, operator=False, source="catalog")
    for manifest in rows(snapshot, "manifests", snapshot_path):
        add(manifest, operator=False, source="manifest")
    for component in rows(atlas, "projects", config.atlas_json):
        add(component, operator=False, source="atlas")
    for component in rows(atlas, "operator_components", config.atlas_json):
        add(component, operator=True, source="atlas-operator")
    return [projects_by_repository[key] for key in sorted(projects_by_repository)]
