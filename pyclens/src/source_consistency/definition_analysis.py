"""Checkpointed parallel supplemental analysis of frozen comparable source pairs."""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import csv
import itertools
import json
from pathlib import Path
import shutil
import sqlite3
import time

from . import coordinator, definition_comparison, worker

HERE = Path(__file__).resolve().parent


def readonly(path):
    db = sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro')
    db.row_factory = sqlite3.Row
    return db


def sandbox(profile, job, paths, code):
    cmd = ['bwrap','--unshare-all','--new-session','--die-with-parent','--cap-drop','ALL',
           '--clearenv','--ro-bind','/usr','/usr','--ro-bind','/lib','/lib']
    if Path('/lib64').exists():
        cmd += ['--ro-bind','/lib64','/lib64']
    cmd += ['--proc','/proc','--dev','/dev','--tmpfs','/tmp',
            '--ro-bind',str(code),'/analysis']
    for i, p in enumerate(paths):
        cmd += ['--ro-bind',str(p),'/in'+str(i)]
    # -I removes the script directory. Explicitly add only the readonly tool code.
    bootstrap = "import sys,runpy;sys.path.insert(0,'/analysis');runpy.run_path('/analysis/definition_comparison.py',run_name='__main__')"
    cmd += [profile['exe'],'-I','-S','-B','-W','ignore','-c',bootstrap,
            '/in0','/in0' if job['local'] else '/in1']
    return coordinator.invoke(cmd, job)


def plan(db):
    archives = {r['id']:dict(r) for r in db.execute('SELECT * FROM archives')}
    rows = db.execute('''SELECT l.id, f.archive, l.origin, f.ordinal, f.raw, f.sha,
        f.magic, f.primary_opt, l.source_archive, l.source_ordinal, l.source_path,
        t.detail FROM links l JOIN files f ON f.id=l.file
        JOIN attempts t ON t.link=l.id AND t.opt=f.primary_opt
        WHERE t.status='compared' ORDER BY f.archive,l.source_archive,f.magic,l.id''')
    groups = []
    key = lambda r:(r['archive'],r['source_archive'],r['magic'])
    for (a,b,magic), items in itertools.groupby(rows,key):
        pending = []
        for item in items:
            row = dict(item)
            original = json.loads(row.pop('detail'))
            row['baseline'] = {k: original.get(k) for k in worker.FIELDS+('strict','source_sha')}
            pending.append(row)
        for start in range(0,len(pending),256):
            groups.append((a,b,magic,pending[start:start+256]))
    return archives, groups


def write_report(db, out, target, elapsed, workers):
    states, transitions, imports = {}, {}, {}
    status = dict(db.execute('SELECT status,count(*) FROM results GROUP BY status'))
    shifted, unmatched = 0, 0
    for origin, raw in db.execute("SELECT origin,detail FROM results WHERE status='compared'"):
        r = json.loads(raw)
        shifted += int(r['shifted_sites'] > 0)
        unmatched += int(r['unmatched_groups'] > 0)
        for field, result in r['properties'].items():
            state = result['state']
            k = (origin,field,state)
            states[k] = states.get(k,0)+1
            k = (origin,field,r['original'][field],state)
            transitions[k] = transitions.get(k,0)+1
        k = (origin, r['original']['strict'], *(r['imports'][name] for name in
             ('name_level_set','name_level_multiset','scoped_multiset')))
        imports[k] = imports.get(k,0)+1
    for name, headers, data in (
            ('property_states',['origin','property','state','pairs'],states),
            ('property_transitions',['origin','property','original_agrees','state','pairs'],transitions),
            ('import_comparisons',['origin','strict_agrees','name_level_set_agrees',
                                  'name_level_multiset_agrees','scoped_multiset_agrees','pairs'],imports)):
        with (out/(name+'.csv')).open('w',newline='') as f:
            w = csv.writer(f)
            w.writerow(headers)
            for k,v in sorted(data.items(),key=lambda x:str(x[0])):
                w.writerow((*k,v))
    summary = dict(target_pairs=target, completed_pairs=sum(status.values()), status=status,
                   shifted_site_pairs=shifted, incomplete_alignment_pairs=unmatched,
                   workers=workers, elapsed_seconds=elapsed, policy=definition_comparison.POLICY,
                   interpretation='Automated correspondence; independent source pairing and cause review pending.')
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    return summary


