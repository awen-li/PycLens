"""Static RQ1 evidence. No package imports, execution or source compilation.

This file also runs as a standalone archive worker inside the disposable sandbox.
Layout projections are candidates, never proof of installation or equivalence.
"""
import ast
from collections import Counter, defaultdict, deque
import hashlib
import io
import json
from pathlib import PurePosixPath
import tarfile
import tokenize
import zipfile
import tempfile
from pathlib import Path

SCHEMA = "rq1-static-evidence-v2"


def safe_path(raw):
    name = raw.replace("\\", "/")
    while name.startswith("./"):
        name = name[2:]
    parts = name.rstrip("/").split("/")
    if not name or name.startswith("/") or any(p in ("", ".", "..") for p in parts):
        return None
    if ":" in parts[0]:
        return None
    return "/".join(parts)


def projections(path, kind, wrapper=None):
    """Recognized archive-root, sdist wrapper/src and wheel .data projections."""
    parts = path.split("/")
    if kind == "wheel":
        if parts[0].endswith(".dist-info"):
            return []
        if parts[0].endswith(".data"):
            return [("/".join(parts[2:]), "wheel-data-" + parts[1])] if len(parts) > 2 and parts[1] in {"purelib", "platlib"} else []
        return [(path, "wheel-root")]
    if wrapper and parts[0] == wrapper:
        parts = parts[1:]
    base = "/".join(parts)
    rows = [(base, "sdist-wrapper" if wrapper else "sdist-root")]
    if len(parts) > 1 and parts[0] == "src":
        rows.append(("/".join(parts[1:]), "sdist-src-candidate"))
    return rows


def source_path(path):
    parts = path.split("/")
    if len(parts) > 1 and parts[-2] == "__pycache__":
        for marker in (".cpython-", ".pypy-"):
            if marker in parts[-1]:
                return "/".join(parts[:-2] + [parts[-1].split(marker)[0] + ".py"])
    return path[:-1] if path.endswith(".pyc") else path


def module_name(path):
    if not path.endswith(".py"):
        return None
    parts = path[:-3].split("/")
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts) if parts and all(p.isidentifier() for p in parts) else None


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = dotted(node.value)
        return prefix + "." + node.attr if prefix else None
    return None


