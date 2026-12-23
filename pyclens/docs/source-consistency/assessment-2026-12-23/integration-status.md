# Assessment integration

The supplied assessment ZIP and standalone matched-results PDF are preserved
verbatim with SHA-256 hashes in `import-provenance.json`. The standalone PDF is
the main figure; the distinct ZIP figure remains preserved as an original input.
The supplied plotting code is preserved, not executed on corpus inputs.

## Applied

- The matched four-state figure replaces the positional figure in the main paper.
  The original figure remains in a separately compiled Figure S1 supplement.
  The exact matched-property table remains in the main paper.
- All 14 supplied property rows and four reconstructed instruction-transition
  rows were verified against the measured exports. A read-only database audit
  supplies the additional counts requested by the assessment.
- Matching is incomplete in 9,837/21,864 (45.0%) strictly differing same-archive
  pairs and 6,751/13,980 (48.3%) other-archive pairs. No initially agreeing pair
  among 262,043 gained a witnessed property difference.
- Of 336 fully compared archives where every bytecode file differed, 181 contain
  only one bytecode file (105 sdists, 76 wheels), leaving 155 multi-bytecode archives.
- The paper reconciles 113 present but ineligible local matches, including ten
  with eligible other-archive candidates; eight compared and differed and two
  had unreadable bytecode. This explains 233 versus 223 other-only selections.
- The supplied replacement prose is integrated with project paths and labels.
  Effects are attributed to matching and operand resolution together; no four-way
  ablation or independent validation is claimed.
- Shared RQ2/RQ4 review forms now separate source pairing, code-site identity,
  property differences, causes and inspection-answer evidence. Blank forms and
  review planning do not establish completed independent review.

Quantitative RQ2 analysis is sufficient to proceed to RQ3 under the assessment.
No RQ3 experiment was launched by this integration. Independent matching/source
validation and explanation remain priorities before submission. Audit outputs
are in `PycLens-paper/sections/5-evaluation/generated/rq2/assessment/`.

## Validation

The main paper and standalone positional supplement both compile successfully.
The new main figure and exact table were visually checked together; the main
build has no undefined references or overfull boxes. The targeted review-sampling
regression test and project-skill validation pass. The refreshed shared-review
materials retain exactly the original 836 selected cases (770 pilot plus 66
census); every reviewer/adjudication decision remains blank. These files live in
`source-consistency-definitions/shared-review/`, alongside the original forms.
The final assessment audit also verifies the frozen primary/supplemental database
hashes and records hashes for every supplied and measured CSV used in its checks.
