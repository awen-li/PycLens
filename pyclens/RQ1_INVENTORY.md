# RQ1 inventory readiness

The full revised RQ1 is not implemented. The new `src/bytecode_exposure/inventory_scan.py` and
`scripts/rq1_inventory.py` provide a preliminary archive-inventory pilot.
Do not treat the legacy `pyclens scan` / `summarize-rq1` path as the revised
RQ1 campaign: its runner still retains results until completion and the old
reporter still uses historical exposure semantics.

The two confirmed legacy scanner defects are fixed: an empty cache directory
is not bytecode presence, and duplicate `.pyc` members retain their occurrence
count. Historical outputs have not been rewritten.

The new inventory records raw paths, ordinals, duplicate paths, `.pyc` payload
digests and headers, local source candidate multiplicity, and explicit errors.
Source presence is an archive pathname observation, not a claim that source is
readable, compilable, installed or equivalent to bytecode. Headers are preserved
without deserializing code or inferring interpreter compatibility. The scanner
does not import packages, execute package code, or extract archives to disk.

The pilot uses eight scheduling threads, each running a separate short-lived
worker process. Each worker has a 1 GiB address-space limit, 120 CPU-second
limit, 180-second wall timeout and 128 MiB output limit. Archives are limited
to 200,000 members and individual `.pyc` reads to 16 MiB. Limit hits remain
unknown/failed observations. Tar iteration streams members; ZIP central
directory memory is contained by the worker limit. Results are checkpointed
per artifact, so an interrupted pilot can resume.

## Completed pilot

On December 21, 2026, deterministic reservoir sampling (seed 20260725) selected
512 downloaded artifacts from the validated manifest. All 512 completed with
status `ok`: no worker failures, timeouts or recorded archive-read errors.
The inventory counted 29,196 members, 13,098 `.py` occurrences, and two `.pyc`
occurrences in one artifact. Both `.pyc` occurrences had local source candidates.
These are pilot observations, not census estimates or final paper results.

Evidence lives in `data/campaigns/rq1-end-2026-07-25/rq1-inventory-pilot/`:
`settings.json`, `plan.json`, `status.json` and per-artifact `results/*.json`.

Validation: 30 tests pass via `python3 -m unittest discover -s pyclens/tests`
from the repository root. Controls cover empty caches, duplicate bytecode and
source entries, tagged caches, malformed archives/headers, member CRC failures,
size limits, path traversal and tar links, alongside collection/audit tests.

## Remaining work

`scripts/run_inventory_campaign.py` now provides the census runner. It reads
the audited manifest into an indexed SQLite plan, limits in-flight tasks to
twice the worker count, and commits each result independently. Detailed JSON
evidence is zlib-compressed in `plan.result`; summary counters are published
in `status.json`. A code snapshot and hashes are saved before processing.
Resume uses committed outcomes and processes only pending records. Failed or
partial outcomes are retained; they are not automatically retried or treated
as negatives. The four incomplete `.part` files are excluded by manifest-based
planning. A completed run means every planned artifact received an outcome,
not necessarily that every archive was fully readable.

Additional tests verify a complete small campaign, identical saved evidence
on resume, timeout handling, and a 5,000-bytecode-member archive. The diagnostic
campaign selected the eight largest downloaded archives and sixteen matching
historical bytecode filenames (deterministically ranked by filename SHA-256).
All 24 completed with status `ok`, containing 218 `.pyc` occurrences across
16 artifacts. Nine occurrences lacked a local source candidate. This selected
diagnostic cohort is not a prevalence sample. Results are preserved under
`data/campaigns/rq1-end-2026-07-25/rq1-inventory-diagnostics/`.

The full inventory uses `--mode full --workers 8` and stores evidence under
`data/campaigns/rq1-end-2026-07-25/rq1-inventory/`. Keep inventory failures
independent of negative observations in subsequent reports.

Same-release pairing, wheel installation-path projection, complete source
candidate rules, interpreter/header classification and environment-specific
loading eligibility still need implementation and acceptance tests. Inventory
alone cannot answer all of the revised RQ1.

## Census and reconciliation completed

The inventory finished December 22, 2026 with 1,091,733 artifact outcomes:
1,091,442 clean and 291 partial. `scripts/report_inventory.py` reconciles the
saved results and produces artifact, occurrence, distribution, error-category
and same-release artifact-availability tables. See
`data/campaigns/rq1-end-2026-07-25/rq1-inventory-report/README.md` for the measured
counts, definitions and limitations. No original results were rewritten.
The expanded test suite has 31 passing tests. The release availability table
includes negative artifacts; source-member correspondence is still pending.
