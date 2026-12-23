"""Trusted controls only. Optional integration uses the repository's RQ1 exporters."""
import csv
import hashlib
import importlib.util
import io
import json
import marshal
from pathlib import Path
import shutil
import sqlite3
import sys
import tarfile
import tempfile
import unittest
import warnings
import zipfile
import zlib

from source_consistency import coordinator as rq2, worker

SRC = b'def f(x):\n    import os\n    return x + 1\n'
OTHER = SRC.replace(b'import os', b'import sys')
OPT = b'assert False\nx = 42\n'
MAGIC = importlib.util.MAGIC_NUMBER


def pyc(src, opt=0):
    return MAGIC + (3).to_bytes(4,'little') + importlib.util.source_hash(src) + marshal.dumps(
        compile(src, 'elsewhere.py', 'exec', dont_inherit=True, optimize=opt))


class Comparisons(unittest.TestCase):
    def test_nested(self):
        x = worker.evaluate(pyc(SRC), SRC, 0, 0)[0]
        self.assertEqual((x['strict'],x['locations'],x['imports'],x['hash_match']),(1,0,1,1))

    def test_import(self):
        x = worker.evaluate(pyc(SRC), OTHER, 0, 0)[0]
        self.assertEqual((x['strict'],x['imports'],x['hash_match'],x['scopes']),(0,0,0,1))
        self.assertIn('imports',x['evidence'])

    def test_comments(self):
        x = worker.evaluate(pyc(SRC),b'# comment\n'+SRC,0,0)[0]
        self.assertEqual((x['strict'],x['hash_match']),(1,0))

    def test_constant(self):
        x = worker.evaluate(pyc(SRC),SRC.replace(b'+ 1',b'+ 2'),0,0)[0]
        self.assertEqual((x['strict'],x['constants'],x['imports']),(0,0,1))
        self.assertNotEqual(worker.constant(True),worker.constant(1))
        self.assertNotEqual(worker.constant(-0.0),worker.constant(0.0))

    def test_alternate(self):
        self.assertEqual([x['strict'] for x in worker.evaluate(pyc(OPT,1),OPT,0,0)],[0,1,1])
        self.assertEqual(rq2.opt_hint('__pycache__/x.cpython-311.opt-2.pyc')[0],2)

    def test_rejection(self):
        for data,reason in [(b'x','invalid_header'),(pyc(SRC)+b'!','reference_error'),
                            (MAGIC+b'\xff'*12,'unsupported_header')]:
            self.assertEqual(worker.evaluate(data,SRC,0,0)[0]['status'],reason)
        self.assertEqual(worker.evaluate(pyc(SRC),b'def :',0,0)[0]['status'],'compile_error')

    def test_timestamp(self):
        p = MAGIC+b'\x00'*8+len(SRC).to_bytes(4,'little')+pyc(SRC)[16:]
        x = worker.evaluate(p,SRC,0,0)[0]
        self.assertEqual((x['hash_match'],x['size_match'],x['strict']),(None,1,1))

    def test_exception(self):
        src = b'try:\n    from .mod import x\nexcept KeyError:\n    pass\n'
        x = worker.evaluate(pyc(src),src,0,0)[0]
        self.assertEqual((x['exceptions'],x['imports'],x['strict']),(1,1,1))

    def test_changed_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/'test.whl'
            f.write_bytes(b'unrelated')
            with self.assertRaisesRegex(ValueError,'archive_digest_changed'):
                worker.select(f,{'digest':'wrong','zip':True},{},True)

    def test_wrong_ordinal(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/'test.whl'
            with zipfile.ZipFile(f,'w') as z:
                z.writestr('pkg/a.py', SRC)
                z.writestr('pkg/b.py', OTHER)
            request = worker.select(f,{'digest':rq2.digest(f),'zip':True},{1:'pkg/a.py'},False)
            self.assertEqual(request[1],'ordinal_path_conflict')

    def test_multiplicity(self):
        src = b'import os\n'
        x = worker.evaluate(pyc(src),src+src,0,0)[0]
        self.assertEqual(x['imports'],0)

    def test_signature(self):
        src = b'def f(x, /): return x\n'
        x = worker.evaluate(pyc(src),src.replace(b', /',b''),0,0)[0]
        self.assertEqual((x['signature'],x['strict']),(0,0))

    def test_nonexecution(self):
        src = b'raise RuntimeError("never execute")\n'
        self.assertEqual(worker.evaluate(pyc(src),src,0,0)[0]['strict'],1)


def generate(root):
    # Imports are delayed to let controls run outside a PycLens checkout.
    from bytecode_exposure import inventory_scan, artifact_evidence, source_correspondence, distribution_statistics
    inv = root/'rq1-inventory'
    inv.mkdir()
    wheel = root/'example.whl'
    source = root/'example.tar.gz'
    with warnings.catch_warnings():
        warnings.simplefilter('ignore',UserWarning)
        with zipfile.ZipFile(wheel,'w') as z:
            for name,data in [('m.pyc',pyc(SRC)),('m.py',OTHER),('extra.pyc',pyc(SRC)),
                              ('dup.pyc',pyc(SRC)),('dup.py',SRC),('dup.py',SRC),
                              ('bad.pyc',pyc(SRC)),('bad.py',b'def :'),
                              ('opt.pyc',pyc(OPT,1)),('opt.py',OPT),
                              ('old.pyc',b'\x00\x01\r\n'+pyc(SRC)[4:]),('old.py',SRC),
                              ('t.pyc',pyc(SRC)),('t.py',SRC),
                              ('unpaired.pyc',pyc(SRC))]:
                z.writestr('pkg/'+name,data)
    with tarfile.open(source,'w:gz') as t:
        for name in ('m','extra','t'):
            x = tarfile.TarInfo('example-1/src/pkg/'+name+'.py')
            x.size=len(SRC)
            t.addfile(x,io.BytesIO(SRC))
    db = sqlite3.connect(inv/'inventory.sqlite')
    db.execute('CREATE TABLE plan(id INTEGER PRIMARY KEY,package,version,filename,path,sha256,status,result)')
    tasks = sqlite3.connect(':memory:')
    tasks.execute('CREATE TABLE tasks(id INTEGER PRIMARY KEY,package,version,filename,kind,sha256,positive,result)')
    counts = dict(py_files=0,pyc_files=0,source_less_pyc=0,ambiguous_source_pyc=0,artifacts_with_pyc=0)
    for i,(file,kind) in enumerate(((wheel,'wheel'),(source,'sdist')),1):
        h = rq2.digest(file)
        original = inventory_scan.inventory(file)
        for k in counts:
            counts[k]+= original[k] if k!='artifacts_with_pyc' else int(original['has_bytecode'])
        db.execute('INSERT INTO plan VALUES(?,?,?,?,?,?,?,?)',(i,'Demo_Pkg','1',file.name,str(file),h,
                   original['status'],zlib.compress(json.dumps(original).encode())))
        evidence = artifact_evidence.inspect_archive(file,kind,h)
        tasks.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?)',(i,'demo-pkg','1',file.name,kind,h,
                      original['has_bytecode'],zlib.compress(json.dumps(evidence).encode())))
    db.commit()
    (inv/'settings.json').write_text(json.dumps({'manifest_sha256':hashlib.sha256(b'control').hexdigest()}))
    (inv/'status.json').write_text(json.dumps(dict(state='finished',planned=2,processed=2,
            status_counts={'ok':2},totals=counts)))
    distribution_statistics.generate_statistics(root)
    stats = root/'rq1-statistics'
    source_correspondence.export_report(tasks,db,stats,[])
    (stats/'occurrences.csv').rename(stats/'bytecode_analysis.csv')
    tasks.close()
    db.close()
    return stats


