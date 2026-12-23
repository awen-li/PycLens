# RQ1 statistics: artifact-local scope

The primary unit is one independently distributed archive. Source availability
means a candidate inside that same archive. A companion sdist does not make a
source-less wheel source-present. Same-release artifact availability tables are
required in every report. The same statistics workflow includes cross-artifact
source candidates and static references without changing artifact-local counts.

Implementation: `src/bytecode_exposure/distribution_statistics.py`, with public workflow
`run_statistics(data_dir, out_dir=None, workers=12, entries_path=None, native_dir=None)`.
The internal `generate_statistics` helper builds the inventory tables.
The legacy `scripts/report_inventory.py` delegates to this module.

## Run

From the repository root, without installing:

```bash
python3 pyclens/src/cli.py rq1-statistics \
  --data-dir data/campaigns/rq1-end-2026-07-25
```

With PycLens installed, use `pyclens rq1-statistics` with the same arguments.
The command requires a completed `rq1-inventory` database, settings and status.
The default output is `<data-dir>/rq1-statistics`; use `--out-dir` for another
destination. Existing output directories are never overwritten. Reports are
built in a temporary sibling directory and published after reconciliation.
Every run includes same-release availability, source-candidate matching and
static analysis. Primary source-presence counts remain artifact-local.

The old `summarize-rq1` command remains a historical CSV workflow. Use the new
`rq1-statistics` command for this completed inventory campaign.

## Outputs

- `summary.json`: schema, scope, project/artifact/occurrence/payload counts,
  outcome partitions, prevalence bounds, denominator definitions, manifest and
  statistics-code hashes, and limitations.
- `artifact_inventory.csv`: one row per distributed artifact.
- `pyc_occurrences.csv`: raw member paths, ordinals, hashes and source candidates.
- `by_distribution.csv`: separate wheel and sdist statistics.
- `local_source_visibility.csv`: present, absent, ambiguous and unknown counts,
  with the observed `.pyc` denominator explicitly included.
- `bytecode_layout.csv`: cache-directory versus other paths, by source status.
- `magic_bytes.csv`: first four header bytes; no inferred interpreter version.
- `partial_results.csv` and `failure_categories.csv`: retained error evidence.
- `tables.sqlite`: normalized artifact table for subsequent read-only queries.
- `release_pair_inventory.csv`: required same-release artifact availability.

Artifact prevalence uses all downloaded artifacts with outcomes. Partial
negative results remain unresolved and are included only in the conservative
upper prevalence bound. Source fractions use observed `.pyc` occurrences;
unseen members in failed scans are not estimated. Empty denominators produce
null rates, never zero prevalence. Bytecode filenames, readable payloads,
header validity, source candidates and loading eligibility are distinct.

## Validation and measured output

Tests run via `python3 -m unittest discover -s pyclens/tests`. Coverage
includes CLI integration, mandatory cross-artifact tables, zero denominators, publication
only after reconciliation, preservation of existing reports, unknown outcomes,
and inventory/acquisition controls. The new CLI was run over all 1,091,733
artifacts; core totals match the previous reconciled tables:

- 598,832 projects; 7,311 artifacts with observed `.pyc` filenames.
- 230,936 `.pyc` occurrences; 168,520 distinct readable payload hashes.
- Local candidates: 199,933 present, 31,000 absent, 3 unknown, 0 ambiguous.
- 1,091,442 clean artifacts and 291 partial artifacts.

The generated report is under
`data/campaigns/rq1-end-2026-07-25/rq1-statistics-required-pairs/` for the version
with mandatory cross-artifact availability tables. Original inventory evidence
and the earlier report are preserved. Wheel packaging is declared in
`pyproject.toml`; a wheel build could not be tested in the current environment
because both pip and setuptools are absent. Direct CLI execution is tested.

Environment-specific loading eligibility is outside the revised RQ1 scope.
Static references and call-graph reachability do not establish runtime loading.

## Source matching and static evidence

`src/bytecode_exposure/artifact_evidence.py` implements layout projections, candidate matching, source
syntax facts and static import paths. `src/bytecode_exposure/function_reachability.py` traverses graph facts exported by
`native/function_reachability.cpp`. `src/bytecode_exposure/source_correspondence.py` plans every positive
artifact and its opposite-kind same-release counterparts, retains negative
releases in the pair table, checkpoints outcomes and reconciles every original
bytecode occurrence before publishing.

