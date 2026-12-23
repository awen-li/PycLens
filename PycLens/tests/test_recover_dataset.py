import argparse
import hashlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('recover_dataset', Path(__file__).resolve().parents[1] / 'scripts/recover_dataset.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.target = dict(task_id='abc', package='demo', version='1.0', filename='demo-1.0.whl',
                           local_path='artifacts/demo-1.0.whl', historical_sha256='')
        self.payload = b'benign fixture bytes; not an executable package'
        self.sha = hashlib.sha256(self.payload).hexdigest()
        self.file = dict(filename='demo-1.0.whl', url='https://files.pythonhosted.org/packages/demo-1.0.whl',
                         size=len(self.payload), digests={'sha256':self.sha})

    def test_exact_filename_no_fallback(self):
        result = m.resolve_target(self.target, {'urls':[self.file | {'filename':'demo-2.0.whl'}]})
        self.assertEqual(result['status'], 'unavailable')
        self.assertNotIn('url', result)

    def test_duplicate_exact_filename_is_ambiguous(self):
        self.assertEqual(m.resolve_target(self.target, {'urls':[self.file,self.file]})['status'], 'ambiguous')

    def test_current_digest_does_not_become_historical(self):
        result = m.resolve_target(self.target, {'urls':[self.file]})
        self.assertEqual(result['sha256'], self.sha)
        self.assertEqual(result['historical_sha256'], '')
        self.assertEqual(result['digest_source'], 'current_pypi_release_metadata')

    def test_original_manifest_is_authoritative(self):
        original = {'url':self.file['url'], 'size':str(len(self.payload)), 'sha256':self.sha}
        result = m.resolve_target(self.target, {'urls':[]}, original)
        self.assertEqual(result['historical_sha256'], self.sha)
        self.assertEqual(result['digest_source'], 'original_manifest')

    def test_unsafe_origin_rejected(self):
        with self.assertRaises(ValueError):
            m.resolve_target(self.target, {'urls':[self.file | {'url':'http://localhost/package'}]})

    def test_traversal_rejected(self):
        for value in ['../escape', '..', '/absolute', 'a\\b']:
            with self.assertRaises(ValueError): m.safe_segment(value)

    def test_download_verify_and_resume(self):
        row=m.resolve_target(self.target, {'urls':[self.file]})
        with tempfile.TemporaryDirectory() as tmp:
            args=argparse.Namespace(out=Path(tmp), timeout=1, retries=1)
            with patch.object(m, 'fetch', return_value=io.BytesIO(self.payload)) as fetch:
                result=m.download_one(row,args)
                self.assertEqual(result['status'],'downloaded_verified')
                self.assertEqual(m.download_one(row,args)['status'],'verified_existing')
                self.assertEqual(fetch.call_count,1)

    def test_bad_checksum_never_published(self):
        row=m.resolve_target(self.target, {'urls':[self.file]})
        with tempfile.TemporaryDirectory() as tmp:
            args=argparse.Namespace(out=Path(tmp), timeout=1, retries=1)
            with patch.object(m,'fetch',return_value=io.BytesIO(b'x'*len(self.payload))):
                self.assertEqual(m.download_one(row,args)['status'],'download_failed')
                self.assertFalse((Path(tmp)/row['local_path']).exists())

    def test_existing_conflict_preserved(self):
        row=m.resolve_target(self.target, {'urls':[self.file]})
        with tempfile.TemporaryDirectory() as tmp:
            args=argparse.Namespace(out=Path(tmp), timeout=1, retries=1)
            path=Path(tmp)/row['local_path'];path.parent.mkdir(parents=True);path.write_bytes(b'existing')
            self.assertEqual(m.download_one(row,args)['status'],'local_conflict')
            self.assertEqual(path.read_bytes(),b'existing')


if __name__=='__main__': unittest.main()
