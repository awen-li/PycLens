#!/usr/bin/env python3
"""Read-only corpus validation with resumable SQLite audit evidence."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import fcntl
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def save(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


@lru_cache(maxsize=256)
def metadata(root, package):
    key = hashlib.sha256(package.encode()).hexdigest()
    return json.loads((root / "metadata" / key[:2] / (key + ".json")).read_text())["payload"]


def check_artifact(root, row):
    issues = []
    actual_size = None
    actual_digest = ""
    path = Path(row["local_path"])
    expected_path = root / "artifacts" / "pypi" / row["package"] / row["version"] / row["filename"]
    try:
        if path != expected_path or not path.resolve().is_relative_to(root / "artifacts" / "pypi"):
            return ["unsafe_or_unexpected_path"], actual_size, actual_digest
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode):
            return ["not_regular_file"], actual_size, actual_digest
        actual_size = before.st_size
        if actual_size != int(row["size"]):
            issues.append("manifest_size_mismatch")
        actual_digest = sha256(path)
        after = path.stat()
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
            issues.append("file_changed_during_validation")
        if actual_digest != row["sha256"]:
            issues.append("manifest_sha256_mismatch")
    except FileNotFoundError:
        issues.append("missing_file")
    except (OSError, ValueError) as exc:
        issues.append("file_error:" + str(exc))
    try:
        project = metadata(root, row["package"])
        matches = [item for item in project.get("releases", {}).get(row["version"], [])
                   if item.get("filename") == row["filename"]]
        if len(matches) != 1:
            issues.append("metadata_artifact_not_unique")
        else:
            item = matches[0]
            if item.get("digests", {}).get("sha256") != row["sha256"]:
                issues.append("metadata_sha256_mismatch")
            if item.get("size") != int(row["size"]):
                issues.append("metadata_size_mismatch")
            if item.get("url") != row["url"]:
                issues.append("metadata_url_mismatch")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        issues.append("metadata_error:" + str(exc))
    return issues, actual_size, actual_digest


def failure_category(row):
    error = row["error"]
    if "HTTP Error 404:" in error or "HTTP Error 410:" in error:
        return "resource_unavailable"
    if "timed out" in error.lower() or "timeout" in error.lower():
        return "timeout"
    return "other_unresolved_failure"


def export_query(db, path, query):
    cursor = db.execute(query)
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow([column[0] for column in cursor.description])
        count = 0
        for row in cursor:
            writer.writerow(row)
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("workers must be positive")
    root = args.data_dir.resolve()
    audit = root / "audit"
    audit.mkdir(exist_ok=True)
    lock = (audit / "audit.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    manifest = root / "sources/pypi/manifest.csv"
    fingerprint = sha256(manifest)
    db = sqlite3.connect(audit / "validation.sqlite")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT)")
    old = db.execute("SELECT value FROM config WHERE key='manifest_sha256'").fetchone()
    if old and old[0] != fingerprint:
        raise ValueError("Manifest changed since audit started; preserve this audit and use a new audit directory")
    db.execute("INSERT OR IGNORE INTO config VALUES ('manifest_sha256', ?)", (fingerprint,))
    db.execute("CREATE TABLE IF NOT EXISTS records (row_id INTEGER PRIMARY KEY, package TEXT, version TEXT, filename TEXT, path TEXT, status TEXT, digest TEXT, size INTEGER, error TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS checks (row_id INTEGER PRIMARY KEY, issues TEXT, actual_size INTEGER, actual_sha256 TEXT)")
    counts = Counter()
    with manifest.open(newline="") as stream:
        for index, row in enumerate(csv.DictReader(stream), 1):
            counts[row["status"]] += 1
            db.execute("INSERT OR IGNORE INTO records VALUES (?,?,?,?,?,?,?,?,?)",
                       (index, row["package"], row["version"], row["filename"], row["local_path"], row["status"], row["sha256"], int(row["size"] or 0), row["error"]))
    db.execute("CREATE INDEX IF NOT EXISTS path_idx ON records(path)")
    db.execute("CREATE INDEX IF NOT EXISTS package_idx ON records(package)")
    db.commit()
    report = {"manifest_sha256": fingerprint, "manifest_status_counts": dict(counts),
              "workers": args.workers, "state": "validating", "started_at": datetime.now(timezone.utc).isoformat()}
    report["artifact_rows"] = db.execute("SELECT COUNT(*) FROM records WHERE filename != '' AND path != ''").fetchone()[0]
    report["checked_artifacts"] = db.execute("SELECT COUNT(*) FROM checks").fetchone()[0]
    report["artifact_issues"] = db.execute("SELECT COUNT(*) FROM checks WHERE issues != '[]'").fetchone()[0]
    def progress():
        report["updated_at"] = datetime.now(timezone.utc).isoformat()
        save(audit / "status.json", report)
        print(json.dumps(report), flush=True)
    progress()
    checked = {row[0] for row in db.execute("SELECT row_id FROM checks")}
    with (audit / "unresolved_failures.csv").open("w", newline="") as failures, manifest.open(newline="") as stream, ThreadPoolExecutor(max_workers=args.workers) as pool:
        writer = csv.writer(failures)
        writer.writerow(["manifest_row", "package", "category", "recorded_url", "error"])
        failure_counts = Counter()
        batch = []
        def consume():
            for (row_id, row), result in zip(batch, pool.map(lambda pair: check_artifact(root, pair[1]), batch)):
                issues, size, digest = result
                db.execute("INSERT INTO checks VALUES (?,?,?,?)", (row_id, json.dumps(issues), size, digest))
                report["checked_artifacts"] += 1
                report["artifact_issues"] += bool(issues)
            db.commit()
            progress()
            batch.clear()
        for index, row in enumerate(csv.DictReader(stream), 1):
            if row["status"] not in {"downloaded", "exists", "no_recent_release_files"}:
                category = failure_category(row)
                writer.writerow([index, row["package"], category, row["url"], row["error"]])
                failure_counts[category] += 1
            if row["filename"] and row["local_path"] and index not in checked:
                batch.append((index, row))
                if len(batch) >= 512:
                    consume()
        if batch:
            consume()
    report["unresolved_failures"] = dict(failure_counts)
    report["duplicate_identity_groups"] = export_query(db, audit / "duplicate_identities.csv",
        "SELECT package,version,filename,COUNT(*) AS occurrences FROM records WHERE filename != '' GROUP BY package,version,filename HAVING COUNT(*)>1")
    report["duplicate_path_groups"] = export_query(db, audit / "duplicate_paths.csv",
        "SELECT path,COUNT(*) AS occurrences FROM records WHERE path != '' GROUP BY path HAVING COUNT(*)>1")
    report["duplicate_content_groups"] = export_query(db, audit / "duplicate_content.csv",
        "SELECT actual_sha256,COUNT(*) AS occurrences FROM checks WHERE actual_sha256 != '' GROUP BY actual_sha256 HAVING COUNT(*)>1")
    export_query(db, audit / "artifact_issues.csv",
        "SELECT records.row_id,package,version,filename,path,issues FROM checks JOIN records USING(row_id) WHERE issues != '[]'")
    db.execute("CREATE TABLE IF NOT EXISTS inputs (package TEXT PRIMARY KEY)")
    for name in (root / "inputs/pypi_packages.txt").read_text().splitlines():
        db.execute("INSERT OR IGNORE INTO inputs VALUES (?)", (name,))
    db.commit()
    report["packages_without_manifest_records"] = export_query(db, audit / "missing_packages.csv",
        "SELECT package FROM inputs WHERE NOT EXISTS (SELECT 1 FROM records WHERE records.package=inputs.package)")
    report["packages_outside_input_list"] = export_query(db, audit / "unexpected_packages.csv",
        "SELECT DISTINCT package FROM records WHERE NOT EXISTS (SELECT 1 FROM inputs WHERE inputs.package=records.package)")
    report["state"] = "checking_unlisted_files"
    progress()
    orphans = 0
    with (audit / "unlisted_files.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["path", "size"])
        for directory, _, files in os.walk(root / "artifacts"):
            for name in files:
                path = Path(directory) / name
                if not db.execute("SELECT 1 FROM records WHERE path=? LIMIT 1", (str(path),)).fetchone():
                    writer.writerow([str(path), path.lstat().st_size])
                    orphans += 1
    report["unlisted_files"] = orphans
    report["verified_bytes"] = db.execute("SELECT COALESCE(SUM(actual_size),0) FROM checks WHERE issues='[]'").fetchone()[0]
    report["manifest_unchanged"] = sha256(manifest) == fingerprint
    report["state"] = "finished"
    progress()
    save(audit / "summary.json", report)
    db.close()


if __name__ == "__main__":
    main()
