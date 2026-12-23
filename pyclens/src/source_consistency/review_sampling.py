"""Draw a reproducible stratified sample of primary comparisons for independent review."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from . import coordinator as rq2


def draw(db, dest, seed, per_cell):
    rq2.require(per_cell>0, 'sample size must be positive')
    db.execute('BEGIN')
    manifest = db.execute("SELECT value FROM meta WHERE key='manifest'").fetchone()[0]
    groups = defaultdict(list)
    for r in db.execute("""SELECT o.*, EXISTS(SELECT 1 FROM attempts t WHERE t.link=o.link
         AND t.opt<>o.primary_opt AND json_extract(t.detail,'$.strict')=1) AS alternate
         FROM outcomes o WHERE state='unique'"""):
        rq2.require(r['status'] is not None,'complete the experiment before sampling')
        d = json.loads(r['detail'])
        if r['strict'] is None:
            label = 'unresolved'
        elif r['strict']==1:
            label = 'agrees'
        elif r['alternate']:
            label = 'alternative_only'
        elif d.get('imports')==0 or d.get('scopes')==0:
            label = 'import_or_scope_change'
        else:
            label = 'other_difference'
        block = (r['origin'],r['kind'],label)
        identity = [manifest,seed,r['archive'],r['ordinal'],r['origin']]
        rank = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        groups[block].append((rank,r['link'],r['archive'],r['ordinal'],r['source_archive']))
    dest.mkdir(parents=True,exist_ok=False)
    frames = []
    for key,rows in sorted(groups.items()):
        n = len(rows)
        k = min(per_cell,n)
        for rank,link,archive,ordinal,src in sorted(rows)[:k]:
            frames.append((rank,link,archive,ordinal,src,*key,n,k,k/n,n/k))
    frames.sort()
    rq2.write(dest/'design.csv',
              'case link archive ordinal source_archive origin kind stratum population selected probability weight'.split(),
              frames)
    for person in ('A','B'):
        rq2.write(dest/('review_'+person+'.csv'),
                  'case archive ordinal source_archive mapping build explanation evidence confidence notes'.split(),
                  ((r[0],r[2],r[3],r[4],'','','','','','') for r in frames))
    rq2.write(dest/'adjudication.csv','case final_mapping final_explanation evidence resolution_notes'.split(),
              ((r[0],'','','','') for r in frames))
    (dest/'sampling.json').write_text(json.dumps(dict(manifest=manifest,seed=seed,
             per_cell=per_cell,selected=len(frames),sampling_unit='file and source origin'),indent=2)+'\n')
    db.commit()


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--seed',required=True)
    p.add_argument('--per-cell',type=int,required=True)
    a = p.parse_args()
    db = rq2.open_db(a.db,True)
    draw(db,a.out,a.seed,a.per_cell)
    db.close()
