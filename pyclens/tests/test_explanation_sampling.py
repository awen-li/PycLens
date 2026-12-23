import csv
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from source_consistency import coordinator, explanation_sampling


class ExplanationSamplingTests(unittest.TestCase):
    def test_weights_census_and_independent_blank_forms(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            path=root/'pairs.sqlite'
            db=sqlite3.connect(path)
            db.executescript(coordinator.SCHEMA)
            db.execute("INSERT INTO archives(id,project,version,filename,kind) VALUES(1,'p','1','p.whl','wheel')")
            for fid in range(1,6):
                db.execute("""INSERT INTO files(id,archive,ordinal,path,sha,magic,primary_opt,local_state)
                    VALUES(?,1,?,'__pycache__/f.pyc','bytecode','magic',0,'present')""",(fid,fid))
                for origin in ('same','other'):
                    cur=db.execute("""INSERT INTO links(file,origin,state,source_archive,source_path)
                        VALUES(?,?,'unique',1,'f.py')""",(fid,origin))
                    detail=dict.fromkeys(('signature','bindings','constants','instructions','branches','exceptions','stack'),0)
                    detail.update(strict=0,source_sha=origin if fid>3 else 'shared')
                    db.execute('INSERT INTO attempts VALUES(?,0,?,?)',(cur.lastrowid,'compared',json.dumps(detail)))
            db.commit()
            db.close()
            explanation_sampling.draw(path,root/'a','fixed-seed',2)
            explanation_sampling.draw(path,root/'b','fixed-seed',2)
            self.assertEqual((root/'a/design.csv').read_bytes(),(root/'b/design.csv').read_bytes())
            with (root/'a/design.csv').open() as f:
                rows=list(csv.DictReader(f))
            dominant=[r for r in rows if r['group']=='dominant_probability_pilot']
            rare=[r for r in rows if r['group']=='different_source_census']
            self.assertEqual(len(dominant),2)
            self.assertEqual({float(r['weight']) for r in dominant},{1.5})
            self.assertEqual(len(rare),2)
            self.assertEqual({float(r['probability']) for r in rare},{1.0})
            for person in ('A','B'):
                with (root/f'a/review_{person}.csv').open() as f:
                    reviews=list(csv.DictReader(f))
                self.assertEqual(len(reviews),4)
                self.assertTrue(all(not value for r in reviews for key,value in r.items() if key!='case'))


if __name__=='__main__':
    unittest.main()
