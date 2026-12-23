# PycLens · RQ2 — Source–Bytecode Consistency

**Beyond Source: Understanding the Gap Between Python Source Code and Distributed Bytecode**

**Research question.** How often does compiling the available source reproduce the structure of distributed bytecode? When the two differ, which program properties change, and what explains the differences?

**Decision for the first implementation.** Use a bytecode file and a source origin as the comparison unit. Freeze one primary compiler setting before observing agreement. Compare the two source origins independently. Report what remains unknown. The accompanying Python kit implements a first measurement pass, report generation and review sampling. There are no new PyPI findings in this guide.

## 1. What RQ2 adds

RQ1 establishes whether a source file exists at an expected path. RQ2 tests the candidate by compiling its original bytes. RQ3 substitutes decompiled source in the same comparison. RQ4 asks whether an independently verified analysis answer changes when a reviewer uses a different representation.

| Question within RQ2 | Primary statistic | Evidence to show |
|---|---|---|
| How often does the available source reproduce the bytecode? | Structural matches / comparable pairs, alongside comparable / planned pairs | Same archive and other archive separately |
| Which differences remain after changing compiler settings? | Files matching only at another optimization level, files different at all three levels, unknowns | Fixed primary level and all recorded alternatives |
| What changes when structure differs? | Counts of changed components, static imports and nested code names | Paired observations on the same file and supporting differences |
| Does the other archive help? | Same-source-only agreement, other-source-only agreement, both, neither, unknown | Same bytecode file with both candidates, split by whether source bytes are identical |
| Why do differences arise? | Independently reviewed explanations and unresolved cases | Reproducible comparisons, mapping evidence and documented build information |

A strong paper result would quantify both the frequency and the nature of disagreement. A difference in a compiler-generated field alone cannot establish a change in runtime behavior.

## 2. Form the population before opening any archives

For the manuscript snapshot, reconcile **230,936 bytecode files in 7,311 archives**. Preserve repeated copies, duplicate member paths and alternate caches. Use the RQ1 archive ID and zero-based archive member ordinal. Record the manifest identifier as the namespace for these keys. A digest is useful for sensitivity analysis and deduplicated storage. The same bytes may appear in different releases with different source files.

| Starting observation from RQ1 | Files | Meaning for RQ2 |
|---|---:|---|
| Same-archive source candidate | 199,933 | Verify a unique match and a complete search before scheduling |
| No same-archive candidate | 31,000 | Search the other archive and keep a separate source-availability stratum |
| Unknown same-archive status | 3 | Keep the reason and independently assess the other origin |
| Unique additional candidates among the 31,000 | 223 | This subset does not enumerate all other-archive candidates |

The planner emits **461,872 source-search records** if the full snapshot is used. These are two searches for each file. The number of compilation pairs comes from the validated unique matches. Never use 199,933 + 223 as that total.

1. **Same archive.** For a tagged cache such as `pkg/__pycache__/utils.cpython-311.pyc`, look for `pkg/utils.py`. For a legacy `pkg/utils.pyc`, look for `pkg/utils.py`. Use the inventory’s original path rule, then recover the source ordinal during the archive read. Duplicate matches remain ambiguous.
2. **Other archive.** Pair a wheel with the selected sdist of the same normalized project and exact release, or an sdist with its wheel. Consume the RQ1 path projections for wrappers, source directories and wheel layouts. Retain each matching rule. Search even when a same-archive match exists.
3. **Inclusion.** Schedule one comparison only for a unique match with a complete candidate search. The prototype conservatively treats an incomplete original inventory as insufficient to establish a unique local candidate. A unique candidate with an incomplete cross-archive search is also withheld. Show these counts separately.
4. **Independence from RQ1 graph coverage.** The 15,042 analyzed files without local source are a reachability subset. RQ2 starts from the entire inventory. No path or reachable-function filter is applied.

## 3. What the implementation must keep

