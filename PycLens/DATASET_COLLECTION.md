# New RQ1 collection

RQ1 retains all eligible PyPI packages. Repository availability is an attribute,
not an inclusion requirement (user decision, December 19, 2026).

The existing defaults select the latest release, at most one wheel and one sdist
in filename order, with uploads within the preceding 365 × 5 days. This remains
a moving window in the legacy CLI. `scripts/collect_campaign.py` instead saves
a fixed lower cutoff, a fresh package list and its SHA-256, and each project's
metadata at first fetch. Resume reuses that metadata. This is a collection over
an interval, not a claim that every release was current at one instant.
Use a separate data directory from historical data.

The PyPI collector now checks repository links declared in `project_urls`,
`home_page`, and `download_url`. Supported hosts are github.com and gitlab.com;
self-hosted GitLab is not yet supported. GitLab subgroup paths and `/-/`
subpages are supported. Repository identity is checked through anonymous host API
requests with explicit public visibility. A successful check establishes a
public project at that time, not clone completeness, ownership authenticity,
or a match between its source and the published package version.

Beside the manifest, `repository_checks/<sha256-of-package-name>.json` stores
the latest observation, package/version, timestamp, declared links, candidate
URLs, canonical repository identity, and per-candidate outcomes. The matching
`.jsonl` preserves successive observations. The artifact CSV schema is unchanged.

Outcomes are `verified_public`, `no_supported_link`, `not_verified`, or
`unresolved`. HTTP 404/410 is recorded as unavailable, without assuming whether
the project is private or deleted. Rate limits, authorization errors and network
failures remain unresolved. All outcomes still allow artifact collection.
Resume revisits packages with missing or unresolved repository evidence and
reuses locally verified artifact files. Anonymous API limits mean a large run
can leave many unresolved observations; scheduled retries and scalable host
rate-limit handling remain future work; unresolved repository observations do
not block the artifact campaign.

No corpus code is imported or executed by repository verification.

API contracts: https://docs.github.com/en/rest/repos/repos and
https://docs.gitlab.com/api/projects/.

Validation: `python3 -m unittest discover -s PycLens/tests -p test_repository_metadata.py`
from the repository root. Tests mock network access.

The user-authorized eight-worker collection launched December 19, 2026 (local
time) under `pyclens-rq1-20261219.service`. Its directory is
`data/campaigns/rq1-2026-12-19`; inspect `campaign.json`, `status.json`, and
`collection.log` for the frozen settings and current progress. The runner only
collects artifacts and repository metadata; it does not run the scan or RQ1
analysis. It stops between batches when free disk space falls below 20 GiB.

The first campaign was stopped when the user specified July 25, 2026 as the
historical end date. Its files are preserved. The replacement uses
`data/campaigns/rq1-end-2026-07-25` and `--end-date 2026-07-25 --workers 8`.
The interval is [2021-07-27 00:00 UTC, 2026-07-26 00:00 UTC), retaining the legacy
1,825-day policy. Files uploaded after the end are excluded before choosing the
highest PEP 440 stable release; prereleases are a fallback only when no stable
release is available. The campaign script uses `packaging` for version ordering.
This reconstructs a historical window using currently available records, not
the original snapshot: deleted projects/files, historical yanking changes and
historical latest-version pointers cannot be recovered. Repository links and
accessibility are observations made now, not on July 25. The current index may
also include newer projects, which produce no eligible historical artifacts.
