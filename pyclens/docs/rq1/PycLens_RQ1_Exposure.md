# RQ1 · Exposure in Python distributions

**Beyond Source: Understanding the Gap Between Python Source Code and Distributed Bytecode**

Revision notes for the 17-page December 22 draft, especially §§4.1 and 6.3. The numerical results below use the counts in the new manuscript. The project denominator is also recorded in the [PycLens inventory documentation](https://github.com/awen-li/PycLens/blob/0b602f7ded910ca1ab4e105826fd26d3185ebcbc/pylens/RQ1_STATISTICS.md). The underlying campaign files were unavailable for this review. The proposed additional tables are specifications, not measured results.

## 1. What the reader should learn

**RQ1 (Exposure). How widely is bytecode distributed across Python releases, how often can reviewers locate corresponding source, and which functions in bytecode lacking local source can be reached from the specified roots in the static call graph?**

Organize the answer around three decisions a package reviewer faces.

1. **Which archives deserve a closer look?** Measure the frequency and concentration of shipped bytecode across formats, projects and individual archives.
2. **How much does consulting the other distribution help?** Establish whether missing source is concentrated in caches, whether artifacts are partly or wholly missing source candidates, and how often another archive supplies a candidate.
3. **What program structure would the reviewer need to inspect?** Measure callable code objects with path witnesses. Distinguish paths starting within the affected module from paths originating in modules with local source candidates.

Preserve the artifact as the primary unit. For each important result show how many artifacts are affected, with file and function counts describing their contents. RQ2 checks whether candidate source corresponds to shipped code. RQ3 assesses reconstruction. RQ4 evaluates specific inspection answers. RQ1 supplies their cohorts without claiming that a missing path match proves hidden code or a missed behavior.

## 2. Results that can be written now

| Statistic | Calculation | Result |
|---|---|---:|
| Observed artifact prevalence | 7,311 / 1,091,733 | 0.670% |
| Conservative upper bound from incomplete archives | (7,311 + 286) / 1,091,733 | 0.696% |
| Complete observations only | (7,311 − 5) / (1,091,733 − 291) | 0.669% |
| Mean occurrences per positive artifact | 230,936 / 7,311 | 31.59 |
| Local candidate present | 199,933 / 230,936 | 86.575% |
| No local candidate | 31,000 / 230,936 | 13.424% |
| Unknown local status | 3 / 230,936 | 0.0013% |
| Unique observed companion candidate among local misses | 223 / 31,000 | 0.719% |
| Additional candidate coverage across all occurrences | 223 / 230,936 | 0.097 percentage points |
| Local or additional unique observed companion candidate | 200,156 / 230,936 | 86.672% |
| Local misses without a unique observed companion candidate | 31,000 − 223 | 30,777 |

The interval for artifact prevalence is a missing-data bound, conditional on complete scans being correct. It is not a sampling confidence interval. Only 286 incomplete archives can newly enter the numerator because five already contain observed bytecode. Do not extend that bound to unobserved files inside incomplete archives.

The 223 are the manuscript's reported unique path candidates. Check candidate-set completeness in the exported records. If a search is incomplete, distinguish one observed candidate from confirmed uniqueness under the policy. The 30,777 residual includes unavailable counterparts, ambiguous candidates and incomplete searches. It cannot be labeled “no source anywhere.” Similarly, 168,520 distinct readable payloads cannot be subtracted from all 230,936 occurrences to measure repeat copies without checking the number of readable, hashed occurrences.

### Manuscript-ready replacement for the measured portion of §6.3

**Distribution of bytecode.** Across 1,091,733 downloaded artifacts from 598,832 projects, we observed 230,936 occurrences of `.pyc` files in 7,311 artifacts (0.670%). These artifacts contained an average of 31.6 occurrences. The inventory included 291 incomplete observations, five of which already contained bytecode. Even if all 286 remaining incomplete artifacts contained bytecode, the fraction of affected artifacts would be 0.696%. The observed files represented 168,520 distinct readable payloads.

**Source availability.** Of the 230,936 occurrences, 199,933 (86.58%) had a source candidate in the same artifact, 31,000 (13.42%) lacked one, and three had unknown source status. For the 31,000 occurrences without local candidates, we identified a single path-based source candidate in a same-release companion archive for 223 (0.72%). Across the full inventory, companion archives therefore increased observed candidate coverage by 0.097 percentage points, from 86.575% to 86.672%. RQ2 examines whether the identified candidates reproduce the distributed bytecode.

Add a paragraph on the paired, fully searched denominator before interpreting why the gain is small. Do not infer a typical artifact size from the mean. Replace the mean with the median and upper tail in the main text once available.

## 3. Recommended main-text evidence

### Table 8. Distribution and source availability by archive format

Use rows for wheel, sdist and all artifacts. For a narrow ACM column, use two panels with shared row labels.

| Panel | Columns |
|---|---|
| A · Distribution | Downloaded artifacts, artifacts with bytecode (n, %), distinct projects with bytecode (n, % of represented projects), observed occurrences, readable payload hashes |
| B · Source availability | Positive artifacts with any local miss (n, % of positive artifacts), mixed-source artifacts, artifacts missing candidates for all occurrences, occurrences without local candidates (n, % of occurrences), unknowns |

Use the observed archive as the denominator for the headline prevalence. Compare wheel and sdist rates with their respective populations. A project and a payload can appear in both formats. Compute the combined distinct count from the union. Keep incomplete artifacts in the prevalence analysis. Use complete artifacts with resolved source states when assigning exclusively all-present, mixed and all-absent profiles. Show a separate incomplete row or footnote.

**Most important missing numerator.** Count positive artifacts containing at least one source-less occurrence and divide by 7,311. Then report the same numerator over 1,091,733. The two rates tell a maintainer how often an affected archive contains an inspection gap and how common that situation is across the entire collection.

### Figure 3. Concentration of bytecode across projects

Plot cumulative share of occurrences against cumulative share of positive projects, ranked from largest to smallest count. Use separate curves for all occurrences and local misses. Rank projects independently for each curve and label that choice. Report the median, P90, P99, maximum, top-ten share and top-1% share. Use the number of positive projects for each cohort. Repeat with artifacts in the appendix.

Add a sensitivity analysis excluding the ten projects with the largest **total** occurrence counts, with the ranking fixed before inspecting source status. Recompute the local-miss fraction and companion gain. This tests whether a few bundled distributions explain the central finding. Include one descriptive case with unusually many files and one near the median, selected by a documented rule.

### Table 9. Paired release evidence and companion-source availability

**Panel A.** For each normalized project and release, classify the selected wheel and sdist independently as bytecode observed, complete negative, unresolved, or unavailable. Use a compact 2 × 2 matrix for determinate pairs. Report unavailable and unresolved releases alongside the matrix. Repeat for the presence of at least one occurrence without a local candidate. If multiple files of one kind exist, use any positive within that kind and disclose the rule.

For determinate paired releases let b denote wheel-positive/sdist-negative, c wheel-negative/sdist-positive, and N all determinate pairs including negatives. The difference in paired prevalence (wheel minus sdist) is (b − c)/N. Show b and c separately. Even a small net difference can hide substantial disagreement. Distinguish release-level disagreement from different copies of the same payload across both archives.

**Panel B.** Partition all 31,000 local misses by direction (wheel to sdist and sdist to wheel). Use unavailable companion, incomplete search, ambiguous, no candidate under policy, and one unique candidate under a complete search. Keep a separate count of single candidates under incomplete searches. Use complete-search ambiguity in the complete denominator when the candidate set is fully observed.

Report both quantities below. The numerator of the second may be smaller than 223.

- **Observed gain across the collection** is 223 / 31,000 among local misses.
- **Conditional candidate yield** is the number of fully searched misses with exactly one companion candidate divided by all fully searched misses having a companion. Also report the number of distinct artifacts receiving at least one additional candidate and the number whose entire local gap is covered.

If the conditional yield is high, availability of companion archives constrains the gain. If it is low, many misses persist under the matching rules even with a companion. If the search is frequently incomplete, retain the uncertainty. These explanations require different evidence.

### Table 10. Static evidence by local source status

Use local candidate present, absent, and unresolved as the main rows. Split the absent cohort into cache and outside-cache layouts in a second panel. Preserve unsupported and unsuccessful outcomes separately. A path outside a cache directory does not establish a standalone importable module or deliberate source omission.

| Column | Numerator and denominator |
|---|---|
| Graph coverage | Successfully analyzed occurrences / observed occurrences in that row |
| Callable content | Analyzed occurrences with callable objects / analyzed occurrences |
| Path evidence | Occurrences with a path to a callable / analyzed occurrences with callables |
| Breadth | Distinct artifacts and projects with at least one path-backed callable in the row |
| Callable-level evidence | Callable objects with a path / observed callable objects in analyzed occurrences |
| Cross-module evidence | Local-missing target artifacts with a path from a local-present module initializer / artifacts with both statuses represented in the same analyzed graph |

State that callable counts retain repeated occurrences. Show alternate caches separately in sensitivity analysis where feasible. A graph containing no callable objects and a graph containing callable objects with no observed path are different results.

**High-value additional analysis.** A function reached from its own module initializer may depend entirely on the assumption that every supplied module is a root. For a stricter observation, traverse the same frozen graph from only initializers of bytecode occurrences with local source candidates. Count distinct target callables in occurrences with no local candidate, target files, artifacts and projects. Any such path crosses an occurrence boundary. The starting module also comes from bytecode. Its source match does not certify source agreement.

Use the full exported call and eager-execution edges, including class-body connectors. The predecessor forest alone can lose alternate origins. Keep each artifact and exact magic group separate. Report all-root, initializer, declared-callable and local-present-initializer counts. They overlap. A second traversal is a sensitivity analysis of path origins on a fixed graph. Recomputing the points-to solution under restricted roots would answer a different question.

**Illustrative example.** Suppose the initializer of a file without local source and an initializer with local source can both call the same helper in the former file. One stored predecessor might show only the first route. Recomputing paths from local-present initializers recovers the second route. Review concrete witnesses in a stratified sample before interpreting the result.

## 4. Supplementary analyses, ranked by value

| Priority | Dimension | Measurement and use |
|---|---|---|
| High | Repeated payloads | Split readable hashes into singleton, repeated within one artifact, repeated across artifacts of one project and across projects. Among local misses, count hashes also observed with a local source candidate elsewhere. A matching payload provides a lead for RQ2, not local source. |
| High | Layout | Cross cache versus outside-cache with format and source status. Give both P(missing given layout) and P(layout given missing). The first describes within-layout rates and the second describes the composition of the 31,000 misses. |
| High | Source references | Cross source syntax references with bytecode graph paths at the occurrence level. Separate cases with no analyzed source, ambiguous name matches, failed parses and exact file references before discussing the strength of agreement. The two signals answer different questions. |
| High | Version coverage | Map exact magic to the pinned worker registry. For each supported version report analysis coverage, local-miss rates and function-path evidence. Show legacy and unrecognized bytes separately. Do not claim a release trend from a cross-sectional snapshot. |
| Optional | Popularity | With separately obtained file-level download counts, compare the fraction of downloads attributable to selected positive files with the unweighted fraction in the same eligible cohort. Use a common observation window, retain missing records and account for release age. A project download count cannot identify the downloaded wheel. |
| Optional | Paired packaging explanations | Review a stratified sample of discordant releases. Compare matching members and packaging metadata for evidence of bundled environments, test trees or build outputs. Classify unexplained cases explicitly. |

## 5. Reconcile the rest of the manuscript

The supplied PDF still promises environment-specific loading eligibility in the abstract, introduction, RQ1 wording, Figure 1, §4.1 and Table 3. Section 6.3 and the current program scope explicitly exclude it. Match the paper to the implemented static analysis.

- Replace the abstract's installation-scenario sentence with “We link source candidates and static references to individual bytecode occurrences and trace function-level paths from module initializers and declared entry points.”
- Rename §4.1 **Distribution Inventory and Static Reachability**. Replace Table 3 with the evidence definitions for artifact presence, local source, companion source, source reference, graph coverage and path origin.
- Move the root policy and path traversal description from §6.3 to §4.1. Keep one short reminder in the table caption. Preserve the detailed caveats in §8.
- Update §6.2 to bound **observed bytecode presence** at the artifact level. Replace promises of loading outcomes and installation evidence in Table 6, the review rubric, case selection, discussion and threats. Keep operational loading as a separate future question.
- Omit the “results pending” paragraph from the submitted version. Add graph results only after the corrected report reconciles. Avoid substituting older totals.
- Use a short RQ1 takeaway explaining spread, the incremental value of companion archives and the number of artifacts with cross-module paths. Avoid extending the static findings to actual installations, execution or security impact.

## 6. Companion reporting module

The kit targets the [report schema](https://github.com/awen-li/PycLens/blob/0b602f7ded910ca1ab4e105826fd26d3185ebcbc/pylens/src/rq1_statistics.py) at revision 0b602f7. It reads tables without modifying the input. It does not start CPyGraph or change the active campaign. See the included README for the join rules, supported tables, tests and remaining analyses. The package does not contain the campaign data.
