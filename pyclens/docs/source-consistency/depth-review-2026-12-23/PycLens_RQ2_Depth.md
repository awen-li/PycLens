# PycLens | RQ2 depth review for TOSEM

Reviewed the December 23 revision, main-tosem(2).pdf, especially Sections 4.3, 5.4, 6.4, 7.1 and 8, alongside the earlier TOSEM editorial decision. The interpretation below is an editorial assessment. No journal prescribes this proposed set of analyses.

## Decision

**Keep RQ2 and its question. The descriptive evidence is substantial. Complete a targeted measurement validation and explanation study before treating it as a central result.**

The earlier decision welcomed the topic and measurement approach but questioned the significance of the conclusions. The revision addresses an important part of that concern. Table 11 shows how far source review reaches. Table 12 shows what a second archive adds. Table 13 shows how much the aggregate depends on repetition and large projects. The remaining gap is that Figure 3 can reflect how functions were paired as well as what changed in them. The introduction also promises verified explanations at lines 98–101, while lines 925–927 and 1085–1091 explicitly defer this review.

RQ2 can answer whether available source reproduces the stored structure and which differences withstand validation. RQ4 should measure how often those differences change an independently checked answer to a review question. Neither requires a claim about runtime harm.

## What a reader can conclude now

| Evidence | Interpretation | Limit |
|---|---|---|
| Table 11 | Of 230,936 bytecode files, 162,227 were reproduced, 21,894 differed in every completed comparison, and 46,815 could not be compared. | The 70.25% rate covers all files. The 88.11% rate covers the 184,121 compared files. Incomplete cases do not establish a mismatch. |
| Table 12 | Of the 13,926 files that neither source reproduced, 13,901 had identical source in the two archives (99.82%). | The identical copies are one candidate repeated. Agreement between them is weak evidence of a correct source mapping or build. |
| Table 12 | When source contents differed, 24 of 66 results switched. Only three favored the other archive and 21 favored the same archive. | These 24 cases represent 0.021% of 113,766 files compared with both sources. Count projects before generalizing from 66 files. |
| Lines 858–863 | The other archive reproduced 180 of the 31,000 files missing local source (0.58%), plus three with differing local source. | More searching among these two archives alone offers limited additional coverage. |
| Lines 864–870 | At least one observed same-archive difference occurred in 3,033 of 7,311 bytecode-bearing archives (41.49%). | This is 0.278% of the full 1,091,733-archive snapshot. It measures observed presence. One difference suffices regardless of archive size. |
| Lines 903–907 | Alternative optimization levels explained fewer than 1% of differences under the tested builds. | Testing three optimization levels cannot rule out a patch build, source mapping, generated files or preprocessing. |

**Suggested paragraph after Table 12**

> Of the 13,926 files that neither source reproduced, 13,901 (99.82%) had identical source in both archives. For these files the second archive supplied no alternative source to test. When the two sources differed, the choice of archive changed the result for 24 of 66 files, including three reproduced only from the other archive. Most discrepancies therefore warrant examining how the source was paired and compiled.

## Priority 1. Establish what the seven properties measure

Section 4.3 distinguishes code locations from identity across representations. Section 8 explains that the completed structural comparison uses constant-table position to pair nested code. Clearly distinguish the current strict comparison from any later matching by definition. Validate both on the worker used for the paper.

### Controlled check on the supplied pilot worker

Start with the function below. Add a module docstring before it without changing its implementation.

~~~python
def count(items):
    return len(items)
~~~

At optimization level zero, CPython 3.12.16 and 3.13.5 both produced the following observations in the supplied RQ2 kit. The function is uniquely identified in these examples. All examples are generated controls.

| Edit | Properties flagged across the entire file, out of seven | Properties changed in the corresponding function, out of seven |
|---|---:|---:|
| No edit | 0 | 0 |
| Add a comment | 0 | 0 |
| Add a module docstring | 7 | 0 |
| Add a module constant | 7 | 0 |
| Add a conditional return inside the function | 3 | 3 |
| Add an exception handler inside the function | 6 | 6 |

The docstring changes the module and moves the function’s code from slot 0 to slot 1. The pilot worker compares a dictionary for each property keyed by these positions. When a key is missing on one side, all seven dictionaries differ, including those for branches and exception handling. Neither function contains a branch or a handler. The module has a real difference, so the strict file result remains defensible. The seven flags cannot by themselves be interpreted as seven independently changed features.

I would revise the earlier recommendation to emphasize the averages 4.51 and 4.56. These are legitimate counts of flags under the strict rule. Defer any interpretation as breadth of code changes until the following comparison is complete. The pilot worker’s identity has not been confirmed against the production run.

1. Check the recorded worker digest. On the actual worker, repeat these controls for each production build. Include an unchanged nested function shifted by a new sibling, reordered definitions, duplicate names, and a real change to a jump or handler.
2. Preserve the original strict file outcome. In a separate pass, pair modules and unique nested definitions using the parent and independently established definition sites. Never require agreement on the property under test. Leave ambiguous duplicates unresolved. Report added or removed definitions separately.
3. Compare properties only inside matched definitions. Where definitions change position, distinguish shifted operand indices from changed referenced values. Count the number of files with a confirmed difference, no confirmed difference under complete alignment, and incomplete alignment for each property. Label partially observed files with witnessed changes as such.
4. For imports, repeat the comparison first on module names and relative levels, then add scope and multiplicity. Changing a function name can change a scoped import record without changing which module is imported.
5. If the worker already handles these cases, report the controls and clarify the methods. Otherwise regenerate Figure 3 and describe the impact on the original counts. Recheck Table 11 if the definition of file agreement changes.

