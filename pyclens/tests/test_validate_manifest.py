import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_manifest import check_artifact, failure_category, metadata


class ValidationTests(unittest.TestCase):
    def test_file_and_independent_metadata_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "artifacts/pypi/demo/1/demo.whl"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"good")
            digest = hashlib.sha256(b"good").hexdigest()
            row = dict(package="demo", version="1", filename="demo.whl", local_path=str(path), size="4", sha256=digest, url="https://example.test/demo.whl")
            key = hashlib.sha256(b"demo").hexdigest()
            meta = root / "metadata" / key[:2] / (key + ".json")
            meta.parent.mkdir(parents=True)
            meta.write_text(json.dumps({"payload": {"releases": {"1": [dict(filename="demo.whl", size=4, digests={"sha256": digest}, url=row["url"])]}}}))
            self.assertEqual(check_artifact(root, row)[0], [])
            path.write_bytes(b"evil")
            self.assertIn("manifest_sha256_mismatch", check_artifact(root, row)[0])
            path.unlink()
            self.assertIn("missing_file", check_artifact(root, row)[0])
            metadata.cache_clear()

    def test_timeout_is_not_missing_resource(self):
        self.assertEqual(failure_category({"error": "HTTPError: HTTP Error 404: Not Found"}), "resource_unavailable")
        self.assertEqual(failure_category({"error": "TimeoutError: read timed out"}), "timeout")


if __name__ == "__main__":
    unittest.main()