def run(args):
    if args.workers < 1 or (args.limit_groups is not None and args.limit_groups < 1):
        raise ValueError('workers and group limit must be positive')
    out = args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    profiles = json.loads(args.registry.read_text())
    for p in profiles:
        if coordinator.profile(p['exe']) != p:
            raise ValueError('runtime profile changed: '+p['exe'])
    registry = {p['magic']:p for p in profiles}
    source = readonly(args.db)
    recorded = json.loads(source.execute("SELECT value FROM meta WHERE key='run'").fetchone()[0])
    if recorded['worker_sha'] != coordinator.digest(HERE/'worker.py'):
        raise ValueError('baseline worker differs')
    identity = dict(input=str(args.db.resolve()),input_sha=coordinator.digest(args.db),
                    profiles=profiles,policy=definition_comparison.POLICY,
                    files={n:coordinator.digest(HERE/n) for n in
                           ('worker.py','definition_comparison.py','definition_analysis.py','coordinator.py')},
                    limit_groups=args.limit_groups, batch_size=256,
                    isolation=dict(address_space_mib=1536,cpu_seconds=120,wall_seconds=150,
                                   selected_member_mib=16,batch_bytes_mib=192))
    identity_path = out/'identity.json'
    if identity_path.exists():
        if json.loads(identity_path.read_text()) != identity:
            raise ValueError('provenance changed; choose a new output directory')
    else:
        if (out/'results.sqlite').exists():
            raise ValueError('database without provenance')
        (out/'code').mkdir(exist_ok=True)
        for n in identity['files']:
            shutil.copyfile(HERE/n,out/'code'/n)
        identity_path.write_text(json.dumps(identity,indent=2)+'\n')
    for n,h in identity['files'].items():
        if coordinator.digest(out/'code'/n) != h:
            raise ValueError('frozen supplemental code changed')
    archives, groups = plan(source)
    source.close()
    if args.limit_groups is not None and len(groups) > args.limit_groups:
        # Spread benchmark groups across the collection rather than its first project.
        groups = [groups[i*len(groups)//args.limit_groups] for i in range(args.limit_groups)]
    target = sum(len(g[3]) for g in groups)
    db = sqlite3.connect(out/'results.sqlite')
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('CREATE TABLE IF NOT EXISTS results(link INTEGER PRIMARY KEY,origin TEXT,status TEXT,detail TEXT)')
    done = {r[0] for r in db.execute('SELECT link FROM results')}
    pending = [(a,b,m,[r for r in rows if r['id'] not in done]) for a,b,m,rows in groups]
    pending = [g for g in pending if g[3]]
    start = time.monotonic()

    def launch(group):
        a,b,magic,rows = group
        spec = lambda n:dict(digest=archives[n]['digest'],zip=archives[n]['filename'].lower().endswith(('.whl','.zip')))
        job = dict(subject=spec(a),source=spec(b),local=a==b,
                   rows=[{k:v for k,v in r.items() if k!='baseline'} for r in rows])
        paths = [Path(archives[n]['path']).resolve(strict=True) for n in ([a] if a==b else [a,b])]
        return sandbox(registry[magic],job,paths,out/'code')

    print(json.dumps(dict(workers=args.workers,target_pairs=target,resumed_pairs=len(done),groups=len(pending))),flush=True)
    jobs = iter(pending)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        active = {}
        for g in itertools.islice(jobs,args.workers):
            active[pool.submit(launch,g)] = g
        completed = len(done)
        last = start
        while active:
            ready,_ = wait(active,return_when=FIRST_COMPLETED)
            for future in ready:
                group = active.pop(future)
                result, failure = future.result()
                expected = {r['id'] for r in group[3]}
                if not set(result).issubset(expected):
                    raise ValueError('unknown worker response')
                with db:
                    for row in group[3]:
                        records = result.get(row['id'],[dict(status=failure)])
                        if len(records) != 1:
                            raise ValueError('unexpected optimization count')
                        record = records[0]
                        if record['status']=='compared':
                            actual = dict(record['original'],source_sha=record['source_sha'])
                            if actual != row['baseline']:
                                raise ValueError('baseline replay mismatch for '+str(row['id']))
                        db.execute('INSERT INTO results VALUES(?,?,?,?)',
                                   (row['id'],row['origin'],record['status'],json.dumps(record,separators=(',',':'))))
                        completed += 1
                nxt = next(jobs,None)
                if nxt is not None:
                    active[pool.submit(launch,nxt)] = nxt
            now = time.monotonic()
            if now-last >= 15:
                progress = dict(completed_pairs=completed,target_pairs=target,workers=args.workers,
                                elapsed_seconds=now-start)
                temp = out/'progress.tmp'
                temp.write_text(json.dumps(progress)+'\n')
                temp.replace(out/'progress.json')
                print(json.dumps(progress),flush=True)
                last = now
    summary = write_report(db,out,target,time.monotonic()-start,args.workers)
    db.close()
    if coordinator.digest(args.db) != identity['input_sha']:
        raise ValueError('primary database changed during supplemental run')
    print(json.dumps(summary),flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,required=True)
    p.add_argument('--registry',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--workers',type=int,required=True)
    p.add_argument('--limit-groups',type=int)
    run(p.parse_args())


if __name__=='__main__':
    main()
