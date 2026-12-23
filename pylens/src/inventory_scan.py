"""Bounded archive inventory. Never import or deserialize corpus code."""
from collections import Counter
import hashlib
from pathlib import Path
import tarfile
import zipfile

MAX_MEMBERS = 200_000
MAX_PYC_BYTES = 16 * 1024 * 1024


def canonical_path(raw):
    name = raw.replace("\\", "/")
    while name.startswith("./"):
        name = name[2:]
    if name.startswith("/") or ".." in name.split("/"):
        return None
    return name.rstrip("/")


def source_candidates(name):
    parts = name.split("/")
    if len(parts) >= 2 and parts[-2] == "__pycache__":
        stem = parts[-1][:-4]
        # Only recognized tagged-cache layouts imply a parent source candidate.
        for marker in (".cpython-", ".pypy-"):
            if marker in stem:
                return ["/".join(parts[:-2] + [stem.split(marker)[0] + ".py"])]
    return [name[:-1]]


def inventory(path):
    result = {"schema": "rq1-inventory-v1", "input": str(path), "status": "ok",
              "files_total": 0, "py_files": 0, "pyc_files": 0, "pycache_dirs": 0,
              "source_less_pyc": 0, "ambiguous_source_pyc": 0, "errors": [], "pyc_occurrences": []}
    names = Counter()
    sources = Counter()
    caches = set()
    def visit(ordinal, raw, is_directory, is_regular, size, read):
        if ordinal >= MAX_MEMBERS:
            raise ValueError("member_limit_exceeded")
        name = canonical_path(raw)
        result["files_total"] += 1
        if name is None:
            result["errors"].append({"ordinal": ordinal, "path": raw, "error": "unsafe_path"})
            return
        names[name] += 1
        parts = name.split("/")
        for i, part in enumerate(parts if is_directory else parts[:-1]):
            if part == "__pycache__":
                caches.add("/".join(parts[:i+1]))
        if is_directory:
            return
        if not is_regular:
            if name.endswith((".py", ".pyc")):
                result["errors"].append({"ordinal": ordinal, "path": raw, "error": "non_regular_python_member"})
            return
        if name.endswith(".py"):
            result["py_files"] += 1
            sources[name] += 1
        if not name.endswith(".pyc"):
            return
        result["pyc_files"] += 1
        occurrence = {"ordinal": ordinal, "raw_path": raw, "path": name, "size": size,
                      "sha256": None, "header_hex": None, "read_status": "ok"}
        result["pyc_occurrences"].append(occurrence)
        try:
            if size > MAX_PYC_BYTES:
                raise ValueError("pyc_size_limit_exceeded")
            data = read(MAX_PYC_BYTES + 1)
            if len(data) != size or len(data) > MAX_PYC_BYTES:
                raise ValueError("pyc_size_mismatch_or_limit")
            occurrence.update(sha256=hashlib.sha256(data).hexdigest(), header_hex=data[:16].hex())
            if len(data) < 4 or data[2:4] != b"\r\n":
                occurrence["header_status"] = "invalid_or_truncated"
            else:
                occurrence["header_status"] = "uninterpreted"
        except Exception as exc:
            occurrence["read_status"] = "error"
            result["errors"].append({"ordinal": ordinal, "path": raw, "error": f"{type(exc).__name__}:{exc}"})
    try:
        if str(path).lower().endswith((".whl", ".zip")):
            with zipfile.ZipFile(path) as archive:
                for ordinal, item in enumerate(archive.infolist()):
                    def read(limit):
                        with archive.open(item) as stream:
                            return stream.read(limit)
                    mode = (item.external_attr >> 16) & 0o170000
                    visit(ordinal, item.filename, item.is_dir(), mode in (0, 0o100000), item.file_size, read)
        else:
            with tarfile.open(path, mode="r|*") as archive:
                for ordinal, item in enumerate(archive):
                    def read(limit):
                        with archive.extractfile(item) as stream:
                            return stream.read(limit)
                    visit(ordinal, item.name, item.isdir(), item.isfile(), item.size, read)
                    archive.members.clear()
    except Exception as exc:
        result["errors"].append({"error": f"archive_error:{type(exc).__name__}:{exc}"})
        result["status"] = "partial_or_failed"
    complete = result["status"] == "ok" and not result["errors"]
    for occurrence in result["pyc_occurrences"]:
        candidates = source_candidates(occurrence["path"])
        matches = {name: sources[name] for name in candidates if sources[name]}
        count = sum(matches.values())
        occurrence["local_source_candidates"] = matches
        occurrence["local_source_status"] = "ambiguous" if count > 1 else "present" if count else "absent" if complete else "unknown"
        result["source_less_pyc"] += occurrence["local_source_status"] == "absent"
        result["ambiguous_source_pyc"] += count > 1
    result["duplicate_paths"] = {name: count for name, count in names.items() if count > 1}
    result["pycache_dirs"] = len(caches)
    result["has_bytecode"] = result["pyc_files"] > 0
    if result["errors"]:
        result["status"] = "partial_or_failed"
    return result
