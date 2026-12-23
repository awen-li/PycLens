import csv
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from run_inventory_campaign import run_worker


class CampaignTests(unittest.TestCase):
    def test_full_manifest_plan_and_resume(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "audit").mkdir()
            artifacts = root / "artifacts/pypi/demo/1"
            artifacts.mkdir(parents=True)
            rows = []
            for index in range(5):
                path = artifacts / f"demo{index}.whl"
                with zipfile.ZipFile(path, "w") as archive:
                    archive.writestr("a.pyc", b"aa\r\n")
                rows.append(dict(package="demo", version="1", filename=path.name, local_path=str(path),
                                 sha256=hashlib.sha256(path.read_bytes()).hexdigest(), size=path.stat().st_size, status="downloaded"))
            (artifacts / "ignored.whl.part").write_bytes(b"partial")
            manifest = root / "sources/pypi/manifest.csv"
            manifest.parent.mkdir(parents=True)
            with manifest.open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            (root / "audit/summary.json").write_text(json.dumps(dict(state="finished", artifact_issues=0,
                artifact_rows=5, manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest())))
            runner = Path(__file__).resolve().parents[1] / "scripts/run_inventory_campaign.py"
            command = [sys.executable, str(runner), "--data-dir", str(root), "--workers", "2", "--mode", "full"]
            subprocess.run(command, check=True, capture_output=True, timeout=30,
                           env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
            db = sqlite3.connect(root / "rq1-inventory/inventory.sqlite")
            before = db.execute("SELECT id,result FROM plan ORDER BY id").fetchall()
            self.assertEqual(len(before), 5)
            subprocess.run(command, check=True, capture_output=True, timeout=30,
                           env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
            self.assertEqual(before, db.execute("SELECT id,result FROM plan ORDER BY id").fetchall())
            report = json.loads((root / "rq1-inventory/status.json").read_text())
            self.assertEqual(report["processed"], 5)
            self.assertEqual(report["totals"]["pyc_files"], 5)
            self.assertEqual(report["status_counts"], {"ok": 5})
            db.close()

    def test_many_bytecode_members_in_bounded_worker(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "many.whl"
            with zipfile.ZipFile(path, "w") as archive:
                for index in range(5000):
                    archive.writestr(f"pkg/m{index}.pyc", b"aa\r\n")
            worker = Path(__file__).resolve().parents[1] / "scripts/rq1_inventory.py"
            _, result = run_worker(worker, (1, str(path), "fixture"), root, timeout=30)
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["pyc_files"], 5000)
            self.assertEqual(result["source_less_pyc"], 5000)

    def test_worker_timeout_is_a_saved_outcome(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            worker = root / "slow.py"
            worker.write_text("import time\ntime.sleep(10)\n")
            _, result = run_worker(worker, (1, "fixture", "fixture"), root, timeout=0.05)
            self.assertEqual(result["status"], "timeout")
            self.assertFalse((root / "1.json").exists())


if __name__ == "__main__":
    unittest.main()
