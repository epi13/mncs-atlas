# Gen-10 Native MNCS Atlas Bootstrap, Continuity, and Dashboard Projections

The native MNCS journal, dashboard and orchestrator live in `src/atlas/`, with tests in `tests/native/`. Atlas still uses Python for verification, generation and journal maintenance, and JavaScript for the published site. The [bootstrap measurements](native-bootstrap.md) describe the native prototype at `ddf7ac2`.

## Native Modules

- `src/atlas/journal.mncs` (`mncs.atlas.journal.v1`) — semantic journal & continuity store distinguishing `AuthoritativeFact`, `ObservedEvent`, `Hypothesis`, `ProposedDecision`, and `VerifiedOutcome` (refusing model self-promotion without deterministic evidence), cross-repo compiler/operational pressure deduplication (`affected_repo_mask`), verified correction propagation (superseding prior open pressures while retaining provenance), and restart recovery rejecting uncommitted entries.
- `src/atlas/dashboard.mncs` (`mncs.atlas.dashboard.v1`) — strictly derived `DashboardSnapshot` computed from the authoritative journal plus deterministic bounded `ContextCapsule` (`mncs-atlas.context-capsule/v1`) semantic retrieval and compaction with explicit freshness checks.
- `src/atlas/orchestrator.mncs` (`mncs.atlas.orchestrator.v1`) — end-to-end continuity orchestrator integrating `mncs-atlas`, `mncs-doctor`, `mncs-debug`, `mncs-vm`, `mncs-environment`, and `mncs-stdlib`, plus native CLI command parsing (`context`, `owner`, `capability`, `related`, `decisions`, `find`, `journal`, `dashboard`, `pressures`, `validate`) and standalone `atlas_record_and_project` entry point.

## Standalone Bootstrap & Measurements

- **VM artifact**: `sha256:1fdaf539b86b3d2b8b25026b411890175c991ea5dce8aa3088df0e552fc2b142` (12.271 s MNCS → VM artifact).
- **Transitional standalone ELF** (`mncs.atlas.orchestrator.v1::atlas_record_and_project` via Gen-10 → transitional C11 → `gcc -O2 -lm`, 52.938 s):
  - Footprint: **713,240 bytes** (~696.5 KiB)
  - Peak RSS: **4,244 KiB** (~4.1 MiB)
  - Local continuity workflow latency (under `env -i PATH=/nonexistent`): **1.52 ms/call** (**659.6 calls/s**)
- **Durable persistence boundary**: Actual persistent disk journal/index writes in a standalone resident Atlas daemon remain gated on native durable file I/O & atomic replace capability bindings in `mncs-language`/`mncs-compiler`/`mncs-platform` (explicitly tracked; in-memory state transitions are never reported as durable disk persistence).
