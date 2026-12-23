#!/usr/bin/env python3
"""End-to-end isolated native checks on authored controls, never corpus code."""
import argparse
import importlib.util
import json
from pathlib import Path
import py_compile
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bytecode_exposure.source_correspondence import file_hash, run_worker
from bytecode_exposure.artifact_evidence import static_references


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-dir", type=Path, required=True)
    args = parser.parse_args()
    registry = json.loads((args.native_dir / "registry.json").read_text())
    if importlib.util.MAGIC_NUMBER.hex() not in registry:
        raise SystemExit("Run this control with a Python interpreter matching a registered native worker")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        path = root / "control.whl"
        with zipfile.ZipFile(path, "w") as archive:
            for name, source in [("pkg/__init__", "from .target import live\nlive()\n"), ("pkg/target", "def live():\n    return leaf()\ndef leaf():\n    return 1\ndef unused():\n    return 2\n")]:
                text = root / "control.py"
                text.write_text(source)
                bytecode = root / "control.pyc"
                py_compile.compile(str(text), cfile=str(bytecode), doraise=True)
                archive.writestr(name + ".pyc", bytecode.read_bytes())
            archive.writestr("pkg/source.py", "from importlib.machinery import SourcelessFileLoader\nSourcelessFileLoader('x', 'target.pyc')\n")
            archive.writestr("unsupported.pyc", b"????" + bytes(20))
            archive.writestr("invalid.pyc", importlib.util.MAGIC_NUMBER + bytes(12) + b"invalid marshal")
        _, result = run_worker((1, str(path), "wheel", file_hash(path)), args.native_dir.resolve())
        assert result["status"] == "ok", result
        analysis = result["function_reachability"]
        outcomes = {r["ordinal"]: r["status"] for r in analysis["occurrences"]}
        assert outcomes[0] == "analyzed", result
        assert outcomes[3] == "unsupported_magic", result
        assert outcomes[4] == "decode_failed", result
        target = next(r for r in analysis["occurrences"] if r["ordinal"] == 1)
        functions = {r["qualname"]: r for r in target["functions"]}
        assert functions["live"]["reachability"] == "reachable", analysis
        assert functions["leaf"]["reachability"] == "reachable", analysis
        assert functions["unused"]["reachability"] == "unresolved_no_path", analysis
        assert functions["leaf"]["predecessor"] is not None, analysis
        _, rooted = run_worker((1, str(path), "wheel", file_hash(path)), args.native_dir.resolve(), ["pkg.target:unused"])
        target = next(r for r in rooted["function_reachability"]["occurrences"] if r["ordinal"] == 1)
        assert next(r for r in target["functions"] if r["qualname"] == "unused")["reachability"] == "reachable", rooted
        _, budgeted = run_worker((1, str(path), "wheel", file_hash(path)), args.native_dir.resolve(),
                                 graph_budget_seconds=0.000001)
        assert budgeted["status"] == "ok", budgeted
        assert budgeted["members"] == result["members"], budgeted
        assert any(r["status"] == "analysis_timeout" for r in budgeted["function_reachability"]["occurrences"])
        assert static_references(budgeted) == static_references(result)
        sources = static_references(result)
        target = next(r for r in sources["occurrences"] if r["ordinal"] == 1)
        assert target["reference_status"] == "referenced_candidate", sources
        _, mismatch = run_worker((1, str(path), "wheel", "0" * 64), args.native_dir.resolve())
        assert mismatch["status"] == "worker_failed", mismatch
        variants = root / "variants.whl"
        with zipfile.ZipFile(variants, "w") as archive:
            for name in ["pkg/0001_initial.pyc", "pkg/a.pyc", "pkg/__pycache__/a.cpython-312.pyc",
                         "demo.data/scripts/entry.pyc", "vendor/python3.12/module.pyc"]:
                text = root / "variant.py"
                text.write_text("def leaf():\n    return 1\ndef live():\n    return leaf()\nlive()\n")
                bytecode = root / "variant.pyc"
                py_compile.compile(str(text), cfile=str(bytecode), doraise=True)
                archive.writestr(name, bytecode.read_bytes())
        _, variant_result = run_worker((2, str(variants), "wheel", file_hash(variants)), args.native_dir.resolve())
        variant_rows = variant_result["function_reachability"]["occurrences"]
        assert len(variant_rows) == 5, variant_result
        assert all(r["status"] == "analyzed" and r["reachable_functions"] == 2 for r in variant_rows), variant_result
        assert len({r["module"] for r in variant_rows}) == 5, variant_result
        print(json.dumps({"status": "passed", "native_outcomes": outcomes, "checks": ["isolation", "cross-module calls", "transitive function reachability", "uncalled function retained", "explicit function entry", "call witnesses", "source loader references", "unsupported version", "invalid bytecode", "checksum rejection"]}, indent=2))


if __name__ == "__main__":
    main()
