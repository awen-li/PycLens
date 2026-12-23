# Retaining the RQ1 evidence while pruning archives

Run from the repository root:

```sh
python3 pyclens/scripts/cleanup_archives.py --plan
python3 pyclens/scripts/cleanup_archives.py --verify
python3 pyclens/scripts/cleanup_archives.py --execute
```

The default campaign is `data/campaigns/rq1-end-2026-07-25`; override it with
`--campaign`, and select another completed report with `--report`. `--plan-dir`
selects the evidence destination. The default is `archive-cleanup` inside the
campaign. All three modes share a campaign lock. No directory cleanup or
unlisted-file deletion is performed.

The plan keeps every archive with observed bytecode, every same-release archive
of a bytecode-containing release, and every incomplete inspection. It also
keeps the fully inspected partners of unresolved releases. Only fully inspected
archives with no observed bytecode in an entirely resolved, bytecode-free
release are eligible. A release key uses normalized project name and exact
version. This protects additional distributions if a release has more than one
wheel. An isolated complete negative archive is eligible.

`--plan` requires a finished RQ1 inventory and a completed, clean checksum audit
bound to the same manifest. It copies the manifest, inventory, bytecode records,
source-matching results, and audit summary into `evidence/`. Original package,
version, filename, URL, size, SHA-256, inspection status, and cleanup decisions
are preserved in `archives.csv` and `plan.sqlite`. File hashes bind the copies
to the plan. Existing reports, metadata, and audit databases remain intact.

Historical manifest paths predate the repository relocation. Actual paths are
constructed from the current campaign and exact package/version/filename;
original paths remain recorded. Traversal components, symlinks, nonregular files,
and hard-linked archives are rejected. Every archive must exist and match its
recorded size at planning time. Device, inode, modification/change times, and
allocated bytes are captured. SHA-256 values come from the completed checksum
audit; cleanup does not reread a terabyte of archive payloads to recompute them.

The plan reports exact eligible counts, logical bytes, and allocated bytes in
decimal GB/TB. Allocated bytes estimate reclaimed filesystem blocks; the actual
free-space increase can differ with filesystem compression, snapshots, or
other concurrent disk activity.

`--verify` checks metadata hashes, recomputes protection decisions, and checks
all archive identities. `--execute` repeats verification before deleting anything,
rechecks each eligible file immediately before unlinking, and verifies protected
files again afterward. It records durable deletion intentions and outcomes in
`execution.sqlite`, leaving the original plan unchanged. After interruption,
rerun `--execute` with the same plan. Only missing files with a recorded deletion
intention are accepted. Unexplained missing or changed files stop the run.

`completed.json` reports the final count and removed bytes. Downloads remain
historically marked as downloaded in the original manifest; consult the cleanup
journal for current retention. Reproducing RQ1 archive inspection after cleanup
requires redownloading removed files from recorded URLs and checking their
SHA-256 values. Statistics remain reproducible from the frozen inventory.

## Completed cleanup of the current campaign

For `rq1-end-2026-07-25`, execution and final verification completed successfully:

| Category | Archives |
| --- | ---: |
| Removed from 488,483 bytecode-free wheel/sdist pairs | 976,966 |
| Removed complete negatives without a collected counterpart | 104,677 |
| Retained archives containing bytecode | 7,311 |
| Retained same-release companions | 2,222 |
| Retained incomplete inspections without observed bytecode | 286 |
| Retained complete partners of unresolved releases | 271 |

The 1,081,643 removed archives occupied 1,010,101,373,352 logical bytes and
1,012,336,054,272 allocated bytes (about 1.012 TB). All 10,090 protected archives
passed the final identity check; all removed files were reconciled to deletion
records. The five incomplete archives with observed bytecode are included in
the 7,311 retained bytecode archives.

Evidence, the immutable plan, the deletion journal, and the completion receipt
are under `data/campaigns/rq1-end-2026-07-25/archive-cleanup/`. The original
1,091,733-archive RQ1 denominator and all reported results remain unchanged.
