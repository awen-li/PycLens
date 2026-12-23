#!/usr/bin/env python3
"""Checkpointed RQ1 inventory pilot using eight isolated worker processes."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime, timezone
import fcntl
import hashlib
import json
from pathlib import Path
import random
import resource
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bytecode_exposure.inventory_scan import inventory


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, sort_keys=True) + "\n")
    temp.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--limit", type=int, default=512)
    args = parser.parse_args()
    if args.worker:
        resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
        resource.setrlimit(resource.RLIMIT_CPU, (120, 120))
        resource.setrlimit(resource.RLIMIT_FSIZE, (128 * 1024**2, 128 * 1024**2))
        print(json.dumps(inventory(args.worker)))
        return
    if not args.data_dir or args.workers < 1 or args.limit < 1:
        parser.error("data directory, positive worker count and pilot size required")
    root = args.data_dir.resolve()
    summary = json.loads((root / "audit/summary.json").read_text())
    if summary["state"] != "finished" or summary["artifact_issues"] or not summary["manifest_unchanged"]:
        raise ValueError("A clean completed artifact audit is required")
    digest = hashlib.sha256()
    with (root / "sources/pypi/manifest.csv").open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024**2), b""):
            digest.update(block)
    if digest.hexdigest() != summary["manifest_sha256"]:
        raise ValueError("Manifest changed after validation")
    out = root / "rq1-inventory-pilot"
    out.mkdir(exist_ok=True)
    lock = (out / "run.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    source_hash = hashlib.sha256((Path(__file__).resolve().parents[1] / "src/bytecode_exposure/inventory_scan.py").read_bytes()).hexdigest()
    settings = {"manifest_sha256": summary["manifest_sha256"], "scanner_sha256": source_hash,
                "limit": args.limit, "workers": args.workers, "seed": 20260725,
                "wall_timeout_seconds": 180, "memory_bytes_per_worker": 1024**3}
    if (out / "settings.json").exists():
        if json.loads((out / "settings.json").read_text()) != settings:
            raise ValueError("Pilot settings changed; preserve previous pilot and choose a new directory")
    else:
        save(out / "settings.json", settings)
    plan_path = out / "plan.json"
    if plan_path.exists():
        plan = json.loads(plan_path.read_text())
    else:
        rng = random.Random(settings["seed"])
        plan = []
        seen = 0
        with (root / "sources/pypi/manifest.csv").open(newline="") as stream:
            for row in csv.DictReader(stream):
                if row["status"] != "downloaded":
                    continue
                seen += 1
                if len(plan) < args.limit:
                    plan.append(row)
                else:
                    index = rng.randrange(seen)
                    if index < args.limit:
                        plan[index] = row
        save(plan_path, plan)
    results = out / "results"
    results.mkdir(exist_ok=True)
    def run(row):
        key = hashlib.sha256(row["local_path"].encode()).hexdigest()
        dest = results / (key + ".json")
        if dest.exists():
            return json.loads(dest.read_text())
        temp = results / (key + ".worker")
        try:
            with temp.open("w") as stream:
                process = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--worker", row["local_path"]],
                    stdout=stream, stderr=subprocess.DEVNULL, timeout=180)
            if process.returncode:
                result = {"input": row["local_path"], "status": "worker_failed", "returncode": process.returncode}
            else:
                result = json.loads(temp.read_text())
        except subprocess.TimeoutExpired:
            result = {"input": row["local_path"], "status": "timeout"}
        except (OSError, ValueError) as exc:
            result = {"input": row["local_path"], "status": "worker_failed", "error": str(exc)}
        result["artifact_sha256"] = row["sha256"]
        save(dest, result)
        temp.unlink(missing_ok=True)
        return result
    counts = Counter()
    totals = Counter()
    def progress(state):
        report = {"state": state, "planned": len(plan), "processed": sum(counts.values()),
                  "status_counts": dict(counts), "totals": dict(totals), "workers": args.workers,
                  "updated_at": datetime.now(timezone.utc).isoformat()}
        save(out / "status.json", report)
        if state == "finished" or report["processed"] % 32 == 0:
            print(json.dumps(report), flush=True)
    progress("running")
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        pending = [executor.submit(run, row) for row in plan]
        for task in as_completed(pending):
            result = task.result()
            counts[result["status"]] += 1
            for key in ("files_total", "py_files", "pyc_files", "source_less_pyc", "ambiguous_source_pyc"):
                totals[key] += result.get(key, 0)
            totals["artifacts_with_pyc"] += bool(result.get("pyc_files"))
            progress("running")
    progress("finished")


if __name__ == "__main__":
    main()
