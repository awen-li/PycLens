# PycLens project statement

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
