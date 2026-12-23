"""Reconcile the manuscript and export additional descriptive tables from a PycLens RQ2 database.

Python 3.10+. Uses no archive bytes. The optional database is opened read-only.
"""
from collections import Counter,defaultdict
from pathlib import Path
import argparse,csv,json,sqlite3

ROOT=Path(__file__).resolve().parent
FIELDS='constants instructions bindings branches signature stack exceptions'.split()


def paper():
    # Main-tosem(1).pdf, Tables 11 and 13 and the '223 candidates' paragraph.
    # Tuple positions are planned, compared, matches and mismatches.
    local=(199820,183908,162044,21864)
    other=(122411,113979,99999,13980)
    identical=(99799,0,0,13901)
    different=(17,21,3,25)
    joint=tuple(x+y for x,y in zip(identical,different))
    shared=sum(joint)
    planned_both=shared+682+7730
    missing=31000
    assert local[1]==sum(local[2:]) and other[1]==sum(other[2:])
    assert local[0]+other[0]==322231
    assert 322231-local[1]-other[1]==sum([22583,1101,393,151,60,27,25,2,2])==24344
    assert (153+21711,126+13854)==(local[3],other[3])
    n=230936
    eligible=local[0]+other[0]-planned_both
    comparable=local[1]+other[1]-shared
    matches=local[2]+other[2]-joint[0]
    assert (matches,comparable-matches,eligible-comparable,n-eligible)==(162227,21894,15932,30883)
    # Files with no local plan extend beyond the subset without any local match.
    companion_only=other[0]-planned_both
    comp=other[1]-shared
    agree=other[2]-joint[0]-joint[2]
    assert (companion_only-223,comp-205,agree-180)==(10,8,0)
    assert matches-local[2]==agree+joint[2]==183
    assert n-comparable==46815 and missing==31000
    with (ROOT/'Figure3_Data.csv').open() as stream:
        rows=list(csv.DictReader(stream))
    for key,total,den in [('same',98644,local[3]),('other',63766,other[3])]:
        assert len(rows)==7 and sum(int(r[key+'_differences']) for r in rows)==total
        for r in rows:
            assert int(r[key+'_total'])==den
            assert round(100*int(r[key+'_differences'])/den,4)==float(r[key+'_percent'])
    return dict(files=n,planned_either=eligible,comparable_either=comparable,
                reproduced=matches,only_differences=comparable-matches,
                planned_unresolved=eligible-comparable,no_plan=n-eligible,
                planned_both=planned_both,compared_both=shared,both_match=joint[0],
                only_local_match=joint[1],only_other_match=joint[2],both_differ=joint[3],
                different_bytes_compared=sum(different),different_bytes_switch=24,
                both_compared_identical=sum(identical),same_planned=local[0],same_compared=local[1],
                same_matched=local[2],other_planned=other[0],other_compared=other[1],other_matched=other[2],
                other_only_plan=companion_only,other_only_compared=comp,other_only_matched=agree,
                no_local_source_other_plan=223,no_local_source_other_compared=205,no_local_source_other_matched=180,
                extra_other_matches=matches-local[2],same_property_flags=98644,other_property_flags=63766)


def save(out,name,headers,rows):
    with (out/(name+'.csv')).open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f)
        w.writerow(headers.split())
        w.writerows(rows)


