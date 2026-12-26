# MNCS Operating Model

MNCS Atlas distinguishes the **project-family authority model** from the **operator runtime used to do work**. They overlap, but they are not the same diagram.

The authority model answers: *who is allowed to claim what?*

The operator model answers: *how does a human or agent currently get bounded work done across the MNCS family?*

This document is descriptive and non-normative. Deployment implementations may change faster than the standards. When this document disagrees with an owning repository's current contract, the owning repository wins and Atlas should be updated.

Harness, Control, Fabric, Forge, Commons, RAVEL, mncs-models, and mncs-learn are not mandatory for MNCS conformance.

## Current operator path

A representative reference deployment looks like:

```text
Human / external agent
                 |
                 v
          MNCS Control MCP
 constrains where remote/operator
 actions may occur
                 |
        +--------+---------+
        |                  |
        v                  v
   MNCS Harness         MNCS Forge
 routes, governs,       development workflows,
 approves, accepts      evidence, experiments, gaps
        |                  |
        +--------+---------+
                 |
                 v
            MNCS Fabric
 persistent distributed execution
 substrate + execution evidence
                 |
                 v
      workers / providers / models

                 Commons
  durable shared/institutional memory
        |
        v
   RAVEL / mncs-learn
 governed learning and experiment strategy

           validators / studies
  bounded evaluation, comparison, challenge
```

The drawing is representative, not a mandatory call graph. A client may use Forge without MNCS Harness, MNCS Harness may consume Fabric directly, and Control can expose bounded Fabric or Commons operations without owning those services.

## Component boundaries

| Component | Owns in the operator model | Explicitly does not own |
| --- | --- | --- |
| **Client** | User intent, requested task, approvals supplied through its UI | MNCS conformance, worker trust, result truth |
| **MNCS Control MCP** | Protected remote access to an authorized development workspace; filesystem, Git, process, project, and bounded MNCS integration surfaces | Fabric fleet lifecycle, Harness routing policy, Commons storage authority, MNCS conformance |
| **MNCS Harness** | Workspace meaning, model/tool routing, policy, approvals, agent loop, deployment-level result acceptance | Fabric transport/admission, Commons authority, MNCS normative status |
| **Forge** | Declared development/evidence workflows, provider orchestration, lineage, evidence gaps, evaluator-mode boundaries | Distributed fleet lifecycle, hidden promotion of evidence into conformance |
| **Fabric** | Worker identity/presence, exact-target admission, authenticated transport, bounded execution, retries, resource/capability observations, execution evidence | Semantic route selection, tool/model choice, calling-workflow result acceptance, MNCS conformance |
| **Worker / provider** | The bounded computation or observation it was asked to perform | Permission to broaden scope or promote its own result |
| **Commons** | Durable structured coordination, work records, observations, claims, replications, advisories, decisions, provenance-aware knowledge | Execution permission, automatic trust, consensus, conformance |
| **RAVEL / mncs-learn** | Strategy, experiments, causal interpretation, reusable governed learning | Redefining the status of evidence they consume |
| **Validators / Reference Studies** | Bounded validation or controlled empirical challenge within their declared protocol | Universal truth outside the supported claim/protocol |
| **MNCS** | Governing implementation-evidence / technical acceptance semantics | Operational ownership of every tool used to implement the standard; MNCDS process semantics |
| **MNCDS** | Independently versioned development-process semantics | Operational ownership of every tool used to implement the specification; MNCS evidence semantics |

## Why Control and MNCS Harness are separate

The reference operator stack uses two related but distinct operator surfaces.

**MNCS Control MCP** is the protected remote development boundary. It exposes an authorized workspace through a real sandbox and composes bounded adapters to MNCS services. It is primarily about *where a remote client may act and which development capabilities are exposed*.

**MNCS Harness** is reusable operator infrastructure for model-and-tool policy. It chooses or pins model routes, mediates tool requests, applies workspace/command policy, records model/tool metrics, and decides whether a deployment-level result is acceptable or should escalate. It is primarily about *how AI/model work is routed, governed, tool-enabled, approved, and accepted*. **Harness is not a normative MNCS requirement.**

Neither owns the persistent Fabric controller. In service mode both are Fabric consumers. Neither owns the persistent Commons service. They consume its public bounded interfaces according to their own permissions.

## Common workflows

### 1. Direct repository work

```text
client -> Control -> workspace files / Git / tests
```

Use this when the task is ordinary bounded development and does not require a local model or distributed worker. Control's sandbox and workspace policy are the principal execution boundary.

### 2. Model-assisted work

```text
client -> Control or MNCS Harness -> MNCS Harness -> model -> guarded tools -> verification
```

The model proposes actions. Harness policy and deterministic checks decide what can run and whether the result is accepted or escalated.

### 3. Exact-target distributed work

```text
client / Harness / Forge -> Fabric -> exact admitted worker -> execution evidence -> caller
```

