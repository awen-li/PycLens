"""Internal CPyGraph adapter and function-level reachability query.

Native work runs only in the disposable archive worker. Traversal consumes plain
JSON facts and never deserializes code. Graph IDs are local to one graph snapshot.
"""
from collections import defaultdict, deque
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import math
import time


def traverse(graph):
    """Return a witness forest over call and eager-execution edges.

    No discovered path means unknown, not proven unreachable. Eager edges keep
    class-body execution connected without counting module/class bodies as
    ordinary callable code. Nodes preserve member and lexical code ordinals.
    """
    if graph.get("schema") != "pyclens-call-graph-v1" or graph.get("status") != "ok":
        raise ValueError("not a completed CPyGraph call graph")
    nodes = {node["id"]: node for node in graph["nodes"]}
    if len(nodes) != len(graph["nodes"]) or any(root not in nodes for root in graph["roots"]):
        raise ValueError("invalid graph nodes or roots")
    adjacency = defaultdict(list)
    unresolved = []
    for edge in graph["edges"]:
        if edge["caller"] not in nodes or (edge["target"] is not None and edge["target"] not in nodes):
            raise ValueError("edge references missing code object")
        if edge["target"] is None:
            unresolved.append(edge)
        else:
            adjacency[edge["caller"]].append(edge)
    parents = {root: None for root in graph["roots"]}
    queue = deque(sorted(parents))
    while queue:
        current = queue.popleft()
        for edge in adjacency[current]:
            if edge["target"] not in parents:
                parents[edge["target"]] = edge
                queue.append(edge["target"])
    functions = []
    for identifier, node in sorted(nodes.items()):
        if node["kind"] != "callable_code":
            continue
        functions.append({**node, "local_key": f'{node["member_ordinal"]}:{node["code_ordinal"]}',
                          "reachability": "reachable" if identifier in parents else "unresolved_no_path",
                          "predecessor": parents.get(identifier)})
    return {"functions": functions, "roots": graph["roots"], "witness_forest": [edge for edge in parents.values() if edge],
            "unresolved_calls": unresolved, "root_policy": graph["root_policy"],
            "call_graph_coverage": graph["call_graph_coverage"],
            "unresolved_entries": graph.get("unresolved_entries", []),
            "decode_failures": graph.get("decode_failures", [])}


