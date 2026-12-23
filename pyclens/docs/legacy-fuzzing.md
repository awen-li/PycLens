# Historical fuzzing and crash reproduction

These instructions describe the earlier study, whose RQ3/RQ4 numbering differs
from the current study. They are retained only for replay of historical evidence.
Honggfuzz is no longer vendored, built by `buildtool.sh`, or added by `setenv.sh`.
Historical fuzzing requires a separately installed honggfuzz toolchain.
The last repository revision containing the vendored copy is `af587ecc`.

Run the RQ3 CPython fuzzing campaign:

```bash
pyclens prepare-analysis-env
```

```bash
pyclens --fuzzing 3.10 --workers 6 --duration 3600
```

The explicit command is equivalent:

```bash
pyclens fuzz-cpython 3.10 --workers 6 --duration 3600
```

Run a short smoke test for one CPython version:

```bash
pyclens smoke-rq3 3.10
```

After fuzzing, reproduce and deduplicate crash findings for RQ3:

```bash
pyclens analyze-crashes
```

This reruns saved crash inputs under the matching version-specific CPython
harness and writes:

```text
data/rq3/crash_findings.csv
data/rq3/unique_bugs.csv
data/rq3/crash_summary.csv
data/rq3/unique_bug_report.md
data/rq3/<cpython-version>/unique_bugs.csv
data/rq3/<cpython-version>/unique_bug_report.md
data/rq3/<cpython-version>/unique_bug_pyc/
```

`unique_bug_pyc/` contains one representative `.pyc` input for each unique
stack-signature bug and is the compact artifact corpus for RQ3. Use
`--include-timeouts` if timeout files should be grouped together with crash
findings.

Without a version argument, RQ3 fuzzes all CPython versions involved in the
study. RQ3 expects the required base interpreters to have been prepared by
`prepare-analysis-env`; it does not install CPython environments itself. For
each version, PycLens downloads or reuses the matching CPython
source release, builds an instrumented interpreter with honggfuzz's compiler
wrapper, extracts source seeds from CPython's unittest suite, compiles those
seeds into version-matched `.pyc` files with the instrumented interpreter, and
then runs honggfuzz against a CPython bytecode execution harness. Reruns reuse
per-version directories such as `data/rq3/cpython-3.10/instrumented/` and
`data/rq3/cpython-3.10/seeds/`. If source preparation or instrumentation fails,
the full RQ3 command reports the failure rather than silently downgrading the
campaign.

Before running RQ3 from the repository, load the honggfuzz environment:

```bash
export PYCLENS_HONGGFUZZ_HOME=/path/to/external/honggfuzz
export PATH="$PYCLENS_HONGGFUZZ_HOME:$PYCLENS_HONGGFUZZ_HOME/hfuzz_cc:$PATH"
```

`fuzz-cpython` uses the honggfuzz tree selected by `PYCLENS_HONGGFUZZ_HOME`.
Full RQ3 fuzzing also requires `hfuzz-clang` or `hfuzz-gcc` in that tree.
`smoke-rq3` is intentionally uninstrumented and only checks the end-to-end
workflow.

RQ3 outputs are written under:

```text
data/rq3/bytecode_seeds.csv
data/rq3/fuzz_runs.csv
data/rq3/rq3_summary.csv
data/rq3/cpython-3.10/source/
data/rq3/cpython-3.10/unittest_seeds/raw/
data/rq3/cpython-3.10/seeds/
data/rq3/cpython-3.10/bytecode_seeds.csv
data/rq3/cpython-3.10/fuzz_runs.csv
data/rq3/cpython-3.10/rq3_summary.csv
data/rq3/cpython-3.10/instrumented/
data/rq3/cpython-3.10/fuzz/
data/rq3/cpython-3.10/fuzz/HONGGFUZZ.REPORT.TXT
data/rq3/cpython-3.10/fuzz/honggfuzz.log
data/rq3/cpython-3.10/fuzz/coverage_stats.csv
data/rq3/cpython-3.10/fuzz/crashes/
data/rq3/cpython-3.10/fuzz/timeouts/
```

Run the RQ4 source-reproduction analysis after RQ3:

```bash
pyclens --reproduce-source 3.10
```

RQ4 checks whether bytecode findings discovered in RQ3 can be reproduced
through ordinary source using the selected decompilation tools. The result is
tool-bounded: if no source candidate reproduces a finding, PycLens reports it
as `not_reproduced_by_selected_tools`, not as proof that no source-level
reproduction exists.

RQ4 outputs are written under:

```text
data/rq4/source_reproduction.csv
data/rq4/rq4_summary.csv
data/rq4/source_candidates/<cpython-tag>/
```
