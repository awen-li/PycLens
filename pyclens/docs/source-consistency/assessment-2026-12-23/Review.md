# RQ2 assessment for main-tosem(3).pdf

## Decision

The quantitative work in Section 6.4 is sufficient to proceed to RQ3. Preserve the current question and the primary measurement. For the final submission I would prioritize independent verification over further descriptive breakdowns. The remaining work should establish how reliably the matching rule identifies corresponding code and document what the observed differences mean for real releases.

## What the revision resolves

- Lines 426–445 and 929–947 now distinguish file comparison by position from comparison of corresponding definitions. The production controls and full rerun address the concern raised by the docstring example. An unchanged file-level result means the study preserved its original definition of reproduction. It does not establish the correctness of every matched site.
- Lines 899–904 give the previously missing archive-level evidence. Among the 4,954 fully compared archives, 2,927 reproduced every file, 1,691 mixed outcomes, and 336 differed throughout. The 2,027 fully covered archives with differences and 1,006 partially covered archives with differences sum to 3,033. Report the number of single-file archives within the 336 if available. A single file automatically gives a uniform result.
- Lines 989–999 now separate changes in the set of module names and relative import levels from repeated imports or changes in enclosing scope. The first category accounts for 12,528/12,793 (97.93%) and 6,902/7,119 (96.95%) of the observed scoped import differences. Avoid interpreting these counts as installed dependencies or executed imports.

## What deserves more prominence

The current Figure 3 still gives most space to the measurement the controls showed can flag unchanged definitions. I would move it to the supplement. The replacement graphic displays all 14 rows of Table 13, including incomplete matching and unresolved observations. The original Table 13 can remain in the paper if space permits. Otherwise preserve it in the supplement and explicitly list the seven properties when defining strict reproduction.

Match the wording of the discussion to the evidence. The primary strict file measurement finds constant differences most frequently. The second comparison most frequently observes instruction differences. In that second comparison an observed change can coexist with partial matching. Incomplete matching and absence of a difference are distinct. The observed rates are conditional on an initial structural difference. Neither result ranks the behavioral importance of the properties.

## Checks before finalizing the results

1. **Validate automatic matching and observed differences.** The paper states that 76,521/297,887 (25.69%) of all comparisons have incomplete matching. Show the corresponding fraction among the 35,844 strictly differing comparisons, separately for each source location. It cannot be inferred by adding incomplete columns across properties. Also report whether any initially agreeing pair gained a witnessed difference. If none did, give the count explicitly.
2. **Separate the effects of the two changes to the method.** If the paper attributes extra differences to either definition matching or operand resolution, compare the four combinations of positional or named matching and raw or resolved operands on the same candidates. Otherwise state only the combined effect. Keep unmatched definitions unresolved.
3. **Use a single independent review for RQ2 and RQ4.** Inspect the 66 files with different sources, across 19 projects, for explanation. Also sample the much larger group of 13,901 files for which the two sources were identical and both failed to reproduce the bytecode. Include observed changes, agreements, incomplete matches, and disputed cases. Validate the source mapping, the corresponding code site and the differing property separately. Preserve independent assessments and disagreements before resolution. Keep population estimates separate from diagnostic cases. RQ4 can use the same cases to assess the consequences for reviewers.
4. **Clarify the bridge from RQ1 to RQ2.** The aggregate counts still imply 233 files selected only with the other archive, compared with 223 that had no source in their own archive. Determine why the remaining ten lacked an eligible same-archive comparison, and explain the 113 exclusions between 199,933 same-archive matches and 199,820 selected comparisons. A candidate can be present but ineligible. These counts alone do not establish an error.

## Verification boundaries

Table13_checked.csv transcribes and checks the four outcome columns in the manuscript. Instruction_transitions.csv reconstructs the two directions from Table 13 and lines 982–987. For example, 19,296 instruction changes minus 2,903 newly observed changes gives 16,393 already flagged. Of 17,325 initially flagged pairs, 19 fully agree, leaving 913 unresolved. These calculations assume the reported transitions refer to the same strictly differing groups. Verify the derived cells against the authors' supplementary transition tables before publication.

All calculations use reported aggregates. I did not have the underlying comparison database, the supplementary transition files or the independent review records. No new production measurements or claims about the causes of discrepancies are made.

Run python3 RQ2_matched.py with Matplotlib to regenerate the figure, both CSVs and the arithmetic checks. Matched_results.tex contains replacement text and a caption. The original manuscript is unchanged.
