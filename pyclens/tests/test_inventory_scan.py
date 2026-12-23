import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
import warnings
import zipfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bytecode_exposure.inventory_scan import canonical_path, inventory
from scanner import scan_path


class InventoryTests(unittest.TestCase):
    def archive(self, entries):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "fixture.whl"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with zipfile.ZipFile(path, "w") as archive:
                for name, data in entries:
                    archive.writestr(name, data)
        return path

    def test_empty_cache_is_not_bytecode(self):
        path = self.archive([("pkg/__pycache__/", b"")])
        result = inventory(path)
        self.assertFalse(result["has_bytecode"])
        self.assertEqual(result["pycache_dirs"], 1)
        self.assertFalse(scan_path(path).has_bytecode)

    def test_duplicate_occurrences_are_preserved(self):
        path = self.archive([("a.pyc", b"aa\r\n"), ("a.pyc", b"bb\r\n")])
        result = inventory(path)
        self.assertEqual(result["pyc_files"], 2)
        self.assertEqual(result["source_less_pyc"], 2)
        self.assertEqual(result["duplicate_paths"], {"a.pyc": 2})
        self.assertNotEqual(*[r["sha256"] for r in result["pyc_occurrences"]])
        self.assertEqual(scan_path(path).source_less_pyc, 2)

    def test_duplicate_source_is_ambiguous(self):
        path = self.archive([("pkg/a.py", b""), ("pkg/a.py", b"x=1"), ("pkg/__pycache__/a.cpython-311.opt-1.pyc", b"aa\r\n")])
        result = inventory(path)
        self.assertEqual(result["ambiguous_source_pyc"], 1)
        self.assertEqual(result["source_less_pyc"], 0)

    def test_unsafe_paths_are_not_normalized_into_sources(self):
        self.assertIsNone(canonical_path("../a.py"))
        self.assertEqual(canonical_path(".hidden/a.py"), ".hidden/a.py")
        result = inventory(self.archive([("../a.py", b""), ("a.pyc", b"aa\r\n")]))
        self.assertEqual(result["status"], "partial_or_failed")
        self.assertEqual(result["pyc_occurrences"][0]["local_source_status"], "unknown")

    def test_invalid_archive_and_header(self):
        path = self.archive([("a.pyc", b"x")])
        self.assertEqual(inventory(path)["pyc_occurrences"][0]["header_status"], "invalid_or_truncated")
        path.write_bytes(b"not a zip")
        self.assertEqual(inventory(path)["status"], "partial_or_failed")

    def test_size_limit_is_explicit(self):
        path = self.archive([("a.pyc", b"aa\r\n")])
        with patch("bytecode_exposure.inventory_scan.MAX_PYC_BYTES", 3):
            result = inventory(path)
        self.assertEqual(result["status"], "partial_or_failed")
        self.assertEqual(result["pyc_occurrences"][0]["read_status"], "error")

    def test_member_crc_failure_is_preserved(self):
        path = self.archive([("a.pyc", b"unique-bytecode-content")])
        path.write_bytes(path.read_bytes().replace(b"unique-bytecode-content", b"broken-bytecode-content"))
        result = inventory(path)
        self.assertEqual(result["status"], "partial_or_failed")
        self.assertEqual(result["pyc_files"], 1)
        self.assertTrue(result["errors"])

    def test_tar_links_are_not_regular_source(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fixture.tar.gz"
            with tarfile.open(path, "w:gz") as archive:
                item = tarfile.TarInfo("a.py")
                item.type = tarfile.SYMTYPE
                item.linkname = "outside"
                archive.addfile(item)
                item = tarfile.TarInfo("a.pyc")
                item.size = 4
                archive.addfile(item, io.BytesIO(b"aa\r\n"))
            result = inventory(path)
            self.assertEqual(result["py_files"], 0)
            self.assertEqual(result["pyc_files"], 1)
            self.assertEqual(result["status"], "partial_or_failed")


if __name__ == "__main__":
    unittest.main()
