#!/usr/bin/env python3
"""Bounded, resumable archive inventory over the validated manifest."""
import argparse
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import csv
from datetime import datetime, timezone
import fcntl
import hashlib
import heapq
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time
import zlib


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024**2), b""):
            h.update(block)
    return h.hexdigest()


def save(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temp.replace(path)


def run_worker(worker, row, work, timeout=180):
    identifier, path, archive_digest = row
    output = work / f"{identifier}.json"
    error = work / f"{identifier}.stderr"
    started = time.monotonic()
    try:
        with output.open("w") as stdout, error.open("w") as stderr:
            process = subprocess.run([sys.executable, str(worker), "--worker", path],
                stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, timeout=timeout)
        if process.returncode:
            result = {"input": path, "status": "worker_failed", "returncode": process.returncode,
                      "stderr": error.read_bytes()[:8192].decode("utf-8", errors="replace")}
        else:
            result = json.loads(output.read_text())
            if result.get("input") != path or result.get("status") not in {"ok", "partial_or_failed"}:
                raise ValueError("Invalid worker response")
    except subprocess.TimeoutExpired:
        result = {"input": path, "status": "timeout"}
    except (OSError, ValueError) as exc:
        result = {"input": path, "status": "worker_failed", "error": f"{type(exc).__name__}:{exc}"}
    result.update(artifact_sha256=archive_digest, elapsed_seconds=time.monotonic() - started)
    output.unlink(missing_ok=True)
    error.unlink(missing_ok=True)
    return identifier, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--workers", default=8, type=int)
    parser.add_argument("--mode", choices=("diagnostics", "full"), required=True)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("workers must be positive")
    root = args.data_dir.resolve()
    manifest = root / "sources/pypi/manifest.csv"
    audit = json.loads((root / "audit/summary.json").read_text())
    if audit["state"] != "finished" or audit["artifact_issues"] or digest(manifest) != audit["manifest_sha256"]:
        raise ValueError("Current manifest must match a completed clean artifact audit")
    out = root / ("rq1-inventory-diagnostics" if args.mode == "diagnostics" else "rq1-inventory")
    out.mkdir(exist_ok=True)
    lock = (out / "run.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    code_root = Path(__file__).resolve().parents[1]
    files = [code_root / "src/bytecode_exposure/__init__.py", code_root / "src/bytecode_exposure/inventory_scan.py", code_root / "scripts/rq1_inventory.py", Path(__file__).resolve()]
    settings = {"manifest_sha256": audit["manifest_sha256"], "mode": args.mode, "workers": args.workers,
                "code_sha256": {file.name: digest(file) for file in files},
                "wall_timeout_seconds": 180, "max_inflight": 2 * args.workers,
                "scope": "archive inventory and local source candidate presence only"}
    if (out / "settings.json").exists():
        if json.loads((out / "settings.json").read_text()) != settings:
            raise ValueError("Campaign settings/code changed; preserve prior results in their own directory")
    else:
        save(out / "settings.json", settings)
    for file in files:
        dest = out / "code" / file.relative_to(code_root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            if digest(dest) != settings["code_sha256"][file.name]:
                raise ValueError("Saved worker code changed")
        else:
            shutil.copyfile(file, dest)
    worker = out / "code/scripts/rq1_inventory.py"
    work = out / "work"
    work.mkdir(exist_ok=True)
    db = sqlite3.connect(out / "inventory.sqlite")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.execute("CREATE TABLE IF NOT EXISTS plan (id INTEGER PRIMARY KEY, package TEXT, version TEXT, filename TEXT, path TEXT UNIQUE, sha256 TEXT, size INTEGER, status TEXT, result BLOB)")
    db.execute("CREATE INDEX IF NOT EXISTS state_idx ON plan(status,id)")
    db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY,value TEXT)")
    if not db.execute("SELECT 1 FROM meta WHERE key='plan_complete'").fetchone():
        selected = None
        if args.mode == "diagnostics":
            targets = code_root.parent / "data/rq2/rq2_denominator_artifacts.csv"
            with targets.open(newline="") as stream:
                known = {r.get("artifact", r.get("filename", "")) for r in csv.DictReader(stream)}
            largest = []
            positives = []
            with manifest.open(newline="") as stream:
                for index, row in enumerate(csv.DictReader(stream), 1):
                    if row["status"] != "downloaded":
                        continue
                    entry = (int(row["size"]), index)
                    heapq.heappush(largest, entry)
                    if len(largest) > 8:
                        heapq.heappop(largest)
                    if row["filename"] in known:
                        rank = int(hashlib.sha256(row["filename"].encode()).hexdigest(), 16)
                        heapq.heappush(positives, (-rank, index))
                        if len(positives) > 16:
                            heapq.heappop(positives)
            selected = {index for _, index in largest + positives}
            save(out / "selection.json", {"largest_archive_rows": [i for _, i in largest],
                 "historical_bytecode_candidate_rows": [i for _, i in positives],
                 "note": "Diagnostic selection only; not a probability sample or prevalence estimate"})
        with manifest.open(newline="") as stream:
            for index, row in enumerate(csv.DictReader(stream), 1):
                if row["status"] != "downloaded" or (selected is not None and index not in selected):
                    continue
                path = Path(row["local_path"])
                if not path.is_absolute() or not path.is_relative_to(root / "artifacts/pypi"):
                    raise ValueError("Artifact path outside dataset")
                db.execute("INSERT OR IGNORE INTO plan (id,package,version,filename,path,sha256,size) VALUES (?,?,?,?,?,?,?)",
                     (index, row["package"], row["version"], row["filename"], str(path), row["sha256"], int(row["size"])))
        db.execute("INSERT INTO meta VALUES ('plan_complete','true')")
        db.commit()
    planned = db.execute("SELECT COUNT(*) FROM plan").fetchone()[0]
    if args.mode == "full" and planned != audit["artifact_rows"]:
        raise ValueError("Plan count disagrees with validated artifact count")
    counts = Counter(dict(db.execute("SELECT status,COUNT(*) FROM plan WHERE status IS NOT NULL GROUP BY status")))
    totals = Counter()
    # Recover counters from durable results; no archive is rescanned on resume.
    def add(result):
        for key in ("py_files", "pyc_files", "source_less_pyc", "ambiguous_source_pyc"):
            totals[key] += result.get(key, 0)
        totals["artifacts_with_pyc"] += bool(result.get("pyc_files"))
    for (payload,) in db.execute("SELECT result FROM plan WHERE status IS NOT NULL"):
        add(json.loads(zlib.decompress(payload)))
    def progress(state):
        report = {"state": state, "planned": planned, "processed": sum(counts.values()),
                  "status_counts": dict(counts), "totals": dict(totals), "workers": args.workers,
                  "updated_at": datetime.now(timezone.utc).isoformat()}
        save(out / "status.json", report)
        print(json.dumps(report), flush=True)
    progress("running")
    cursor_id = 0
    try:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            pending = {}
            exhausted = False
            while pending or not exhausted:
                if shutil.disk_usage(root).free < 20 * 1024**3:
                    raise RuntimeError("Less than 20 GiB free space")
                if not exhausted and len(pending) < 2 * args.workers:
                    rows = db.execute("SELECT id,path,sha256 FROM plan WHERE status IS NULL AND id>? ORDER BY id LIMIT ?",
                                      (cursor_id, 2 * args.workers - len(pending))).fetchall()
                    for row in rows:
                        pending[pool.submit(run_worker, worker, row, work)] = row[0]
                        cursor_id = row[0]
                    if not rows:
                        exhausted = True
                if not pending:
                    break
                finished, _ = wait(pending, timeout=30, return_when=FIRST_COMPLETED)
                if not finished:
                    progress("running")
                for task in finished:
                    identifier, result = task.result()
                    del pending[task]
                    payload = zlib.compress(json.dumps(result, sort_keys=True).encode())
                    db.execute("UPDATE plan SET status=?,result=? WHERE id=?", (result["status"], payload, identifier))
                    db.commit()
                    counts[result["status"]] += 1
                    add(result)
                    if sum(counts.values()) % 100 == 0:
                        progress("running")
        progress("finished")
    except BaseException:
        progress("interrupted_or_failed")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
