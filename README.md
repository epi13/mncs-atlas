# MNCS Atlas

[![MNCS checks](https://epi13.github.io/mncs-atlas/evidence/mncs-badge.svg)](https://epi13.github.io/mncs-atlas/evidence/mncs-badge.json)

Atlas publishes a [family registry](site/registry.html), [dashboard](site/dashboard.html) and [development journal](site/journal/index.html). Open the static pages directly or read their adjacent JSON snapshots. The site requires no client scripts.

## Agent orientation CLI (native Gen-10 MNCS)

Run `mncs-atlas` (or `bin/mncs-atlas`) from the workspace root (`Projects`) or `mncs-atlas` for bounded, freshness-tagged, pure-MNCS ecosystem orientation without reading multiple repositories:

```bash
mncs-atlas orient
mncs-atlas context <project>
mncs-atlas owner <capability>
mncs-atlas related <project>
mncs-atlas decisions <project>
mncs-atlas capabilities
mncs-atlas find <query>
```

## Native checks

See [native journal recovery and handoff](docs/NATIVE_ARCHIVE.md) for isolated archive import, evidence lookup and correction replay.

Use mncs-gen10 on PATH and sibling checkouts pinned in the native workflow. On Windows prefix commands with `mncs-gen10.exe run-launcher`. The [CI workflow](.github/workflows/ci.yml) pins the producer and library revisions and documents the cross-project integration test.

```bash
bin/mncs-atlas registry --grant-structured atlas_input --step-budget 10000000 --no-cache
bin/mncs-atlas journal-dashboard-tests --step-budget 128000000 --format json
```

The registry validator returns the number of projects matched across the catalog and publication. Zero means validation failed. A structured read error also fails verification. Atlas CI checks duplicate rejection, native recovery, cross-project continuity, the admission and scene corpora, the projection plan and four locked WASM binaries. The family badge covers snapshot structure and mirror checks only.

## Publication boundaries

The source of the published site is `site/`. Keep its compatibility mirror at the repository root byte-identical. Pages runs Atlas CI before deployment. The [WASM artifacts](site/experimental-atlas.html) are available for offline consumers.

The [live dashboard](site/live/activity.html) and [rolling journal](site/live/week.html) are rendered by [MNCS maintenance](mncs/mncs_atlas/maintenance.mncs) on each Pages build. See [maintenance operations](docs/NATIVE_MAINTENANCE.md) for the evidence scope and publication gates. The registry, numbered journal archive and full family projection remain snapshots.

MNCS Atlas is the front door for the wider MNCS project family. Individual repositories keep their own detailed, authoritative documentation; Atlas explains the larger research program, keeps family terminology consistent, shows how the pieces fit together, distinguishes authority from operator topology, and gives humans and agents a reliable place to start.

**Normative / specification authority** lives in two independently versioned repositories:

- [MNCS](https://github.com/epi13/machine-native-complexity-standard) — Machine-Native Complexity Standard, the normative implementation-evidence standard.
- [MNCDS](https://github.com/epi13/machine-native-complexity-development-specification) — Machine-Native Complexity Development Specification, the independently versioned development-process specification.

The family also contains non-normative specifications, operator infrastructure, research, learning, validation, and orientation projects. Family membership does not itself create runtime dependency or normative authority.

[MNCS Rights & Provenance](https://github.com/epi13/mncs-rights-provenance) is now an official **Incubating** family project. It develops machine-native provenance and rights evidence for artifact origin, transformation lineage, contribution provenance, authorship uncertainty, rights basis, and artifact licensing while intentionally remaining non-normative and not replacing Apache-2.0.

Harness, Control, Fabric, Forge, Commons, RAVEL, mncs-models, mncs-learn, validators, language research, reference studies, Rights & Provenance, and Atlas itself are not mandatory for MNCS conformance unless a future governing specification explicitly adopts a requirement.

## Offline Atlas for MNCS-Alpine

[Run the MNCS application](docs/ALPINE.md) to see who owns each capability
or inspect a local Alpine consumer acknowledgement. The application works
without a browser, Python, network access or a running Environment service.
It sends no machine data to the family site.

## What Atlas is for

Atlas should answer the questions that do not belong in any one project README:

- What is MNCS and what problem is the project family investigating?
- What is the difference between MNCS and MNCDS?
- Which repository owns which responsibility?
- How do Forge, Fabric, Commons, RAVEL, mncs-models, mncs-learn, Rights & Provenance, the language work, validators, and studies relate?
- How do current operator components such as MNCS Control MCP and MNCS Harness fit without becoming normative requirements?
- Where does authority live, and where does it explicitly *not* live?
- Which persistent service owns worker presence, execution history, knowledge state, routing policy, or remote-control state?
- What should a new human contributor or coding agent read before changing anything?
- Which terminology should mean the same thing across repositories?
- What is the maturity posture and authority class of each family component?

Atlas intentionally does **not** duplicate detailed implementation documentation. When a repository README, specification, RFC, schema, or source file is authoritative for a local question, Atlas links there instead.

## Authority map vs operating model

Atlas deliberately keeps two related views:

- [Architecture](docs/ARCHITECTURE.md) answers **who is allowed to claim what?**
- [Operating model](docs/OPERATING_MODEL.md) answers **how does the reference operator stack actually get bounded work done?**

That distinction prevents protected remote control, model routing, persistent execution, knowledge storage, institutional provenance, and normative evaluation from collapsing into one vague "control plane."
## Family documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Operating model](docs/OPERATING_MODEL.md)
- [Project directory](docs/PROJECTS.md)
- [Terminology](docs/TERMINOLOGY.md)
- [Maturity model](docs/MATURITY.md)
- [Machine orientation contract](docs/MACHINE_ORIENTATION.md)
- [Journal Maintainer contract](docs/JOURNAL_MAINTAINER.md)
- [Journal Maintainer implementation](docs/JOURNAL_MAINTAINER_IMPLEMENTATION.md)
- [Agent orientation](AGENTS.md)
- [Contributing](CONTRIBUTING.md)
- [Machine-readable Atlas](site/atlas.json)
- [Atlas schema](site/schema/atlas.schema.json)
- [Compiled family registry](site/registry.json)
- [Registry schema](site/schema/registry.schema.json)
- [Family registry contract](docs/REGISTRY.md)
- [Atlas MNCS/WASM conversion record](docs/ATLAS-WASM-MIGRATION.md)
- [MNCS browser host boundary](docs/MNCS-BROWSER-HOST.md)
