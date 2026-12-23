# Completed quantitative RQ2 results

The paper section is `PycLens-paper/sections/5-evaluation/2_RQ2.tex`; the rebuilt
paper is `PycLens-paper/main-tosem.pdf`. Paths are relative to repository root.

## Main results

- 162,227 of 230,936 bytecode occurrences reproduced from at least one source
  (70.25% overall; 88.11% among 184,121 compared occurrences).
- 21,894 occurrences differed in every completed comparison; 46,815 were not
  compared. These states retain their original meanings.
- Other-archive source reproduced 183 additional occurrences: 180 missing local
  source and three with differing local-source results.
- The completed supplemental pass covered 297,887 source–bytecode pairs, retaining
  both origins and every original strict outcome. There were no processing failures.
- Automatically matched sites changed constant-table position in 11,201 pairs;
  definition alignment was incomplete in 76,521 pairs. These are not failure counts.
- Among strictly differing pairs, branch properties differed at matched sites in
  11,372 same-archive and 6,749 other-archive pairs; exception properties differed
  in 4,792 and 3,242 pairs. The table retains complete/partial observations.
- Import module-name/relative-level sets differed in 12,528/183,822 same-archive
  comparisons (6.82%) and 6,902/113,933 other-archive comparisons (6.06%). Extra
  scoped-import differences partition into repetition changes (230/187) and
  scope changes with equal name multiplicities (35/30).

## Evidence and validation

Primary evidence: `data/campaigns/rq1-end-2026-07-25/source-consistency-v2/`.
Supplemental evidence: the neighboring `source-consistency-definitions/full/`.
Paper exports: `PycLens-paper/sections/5-evaluation/generated/rq2/definitions/`.

The primary aggregate audit passed for all 322,231 planned comparisons. The
supplemental publication audit checked all 297,887 original flag vectors and
source hashes against the frozen database, checked its checksum and frozen code,
and verified that the four states partition each property denominator. The
supplement includes both directions of property transitions, separate import
comparisons, audit/input hashes, and review-preparation metadata. No original
measurement was revised. The paper PDF compiles and the new table was visually
checked; there are no undefined references or overfull boxes.

## Remaining explanation study

Automatic unique-name/parent correspondence is not independently validated
identity. Names constrain signature matching; anonymous/duplicate/one-sided
sites and unsupported operand encodings can remain unresolved. Changes are
structural observations, not behavioral or causal findings. The paper states
these boundaries, promotes the supplied matched-results figure and preserves the
original positional figure in supplementary Figure S1. The latest assessment
adds audited matching completeness among strict differences, zero newly witnessed
differences among initially agreeing pairs, and the 181 single-bytecode archives
within the 336 uniformly differing fully compared archives.

A probability pilot selects 770 of the 13,901 dominant-group occurrences across
380 projects; a separate census covers all 66 different-source occurrences across
19 projects. Reviewer A/B and adjudication forms remain blank. Independent
source-pair validation, discrepancy-cause review and adjudication are not complete.
The quantitative results are prepared; a complete causal explanation study is not.
