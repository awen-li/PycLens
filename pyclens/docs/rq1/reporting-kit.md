# PycLens RQ1 reporting companion

Target schema is the PycLens report at 0b602f7. Python 3.10+ standard library only. The supplied reporting component is integrated as `pyclens/src/bytecode_exposure/distribution_dimensions.py`.
The public `rq1-statistics` workflow builds these dimensions before publishing a new report.
The existing v6 evidence is consumed read-only; its derived tables live in the sibling
`rq1-statistics-v6-dimensions` directory. Original kit provenance is in `import-provenance.json`.

## Use

Run the synthetic controls from the repository root with `python3 -m unittest discover -s pyclens/tests -p test_rq1_dimensions.py`. For a reconciled inventory use the following Python call with `pyclens/src` on the Python module path. Supply a new output directory with an existing parent.

```python
from bytecode_exposure.distribution_dimensions import build
build("/path/to/reconciled-inventory", "exposure-inventory")
```

The inventory requires summary.json, tables.sqlite and pyc_occurrences.csv. After independently confirming completion and version of the corrected all-occurrence report, enable the optional graph tables. The module cannot infer the campaign version from the generic report schema. It does not monitor progress or launch any external program.

```python
from bytecode_exposure.distribution_dimensions import build
build("/path/to/completed-all-occurrence-report", "exposure-v5", corrected_graphs=True)
```

This mode additionally requires bytecode_analysis.csv and artifact_coverage.jsonl. It traverses saved graph edges, checks identities and verifies the original per-occurrence callable and reachable totals against the enriched rows. It does not solve PTA again. It reads one coverage line at a time and holds the occurrence index in memory. Peak memory depends on the largest single exported artifact graph and has not been measured on the real campaign.

The integrated `run_statistics` calls `build` after completing the report files and before atomic publication, enabling graph tables when a native registry is present. The existing single public CLI is preserved. Existing v6 evidence was read without modification to produce the sibling dimensions report. See [integration status](integration-status.md) for measured outputs and remaining analyses.

## Outputs

- inventory.csv gives counts, prevalence bounds, affected projects and artifact-level exposure to missing source. Percentages range from 0 to 100. Blank denominators produce blank percentages.
- release_pairs.csv includes negative, unavailable and unresolved archive kinds. Any observed positive takes precedence within the kind. Otherwise an incomplete outcome is unresolved. For the absent endpoint a yes means at least one confirmed local miss.
- artifact_profiles.csv partitions positive artifacts by local source composition. All partial or ambiguous cases are grouped under incomplete.
- concentration.csv uses nearest-rank percentiles and the ceiling of one percent of positive units. For a stratum smaller than ten units, top ten includes all units.
- payloads.csv partitions hashed payloads by reuse scope and observed local states. provenance.json includes the number of unhashed occurrences.
- dimensions.csv contains multiple separate cross-tabulations. Filter one dimension before computing any totals. Counts of projects, artifacts and hashes can overlap between rows. In graph mode, filter overall / absent for the principal cross-module result. Divide artifacts_from_present_init by artifacts_in_mixed_graph in that row. For a callable-level comparison, use from_present_initializers / callable_objects with its declared scope. The witness sets overlap across root groups. For the exact reference-and-route intersection filter evidence_overlap. For companion yield, filter companion and local=absent, and use only candidate, ambiguous and no_candidate_under_policy with complete=True for the conditional denominator.
- gap_artifacts.csv in graph mode gives per-artifact counts of misses and complete companion searches. Count rows with unique_in_complete_search > 0 and those with unique_in_complete_search = absent. Restrict to complete artifacts for claims that the entire gap is covered.

Use the original coverage report for detailed witnesses. Raw magic values come from saved per-occurrence records. Unassigned values need the registry or original headers for finer attribution. External downloads, paper figures, independent case review, variant deduplication and manual classification of packaging causes are outside this reporting module. The synthetic controls exercise joins, graph origins, null edges, cycles, repeated payloads, incomplete archives, stale evidence, quantiles and publication refusal. They do not verify real campaign results.
