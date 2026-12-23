# RQ1 exposure integration

The guide and kit were loaded from `/home/wenli/PycLens_RQ1*`; hashes are in
`import-provenance.json`. The original guide is retained unchanged. Current
implementation paths use `pyclens/`, regardless of historical paths in that guide.

## Integrated and measured

- `src/bytecode_exposure/distribution_dimensions.py` is packaged and called internally by `run_statistics`
  before atomic publication. It does not launch native workers.
- Inventory by format; affected projects and artifacts; exclusive source profiles.
- Complete-search companion yield, directions, artifact gains and complete gap coverage.
- Bytecode and local-miss release-pair matrices with negative and unresolved pairs.
- Nearest-rank concentration statistics, payload reuse and shared source-present hashes.
- Source-status, cache-layout, raw-magic and source-reference cross-tabulations.
- All-root, initializer, declared-callable and local-present-initializer traversals
  over full saved graph edges, reconciled against original callable totals.
- `scripts/prepare_rq1_exposure.py` renders the artifact-oriented paper tables,
  project concentration curves and sensitivity excluding the ten projects ranked
  largest by total bytecode before inspecting source status.
- Single candidates under incomplete searches are separated from unique candidates
  under complete searches. Frozen report inputs are hashed.

Input: `data/campaigns/rq1-end-2026-07-25/rq1-statistics-v6`.
Derived tables: sibling `rq1-statistics-v6-dimensions` directory.
The original experiment report was not modified.

## Reproduce the paper

From the repository root, run:

```bash
python3 pyclens/scripts/prepare_rq1_results.py \
  --report data/campaigns/rq1-end-2026-07-25/rq1-statistics-v6 \
  --dimensions-dir data/campaigns/rq1-end-2026-07-25/rq1-statistics-v6-dimensions \
  --out PycLens-paper/sections/5-evaluation/generated/rq1
```

Compile `concentration.tex` with `latexmk -pdf` from that generated directory,
then build `PycLens-paper/main-tosem.tex`. The figure uses PGFPlots; it requires
no new Python dependency. It draws exact cumulative values at deterministic
ranks (the first ten and 200 evenly spaced rank positions).

## Remaining analyses

Independent stratified review of concrete witnesses and descriptive packaging
case studies remains to be performed. Alternate-cache deduplication sensitivity,
provider-specific interpretation of unassigned magic values, fine-grained source
parse/reference adjudication, and optional popularity-weighted analysis remain
separate work. No runtime loading or source--bytecode agreement is inferred.
Path-origin results reuse frozen graphs without rerunning points-to analysis.

## Archive retention

The completed [archive cleanup](archive-cleanup.md) removed 1,081,643 fully
inspected, unrelated source-only archives and retained 10,090 bytecode,
companion, or unresolved archives. The original RQ1 inventory, source-matching
results, and recovery metadata remain preserved. Paper generation above uses
these frozen records and does not require the removed archives.
