# Supplemental definition and import analysis

This pass reads the frozen primary database without modifying it. Its population
is the 297,887 source–bytecode pairs with a completed primary comparison, at the
recorded primary optimization level and exact recorded runtime build. Pairs are
not distinct bytecode occurrences: the same occurrence can have two source origins.
The original 322,231 planned pairs and all primary unknown outcomes remain intact.

The runner reads archives in isolated, read-only Bubblewrap workers. It compiles
source and inspects code objects; it never imports or executes package code.
Archive, member, source, runtime and code hashes are checked. Every accepted
comparison must reproduce all original property flags and the original strict
outcome. A replay mismatch aborts the run rather than silently revising the data.

## Operational correspondence

Modules correspond by the existing source-pair selection. Under corresponding
parents, children with a unique, non-anonymous name on both sides correspond.
Constant-table positions, instruction contents, signatures, and property hashes
are not used to select among candidates. Duplicate names, anonymous definitions,
and one-sided names remain unresolved. One-sided names are recorded separately;
they do not alone distinguish an addition/removal from a rename.

This is an **automated correspondence rule**, not independently established source
pairing or semantic identity. Matching by name constrains the name component of
the signature comparison. A complete alignment means complete under this rule,
not that a reviewer has validated the source mapping. Do not label these results
independently confirmed code changes or replace Figure 3 with that claim.

For matched sites, compare the original seven properties. Instructions additionally
resolve constant, name, local and free-variable operands, preserving known packed
opcode flags and logical jump targets. Unknown operand encodings remain unknown.
Other properties retain the original representation, including ordered binding
and constant tables and exception-table encoding. These are structural properties,
not behavioral equivalence. Child-body changes are tested at matched child sites.

Each property has four states:

- `changed_complete`: at least one matched-site difference, complete alignment.
- `changed_partial`: a witnessed matched-site difference with unresolved sites.
- `unchanged_complete`: no difference under complete alignment and decoding.
- `unresolved`: no witnessed difference, but alignment/decoding is incomplete.

Both original flagged and unflagged pairs enter the transition tables. Thus
unflagged→unresolved transitions are visible, rather than being counted as changes.
Import comparisons separately report name/relative-level sets, their multisets,
and scoped multisets. They remain static import observations.

## Execution and evidence

```bash
PYTHONPATH=pyclens/src python3 -m source_consistency.definition_analysis \
  --db data/campaigns/rq1-end-2026-07-25/source-consistency-v2/pairs.sqlite \
  --registry data/campaigns/rq1-end-2026-07-25/source-consistency-v2/runtime-registry.json \
  --out data/campaigns/rq1-end-2026-07-25/source-consistency-definitions/full \
  --workers 20
```

Use `--limit-groups` for a benchmark spread across the sorted archive groups. Such
a benchmark is a performance/control pilot, not a probability sample for rates.
Benchmark 8, 12 and 20 workers before selecting concurrency. Each output stores
frozen code, runtime/input hashes, a checkpointed `results.sqlite`, a summary,
property states/transitions, and import comparisons. Resume requires unchanged
provenance. Completed failures remain recorded; retries require a new output.
One coordinator writes SQLite; bounded parallel workers process archive groups.
The pass retains and records the primary worker's isolation budgets.

Independent two-reviewer pairing, change and cause decisions remain separate work.
The dominant-group probability sample and the 66-case different-source census
must not be pooled into a single population estimate.

The `source_consistency.explanation_sampling` command prepares the two groups.
It stratifies the dominant group by archive kind, interpreter magic, cache location
and the seven original flags, then selects a deterministic pseudorandom sample
within each stratum using a recorded seed. Project is retained as the clustering
variable. The frame records population and sample sizes, inclusion probabilities
and weights; reviewer A/B and adjudication forms start blank. The default two
cases per populated cell is a pilot allocation, not a justified final precision
target. Full flag profiles can produce many small strata; the initial corpus
frame has 424 populated strata and selects 770 of 13,901 cases across 380 projects.
The separate 66-case census covers 19 projects. Broader agreement/incomplete-case
controls are needed before generalizing review conclusions beyond these groups.

## Shared independent review for RQ2 and RQ4

The December 23 assessment prioritizes independent validation over additional
descriptive breakdowns. The same case identifiers and independent A/B decisions
should support both RQ2 explanation and RQ4 inspection consequences. Review forms
now distinguish source pairing, code-site correspondence, and property differences
from supported causes. Optional review-question, source-answer, bytecode-answer
and answer-evidence columns preserve the bridge to RQ4 without claiming that an
inspection consequence has been established. Adjudication preserves these separate
decisions. Existing sampled cases and evidence remain unchanged.

The 770-case dominant-group pilot and 66-case census are prepared, not reviewed.
Add probability-sampled agreement controls and retain incomplete/disputed matches
when estimating matching reliability across a broader population; rare-census
agreements are not a representative agreement sample. Keep diagnostic cases and
population estimates separate, and retain both reviewers' original decisions.
