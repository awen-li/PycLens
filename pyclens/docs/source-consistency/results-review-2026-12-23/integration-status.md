# Integration of the December 23 RQ2 results review

The supplied replacement section and Figure 3 are integrated into the paper.
Original inputs are preserved here, with SHA-256 hashes in import-provenance.json.
The separate supplied-results.pdf and the PDF extracted from the ZIP are retained
as distinct inputs; the manuscript uses the ZIP's editable TeX and vector figure.
The paper preserves the author text except for the existing section-label alias,
figure path, standalone page break, finding-box wrapper, and clarification that
the 86/46 unknown import observations are within structurally comparable pairs.

Verification used the supplied, inspected audit.py against the completed database:

```bash
python3 pyclens/docs/source-consistency/results-review-2026-12-23/audit.py \
  --db data/campaigns/rq1-end-2026-07-25/source-consistency-v2/pairs.sqlite \
  --out /tmp/new-rq2-review-audit --check-paper
```

All manuscript_check.csv totals match. Each Figure3_Data.csv component count and
denominator was also checked against the completed properties.csv. The supplied
vector figure is used directly; rebuilding it requires Matplotlib. Audit exports
are preserved in the campaign's author-review-audit directory and copied into the
paper's sections/5-evaluation/generated/rq2/review-audit directory.

## Reconciliation

- 230,936 stored bytecode occurrences, counted once each in collection-wide totals.
- 200,053 occurrences have at least one planned comparison; 184,121 are comparable.
- 162,227 reproduce from at least one source origin (70.25% of all occurrences).
- 21,894 have only observed differences; 15,932 are planned but not comparable;
  30,883 have no eligible comparison.
- The two origins are jointly planned for 122,178 occurrences. Of these, 113,766
  have both comparisons complete, 8,412 have neither complete, and none have
  exactly one complete comparison.
- Of 233 other-only planned occurrences, 223 lack local source matches. The other
  ten have local_state=present but same_search=incomplete: eight have differing
  other-source comparisons and two have unreadable bytecode. No cause is inferred.
- All 113 local source matches without eligible local comparisons have incomplete
  local searches; this reconciles 199,933 matches with 199,820 planned comparisons.

## Follow-up evidence and priorities

The supplied audit exports property_effects, paired_cases, archive_breadth,
component_combinations, format_version and header_evidence. These are descriptive
results from the frozen database, not new compilation or human review.

Among structurally differing pairs, the joint import/nested-name observations are:

| Source origin | Imports only | Nested names only | Both | Neither | Incomplete |
| --- | ---: | ---: | ---: | ---: | ---: |
| Same archive | 9,595 | 1,288 | 3,198 | 7,780 | 3 |
| Other archive | 4,652 | 1,044 | 2,467 | 5,816 | 1 |

Complete joint denominators are 21,861 and 13,979. These import records include
scope and multiplicity; they are not simply sets of imported module names.
Independent module-name/relative-level set comparison remains future work.
Review all 66 different-source cases, especially the 24 where the source origin
changes the answer; preserve independent decisions and adjudication. No causal
review, source-edit explanation or RQ4 inspection consequence is asserted here.
