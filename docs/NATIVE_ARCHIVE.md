# Atlas journal recovery and handoff

The public source is the three signed JSON events and HEAD in
[site/journal-events](../site/journal-events) at f10960e. The copies under
journal-events match them. The numbered editorial archive remains separate.
This is an isolated, single-writer import and a scoped correction consumer.
It does not issue new public events or verify issuer signatures. For public
admission see [the journal contract](JOURNAL_EVENTS.md).

## Reproduce the import

Use a trusted, private directory with one writer. Do not grant the checkout
itself. Use the Gen-10 bytecode CLI and sibling sources matching the pins in
[Atlas CI](../.github/workflows/ci.yml). The resolver needs the environment
module under its namespace. From the Atlas checkout run the following in Bash.

```bash
base=$PWD
root=$(mktemp -d)
mkdir -p "$root/lib/mncs/environment" "$root/lib/mncs/platform" "$root/store"
cp ../mncs-environment/src/env/live_ops.mncs "$root/lib/mncs/environment/"
cp ../mncs-platform/src/platform/{process_live,fs_durable}.mncs "$root/lib/mncs/platform/"
cp site/journal-events/{HEAD,je-*.json} .mncs/project.json "$root/store/"
libs=(--library "$root/lib" --library "$base/../mncs-doc/native"
      --library "$base/../mncs-stdlib/library" --library "$base/../mncs-test/native")
atlas() {
  mncs-gen10 run-app apps/atlas.json "${libs[@]}" --step-budget 80000000 \
    --grant-fs "fs_root=$root/store" -- "$@"
}
atlas migrate
atlas validate
atlas enter
atlas find je-127088fa21f1
atlas find epi13/mncs-language
atlas find 'journal-canonicalization campaign'
atlas find mncs-atlas@04a8e31ebaa26b78ecb2e2aa0a9692ef1ed2df05
atlas dashboard
```

For the external pressure lookup, copy the unchanged Commons record from
a496d1d at pressures/records/MNCS-LANG-4219A56741DB.json into the store.
Use `atlas pressure packed-bounded-view-lifetime` or the pressure ID. A
changed snapshot needs review. Atlas neither updates Commons nor treats an
old note as current replication evidence.

The archive lock contains reviewed file hashes and offsets into those exact
bytes. Find selects the newest matching primary project, campaign, ID, first
evidence URI or digest. Pass a predecessor digest to follow an edge. This
bounded lookup reads selected fields from at most three files and hashes
the matching file. Validate checks all files. A changed HEAD or source
format requires a new lock. Migration builds a 64-byte candidate table from
the verified records. Each bucket contains a bit for each matching
event. Hash collisions require exact field comparison. If the table
is missing or corrupt, find falls back to the bounded source fields.
Run `atlas reindex` to rebuild it. Exit 3 during migration means the
archive committed but indexing failed. Rebuilding took 2.09 s. The
genesis lookup took 1.76 s with the index, 1.74 s without it and 1.69 s
after rebuilding. These single runs show no clear latency improvement. The structured reader returned "structured artifact is
neither a generic envelope nor a schema-versioned document" for the original
schema field. Reproduce by using structured_read on an unmodified event
with mncs.journal.event.v1. The importer uses filesystem reads instead.

Each archived file is staged, checked, synchronized, renamed, synchronized
and checked again. Only the final commit marker exposes the snapshot. A
partial stage is never read as committed. Preserve failed stores for analysis
and retry in a fresh directory. Switching back to the untouched source
requires no reverse migration. These tests cover process exits, not power
loss or concurrent writers. The runtime can renumber directory entries on
creation. The importer reacquires the source index after staging.

## Reproduce the pressure and handoff

The regression test caught a hypothesis closing an open pressure. To run it
against the old implementation without changing this checkout, use the
following after the import and entry above. The baseline test must fail on
the new assertion. Only supply trusted Test output in this directory. The
structured grant reads the current directory, which must equal fs_root.

