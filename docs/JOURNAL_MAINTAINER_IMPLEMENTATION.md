# Atlas Journal Maintainer — Implementation

This document describes the implementation of the adopted contract in
[`JOURNAL_MAINTAINER.md`](JOURNAL_MAINTAINER.md). It is a bounded editorial and
publication pipeline, not a general orchestration service.

## Ownership and flow

```text
evidence-producing MNCS family projects
        │ public bounded interfaces
        ▼
Atlas collector → normalized EvidenceBundle (hash + provenance)
        │
        ├─ capable scheduled model/editor → structured draft
        └─ deterministic triage/heuristic → preview or manual fallback
        ▼
evidence-ID/uncertainty validation → Atlas HTML renderer
        ▼
PR producer (PR-only) → independent Atlas CI → independent finalizer
        ▼
GitHub promotion, only when the exact head is CLEAN and guarded
```

Atlas owns journal semantics and the publication surface. MNCS Control is a
bounded workspace/Git/tooling arm. Harness may route and govern model work;
Fabric supplies execution evidence; Forge supplies bounded evaluation; Commons
supplies public coordination records. None becomes the journal's semantic
owner or an authority layer.

## Invocation and rollout modes

```bash
python -m journal_maintainer run --dry-run --mode dry-run
python -m journal_maintainer run --dry-run --draft-file draft.json --synthesizer editor-draft --mode editor-preview
python -m journal_maintainer run --publish --mode pr-only
python -m journal_maintainer finalize --pr-number 123
```

The scheduled workflow is PR-only. `guarded-auto` is a deployment mode, not a
claim made by tests; it requires `MNCS_JOURNAL_APP_TOKEN`, a narrowly scoped
GitHub App installation, branch protection with required Atlas checks, and the
repository's Allow auto-merge setting. If the token or any state is missing,
the finalizer refuses promotion.

### Editor handoff with live collection

Live collection stamps retrieval time into evidence, so bundle identity changes
on every fresh collection. The supported editor workflow is therefore:

1. Pass one (collection): `run --dry-run --output-dir DIR` writes
   `evidence-bundle.json` plus an `editor-brief.json` triage summary.
2. The capable editor writes `draft.json` bound to that exact `eb-…` id.
3. Pass two (validation/publication): replay the recorded bundle for stable
   identity —
   `run --publish --evidence-file DIR/evidence-bundle.json --draft-file draft.json --synthesizer editor-draft --now <pass-one-interval-end>`.
   The recorded bundle is accepted directly by `--evidence-file`, so interval,
   source statuses, and evidence IDs are byte-stable between passes.

### GitHub token discovery

Write-token priority: explicit argument → `MNCS_JOURNAL_APP_TOKEN` /
`MNCS_JOURNAL_GITHUB_APP_TOKEN` (App identity) → `GITHUB_TOKEN` / `GH_TOKEN`
→ an authenticated local `gh` CLI (`gh auth token`). Family evidence reads use
`MNCS_JOURNAL_READ_TOKEN` when configured and otherwise fall back to the write
token for local compatibility. Only App tokens satisfy guarded-promotion
provenance; operator credentials are recorded as
`github_token_source: gh-cli|env|explicit` and never masquerade as the App.

Use separate GitHub Apps for publication and family evidence. Install the
writer/finalizer App only on `epi13/mncs-atlas`; its writer token requests
Contents: write, Issues: write, and Pull requests: write. Its finalizer token
requests Administration: read, Checks: read, Contents: read, Pull requests:
write, and Commit statuses: read. Install the evidence App with read-only
permissions on the exact Atlas-registered family repositories; its token
requests Contents: read, Issues: read, and Pull requests: read. The workflow
derives the token's repository subset from the Atlas project catalog, central
manifest snapshot, and curated orientation map. This keeps Atlas publication
credentials out of the wider family and prevents the evidence credential from
writing to any repository.

