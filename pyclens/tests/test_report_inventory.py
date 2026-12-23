import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bytecode_exposure.distribution_statistics import generate_statistics


class InventoryReportTests(unittest.TestCase):
    def test_partial_negative_stays_unknown_and_pairing_includes_negatives(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run = root / "rq1-inventory"
            run.mkdir()
            (run / "settings.json").write_text(json.dumps({"manifest_sha256": "fixture"}))
            (run / "status.json").write_text(json.dumps({"state": "finished", "planned": 3, "processed": 3,
                "status_counts": {"ok": 2, "partial_or_failed": 1},
                "totals": {"py_files": 0, "pyc_files": 1, "artifacts_with_pyc": 1, "source_less_pyc": 1}}))
            db = sqlite3.connect(run / "inventory.sqlite")
            db.execute("CREATE TABLE plan(id INTEGER,package TEXT,version TEXT,filename TEXT,status TEXT,result BLOB)")
            occurrence = {"ordinal": 0, "raw_path": "a.pyc", "path": "a.pyc", "size": 4, "sha256": "payload",
                          "read_status": "ok", "header_status": "uninterpreted", "local_source_status": "absent", "local_source_candidates": {}}
            records = [
                (1, "Demo_pkg", "1", "demo.whl", {"status": "ok", "pyc_files": 1, "source_less_pyc": 1, "pyc_occurrences": [occurrence]}),
                (2, "demo-pkg", "1", "demo.tar.gz", {"status": "ok"}),
                (3, "unknown", "1", "unknown.whl", {"status": "partial_or_failed", "errors": [{"error": "unsafe_path"}]})]
            for index, name, version, filename, result in records:
                db.execute("INSERT INTO plan VALUES (?,?,?,?,?,?)", (index, name, version, filename, result["status"], zlib.compress(json.dumps(result).encode())))
            db.commit()
            db.close()
            script = Path(__file__).resolve().parents[1] / "scripts/report_inventory.py"
            generate_statistics(root)
            report = json.loads((root / "rq1-statistics/summary.json").read_text())
            self.assertEqual(report["counts"]["complete_negative_artifacts"], 1)
            self.assertEqual(report["counts"]["unresolved_without_observed_pyc"], 1)
            self.assertEqual(report["release_cohorts"]["wheel_and_sdist"], 1)
            self.assertAlmostEqual(report["observed_pyc_artifact_fraction"], 1/3)
            self.assertAlmostEqual(report["conservative_pyc_artifact_upper_fraction"], 2/3)
            cli = Path(__file__).resolve().parents[1] / "src/cli.py"
            primary = root / "primary"
            generate_statistics(root, primary)
            self.assertTrue((primary / "release_pair_inventory.csv").exists())
            self.assertTrue((primary / "local_source_visibility.csv").exists())
            self.assertTrue(json.loads((primary / "summary.json").read_text())["release_pairs_required"])

    def empty_inventory(self, root, planned=0):
        run = root / "rq1-inventory"
        run.mkdir()
        (run / "settings.json").write_text(json.dumps({"manifest_sha256": "fixture"}))
        (run / "status.json").write_text(json.dumps({"state": "finished", "planned": planned, "processed": planned,
            "status_counts": {}, "totals": {"py_files": 0, "pyc_files": 0, "artifacts_with_pyc": 0, "source_less_pyc": 0}}))
        db = sqlite3.connect(run / "inventory.sqlite")
        db.execute("CREATE TABLE plan(id INTEGER,package TEXT,version TEXT,filename TEXT,status TEXT,result BLOB)")
        db.commit()
        db.close()

    def test_empty_denominators_are_not_zero_rates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.empty_inventory(root)
            result = generate_statistics(root)
            self.assertIsNone(result["observed_pyc_artifact_fraction"])
            self.assertIsNone(result["conservative_pyc_artifact_upper_fraction"])

    def test_mismatched_counts_do_not_publish_a_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.empty_inventory(root, planned=1)
            with self.assertRaisesRegex(ValueError, "Artifact totals"):
                generate_statistics(root)
            self.assertFalse((root / "rq1-statistics").exists())
            self.assertFalse(list(root.glob(".rq1-statistics-*")))

    def test_existing_report_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.empty_inventory(root)
            generate_statistics(root)
            original = (root / "rq1-statistics/summary.json").read_bytes()
            with self.assertRaisesRegex(ValueError, "already exists"):
                generate_statistics(root)
            self.assertEqual(original, (root / "rq1-statistics/summary.json").read_bytes())


if __name__ == "__main__":
    unittest.main()
