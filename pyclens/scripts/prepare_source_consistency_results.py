#!/usr/bin/env python3
"""Audit frozen source-consistency evidence and export paper tables without corpus execution."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import sqlite3


def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def read(p):
    with p.open(newline='') as f:
        return list(csv.DictReader(f))


def write(p, rows):
    with p.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def table(p, caption, label, header, rows, columns):
    p.write_text('\n'.join([
        r'\begin{table}[t]', r'\centering\small',
        r'\caption{' + caption + '}', r'\label{' + label + '}',
        r'\begin{tabular}{@{}' + columns + '@{}}', r'\toprule',
        ' & '.join(header) + r' \\', r'\midrule',
        *[' & '.join(row) + r' \\' for row in rows],
        r'\bottomrule', r'\end{tabular}', r'\end{table}', '']))


def prepare(run, out):
    report = run/'report'
    meta = json.loads((report/'run.json').read_text())
    assert meta['pending'] == 0
    db = sqlite3.connect((run/'pairs.sqlite').resolve().as_uri()+'?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    db.execute('BEGIN')
    assert db.execute('PRAGMA quick_check').fetchone()[0] == 'ok'
    assert db.execute('SELECT count(*) FROM files').fetchone()[0] == meta['files']
    assert db.execute('SELECT count(*) FROM links').fetchone()[0] == 2*meta['files']
    assert db.execute("SELECT count(*) FROM outcomes WHERE state='unique' AND status IS NULL").fetchone()[0] == 0
    props = [r for r in read(report/'properties.csv') if r['stratum']=='all']
    lookup = {(r['origin'],r['property']):r for r in props}
    for r in props:
        prop = r['property']
        assert prop.replace('_','').isalnum()
        values = db.execute("SELECT count(*),count(json_extract(detail,?)),sum(json_extract(detail,?)=1),sum(json_extract(detail,?)=0) FROM outcomes WHERE state='unique' AND origin=?",
                            ('$.'+prop,'$.'+prop,'$.'+prop,r['origin'])).fetchone()
        assert tuple(int(r[k]) for k in ('planned','comparable','agree','differ')) == tuple(v or 0 for v in values)
        assert int(r['planned']) == int(r['comparable']) + int(r['unknown'])
        assert int(r['comparable']) == int(r['agree']) + int(r['differ'])
    assert sum(int(lookup[o,'strict']['planned']) for o in ('same','other')) == meta['planned']
    checks = run/'code/source_consistency/checks.sql'
    audits = []
    for q in checks.read_text().strip().rstrip(';').split(';'):
        audits.append([dict(r) for r in db.execute(q)])
    assert not audits[3], 'Identical-source paired outcomes conflict'
    assert all(r['conflicts']==0 for r in audits[4]), 'Duplicate comparison outcomes conflict'
    outcomes = [dict(r) for r in db.execute("SELECT origin,status,count(*) AS pairs FROM outcomes WHERE state='unique' GROUP BY origin,status")]
    optimization = defaultdict(Counter)
    for r in read(report/'optimization.csv'):
        optimization[r['origin']][r['result']] += int(r['files'])
    for origin, counts in optimization.items():
        strict = lookup[origin,'strict']
        assert sum(counts.values()) == int(strict['planned'])
        assert counts['primary_match'] == int(strict['agree'])
        assert counts['primary_unknown'] == int(strict['unknown'])
        assert counts['alternate_only'] + counts['different_at_all_levels'] + counts['incomplete_alternatives'] == int(strict['differ'])
    paired = read(report/'paired_sources.csv')
    both = db.execute("SELECT count(*) FROM links a JOIN links b ON a.file=b.file WHERE a.origin='same' AND b.origin='other' AND a.state='unique' AND b.state='unique'").fetchone()[0]
    assert sum(int(r['files']) for r in paired) == both
    out.mkdir(parents=True,exist_ok=False)
    write(out/'properties.csv', props)
    write(out/'outcomes.csv', outcomes)
    write(out/'optimization.csv', [dict(origin=o,result=k,pairs=v) for o,counts in optimization.items() for k,v in sorted(counts.items())])
    write(out/'paired_sources.csv', paired)
    for name in ('population.csv','archive_project_counts.csv'):
        write(out/name, read(report/name))
    (out/'audit.json').write_text(json.dumps(dict(checks_passed=True,source_searches=2*meta['files'],both_origins_planned=both,
        source_states=audits[0],companion_by_local_source=audits[1],headers=audits[2],identical_source_conflicts=audits[3],
        deduplicated=audits[4],without_top_ten_projects=audits[5]),indent=2)+'\n')
    paths = [run/'pairs.sqlite', report/'run.json', checks, *sorted(report.glob('*.csv')), Path(__file__)]
    (out/'provenance.json').write_text(json.dumps({str(p.resolve()):sha(p) for p in paths},indent=2)+'\n')
    num = lambda n: f'{int(n):,}'
    pct = lambda a,b: f'{100*int(a)/int(b):.2f}'+r'\%' if int(b) else '--'
    rows = []
    for key,label in [('planned','Planned pairs'),('comparable','Comparable pairs'),('agree','Structural agreement'),('differ','Structural difference'),('unknown','Not comparable')]:
        rows.append([label,*[num(lookup[o,'strict'][key]) for o in ('same','other')]])
    for label,a,b in [('Coverage','comparable','planned'),('Agreement among comparable pairs','agree','comparable')]:
        rows.append([label,*[pct(lookup[o,'strict'][a],lookup[o,'strict'][b]) for o in ('same','other')]])
    table(out/'coverage.tex','Primary structural comparison by source origin. The unit is a bytecode occurrence--source-origin pair; the two columns overlap in bytecode occurrences.',
          'tab:rq2-coverage',['Measure','Same archive','Companion'],rows,'lrr')
    rows=[]
    for key,label in [('signature','Code signatures'),('bindings','Name and variable bindings'),('constants','Typed constants'),('instructions','Instructions'),('branches','Branch targets'),('exceptions','Exception structures'),('stack','Stack size'),('scopes','Nested code names'),('imports','Static imports')]:
        values=[]
        for o in ('same','other'):
            r=lookup[o,key];values += [num(r['differ'])+' / '+num(r['comparable']),pct(r['differ'],r['comparable'])]
        rows.append([label,*values])
    table(out/'properties.tex','Property differences at the primary optimization level. Each cell gives differing/comparable pairs and the corresponding rate. Properties overlap; their counts must not be summed.',
          'tab:rq2-properties',['Property',r'\multicolumn{2}{c}{Same archive}',r'\multicolumn{2}{c}{Companion}'],rows,'lrrrr')
    rows=[]
    names={'0':'Differs','1':'Agrees','unknown':'Unknown'}
    for r in paired:
        rows.append([r['source_bytes'].capitalize(),names[r['same_archive_agrees']],names[r['other_archive_agrees']],num(r['files'])])
    table(out/'paired.tex','Joint primary structural outcomes for occurrences with both source origins planned. Source-byte identity is assessed from retrieved source bytes; unknown comparison outcomes are retained.',
          'tab:rq2-paired',['Source bytes','Same archive','Companion','Occurrences'],rows,'lllr')
    db.close()
    print(json.dumps(dict(output=str(out),planned=meta['planned'],audited=True)))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    prepare(a.run,a.out)