The database is the measurement record. The original archives remain the source of replayable bytes. The kit opens RQ1 inputs read-only and never deletes an archive.

| Record | Key | Essential fields | Why retain it |
|---|---|---|---|
| Campaign | Manifest and run | RQ1 manifest, input report digests, runner and worker digests, interpreter registry | Reconstruct the exact comparison policy |
| Archive | RQ1 archive ID | Normalized project, release, filename, format, recorded path, archive SHA-256 | Verify both sides refer to the same release |
| Bytecode file | Archive ID + ordinal | Raw and canonical paths, digest, read status, header hex, magic bytes, local status, primary optimization and its basis | Separate repeated files and select the interpreter |
| Source search | File + origin | Unique, absent, unknown, incomplete, ambiguous or unavailable, source archive and member, projection evidence | Reconstruct every exclusion and retain the full denominator |
| Source bytes | Source archive + ordinal | Raw bytes in the verified archive, exact member name via ordinal, size and SHA-256 recorded at read time | Compare independent candidates and reproduce compilation |
| Compiler | Runtime profile | Exact magic, executable digest, CPython version and build, architecture, configuration, optimization, filename policy | Evaluate how much disagreement depends on the compiler |
| Attempt | Source search + optimization | Outcome, error, header observations, raw payload digests, component results, bounded difference evidence | Keep mismatches, unsupported cases and processing failures distinct |
| Review | Sampled comparison + reviewer | Inclusion probability, original assessment, mapping and compiler evidence, cause, confidence, adjudication | Support causal explanations without treating every discrepancy as a defect |

Implementation tables are `meta`, `archives`, `files`, `links` and `attempts`. The `outcomes` view joins the primary attempt while retaining every search. An unattempted search is distinct from a failed comparison. Relative archive paths are interpreted from the coordinator’s working directory. Run from the original collection working directory or restore its path mapping.

### Disk retention

Keep the original RQ1 inventory database, completion status, settings, final statistics including the full cross-archive CSV, manifest and acquisition records. Keep all bytecode-bearing archives and the relevant same-release source archives. Preserve unresolved records and potentially relevant companions until adjudication. A source-only archive can supply the only reproducible source, even when the bytecode archive has a local candidate.

The kit stores compact results and reads members in memory. It writes no per-attempt recompiled files or permanent extraction trees. `inputs.csv` lists directly referenced archives and their sizes when found. Its sum is a logical file-size total. It is **not a safe deletion list**. Ambiguous searches can refer to additional archives through the original RQ1 evidence. Before pruning anything, separately preserve all unresolved candidates and any inputs needed to rerun RQ1, RQ3 or RQ4. If archive retention is infeasible, implement and verify a content-addressed byte store first. The current reader requires archives.

## 4. Comparison procedure

### 4.1 Select a compiler without using the outcome

Use CPython 3.8–3.14 as the proposed structural study range and supply one pinned executable per exact magic. The tested versions are listed in §8. No matching interpreter means `no_runtime`. Version evidence from the filename alone cannot authorize decoding. A contradictory standard cache tag becomes `tag_magic_conflict` in this pilot.

The prototype infers the primary level from a conventional cache suffix, including levels 1 and 2. Untagged caches default to level 0. This is a declared assumption. If reliable build records are available, use them in a separately versioned plan before the main campaign. Never select the level that maximizes agreement. For each decodable pair run all three levels using the same interpreter.

Compile the original bytes with `compile(source_bytes, '<rq2>', 'exec', flags=0, dont_inherit=True, optimize=level)`. Preserve encoding declarations. The procedure neither imports package modules nor executes the compiled code. A deterministic filename makes the location comparison explicit. Record uncertainty about the original patch build. A matching magic value does not recover that build.

### 4.2 Separate evidence layers