Matching recognizes wheel roots, `.data/purelib`, `.data/platlib`, a common sdist
wrapper and a candidate `src/` root. It never uses arbitrary suffix matching.
Duplicate members and multiple candidates remain ambiguous. Missing counterparts,
incomplete scans and no candidate under the declared policy are separate outcomes.
A path candidate is not semantic correspondence; RQ2 assesses consistency.

The source engine parses imports and literal dynamic-import/loader call candidates,
including aliases, with member ordinal and line witnesses. Syntax in uncalled
functions and conditional branches is included. Alias shadowing and installation
layout remain uncertain. The CPyGraph worker builds a package call graph from an explicit manifest of
shipped bytecode modules. PycLens traverses its call edges and eager execution
edges, retaining function-level witnesses. Source facts never fill gaps in the
bytecode graph. Unknown dynamic calls remain unresolved.

Function-level reachability starts at every supplied module initializer, matching
CPyGraph's root policy, plus any declared entry functions. `--entries` accepts a
JSON map from artifact SHA256 to `module:qualified_function_name` lists (a module
name alone denotes its initializer). Module initialization and eager class bodies
are graph connectors, reported separately from callable code. No discovered path
means unresolved, not proven unreachable. These are static graph observations,
not runtime execution guarantees.

Within each archive, workers group bytecode by exact interpreter magic and build
one graph per group. Duplicate module identities are excluded as ambiguous.
Wheel layout projections and the declared sdist `src/` candidate determine module
names; source-only peers are not compiled or substituted. Missing/unsupported
peers, failed decoding and unresolved calls remain explicit coverage limitations.

CPyGraph is a Git submodule at `third_party/CPyGraph`, pinned to
`d99116c3c4302170568ed487f1bbff3dabed9971`. Initialize it from the repository root:

```bash
git submodule update --init --recursive
```

Build a matching-runtime native bundle from the pinned submodule:

```bash
python3 pyclens/scripts/build_rq1_native.py \
  --python /usr/bin/python3.12 \
  --build pyclens/.work-tmp/callgraph-build-312 \
  --out-dir pyclens/.work-tmp/callgraph-native-312

python3 pyclens/scripts/validate_rq1_native.py \
  --native-dir pyclens/.work-tmp/callgraph-native-312
```

The local bundle was tested with CPython 3.12.3 and CPyGraph revision
`d99116c3c4302170568ed487f1bbff3dabed9971`. The guide's older revision is not
silently assumed. Metadata records source, library and executable hashes. Workers
are selected by exact magic bytes solely for decoding. Unregistered magic bytes,
malformed bytecode, native failures and timeouts remain explicit outcomes.

Use the existing statistics command, choosing a new output to preserve frozen reports:

```bash
python3 pyclens/src/cli.py rq1-statistics \
  --data-dir data/campaigns/rq1-end-2026-07-25 \
  --out-dir data/campaigns/rq1-end-2026-07-25/rq1-statistics-v2 \
  --native-dir pyclens/.work-tmp/callgraph-native-312 --workers 12
```

Workers use bubblewrap namespaces, no network, no host home or repository mount,
read-only explicit inputs, isolated Python and archive/source size validation.
Per-analysis memory, CPU time, wall time and output-size caps are not imposed. Native decoding stays inside
the worker. An isolation preflight fails before processing corpus inputs. The
managed command sandbox may require approval to create bubblewrap namespaces;
there is no unsandboxed fallback.

The single published report contains the inventory tables, `bytecode_analysis.csv`,
`function_reachability.csv`, `artifact_coverage.jsonl` and a combined
`summary.json`. The coverage records retain graph snapshots, roots, unresolved
calls and a predecessor forest; each function row links back to its artifact and
member/code ordinals. Each occurrence keeps
local source status, companion candidates and separate source/bytecode evidence.
All stages must finish before publication. Internal checkpoints live in a hidden
sibling work directory, so rerunning the same command resumes interrupted work.
Changed analysis settings require a new output directory; existing published
reports are preserved. No separate analysis-stage command is exposed.

