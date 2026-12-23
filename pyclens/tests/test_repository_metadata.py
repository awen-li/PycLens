import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from collectors import CollectionConfig, PyPICollector, repository_candidates, verify_public_repository


class RepositoryMetadataTests(unittest.TestCase):
    def test_normalization_and_nested_gitlab(self):
        project = {"info": {"project_urls": {
            "Source": "https://github.com/org/repo.git",
            "Issues": "https://github.com/org/repo/issues",
            "GitLab": "https://gitlab.com/group/subgroup/repo/-/tree/main",
            "Invalid": "https://github.com.evil.test/org/repo",
        }}}
        candidates = repository_candidates(project)
        self.assertEqual([c["url"] for c in candidates], [
            "https://github.com/org/repo", "https://gitlab.com/group/subgroup/repo"])
        self.assertIn("group%2Fsubgroup%2Frepo", candidates[1]["api_url"])

    def test_missing_link(self):
        self.assertEqual(verify_public_repository({"info": {}}, 1)["status"], "no_supported_link")

    @patch("collectors.fetch_repository_json")
    def test_public_and_private(self, fetch):
        project = {"info": {"home_page": "https://github.com/org/repo"}}
        fetch.return_value = {"id": 1, "private": False, "full_name": "org/repo", "html_url": "https://github.com/org/repo"}
        self.assertEqual(verify_public_repository(project, 1)["status"], "verified_public")
        fetch.return_value["private"] = True
        self.assertEqual(verify_public_repository(project, 1)["status"], "not_verified")

    @patch("collectors.fetch_repository_json")
    def test_gitlab_public(self, fetch):
        fetch.return_value = {"id": 2, "visibility": "public", "path_with_namespace": "group/sub/repo", "web_url": "https://gitlab.com/group/sub/repo"}
        self.assertEqual(verify_public_repository({"info": {"home_page": "https://gitlab.com/group/sub/repo"}}, 1)["status"], "verified_public")

    @patch("collectors.fetch_repository_json")
    def test_rate_limit_is_unknown(self, fetch):
        fetch.side_effect = urllib.error.HTTPError("https://api.github.com", 403, "rate limited", {}, None)
        result = verify_public_repository({"info": {"home_page": "https://github.com/org/repo"}}, 1)
        self.assertEqual(result["status"], "unresolved")

    @patch("collectors.download_file")
    @patch("collectors.fetch_json")
    def test_missing_repository_does_not_exclude_artifacts(self, fetch, download):
        fetch.return_value = {"info": {"version": "1"}, "releases": {"1": [
            {"filename": "demo-1.tar.gz", "packagetype": "sdist", "url": "https://example.test/demo", "size": 4}
        ]}}
        def write(url, dest, timeout, size):
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"test")
        download.side_effect = write
        with tempfile.TemporaryDirectory() as temp:
            config = CollectionConfig(Path(temp), None, None, None, ("sdist",), 1, 1, 0, False, True, None, 1)
            collector = PyPICollector(config)
            records = collector.collect(["demo"])
            self.assertEqual(records[0].status, "downloaded")
            self.assertTrue(collector.has_repository_evidence("demo"))
            collector.collect(["demo"])
            self.assertEqual(download.call_count, 1)


if __name__ == "__main__":
    unittest.main()