**Recommended replacement for Figure 3.** Use one row per property and a common denominator of differing files within each source origin. Show the original file flag beside the subset with an independently confirmed change at a matched definition. Mark unresolved cases. Define overlap explicitly. Report new or removed definitions separately. If a new comparison rule reveals previously unflagged changes, show both directions in a transition table.

## Priority 2. Investigate the dominant pattern

Reviewing only the 66 rare cases would leave most differences unexplained. Use two complementary groups and keep the claims separate.

| Group | Selection | Purpose |
|---|---|---|
| Both sources identical, neither reproduces (13,901) | Probability sample across projects, format, Python version, cache location and observed difference type. Use a short pilot to identify populated strata. | Determine which discrepancies survive mapping, alignment and build checks in the dominant group. |
| Source contents differ (66) | Inspect all files, including all 17 both-agree and 25 neither-agree cases. Count projects, releases and repeated files. | Explain the 21 versus 3 source-choice result and identify benign text differences. |
| Controls | Independently sample agreements, incomplete comparisons and files with one eligible source if estimating wider rates. | Check mapping quality and quantify which groups the explanations cover. |

For each reviewed case preserve the bytecode and source member identities, matching rule, relative paths, file digests, cache format, compiler profile, changed component and original and rebuilt evidence. For hash-based caches check the recorded source hash separately. For timestamp caches, a matching size is weak evidence. Seek build records or a controlled reconstruction before calling a cache stale or attributing a discrepancy to generation. Keep unknowns.

Two reviewers should label source pairing, observed code changes and supported explanation separately before adjudication. Record initial agreement, resolution and project counts. Weight probability samples by selection probabilities and resample projects when estimating uncertainty. Avoid pooling the deliberately selected rare cases into a population estimate. A fixed minimum number of examples is not a substitute for a justified precision target.

**Suggested main-text table**

| Review finding | Reviewed files | Projects | Evidence required |
|---|---:|---:|---|
| Incorrect source pairing | To measure | To measure | Independently verified path or layout mismatch |
| Difference attributable to a build setting | To measure | To measure | Controlled rebuild under a documented condition |
| Difference in matched code remains | To measure | To measure | Confirmed source pairing and a concrete differing value, import, instruction or handler |
| Unresolved | To measure | To measure | Missing build or mapping evidence |

Separate these findings from the question of whether a particular review answer changed. Report one real release where a structural flag did not change the chosen fact and one where a checked fact changed, if observed. Show the same evidence trail for both. A well-supported negative result is useful.

## Priority 3. Strengthen the archive interpretation without more compilation

For wheels and source distributions separately, count archives with at least one completed comparison, full coverage, a mix of matching and differing files, and differences in every compared file. Report the last two categories separately for fully covered archives. This distinguishes an isolated difference from an entire archive whose source does not reproduce its bytecode. Keep the full 7,311 denominator visible.

Reconcile the 233 files with an other-archive comparison only against the 223 with no local source match. The former follows from 122,411 − (113,766 + 8,412). A local candidate can exist without qualifying for a comparison, so the ten-file difference may be legitimate. Check the original states and also account for the 113 files between 199,933 candidate matches and 199,820 selected local comparisons.

## Submission judgment

For RQ2, I would stop adding aggregate measures once the comparator has been validated, the major group has been independently assessed, and the rare two-source cases have been examined. A stronger RQ4 can carry the practical implications. If resources are constrained, keep Table 11, Table 12 and a validated Figure 3 in the main text. Move Table 13 to supplemental material and use the space for reviewed evidence. Keep the four-RQ design.

## How to use the accompanying files

The companion ZIP contains an unchanged copy of the available pilot worker, a controlled experiment, its two CSV outputs, and a read-only audit for a completed database using the supplied RQ2 kit schema. The controls operate on generated Python source. The audit does not load package members or repeat compilation. Run it with Python 3.10+ and SQLite JSON support.

~~~bash
python3 controls.py > local_controls.csv
python3 audit_results.py --db /path/to/pairs.sqlite --out rq2-audit
~~~

Use a new output directory. Compare identity.json first. A missing or different worker digest means the pilot control cannot be directly attributed to the manuscript run. Inspect overlap.csv, which_other_files.csv and two_sources.csv to reconcile source selections and identify the 66 cases. archive_coverage.csv distinguishes complete from partial coverage. unchanged_source_differences.csv describes the dominant group by format, cache type, import and name observations. disagreement_profile.csv, first_witness.csv and recheck.csv identify comparisons worth revisiting.

The saved worker retains only the first differing location per property and may truncate evidence. A missing key can reflect a shifted, added or removed definition. A key present on both sides may refer to different functions. The read-only audit screens cases and cannot replace a comparison with independently matched definitions. It was tested on the kit’s generated database on CPython 3.12 and 3.13. The production database was unavailable.

## Research context

- [ACM SIGSOFT Empirical Standards, Repository Mining](https://www2.sigsoft.org/EmpiricalStandards/docs/standards) provides methodological guidance on validating measurements and selection, and documenting manual assessment.
- [TOSEM editorial perspective published by ACM SIGSOFT](https://sigsoft.medium.com/why-publish-in-acm-tosem-in-the-twenties-8e7326f264ab) gives historical context on in-depth journal contributions. The recommendations here are my assessment of this manuscript.
- [Benedetti et al., ICSE 2025](https://giacomobenedetti.github.io/files/icse25.pdf) is a useful comparison for the related-work section. It studies reproducible packaging across ecosystems. Explain what can be learned by examining the specific bytecode files already present inside Python distributions.
