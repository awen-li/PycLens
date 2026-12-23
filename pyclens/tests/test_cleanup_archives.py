import contextlib
import csv
import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('cleanup_archives',Path(__file__).resolve().parents[1]/'scripts/cleanup_archives.py')
cleanup=importlib.util.module_from_spec(spec); spec.loader.exec_module(cleanup)


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.report=self.root/'report'; self.report.mkdir()
        self.work=self.root/'cleanup'
        (self.root/'sources/pypi').mkdir(parents=True); (self.root/'audit').mkdir()
        # Both-negative pair; bytecode and companion; incomplete and its partner;
        # isolated negative; different-version negative of a bytecode project.
        subjects=[('negative','1','a.whl','ok',0),('negative','1','a.tar.gz','ok',0),
                  ('positive','1','a.whl','ok',1),('positive','1','a.tar.gz','ok',0),
                  ('uncertain','1','a.whl','partial',0),('uncertain','1','a.tar.gz','ok',0),
                  ('single','1','a.whl','ok',0),('positive','2','a.whl','ok',0)]
        db=sqlite3.connect(self.report/'tables.sqlite')
        db.execute('CREATE TABLE artifacts(id INTEGER PRIMARY KEY,package TEXT,version TEXT,filename TEXT,kind TEXT,status TEXT,pyc INTEGER,py INTEGER,absent INTEGER,unknown INTEGER)')
        self.paths=[]
        with (self.root/'sources/pypi/manifest.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=['package','version','filename','url','sha256','size','local_path','status']); w.writeheader()
            for i,(pkg,version,name,status,pyc) in enumerate(subjects,1):
                p=self.root/'artifacts/pypi'/pkg/version/name; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(b'test archive')
                self.paths.append(p)
                w.writerow(dict(package=pkg,version=version,filename=name,url='https://example.org/'+name,sha256=cleanup.digest(p),size=p.stat().st_size,local_path='/old/location/'+name,status='downloaded'))
                db.execute('INSERT INTO artifacts VALUES (?,?,?,?,?,?,?,?,?,?)',(i,pkg,version,name,'wheel' if name.endswith('whl') else 'sdist',status,pyc,1,0,0))
        db.commit(); db.close()
        sha=cleanup.digest(self.root/'sources/pypi/manifest.csv')
        (self.report/'summary.json').write_text(json.dumps({'manifest_sha256':sha,'counts':{'artifacts':8}}))
        (self.report/'status.json').write_text('{"state":"finished"}')
        (self.root/'audit/status.json').write_text(json.dumps({'state':'finished','artifact_issues':0,'manifest_sha256':sha,'checked_artifacts':8,'manifest_unchanged':True}))
        for name in cleanup.EVIDENCE:
            if not (self.report/name).exists(): (self.report/name).write_text('fixture\n')

    def plan(self):
        with contextlib.redirect_stdout(io.StringIO()): cleanup.build_plan(self.root,self.report,self.work,2)

    def execute(self):
        with contextlib.redirect_stdout(io.StringIO()): cleanup.execute(self.root,self.work,2)

    def test_policy_execution_and_idempotent_resume(self):
        self.plan()
        p=json.loads((self.work/'plan.json').read_text()); self.assertEqual(p['removable_archives'],4)
        self.execute(); self.execute()
        self.assertEqual([p.exists() for p in self.paths],[False,False,True,True,True,True,False,False])
        self.assertTrue((self.work/'evidence/bytecode_analysis.csv').exists())
        self.assertEqual(json.loads((self.work/'completed.json').read_text())['deleted_archives'],4)

    def test_missing_protected_archive_blocks_all_deletion(self):
        self.plan(); self.paths[3].unlink()
        with self.assertRaisesRegex(ValueError,'Unrecorded missing'): self.execute()
        self.assertTrue(self.paths[0].exists())

    def test_changed_archive_blocks_all_deletion(self):
        self.plan(); self.paths[0].write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'changed since planning'): self.execute()
        self.assertTrue(self.paths[1].exists())

    def test_metadata_tampering_blocks_deletion(self):
        self.plan(); (self.work/'evidence/manifest.csv').write_text('tampered')
        with self.assertRaisesRegex(ValueError,'evidence changed'): self.execute()
        self.assertTrue(self.paths[0].exists())

    def test_resume_after_durable_intent_and_unlink(self):
        self.plan()
        with contextlib.redirect_stdout(io.StringIO()): cleanup.verify(self.root,self.work,2)
        with sqlite3.connect(self.work/'execution.sqlite') as db:
            db.execute('INSERT INTO deletion VALUES (1,"intent",0)')
        self.paths[0].unlink(); self.execute()
        self.assertFalse(self.paths[1].exists()); self.assertTrue(self.paths[2].exists())

    def test_symlink_parent_is_rejected(self):
        self.plan()
        parent=self.paths[0].parent; moved=parent.with_name('moved'); parent.rename(moved); parent.symlink_to(moved,target_is_directory=True)
        with self.assertRaises(OSError): self.execute()
        self.assertTrue((moved/'a.whl').exists())

    def test_traversal_rejected(self):
        for value in ('..','../escape','/absolute','a/b','a\\b'):
            with self.assertRaises(ValueError): cleanup.parts(value,'1','a.whl')

    def test_incomplete_checksum_audit_blocks_planning(self):
        audit=self.root/"audit/status.json"
        record=json.loads(audit.read_text()); record["checked_artifacts"]=7
        audit.write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError,"checksum audit required"): self.plan()

    def test_symlink_archive_root_is_rejected(self):
        self.plan()
        root=self.root/"artifacts"; moved=self.root/"moved-artifacts"
        root.rename(moved); root.symlink_to(moved,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,"symlink components"): self.execute()
        self.assertTrue((moved/"pypi/negative/1/a.whl").exists())

    def test_missing_inventory_fields_keep_entire_release(self):
        with sqlite3.connect(self.report/"tables.sqlite") as db:
            db.execute("UPDATE artifacts SET status=NULL,pyc=NULL,unknown=NULL WHERE id=1")
        self.plan()
        self.assertEqual(json.loads((self.work/"plan.json").read_text())["removable_archives"],2)
        self.execute()
        self.assertTrue(self.paths[0].exists()); self.assertTrue(self.paths[1].exists())

    def test_cannot_overwrite_plan(self):
        self.plan()
        with self.assertRaisesRegex(ValueError,'already exists'): self.plan()


if __name__=='__main__': unittest.main()
