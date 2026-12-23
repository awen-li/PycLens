import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bytecode_exposure.function_reachability import analyze_artifact, traverse, run_graph


class FunctionReachabilityTests(unittest.TestCase):
    def graph(self):
        return {"schema": "pyclens-call-graph-v1", "status": "ok", "root_policy": "fixture",
                "call_graph_coverage": 2, "roots": [1], "nodes": [
                    {"id": 1, "member_ordinal": 0, "code_ordinal": 0, "kind": "module_initializer"},
                    {"id": 2, "member_ordinal": 1, "code_ordinal": 1, "kind": "callable_code", "qualname": "f"},
                    {"id": 3, "member_ordinal": 2, "code_ordinal": 1, "kind": "callable_code", "qualname": "f"}],
                "edges": [{"caller": 1, "target": 2, "site": 1}, {"caller": 2, "target": 2, "site": 2},
                          {"caller": 2, "target": None, "site": 3}], "decode_failures": []}

    def test_real_native_timeout_is_killed_and_reaped(self):
        # Authored executable fixture; never execute corpus code in tests.
        import os
        with tempfile.TemporaryDirectory() as temp:
            worker = Path(temp) / "slow-worker"
            pidfile = Path(temp) / "pid"
            worker.write_text(f"#!{sys.executable}\nimport os,time\nopen({str(pidfile)!r}, 'w').write(str(os.getpid()))\ntime.sleep(60)\n")
            worker.chmod(0o755)
            result = run_graph(worker, [], [], timeout_seconds=0.5)
            self.assertEqual(result["status"], "analysis_timeout")
            self.assertLess(result["elapsed_seconds"], 10)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(pidfile.read_text()), 0)

    def test_exhausted_budget_does_not_launch_a_worker(self):
        with patch("bytecode_exposure.function_reachability.subprocess.run") as run:
            self.assertEqual(run_graph("missing", [], [], 0)["status"], "analysis_timeout")
            run.assert_not_called()

    def test_invalid_budget_rejected(self):
        for budget in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                analyze_artifact({"members": []}, {}, None, graph_budget_seconds=budget)

    def test_recursion_unknown_calls_and_distinct_occurrence_identity(self):
        result = traverse(self.graph())
        self.assertEqual([r["reachability"] for r in result["functions"]], ["reachable", "unresolved_no_path"])
        self.assertEqual([r["local_key"] for r in result["functions"]], ["1:1", "2:1"])
        self.assertEqual(len(result["witness_forest"]), 1)
        self.assertEqual(len(result["unresolved_calls"]), 1)

    def test_eager_bodies_connect_calls_without_becoming_functions(self):
        graph = self.graph()
        graph["nodes"][1]["kind"] = "eager_body"
        graph["edges"].append({"caller": 2, "target": 3, "site": 4})
        result = traverse(graph)
        self.assertEqual(len(result["functions"]), 1)
        self.assertEqual(result["functions"][0]["reachability"], "reachable")

    def test_invalid_graph_is_not_empty_reachability(self):
        graph = self.graph()
        graph["edges"].append({"caller": 2, "target": 999})
        with self.assertRaisesRegex(ValueError, "missing code"):
            traverse(graph)
        graph = self.graph()
        graph["roots"] = [999]
        with self.assertRaisesRegex(ValueError, "roots"):
            traverse(graph)

    def test_duplicate_modules_are_not_arbitrarily_selected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "worker").write_bytes(b"control")
            (root / "registry.json").write_text(json.dumps({"magic": {"binary": "worker", "binary_sha256": hashlib.sha256(b"control").hexdigest()}}))
            artifact = {"members": [
                {"ordinal": 1, "path": "a.pyc", "projections": [("a.pyc", "wheel-root")]},
                {"ordinal": 2, "path": "__pycache__/a.cpython-312.pyc", "projections": [("__pycache__/a.cpython-312.pyc", "wheel-root")]}]}
            with patch("bytecode_exposure.function_reachability.run_graph", return_value={"status": "control_failure"}) as run:
                result = analyze_artifact(artifact, {1: ("magic", "/one.pyc"), 2: ("magic", "/two.pyc")}, root)
            modules = run.call_args.args[1]
            self.assertEqual([m["ordinal"] for m in modules], [1, 2])
            self.assertEqual(len({m["module"] for m in modules}), 2)
            self.assertNotIn("a", {m["module"] for m in modules})
            self.assertEqual([r["original_module"] for r in result["occurrences"]], ["a", "a"])


    def test_same_module_in_different_versions_uses_separate_workers(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            registry = {}
            for magic in ("version-a", "version-b"):
                (root / magic).write_bytes(magic.encode())
                registry[magic] = {"binary": magic, "binary_sha256": hashlib.sha256(magic.encode()).hexdigest()}
            (root / "registry.json").write_text(json.dumps(registry))
            artifact = {"members": [{"ordinal": i, "path": "a.pyc", "projections": [("a.pyc", "wheel-root")]} for i in (0, 1)]}
            with patch("bytecode_exposure.function_reachability.run_graph", return_value={"status": "analysis_timeout"}) as run, patch("bytecode_exposure.function_reachability.time.monotonic", side_effect=[0, 5, 12, 12]):
                result = analyze_artifact(artifact, {0: ("version-a", "/a.pyc"), 1: ("version-b", "/b.pyc")}, root, graph_budget_seconds=10)
            self.assertEqual([c.kwargs["timeout_seconds"] for c in run.call_args_list], [5, 0])
            self.assertTrue(all(r["status"] == "analysis_timeout" for r in result["occurrences"]))
            self.assertEqual([call.args[0].name for call in run.call_args_list], ["version-a", "version-b"])
            self.assertEqual([[m["ordinal"] for m in call.args[1]] for call in run.call_args_list], [[0], [1]])
            self.assertEqual(len(result["graphs"]), 2)


if __name__ == "__main__":
    unittest.main()