```bash
mkdir "$root/old"
git archive f10960e src | tar -x -C "$root/old"
suite=tests/native/journal_dashboard_tests.mncs
mncs-gen10 test "$suite" --library "$root/old/src" --library ../mncs-test/native \
  --format json > "$root/store/before.json" || jq -e '.verdict=="FAIL"' "$root/store/before.json"
mncs-gen10 test "$suite" --library src --library ../mncs-test/native \
  --format json > "$root/store/after.json"
correction() (
  cd "$root/store" || exit 1
  mncs-gen10 call "$base/src/atlas/correction.mncs" --library "$base/src" \
    "${libs[@]}" --module mncs.atlas.correction.v1 --function "$1" \
    --args-json '[]' --grant-structured atlas_input --grant-fs "fs_root=$PWD" \
    --step-budget 80000000
)
correction checkpoint | jq -e '.call.returned[0].boolean.value'
correction resume | jq -er '.call.returned[0].sequence.values | map(.byte.value) | implode | fromjson'
atlas context
atlas dashboard
```

The adapter checks the exact test identity, assertion 97102, native suite
authority, individual and overall FAIL then PASS, and different artifact
digests. UNKNOWN cannot close the pressure. The persisted pair uses Atlas
journal admission and supersession. The correction marker binds both
complete reports and the packet. A storage writer could replace all three
and recompute a marker. This is integrity checking within trusted storage,
not an independent attestation. Keep the two receipts with the record.
Do not ingest arbitrary logs. The adapter addresses this regression only.
The local Doc projection is atlas.md and may contain a JSON correction.
The public dashboard and editorial pages are untouched.

## Coverage and measured limits

| Earlier surface | Current qualification | Remaining work |
| --- | --- | --- |
| Pre-0b44950 journal maintainer, query, chain and admission | Byte-preserving archive, trust labels, scoped lookup and digest traversal | Live signing, general append, evolving index and multiwriter recovery |
| Registry context, decisions, dashboard and weekly editorial generation | Existing registry checks and maintenance remain. The archive adds scoped handoff and Doc readback | General decision search and automatic dashboard refresh |
| Environment AT01 example and Control orchestration | Native entry, checkpoint and independent process continuation in an isolated store | Installed consumer rollout, Control and broad ambient reuse |
| Commons, RAVEL, Doctor, Debug, Harness and Test | One pinned Commons record, existing integration suites and direct Test evidence | Live cross-owner refresh, RAVEL reuse and Harness provenance |

No installed Atlas executable was found in the user bin directory. Local
Atlas application data held a refresh lock. An older campaign checkout
still contains Python sources. No installed service was retired. The
historical event files remain canonical. No full machine-wide dependency
inventory, before/after agent effort comparison or independent agent
investigation count is available.

On Fedora the Gen-10 CLI SHA-256 was
`bc370c85ddddad5acaedd0c0339652c8089abe5273657ad1fc9c91d1e48413dd`.
Single-process wall times include startup and cache costs. Each row used a
new process. Environment used the companion atlas-entry branch.

| Operation | Seconds | Peak RSS KiB |
| --- | ---: | ---: |
| Import 9,585 bytes and commit | 8.03 | 431176 |
| Cold validation | 1.85 | 160548 |
| Environment entry | 7.14 | 447924 |
| Publish correction and checkpoint | 9.65 | 526000 |
| Environment resume | 2.97 | 166092 |
| Environment knowledge | 3.01 | 165624 |
| Doc projection | 3.01 | 160480 |

Archive growth was 9,585 bytes plus a 32-byte marker. The historical
packet was 464 bytes. The correction added 932 bytes and a 32-byte seal
excluding original Test receipts, caches and derived projections. A changed
receipt caused knowledge retrieval to fail. A separate Alpine 3.25.1
container with a glibc runtime completed archive migration, validation,
entry and projection. The musl VM ran the compact link check in a 64 MiB
container at 24,844–25,188 KiB peak RSS.

The [edge validator](../src/atlas/edge.mncs) compared each actual parent
digest with the next event's previous_event_digest, then compared genesis
with the last event's previous_event_digest. All workers returned true,
true, false. Only this compact link check ran remotely. Linux used the
musl VM artifact 89e1832d228f6ed3e8cb9f027d63f7ba539e8b9614efcf82de74a61d0a7d89f2.
FreeBSD compiled the same selected SSA once as a small portable C11 test.

| Fabric worker | Receipt identity |
| --- | --- |
| raspberry-pi | d2dff8746174e7549fe979f9bcc2ac092a327d0087c9ad54f8f3c7d034dd838b |
| collamore02-alpine | 722006ed02c1191cf2763653147bd242d2e800d4d207879e4a77cf2228f49ba9 |
| worker-04 | 437e9977fd4224d5388cbf4edc5efc6b63e286a0e21794ce6d715989c499c598 |
