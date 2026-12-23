#!/usr/bin/env python3
"""Verify the completed supplemental comparison and export manuscript evidence."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import sqlite3

FIELDS = ('signature','bindings','constants','instructions','branches','exceptions','stack')
STATES = ('changed_complete','changed_partial','unchanged_complete','unresolved')

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def csvwrite(path,header,rows):
    with path.open('w',newline='') as f:
        w=csv.writer(f); w.writerow(header); w.writerows(rows)

def prepare(primary,run,out):
    identity=json.loads((run/'identity.json').read_text())
    summary=json.loads((run/'summary.json').read_text())
    assert digest(primary)==identity['input_sha'], 'primary evidence changed'
    assert summary['completed_pairs']==summary['target_pairs']==297887
    assert summary['status']=={'compared':297887}
    for name,sha in identity['files'].items():
        assert digest(run/'code'/name)==sha, 'frozen code changed'
    db=sqlite3.connect((run/'results.sqlite').resolve().as_uri()+'?mode=ro',uri=True)
    db.execute('ATTACH DATABASE ? AS baseline',(primary.resolve().as_uri()+'?mode=ro',))
    assert db.execute('PRAGMA quick_check').fetchone()[0]=='ok'
    assert db.execute('SELECT count(*) FROM results').fetchone()[0]==297887
    totals=defaultdict(Counter); states=Counter(); flags=Counter(); transitions=Counter(); imports=Counter()
    query='''SELECT r.origin,r.status,r.detail,t.detail FROM results r
      JOIN baseline.links l ON l.id=r.link JOIN baseline.files f ON f.id=l.file
      JOIN baseline.attempts t ON t.link=r.link AND t.opt=f.primary_opt
      WHERE t.status='compared' AND r.origin=l.origin'''
    rows=0
    for origin,status,raw,baseline in db.execute(query):
        rows+=1
        r,b=json.loads(raw),json.loads(baseline)
        assert status=='compared'
        assert r['source_sha']==b['source_sha']
        assert all(value==b.get(k) for k,value in r['original'].items())
        totals[origin]['compared']+=1
        totals[origin]['shifted']+=int(r['shifted_sites']>0)
        totals[origin]['incomplete_alignment']+=int(r['unmatched_groups']>0)
        strict=r['original']['strict']
        totals[origin]['different']+=int(strict==0)
        for field,prop in r['properties'].items():
            assert prop['state'] in STATES
            states[origin,strict,field,prop['state']]+=1
            flags[origin,strict,field]+=int(r['original'][field]==0)
            transitions[origin,strict,field,r['original'][field],prop['state']]+=1
        im=r['imports']
        imports[origin,strict,im['name_level_set'],im['name_level_multiset'],im['scoped_multiset']]+=1
    assert rows==297887
    assert totals['same']['compared']==183908 and totals['other']['compared']==113979
    assert totals['same']['different']==21864 and totals['other']['different']==13980
    for origin in totals:
        for field in FIELDS:
            assert sum(states[origin,0,field,s] for s in STATES)==totals[origin]['different']
    out.mkdir(parents=True,exist_ok=False)
    csvwrite(out/'properties.csv',['origin','strict_agrees','property','original_flagged',*STATES],
             ([o,strict,f,flags[o,strict,f],*[states[o,strict,f,s] for s in STATES]]
              for o in ('same','other') for strict in (0,1) for f in FIELDS))
    csvwrite(out/'transitions.csv',['origin','strict_agrees','property','original_agrees','new_state','pairs'],
             ((*k,v) for k,v in sorted(transitions.items())))
    csvwrite(out/'imports.csv',['origin','strict_agrees','name_level_set_agrees','name_level_multiset_agrees','scoped_multiset_agrees','pairs'],
             ((*k,v) for k,v in sorted(imports.items(),key=lambda x:str(x[0]))))
    tex=[r'\begin{table}[!ht]',r'\centering\small',
         r'\caption{Property comparison within automatically matched definitions. Each source-origin block uses its strictly differing pairs. The four outcome columns partition that denominator. \emph{Change} means a structural difference at a matched site; completeness is relative to the matching rule. Original flags can reflect positional shifts.}',
         r'\label{tab:rq2-definitions}',r'\setlength{\tabcolsep}{4pt}',r'\begin{tabular}{@{}lrrrrr@{}}',r'\toprule',
         r' & Original & \multicolumn{2}{c}{Change observed} & No change, & Unresolved \\',
         r'Property & flags & Complete & Partial & complete & \\',r'\midrule']
    names=['Signature','Bindings','Constants','Instructions','Branches','Exceptions','Stack']
    for o,label in (('same','Same archive'),('other','Other archive')):
        tex.append(r'\multicolumn{6}{l}{\emph{'+label+': '+format(totals[o]['different'],',')+r' differing pairs}} \\')
        for field,name in zip(FIELDS,names):
            values=[flags[o,0,field],*[states[o,0,field,s] for s in STATES]]
            tex.append(name+' & '+' & '.join(format(n,',') for n in values)+r' \\')
        tex.append(r'\midrule' if o=='same' else r'\bottomrule')
    tex += [r'\end{tabular}',r'\end{table}','']
    (out/'definitions.tex').write_text('\n'.join(tex))
    output=dict(verified_pairs=rows,baseline_flags_and_source_hashes_verified=True,
                totals={o:dict(c) for o,c in totals.items()},primary_sha=identity['input_sha'],
                supplemental_sha=digest(run/'results.sqlite'),generator_sha=digest(Path(__file__)),
                runtime_seconds=summary['elapsed_seconds'],workers=summary['workers'],
                interpretation='Automated correspondence, not independent case validation or causal attribution.')
    (out/'audit.json').write_text(json.dumps(output,indent=2)+'\n')
    (out/'README.md').write_text('# Completed supplemental RQ2 results\n\n'
        'Generated by `pyclens/scripts/prepare_definition_results.py` from the frozen primary and supplemental databases. '
        'All 297,887 pairs reproduce their original property flags and source hashes. '
        'Properties are counted by source origin and primary strict outcome; all four states partition each denominator. '
        'Transitions retain both originally flagged and unflagged properties. '
        'Definition identity follows unique names under matched parents, with anonymous, duplicate and one-sided names unresolved. '
        'Names used as anchors constrain the signature comparison. Counts are structural observations under this rule, not independently verified causes. '
        'Import sets, multisets and scoped multisets are separate; blank values denote unavailable import observations.\n')
    print(json.dumps(output,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--primary',type=Path,required=True)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args(); prepare(a.primary,a.run,a.out)