def audit(file,out):
    db=sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA query_only=ON')
    db.execute('BEGIN')
    meta=dict(db.execute('SELECT key,value FROM meta'))
    profiles=json.loads(meta.get('run','{}')).get('profiles',{})
    if db.execute("SELECT count(*) FROM outcomes WHERE state='unique' AND status IS NULL").fetchone()[0]:
        raise ValueError('Finish collecting the primary outcomes first.')
    def query(name,q):
        it=db.execute(q)
        save(out,name,' '.join(c[0] for c in it.description),it)
    query('link_reconciliation',"""SELECT s.local_state,s.state AS local_plan,p.state AS other_plan,
        coalesce(s.status,'not_planned') AS local_status,coalesce(p.status,'not_planned') AS other_status,
        p.strict AS other_match,count(*) AS files FROM outcomes s JOIN outcomes p ON s.file=p.file
        WHERE s.origin='same' AND p.origin='other' GROUP BY 1,2,3,4,5,6 ORDER BY 1,2,3,4,5,6""")
    query('archive_breadth',"""WITH a AS (SELECT origin,archive,kind,project,count(*) AS files,
        sum(state='unique') AS planned,count(strict) AS compared,sum(CASE WHEN strict=0 THEN 1 ELSE 0 END) AS diff
        FROM outcomes GROUP BY origin,archive,kind,project)
        SELECT origin,kind,count(*) AS archives,sum(planned>0) AS with_plan,sum(compared>0) AS with_result,
        sum(diff>0) AS with_difference,sum(compared>0 AND diff=compared) AS all_compared_differ,
        sum(diff>0 AND diff<compared) AS mixed_results,sum(compared=files) AS complete_coverage,
        sum(diff=files) AS all_files_differ FROM a GROUP BY 1,2 ORDER BY 1,2""")
    query('paired_cases',"""SELECT a.file,a.archive,a.ordinal,b.source_archive,a.strict AS same_agrees,
        b.strict AS other_agrees,a.link AS local_link,b.link AS other_link FROM outcomes a JOIN outcomes b ON a.file=b.file
        WHERE a.origin='same' AND b.origin='other' AND a.strict IS NOT NULL AND b.strict IS NOT NULL
        AND a.source_sha<>b.source_sha ORDER BY 1""")
    query('other_only_cases',"""SELECT s.file,s.archive,s.ordinal,s.local_state,s.state AS same_search,
        p.source_archive,p.status,p.strict AS other_agrees FROM outcomes s JOIN outcomes p ON s.file=p.file
        WHERE s.origin='same' AND p.origin='other' AND s.state<>'unique' AND p.state='unique' ORDER BY 1""")
    query('property_effects',"""SELECT origin,coalesce(strict,'unknown') AS structure_agrees,
        coalesce(json_extract(detail,'$.imports'),'unknown') AS static_imports_agree,
        coalesce(json_extract(detail,'$.scopes'),'unknown') AS nested_names_agree,
        count(*) AS pairs,count(DISTINCT archive) AS archives,count(DISTINCT project) AS projects
        FROM outcomes WHERE state='unique' GROUP BY 1,2,3,4 ORDER BY 1,2,3,4""")
    query('header_evidence',"""SELECT origin,coalesce(json_extract(detail,'$.header_type'),'unknown') AS mode,
        coalesce(json_extract(detail,'$.hash_match'),'unknown') AS hash_agrees,
        coalesce(strict,'unknown') AS structure_agrees,count(*) AS pairs,
        count(DISTINCT archive) AS archives,count(DISTINCT project) AS projects FROM outcomes
        WHERE state='unique' GROUP BY 1,2,3,4 ORDER BY 1,2,3,4""")
    query('dual_agreement',"""SELECT CASE WHEN a.source_sha IS NULL OR b.source_sha IS NULL THEN 'unknown'
        WHEN a.source_sha=b.source_sha THEN 'identical' ELSE 'different' END AS bytes,
        coalesce(a.strict,'unknown') AS same_agrees,coalesce(b.strict,'unknown') AS other_agrees,
        count(*) AS files,count(DISTINCT a.archive) AS archives,count(DISTINCT a.project) AS projects
        FROM outcomes a JOIN outcomes b ON a.file=b.file WHERE a.origin='same' AND b.origin='other'
        AND a.state='unique' AND b.state='unique' GROUP BY 1,2,3 ORDER BY 1,2,3""")
    counts=Counter()
    cross=db.execute("""SELECT a.state AS l,b.state AS p,a.strict AS x,b.strict AS y,a.local_state AS old,
        a.source_sha AS h,b.source_sha AS k FROM outcomes a JOIN outcomes b ON a.file=b.file
        WHERE a.origin='same' AND b.origin='other'""")
    for r in cross:
        l,p,x,y,old,h,k=r
        counts['files']+=1
        a=l=='unique'
        b=p=='unique'
        u=x is not None
        v=y is not None
        assert (not u or a) and (not v or b)
        counts['planned_either']+=a or b
        counts['comparable_either']+=u or v
        counts['reproduced']+=1 in (x,y)
        counts['only_differences']+=(u or v) and 1 not in (x,y)
        counts['planned_unresolved']+=(a or b) and not (u or v)
        counts['no_plan']+=not (a or b)
        counts['planned_both']+=a and b
        counts['compared_both']+=u and v
        counts['extra_other_matches']+=y==1 and x!=1
        if u and v:
            counts[{(1,1):'both_match',(1,0):'only_local_match',(0,1):'only_other_match',(0,0):'both_differ'}[x,y]]+=1
            if h is not None and k is not None:
                if h!=k:
                    counts['different_bytes_compared']+=1
                    counts['different_bytes_switch']+=x!=y
                else:
                    counts['both_compared_identical']+=1
        for prefix,planned,comp,match in [('same',a,u,x),('other',b,v,y)]:
            counts[prefix+'_planned']+=planned
            counts[prefix+'_compared']+=comp
            counts[prefix+'_matched']+=match==1
        for prefix,cond in [('other_only',b and not a),('no_local_source_other',b and old=='absent')]:
            counts[prefix+'_plan']+=cond
            counts[prefix+'_compared']+=cond and v
            counts[prefix+'_matched']+=cond and y==1
    assert counts['files']==db.execute('SELECT count(*) FROM files').fetchone()[0]
    assert counts['files']==sum(counts[x] for x in ['reproduced','only_differences','planned_unresolved','no_plan'])
    combos=Counter()
    strata=defaultdict(Counter)
    for r in db.execute("SELECT origin,kind,magic,strict,detail FROM outcomes WHERE state='unique'"):
        origin,kind,magic,strict,raw=r
        version=profiles.get(magic,{}).get('version','unmapped').split()[0]
        for group in [(origin,kind,version,magic),(origin,kind,'all','all')]:
            g=strata[group]
            g['planned']+=1
            g['compared']+=strict is not None
            g['differ']+=strict==0
        if strict is None:continue
        d=json.loads(raw)
        assert all(d.get(k) in (0,1) for k in FIELDS)
        changed=[k for k in FIELDS if d[k]==0]
        assert (not changed)==(strict==1)
        counts[origin+'_property_flags']+=len(changed)
        if strict==0:combos[origin,len(changed),'+'.join(changed)]+=1
    save(out,'component_combinations','origin changed_properties combination pairs',
         ((*k,v) for k,v in combos.most_common()))
    save(out,'format_version','origin kind version magic planned comparable differ coverage difference_rate',
         ((*k,c['planned'],c['compared'],c['differ'],c['compared']/c['planned'],
           c['differ']/c['compared'] if c['compared'] else '') for k,c in sorted(strata.items())))
    db.close()
    return counts


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--check-paper',action='store_true')
    a=p.parse_args()
    expected=paper()
    if not a.db:
        if a.check_paper:p.error('--check-paper requires --db')
        print(json.dumps(expected,indent=2))
    else:
        if not a.out:p.error('Use --out NEW_DIRECTORY')
        a.out.mkdir(parents=True,exist_ok=False)
        actual=audit(a.db,a.out)
        save(a.out,'manuscript_check','metric manuscript database equal',
             ((k,n,actual[k],n==actual[k]) for k,n in expected.items()))
        print('Files:',actual['files'])
        if a.check_paper and any(actual[k]!=n for k,n in expected.items()):
            raise SystemExit('Database differs from paper. Inspect manuscript_check.csv.')
