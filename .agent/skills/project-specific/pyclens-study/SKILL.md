---
name: pyclens-study
description: Revise the PycLens empirical paper or its study implementation using the paired source/bytecode comparison contract. Use for PycLens research questions, measurements, architecture, evidence audits, and manuscript updates.
---

# PycLens study revision

Follow the author-supplied **PycLens Design and Implementation guide v1.0,
December 19, 2026**, originally at
`/home/wenli/PycLens_Design_and_Implementation.md`. Its four-RQ design supersedes
the three-RQ sketch in `/home/wenli/PycLens_Revision_Strategy.md`. The title is
*Beyond Source: Understanding the Gap Between Python Source Code and Distributed
Bytecode*. Preserve later explicit user corrections.

Use the empirical thread: problem, knowledge gap, questions, study design,
findings, implications. Apply the local `write-research-paper`,
`empirical-study-paper-sections`, and `write-clearly` skills when drafting.

For RQ1, the author-supplied [exposure guide](../../../../pyclens/docs/rq1/PycLens_RQ1_Exposure.md)
and [current reporting contract](references/rq1-exposure.md) supersede the earlier
loading-assessment scope. Apply later explicit user corrections first.

For RQ2, apply the author-supplied
[source-consistency guide](../../../../pyclens/docs/source-consistency/PycLens_RQ2_Design.md)
and the [integration status](../../../../pyclens/docs/source-consistency/README.md).
The [current RQ2 results contract](references/source-consistency-results.md)
applies the later author-supplied results and review bundle, verified against the
completed database. Keep synthetic examples separate from corpus findings.

Name files under `pyclens/src` by functionality or feature, not RQ numbers.
Public study commands and frozen output filenames may retain their RQ labels.

Read the relevant project reference:

- [Study contract](references/study-contract.md): RQs, units, representations,
  static exposure, comparison semantics, review and estimators.
- [Implementation contract](references/implementation-contract.md): C1–C4,
  T1–T4, extension boundaries, durable evidence, worker constraints and milestones.
- [Evidence and manuscript](references/evidence-and-manuscript.md): baseline
  provenance, historical-label problems, missing evidence and synchronization.

## Stable decisions

1. RQ1 is exposure; RQ2 source consistency; RQ3 recoverability; RQ4 inspection
   implications. Include source-present subjects in RQ3; RQ2/RQ3 overlap.
2. Compare immutable shipped B with compiled local source S, compiled paired
   source P, or compiled recovery R(tool). T2 and T3 share the comparator.
3. Freeze context before substituting a module. Whole-view inspection workflows
   are separate experiments with explicit change sets.
4. Presence, candidate matching, cache validity, compilation, structural
   agreement, model facts and verified consequences are distinct measurements.
   Preserve failures and unknowns; missing evidence is never an empty answer.
5. Existing code and old outputs do not establish that the proposed tools or
   new measurements exist. Mark implementation and evidence status explicitly.
6. Keep former crash experiments outside the new population and default
   dependencies. Preserve historical artifacts and commands for replay.

This skill does not authorize corpus campaigns, package execution, publication
or external communication. Documentation revisions require document validation,
not study workloads.
