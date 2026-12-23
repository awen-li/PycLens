"""Probability pilot of the dominant discrepancy group and rare-case census.

Produces blank independent-review forms, never fabricated reviewer decisions.
"""
import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

from . import coordinator
from .definition_analysis import readonly


def write(path, columns, rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns)
        w.writeheader()
        w.writerows(rows)


def draw(dbpath, out, seed, per_cell):
    if per_cell < 1:
        raise ValueError('per-cell must be positive')
    db = readonly(dbpath)
    digest = coordinator.digest(dbpath)
    rows = db.execute('''SELECT a.*,b.link AS other_link,b.source_sha AS other_source_sha,
        b.strict AS other_strict,b.source_archive AS other_source_archive,
        b.source_path AS other_source_path,b.detail AS other_detail
        FROM outcomes a JOIN outcomes b ON b.file=a.file AND b.origin='other'
        WHERE a.origin='same' AND a.status='compared' AND b.status='compared'
        AND ((a.strict=0 AND b.strict=0 AND a.source_sha=b.source_sha)
             OR a.source_sha<>b.source_sha)''')
    strata, census = collections.defaultdict(list), []
    for item in rows:
        r = dict(item)
        d = json.loads(r['detail'])
        r['cache_location'] = '__pycache__' if '__pycache__' in r['path'].split('/') else 'outside_cache_directory'
        r['flag_profile'] = ''.join(str(int(d.get(k)==0)) for k in
                                   ('signature','bindings','constants','instructions','branches','exceptions','stack'))
        r['group'] = 'different_source_census' if r['source_sha'] != r['other_source_sha'] else 'dominant_probability_pilot'
        r['case'] = hashlib.sha256(json.dumps([digest,seed,r['file'],r['group']]).encode()).hexdigest()
        if r['group']=='different_source_census':
            census.append(r)
        else:
            # Project remains a clustering variable, not an equal-project weight.
            key = (r['kind'],r['magic'],r['cache_location'],r['flag_profile'])
            strata[key].append(r)
    out.mkdir(parents=True,exist_ok=False)
    selected, frame = [], []
    for key, members in sorted(strata.items()):
        n, k = len(members), min(len(members),per_cell)
        block = '|'.join(key)
        frame.append(dict(stratum=block,population=n,selected=k,
                          projects=len({r['project'] for r in members})))
        for r in sorted(members,key=lambda r:r['case'])[:k]:
            selected.append(dict(r,stratum=block,population=n,selected=k,probability=k/n,weight=n/k))
    for r in census:
        selected.append(dict(r,stratum='census',population=len(census),selected=len(census),probability=1,weight=1))
    selected.sort(key=lambda r:r['case'])
    columns = ['case','group','file','project','version','kind','magic','cache_location','flag_profile',
               'archive','ordinal','path','sha','link','source_archive','source_path','source_sha',
               'other_link','other_source_archive','other_source_path','other_source_sha',
               'strict','other_strict','stratum','population','selected','probability','weight']
    write(out/'design.csv',columns,({k:r[k] for k in columns} for r in selected))
    write(out/'strata.csv',['stratum','population','selected','projects'],frame)
    with (out/'evidence.jsonl').open('w') as f:
        for r in selected:
            f.write(json.dumps(r,sort_keys=True)+'\n')
    review_cols = ['case','pairing','code_site_correspondence','property_difference',
                   'observed_code_change','supported_cause','evidence','confidence',
                   'review_question','source_answer','bytecode_answer','answer_evidence','notes']
    for reviewer in ('A','B'):
        write(out/('review_'+reviewer+'.csv'),review_cols,
              (dict.fromkeys(review_cols,'') | {'case':r['case']} for r in selected))
    adjudication = ['case','final_pairing','final_code_site_correspondence','final_property_difference',
                    'final_code_change','final_cause','evidence','final_inspection_consequence',
                    'answer_evidence','resolution_notes']
    write(out/'adjudication.csv',adjudication,
          (dict.fromkeys(adjudication,'') | {'case':r['case']} for r in selected))
    summary = dict(input_sha=digest,seed=seed,per_cell=per_cell,
                   dominant_population=sum(len(v) for v in strata.values()),
                   dominant_selected=len(selected)-len(census),populated_strata=len(strata),
                   dominant_selected_projects=len({r['project'] for r in selected if r['group']=='dominant_probability_pilot'}),
                   rare_census=len(census),rare_projects=len({r['project'] for r in census}),
                   unit='bytecode occurrence with both source origins',
                   purpose='Pilot for independent review; no reviewed labels or population cause estimate.',
                   inference='Keep groups separate; use selection weights and project-cluster resampling for dominant-group estimates.')
    if coordinator.digest(dbpath) != digest:
        raise ValueError('input changed while sampling')
    (out/'sampling.json').write_text(json.dumps(summary,indent=2)+'\n')
    db.close()
    print(json.dumps(summary))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--seed',required=True)
    p.add_argument('--per-cell',type=int,default=2,help='pilot observations per populated stratum')
    args=p.parse_args()
    draw(args.db,args.out,args.seed,args.per_cell)


if __name__=='__main__':
    main()
