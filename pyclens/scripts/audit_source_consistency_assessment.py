#!/usr/bin/env python3
"""Check supplied assessment arithmetic against frozen RQ2 measurements."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sqlite3


def read(path):
    with path.open(newline='') as f: return list(csv.DictReader(f))


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def audit(primary, supplemental, imported, exports, out):
    previous=json.loads((exports/'audit.json').read_text())
    assert digest(primary)==previous['primary_sha']
    assert digest(supplemental)==previous['supplemental_sha']
    propnames={'Instructions':'instructions','Constants':'constants','Names and bindings':'bindings',
               'Jump targets':'branches','Stack size':'stack','Signatures':'signature','Exception handling':'exceptions'}
    origins={'Same archive':'same','Other archive':'other'}
    lookup={(r['origin'],r['property']):r for r in read(exports/'properties.csv') if r['strict_agrees']=='0'}
    checked=read(imported/'Table13_checked.csv')
    assert len(checked)==14
    for r in checked:
        actual=lookup[origins[r['source']],propnames[r['property']]]
        for author,ours in (('positional_flag','original_flagged'),('change_complete','changed_complete'),
                            ('change_partial','changed_partial'),('agreement_complete','unchanged_complete'),('unresolved','unresolved')):
            assert int(r[author])==int(actual[ours]),(r['source'],r['property'],author)
        change=int(actual['changed_complete'])+int(actual['changed_partial'])
        total=sum(int(actual[k]) for k in ('changed_complete','changed_partial','unchanged_complete','unresolved'))
        assert change==int(r['change_total']) and total==int(r['differing_pairs'])
        assert abs(float(r['pct_change_observed'])-100*change/total)<0.000051
        assert abs(float(r['pct_unresolved'])-100*int(actual['unresolved'])/total)<0.000051
    tr=read(exports/'transitions.csv')
    for r in read(imported/'Instruction_transitions.csv'):
        counts=Counter()
        for x in tr:
            if (x['origin']==origins[r['origin']] and x['strict_agrees']=='0' and x['property']=='instructions'
                    and x['original_agrees']==('0' if r['instruction_flag']=='yes' else '1')):
                counts[x['new_state']]+=int(x['pairs'])
        assert counts['changed_complete']+counts['changed_partial']==int(r['change_observed'])
        assert counts['unchanged_complete']==int(r['complete_agreement'])
        assert counts['unresolved']==int(r['unresolved'])
        assert sum(counts.values())==int(r['total'])
    db=sqlite3.connect(supplemental.resolve().as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    matching=[dict(r) for r in db.execute('''SELECT origin,json_extract(detail,'$.original.strict') AS strict_agrees,
        count(*) AS pairs,sum(json_extract(detail,'$.unmatched_groups')>0) AS incomplete_alignment
        FROM results WHERE status='compared' GROUP BY 1,2''')]
    newly_changed=db.execute('''SELECT count(*) FROM results r WHERE json_extract(detail,'$.original.strict')=1
        AND EXISTS(SELECT 1 FROM json_each(r.detail,'$.properties') p
            WHERE json_extract(p.value,'$.state') IN ('changed_complete','changed_partial'))''').fetchone()[0]
    assert newly_changed==0
    db.close()
    db=sqlite3.connect(primary.resolve().as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    coverage=[dict(r) for r in db.execute('''WITH a AS (SELECT archive,kind,count(*) AS files,
        count(strict) AS compared,sum(CASE WHEN strict=0 THEN 1 ELSE 0 END) AS different
        FROM outcomes WHERE origin='same' GROUP BY archive,kind)
        SELECT kind,sum(compared=files) AS fully_compared,
        sum(compared=files AND different=0) AS all_agree,
        sum(compared=files AND different>0 AND different<files) AS mixed,
        sum(different=files) AS all_differ,
        sum(different=files AND files=1) AS single_file_all_differ,
        sum(compared<files AND different>0) AS partial_with_difference FROM a GROUP BY kind''')]
    assert sum(r['fully_compared'] for r in coverage)==4954
    assert sum(r['all_agree'] for r in coverage)==2927
    assert sum(r['mixed'] for r in coverage)==1691
    assert sum(r['all_differ'] for r in coverage)==336
    reconciliation=[dict(r) for r in db.execute('''SELECT a.local_state,a.state AS same_plan,b.state AS other_plan,
        b.status AS other_status,count(*) AS files FROM outcomes a JOIN outcomes b ON a.file=b.file
        WHERE a.origin='same' AND b.origin='other' AND a.local_state='present' AND a.state<>'unique'
        GROUP BY 1,2,3,4''')]
    assert sum(r['files'] for r in reconciliation)==113
    assert sum(r['files'] for r in reconciliation if r['other_plan']=='unique')==10
    assert all(r['same_plan']=='incomplete' for r in reconciliation)
    db.close()
    result=dict(checked_property_rows=len(checked),checked_transition_rows=4,matching=matching,
                initially_agreeing_pairs_with_new_change=newly_changed,archive_coverage=coverage,
                present_but_ineligible=reconciliation)
    out.mkdir(parents=True,exist_ok=False)
    for name,rows in (('matching_coverage',matching),('archive_coverage',coverage),('link_reconciliation',reconciliation)):
        with (out/(name+'.csv')).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    result['generator_sha']=digest(Path(__file__))
    result['primary_sha']=previous['primary_sha']
    result['supplemental_sha']=previous['supplemental_sha']
    result['input_hashes']={str(p):digest(p) for p in
        [imported/'Table13_checked.csv',imported/'Instruction_transitions.csv',
         exports/'properties.csv',exports/'transitions.csv']}
    (out/'audit.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('primary','supplemental','imported','exports','out'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();audit(a.primary,a.supplemental,a.imported,a.exports,a.out)