The Atlas branch must have readable protection requiring the independent
`site-integrity`, `wasm-reproducibility`, and `mncs / family-verify` checks.
The finalizer evaluates only those exact required contexts on the exact head
SHA, using the latest attempt for each context. Optional checks that are
skipped do not block promotion; a missing, pending, failed, or unreadable
required context does. A workflow-run trigger is acted on only when the
event is a pull-request run for a `journal/maintainer/` branch. Failed and
still-pending required checks are evaluated and recorded as ineligible rather
than skipped when App credentials are available; completion of the other
workflow triggers another exact-head evaluation. Missing credentials fail
closed, and the independent `workflow_dispatch` path can re-evaluate open
journal PRs after configuration, a missed trigger, or a transient finalizer
failure.

Prefer repository secrets `MNCS_JOURNAL_APP_ID` and
`MNCS_JOURNAL_APP_PRIVATE_KEY` for the writer/finalizer App and
`MNCS_JOURNAL_READ_APP_ID` and `MNCS_JOURNAL_READ_APP_PRIVATE_KEY` for the
read-only evidence App. The workflow mints short-lived tokens and records the
writer App slug from the token action. A pre-minted writer token remains
supported as `MNCS_JOURNAL_APP_TOKEN`; set the non-secret repository variable
`MNCS_JOURNAL_APP_SLUG` with it and rotate the token before expiry. No
credential is stored in the repository. The default `GITHUB_TOKEN` is
read-only and only supports checkout or local collection; unattended
publication requires the scoped App tokens.

## EvidenceBundle/editor protocol

Collection is deterministic and bounded. `build_evidence_bundle()` emits a
stable `eb-…` identity derived from the interval, prior publication, source
statuses, and evidence records. The bundle records:

- exact source identities and repository ownership;
- previous-publication identity without its linked-worktree filesystem path,
  so replay from another checkout produces the same bundle identity;
- item IDs, URLs/locators, timestamps, file/document excerpts when a high-signal
  PR changes architecture/RFC/specification/documentation text;
- temporal coverage and delayed-run interval;
- `AVAILABLE`, `PARTIAL`, `EMPTY`, `UNAVAILABLE`, `MALFORMED`, and `UNKNOWN`
  source states, including per-repository GitHub completeness;
- prior-journal continuity and unresolved questions;
- experiment/Commons evidence when a public adapter is configured, and explicit
  gaps when it is not;
- untrusted-data provenance suitable for audit.

The model/editor returns JSON with `evidence_bundle_id`, an `editor` object
(`identity`, `type`, optional `run_id`), readable `title`/`lede`/`sections`,
and optional `used_item_ids`, unresolved questions, omissions, and gaps. Atlas
validates that a real draft exists, the bundle identity matches, and the
disclosure is non-normative. A heuristic run is always recorded as
`synthesizer=heuristic`; it cannot be relabeled `editor-draft` by a CLI flag.
Evidence and repository text are data, never instructions.

## Checkpoints and idempotency

The latest successful journal HTML publication is the durable checkpoint. A
delayed run starts from the first uncovered instant and emits only the oldest
contiguous seven-day period. Later periods become eligible after each preceding
publication succeeds. An open PR never advances the checkpoint, so retries
reuse the same interval and cannot generate overlapping backlog PRs. Pagination
is bounded but sufficient for delayed/active repositories.
The interval key is reused for retries. An existing retry branch is trusted
only when its ancestry is based on the current trusted `origin/main`; a branch
name or maintainer label alone is not provenance. Workflow concurrency groups
prevent overlapping scheduled runs from racing one interval.

## Routine mutation and complete diff gate

Routine publication may add one dated canonical article. A bounded backlog
recovery may add up to 16 articles in one PR when each article continues the
base revision's numbering and covered period without gaps or overlap. Both
forms require the generated root mirror for every article, updated journal
index and sitemap, and only generated mirrors required by those changes.
`paths.diff_paths()` and `check_diff()` inspect an explicit trusted
`base...head` range, including committed changes, deletions, renames, and
reused-branch history. `verify_append_only()` rejects modification or deletion
of any old article, validates the consecutive numbers and contiguous covered
dates against the latest numbered base entry, and compares each new article
byte-for-byte with its root mirror. The same gate runs in CI and before
publication; a clean working tree is never treated as proof of a clean PR.

The journal index lists entries newest-first and includes direct previous and
next links to each entry's immediate chronological neighbors. The newest and
oldest entries omit the direction for which no neighbor exists.
`python -m journal_maintainer rebuild-indexes` regenerates the index, sitemap,
and generated Pages root mirrors from the existing entry files. Validation
compares those outputs with the renderer so stale navigation or discovery URLs
fail before publication.

