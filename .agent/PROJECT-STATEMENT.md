# PycLens project statement

December 22, 2026 user scope clarification: primary RQ1 statistics use each
distributed artifact independently and measure artifact-local source candidates.
Cross-artifact source matching is optional/deferred; a companion sdist never
makes a wheel locally source-present. The packaged `rq1-statistics` component
is complete for this scope and has run over the validated inventory. See
`PycLens/RQ1_STATISTICS.md`. Loading eligibility remains unmeasured and must not
be inferred from these counts. This clarification supersedes earlier references
that make cross-artifact matching mandatory for primary inventory statistics.
Subsequent clarification: cross-artifact **availability tables are mandatory**
in every statistics report. The CLI no longer offers an opt-in flag. This
requires same-release wheel/sdist accounting, including negative artifacts;
it does not change artifact-local source counts or establish source-member
correspondence. The latest generated tables are in
`PycLens/data/campaigns/rq1-end-2026-07-25/rq1-statistics-required-pairs/`.

Updated 2026-12-19 from the author-supplied **PycLens Design and Implementation
guide v1.0**. Its four questions supersede the earlier three-question revision
sketch. See [the project skill](skills/project-specific/pyclens-study/SKILL.md).

## Identity and objective

**Title:** Beyond Source: Understanding the Gap Between Python Source Code and
Distributed Bytecode.

**Type:** Empirical software engineering study; TOSEM revision context.
**Readers:** Package reviewers, maintainers and program-analysis researchers.
**Thread:** Problem → knowledge gap → questions → design → findings → implications.

Determine when shipped source, recovered source and direct bytecode evidence
yield different verified answers to the same question about a release, and
whether the subject is eligible for loading under a declared environment.
Frequency and practical consequences remain unmeasured under the new protocol.

## Questions and evidence

| RQ | Construct | Evidence required | Status |
|---|---|---|---|
| RQ1 Exposure | Distribution, source availability, loading relevance | Inventory, paired releases, validated links and loading scenarios | Historical summaries exist; new joins and assessments missing |
| RQ2 Consistency | Agreement of B with S/P | Unique source links, compiler profiles, stable comparisons | Proposed shared engine |
| RQ3 Recoverability | Staged yield and preservation of named facts | Every planned tool attempt, exact output, compilation and B–R | Old process labels exist; revised fidelity evidence missing |
| RQ4 Implications | Verified changes to inspection answers | Fixed-context substitutions, W1/W2/W3, independent review and cost | Planned |

B is immutable shipped bytecode; S compiled local source; P compiled same-release
companion source; R(tool) compiled extracted recovery. Source candidates, header
validity, compilation, structural agreement, model facts and consequences are
separate measurements.

## Architecture and boundaries

C1 models distributions; C2 constructs representations; C3 produces program facts;
C4 compares evidence. T1 assesses exposure/loading, T2 consistency, T3 recovery
and T4 implications. T2/T3 share the pair engine. Hold interpreter, peers, roots,
settings and questions fixed for substitutions; whole-view changes are explicit.

New src/pyclens services, native CPyGraph workers and pyclens study commands are
proposed. Preserve the existing implementation during migration. Former crash
experiments are outside the new population and default dependencies.

Retain negative releases, missing counterparts, ambiguity, failures and unknowns.
Count projects, artifacts, occurrences and payloads separately. Include source-
present recovery controls. Review agreements and unresolved cases as well as
differences; retain sampling weights and project clusters. Path matches, exit
codes and graph differences do not establish intent, execution, semantic
equivalence or security consequences.

## Evidence status and next dependency

Code baseline: d2521ed6399647aa1ac5cf51408af8826441f835.
Paper baseline: 0d0581d505514a95e2adecb569ea3bdd86d46031 (nested repository).
Saved aggregates were inspected; raw reconciliation and the new campaign have
not been performed here. The manuscript is a revision/protocol draft with
explicit evidence markers.

Next implementation dependency: M0 baseline audit and clean installation,
followed by a trusted wheel fixture exercising B–S and simulated B–R through one
comparator. Real-tool/corpus expansion requires validated controls and the
specified worker isolation. No positive-finding quota applies.

## RQ1 implementation update — December 22, 2026

The user's latest scope replaces runtime loading eligibility with static
static references and function-level call-graph reachability. Cross-artifact source-candidate tables are
mandatory and do not alter artifact-local source-presence counts.

Inventory and statistics are complete for 1,091,733 artifacts. Internal RQ1 analysis
implements same-release candidate matching, isolated source syntax analysis and
CPyGraph function-level call-graph evidence, with separate source/bytecode views and
explicit ambiguity, unsupported versions and failures. CPython 3.12 is verified
against authored controls. Reachability traverses the call graph from all supplied module initializers
plus optional declared entry functions. No path means unresolved, not proven
unreachable; runtime loading eligibility remains outside scope. Full-corpus enrichment is pending.
See `PycLens/RQ1_STATISTICS.md` for reproducible commands and evidence boundaries.

The public interface remains `rq1-statistics`. Source matching and static analysis
are internal stages, with one report and no separate refinement command.

CPyGraph is pinned as the `PycLens/third_party/CPyGraph` submodule. The small
internal component builds explicit bytecode-module views and traverses native CG
facts; native objects stay in the isolated worker. The verified pin is
`d99116c3c4302170568ed487f1bbff3dabed9971` (CPython 3.12 controls).

The user rejected fixed analysis resource caps after the lsglang allocation
failure. Current CG workers retain isolation but impose no address-space, CPU,
wall-clock or output-size cap. Historical campaign settings remain frozen;
retries must be recorded separately. Only CG with prerequisite CFG construction and coupled on-the-fly PTA are requested, followed by function-level reachability traversal.

User clarification (2026-12-22): discuss the assumptions and limitations of function-level static reachability in Threats to Validity. RQ1 keeps the root policy and measurement definition; a missing path remains unresolved, and a reported path does not establish execution. CPyGraph supports 3.10–3.14 through matching-runtime builds; the previous 3.12-only coverage was an integration limitation.

RQ1 result preparation (2026-12-22): artifacts are the primary unit. Module layout and module-name collisions are internal integration details, not exclusion criteria; v5 retains those bytecode occurrences using distinct internal identities. The verified inventory and source-candidate table are now included in the paper; corrected reachability totals remain pending v5. Decode failures use the operational label malformed bytecode (decoder-rejected), without claiming a root cause beyond the saved diagnostic. The v5 workflow uses 20 workers and regenerates the results and paper after completion.
