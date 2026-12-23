import csv
import contextlib
import io
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bytecode_exposure.inventory_scan import inventory
from bytecode_exposure.distribution_statistics import generate_statistics
from bytecode_exposure.artifact_evidence import inspect_archive
from bytecode_exposure.source_correspondence import enrich, run_worker, sandbox_command


class EnrichmentTests(unittest.TestCase):
    def test_function_rows_and_counts_are_published(self):
        from bytecode_exposure.distribution_statistics import run_statistics
        def worker(row, native_dir=None, entries=(), graph_budget_seconds=1800):
            identifier, result = self.trusted_worker(row)
            if identifier == 1:
                result["function_reachability"] = {"engine": "fixture", "graphs": [], "occurrences": [{
                    "ordinal": 0, "magic": "fixture", "status": "analyzed", "reachability": "reachable_functions_observed",
                    "reachable_functions": 1, "functions": [{"code_ordinal": 1, "module": "pkg.m", "qualname": "f",
                                                             "reachability": "reachable", "predecessor": {"caller": 1, "target": 2}}]}]}
            return identifier, result
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.fixture(root)
            out = root / "complete"
            with patch("bytecode_exposure.source_correspondence.run_worker", worker):
                result = run_statistics(root, out)
            self.assertEqual(result["static_analysis"]["counts"]["reachable_functions"], 1)
            with (out / "function_reachability.csv").open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["graph_magic"], "fixture")
            self.assertEqual(rows[0]["qualname"], "f")
            with (out / "bytecode_analysis.csv").open() as stream:
                self.assertEqual(next(csv.DictReader(stream))["reachability"], "reachable_functions_observed")

    def test_public_statistics_runs_internal_analysis(self):
        from cli import main
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.fixture(root)
            out = root / "complete-statistics"
            with patch("bytecode_exposure.source_correspondence.run_worker", self.trusted_worker), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["rq1-statistics", "--data-dir", str(root), "--out-dir", str(out)]), 0)
            report = json.loads((out / "summary.json").read_text())
            self.assertEqual(report["counts"]["artifacts"], 3)
            self.assertEqual(report["static_analysis"]["counts"]["cross_candidate"], 1)
            self.assertTrue((out / "bytecode_analysis.csv").exists())
            self.assertTrue((out / "artifact_coverage.jsonl").exists())
            self.assertTrue((out / "dimensions/inventory.csv").exists())
            help_text = io.StringIO()
            with contextlib.redirect_stdout(help_text), self.assertRaises(SystemExit):
                main(["--help"])
            self.assertNotIn("rq1-enrich", help_text.getvalue())

    def fixture(self, root):
        run = root / "rq1-inventory"
        run.mkdir()
        (run / "settings.json").write_text('{"manifest_sha256":"fixture"}')
        totals = {"py_files": 0, "pyc_files": 0, "artifacts_with_pyc": 0, "source_less_pyc": 0}
        with sqlite3.connect(run / "inventory.sqlite") as db:
            db.execute("CREATE TABLE plan(id INTEGER,package TEXT,version TEXT,filename TEXT,path TEXT,sha256 TEXT,status TEXT,result BLOB)")
            for identifier, filename, members in [(1, "demo.whl", [("pkg/m.pyc", b"fake")]), (2, "demo.zip", [("demo-1/src/pkg/m.py", b"pass")]), (3, "negative.whl", [("negative.py", b"pass")])]:
                path = root / filename
                with zipfile.ZipFile(path, "w") as archive:
                    for name, body in members:
                        archive.writestr(name, body)
                result = inventory(path)
                db.execute("INSERT INTO plan VALUES(?,?,?,?,?,?,?,?)", (identifier, "demo" if identifier < 3 else "negative", "1", filename, str(path), hashlib.sha256(path.read_bytes()).hexdigest(), result["status"], zlib.compress(json.dumps(result).encode())))
                for key in totals:
                    totals[key] += bool(result["pyc_files"]) if key == "artifacts_with_pyc" else result[key]
        (run / "status.json").write_text(json.dumps({"state": "finished", "planned": 3, "processed": 3, "status_counts": {"ok": 3}, "totals": totals}))
        generate_statistics(root)

    @staticmethod
    def trusted_worker(row, native_dir=None, entries=(), graph_budget_seconds=1800):
        identifier, path, kind, digest = row
        return identifier, inspect_archive(path, kind, digest)

    def test_full_report_resume_negative_releases_and_input_drift(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.fixture(root)
            out = root / "enriched"
            with patch("bytecode_exposure.source_correspondence.run_worker", self.trusted_worker):
                result = enrich(root, root / "rq1-statistics", out, workers=2)
            self.assertEqual(result["counts"]["cross_candidate"], 1)
            self.assertEqual(result["population_artifacts"], 3)
            with (out / "report/occurrences.csv").open() as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row["local_source_status"], "absent")
            self.assertEqual(json.loads(row["candidates_json"])[0]["artifact_id"], 2)
            with patch("bytecode_exposure.source_correspondence.run_worker", side_effect=AssertionError("resume must reuse evidence")):
                self.assertEqual(enrich(root, root / "rq1-statistics", out, workers=2), result)
            self.assertEqual(json.loads((out / "status.json").read_text())["state"], "finished")
            with self.assertRaisesRegex(ValueError, "settings changed"):
                enrich(root, root / "rq1-statistics", out, workers=3)
            self.assertIn("negative", (out / "report/release_pair_inventory.csv").read_text())

    def test_isolation_failure_stops_before_corpus(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.fixture(root)
            with patch("bytecode_exposure.source_correspondence.run_worker", return_value=(0, {"status": "worker_failed", "errors": ["isolation unavailable"]})) as worker:
                with self.assertRaisesRegex(RuntimeError, "preflight failed"):
                    enrich(root, root / "rq1-statistics", root / "out")
                self.assertEqual(worker.call_count, 1)
            self.assertFalse((root / "out/report").exists())

    def test_sandbox_mounts_only_explicit_inputs(self):
        command = sandbox_command(Path("/worker.py"), Path("/sample.whl"), "wheel", "hash")
        self.assertIn("--unshare-all", command)
        self.assertIn("--clearenv", command)
        self.assertNotIn("--bind", command)
        self.assertNotIn("/home", command)
        with patch("bytecode_exposure.source_correspondence.subprocess.run", side_effect=OSError("missing bwrap")):
            _, result = run_worker((1, "/sample.whl", "wheel", "hash"))
        self.assertEqual(result["status"], "worker_failed")


if __name__ == "__main__":
    unittest.main()
