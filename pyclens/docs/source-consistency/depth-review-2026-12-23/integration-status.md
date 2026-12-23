# Depth review integration

The author guide and kit are preserved verbatim here, with input SHA-256 hashes.
The production and supplied worker both hash to
`823b59af8056791d7c9dc1d0ef3dc8590e4e9b3da9d66528f4ad173c7226b821`.

## Implemented and verified

- Integrated the read-only audit as `source_consistency.measurement_audit`.
  Corrected the supplied dominant-group query to group by nested_names_agree
  as well as the other five selected dimensions. The unmodified input remains
  in this directory. A regression test preserves the two name-agreement strata.
- Integrated trusted controls as `source_consistency.measurement_controls`.
  Added sibling insertion, nested sibling insertion, reordered definitions,
  ambiguous duplicate names and renamed import-scope controls. Fixture identity
  is known by construction; this is not a corpus definition-matching algorithm.
- Ran 231 control rows over CPython 3.8–3.14 and all three optimization levels,
  using seven parallel workers. All control assertions passed. The module
  docstring/constant control at level zero yields seven file flags and zero
  corresponding-function flags in every build.
- Ran the corrected audit on the completed database without loading archives or
  rerunning corpus compilation. Its identity check confirms the same worker.
  All 35,844 structural differences are accounted for. First witnesses show
  one-sided keys in 7,183 same-archive and 5,419 other-archive pairs; these are
  screening observations, not verified counts of alignment artifacts.
- The 66 different-source cases span 19 projects/releases. The earlier ten-case
  and 113-case source-link reconciliations remain valid.
- Integrated the paper's dominant-group interpretation (13,901/13,926 = 99.82%),
  the full-snapshot archive denominator (3,033/1,091,733 = 0.278%), and archive
  breadth from complete versus partial comparison coverage.
- Figure 3 now explicitly reports positional property flags. The seven-flag
  means are identified as flags, not breadth of independent code changes.
  Strict file reproduction outcomes and the frozen campaign are unchanged.

Outputs live in the campaign's `depth-audit/` and `depth-controls/`. Selected audit
outputs and all control CSVs are included in the paper's generated/rq2/depth
supplement, with provenance. The full per-pair `recheck.csv` stays in the campaign.

```bash
PYTHONPATH=pyclens/src python3 -m source_consistency.measurement_controls
PYTHONPATH=pyclens/src python3 -m source_consistency.measurement_controls --extended
PYTHONPATH=pyclens/src python3 -m source_consistency.measurement_audit \
  --db data/campaigns/rq1-end-2026-07-25/source-consistency-v2/pairs.sqlite \
  --out /tmp/new-rq2-depth-audit
```

## Required next study work

1. Implement a separate definition-correspondence pass using independently
   established sites and parents; do not match on the property being tested.
   Keep ambiguous duplicates unresolved and separate added/removed definitions.
   Distinguish operand-index movement from changes in referenced values.
2. Recompute confirmed properties within matched definitions, preserving original
   flags and strict outcomes. Export complete/no-change, witnessed partial-change
   and unresolved states plus transitions in both directions. Only then replace
   Figure 3 with confirmed-change/unknown results. No such corpus result exists yet.
3. Independently compare import module-name/relative-level sets before adding
   scope and multiplicity. Generated rename controls are not a corpus result.
4. Design a probability sample of the dominant 13,901-case identical-source,
   neither-reproduces group after a pilot; review all 66 different-source cases.
   Keep the probability sample and census of rare cases separate. Include
   agreement/incomplete/one-origin controls when estimating wider rates.
5. Obtain two independent reviewer decisions on pairing, observed changes and
   supported causes, then adjudicate. Report project counts and selection weights;
   preserve unknowns and seek build evidence before assigning causes.
6. Reserve independently checked changes to inspection answers for RQ4.

The imported editorial review is guidance, not independent case adjudication or
an externally mandated journal requirement. No corpus campaign was started here.

## Subsequent authorized additional analysis

After the user requested additional RQ2 analysis, a separate operational
correspondence pass was implemented as `definition_comparison.py` and
`definition_analysis.py`; see `../definition-analysis.md` for its exact scope.
It uses unique named child sites within corresponding parents. It leaves
anonymous/duplicate/one-sided sites unresolved and does not claim independently
established correspondence or adjudicated causes. The strict baseline is replayed
and checked pair by pair, not redefined. Independent site validation remains open.

Ten generated checks passed on each of the seven production interpreters. The
initial pilot found a CPython 3.11 `KW_NAMES` normalization bug, which was corrected
by reading constants directly from their table and regression-tested. The failed
pilot is retained separately. Corrected benchmarks with 8, 12 and 20 workers each
completed all 4,259 pairs without failures and produced identical result digests.
Processing times were 15.69, 10.17 and 9.73 seconds (sequential, cache-warm
benchmarks; not a general speedup estimate). The full 297,887-pair pass completed with 20 workers in 858.54 seconds, with
no processing failures, in `source-consistency-definitions/full/`. The final
summary supersedes the last incremental progress snapshot. A publication audit
subsequently verified every pair against its original property flags and source
hash. All 322,231 primary outcomes also passed the original aggregate audit.

`explanation_sampling.py` also prepared a probability pilot of 770 dominant-group
occurrences across 380 projects, from 424 populated strata, and a separate census
of all 66 different-source occurrences across 19 projects. Selection probabilities,
weights, original evidence, blank independent A/B forms and adjudication forms are
preserved. This is review preparation, not completed review or a cause estimate.

The paper now includes the completed automated comparison table, bidirectional
property-transition evidence, and import-name/multiplicity/scope breakdown. The
original positional figure and strict reproduction tables remain unchanged.
`generated/rq2/definitions/` contains the verified supplementary tables and input
hashes. The manuscript builds without undefined references or overfull boxes.
Independent source-pair and cause review is still pending.
