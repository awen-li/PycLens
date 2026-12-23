# Implementation contract

Source: author-supplied guide v1.0 (2026-12-19), §§2–5, 9, 12–14.
New interfaces and commands remain proposed until implemented and verified.

| Component | Owns | Excludes |
|---|---|---|
| C1 Distribution model | Inventory, release pairing, source candidates, layouts | Compilation, tool ranking, graph interpretation |
| C2 Representation construction | Recovery, exact output extraction, compilation, views | Declaring matches correct or choosing winners |
| C3 Program analysis | Structural/native facts, queries, coverage and witnesses | Cross-view identity or practical significance |
| C4 Evidence comparison | Alignment, property differences, attached review | Archive access, external execution, graph construction |

Runner owns planning, budgets, caching, retries and persistence; storage/process
utilities are injected. Reports consume immutable evidence. Services do not import
experiment drivers. T1 inventory uses C1 without graph/decompiler dependencies; its optional static
reachability stage uses the isolated CPyGraph component. T2 compares
B–S/B–P; T3 constructs R and shares the comparator; T4 reuses compatible snapshots.

Add `src/pyclens/` alongside legacy modules: model, distribution, representation,
program, comparison, study and infra. Register implementations in
`study/assemble.py`; use frozen records, pure transforms and protocols for
LoadingPolicy, RecoveryAdapter, FactProvider and Query. Preserve DataCollector's
existing ABC. Avoid RQ inheritance, service-global registry lookups and per-tool
schema columns. No generic workflow platform is required.

## Evidence and execution

Use versioned IDs with persisted release, archive digest, raw member path/ordinal,
environment, derivation, view, observation and comparison fields. Absolute paths,
process addresses and native IDs are not global identity. Reuse payload work while
retaining occurrences. Context-dependent keys include peers, names, roots/policy.

Plan every key; retain failed/unavailable/unsupported attempts. Separate process,
output, compilation, reference decoding, coverage and comparison outcomes. Zero
exit is not recovery. Persist bounded raw captures, exact extracted bytes and
extraction-rule version before cleanup; no silent syntax repair/lossy decoding.

Use SQLite, content-addressed files and deterministic exports with one writer.
Atomically publish verified blobs and commit their links with terminal status.
Resume verifies content and abandoned tasks. Retain attempts and explicitly select
results; symmetric resource escalation must not select favorable outcomes. Changes
invalidate descendants while preserving original observations and review history.

## Native worker and isolation

The guide audits CPyGraph at `4faaab488905733dc24e8a2d0d2e1716f9b3655a`;
recheck its API before integration. Build a PycLens worker per supported minor.
Pass explicit module manifests to the vector overload of
`PackageLoader::loadBytecode`, avoiding source compilation that could overwrite B.
Keep native objects inside the worker. Resolve roots per view without fallback;
request required graph products, using one coupled solve where appropriate.
Return versioned facts, witnesses, coverage, missing peers and terminal status.

Proposed graph scope is 3.10–3.14 subject to verified support; retain 3.8–3.9
inventory/structural cases. Unsupported async scheduling and other model gaps
remain unknown. Equal reported graphs do not establish semantic equivalence.

The coordinator never deserializes corpus code, imports packages, runs setup
scripts or executes recovered source. Untrusted tool/native processing requires
the designated disposable environment: separate filesystem, read-only inputs,
no secrets/network, bounded CPU, process-tree memory, time, processes, disk/logs.
Without it, use trusted controls and permitted inventory only. Timeouts alone
are insufficient. This requirement does not block manuscript editing/builds.

## Delivery sequence

- M0: freeze/reconcile baseline; clean wheel installation and help. CLI currently
  includes the functional `decompiler_roundtrip` module in the packaging list.
- M1: C1/T1; duplicate members, paired source, root relocation, caches, unknown
  installed metadata and occurrence-versus-payload fixtures.
- M2: shared T2; repeated nested compilations, typed constants, closure, handler,
  optimization changes and ambiguous alignment.
- M3: T3/adapters; zero-exit diagnostics, empty module, partial output, compilation
  failure, unavailable decoder and durable raw/extracted records.
- M4: native integration; preserved B, peers, roots, coverage and resource limits.
- M5: T4; changed guards/dependencies, repeated sites, missing peers and blind spots.
- M6: frozen campaigns/review, reconciled tasks and reproducible tables.

Start with a trusted wheel fixture exercising B–S and simulated B–R in one
engine: changed import, missing source, unchanged B digest. Then integrate one
real decompiler and graph build. Each milestone needs expected rows, a repeatable
command, failure coverage and clean installation. Do not run milestones merely
because a documentation revision describes them.

For current RQ1 paths, reporting integration, root sensitivity and user-approved
budgets, apply [the RQ1 exposure contract](rq1-exposure.md). Earlier loading-policy
proposals and blanket resource-cap requirements do not override that contract.

The first structural source-consistency pass is integrated in
`pyclens/src/source_consistency/`: planning, isolated compilation/comparison,
reporting and review sampling. Its supplied controls pass locally. This does not
establish corpus results or paired CPyGraph property comparisons. See the
maintained source-consistency integration README for commands and scope.
