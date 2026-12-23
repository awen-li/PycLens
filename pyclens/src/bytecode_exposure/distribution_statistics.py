#!/usr/bin/env python3
"""Reconcile completed RQ1 inventory without rescanning or changing evidence."""
import argparse
from contextlib import ExitStack, closing
import tempfile
import shutil
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import zlib
import fcntl


def category(error):
    if error == "non_regular_python_member":
        return "non_regular_python_member"
    if error == "unsafe_path":
        return "unsafe_path"
    if "pyc_size_limit_exceeded" in error:
        return "pyc_size_limit"
    if "member_limit_exceeded" in error:
        return "archive_member_limit"
    if "invalid compressed data" in error:
        return "invalid_compressed_archive"
    return "other"


def csv_query(db, path, query):
    cursor = db.execute(query)
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow([col[0] for col in cursor.description])
        writer.writerows(cursor)


def _build_statistics(root, out, resources):
    inventory = root / "rq1-inventory"
    status = json.loads((inventory / "status.json").read_text())
    if status["state"] != "finished" or status["processed"] != status["planned"]:
        raise ValueError("Inventory must finish before reconciliation")
    source = resources.enter_context(closing(sqlite3.connect(f"file:{inventory / 'inventory.sqlite'}?mode=ro", uri=True)))
    source.execute("BEGIN")
    db = resources.enter_context(closing(sqlite3.connect(out / "tables.sqlite")))
    db.execute("CREATE TABLE IF NOT EXISTS artifacts (id INTEGER PRIMARY KEY,package TEXT,version TEXT,filename TEXT,kind TEXT,status TEXT,pyc INTEGER,py INTEGER,absent INTEGER,unknown INTEGER)")
    db.execute("DELETE FROM artifacts")
    totals = Counter()
    outcomes = Counter()
    by_kind = defaultdict(Counter)
    local = Counter()
    layouts = Counter()
    magics = Counter()
    headers = Counter()
    errors = Counter()
    affected = Counter()
    unique_payloads = set()
    duplicate_members = Counter()
    def progress(state, processed):
        (out / "status.json").write_text(json.dumps({"state": state, "processed": processed,
            "planned": status["planned"], "updated_at": datetime.now(timezone.utc).isoformat()}, indent=2) + "\n")
    progress("reconciling", 0)
    occurrence_fields = ["artifact_id", "package", "version", "filename", "artifact_status", "ordinal", "raw_path", "path", "size", "sha256", "read_status", "header_status", "local_source_status", "local_source_candidates"]
    with (out / "pyc_occurrences.csv").open("w", newline="") as occurrence_file, (out / "partial_results.csv").open("w", newline="") as partial_file:
        occurrence_writer = csv.DictWriter(occurrence_file, fieldnames=occurrence_fields)
        occurrence_writer.writeheader()
        partial_writer = csv.writer(partial_file)
        partial_writer.writerow(["artifact_id", "package", "version", "filename", "status", "observed_pyc", "error_categories", "errors_json"])
        for index, (identifier, package, version, filename, outcome, blob) in enumerate(source.execute("SELECT id,package,version,filename,status,result FROM plan ORDER BY id"), 1):
            result = json.loads(zlib.decompress(blob))
            if outcome not in {"ok", "partial_or_failed", "timeout", "worker_failed"}:
                raise ValueError(f"Unknown artifact outcome for {identifier}: {outcome}")
            if result["status"] != outcome:
                raise ValueError(f"Outcome mismatch for {identifier}")
            kind = "wheel" if filename.endswith(".whl") else "sdist"
            bucket = by_kind[kind]
            outcomes[outcome] += 1
            bucket["artifacts"] += 1
            bucket[outcome] += 1
            pyc = result.get("pyc_files", 0)
            py = result.get("py_files", 0)
            if type(pyc) is not int or type(py) is not int or min(pyc, py) < 0:
                raise ValueError(f"Invalid file counts for {identifier}")
            occurrences = result.get("pyc_occurrences", [])
            if len(occurrences) != pyc:
                raise ValueError(f"Occurrence count mismatch for {identifier}")
            totals["artifacts"] += 1
            totals["py_files"] += py
            totals["pyc_files"] += pyc
            totals["artifacts_with_pyc"] += bool(pyc)
            bucket["pyc_files"] += pyc
            bucket["artifacts_with_pyc"] += bool(pyc)
            if outcome == "ok":
                totals["complete_positive_artifacts" if pyc else "complete_negative_artifacts"] += 1
            else:
                totals["partial_positive_artifacts" if pyc else "unresolved_without_observed_pyc"] += 1
                totals["pyc_in_partial_artifacts"] += pyc
                bucket["unresolved_without_observed_pyc"] += not bool(pyc)
            counts = Counter()
            ordinals = set()
            for occurrence in occurrences:
                local_status = occurrence["local_source_status"]
                if local_status not in {"present", "absent", "ambiguous", "unknown"}:
                    raise ValueError(f"Unknown source status for {identifier}: {local_status}")
                ordinal = occurrence["ordinal"]
                if ordinal in ordinals:
                    raise ValueError(f"Duplicate occurrence ordinal for {identifier}")
                ordinals.add(ordinal)
                candidate_count = sum(occurrence["local_source_candidates"].values())
                if ((local_status == "present" and candidate_count != 1) or
                    (local_status == "ambiguous" and candidate_count < 2) or
                    (local_status in {"absent", "unknown"} and candidate_count != 0)):
                    raise ValueError(f"Source candidate evidence disagrees for {identifier}")
                layout = "cache_directory" if "__pycache__" in occurrence["path"].split("/")[:-1] else "outside_cache_directory"
                layouts[(layout, local_status)] += 1
                header = occurrence.get("header_hex") or ""
                magics[header[:8] if len(header) >= 8 else "unavailable_or_truncated"] += 1
                counts[local_status] += 1
                local[local_status] += 1
                headers[occurrence.get("header_status", "unreadable")] += 1
                if occurrence.get("sha256"):
                    unique_payloads.add(occurrence["sha256"])
                record = {key: occurrence.get(key, "") for key in occurrence_fields}
                record.update(artifact_id=identifier, package=package, version=version, filename=filename,
                              artifact_status=outcome, local_source_candidates=json.dumps(occurrence["local_source_candidates"], sort_keys=True))
                occurrence_writer.writerow(record)
            if counts["absent"] != result.get("source_less_pyc", 0) or counts["ambiguous"] != result.get("ambiguous_source_pyc", 0):
                raise ValueError(f"Source count mismatch for {identifier}")
            bucket["local_source_absent_pyc"] += counts["absent"]
            bucket["local_source_unknown_pyc"] += counts["unknown"]
            collisions = result.get("duplicate_paths", {})
            duplicate_members["artifacts_with_duplicate_member_paths"] += bool(collisions)
            duplicate_members["duplicate_member_path_groups"] += len(collisions)
            if outcome != "ok":
                raw_errors = result.get("errors", [])
                kinds = {category(e["error"]) for e in raw_errors}
                affected.update(kinds)
                errors.update(category(e["error"]) for e in raw_errors)
                partial_writer.writerow([identifier, package, version, filename, outcome, pyc, ";".join(sorted(kinds)), json.dumps(raw_errors, sort_keys=True)])
            normalized = re.sub(r"[-_.]+", "-", package).lower()
            db.execute("INSERT INTO artifacts VALUES (?,?,?,?,?,?,?,?,?,?)",
                (identifier, normalized, version, filename, kind, outcome, pyc, py, counts["absent"], counts["unknown"]))
            if index % 10000 == 0:
                db.commit()
                progress("reconciling", index)
    db.commit()
    if totals["artifacts"] != status["planned"] or dict(outcomes) != status["status_counts"]:
        raise ValueError("Artifact totals differ from campaign status")
    for key in ("py_files", "pyc_files", "artifacts_with_pyc"):
        if totals[key] != status["totals"][key]:
            raise ValueError("Campaign counter mismatch: " + key)
    if local["absent"] != status["totals"]["source_less_pyc"]:
        raise ValueError("Source-absence totals disagree")
    if sum(local.values()) != totals["pyc_files"]:
        raise ValueError("Source status partition does not cover every occurrence")
    if local["ambiguous"] != status["totals"].get("ambiguous_source_pyc", 0):
        raise ValueError("Ambiguous source totals disagree")
    db.execute("CREATE INDEX IF NOT EXISTS release_idx ON artifacts(package,version)")
    csv_query(db, out / "artifact_inventory.csv", "SELECT * FROM artifacts ORDER BY id")
    csv_query(db, out / "release_pair_inventory.csv", """SELECT package,version,
        SUM(kind='wheel') AS wheels,SUM(kind='sdist') AS sdists,
        SUM(pyc>0) AS artifacts_with_observed_pyc,SUM(status!='ok') AS partial_artifacts
        FROM artifacts GROUP BY package,version ORDER BY package,version""")
    pairs = dict(db.execute("""SELECT cohort,COUNT(*) FROM (SELECT CASE
        WHEN SUM(kind='wheel')>0 AND SUM(kind='sdist')>0 THEN 'wheel_and_sdist'
        WHEN SUM(kind='wheel')>0 THEN 'wheel_only' ELSE 'sdist_only' END AS cohort
        FROM artifacts GROUP BY package,version) GROUP BY cohort"""))
    with (out / "by_distribution.csv").open("w", newline="") as stream:
        fields = ["kind"] + sorted({key for values in by_kind.values() for key in values})
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for kind, values in sorted(by_kind.items()):
            writer.writerow({"kind": kind, **{field: values[field] for field in fields[1:]}})
    with (out / "failure_categories.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["category", "affected_artifacts", "member_or_archive_errors"])
        writer.writerows((key, affected[key], errors[key]) for key in sorted(affected))
    n = totals["artifacts"]
    with (out / "local_source_visibility.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["status", "occurrences", "observed_pyc_denominator", "fraction"])
        for label in ("present", "absent", "ambiguous", "unknown"):
            writer.writerow([label, local[label], totals["pyc_files"], local[label] / totals["pyc_files"] if totals["pyc_files"] else ""])
    with (out / "bytecode_layout.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["layout", "local_source_status", "occurrences"])
        writer.writerows((layout, state, count) for (layout, state), count in sorted(layouts.items()))
    with (out / "magic_bytes.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["first_four_bytes_hex", "occurrences"])
        writer.writerows(sorted(magics.items()))
    report = {"schema": "pyclens-rq1-statistics-v1", "scope": "Artifact-local bytecode inventory and source-candidate availability", "counts": dict(totals),
              "outcomes": dict(outcomes), "local_source_candidate_status": dict(local), "header_status": dict(headers),
              "unique_readable_pyc_payloads": len(unique_payloads), "duplicate_archive_members": dict(duplicate_members),
              "release_cohorts": pairs, "projects": db.execute("SELECT COUNT(DISTINCT package) FROM artifacts").fetchone()[0],
              "observed_pyc_artifact_fraction": totals["artifacts_with_pyc"] / n if n else None,
              "conservative_pyc_artifact_upper_fraction": (totals["artifacts_with_pyc"] + totals["unresolved_without_observed_pyc"]) / n if n else None,
              "manifest_sha256": json.loads((inventory / "settings.json").read_text())["manifest_sha256"],
              "generated_at": datetime.now(timezone.utc).isoformat(),
              "denominators": {"artifact_prevalence": "all downloaded artifacts with inventory outcomes", "source_visibility": "all observed .pyc filename occurrences"},
              "release_pairs_required": True,
              "statistic_code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "limitations": [".pyc counts denote filename occurrences; header validity and runtime compatibility are separate",
                 "Header status uninterpreted is not a compatibility verdict", "Source candidates are archive-path observations",
                 "Release pairing identifies artifact availability only, not source equivalence or member correspondence",
                 "Partial observations retained; unseen members and unread payloads remain unknown"]}
    (out / "summary.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    progress("finished", n)
    return report


def generate_statistics(data_dir, out_dir=None):
    """Publish a reconciled report atomically; never overwrite existing evidence."""
    root = Path(data_dir).resolve()
    destination = Path(out_dir).resolve() if out_dir else root / "rq1-statistics"
    if destination.exists():
        raise ValueError(f"Output already exists: {destination}; choose a new output directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".rq1-statistics-", dir=destination.parent))
    try:
        with ExitStack() as resources:
            report = _build_statistics(root, staging, resources)
        staging.rename(destination)
        return report
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def run_statistics(data_dir, out_dir=None, workers=12, entries_path=None, native_dir=None, graph_budget_seconds=1800):
    """One public RQ1 workflow; analysis stages and checkpoints are internal."""
    from bytecode_exposure.source_correspondence import enrich
    root = Path(data_dir).resolve()
    destination = Path(out_dir).resolve() if out_dir else root / "rq1-statistics"
    if destination.exists():
        raise ValueError(f"Output already exists: {destination}; choose a new output directory")
    work = destination.parent / ("." + destination.name + ".work")
    work.mkdir(parents=True, exist_ok=True)
    with (work / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("RQ1 statistics are already running for this output") from exc
        inventory_report = work / "inventory"
        if not inventory_report.exists():
            generate_statistics(root, inventory_report)
        analysis = enrich(root, inventory_report, work / "analysis", workers, entries_path, native_dir, graph_budget_seconds)
        staging = Path(tempfile.mkdtemp(prefix=".rq1-statistics-", dir=destination.parent))
        try:
            shutil.copytree(inventory_report, staging, dirs_exist_ok=True)
            report = json.loads((staging / "summary.json").read_text())
            report["scope"] = "RQ1 artifact inventory, source candidates and static references"
            report["static_analysis"] = analysis
            report["limitations"] = [item for item in report["limitations"] if not item.startswith("Release pairing identifies")]
            report["limitations"].append("Cross-artifact links are path candidates, not semantic equivalence; static references do not establish execution")
            shutil.copyfile(work / "analysis/report/occurrences.csv", staging / "bytecode_analysis.csv")
            shutil.copyfile(work / "analysis/report/artifact_coverage.jsonl", staging / "artifact_coverage.jsonl")
            shutil.copyfile(work / "analysis/report/function_reachability.csv", staging / "function_reachability.csv")
            (staging / "summary.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
            from bytecode_exposure.distribution_dimensions import build
            build(staging, staging / "dimensions", corrected_graphs=bool(analysis["native_registry"]))
            staging.rename(destination)
            return report
        finally:
            if staging.exists():
                shutil.rmtree(staging)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--entries", type=Path)
    parser.add_argument("--native-dir", type=Path)
    parser.add_argument("--graph-budget-seconds", type=float, default=1800,
                        help="Graph-analysis wall time per artifact (default: 1800; 0: unlimited)")
    args = parser.parse_args(argv)
    print(json.dumps(run_statistics(args.data_dir, args.out_dir, args.workers, args.entries, args.native_dir, args.graph_budget_seconds), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