The first full-corpus source matching and static analysis completed in `rq1-statistics-v2`.
The measured totals above remain inventory statistics. The isolated native control validates cross-module calls, transitive reachability, uncalled functions,
explicit entry functions, source loader references, unsupported magic, malformed
bytecode and checksum rejection. Unit tests also cover recursion, eager-body
connectors, invalid graphs and ambiguous module identities.

The initial campaign used a 1 GiB address-space cap and fixed time/output caps.
Its one `std::bad_alloc` graph attempt affected 1,280 bytecode occurrences in
`lsglang-1.4.4-py3-none-any.whl`. The current implementation removes those
analysis caps at the user’s request; any retry is separate from the frozen run.
CG construction includes CPyGraph’s required bytecode lifting, CFG construction
and a coupled on-the-fly CG–PTA solve. DDG/CDG and the full graph suite are not requested.

The uncapped isolated retry analyzed all 1,280 previously failed lsglang bytecode occurrences successfully. The refined runner also removes arbitrary archive-member, source-size and bytecode-size limits, streams bytecode payloads to isolated temporary files, and commits completed artifacts without waiting for unrelated long graph solves. All 50 unit tests and the isolated native control pass. The next complete rerun uses 12 workers and a separate v3 output.

The native builder accepts repeated `--python /path/to/python3.x` arguments to assemble a matching-runtime matrix. Each worker carries its own standard library and shared CPython library inside the read-only native bundle. The registry records runtime-file hashes, checked before a campaign; exact bytecode magic selects the worker, and different-version modules remain separate graph views. Supported pinned adapters span CPython 3.10–3.14; older, prerelease or unrecognized formats remain explicit unsupported outcomes. See the paper’s Threats to Validity for the static-reachability interpretation.

### Recorded decoding failures

The initial v2 run recorded four decoding-failure occurrences in two artifacts of radboy 0.0.1195: its wheel and sdist each contain the same two failing payloads, `FormBuilder.cpython-312.pyc` and `MainAssist.cpython-312.pyc`. Exact identities, hashes, runtime and loader diagnostics are preserved in `data/campaigns/rq1-end-2026-07-25/rq1-diagnostics/decoding_failures_v2.csv`. Their magic matches CPython 3.12, but unmarshalling did not yield a code object. The loader discarded the underlying exception; corruption is not established. Report these as decoding failures, not archive warnings or graph failures, and retain them in coverage denominators. Current v4 outcomes must be reconciled separately when complete.

The active v4 service was checked directly: MemoryMax, MemoryHigh, LimitAS, LimitCPU and RuntimeMaxUSec are unlimited. The earlier 1 GiB cap exists only in preserved historical snapshots, not in the active worker. The 30-second scheduler wait is a progress heartbeat and does not terminate analysis.

The v5 refinement analyzes every available supported bytecode occurrence regardless of path spelling or competing cache variants. Numeric module names retain their path-based names; unbound paths and competing variants receive distinct internal identities rather than being skipped. These identities do not select an arbitrary import target. Archive/member/code ordinals remain the evidence keys. All five matching-runtime controls pass, including local/transitive calls from numeric paths, duplicate caches and nonstandard paths. Progress checkpoints now expose bytecode-artifact and companion-artifact processed counts separately. The 20-worker v5 run reuses the verified inventory and automatically prepares artifact-based RQ1 tables and the manuscript PDF after successful analysis. Earlier reports are retained.

## Derived exposure dimensions

`src/bytecode_exposure/distribution_dimensions.py` integrates the author-supplied RQ1 kit. New statistics
reports publish `dimensions/` atomically with the main report. It adds format
and source profiles, release-pair matrices, concentration, payload reuse,
companion completeness, and function-path origins from the saved graph edges.
No new public analysis command or graph solve is introduced.

The completed v6 report is preserved. Its read-only derived tables are under
`data/campaigns/rq1-end-2026-07-25/rq1-statistics-v6-dimensions/`.
See [the imported exposure guide](docs/rq1/PycLens_RQ1_Exposure.md) and
[reporting definitions](docs/rq1/reporting-kit.md).
