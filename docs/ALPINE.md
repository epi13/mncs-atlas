# Offline Atlas for MNCS-Alpine

Use Atlas on a disconnected guest to identify the next owner to consult.
Platform defines the observation contracts. Environment owns bindings and
authority. Fabric owns execution and receipts. Atlas only displays evidence.
It cannot enroll a worker, schedule work, establish capacity or grant access.

## Run locally

From the Atlas checkout, set `MNCS` to the Language executable with profile
0.19 support and `STDLIB` to the mncs-stdlib library directory. The application
uses the standard MNCS launcher and requests no capabilities.

```sh
"$MNCS" run-app mncs/alpine.json --library "$STDLIB" --no-cache </dev/null
```

For a specific task, send `owner observation`, `owner bindings`, `owner execution`
or `owner recovery` on one line. These offline lookups work even when the
provider is down and never attempt the operation.

Empty input displays the declared contracts with unknown evidence. For a
local observation, set `ALPINE` to the MNCS-Alpine checkout and supply a
Platform record. In Bash, check both commands so an upstream failure cannot
be mistaken for a successful observation.

```bash
set -o pipefail
"$MNCS" run-app "$ALPINE/apps/platform-observation.json" --library "$STDLIB" \
  --step-budget 2000000 --no-cache < observation.json |
  "$MNCS" run-app mncs/alpine.json --library "$STDLIB" --no-cache
```

The same pipe accepts stdout from the machine identity and clock consumers.
Only the acknowledgement passes to Atlas. A consumer can accept a record
containing unknown facts. Its success establishes neither live provider
availability nor a verifier verdict.

## Input and trust

The first line must match one of these exact messages.

| Message | Meaning |
| --- | --- |
| `mncs-platform-observation/1 accepted` | Machine observation consumer accepted the record |
| `mncs-alpine-machine-identity/1 accepted` | Identity consumer accepted the record |
| `mncs-platform-clock-observation/1 accepted` | Clock consumer accepted the record |
| `provider unavailable` | Caller reports a missing provider. No second line allowed |

For an acknowledgement, an optional second line carries a caller's summary
for that same record. This is a local Atlas convention. The three consumers
emit only the first line. Omit the second line unless the evidence owner
has supplied currency and any verdict. Atlas cannot authenticate stdin,
check a clock or bind a verdict to a machine. Never use this display as
proof of verification or as an admission signal.

| Second line | Currency | Reported verification |
| --- | --- | --- |
| Absent | UNKNOWN | UNKNOWN |
| `atlas/1 stale` | stale | UNKNOWN |
| `atlas/1 current UNKNOWN` | current | UNKNOWN |
| `atlas/1 current PASS` | current | PASS |
| `atlas/1 current FAIL` | current | FAIL |

The application accepts LF or CRLF and an optional final line ending within
the 1,024-byte application limit. Extra lines, unknown versions, raw machine
data and contradictory fields fail with no stdout. No input is echoed,
persisted or sent to the website.

## Test

Set `TEST_LIB` to the mncs-test native directory. Run from the Atlas root.

```sh
"$MNCS" test tests/alpine/view.mncs --library "$TEST_LIB" \
  --library "$STDLIB" --library mncs --format json
```

The existing offline site builder remains independent. Its optional
`MNCS_ATLAS_NATIVE_RULES` adapter requires a Language CLI supporting
`call --args-json --no-cache`. It passes bounded integers directly without
writing argument files.

## Verified Alpine toolchain

The Alpine 3.25.1 x86_64 lab guest ran the offline application with musl
Language CLI SHA-256
`b91ae8cd492c8161db91687138b746761fda45c86f1a59caf99b3461bc1a16cb`
and the library directory from mncs-stdlib
`093c32bb2c234778ec947f186c616d236bda519e`. Use that pair for replay.
The earlier guest library lacked byte_cursor and byte_writer. The later
`ee07504` revision requires a compiler with the generic slice repair.

For the website, Python 3 and the same guest CLI can reproduce the two
dashboard artifacts and exercise the live policy from the Atlas checkout.

```sh
python3 scripts/build_projection.py "$MNCS" --check
MNCS_ATLAS_NATIVE_RULES="$MNCS" python3 -m unittest tests.test_native_policy
python3 -m http.server 8080 --bind 127.0.0.1 --directory site
```

The HTTP command is a local test server. Browser WASM runs on the viewing
device. The standalone offline application needs neither Python nor HTTP.
