"""Synthetic reporting controls. No downloaded packages or native code are used."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bytecode_exposure.distribution_dimensions import build, rows, write, distribution, graph_counts


def graph():
    n = [(0,1,"module_initializer"),(1,2,"module_initializer"),(2,2,"eager_body"),
         (3,2,"callable_code"),(4,2,"callable_code"),(5,2,"callable_code")]
    return {"status":"ok","nodes":[dict(id=i, member_ordinal=o, kind=k) for i,o,k in n],
            "roots":[0,1,4],"edges":[dict(caller=i,target=j) for i,j in [(0,2),(2,3),(3,3),(1,3),(3,None)]]}


class TestReport(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        d=self.d=Path(t.name)
        self.dest=d/"result"
        with sqlite3.connect(d/"tables.sqlite") as db:
            db.execute("create table artifacts(id,package,version,filename,kind,status,pyc,py,absent,unknown)")
            db.executemany("insert into artifacts values(?,?,?,?,?,?,?,?,?,?)",[
                (1,"demo","1","a.whl","wheel","ok",2,1,1,0),
                (2,"demo","1","a.tar.gz","sdist","ok",0,2,0,0),
                (3,"other","1","b.whl","wheel","partial_or_failed",0,0,0,0)])
        (d/"summary.json").write_text(json.dumps(dict(counts=dict(artifacts=3,artifacts_with_pyc=1,
            pyc_files=2),projects=2,unique_readable_pyc_payloads=1)))
        self.occ = [[1,i,"a.whl",1,"ok",local,path,"sample"] for i,local,path in
                    [(1,"present","__pycache__/f.pyc"),(2,"absent","g.pyc")]]
        self.header="artifact_id ordinal filename version artifact_status local_source_status path sha256"
        write(d/"pyc_occurrences.csv",self.header,self.occ)
        write(d/"bytecode_analysis.csv","artifact_id ordinal path local_source_status cross_artifact_status candidate_set_complete reference_status bytecode_evidence_json artifact_sha256",
              [[1,o,p,s,"candidate","True","referenced_candidate",json.dumps(dict(status="analyzed",magic="m",
                reachable_functions=0 if o==1 else 2,functions=[] if o==1 else [1,2,3])),"hash"]
               for _,o,_,_,_,s,p,_ in self.occ])
        (d/"artifact_coverage.jsonl").write_text(json.dumps(dict(artifact_id=1,artifact_sha256="hash",
                bytecode=dict(graphs=[dict(magic="m",graph=graph())])))+"\n")

    def test_inventory(self):
        build(self.d,self.dest)
        a=list(rows(self.dest/"inventory.csv"))[0]
        self.assertEqual(a["projects"],"2")
        self.assertEqual(a["upper_pct"],"66.666667")
        p={(x["endpoint"],x["wheel"],x["sdist"]):x["releases"] for x in rows(self.dest/"release_pairs.csv")}
        self.assertEqual(p["pyc","yes","no"],"1")
        self.assertEqual(p["absent","unresolved","unavailable"],"1")
        self.assertEqual(list(rows(self.dest/"payloads.csv"))[0]["local_states"],"absent+present")
        self.assertNotIn("reached_functions",list(rows(self.dest/"dimensions.csv"))[0])

    def test_graph(self):
        build(self.d,self.dest,corrected_graphs=True)
        a=next(x for x in rows(self.dest/"dimensions.csv") if x["dimension"]=="overall" and x["local"]=="absent")
        self.assertEqual([a[k] for k in ("callable_objects","reached_functions","from_present_initializers",
                                         "declared_only","artifacts_in_mixed_graph")],["3","2","1","1","1"])

    def test_no_self_origin(self):
        g=graph()
        g["edges"]=g["edges"][1:]
        self.assertEqual(graph_counts(g,{1:"present",2:"absent"})[2]["present_init"],0)

    def test_invalid_input(self):
        write(self.d/"pyc_occurrences.csv",self.header,self.occ*2)
        with self.assertRaises(ValueError):
            build(self.d,self.dest)
        self.assertFalse(self.dest.exists())

    def test_stale_graph(self):
        p=self.d/"artifact_coverage.jsonl"
        p.write_text(p.read_text().replace('"hash"','"old"'))
        with self.assertRaises(ValueError):
            build(self.d,self.dest,corrected_graphs=True)
        self.assertFalse(self.dest.exists())

    def test_single_candidate_under_incomplete_search_is_not_unique(self):
        p=self.d/"bytecode_analysis.csv"
        p.write_text(p.read_text().replace(",True,", ",False,"))
        build(self.d,self.dest,corrected_graphs=True)
        row=next(r for r in rows(self.dest/"dimensions.csv")
                 if r["dimension"]=="companion_outcome" and r["local"]=="absent")
        self.assertEqual(row["stratum"], "single_candidate_in_incomplete_search")
        gap=next(rows(self.dest/"gap_artifacts.csv"))
        self.assertEqual(gap["complete_search"], "0")
        self.assertEqual(gap["unique_in_complete_search"], "0")

    def test_changed_reachable_total_rejects_publication(self):
        p=self.d/"artifact_coverage.jsonl"
        record=json.loads(p.read_text())
        record["bytecode"]["graphs"][0]["graph"]["roots"]=[0,1]
        p.write_text(json.dumps(record)+"\n")
        with self.assertRaisesRegex(ValueError,"callable total mismatch"):
            build(self.d,self.dest,corrected_graphs=True)
        self.assertFalse(self.dest.exists())

    def test_no_overwrite(self):
        self.dest.mkdir()
        with self.assertRaises(FileExistsError):
            build(self.d,self.dest)

    def test_quantile(self):
        self.assertEqual(distribution([0,1,2,100])[:7],[3,103,34.33333,2,100,100,100])
        self.assertIsNone(distribution([])[2])


if __name__=="__main__":
    unittest.main()