def run_graph(binary, modules, entries, timeout_seconds=None):
    """Called inside the isolated worker with explicit immutable inputs."""
    with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as error:
        manifest = Path(temp) / "modules.tsv"
        manifest.write_text("".join(f'{m["ordinal"]}\t{m["module"]}\t{m["path"]}\t{int(m["is_package"])}\n' for m in modules))
        entry_file = Path(temp) / "entries.txt"
        if any("\n" in entry or "\r" in entry for entry in entries):
            raise ValueError("invalid entry name")
        entry_file.write_text("".join(entry + "\n" for entry in entries))
        started = time.monotonic()
        if timeout_seconds is not None and timeout_seconds <= 0:
            return {"status": "analysis_timeout", "elapsed_seconds": 0,
                    "reason": "artifact_graph_budget_exhausted"}
        try:
            result = subprocess.run([str(binary), "--graph", str(manifest), str(entry_file)],
                                    stdout=output, stderr=error, check=False, timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            # subprocess.run kills and reaps the native process before raising.
            # Native analysis uses threads, not subprocesses. Discard incomplete JSON.
            return {"status": "analysis_timeout", "elapsed_seconds": time.monotonic() - started,
                    "reason": "artifact_graph_budget_exhausted"}
        if result.returncode:
            return {"status": "native_worker_failed", "returncode": result.returncode}
        output.seek(0)
        return json.load(output)


def analyze_artifact(artifact, payloads, native_dir, entries=(), graph_budget_seconds=1800):
    if not math.isfinite(graph_budget_seconds) or graph_budget_seconds < 0:
        raise ValueError("graph budget must be finite and nonnegative")
    started = time.monotonic()
    deadline = started + graph_budget_seconds if graph_budget_seconds else None
    # Import here to keep the archive worker's standalone bootstrap simple.
    if __package__:
        from .artifact_evidence import source_path
    else:  # Standalone module mounted in the disposable worker sandbox.
        from artifact_evidence import source_path
    registry = json.loads((Path(native_dir) / "registry.json").read_text()) if native_dir else {}
    groups = defaultdict(list)
    rows = {}
    for member in artifact["members"]:
        if not member["path"].endswith(".pyc"):
            continue
        ordinal = member["ordinal"]
        row = {"ordinal": ordinal, "status": "unresolved", "reachability": "unresolved", "functions": []}
        rows[ordinal] = row
        if ordinal not in payloads:
            row["status"] = "bytecode_unreadable"
            continue
        magic, path = payloads[ordinal]
        if magic not in registry:
            row["status"] = "unsupported_magic" if native_dir else "unavailable_no_native_worker"
            continue
        # A declared src-layout candidate wins over the archive-root projection
        # for this graph view. Source correspondence still retains both candidates.
        projections = member["projections"]
        src = [(p, rule) for p, rule in projections if rule == "sdist-src-candidate"]
        projected = src or projections
        source = source_path(projected[0][0] if len(projected) == 1 else member["path"])
        parts = source[:-3].split("/") if source.endswith(".py") else []
        if parts and parts[-1] == "__init__":
            parts.pop()
        # Python can import names such as Django's 0001_initial via importlib.
        # An archive path need not be an identifier to contain analyzable code.
        bindable = len(projected) == 1 and parts and all(
            p and not any(c.isspace() or c in ".:" for c in p) for p in parts)
        module = ".".join(parts) if bindable else None
        row.update(module=module, layout_rule=projected[0][1] if len(projected) == 1 else "archive-member",
                   magic=magic)
        groups[magic].append({"ordinal": ordinal, "module": module, "path": path,
                              "is_package": source.endswith("/__init__.py")})
    graphs = []
    selected_entries = set()
    for magic, planned in sorted(groups.items()):
        duplicates = defaultdict(list)
        for module in planned:
            duplicates[module["module"]].append(module)
        modules = []
        reserved = {m["module"] for m in planned if m["module"] is not None}
        for item in planned:
            original = item["module"]
            if original is None or len(duplicates[original]) > 1:
                # Keep every variant, but do not bind an import to an arbitrary
                # variant. Retain its parent context for relative imports.
                parent = original.rpartition(".")[0] if original else ""
                unique = (parent + "." if parent else "") + f"@pyclens-occurrence-{item['ordinal']}"
                while unique in reserved:
                    unique += "@"
                reserved.add(unique)
                item = {**item, "module": unique}
                rows[item["ordinal"]].update(module=unique, original_module=original)
            modules.append(item)
        adapter = registry[magic]
        binary = Path(native_dir) / adapter["binary"]
        if binary.parent != Path(native_dir) or hashlib.sha256(binary.read_bytes()).hexdigest() != adapter["binary_sha256"]:
            raise ValueError("native_worker_identity_mismatch")
        names = {m["module"] for m in modules}
        relevant = [entry for entry in entries if entry.split(":", 1)[0] in names]
        selected_entries.update(relevant)
        normalized_entries = [e if ":" in e else e + ":<module>" for e in relevant]
        graph = run_graph(binary, modules, normalized_entries,
                          timeout_seconds=max(0, deadline - time.monotonic()) if deadline is not None else None)
        record = {"magic": magic, "adapter": adapter, "graph": graph,
                  "included_members": [m["ordinal"] for m in modules]}
        graphs.append(record)
        if graph.get("status") != "ok":
            for member in modules:
                rows[member["ordinal"]]["status"] = graph.get("status", "invalid_native_output")
            continue
        reached = traverse(graph)
        record["reachability"] = reached
        functions = defaultdict(list)
        for function in reached["functions"]:
            functions[function["member_ordinal"]].append(function)
        failed = {r["member_ordinal"] for r in graph["decode_failures"]}
        for member in modules:
            row = rows[member["ordinal"]]
            if member["ordinal"] in failed:
                row["status"] = "decode_failed"
                continue
            row["functions"] = functions[member["ordinal"]]
            row["reachable_functions"] = sum(f["reachability"] == "reachable" for f in row["functions"])
            row["status"] = "analyzed"
            row["reachability"] = "reachable_functions_observed" if row["reachable_functions"] else "unresolved_no_reachable_functions"
    return {"graph_budget_seconds": graph_budget_seconds or None,
            "graph_elapsed_seconds": time.monotonic() - started,
            "engine": "cpygraph-function-reachability-v2", "occurrences": list(rows.values()), "graphs": graphs,
            "unresolved_entries": sorted(set(entries) - selected_entries),
            "root_policy": "all_supplied_module_initializers_plus_declared_functions",
            "limitations": ["No path is not proof of unreachability.",
                            "Source-only, excluded or different-version peers remain outside this graph view.",
                            "Class and module execution bodies are connectors, separate from callable code."]}