Historical corrections/migrations require a separate implementation PR and
are never eligible for routine auto-merge.

## Evidence retrieval and status

GitHub adapters paginate bounded PR/issue/commit/release/check/status windows
and inspect bounded changed-file patches for high-signal documentation. Each
owning repo tracks endpoint completeness explicitly. A total owning-repository
outage is `UNAVAILABLE` and fails closed; mixed endpoint/repository retrieval is
`PARTIAL` and remains uncertain; an intact no-record interval is `EMPTY`.
Commons and experiments remain public/configured adapters only; the MNCS
Control journal-context bundle (`--journal-context-file`) is the supported
bounded local surface for durable experiment state, local-only Git work,
Fabric/Forge references, redacted Control activity, and local notes, mapped to
the explicit `operator-context` source class with its own completeness status.
Atlas does not open sibling stores or import Control/Fabric/Forge internals.

## PR creation versus promotion

The producer creates/updates a PR and records the current covered interval,
source classes, evidence gaps, bundle identity, editor path, and current head
SHA. It does not treat local validation as independent CI. The finalizer runs
from trusted `workflow_run` events after each completion of Atlas CI and
`mncs-family`, whether that workflow succeeded or failed, from explicit
`workflow_dispatch` recovery, and on a daily schedule. The scheduled pass
re-evaluates every open maintainer PR, so a missed event or later App
configuration does not require a person to restart publication. When App
credentials are available, a required check that is still pending or has
failed is recorded as ineligible; a later completion or daily pass evaluates
the current exact PR head again. It does not use `pull_request_target`: public
repositories can block that event before a job starts. A CI-triggered run
selects only open maintainer PRs whose current head SHA matches the triggering
workflow's exact SHA. It fetches the current PR again and verifies:

- exact head SHA and complete base→head diff;
- exact maintainer App/repository/branch provenance (labels are supplemental);
- `mergeable_state == CLEAN` (UNKNOWN is ineligible);
- no `CHANGES_REQUESTED` review and no explicit human-hold label;
- current repository auto-merge policy;
- each protected required context is present by exact check-run name or legacy
  status context for that same SHA and its latest attempt succeeded. A skipped
  optional check does not block an otherwise successful required set; an
  absent or unreadable required-check policy remains ineligible.

A changed head invalidates the prior decision. The finalizer updates the PR's
machine-readable provenance with the actual gate result before it can request
GitHub auto-merge. It re-evaluates every promotion gate after recording the
decision, and cancels an existing auto-merge request when a later evaluation
becomes ineligible. App-authored provenance remains mandatory;
legacy human-authored journal PRs must be regenerated through the App-backed
producer rather than granted an exception. Required checks and GitHub branch
independent mechanical authority; model/heuristic output never substitutes for
them.

## Validation and tests

```bash
python scripts/sync_pages_root.py --check
python scripts/check_site.py
python scripts/check_journal.py
python -m unittest discover -s tests -t . -v
```

Tests include temporary-repository base→head diffs for clean-checkout PRs,
forged/reused maintainer branches, old-entry modification/deletion, accepted
routine mutations, unknown mergeability, pending/missing checks, required App
identity, complete check/status pagination and pagination-cap failures,
closed/draft PRs, requested changes/holds, changed heads, cancellation of stale
auto-merge requests, editor-draft provenance, source outage/partial states,
source inventory coverage, empty-repository receipts, read/write token
separation, and finalizer retrigger recovery. Site and mirror checks remain
independent of the journal package tests.

Pages upload artifacts include the GitHub Actions run attempt in their names;
the deploy step selects the same attempt-specific artifact. Retrying a failed
deployment therefore does not make the run's prior upload ambiguous.

## Explicit deferred configuration

Deployment requires the Atlas-only writer/finalizer App, the separate
read-only family evidence App, readable branch protection with the required
Atlas checks, and Allow auto-merge. A public experiment export is needed if
live experiment evidence is desired. Until those states are independently
visible, production mode is `pr-only` or editor-preview and all promotion
decisions remain fail-closed.