| Layer | Recorded measurement | Interpretation |
|---|---|---|
| Source and header | Timestamp mode with stored size, or checked/unchecked hash mode with recomputed source hash | Size alone is weak evidence. No archive timestamp equivalence is assumed. |
| Raw payload | Shipped bytes after the 16-byte header versus the rebuilt serialized code object | Diagnostic only. Filenames, line tables and serialization choices can change these bytes. |
| Locations | Filename, first source line and line table | Report separately. The stable compilation filename can itself explain a difference. |
| Code structure | Nested signature and flags, bindings, typed constants, instructions, jump targets, exception encoding and stack size | All seven components must agree for a strict match. This criterion is deliberately sensitive to representation changes. |
| Named observations | Multiset of nested scope names, and multiset of static imports by enclosing scope, relative level and module | Each observation has its own comparable denominator. Missing decoding support yields unknown. |
| Reviewed explanation | Source path, source contents, version and build evidence, and a reproducible differing component | Required before attributing differences to a cause. |

A valid supported header is decoded at its fixed offset. Unsupported flags, invalid formats, a failed decode or extra serialized data remain explicit. The worker uses structural child positions, typed constants and logical jump targets. It preserves operand indices and compares exception tables conservatively. A code insertion may shift child positions, so a differing component count is not an estimate of edited functions. The first differing structural index and digests are audit pointers. Replay the cited member to inspect actual instructions.

**Scope limits.** `scopes` counts nested code names including compiler-created scopes. It does not classify functions and classes. `imports` observes static module references and their multiplicity. It does not resolve dynamically constructed imports or identify all imported attributes. `branches` records jumps and polarity through opcodes. It is not a full control-dependence analysis. CPyGraph results for call targets, guards, data dependencies and exception-handler coverage require separately validated paired analyses. Do not infer those answers from opcode, scope or exception-table equality.

### 4.3 Interpret the two-source experiment

For a file with both unique sources compare the same shipped bytes under the same primary profile. Keep same-archive and other-archive source hashes.

| Same archive | Other archive | Interpretation to investigate |
|---|---|---|
| Agrees | Agrees | Both candidates reproduce the measured structure, even if text differs |
| Agrees | Differs | Check release-specific source and packaging differences |
| Differs | Agrees | The other archive supplies a reproducible alternative. Review the local mapping and build. |
| Differs | Differs | Investigate shared build differences, stale candidates, generated code or mapping uncertainty |
| Unknown | Any, or vice versa | Retain partial evidence and report separately |

Identical source bytes producing different structural outcomes under identical conditions warrant a pipeline audit. Files with only an other-archive candidate constitute a separate experiment measuring how often these additional candidates reproduce the shipped bytecode.

## 5. Suggested paper tables and denominators

**Table 1 — Comparison coverage.** Split by same archive, other archive with local source, other archive without local source, and unresolved or ambiguous local status. Report files searched, unique complete links, missing, ambiguous, unavailable, incomplete, unsupported, failed to read, failed to compile, successfully compared, and pending. Within each origin the search counts must sum to all RQ1 files.

**Table 2 — Source–bytecode agreement.** Rows for structural agreement, typed constants, instruction stream, jumps, exception data, scope names and static imports. For each property report the following quantities.

- Planned pairs P include all unique complete source links, including failures.
- Comparable pairs C have a known result for the property under the primary profile.
- Matching pairs A and differing pairs D satisfy C = A + D.
- Coverage = C / P. Conditional agreement = A / C. Unknown = P − C. A zero denominator is undefined.
- For header diagnostics additionally separate applicability from failures. Hash checks apply only to hash-based caches. Size checks apply only to timestamp-based caches. Use the SQL below for those denominators.
- Use the file as the main counting unit. Show the number of distinct affected archives and projects beside the file total. Categories can overlap.

**Table 3 — Joint comparison of the two sources.** Use the matrix in §4.3. Among pairs where both results are known, report how often the other archive agrees when local source differs. Preserve unknown cells next to this conditional statistic. Never compare two origin-wide percentages as a matched effect.

