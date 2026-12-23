"""Resumable, isolated RQ1 source matching and source-reference campaign."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from contextlib import closing
import csv
import hashlib
import fcntl
import json
import math
import re
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import zlib

from bytecode_exposure import artifact_evidence
from bytecode_exposure import function_reachability


def file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sandbox_command(worker, artifact, kind, digest, native_dir=None, entries=(), graph_budget_seconds=1800):
    """Mount only system runtime, one read-only input and this worker.

    No host home, repository, credentials, network or writable output mount.
    stdout is a temporary file owned by the parent; Python uses no site packages.
    """
    command = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
            "--ro-bind", "/usr", "/usr", "--ro-bind", "/lib", "/lib",
            "--ro-bind", "/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev",
            "--tmpfs", "/tmp", "--clearenv", "--ro-bind", str(worker), "/worker.py",
            "--ro-bind", str(Path(function_reachability.__file__).resolve()), "/function_reachability.py",
            "--ro-bind", str(worker), "/artifact_evidence.py",
            "--ro-bind", str(artifact), "/input" + Path(artifact).suffix]
    if native_dir:
        command += ["--ro-bind", str(native_dir), "/native"]
    command += ["/usr/bin/python3", "-I", "-B", "/worker.py", "/input" + Path(artifact).suffix,
                "--kind", kind, "--sha256", digest, "--entries-json", json.dumps(list(entries)),
                "--graph-budget-seconds", str(graph_budget_seconds)]
    if native_dir:
        command += ["--native-dir", "/native"]
    return command


def run_worker(row, native_dir=None, entries=(), graph_budget_seconds=1800):
    identifier, path, kind, digest = row
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as error:
        try:
            run = subprocess.run(sandbox_command(Path(artifact_evidence.__file__).resolve(), Path(path).resolve(), kind, digest, native_dir, entries, graph_budget_seconds),
                                 stdout=output, stderr=error, check=False)
            error.seek(0)
            diagnostic = error.read(8192).decode("utf-8", errors="replace")
            if run.returncode:
                raise RuntimeError(f"worker_exit_{run.returncode}: {diagnostic}")
            output.seek(0)
            result = json.load(output)
            if result.get("schema") != artifact_evidence.SCHEMA or result.get("artifact_sha256") != digest:
                raise ValueError("worker_evidence_identity_mismatch")
            return identifier, result
        except (OSError, ValueError, RuntimeError) as exc:
            return identifier, {"schema": artifact_evidence.SCHEMA, "kind": kind,
                "artifact_sha256": digest, "status": "worker_failed", "members": [],
                "errors": [{"error": type(exc).__name__ + ":" + str(exc)[:8192]}]}


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def export_report(db, inventory, report, entries):
    """Reconcile every original positive occurrence, including failed rescans."""
    counts = Counter()
    fields = ["artifact_id", "artifact_sha256", "package", "version", "filename", "ordinal",
              "path", "local_source_status", "cross_artifact_status", "candidate_set_complete",
              "candidates_json", "reference_status", "reachability", "static_evidence_json", "bytecode_evidence_json"]
    with (report / "occurrences.csv").open("w", newline="") as stream, (report / "artifact_coverage.jsonl").open("w") as coverage, (report / "function_reachability.csv").open("w", newline="") as functions:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        function_writer = csv.writer(functions)
        function_writer.writerow(["artifact_id", "artifact_sha256", "graph_magic", "member_ordinal", "code_ordinal", "module", "qualname", "reachability", "predecessor_json"])
        for identifier, package, version, filename, kind, digest, blob in db.execute(
                "SELECT id,package,version,filename,kind,sha256,result FROM tasks WHERE positive=1 ORDER BY id"):
            subject = json.loads(zlib.decompress(blob))
            companions = [(i, json.loads(zlib.decompress(b))) for i, b in db.execute(
                "SELECT id,result FROM tasks WHERE package=? AND version=? AND kind!=? ORDER BY id", (package, version, kind))]
            candidate_index = artifact_evidence.source_index(companions)
            original_blob = inventory.execute("SELECT result FROM plan WHERE id=?", (identifier,)).fetchone()[0]
            original = json.loads(zlib.decompress(original_blob))
            static = artifact_evidence.static_references(subject)
            static_rows = {r["ordinal"]: r for r in static.pop("occurrences")}
            bytecode = subject.get("function_reachability", {"occurrences": [], "status": "unresolved_scan_failure"})
            bytecode_rows = {r["ordinal"]: r for r in bytecode.pop("occurrences")}
            coverage.write(json.dumps({"artifact_id": identifier, "artifact_sha256": digest,
                                       "archive_status": subject["status"], "errors": subject.get("errors", []), "source": static, "bytecode": bytecode}, sort_keys=True) + "\n")
            counts["positive_artifacts"] += 1
            for occurrence in original.get("pyc_occurrences", []):
                match = artifact_evidence.match_sources(occurrence, subject, companions, candidate_index)
                evidence = static_rows.get(occurrence["ordinal"], {"reference_status": "unresolved_scan_failure", "reachability": "unresolved", "bytecode_body_status": "not_decoded", "witnesses": []})
                counts["occurrences"] += 1
                counts["cross_" + match["status"]] += 1
                counts["static_" + evidence["reference_status"]] += 1
                evidence.pop("reachability", None)
                bytecode_evidence = bytecode_rows.get(occurrence["ordinal"], {"reachability": "unresolved", "status": "unresolved_scan_failure"})
                counts["bytecode_" + bytecode_evidence["status"]] += 1
                counts["bytecode_reachability_" + bytecode_evidence["reachability"]] += 1
                counts["reachable_functions"] += bytecode_evidence.get("reachable_functions", 0)
                for function in bytecode_evidence.get("functions", []):
                    counts["observed_callable_code_objects"] += 1
                    function_writer.writerow([identifier, digest, bytecode_evidence.get("magic"), occurrence["ordinal"], function["code_ordinal"], function["module"], function["qualname"], function["reachability"], json.dumps(function["predecessor"], sort_keys=True)])
                writer.writerow({"artifact_id": identifier, "artifact_sha256": digest, "package": package,
                    "version": version, "filename": filename, "ordinal": occurrence["ordinal"], "path": occurrence["path"],
                    "local_source_status": occurrence["local_source_status"], "cross_artifact_status": match["status"],
                    "candidate_set_complete": match["candidate_set_complete"], "candidates_json": json.dumps(match["candidates"], sort_keys=True),
                    "reference_status": evidence["reference_status"], "reachability": bytecode_evidence["reachability"], "static_evidence_json": json.dumps(evidence, sort_keys=True), "bytecode_evidence_json": json.dumps(bytecode_evidence, sort_keys=True)})
    return counts


def enrich(data_dir, statistics_dir, out_dir, workers=12, entries_path=None, native_dir=None, graph_budget_seconds=1800):
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    with (out / ".run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("another enrichment process owns this output directory") from exc
        return _enrich(data_dir, statistics_dir, out, workers, entries_path, native_dir, graph_budget_seconds)


def _enrich(data_dir, statistics_dir, out_dir, workers=12, entries_path=None, native_dir=None, graph_budget_seconds=1800):
    root, statistics, out = Path(data_dir).resolve(), Path(statistics_dir).resolve(), Path(out_dir).resolve()
    if not math.isfinite(graph_budget_seconds) or graph_budget_seconds < 0:
        raise ValueError("graph budget must be finite and nonnegative")
    if workers < 1:
        raise ValueError("workers must be positive")
    native_dir = Path(native_dir).resolve() if native_dir else None
    native_registry = json.loads((native_dir / "registry.json").read_text()) if native_dir else {}
    for adapter in native_registry.values():
        if adapter.get("graph_schema") != "pyclens-call-graph-v1":
            raise ValueError("native bundle lacks the call-graph component; rebuild from the submodule")
        binary = native_dir / adapter["binary"]
        if binary.parent != native_dir or file_hash(binary) != adapter["binary_sha256"]:
            raise ValueError("native bundle checksum mismatch")
        for relative, expected in adapter.get("runtime_files_sha256", {}).items():
            path = native_dir / relative
            if not path.resolve().is_relative_to(native_dir) or file_hash(path) != expected:
                raise ValueError("native runtime checksum mismatch")
    summary = json.loads((statistics / "summary.json").read_text())
    inventory_settings = json.loads((root / "rq1-inventory/settings.json").read_text())
    if summary.get("manifest_sha256") != inventory_settings.get("manifest_sha256"):
        raise ValueError("statistics and inventory manifests differ")
    status = json.loads((root / "rq1-inventory/status.json").read_text())
    if status["state"] != "finished":
        raise ValueError("inventory is not finished")
    entries = json.loads(Path(entries_path).read_text()) if entries_path else {}
    if not isinstance(entries, dict) or any(not isinstance(k, str) or not isinstance(v, list) or any(not isinstance(e, str) for e in v) for k, v in entries.items()):
        raise ValueError("entries must map artifact SHA256 to lists of module names")
    identity = {"schema": artifact_evidence.SCHEMA,
        "statistics_summary_sha256": file_hash(statistics / "summary.json"),
        "statistics_tables_sha256": file_hash(statistics / "tables.sqlite"),
        "inventory_settings_sha256": file_hash(root / "rq1-inventory/settings.json"),
        "worker_sha256": file_hash(Path(artifact_evidence.__file__)), "runner_sha256": file_hash(Path(__file__)),
        "reachability_component_sha256": file_hash(Path(function_reachability.__file__)),
        "entries": entries, "engine": "python-ast-syntactic-import-v1", "workers": workers,
        "native_registry": native_registry,
        "analysis_resource_policy": {"address_space_limit": None, "cpu_time_limit": None,
                                     "graph_wall_time_budget_seconds": graph_budget_seconds or None,
                                     "wall_time_limit": None, "output_size_limit": None,
                                     "archive_member_limit": None, "source_size_limit": None,
                                     "bytecode_size_limit": None}}
    provenance = out / "checkpoint-provenance.json"
    if provenance.exists():
        identity["checkpoint_provenance"] = json.loads(provenance.read_text())
    out.mkdir(parents=True, exist_ok=True)
    settings = out / "settings.json"
    if settings.exists():
        if json.loads(settings.read_text()) != identity:
            raise ValueError("settings changed; use a new output directory")
    else:
        if any(p.name != ".run.lock" for p in out.iterdir()):
            raise ValueError("output directory is nonempty without settings")
        settings.write_text(json.dumps(identity, indent=2, sort_keys=True) + "\n")
    with closing(readonly(root / "rq1-inventory/inventory.sqlite")) as inventory, closing(readonly(statistics / "tables.sqlite")) as stats, closing(sqlite3.connect(out / "evidence.sqlite")) as db:
        inventory.execute("BEGIN")
        if stats.execute("SELECT count(*) FROM artifacts").fetchone()[0] != summary["counts"]["artifacts"]:
            raise ValueError("statistics artifact count differs from summary")
        db.execute("CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,package TEXT,version TEXT,filename TEXT,path TEXT,kind TEXT,sha256 TEXT,positive INTEGER,status TEXT,result BLOB)")
        db.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT)")
        db.execute("CREATE INDEX IF NOT EXISTS release_idx ON tasks(package,version)")
        db.execute("CREATE INDEX IF NOT EXISTS state_idx ON tasks(status,id)")
        if not db.execute("SELECT 1 FROM meta WHERE key='planned'").fetchone():
            db.execute("DELETE FROM tasks")
            for identifier, package, version, filename, kind, positive in stats.execute("""SELECT a.id,a.package,a.version,a.filename,a.kind,a.pyc>0 FROM artifacts a
                WHERE a.pyc>0 OR EXISTS (SELECT 1 FROM artifacts b WHERE b.package=a.package AND b.version=a.version AND b.kind!=a.kind AND b.pyc>0) ORDER BY a.id"""):
                recorded_package, recorded_version, recorded_filename, path, digest = inventory.execute("SELECT package,version,filename,path,sha256 FROM plan WHERE id=?", (identifier,)).fetchone()
                if (re.sub(r"[-_.]+", "-", recorded_package).lower(), recorded_version, recorded_filename) != (package, version, filename):
                    raise ValueError("statistics and inventory artifact identity differ")
                db.execute("INSERT INTO tasks VALUES (?,?,?,?,?,?,?,?,NULL,NULL)", (identifier, package, version, filename, path, kind, digest, positive))
            db.execute("INSERT INTO meta VALUES ('planned','yes')")
            db.commit()
        planned = db.execute("SELECT count(*) FROM tasks").fetchone()[0]
        known = {row[0] for row in db.execute("SELECT sha256 FROM tasks WHERE positive=1")}
        if set(entries) - known:
            raise ValueError("entry configuration names artifacts outside the positive cohort")
        def progress(state):
            totals = dict(db.execute("SELECT COALESCE(status,'pending'),count(*) FROM tasks GROUP BY status"))
            cohorts = {}
            for positive, total, completed in db.execute("SELECT positive,count(*),sum(status IS NOT NULL) FROM tasks GROUP BY positive"):
                cohorts["bytecode_artifacts" if positive else "companion_artifacts"] = {"total": total, "processed": completed}
            temporary = out / "status.json.tmp"
            temporary.write_text(json.dumps({"state": state, "planned": planned, "counts": totals, "cohorts": cohorts}, indent=2) + "\n")
            temporary.replace(out / "status.json")
        progress("running")
        if db.execute("SELECT 1 FROM tasks WHERE status IS NULL LIMIT 1").fetchone():
            # Fail before touching corpus inputs if isolation is unavailable.
            import zipfile
            with tempfile.TemporaryDirectory() as control:
                fixture = Path(control) / "control.whl"
                with zipfile.ZipFile(fixture, "w") as archive:
                    archive.writestr("control.py", "import sys\n")
                _, check = run_worker((0, str(fixture), "wheel", file_hash(fixture)), native_dir, graph_budget_seconds=graph_budget_seconds)
                if check["status"] != "ok":
                    progress("blocked_isolation")
                    raise RuntimeError("isolated worker preflight failed: " + json.dumps(check["errors"]))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pending = {}
            last_id = 0
            while True:
                capacity = 2 * workers - len(pending)
                if capacity:
                    batch = db.execute("SELECT id,path,kind,sha256 FROM tasks WHERE status IS NULL AND id>? ORDER BY id LIMIT ?", (last_id, capacity)).fetchall()
                    for row in batch:
                        pending[pool.submit(run_worker, row, native_dir, entries.get(row[3], []), graph_budget_seconds)] = row[0]
                        last_id = row[0]
                if not pending:
                    break
                # This is a progress heartbeat, not a task deadline. Long CG solves
                # keep running while other completed artifacts are committed.
                done, _ = wait(pending, timeout=30, return_when=FIRST_COMPLETED)
                for future in done:
                    identifier, result = future.result()
                    del pending[future]
                    db.execute("UPDATE tasks SET status=?,result=? WHERE id=?", (result["status"], zlib.compress(json.dumps(result, sort_keys=True).encode()), identifier))
                    db.commit()
                progress("running")
        report = out / "report"
        if report.exists():
            progress("finished")
            return json.loads((report / "summary.json").read_text())
        staging = Path(tempfile.mkdtemp(prefix=".report-", dir=out))
        try:
            counts = export_report(db, inventory, staging, entries)
            expected = summary["counts"]
            if counts["occurrences"] != expected["pyc_files"] or counts["positive_artifacts"] != expected["artifacts_with_pyc"]:
                raise ValueError("enrichment does not cover every original positive occurrence")
            shutil.copyfile(statistics / "release_pair_inventory.csv", staging / "release_pair_inventory.csv")
            report_summary = {**identity, "counts": dict(counts), "archive_outcomes": dict(db.execute("SELECT status,count(*) FROM tasks GROUP BY status")),
                "population_artifacts": expected["artifacts"], "cross_artifact_matching_required": True,
                "runtime_loading_eligibility": "out_of_scope", "cpygraph_bytecode_analysis": "function_level_call_graph_reachability" if native_registry else "unavailable_no_native_worker",
                "source_matching": "path candidates only; no semantic correspondence claim",
                "reachability": "call graph traversal from supplied module initializers plus declared function entries"}
            (staging / "summary.json").write_text(json.dumps(report_summary, indent=2, sort_keys=True) + "\n")
            staging.rename(report)
        except BaseException:
            shutil.rmtree(staging)
            raise
        progress("finished")
        return report_summary
