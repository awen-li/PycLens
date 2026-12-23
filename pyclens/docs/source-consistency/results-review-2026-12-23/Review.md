# Beyond Source · RQ2 review and verification notes

Reviewed Section 6.4, Tables 11–13 and Section 8 of the 23-page main-tosem(1).pdf. The supplied replacement is a draft. Its percentages and counts come from the manuscript and arithmetic on the reported totals. No full corpus database was available. The replacement uses three tables and one new figure. Table numbers in the notes below refer to the original manuscript unless stated otherwise.

## Editorial recommendation

Lead with what a reviewer can reproduce across the entire collection. The original 88.11% applies to completed same-archive comparisons. A reader can easily infer that this rate applies to every file. The revised text answers both questions and separates files that differed from files that could not be checked.

Use “source match” for a .py file found by path. Use “reproduced” for agreement on the seven measured structural properties. The terms “same archive” and “other archive” follow RQ1. Count each stored .pyc copy once in the collection-wide result. A single file can generate two comparisons. Keep the mathematical labels for the methodology if needed.

**Suggested RQ2 for Section 3.** How often can we reproduce distributed bytecode from the available source? Does it matter which archive supplies the source? When the bytecode differs, what changes?

**Suggested abstract sentence after verification.** Compiling available source reproduced the measured structure of 162,227 of 230,936 distributed bytecode files (70.25%), including 88.11% of the files we could compare. We observed at least one difference with source from the same archive in 3,033 of the 7,311 archives containing bytecode (41.49%).

## Reconcile the denominators before submission

| Quantity | Calculation from the draft | Result |
|---|---|---:|
| Files selected for both sources | 113,766 completed with both + 682 identical and 7,730 unknown source contents with neither completed | 122,178 |
| Files selected for at least one source | 199,820 + 122,411 − 122,178 | 200,053 |
| Files compared with at least one source | 183,908 + 113,979 − 113,766 | 184,121 |
| Files reproduced with both sources | 99,799 identical + 17 different | 99,816 |
| Files reproduced with either source | 162,044 + 99,999 − 99,816 | 162,227 |
| Files with only observed differences | 184,121 − 162,227 | 21,894 |
| Files selected with no result | 200,053 − 184,121 | 15,932 |
| Files with no eligible source | 230,936 − 200,053 | 30,883 |
| Additional files reproduced with another archive | 162,227 − 162,044 | 183 |

These counts assume the original Table 13 exhausts the files selected for both sources. Its reported cells show no file with exactly one completed comparison among files selected for both. Verify this assumption directly. The two figures that round to 88.11% refer to different denominators. Same archive is 162,044/183,908. Either archive is 162,227/184,121.

**Account for ten files.** The other archive was the only planned comparison for 122,411 − 122,178 = 233 files. RQ1 reported 223 candidates for files lacking a same-archive source match. A file can lack an eligible comparison even when a candidate exists. The remaining group appears to have ten files, of which eight were compared and none reproduced. Check other_only_cases.csv by local_state and same_search. Do not assign a cause from aggregation alone. Also reconcile 199,933 RQ1 same-archive candidates with 199,820 planned comparisons, a difference of 113 files.

**Check the figure.** The seven properties define structural agreement. Thus every changed component must belong to a comparison that differed. This lets us divide the original Table 12 counts by 21,864 and 13,980 respectively. The two sums, 98,644 and 63,766, count property differences. Dividing these sums by the corresponding numbers of differing files gives the mean number of properties that changed per file, 4.51 and 4.56. Neither sum counts unique files. These means also say nothing about how many independent edits occurred. Imports and nested names have their own denominators.

## The next analyses worth doing

| Priority | Research question | Deliverable from the audit |
|---|---|---|
| 1 | Did the static import evidence or nested names change when underlying structure differed? | property_effects.csv gives the joint outcomes, retaining unknowns. Use the number of structurally differing pairs with a complete result for each observation. Show separate and overlapping changes. |
| 2 | What explains the 24 cases in which the archive changes the answer? | paired_cases.csv identifies the files. Review all 66 cases with different source bytes. Count distinct projects. Check path mappings, source edits, build metadata and optimization. Include a case where both differing sources still reproduce the structure. |
| 3 | Does a difference affect a single file or the whole archive? | archive_breadth.csv splits wheels and sdists. Report mixed outcomes alongside fully covered archives where every file differed. Partial coverage can make an archive appear uniform. |
| 4 | Which changes occur together? | component_combinations.csv supports a distribution from one to seven properties and the most frequent combinations. Inspect a positional alignment artifact before interpreting multiple flags as many code changes. |
| 5 | Do compiler coverage or format explain the pattern? | format_version.csv separates wheels and sdists by interpreter build and bytecode format. Plot coverage beside disagreement. Do not rank small or poorly covered strata. |
| 6 | Is there independent evidence that the source bytes differ from those used to build the cache? | header_evidence.csv cross-tabulates stored source-hash agreement with structure in hash-based caches. Timestamp-only caches cannot answer this question. A differing hash does not identify the cause. |

For the next main-text addition prioritize the first analysis. Its table can have four columns for changes in imports only, nested names only, both or neither. Add a separate incomplete count. Split by source location. The worker compares module name, import level and enclosing scope with multiplicity. A change can reflect scope movement or repetition. To claim a changed set of imported modules, independently compare module names and relative levels after dropping scope and multiplicity.

Keep the original marginal property counts online for reproducibility, including the different import denominators. Move the fixed diagnostic filename and its effect on serialized byte equality to the measurement discussion. Verify causes with actual cases before attributing differences to stale caches, generation or packaging. Reserve verified changes to analysis answers for RQ4.

## Files and commands

PycLens_RQ2_Results.tex compiles with pdfLaTeX and includes Figure3.pdf. Its first lines explain how to insert the section into the manuscript. Update the table labels and any references to the previous Table 12. The replacement keeps Tables 11–13 and adds Figure 3. The full manuscript is unchanged.

Run the following commands in the unpacked directory.

~~~bash
python3 audit.py
python3 audit.py --db /path/to/pairs.sqlite --out audit-rq2 --check-paper
python3 figure.py
pdflatex PycLens_RQ2_Results.tex
pdflatex PycLens_RQ2_Results.tex
~~~

The first command checks manuscript arithmetic using Figure3_Data.csv. The second command requires the completed SQLite database with the RQ2 kit’s outcomes view. It reads that database without changing it and writes to a new directory. manuscript_check.csv compares the derived totals with the database and the command fails if any checked total differs. Inspect link_reconciliation.csv and dual_agreement.csv for missing or unexpected groups. The script was tested on generated controls and requires Python 3.10+ with SQLite JSON support. It does not recompile code. The third command requires Matplotlib and recreates the figure using the manuscript counts. To change those counts, edit figure.py after verifying the database. The last two commands rebuild the PDF.

The kit includes no raw study data, graph results or reviewer decisions. The audit does not determine causes. It identifies which measurements need review.
