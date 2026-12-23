# PycLens Study Tool

This directory contains `PycLens`, a Python package for quickly testing
whether Python package artifacts contain bytecode. The package lives under
`pyclens/`.

## Components

1. `run`: run input preparation, collection, and scanning in sequence.
2. `prepare-inputs`: generate reproducible real-dataset input lists under
   `data/inputs/`.
3. `collect`: collect all configured real dataset sources from `data/inputs/`.
4. `collect-pypi`: ordinary PyPI release metadata and distribution artifacts.
5. `collect-suspicious-pypi`: suspicious or malicious PyPI package lists.
6. `collect-github-release`: downloadable GitHub release assets.
7. `scan`: bytecode evidence component. Scans local package artifacts and writes
   a CSV report.

## Example Workflow

Install the tool in editable mode:

```bash
python3 -m pip install -e pyclens
```

Create a package list:

```bash
printf "requests\nnumpy\n" > /tmp/packages.txt
```

Run the full default pipeline:

```bash
pyclens
```

By default, the PyPI input list contains all package names from the PyPI simple
index, and collection downloads only artifacts uploaded within the latest 5
years. For a smaller smoke test:

```bash
pyclens run --pypi-size 1000
```

To change the recency window:

```bash
pyclens run --max-age-years 3
pyclens run --max-age-years 0   # disable the age filter
```

You can also run phases manually:

```bash
pyclens prepare-inputs
pyclens collect
pyclens scan
```

By default, PyPI data is saved under:

```text
data/artifacts/pypi/
data/sources/pypi/manifest.csv
```

All collectors publish scanner-facing artifacts under:

```text
data/artifacts/<source>/
data/sources/<source>/manifest.csv
```

Collect a study package list:

```bash
pyclens collect --package-file /tmp/packages.txt
```

Collect other study sources:

```bash
pyclens collect-suspicious-pypi --package-file data/suspicious_packages.txt
pyclens collect-github-release --repo owner/project
```

Scan collected artifacts:

```bash
pyclens scan
```

By default, scan results are saved under:

```text
data/scan/bytecode_scan.csv
```

The scanner is package-oriented: pass an extracted package directory, a wheel,
or a source distribution archive. With no input path, it scans the unified
collector output under `data/artifacts/`.


Key columns in `bytecode_scan.csv`:

- `pyc_files`: number of `.pyc` files found.
- `pycache_dirs`: number of `__pycache__` directories found.
- `source_less_pyc`: `.pyc` files without obvious matching `.py` source.
- `has_bytecode`: whether the artifact contains bytecode evidence.
- `has_dynamic_loading`: whether static source patterns suggest dynamic loading
  of bytecode or code objects.

## Repository layout

- `pyclens/`: implementation, scripts, tests, and native CPyGraph integration.
- `CPyGraph/`: pinned analysis-engine submodule.
- `data/`: study inputs, downloaded artifacts, and results. Large campaigns stay local.

Run study commands from this repository root so the default `data/` resolves here.

## RQ1 graph budget

`pyclens rq1-statistics` defaults to a 1,800-second (30-minute) graph-analysis
wall-time budget per artifact. Use `--graph-budget-seconds` to change it, or
`--graph-budget-seconds 0` for an uncapped run. All Python-version groups in an
artifact share the budget; archive inventory and source matching are outside it.
Completed groups remain available if a later group times out. Timed-out groups
are recorded as `analysis_timeout`, never malformed bytecode or unreachable code.
The native process is killed and reaped; incomplete graph output is discarded.
Budget changes require a new output directory to preserve experiment provenance.

## Current study dependencies

Honggfuzz is not required by the current four-RQ study. `buildtool.sh` installs
PycLens, and `setenv.sh` configures its analysis environment without a fuzzing
toolchain. Historical fuzzing/replay commands are labeled `Legacy`; their
[replay instructions](pyclens/docs/legacy-fuzzing.md) use an external toolchain.