@unittest.skipUnless(importlib.util.find_spec('bytecode_exposure.source_correspondence'),'set PYTHONPATH to the PycLens src directory')
class Integration(unittest.TestCase):
    def test_archive_relocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stats = generate(root)
            target = root / 'relocated'
            rq2.plan(root, stats, root/'relocated.db', target)
            db = rq2.open_db(root/'relocated.db')
            for row in db.execute('SELECT * FROM archives'):
                self.assertEqual(Path(row['path']), target/'Demo_Pkg'/'1'/row['filename'])
                self.assertEqual(Path(row['original_path']), root/row['filename'])
                self.assertEqual(row['digest'], rq2.digest(Path(row['original_path'])))
            db.close()

    def test_full(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stats = generate(root)
            plan = root/'plan.db'
            rq2.plan(root,stats,plan)
            db = rq2.open_db(plan)
            # The only direct subprocess calls are scoped to these freshly generated controls.
            def fixture(p,job,paths):
                self.assertTrue(all(v.parent==root for v in paths))
                cmd = [sys.executable,'-I','-S','-B',str(rq2.HERE/'worker.py'),str(paths[0]),str(paths[-1])]
                return rq2.invoke(cmd,job)
            profiles = [rq2.profile(sys.executable)]
            rq2.run(db,profiles,fixture,limit=1)
            rq2.report(db,root/'partial')
            self.assertGreater(rq2.read_json(root/'partial/run.json')['pending'],0)
            db.commit()
            with self.assertRaisesRegex(ValueError,'settings changed'):
                rq2.run(db,[dict(profiles[0],sha='modified')],fixture)
            rq2.run(db,profiles,fixture)
            rq2.run(db,profiles,fixture)
            rq2.report(db,root/'report')
            def result(name,origin):
                return db.execute('SELECT * FROM outcomes WHERE path=? AND origin=?',('pkg/'+name+'.pyc',origin)).fetchone()
            self.assertEqual(result('dup','same')['state'],'ambiguous')
            self.assertEqual(result('old','same')['status'],'no_runtime')
            self.assertEqual(result('bad','same')['status'],'compile_error')
            self.assertEqual(result('extra','same')['state'],'absent')
            self.assertEqual(result('extra','other')['strict'],1)
            self.assertEqual(result('m','other')['strict'],1)
            self.assertEqual(result('m','same')['strict'],0)
            self.assertEqual(result('t','same')['strict'],1)
            self.assertEqual(result('t','other')['strict'],1)
            self.assertEqual(result('opt','same')['strict'],0)
            self.assertEqual(db.execute('SELECT count(*) FROM links').fetchone()[0],16)
            self.assertEqual(db.execute('SELECT count(*) FROM attempts').fetchone()[0],22)
            self.assertEqual(rq2.read_json(root/'report/run.json')['pending'],0)
            self.assertIn('alternate_only',(root/'report/optimization.csv').read_text())
            with (root/'report/properties.csv').open() as f:
                table = {r['origin']:r for r in csv.DictReader(f) if r['property']=='strict' and r['stratum']=='all'}
            self.assertEqual([table['same'][k] for k in ('planned','comparable','agree','unknown')],['5','3','1','2'])
            self.assertEqual(table['other']['agree'],'3')
            self.assertEqual(rq2.read_json(root/'report/run.json')['archives_referenced'],2)
            db.commit()
            from source_consistency import review_sampling as sample_review
            for name in ('sample1','sample2'):
                sample_review.draw(db,root/name,'seed',1)
            sql = (rq2.HERE/'checks.sql').read_text()
            for query in sql.strip().rstrip(';').split(';'):
                db.execute(query).fetchall()
            self.assertEqual((root/'sample1/design.csv').read_bytes(),(root/'sample2/design.csv').read_bytes())
            with (root/'sample1/design.csv').open() as stream:
                self.assertAlmostEqual(sum(float(r['weight']) for r in csv.DictReader(stream)),8)
            db.close()


if __name__=='__main__':
    unittest.main(verbosity=2)
