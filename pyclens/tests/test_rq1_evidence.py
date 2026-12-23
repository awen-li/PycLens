import hashlib
import io
import json
import shutil
import subprocess
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
import warnings
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bytecode_exposure.artifact_evidence import inspect_archive, match_sources, source_facts, static_references, safe_path


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def test_standalone_worker_imports(self):
        from bytecode_exposure import artifact_evidence, function_reachability
        for module in (artifact_evidence, function_reachability):
            shutil.copyfile(module.__file__, self.root / Path(module.__file__).name)
        archive = self.root / "demo.whl"
        with zipfile.ZipFile(archive, "w") as stream:
            stream.writestr("pkg/m.pyc", b"fake")
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        result = subprocess.run([sys.executable, "-I", "-B",
            str(self.root / "artifact_evidence.py"), str(archive),
            "--kind", "wheel", "--sha256", digest],
            capture_output=True, text=True, check=True, timeout=30)
        evidence = json.loads(result.stdout)
        self.assertEqual(evidence["artifact_sha256"], digest)
        self.assertIn("function_reachability", evidence)

    def wheel(self, members, filename="demo.whl"):
        path = self.root / filename
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(path, "w") as archive:
                for name, data in members:
                    archive.writestr(name, data)
        return inspect_archive(path, "wheel")

    def sdist(self, members):
        path = self.root / "demo.tar.gz"
        with tarfile.open(path, "w:gz") as archive:
            for name, data in members:
                data = data.encode()
                info = tarfile.TarInfo(name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
        return inspect_archive(path, "sdist")

    def test_relocated_source_and_duplicate_occurrences(self):
        wheel = self.wheel([("demo.data/purelib/pkg/__pycache__/m.cpython-312.pyc", b"fake")])
        sdist = self.sdist([("demo-1/src/pkg/m.py", "pass"), ("demo-1/src/pkg/m.py", "different=1")])
        result = match_sources(wheel["members"][0], wheel, [(2, sdist)])
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual([r["ordinal"] for r in result["candidates"]], [0, 1])
        self.assertEqual(result["candidates"][0]["projections"], [("pkg/m.py", "sdist-src-candidate")])

    def test_no_arbitrary_suffix_matching(self):
        wheel = self.wheel([("pkg/m.pyc", b"fake")])
        sdist = self.sdist([("demo-1/vendor/pkg/m.py", "pass")])
        self.assertEqual(match_sources(wheel["members"][0], wheel, [(2, sdist)])["status"], "no_candidate_under_policy")
        sdist["status"] = "partial"
        self.assertEqual(match_sources(wheel["members"][0], wheel, [(2, sdist)])["status"], "unresolved")
        self.assertEqual(match_sources(wheel["members"][0], wheel, [])["status"], "no_counterpart")

    def test_source_graph_witnesses_and_explicit_loaders(self):
        artifact = self.wheel([
            ("pkg/__init__.py", "from . import a\n"),
            ("pkg/a.py", "import pkg.b\nfrom importlib.machinery import SourcelessFileLoader as L\nL('hidden', 'hidden.pyc')\n"),
            ("pkg/a.pyc", b"fake"), ("pkg/b.pyc", b"fake"), ("pkg/hidden.pyc", b"fake")])
        report = static_references(artifact, ["pkg"])
        rows = {row["ordinal"]: row for row in report["occurrences"]}
        self.assertEqual(rows[3]["reachability"], "syntactic_import_path")
        self.assertEqual(rows[4]["reference_status"], "referenced_candidate")
        self.assertEqual(rows[4]["reachability"], "unresolved")
        self.assertEqual(rows[3]["witnesses"][0]["line"], 1)
        self.assertTrue(all(row["reachability"] == "unresolved" for row in static_references(artifact)["occurrences"]))

    def test_parse_failures_and_dynamic_targets_remain_unresolved(self):
        artifact = self.wheel([("bad.py", "this is not valid !"), ("main.py", "import importlib\nimportlib.import_module(name)\n"), ("target.pyc", b"fake")])
        result = static_references(artifact, ["missing"])
        self.assertEqual(result["source_parse_counts"], {"unresolved": 1, "ok": 1})
        self.assertEqual(result["missing_entries"], ["missing"])
        self.assertEqual(result["occurrences"][0]["reference_status"], "unresolved_no_observed_reference")
        self.assertTrue(any(r["reason"] == "dynamic_import_unresolved" for r in result["unresolved"]))

    def test_source_encoding_and_shadowing_are_candidates(self):
        facts = source_facts(b"# coding: latin-1\nx = '\xe9'\nfrom importlib import import_module as f\nf = other\nf('pkg')\n")
        self.assertEqual(facts["calls"][0]["callee_candidate"], "importlib.import_module")
        self.assertEqual(facts["calls"][0]["literal"], "pkg")

    def test_unsafe_paths_and_checksums(self):
        artifact = self.wheel([("../evil.py", "pass"), ("okay.py", "pass")])
        self.assertEqual(artifact["status"], "partial")
        for value in ("../a", "/a", "C:/a", "a//b"):
            self.assertIsNone(safe_path(value))
        with self.assertRaisesRegex(ValueError, "checksum"):
            inspect_archive(self.root / "demo.whl", "wheel", "wrong")

    def test_bytecode_view_does_not_borrow_source_imports(self):
        artifact = self.wheel([("main.py", "import target"), ("main.pyc", b"fake"), ("target.pyc", b"fake")])
        self.assertEqual(static_references(artifact, ["main"])["occurrences"][1]["reachability"], "syntactic_import_path")
        native = static_references(artifact, ["main"], view="bytecode")
        self.assertEqual(native["occurrences"][1]["reachability"], "unresolved")
        artifact["members"][1]["bytecode_facts"] = {"status": "ok", "imports": [{"module": "target", "level": 0, "names": [], "line": None, "offset": 6, "code_id": 1}], "calls": []}
        native = static_references(artifact, ["main"], view="bytecode")
        self.assertEqual(native["occurrences"][1]["reachability"], "syntactic_import_path")
        self.assertEqual(native["occurrences"][1]["witnesses"][0]["offset"], 6)


if __name__ == "__main__":
    unittest.main()
