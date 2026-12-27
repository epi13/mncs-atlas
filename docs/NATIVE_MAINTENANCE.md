# Native maintenance

Pages requests a rebuild at 00:17, 06:17, 12:17 and 18:17 UTC, on publication changes to main, and by manual dispatch. A scheduled run may start late. Atlas CI builds the same artifact on pull requests without publishing it.

## What changes

The live dashboard, its JSON feed and the rolling journal are the three files under `site/live/` in the Pages artifact. The checked-in copies are an offline example. Publication replaces them in the staging checkout only. Git history and the numbered journal stay untouched. Each run retains the generated files as an Actions artifact for 30 days.

The dashboard tracks Atlas, Compiler, Language, Stdlib, Test and VM. The broader ecosystem table, pressure records and verification declarations below it are a separate snapshot. The journal editor compares consecutive seven-day windows and quotes the latest non-merge subject for each repository, including its date and commit link. A latest commit can predate both windows. This automated edition makes no claims about intent, verification, adoption or maturity.

## Evidence and publication

The native-atlas job checks out full public histories with credentials removed. Git supplies a non-merge commit SHA, committer date and subject plus two counts per repository. Git computes rolling windows at collection time. The UTC day labels the collection. The checkout of Atlas is the revision under test. Sibling repositories contribute data only.

The application receives separate directory grants for evidence and fresh output. It reads exactly 19 files in byte-sorted order and rejects missing files, wrong names, oversized inputs, malformed counts and invalid revision syntax. The renderer escapes subjects before including them in HTML and restricts links to fixed repositories and hexadecimal commits. Files are staged together. No deployment consumes a failed run. A failed refresh leaves the last successful Pages deployment in place.

To reproduce, follow the Git acquisition and toolchain pins in the [CI workflow](../.github/workflows/ci.yml), then run the 0.19 bootstrap CLI from the checkout with a new, empty output directory.

```sh
mncs run-app mncs/maintenance.json --library deps/stdlib/library --grant-fs input="$PWD/evidence-input" --grant-fs output="$PWD/live-output" --step-budget 10000000 --
```

The retired Journal Maintainer documents describe the previous editorial PR workflow. This rolling edition does not synthesize model-authored drafts, auto-merge editorial changes or mutate the canonical journal-event chain.
