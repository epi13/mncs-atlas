"""Authorized mutation surface and Pages mirror layout.

A routine Journal Maintainer publication or bounded chronological backlog
recovery may only change dated journal articles, journal discovery files
required by Atlas publishing, and generated root compatibility mirrors.
"""

from __future__ import annotations

from datetime import date, timedelta
from html.parser import HTMLParser
import re
import subprocess
from pathlib import Path

from .models import PathCheckResult

MIRROR_PATHS = (
    "index.html",
    "404.html",
    "atlas.json",
    "robots.txt",
    "sitemap.xml",
    "assets/styles.css",
    "assets/app.js",
    "assets/journal.css",
    "schema/atlas.schema.json",
)

MIRROR_TREES = ("journal", "journal-events")

# Routine publication writes. Implementation/CI/docs changes belong in a
# separate PR and are never auto-merge eligible for a journal run.
ROUTINE_WRITE_PREFIXES = (
    "site/journal/",
    "journal/",
    "site/sitemap.xml",
    "sitemap.xml",
)

ROUTINE_WRITE_EXACT = {
    "site/journal/index.html",
    "journal/index.html",
    "site/sitemap.xml",
    "sitemap.xml",
}

ROUTINE_ENTRY_PATTERN = r"^site/journal/\d{4}-\d{2}-\d{2}-[a-z0-9-]+\.html$"
MIRROR_ENTRY_PATTERN = r"^journal/\d{4}-\d{2}-\d{2}-[a-z0-9-]+\.html$"
CANONICAL_ENTRY_RE = re.compile(ROUTINE_ENTRY_PATTERN)
MIRROR_ENTRY_RE = re.compile(MIRROR_ENTRY_PATTERN)
MAX_RECOVERY_ENTRIES = 16


class _JournalMetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.metadata: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "meta":
            return
        values = dict(attrs)
        name = values.get("name")
        content = values.get("content")
        if name in {"mncs:journal-number", "mncs:covered-start", "mncs:covered-end"} and content:
            self.metadata[name] = content


def _article_metadata(html: str) -> tuple[int, date, date] | None:
    parser = _JournalMetadataParser()
    parser.feed(html)
    try:
        return (
            int(parser.metadata["mncs:journal-number"]),
            date.fromisoformat(parser.metadata["mncs:covered-start"]),
            date.fromisoformat(parser.metadata["mncs:covered-end"]),
        )
    except (KeyError, ValueError):
        return None


def _git_blob(root: Path, revision: str, path: str) -> bytes | None:
    result = subprocess.run(
        ["git", "show", f"{revision}:{path}"], cwd=root, capture_output=True,
    )
    return result.stdout if result.returncode == 0 else None


def _latest_base_article(root: Path, base: str) -> tuple[str, tuple[int, date, date]] | None:
    result = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", base, "--", "site/journal"],
        cwd=root, capture_output=True, text=True,
    )
    if result.returncode != 0:
        return None
    articles: list[tuple[str, tuple[int, date, date]]] = []
    for name in result.stdout.splitlines():
        if not CANONICAL_ENTRY_RE.match(name):
            continue
        content = _git_blob(root, base, name)
        metadata = _article_metadata(content.decode("utf-8", errors="replace")) if content else None
        if metadata is not None:
            articles.append((name, metadata))
    return max(articles, key=lambda item: item[1][0]) if articles else None


def iter_mirror_pairs(root: Path):
    site = root / "site"
    for relative in MIRROR_PATHS:
        yield site / relative, root / relative
    for tree in MIRROR_TREES:
        source_root = site / tree
        if not source_root.is_dir():
            continue
        for source in sorted(path for path in source_root.rglob("*") if path.is_file()):
            yield source, root / source.relative_to(site)


