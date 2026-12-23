"""Regression checks for descriptive audits and generated measurement controls."""
import csv
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from source_consistency import coordinator, measurement_audit, measurement_controls, worker


class MeasurementAuditTests(unittest.TestCase):
    def test_nested_name_observations_remain_separate(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root/'pairs.sqlite'
            db = sqlite3.connect(path)
            db.executescript(coordinator.SCHEMA)
            db.executemany('INSERT INTO meta VALUES(?,?)', [
                ('manifest','control'), ('run',json.dumps({'worker_sha':hashlib.sha256(Path(worker.__file__).read_bytes()).hexdigest()}))])
            db.execute("INSERT INTO archives(id,project,version,filename,kind) VALUES(1,'control','1','control.whl','wheel')")
            for fid in (1,2):
                db.execute("INSERT INTO files(id,archive,ordinal,magic,primary_opt,local_state) VALUES(?,1,?,'control',0,'present')",(fid,fid))
                for origin in ('same','other'):
                    cur=db.execute("INSERT INTO links(file,origin,state,source_archive) VALUES(?,?,'unique',1)",(fid,origin))
                    detail=dict.fromkeys(measurement_audit.FIELDS,0)
                    detail.update(strict=0,imports=1,scopes=fid-1,source_sha='same-source',header_type='timestamp')
                    db.execute('INSERT INTO attempts VALUES(?,0,?,?)',(cur.lastrowid,'compared',json.dumps(detail)))
            db.commit()
            db.close()
            measurement_audit.audit(path,root/'audit')
            with (root/'audit/unchanged_source_differences.csv').open() as f:
                rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),2)
            self.assertEqual({r['nested_names_agree'] for r in rows},{'0','1'})
            self.assertEqual(sum(int(r['files']) for r in rows),2)
            self.assertTrue(json.loads((root/'audit/identity.json').read_text())['same_worker'])

    def test_extended_controls_leave_duplicate_identity_unresolved(self):
        rows=list(measurement_controls.extended_rows())
        self.assertEqual(len(rows),15)
        duplicate=[r for r in rows if r[2]=='duplicate_names']
        self.assertTrue(all(r[4]=='ambiguous' and r[5] is None for r in duplicate))

    def test_generated_position_shift_control(self):
        rows=list(measurement_controls.rows())
        self.assertEqual(len(rows),18)
        doc=next(r for r in rows if r[1:3]==[0,'module_docstring'])
        self.assertEqual(doc[5:7],[7,0])


if __name__=='__main__':
    unittest.main()