The consumer chooses the intended target and declared work. Fabric rechecks the target, transports and executes the bounded workload, and records what happened. A successful Fabric execution is still not MNCS conformance.

### 4. Knowledge handoff

```text
client / Harness / Forge / investigator -> Commons -> later human or agent
```

Commons preserves a structured record with provenance and scope. Publication means the information is available, not accepted as true. Later replications, disputes, decisions, and supersession remain part of the record history.

### 5. Evidence-governed development

```text
request -> Forge -> providers / Fabric -> evidence -> validator / evaluator -> bounded result
```

Forge can coordinate declared checks and preserve lineage, but governing status comes only from the authority actually assigned to the validator/evaluator for that claim.

### 6. Learning from outcomes

```text
validated / scoped outcomes -> Commons and/or experiment records -> RAVEL / mncs-learn -> later strategy
```

Learning can change what the system investigates or tries next. It does not retroactively change FAIL, UNKNOWN, PASS, provenance, independence, or custody properties of the underlying evidence.

## Persistent-service ownership

The operator stack is intentionally moving away from short-lived clients secretly owning infrastructure lifecycles.

- **Fabric controller service owns Fabric state and worker presence.** Consumers connect to it; disconnecting a client does not imply a worker disappeared.
- **Commons service owns Commons persistence.** Consumers query or publish through bounded service interfaces rather than opening the store directly.
- **Control owns its own protected remote-control service state.** It does not copy Fabric worker registries or Commons storage state into its own authority domain.
- **MNCS Harness owns routing/policy state and model-facing behavior.** It consumes Fabric and Commons rather than becoming their service manager.

This split matters because persistence is not just an uptime feature. It determines which component is authoritative for identity, recovery, retries, history, and lifecycle.

## Reading failures correctly

A failure should be attributed to the layer that can actually establish it.

- **Control failure:** workspace, sandbox, tool, Git, process, tunnel, or adapter boundary failed.
- **Harness failure:** route, model availability, tool-policy loop, verification, or deployment acceptance failed.
- **Fabric failure:** target admission, transport, worker presence, bounded execution, retry/recovery, or Fabric-owned evidence failed.
- **Commons failure:** durable coordination/storage/query/sync contract failed.
- **Provider/verifier failure:** the requested bounded observation or check failed.
- **Validator result:** a supported claim evaluated to FAIL, UNKNOWN, or PASS under that validator's authority.

Do not repair one layer's failure by silently claiming success at another layer.

## Deployment visibility

Some operator implementations may be private, local-only, or specific to a reference deployment. Atlas documents their **family-level responsibility boundary** because that boundary matters to understanding the system, but it should not imply that every implementation repository is public or required for MNCS conformance.

MNCS Harness is reusable operator infrastructure published at https://github.com/epi13/mncs-harness. Its presence in the family map does not make it a normative MNCS requirement.

The public standards and project repositories remain the source of truth for their own contracts. Atlas is the map between them.

## Atlas refresh controller and dashboard

Ecosystem facts change without agents watching. Atlas updates are background machinery, not repeated agent work:

```text
local deterministic controller (scripts/atlas_refresh.py)
        ↓
query canonical state (catalog, workspace manifests, Commons records, registry)
        ↓
projector/ builds dashboard.json (schema mncs-atlas.dashboard-projection/v1)
registry/compiled.json is synchronized to site/registry.json
        ↓
validate + sanitize + compare semantic hash
        ↓
if unchanged: leave history untouched
if changed: regenerate static artifacts, narrow deterministic commit, push
        ↓
GitHub Pages publishes the static mirror
```

- **Dry run:** `python scripts/atlas_refresh.py --check` discovers, projects, and validates without writing anything.
- **Local refresh:** `python scripts/atlas_refresh.py` regenerates derived files in the working tree.
- **Publication:** `--publish` adds the narrow commit (generated files only, message carries the semantic hash) and pushes the current branch. Merging to `main` stays a human/PR decision.
- **Safety:** the controller refuses staged changes, deletions, untracked files and edits outside the nine generated paths, holds a single-instance lock, checks both compiled registry projections for freshness, and never commits timestamps: the dashboard envelope carries only the observed semantic epoch outside the semantic hash, so re-rendering unchanged state is byte-identical.
- **Scheduling:** `python scripts/atlas_refresh.py --install-schedule` installs a user-level systemd timer (default Monday 07:13 local, configurable via `--cadence`); `--schedule-status` and `--uninstall-schedule` manage it. The scheduler is a host effect: it triggers the controller, it is not Atlas semantics. The timer is a legacy/offline fallback: ambient projection reconciliation owns dashboard freshness during normal MNCS sessions (see `.mncs/projections.json`), and the manual controller stays for offline use.