def posix_relative(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def is_authorized_routine_path(relative: str) -> bool:
    path = relative.replace("\\", "/").lstrip("./")
    if path in ROUTINE_WRITE_EXACT:
        return True
    if path.startswith("site/journal/") and path.endswith(".html"):
        return True
    if path.startswith("journal/") and path.endswith(".html"):
        return True
    if path in {"site/sitemap.xml", "sitemap.xml"}:
        return True
    return False


def classify_changed_paths(root: Path, changed: list[str]) -> tuple[list[str], list[str]]:
    authorized: list[str] = []
    unexpected: list[str] = []
    for raw in changed:
        relative = raw.replace("\\", "/").lstrip("./")
        if is_authorized_routine_path(relative):
            authorized.append(relative)
        else:
            unexpected.append(relative)
    return authorized, unexpected


def diff_paths(root: Path, *, base: str, head: str = "HEAD") -> tuple[list[str], list[str]]:
    """Return complete base..head paths and status records.

    ``git diff`` against a working tree is insufficient for CI: a clean
    checkout may already contain all PR commits.  The explicit two-revision
    range also includes deletions and rename destinations.
    """
    result = subprocess.run(
        ["git", "diff", "--name-status", "--find-renames", "--find-copies", f"{base}...{head}"],
        cwd=root, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"unable to inspect diff {base}...{head}")
    statuses: list[str] = []
    names: list[str] = []
    for line in result.stdout.splitlines():
        fields = line.split("\t")
        if len(fields) < 2:
            continue
        status = fields[0]
        statuses.append(line)
        # For renames/copies, inspect both old and new paths.
        names.extend(field for field in fields[1:] if field)
    return sorted(set(names)), statuses


def verify_append_only(
    root: Path, *, base: str, head: str = "HEAD", changed: list[str] | None = None,
) -> tuple[bool, list[str]]:
    """Verify the routine mutation contract against committed history."""
    names, statuses = diff_paths(root, base=base, head=head)
    if changed is not None:
        names = sorted(set(changed))
    errors: list[str] = []
    canonical_entries = [name for name in names if CANONICAL_ENTRY_RE.match(name)]
    mirror_entries = [name for name in names if MIRROR_ENTRY_RE.match(name)]
    status_by_name: dict[str, str] = {}
    for record in statuses:
        fields = record.split("\t")
        if len(fields) >= 2:
            status_by_name[fields[1]] = fields[0]
            if len(fields) >= 3:
                status_by_name[fields[2]] = fields[0]
    new_canonical = [name for name in canonical_entries if status_by_name.get(name) == "A"]
    if not new_canonical:
        errors.append("routine publication or backlog recovery must add at least one new canonical article")
    if len(new_canonical) > MAX_RECOVERY_ENTRIES:
        errors.append(
            f"backlog recovery is bounded to {MAX_RECOVERY_ENTRIES} new articles per PR "
            f"(found {len(new_canonical)})"
        )
    for name in canonical_entries:
        if name not in new_canonical:
            errors.append(f"historical journal article changed or deleted: {name}")
    if new_canonical:
        expected_mirrors = {name.replace("site/", "", 1) for name in new_canonical}
        for expected_mirror in sorted(expected_mirrors - set(mirror_entries)):
            errors.append(f"generated mirror missing for new article: {expected_mirror}")
        for unexpected_mirror in sorted(set(mirror_entries) - expected_mirrors):
            errors.append(f"historical journal mirror changed or deleted: {unexpected_mirror}")
        for required in ("site/journal/index.html", "journal/index.html", "site/sitemap.xml", "sitemap.xml"):
            if required not in names:
                errors.append(f"routine publication is missing required discovery update: {required}")
        base_article = _latest_base_article(root, base)
        if base_article is None:
            errors.append("unable to read the latest numbered article and covered period from the base revision")
        else:
            previous_number, _previous_start, previous_end = base_article[1]
            new_metadata: list[tuple[str, int, date, date]] = []
            for name in new_canonical:
                content = _git_blob(root, head, name)
                metadata = _article_metadata(content.decode("utf-8", errors="replace")) if content else None
                if metadata is None:
                    errors.append(f"new article lacks journal number or covered-period metadata: {name}")
                    continue
                number, covered_start, covered_end = metadata
                if covered_end < covered_start:
                    errors.append(f"new article has an inverted covered period: {name}")
                if Path(name).name[:10] != covered_end.isoformat():
                    errors.append(f"new article publication date does not match its covered-period end: {name}")
                new_metadata.append((name, number, covered_start, covered_end))
            new_metadata.sort(key=lambda item: item[1])
            expected_number = previous_number + 1
            expected_start = previous_end + timedelta(days=1)
            for name, number, covered_start, covered_end in new_metadata:
                if number != expected_number:
                    errors.append(
                        f"backlog recovery numbering must continue at {expected_number:03d}: {name} is {number:03d}"
                    )
                if covered_start != expected_start:
                    errors.append(
                        f"backlog recovery periods must be contiguous and non-overlapping; "
                        f"expected {expected_start.isoformat()} but {name} starts {covered_start.isoformat()}"
                    )
                expected_number = number + 1
                expected_start = covered_end + timedelta(days=1)

        for canonical in new_canonical:
            mirror = canonical.replace("site/", "", 1)
            canonical_blob = _git_blob(root, head, canonical)
            mirror_blob = _git_blob(root, head, mirror)
            if canonical_blob is None or mirror_blob is None or canonical_blob != mirror_blob:
                errors.append(f"generated journal mirror does not match new article: {mirror}")
    allowed_support = {"site/journal/index.html", "journal/index.html", "site/sitemap.xml", "sitemap.xml"}
    for name in names:
        if name in allowed_support or name in canonical_entries or name in mirror_entries:
            continue
        errors.append(f"unexpected path in routine diff: {name}")
    return not errors, errors


def check_diff(
    root: Path, *, base: str, head: str = "HEAD",
) -> PathCheckResult:
    changed, _ = diff_paths(root, base=base, head=head)
    authorized, unexpected = classify_changed_paths(root, changed)
    append_only, history_errors = verify_append_only(root, base=base, head=head, changed=changed)
    return PathCheckResult(
        allowed=not unexpected and append_only,
        changed=changed,
        unexpected=unexpected,
        authorized=authorized,
        base=base,
        head=head,
        append_only=append_only,
        history_errors=history_errors,
    )
