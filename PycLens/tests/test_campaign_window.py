from datetime import datetime, timezone
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from collect_campaign import project_as_of


class CampaignWindowTests(unittest.TestCase):
    def test_historical_version_and_inclusive_end_day(self):
        old = {"filename": "old.whl", "upload_time_iso_8601": "2026-07-25T23:59:59Z"}
        new = {"filename": "new.whl", "upload_time_iso_8601": "2026-07-26T00:00:00Z"}
        project = {"info": {"version": "3"}, "releases": {"1": [old, new], "2rc1": [old], "3": [new]}}
        result = project_as_of(project, datetime(2026, 7, 26, tzinfo=timezone.utc))
        self.assertEqual(result["info"]["version"], "1")
        self.assertEqual(result["releases"]["1"], [old])
        self.assertEqual(project["info"]["version"], "3")

    def test_no_historical_release(self):
        project = {"info": {"version": "1"}, "releases": {"1": [{"upload_time_iso_8601": "2026-08-01T00:00:00Z"}]}}
        result = project_as_of(project, datetime(2026, 7, 26, tzinfo=timezone.utc))
        self.assertEqual(result["info"]["version"], "")
        self.assertEqual(result["releases"], {})
