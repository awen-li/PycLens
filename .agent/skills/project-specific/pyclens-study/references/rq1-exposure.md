# Current RQ1 exposure contract

The imported author guide is at `pyclens/docs/rq1/PycLens_RQ1_Exposure.md`;
its kit and guide hashes are recorded in `pyclens/docs/rq1/import-provenance.json`.
The kit was a proposal. Distinguish its measured inputs from recommendations;
new values require the reconciled reporting outputs.

## Scope and units

RQ1 asks about bytecode distribution, local and companion source candidates,
and static function paths in bytecode lacking local source. Artifacts (one wheel
or source archive) are primary; occurrences and functions describe their contents.
Loading eligibility and corpus execution are outside scope. RQ2 verifies source
consistency. A candidate, a static path, and a runtime event are different claims.

For source absence, report affected artifacts over positive artifacts and over
all artifacts. Exclusive all-present/mixed/all-absent profiles require complete
artifacts and resolved source states. Retain a separate incomplete profile.

## Reporting invariants

- Use `distribution_dimensions.build` on reconciled reports; `run_statistics` invokes it
  internally before publication. Keep the single public `rq1-statistics` workflow.
- Existing v6 evidence is under `data/campaigns/rq1-end-2026-07-25/rq1-statistics-v6`.
  Derived dimensions are in sibling `rq1-statistics-v6-dimensions`. Read saved
  graphs; do not rescan archives or rerun CG--PTA for reporting.
- Join by artifact ID and member ordinal; verify source states, paths, artifact
  digests, magic groups and callable/reachable counts. Preserve repeated payloads.
- Local-present-initializer sensitivity traverses full frozen call and eager edges,
  including class-body connectors. A predecessor forest cannot recover alternate
  origins. This is not a new points-to solution under restricted roots.
- Separate callable-free occurrences from callable-bearing occurrences with no
  discovered path. Root groups overlap and must not be summed.
- Companion yield uses complete searches with a collected counterpart. A single
  observed candidate from an incomplete search is not confirmed unique. Report
  collection-wide gain and conditional yield with their respective denominators.
- Project/payload unions cannot be obtained by adding format-specific distinct
  counts. Repeat-copy counts require hashed-occurrence denominators.
- Incomplete-archive prevalence bounds are missing-data bounds, not confidence
  intervals. They do not bound unseen occurrences inside incomplete archives.
- Keep detailed model and timeout caveats in Threats to Validity, not a repeated
  RQ1 limitations discussion. Preserve coverage counts and evidence provenance.

## Current execution and layout decisions

Implementation is `pyclens/`, data is `data/`, and `CPyGraph/` is a root submodule.
Compatibility symlinks were removed. The old `rq1-2026-12-19` collection was deleted.
Do not use stale recorded absolute paths as evidence that files were deleted;
resolve the known repository relocation explicitly when archive access is needed.
Graph runs default to a configurable 1,800-second budget per artifact, shared
across magic groups; zero disables it. No other arbitrary analysis caps are
introduced. v6 retained completed uncapped evidence and budgeted only three retries.