def source_facts(data):
    """Syntax facts, including imports inside uncalled functions/branches.

    Aliases are textual candidates and may be shadowed. No call-graph claim.
    """
    encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
    tree = ast.parse(data.decode(encoding))
    imports, calls = [], []
    aliases = defaultdict(set)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                imports.append({"line": node.lineno, "module": item.name, "level": 0, "names": []})
                aliases[item.asname or item.name.split(".")[0]].add(item.name if item.asname else item.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            imports.append({"line": node.lineno, "module": node.module or "", "level": node.level,
                            "names": [a.name for a in node.names]})
            if node.level == 0:
                for item in node.names:
                    aliases[item.asname or item.name].add((node.module + "." if node.module else "") + item.name)
    known = {"__import__": 0, "importlib.import_module": 0,
             "importlib.machinery.SourcelessFileLoader": 1,
             "importlib.util.spec_from_file_location": 1, "runpy.run_path": 0}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        spelling = dotted(node.func)
        if not spelling:
            continue
        head, _, tail = spelling.partition(".")
        candidates = {spelling} | {alias + ("." + tail if tail else "") for alias in aliases[head]}
        for name in sorted(candidates & known.keys()):
            pos = known[name]
            value = node.args[pos] if len(node.args) > pos else None
            keyword = {"__import__": "name", "importlib.import_module": "name",
                       "importlib.machinery.SourcelessFileLoader": "path",
                       "importlib.util.spec_from_file_location": "location", "runpy.run_path": "path_name"}[name]
            if value is None:
                value = next((k.value for k in node.keywords if k.arg == keyword), None)
            literal = value.value if isinstance(value, ast.Constant) and isinstance(value.value, str) else None
            calls.append({"line": node.lineno, "callee_candidate": name, "spelling": spelling,
                          "literal": literal, "resolution": "literal" if literal is not None else "unresolved_expression"})
    return {"imports": imports, "calls": calls}


def inspect_archive(path, kind, expected_sha256=None, analyze_sources=True, native_dir=None, entries=(), graph_budget_seconds=1800):
    with tempfile.TemporaryDirectory() as scratch:
        return _inspect_archive(path, kind, expected_sha256, analyze_sources, native_dir, entries, Path(scratch), graph_budget_seconds)


def _inspect_archive(path, kind, expected_sha256, analyze_sources, native_dir, entries, scratch, graph_budget_seconds):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    actual = digest.hexdigest()
    if expected_sha256 and actual != expected_sha256:
        raise ValueError("artifact_checksum_mismatch")
    result = {"schema": SCHEMA, "artifact_sha256": actual, "kind": kind,
              "members": [], "errors": [], "source_analysis_requested": analyze_sources}
    roots = set()
    payloads = {}

    def visit(ordinal, raw, directory, regular, size, open_member):
        name = safe_path(raw)
        if name is None:
            result["errors"].append({"ordinal": ordinal, "error": "unsafe_path"})
            return
        if not directory:
            roots.add(name.split("/")[0] if "/" in name else None)
        if directory or not name.endswith((".py", ".pyc")):
            return
        if not regular:
            result["errors"].append({"ordinal": ordinal, "error": "non_regular_python_member"})
            return
        row = {"ordinal": ordinal, "raw_path": raw, "path": name, "size": size}
        result["members"].append(row)
        if name.endswith(".pyc"):
            try:
                payload = scratch / f"{ordinal}.pyc"
                digest = hashlib.sha256()
                actual_size = 0
                header = b""
                with open_member() as stream, payload.open("wb") as output:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        if len(header) < 4:
                            header += block[:4-len(header)]
                        actual_size += len(block)
                        digest.update(block)
                        output.write(block)
                if actual_size != size:
                    raise ValueError("bytecode_size_mismatch")
                row["sha256"] = digest.hexdigest()
                payloads[ordinal] = (header.hex(), str(payload))
            except Exception as exc:
                row["bytecode_facts"] = {"status": "unresolved", "error": type(exc).__name__ + ":" + str(exc)[:300]}
        if not name.endswith(".py") or not analyze_sources:
            return
        row["parse_status"] = "unresolved"
        try:
            with open_member() as stream:
                data = stream.read()
            if len(data) != size:
                raise ValueError("source_size_mismatch")
            row["sha256"] = hashlib.sha256(data).hexdigest()
            row["facts"] = source_facts(data)
            row["parse_status"] = "ok"
        except Exception as exc:
            row["parse_error"] = type(exc).__name__ + ":" + str(exc)[:300]

    try:
        if str(path).lower().endswith((".whl", ".zip")):
            with zipfile.ZipFile(path) as archive:
                for ordinal, item in enumerate(archive.infolist()):
                    def open_member():
                        return archive.open(item)
                    visit(ordinal, item.filename, item.is_dir(), (item.external_attr >> 16) & 0o170000 in (0, 0o100000), item.file_size, open_member)
        else:
            with tarfile.open(path, "r|*") as archive:
                for ordinal, item in enumerate(archive):
                    def open_member():
                        return archive.extractfile(item)
                    visit(ordinal, item.name, item.isdir(), item.isfile(), item.size, open_member)
                    archive.members.clear()
    except Exception as exc:
        result["errors"].append({"error": type(exc).__name__ + ":" + str(exc)[:300]})
    wrapper = next(iter(roots)) if len(roots) == 1 and None not in roots else None
    result["wrapper"] = wrapper if kind == "sdist" else None
    result["status"] = "partial" if result["errors"] else "ok"
    for row in result["members"]:
        row["projections"] = projections(row["path"], kind, result["wrapper"])
    if __package__:
        from .function_reachability import analyze_artifact
    else:  # Standalone module mounted in the disposable worker sandbox.
        from function_reachability import analyze_artifact
    result["function_reachability"] = analyze_artifact(result, payloads, native_dir, entries, graph_budget_seconds)
    return result


def source_index(companions):
    index = defaultdict(list)
    for companion_id, peer in companions:
        for member in peer.get("members", []):
            if not member["path"].endswith(".py"):
                continue
            for p, rule in member["projections"]:
                index[p].append({"artifact_id": companion_id, "artifact_sha256": peer["artifact_sha256"],
                    "ordinal": member["ordinal"], "raw_path": member["raw_path"], "projection": (p, rule)})
    return index


def match_sources(occurrence, subject, companions, index=None):
    keys = {source_path(p) for p, _ in projections(occurrence["path"], subject["kind"], subject.get("wrapper"))}
    index = source_index(companions) if index is None else index
    found = {}
    for key in sorted(keys):
        for row in index.get(key, []):
            identity = (row["artifact_id"], row["ordinal"])
            if identity not in found:
                found[identity] = {k: v for k, v in row.items() if k != "projection"}
                found[identity]["projections"] = []
            found[identity]["projections"].append(row["projection"])
    candidates = [found[k] for k in sorted(found)]
    incomplete = subject.get("status") != "ok" or any(p.get("status") != "ok" for _, p in companions)
    state = "ambiguous" if len(candidates) > 1 else "candidate" if candidates else "no_counterpart" if not companions else "unresolved" if incomplete or not keys else "no_candidate_under_policy"
    return {"status": state, "candidate_set_complete": not incomplete, "candidates": candidates}


def static_references(artifact, entries=(), view="source"):
    """Syntactic import graph only; source and bytecode views stay separate."""
    modules = defaultdict(list)
    sources = []
    for member in artifact.get("members", []):
        for path, rule in member["projections"]:
            name = module_name(source_path(path))
            if name:
                modules[name].append((member, path, rule))
                if member["path"].endswith(".py" if view == "source" else ".pyc"):
                    sources.append((name, member, source_path(path)))
    edges = defaultdict(set)
    witnesses, unresolved = [], []
    paths = defaultdict(list)
    for member in artifact.get("members", []):
        if member["path"].endswith(".pyc"):
            paths[member["path"]].append(member["ordinal"])
    for owner, member, path in sources:
        facts = member.get("facts", {}) if view == "source" else member.get("bytecode_facts", {})
        outcome = member.get("parse_status") if view == "source" else facts.get("status")
        if outcome != "ok":
            unresolved.append({"ordinal": member["ordinal"], "reason": outcome or "not_analyzed"})
            continue
        package = owner if path.endswith("/__init__.py") else owner.rpartition(".")[0]
        for imp in facts["imports"]:
            if imp["level"] is None:
                unresolved.append({"ordinal": member["ordinal"], "reason": "unknown_import_level", **imp})
                continue
            target = imp["module"]
            if imp["level"]:
                parts = package.split(".") if package else []
                if imp["level"] > len(parts):
                    unresolved.append({"ordinal": member["ordinal"], "line": imp["line"], "reason": "relative_import_outside_root"})
                    continue
                prefix = parts[:len(parts) - imp["level"] + 1]
                target = ".".join(prefix + ([target] if target else []))
            targets = {target} | {target + "." + n for n in imp["names"] if n != "*"}
            for candidate in sorted(targets):
                # Importing a submodule also references package initializers.
                prefixes = [".".join(candidate.split(".")[:i]) for i in range(1, len(candidate.split(".")) + 1)]
                for resolved in prefixes:
                    if resolved in modules:
                        edges[owner].add(resolved)
                        witnesses.append({"owner": owner, "target": resolved, "ordinal": member["ordinal"], "line": imp["line"], "offset": imp.get("offset"), "code_id": imp.get("code_id"), "kind": "syntactic_import", "view": view})
            if target not in modules or "*" in imp["names"]:
                unresolved.append({"ordinal": member["ordinal"], "line": imp["line"], "reason": "external_or_unresolved_import", "target": target})
        for call in facts["calls"]:
            if call["callee_candidate"] in {"__import__", "importlib.import_module"}:
                target = call["literal"]
                if target in modules:
                    edges[owner].add(target)
                    witnesses.append({"owner": owner, "target": target, "ordinal": member["ordinal"], "line": call["line"], "kind": "dynamic_import_literal_candidate"})
                else:
                    unresolved.append({"ordinal": member["ordinal"], **call, "reason": "dynamic_import_unresolved"})
            else:
                # Paths are interpreted only under archive-root and source-directory
                # candidate bases. No process working-directory assumption is made.
                literal = call["literal"]
                targets = set()
                if literal:
                    for raw in (literal, str(PurePosixPath(member["path"]).parent / literal)):
                        normalized = safe_path(raw)
                        if normalized:
                            targets.add(normalized)
                matched = sorted({ordinal for path in targets for ordinal in paths[path]})
                witnesses.append({"owner": owner, "ordinal": member["ordinal"], **call,
                                  "kind": "explicit_loader_reference_candidate", "target_ordinals": matched})
                if not matched:
                    unresolved.append({"ordinal": member["ordinal"], **call, "reason": "loader_target_unresolved"})
    reached, queue = set(), deque(e for e in entries if e in modules)
    while queue:
        node = queue.popleft()
        if node not in reached:
            reached.add(node)
            queue.extend(sorted(edges[node] - reached))
    rows = []
    by_module, by_ordinal = defaultdict(list), defaultdict(list)
    for index, witness in enumerate(witnesses):
        if witness.get("target"):
            by_module[witness["target"]].append(index)
        for ordinal in witness.get("target_ordinals", []):
            by_ordinal[ordinal].append(index)
    for member in artifact.get("members", []):
        if not member["path"].endswith(".pyc"):
            continue
        names = sorted({module_name(source_path(p)) for p, _ in member["projections"]} - {None})
        selected = set(by_ordinal[member["ordinal"]])
        for name in names:
            selected.update(by_module[name])
        references = [witnesses[i] for i in sorted(selected)]
        rows.append({"ordinal": member["ordinal"], "module_candidates": names,
                     "reference_status": "referenced_candidate" if references else "unresolved_no_observed_reference",
                     "reachability": "syntactic_import_path" if set(names) & reached else "unresolved",
                     "witnesses": references, "bytecode_body_status": member.get("bytecode_facts", {}).get("status", "not_decoded")})
    return {"engine": "python-ast-syntactic-import-v1" if view == "source" else "cpygraph-semantic-import-v1", "entries": list(entries),
            "missing_entries": sorted(set(entries) - modules.keys()), "occurrences": rows,
            "unresolved": unresolved, "source_parse_counts": dict(Counter(m.get("parse_status", "not_requested") for m in artifact.get("members", []) if m["path"].endswith(".py"))),
            "bytecode_decode_counts": dict(Counter(m.get("bytecode_facts", {}).get("status", "not_decoded") for m in artifact.get("members", []) if m["path"].endswith(".pyc"))),
            "limitations": ["Source syntax is not shipped-bytecode behavior.", "Imports include uncalled functions and conditional branches.", "Aliases and module paths are candidates; shadowing and installation are unresolved.", "Bytecode dynamic loader calls are unresolved; no runtime eligibility is asserted."]}


if __name__ == "__main__":
    import argparse
    import resource
    import sys
    # The sandbox mounts just these two reviewed Python modules, not the repo.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--kind", choices=("wheel", "sdist"), required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--native-dir")
    parser.add_argument("--entries-json", default="[]")
    parser.add_argument("--graph-budget-seconds", type=float, default=1800)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    print(json.dumps(inspect_archive(args.path, args.kind, args.sha256, native_dir=args.native_dir, entries=json.loads(args.entries_json), graph_budget_seconds=args.graph_budget_seconds), sort_keys=True))