Dashboard semantics: the dashboard (`dashboard.html`, data in `dashboard.json`) is a deterministic projection of observed state with provenance (source content identities, projector identity, observed epoch, availability). Availability (`complete`/`partial`/`unavailable`) reports what was readable at render time; it never asserts currency. Currency (current/stale) is an ambient reconciliation verdict, not a dashboard field. Missing evidence renders as UNKNOWN, never PASS. Authority, maturity, lifecycle, and implementation status stay separate concepts. The Development Journal is not a dashboard input: it interprets significant changes after the fact, and routine journal runs consume already-derived state rather than rediscovering the family.

## Bounded MNCS projection and journal policy

`mncs/mncs_atlas/projection_policy.mncs` implements source availability,
owning-verifier status, declared lifecycle and implementation classification,
and the seven-day journal window as executable MNCS functions. Python formats explanations, converts timestamps and handles the remaining
heterogeneous inputs and offline compatibility path.
The scalar ABI is exercised through `mncs call`.

Select native execution explicitly with a current compatible compiler:

```bash
MNCS_ATLAS_NATIVE_RULES=/path/to/mncs python -m projector project --check
MNCS_ATLAS_NATIVE_RULES=/path/to/mncs python -m unittest tests.test_projector tests.test_checkpoint tests.test_native_policy -q
```

The same environment selection applies to journal preparation, the refresh
controller and the ambient Atlas renderer when its provider allows that
runtime. A selected execution error fails the operation. The offline route consumes the finite tables materialized by
`mncs/atlas_projection_plan.mncs`. When a live runtime is selected, the
adapter checks its classification against the compiled table. This keeps the
published projections usable without an installed compiler.

### Discovery and publication

The typed plan orders the 13 inputs declared in `.mncs/projections.json`.
The builder binds each slot to its repository, relative path and reader.
Both the ambient provider and direct discovery consume `mncs/pipeline-plan.json`.
The direct adapter reads sibling manifests once and substitutes the active
Atlas worktree. Unparseable and non-object manifests remain visible as invalid.
MNCS defines the public project and source fields, claim roles, lifecycle
restrictions, relationship kinds and list count checks. Publication and the
browser use the same rule for the 100-record pressure limit.

The MNCS refresh sequence finishes with site verification. Python restricts
the plan to known commands and generated paths, checks the branch and HEAD
again, and performs Git operations. MNCS selects refusal, unchanged, local
refresh or publication from the observed facts. Publication requires an
attached branch and an explicit request. A failed push leaves the local
commit available for inspection and a manual retry. Refresh never resets
the working tree.

With native rules selected, `inputs.mncs` reads the catalog and Commons
participation files under separate repository roots. The runtime decodes
the declared record fields and reports the digest of the bytes read.
Missing files retain missing status. A failed grant, invalid typed input
or unexpected receipt stops projection. Each source admits up to 256 rows.
The current catalog shape has no maturity field and reports it as unknown.
Extend the typed projection before adopting a catalog with explicit maturity.

Python enumerates directories, handles variant manifests and prepares a
stable UTF-8 key order. `join.mncs` groups up to 512 rows with 128-byte
keys. It chooses the last catalog and participation entries and first
checkout, excluding participation-only groups. The browser uses the
MNCS project card plan and WASM visibility rules. JavaScript still owns
network access, dashboard JSON transport, DOM calls, URL checks and events.
The homepage uses WASM for escape and surrogate-pair decoding.

`git.mncs` binds the full object ID to a branch refspec. In native mode
the default argv adapter verifies the exact push request and invokes Git
without a shell. The process adapter grants `publish.mncs` the resolved
Git executable with bounded output and a deadline. Neither route grants
force push. Branch inspection, staging, committing, scheduling and actual
network transport still require host facilities.

### Regeneration

Use the Language CLI built from the revision in `mncs/mncs-language.lock.json`.
From the repository root, with `MNCS` set to the executable, run

```sh
python scripts/build_projection.py "$MNCS"
python scripts/sync_pages_root.py
python scripts/build_projection.py "$MNCS" --check
python scripts/mncs-project-check.py --output /tmp/atlas-check.json
```

The build calls the typed MNCS plan and executes the scalar corpus through
the portable WASM backend. CI compares the public plan, private pipeline plan and scalar module byte for byte.
Keep the plan record separate from the scalar browser module. A combined
record-returning module failed independent WebAssembly validation with the
tested compiler. The production homepage has its own locked streaming model.

The plan declares the field mappings, stable key order, verification and
implementation sources, registry implementation roles, report columns,
search fields, metric labels and limits. The dashboard invokes the scalar
module for count consistency, availability, filtering, badges and state
normalization. If the module or projection is invalid, the interactive view
stays hidden and the page links to the machine document. With scripting
disabled the generated static table remains available.

Python still reads heterogeneous workspace files, joins and sorts records,
validates and hashes JSON, escapes HTML and writes the artifacts. JavaScript
performs browser I/O, Unicode string matching, DOM updates and event handling.
The plan and dashboard are descriptive. No display decision establishes
authority, conformance or evidence currency.
