"""Read only a completed SQLite database in the PycLens RQ2 kit schema. No archive processing."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse,csv,hashlib,json,sqlite3
FIELDS='signature bindings constants instructions branches exceptions stack'.split()

def save(out,name,cols,rows):
    with (out/(name+'.csv')).open('w',encoding='utf-8',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(cols.split())
        writer.writerows(rows)

def audit(path,out):
    db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA query_only=ON')
    db.execute('BEGIN')
    meta=dict(db.execute('SELECT key,value FROM meta'))
    run=json.loads(meta.get('run','{}'))
    actual=run.get('worker_sha')
    reference=hashlib.sha256(Path(__file__).with_name('worker.py').read_bytes()).hexdigest()
    if db.execute("SELECT count(*) FROM outcomes WHERE state='unique' AND status IS NULL").fetchone()[0]:
        raise ValueError('Incomplete primary outcomes. Finish collection first.')
    count=db.execute('SELECT count(*) FROM files').fetchone()[0]
    if count==0 or db.execute('SELECT count(*) FROM outcomes').fetchone()[0]!=2*count:
        raise ValueError('Expected a nonempty inventory with two searches per file.')
    out.mkdir(parents=True,exist_ok=False)
    def export(name,sql):
        cursor=db.execute(sql)
        save(out,name,' '.join(x[0] for x in cursor.description),cursor)
    export('overlap',"""SELECT a.local_state, a.state AS same_plan,b.state AS other_plan,
        coalesce(a.strict,'unknown') AS same_agrees,coalesce(b.strict,'unknown') AS other_agrees,
        CASE WHEN a.source_sha IS NULL OR b.source_sha IS NULL THEN 'unknown'
             WHEN a.source_sha=b.source_sha THEN 'identical' ELSE 'different' END AS source_bytes,
        count(*) AS files,count(DISTINCT a.archive) AS archives,count(DISTINCT a.project) AS projects
        FROM outcomes a JOIN outcomes b USING(file) WHERE a.origin='same' AND b.origin='other'
        GROUP BY 1,2,3,4,5,6 ORDER BY 1,2,3,4,5,6""")
    export('which_other_files',"""SELECT a.file,a.archive,a.ordinal,a.local_state,a.state AS same_plan,
        b.source_archive,b.status,b.strict AS other_agrees FROM outcomes a JOIN outcomes b USING(file)
        WHERE a.origin='same' AND b.origin='other' AND a.state<>'unique' AND b.state='unique'
        ORDER BY a.file""")
    export('two_sources',"""SELECT a.file,a.archive,a.ordinal,b.source_archive,a.link AS same_link,
        b.link AS other_link,a.strict AS same_agrees,b.strict AS other_agrees
        FROM outcomes a JOIN outcomes b USING(file) WHERE a.origin='same' AND b.origin='other'
        AND a.source_sha<>b.source_sha AND a.strict IS NOT NULL AND b.strict IS NOT NULL
        ORDER BY a.file""")
    export('archive_coverage',"""WITH a AS (SELECT origin,archive,kind,count(*) AS files,
        sum(state='unique') AS planned,count(strict) AS compared,
        sum(CASE WHEN strict=0 THEN 1 ELSE 0 END) AS diff FROM outcomes GROUP BY 1,2,3)
        SELECT origin,kind,count(*) AS total,sum(compared>0) AS at_least_one_compared,
        sum(diff>0) AS at_least_one_differs,sum(compared=files) AS all_compared,
        sum(compared=files AND diff=0) AS all_compared_all_agree,
        sum(compared=files AND diff>0 AND diff<files) AS all_compared_mixed,
        sum(diff=files) AS all_compared_all_differ,
        sum(compared<files AND diff>0) AS partial_with_difference FROM a GROUP BY 1,2 ORDER BY 1,2""")
    export('unchanged_source_differences',"""SELECT a.kind,a.magic,
        coalesce(json_extract(a.detail,'$.header_type'),'unknown') AS cache_type,
        coalesce(json_extract(a.detail,'$.hash_match'),'unknown') AS source_hash_agrees,
        coalesce(json_extract(a.detail,'$.imports'),'unknown') AS imports_agree,
        coalesce(json_extract(a.detail,'$.scopes'),'unknown') AS nested_names_agree,
        count(*) AS files,count(DISTINCT a.archive) AS archives,count(DISTINCT a.project) AS projects
        FROM outcomes a JOIN outcomes b USING(file) WHERE a.origin='same' AND b.origin='other'
        AND a.source_sha=b.source_sha AND a.strict=0 AND b.strict=0
        GROUP BY 1,2,3,4,5,6 ORDER BY 1,2,3,4,5,6""")
    summary=Counter()
    markers=Counter()
    with (out/'recheck.csv').open('w',newline='') as stream:
        w=csv.writer(stream)
        w.writerow('file link origin archive ordinal flagged_properties missing_slot_examples unavailable_examples'.split())
        for r in db.execute("SELECT file,link,origin,archive,ordinal,strict,detail FROM outcomes WHERE strict=0"):
            d=json.loads(r['detail'])
            if any(d.get(k) not in (0,1) for k in FIELDS):
                raise ValueError('Different property schema or incomplete structural flags.')
            flags=[k for k in FIELDS if d[k]==0]
            if not flags: raise ValueError('Inconsistent strict outcome.')
            ev=d.get('evidence') or {}
            seen=missing=0
            for k in flags:
                e=ev.get(k) if isinstance(ev,dict) else None
                if not isinstance(e,list) or len(e)!=4:
                    label='witness_unavailable'
                elif e[2] is None or e[3] is None:
                    label='key_missing_on_one_side'
                    missing+=1
                    seen+=1
                else:
                    label='key_present_both_sides'
                    seen+=1
                markers[r['origin'],k,label]+=1
            state='one_sided_key_seen' if missing else 'incomplete_witness' if seen<len(flags) else 'no_one_sided_key_in_examples'
            summary[r['origin'],len(flags),state,d.get('imports'),d.get('scopes')]+=1
            if len(flags)==7 or missing:
                w.writerow([r[k] for k in ('file','link','origin','archive','ordinal')]+[len(flags),missing,len(flags)-seen])
    save(out,'first_witness','origin property first_example pairs',((*k,n) for k,n in sorted(markers.items())))
    save(out,'disagreement_profile','origin n_properties evidence imports_agree names_agree pairs',
         ((*k,n) for k,n in sorted(summary.items(),key=lambda x:str(x[0]))))
    (out/'identity.json').write_text(json.dumps(dict(files=count,manifest=meta.get('manifest'),
        recorded_worker_sha=actual,control_worker_sha=reference,same_worker=(actual==reference if actual else None),
        differences=sum(summary.values())),indent=2)+'\n')
    db.close()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    audit(args.db,args.out)