**Figure — Sensitivity to optimization and interpreter version.** For each origin and version, show primary agreement, agreement only at another level, differences at every level, incomplete alternative results and unknown primary results. Group version by the pinned runtime registry. A different level that reproduces the code supports an explanation, but does not establish the original build flags.

**Table 4 — What changed and why.** Cross-tabulate structural disagreement with changes in static imports and scope names. Report explanation categories only after review. Restrict claims to the verified evidence. If space is tight, combine the joint comparison and compiler sensitivity in the main text and place detailed component counts in the appendix.

**Robustness checks.** Report per-project distributions and the equal-project mean over projects with comparable pairs, alongside excluded-project counts. Recompute after excluding the ten largest projects ranked by all RQ1 bytecode files. Also group by bytecode digest, source digest, origin and compiler profile to measure sensitivity to duplicate pairs. Keep contradictory results within an identical group visible as an audit failure. These checks are supplementary to the file-weighted estimates. If using intervals, resample projects as clusters, preserving all paired records and declared sampling weights. The inventory is a frozen collection, not a probability sample of all Python installations.

## 6. Run the implementation

The kit is a standalone add-on for the [PycLens repository](https://github.com/awen-li/PycLens). It reads the schema produced by [inventory_scan.py](https://github.com/awen-li/PycLens/blob/main/pyclens/src/inventory_scan.py), [rq1_statistics.py](https://github.com/awen-li/PycLens/blob/main/pyclens/src/rq1_statistics.py) and [rq1_enrichment.py](https://github.com/awen-li/PycLens/blob/main/pyclens/src/rq1_enrichment.py). It leaves existing CLI commands, decompiler experiments and the RQ1 pipeline unchanged. Validation input file digests are included in the kit.

Unzip the package beside the data directory, or set the following absolute paths for the unpacked kit, data and a new output location. Use a Linux coordinator running Python 3.10 or later with SQLite JSON functions. The corpus runner requires Bubblewrap, user namespaces and pinned CPython executables installed under `/usr`. Use a dedicated research host configured for isolated processing. The RQ1 manifest, settings, database and reports are trusted study inputs. Treat all archive members as untrusted.

Required RQ1 files relative to the collection directory are `rq1-inventory/inventory.sqlite`, `rq1-inventory/settings.json`, `rq1-inventory/status.json`, `rq1-statistics/summary.json` and `rq1-statistics/bytecode_analysis.csv`. If the statistics directory was customized, pass `--statistics PATH` to the planner. A manuscript table or an aggregate CSV cannot substitute for these files.

```bash
KIT="$PWD/rq2"
DATA="$PWD/data"
OUT="$PWD/results-rq2"
mkdir -p "$OUT"

python3 "$KIT/rq2.py" plan --data-dir "$DATA" --db "$OUT/pairs.sqlite"
python3 "$KIT/rq2.py" report --db "$OUT/pairs.sqlite" --out "$OUT/preflight"
```

Inspect the population counts, missing archive count and runtime requirements first. A preflight report shows all eligible links as pending. Preserve a copy of the unexecuted plan if comparing multiple interpreter registries. Use a new output directory for every report.

```bash
# Example registry for a pilot. Supply all intended runtimes before the first run.
python3 "$KIT/rq2.py" run --db "$OUT/pairs.sqlite" \
  --python /usr/bin/python3.12 --python /usr/bin/python3.13 --limit-groups 10

# Continue the same plan with exactly the same registry.
python3 "$KIT/rq2.py" run --db "$OUT/pairs.sqlite" \
  --python /usr/bin/python3.12 --python /usr/bin/python3.13

python3 "$KIT/rq2.py" report --db "$OUT/pairs.sqlite" --out "$OUT/final"
python3 "$KIT/sample_review.py" --db "$OUT/pairs.sqlite" \
  --out "$OUT/review" --seed rq2-pilot-v1 --per-cell 10
```

One group comprises a bytecode archive, source archive and bytecode magic. The first ten groups are a smoke test, not an estimation sample. Completed groups are committed to SQLite. A repeat invocation skips recorded outcomes including failed or unavailable cases. Change profiles, code, archive availability or retry policy only in a new plan. A completed pilot with just two runtimes cannot be extended by appending additional executables to that database.

**Resource policy.** The prototype is serial. Each disposable worker receives at most 256 comparisons, a 16 MiB member budget, 192 MiB of selected bytes per archive read, 200,000 archive entries, 1.5 GiB of address space, 120 CPU seconds and 150 wall seconds. A batch error may affect several comparisons. Review such failures in smaller batches under a distinct run identifier before interpreting them. Archive digests are verified on each read. This prioritizes storage and traceability over throughput. Before a full run, measure elapsed time, peak memory, SQLite growth and repeated archive reads on a representative pilot.

### Output map

| Output | How to use it |
|---|---|
| `run.json`, `inputs.csv` | Check manifest, executable profiles, referenced archive sizes, missing files and pending links |
| `population.csv` | Account for every search and primary outcome by source origin and RQ1 local status |
| `properties.csv` | Read planned, comparable, agree, differ, unknown, coverage and agreement by property. Filter one stratum at a time. |
| `paired_sources.csv` | Compare both source origins for the same bytecode, including identical versus different source bytes |
| `optimization.csv` | Separate primary matches from matches observed only at other optimization levels |
| `changes.csv`, `primary_differences.csv` | Inspect joint changes in structure, scope names, imports and location metadata |
| `archive_project_counts.csv`, `project_rates.csv` | Count affected archives and projects. |
| `review_candidates.csv` | Locate each planned comparison in SQLite. This index includes matches and failures. |
| `design.csv`, `review_A.csv`, `review_B.csv`, `adjudication.csv` | Preserve the sampling frame, independent assessments and resolutions |

The `example` directory contains **synthetic controls only**. One wheel holds eight bytecode files. Five local sources and three other-archive sources are scheduled. Of the five local pairs, three are comparable, one matches structurally, one fails compilation and one has unavailable magic. The three other-archive comparisons agree. A changed import, a level-dependent result, identical copies and an ambiguous source path illustrate why the intermediate records matter.

### Useful SQL checks

Run against the RQ2 SQLite database. The kit also includes these queries in `checks.sql`.

```sql
-- All files, one row per origin per file, primary state visible.
SELECT origin, state, count(*) AS files
FROM links GROUP BY origin, state;

-- Independent population of other-archive candidates.
SELECT local_state, count(*) AS planned, count(strict) AS comparable,
       sum(strict = 1) AS agreements, sum(strict = 0) AS differences
FROM outcomes WHERE origin = 'other' AND state = 'unique'
GROUP BY local_state;

-- Header diagnostics within their applicable populations.
SELECT origin, json_extract(detail,'$.header_type') AS mode,
       count(*) AS applicable, sum(json_extract(detail,'$.hash_match')) AS hash_matches,
       sum(json_extract(detail,'$.size_match')) AS size_matches
FROM outcomes WHERE json_extract(detail,'$.header_type') IS NOT NULL
GROUP BY origin, mode;

-- A consistency check. Any returned row needs a pipeline audit.
SELECT s.file, s.link, p.link FROM outcomes s JOIN outcomes p USING(file)
WHERE s.origin = 'same' AND p.origin = 'other'
  AND s.source_sha = p.source_sha AND s.strict <> p.strict;

-- Sensitivity to duplication. Do not collapse identical bytecode with distinct sources.
WITH g AS (
 SELECT origin, sha, source_sha, magic, primary_opt,
        min(strict) AS low, max(strict) AS high, count(*) AS copies
 FROM outcomes WHERE strict IS NOT NULL
 GROUP BY origin, sha, source_sha, magic, primary_opt
)
SELECT origin,count(*) AS distinct_pairs,sum(copies) AS compared_files,
       sum(low <> high) AS conflicts,sum(low = 1 AND high = 1) AS matching_pairs
FROM g GROUP BY origin;

-- Recalculate agreement without the largest bytecode contributors.
WITH top_projects AS (
 SELECT a.project FROM files f JOIN archives a ON a.id = f.archive
 GROUP BY a.project ORDER BY count(*) DESC, a.project LIMIT 10
)
SELECT origin,count(*) AS planned,count(strict) AS comparable,avg(strict) AS agreement
FROM outcomes WHERE state='unique' AND project NOT IN (SELECT project FROM top_projects)
GROUP BY origin;
```

## 7. Review procedure and acceptance checks

The sampling script forms strata by origin, wheel versus sdist and result. The results are agreement, alternative-only match, changed imports or scopes, other structural difference and unresolved. It samples file–source pairs without replacement using a recorded seed. Ten per cell is a pilot choice. Choose the final allocation using pilot frequency, precision and project coverage. The script records inclusion probabilities and inverse-probability weights. It does not produce adjudicated causes or confidence intervals.

1. Freeze the frame, primary compiler selection, review questions and seed before review. Keep handpicked examples separate.
2. Have two reviewers independently inspect the archived member identity, source mapping, compiling interpreter, changed fields and replay evidence. Give them the case identifiers and measured evidence. Keep each initial decision unchanged.
3. Record mapping correctness, build certainty and the supported explanation separately. Suggested explanation codes are mapping error, optimization-dependent, documented build variation, generated source, stale source or bytecode with provenance, analysis error, no measured difference and unresolved. A discrepancy alone cannot identify stale code or deliberate manipulation.
4. Measure initial agreement before resolving disputes. Preserve the final rationale and links to source lines or bytecode scope and instruction locations. The prototype’s component digests narrow the search. They are insufficient by themselves to establish cause.
5. For estimated cause shares use the recorded weights within the appropriate target population. Cluster uncertainty estimates by project. Report separately any targeted cases added to explain rare phenomena.

**Acceptance checks before a paper result**

- For each origin, all search states add to the RQ1 file count. Every eligible comparison has exactly one primary outcome and pending equals zero.
- For each property, agree + differ = comparable and comparable + unknown = planned. No failed attempt contributes an empty agreement.
- The other-archive search includes files with local source. The subset of 223 is reconciled under the same RQ1 policy, with any stricter exclusions explicitly enumerated.
- Same source bytes, same bytecode and same profile give the same structural result. Differences triggered only by optimization have their own category.
- Run positive and negative controls for each interpreter build and verify launch isolation on the actual host. Record any unsupported version and coverage losses.
- Review a stratified sample, compare repeated runs, document any unresolved discrepancies, and retain reproducible cases. Report CPyGraph-derived results only after paired contexts and matching queries have been validated.

## 8. Validation status

Run the controls with `python3 test_rq2.py` from the kit directory. For the repository integration test, point `PYTHONPATH` to the checkout’s `pyclens/src` directory, for example `PYTHONPATH=/path/to/PycLens/pyclens/src python3 test_rq2.py`. Without the RQ1 modules the integration case is skipped.

The integration test generates a wheel and a source tarball in a temporary directory, invokes the actual RQ1 inventory, statistics, evidence and reporting modules, then exercises planning, interruption, resume, reporting and deterministic sampling. The tests use direct worker processes only for locally generated controls. They never accept corpus paths.

The included logs cover CPython 3.12 and 3.13. The development environment blocked Bubblewrap namespace creation. The production launcher remains mandatory and unvalidated on the target host. No production collection, untrusted archive, other interpreter build, reviewer decision or CPyGraph comparison was used to generate the example results. This is a tested pilot implementation and a data collection specification, with the full campaign still to run.
