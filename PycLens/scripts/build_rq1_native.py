#!/usr/bin/env python3
"""Build the internal CPyGraph worker from PycLens's pinned submodule."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_worker(root, python, build, out, workers):
    info = json.loads(subprocess.check_output([python, "-I", "-c",
        "import json,sys,sysconfig; print(json.dumps(dict(version='%s.%s'%sys.version_info[:2], "
        "stdlib=sysconfig.get_path('stdlib'), libdir=sysconfig.get_config_var('LIBDIR'), "
        "library=sysconfig.get_config_var('LDLIBRARY'))))"], text=True))
    version = info["version"]
    if not (root / "third_party/CPyGraph/cpygraph/bytecode/adapters" / ("python" + version.replace(".", ""))).is_dir():
        raise ValueError(f"No pinned CPyGraph adapter for {version}")
    runtime = out / ("runtime-" + version)
    runtime.mkdir()
    stdlib = runtime / "lib" / ("python" + version)
    shutil.copytree(info["stdlib"], stdlib,
                    ignore=shutil.ignore_patterns("site-packages", "dist-packages", "__pycache__", "test", "tests"))
    for library in Path(info["libdir"]).glob("libpython" + version + ".so*"):
        shutil.copy2(library, runtime / "lib" / library.name)
    if not (runtime / "lib" / info["library"]).exists():
        raise ValueError(f"Shared CPython library missing for {version}")
    build = build / ("cpython-" + version)
    subprocess.run(["cmake", "-S", str(root / "native"), "-B", str(build),
                    "-DPython3_EXECUTABLE=" + python, "-DCMAKE_BUILD_TYPE=Release",
                    "-DCMAKE_BUILD_RPATH=$ORIGIN/runtime-" + version + "/lib"], check=True)
    subprocess.run(["cmake", "--build", str(build), "--target", "rq1-native", "-j", str(workers)], check=True)
    binary = out / ("rq1-native-" + version)
    shutil.copy2(build / "rq1-native", binary)
    description = json.loads(subprocess.check_output([str(binary), "--describe"], text=True))
    if description["python"].split(".")[:2] != version.split("."):
        raise ValueError("Built worker does not match the requested CPython minor")
    cpygraph = root / "third_party/CPyGraph"
    description.update(binary=binary.name, binary_sha256=digest(binary), graph_schema="pyclens-call-graph-v1",
        runtime_files_sha256={str(p.relative_to(out)): digest(p) for p in sorted(runtime.rglob("*")) if p.is_file()},
        worker_sources_sha256={p.name: digest(p) for p in sorted((root / "native").iterdir()) if p.is_file()},
        cpygraph_static_library_sha256=digest(build / "cpygraph/libcpygraph.a"),
        cpygraph_revision=subprocess.check_output(["git", "-C", str(cpygraph), "rev-parse", "HEAD"], text=True).strip(),
        cpygraph_worktree_status=subprocess.check_output(["git", "-C", str(cpygraph), "status", "--porcelain"], text=True))
    return description


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=root / ".work-tmp/native-build")
    parser.add_argument("--python", action="append", help="Matching interpreter; repeat for a version matrix")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    out, build = args.out_dir.resolve(), args.build.resolve()
    if out.exists():
        raise SystemExit("Native bundle already exists; choose a new output directory")
    cpygraph = root / "third_party/CPyGraph"
    if not (cpygraph / "CMakeLists.txt").exists():
        raise SystemExit("Initialize the pinned submodule with git submodule update --init --recursive")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".native-build-", dir=out.parent) as temp:
        staging = Path(temp) / "bundle"
        staging.mkdir()
        registry = {}
        for python in args.python or ["/usr/bin/python3"]:
            description = build_worker(root, python, build, staging, args.workers)
            if description["magic"] in registry:
                raise ValueError("Duplicate runtime magic")
            registry[description["magic"]] = description
        (staging / "registry.json").write_text(json.dumps(registry, indent=2) + "\n")
        staging.rename(out)
    print(json.dumps({key: value["python"] for key, value in registry.items()}, indent=2))


if __name__ == "__main__":
    main()
