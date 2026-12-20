# Evidence and manuscript contract

## Provenance

Latest authority: design guide v1.0, 2026-12-19, superseding the revision sketch.
Inspected code: `d2521ed6399647aa1ac5cf51408af8826441f835`.
Paper baseline: `0d0581d505514a95e2adecb569ea3bdd86d46031` in nested
`PycLens-paper` Git history. `main-tosem.tex` is the complete active entry point.

Distinguish verified locally, author-supplied, planned and missing. A saved CSV
verifies the recorded aggregate, not raw corpus or acquisition provenance.
Documentation changes do not implement the proposed tools.

## Historical reconciliation targets

Read locally from `PycLens/data/rq1/rq1_summary.csv` and
`PycLens/data/rq2/rq2_denominator_summary.csv`:

| Historical field | Count | Qualification |
|---|---:|---|
| Artifacts | 1,034,843 | Historical scan denominator |
| Artifacts with bytecode evidence | 7,388 | Legacy predicate includes cache directories |
| Artifacts with `.pyc` | 7,330 | Separate historical field |
| `.pyc` / no local source candidate | 228,578 / 28,193 | All versions, historical path rule |
| 3.8–3.14 / local present / absent | 204,904 / 183,363 / 21,541 | Candidate links, not verified consistency |
| 3.10–3.14 / 3.8–3.9 | 142,950 / 61,954 | First is a version upper bound for graph eligibility |

The guide quotes 14,186 cache and 7,355 bare source-less files from the manuscript.
The source-less 3.10–3.14 population needs a join; it is not all 21,541 files.
These counts are historical, not results of the new study.

`decompiler_level` assigns L4 to successful PyLingual, L3 to other successful
tools; zero process exit maps to `ok`. Preserve `legacy_level`; it verifies
neither extracted source, compilation nor fidelity. The quoted 353 failed loads
and 204,901 L4 labels imply at least 350 overlaps only under matching populations.
Audit the actual join, three below-L4 records and ordinary successes. This is a
diagnostic cohort, not confirmed incorrect recovery.

Old `rq2_roundtrip.py` uses nested-object `repr`, trial header offsets and
temporary output paths. Audit normalization and persistence before attributing
discrepancies to recovery. Historical tooling is not a validated fidelity oracle.

## Paper synchronization and evidence gates

Update title, keywords, abstract, introduction, background, RQs, methods,
implementation status, result contracts, discussion, validity, conclusion and
active figures together. Do not reuse crash-pipeline PDFs in the new narrative.
Historical experiments remain accessible through history and existing data/code.

Until new evidence exists the paper is a revision/protocol draft. Use precise
RESULT NEEDED and IMPLEMENTATION NEEDED markers. Never transfer old crash results
into new RQs or present fixture expectations as corpus observations.

Missing evidence includes acquisition dates/manifests, negative paired releases,
validated source links, loading scenarios, B–S/B–P comparisons, all planned
recovery attempts, graph capability checks, independent review, weights and
workflow costs. Select verified case studies after the pilot. Null results are
valid; no minimum positive finding count is required.

Record actual AI assistance and distinguish intended disclosure from verified
maintainer outcomes. Do not invent dates, tool fixes, campaigns, human review,
release status or security consequences. Validate local links, LaTeX inputs,
citations, labels, terminology and the TOSEM build; preserve unrelated edits.
