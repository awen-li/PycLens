"""Plan, run and summarize source consistency measurements. Requires Python 3.10+ on Linux."""
import argparse
from collections import Counter
import csv
import fcntl
import hashlib
import itertools
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
PROPERTIES = ('strict raw_equal hash_match size_match signature bindings constants instructions '
              'branches exceptions stack locations scopes imports').split()
SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE archives(id INTEGER PRIMARY KEY,project,version,filename,kind,path,digest,original_path);
CREATE TABLE files(id INTEGER PRIMARY KEY,archive INTEGER,ordinal INTEGER,raw,path,sha,header,magic,primary_opt,
                   opt_basis,read_status,local_state,UNIQUE(archive,ordinal));
CREATE TABLE links(id INTEGER PRIMARY KEY,file INTEGER,origin,state,source_archive INTEGER,source_ordinal INTEGER,
                   source_path,rule,UNIQUE(file,origin));
CREATE TABLE attempts(link INTEGER,opt INTEGER,status TEXT,detail TEXT,
                      PRIMARY KEY(link,opt)) WITHOUT ROWID;
CREATE VIEW outcomes AS
 SELECT l.id AS link,f.id AS file,a.project,a.version,a.kind,a.id AS archive,f.ordinal,f.path,
        f.magic,f.sha,f.local_state,f.opt_basis,f.primary_opt,l.origin,l.state,
        l.source_archive,l.source_path,t.status,t.opt,t.detail,
        json_extract(t.detail,'$.source_sha') AS source_sha,
        json_extract(t.detail,'$.strict') AS strict
 FROM links l JOIN files f ON f.id=l.file JOIN archives a ON a.id=f.archive
 LEFT JOIN attempts t ON t.link=l.id AND t.opt=f.primary_opt;
"""


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(p):
    h = hashlib.sha256()
    with open(p,'rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def read_json(p):
    return json.loads(p.read_text())


def open_db(p, ro=False):
    db = sqlite3.connect(p.resolve().as_uri() + ('?mode=ro' if ro else '?mode=rw'), uri=True)
    db.row_factory = sqlite3.Row
    return db


def normalized(name):
    return re.sub('[-_.]+','-',name).lower()


def opt_hint(path):
    m = re.search(r'(?:^|/)__pycache__/[^/]+\.cpython-(\d+)(?:\.opt-([12]))?\.pyc$',path)
    if not m:
        return 0, 'default'
    return int(m.group(2) or '0'), 'cache_tag_' + m.group(1)


def plan(data, stats, destination, archive_root=None):
    """Join final RQ1 cross-links to the original member inventory with frozen identities."""
    inv = data/'rq1-inventory'
    info = read_json(stats/'summary.json')
    settings = read_json(inv/'settings.json')
    state = read_json(inv/'status.json')
    require(state['state']=='finished' and state['processed']==state['planned'], 'unfinished inventory')
    require(info['manifest_sha256']==settings['manifest_sha256'], 'manifest mismatch')
    require(not destination.exists(), 'use a new plan path')
    destination.parent.mkdir(parents=True,exist_ok=True)
    old = open_db(inv/'inventory.sqlite',True)
    old.execute('BEGIN')
    cross = stats/'bytecode_analysis.csv'
    csv.field_size_limit(128*1024**2)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        temp = Path(tmp)/'new.db'
        db = sqlite3.connect(temp)
        db.executescript(SCHEMA)
        db.execute("SELECT json_extract('{}', '$.test')")
        meta = dict(schema='source-consistency-v2',manifest=info['manifest_sha256'],summary_sha=digest(stats/'summary.json'),
                    analysis_sha=digest(cross),planner_sha=digest(__file__),
                    archive_root=str(archive_root.resolve()) if archive_root else '',
                    inventory_settings_sha=digest(inv/'settings.json'))
        db.executemany('INSERT INTO meta VALUES (?,?)', meta.items())
        archives = {}
        def archive(i):
            if i not in archives:
                a = old.execute('SELECT id,package,version,filename,path,sha256,status FROM plan WHERE id=?',(i,)).fetchone()
                require(a and re.fullmatch('[0-9a-f]{64}',a['sha256']), 'missing archive identity')
                kind = 'wheel' if a['filename'].endswith('.whl') else 'sdist'
                actual_path = Path(a['path']).resolve()
                if archive_root is not None:
                    components = (a['package'], a['version'], a['filename'])
                    require(all(x and x not in ('.','..') and '/' not in x and '\\' not in x
                                for x in components), 'unsafe archive identity')
                    actual_path = archive_root.resolve().joinpath(*components)
                    require(actual_path.resolve().is_relative_to(archive_root.resolve()), 'archive path escapes root')
                db.execute('INSERT INTO archives VALUES(?,?,?,?,?,?,?,?)',
                           (i,normalized(a['package']),a['version'],a['filename'],kind,
                            str(actual_path),a['sha256'],a['path']))
                archives[i] = a
            return archives[i]

        def link(fid, origin, status, aid=None, ordinal=None, path=None, rule=None):
            db.execute('INSERT INTO links VALUES(NULL,?,?,?,?,?,?,?)',(fid,origin,status,aid,ordinal,path,rule))
        count = positive = 0
        states = Counter()
        with cross.open(newline='',encoding='utf-8-sig') as stream:
            for i, group in itertools.groupby(csv.DictReader(stream),lambda r:int(r['artifact_id'])):
                a = archive(i)
                record = json.loads(zlib.decompress(old.execute('SELECT result FROM plan WHERE id=?',(i,)).fetchone()[0]))
                require(record['status']==a['status'], 'status mismatch')
                by_ord = {o['ordinal']:o for o in record['pyc_occurrences']}
                require(len(by_ord)==record['pyc_files']>0, 'invalid inventory ordinals')
                positive += 1
                for row in group:
                    o = by_ord.pop(int(row['ordinal']))
                    require(row['package']==normalized(a['package']) and all(row[k]==a[k] for k in ('version','filename')) and
                            row['artifact_sha256']==a['sha256'] and o['path']==row['path'] and
                            row['local_source_status']==o['local_source_status'], 'identity conflict')
                    count += 1
                    local = o['local_source_status']
                    states[local] += 1
                    header = o.get('header_hex') or ''
                    opt,basis = opt_hint(o['path'])
                    db.execute('INSERT INTO files VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                               (count,i,o['ordinal'],o['raw_path'],o['path'],o.get('sha256'),header,
                                header[:8],opt,basis,o['read_status'],local))
                    candidates = o['local_source_candidates']
                    n = sum(candidates.values())
                    require((local=='present' and n==1) or (local=='ambiguous' and n>1) or
                            (local in ('unknown','absent') and n==0),'bad local candidate count')
                    eligible = a['status']=='ok' and not record.get('errors')
                    ls = ('unique' if eligible else 'incomplete') if local=='present' else local
                    link(count,'same',ls,i,None,next(iter(candidates)) if n==1 else None,
                         json.dumps(candidates,sort_keys=True) if n else None)
                    c = json.loads(row['candidates_json'])
                    status = row['cross_artifact_status']
                    require(row['candidate_set_complete'] in ('True','False'), 'bad completeness flag')
                    complete = row['candidate_set_complete']=='True'
                    mapping = {'no_counterpart':'unavailable','unresolved':'incomplete',
                               'no_candidate_under_policy':'absent','ambiguous':'ambiguous','candidate':'unique'}
                    other = mapping[status]
                    require((other=='unique' and len(c)==1) or (other=='ambiguous' and len(c)>1)
                            or (not c and other in ('unavailable','absent','incomplete')), 'bad other candidate count')
                    if not complete and other in ('unique','absent'):
                        other='incomplete'
                    if len(c)==1:
                        candidate = c[0]
                        peer = archive(int(candidate['artifact_id']))
                        require((normalized(a['package']),a['version'])==(normalized(peer['package']),peer['version']) and
                                peer['sha256']==candidate['artifact_sha256'] and
                                a['filename'].endswith('.whl')!=peer['filename'].endswith('.whl') and
                                candidate['raw_path'].endswith('.py') and candidate['projections'],
                                'wrong release, format, path or digest')
                        link(count,'other',other,peer['id'],int(candidate['ordinal']),candidate['raw_path'],
                             json.dumps(candidate['projections']))
                    else:
                        link(count,'other',other,rule=json.dumps(c) if c else None)
                require(not by_ord,'missing bytecode in RQ1 export')
        require(count==info['counts']['pyc_files'] and positive==info['counts']['artifacts_with_pyc'],
                'RQ1 coverage mismatch')
        require(states==Counter(info['local_source_candidate_status']), 'source totals mismatch')
        db.executescript('CREATE INDEX scope ON links(state,source_archive,file);')
        db.commit()
        db.close()
        old.close()
        require(digest(cross)==meta['analysis_sha'] and digest(stats/'summary.json')==meta['summary_sha'],
                'RQ1 export changed while planning')
        destination.hardlink_to(temp)
    print(json.dumps(dict(files=count,archives=positive,searches=2*count,local=states)))


def profile(executable):
    exe = Path(executable).resolve(strict=True)
    code = """import sys,importlib.util,json,sysconfig,platform
assert sys.implementation.name=='cpython' and (3,8)<=sys.version_info[:2]<=(3,14)
print(json.dumps(dict(version=sys.version,magic=importlib.util.MAGIC_NUMBER.hex(),
 tag=sys.implementation.cache_tag,arch=platform.machine(),config=sysconfig.get_config_var('CONFIG_ARGS'))))"""
    p = json.loads(subprocess.check_output([str(exe),'-I','-S','-B','-c',code],timeout=15))
    p.update(exe=str(exe),sha=digest(exe))
    return p


def sandbox(profile, job, paths):
    exe = Path(profile['exe'])
    require(exe.is_relative_to('/usr'), 'sandbox requires runtimes installed below /usr')
    cmd = ['bwrap','--unshare-all','--new-session','--die-with-parent','--cap-drop','ALL',
           '--clearenv','--ro-bind','/usr','/usr','--ro-bind','/lib','/lib']
    if Path('/lib64').exists():
        cmd += ['--ro-bind','/lib64','/lib64']
    cmd += ['--proc','/proc','--dev','/dev','--tmpfs','/tmp',
            '--ro-bind',str(HERE/'worker.py'),'/worker.py']
    for i,p in enumerate(paths):
        cmd += ['--ro-bind',str(p),'/in'+str(i)]
    cmd += [str(exe),'-I','-S','-B','-W','ignore','/worker.py','/in0','/in0' if job['local'] else '/in1']
    return invoke(cmd, job)


def invoke(cmd, job):
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            proc = subprocess.run(cmd,input=json.dumps(job).encode(),stdout=out,stderr=err,timeout=150)
        except subprocess.TimeoutExpired:
            return {},'timeout'
        err.seek(0)
        msg = err.read(500).decode(errors='replace')
        if proc.returncode:
            if 'bwrap:' in msg:
                raise RuntimeError(msg)
            return {},'worker_exit_'+str(proc.returncode)
        require(out.tell()<=32*1024**2,'worker output too large')
        out.seek(0)
        result = {}
        for line in out:
            key,rows = json.loads(line)
            require(key not in result,'duplicate response')
            result[key] = rows
        return result,'missing_result'


def save(db, r, items):
    levels = set()
    for item in items:
        v = item.copy()
        opt,status = v.pop('opt'),v.pop('status')
        require(type(opt) is int and opt in (0,1,2) and opt not in levels and isinstance(status,str),
                'invalid worker output')
        if status=='compared':
            require(v.get('strict') in (0,1) and v.get('source_sha'), 'missing comparison')
        levels.add(opt)
        db.execute('INSERT INTO attempts VALUES(?,?,?,?)',(r['id'],opt,status,
                   json.dumps(v,separators=(',',':'),sort_keys=True)))
    require(r['primary_opt'] in levels,'worker failed to return primary level')


def run(db, profiles, launcher=sandbox, limit=None):
    registry = {p['magic']:p for p in profiles}
    require(len(registry)==len(profiles)>0,'use exactly one interpreter per magic')
    setup = json.dumps({'profiles':registry,'worker_sha':digest(HERE/'worker.py'),
                        'runner_sha':digest(__file__),'launcher':launcher.__name__},sort_keys=True)
    require(db.execute("SELECT value FROM meta WHERE key='planner_sha'").fetchone()[0]==digest(__file__),
            'planner changed, create a new plan')
    db.execute("INSERT OR IGNORE INTO meta VALUES('run',?)",(setup,))
    require(db.execute("SELECT value FROM meta WHERE key='run'").fetchone()[0]==setup,
            'settings changed, create a new plan')
    db.commit()
    archives = {a['id']:a for a in db.execute('SELECT * FROM archives')}
    query = """SELECT l.id,f.archive,l.origin,f.ordinal,f.raw,f.sha,f.magic,f.read_status,
      f.primary_opt,l.source_archive,l.source_ordinal,l.source_path,f.header,f.opt_basis
      FROM links l JOIN files f ON f.id=l.file WHERE l.state='unique' AND NOT EXISTS
      (SELECT 1 FROM attempts t WHERE t.link=l.id AND t.opt=f.primary_opt)
      ORDER BY f.archive,l.source_archive,f.magic,l.id"""
    rows = db.execute(query)
    key = lambda r:(r['archive'],r['source_archive'],r['magic'])
    for index, ((a,b,magic),items) in enumerate(itertools.groupby(rows,key)):
        if limit is not None and index>=limit:
            break
        with db:
            rows_in_group = [dict(r) for r in items]
            refs = [archives[i] for i in ([a] if a==b else [a,b])]
            paths = [Path(k['path']).resolve() for k in refs]
            problem = None
            if len(magic)!=8 or not magic.endswith('0d0a'):
                problem = 'invalid_magic'
            elif magic not in registry:
                problem = 'no_runtime'
            elif not all(p.is_file() for p in paths):
                problem = 'archive_missing'
            pending = []
            for r in rows_in_group:
                why = problem
                if not why and r['opt_basis']!='default' and r['opt_basis'].split('_')[-1]!=registry[magic]['tag'].split('-')[-1]:
                    why = 'tag_magic_conflict'
                if r['read_status']!='ok' or not r['sha']:
                    why = 'unreadable_bytecode'
                if why:
                    save(db,r,[dict(opt=r['primary_opt'],status=why)])
                else:
                    pending.append(r)
            spec = lambda i: dict(digest=archives[i]['digest'],zip=archives[i]['filename'].lower().endswith(('.whl','.zip')))
            for start in range(0,len(pending),256):
                batch = pending[start:start+256]
                job = dict(subject=spec(a),source=spec(b),local=a==b,rows=batch)
                result,status = launcher(registry[magic],job,paths)
                require(set(result).issubset(r['id'] for r in batch),'unknown response')
                for r in batch:
                    save(db,r,result.get(r['id'],[dict(opt=r['primary_opt'],status=status)]))
        if index%100==0:
            print('Committed groups this run:',index+1,flush=True)


def write(dest, names, rows):
    with dest.open('w',newline='',encoding='utf-8') as out:
        w = csv.writer(out)
        w.writerow(names)
        w.writerows(rows)


def report(db, dest):
    """Works on an incomplete run. Pending links remain visible."""
    dest.mkdir(parents=True,exist_ok=False)
    db.execute('BEGIN')
    meta = dict(db.execute('SELECT key,value FROM meta'))
    if 'run' in meta:
        meta['run'] = json.loads(meta['run'])
    meta.update(files=db.execute('SELECT count(*) FROM files').fetchone()[0],
                planned=db.execute("SELECT count(*) FROM links WHERE state='unique'").fetchone()[0],
                pending=db.execute("SELECT count(*) FROM outcomes WHERE state='unique' AND status IS NULL").fetchone()[0])
    require(db.execute('SELECT count(*) FROM links').fetchone()[0]==2*meta['files'],'lost links')
    def export(name,q):
        it = db.execute(q)
        write(dest/(name+'.csv'),[col[0] for col in it.description],it)
    required = list(db.execute('''SELECT id,kind,path,digest,
        EXISTS (SELECT 1 FROM files f WHERE f.archive=a.id) AS has_bytecode
        FROM archives a ORDER BY id'''))
    paths = [(a['id'],a['kind'],a['has_bytecode'],a['digest'],
              Path(a['path']).stat().st_size if Path(a['path']).is_file() else None) for a in required]
    meta['archives_referenced'] = len(paths)
    meta['archives_missing'] = sum(p[-1] is None for p in paths)
    meta['referenced_bytes_present'] = sum(p[-1] or 0 for p in paths)
    write(dest/'inputs.csv',['archive','kind','has_bytecode','digest','bytes_present'],paths)
    export('population',"""SELECT origin,local_state,state,coalesce(status, CASE WHEN state='unique'
            THEN 'pending' ELSE 'not_planned' END) AS outcome,count(*) AS files,
            count(DISTINCT archive) AS archives,count(DISTINCT project) AS projects,
            count(DISTINCT sha) AS readable_digests FROM outcomes GROUP BY 1,2,3,4 ORDER BY 1,2,3,4""")
    export('paired_sources',"""SELECT CASE WHEN a.source_sha IS NULL OR b.source_sha IS NULL THEN 'unknown'
            WHEN a.source_sha=b.source_sha THEN 'identical' ELSE 'different' END AS source_bytes,
            coalesce(a.strict,'unknown') AS same_archive_agrees,coalesce(b.strict,'unknown') AS other_archive_agrees,
            count(*) AS files,count(DISTINCT a.archive) AS archives,count(DISTINCT a.project) AS projects
            FROM outcomes a JOIN outcomes b ON a.file=b.file AND b.origin='other'
            WHERE a.origin='same' AND a.state='unique' AND b.state='unique' GROUP BY 1,2,3 ORDER BY 1,2,3""")
    export('optimization',"""WITH v AS (SELECT link,count(json_extract(detail,'$.strict')) AS n,
            max(json_extract(detail,'$.strict')) AS best FROM attempts GROUP BY link)
            SELECT origin,opt_basis,primary_opt,CASE WHEN strict IS NULL THEN 'primary_unknown'
            WHEN strict=1 THEN 'primary_match' WHEN best=1 THEN 'alternate_only'
            WHEN n=3 THEN 'different_at_all_levels' ELSE 'incomplete_alternates' END AS result,count(*) AS files
            FROM outcomes LEFT JOIN v USING(link) WHERE state='unique' GROUP BY 1,2,3,4 ORDER BY 1,2,3,4""")
    export('primary_differences',"""SELECT origin,kind,magic,
            count(*) AS compared,sum(strict=0) AS structural_differences,
            sum(strict=1 AND json_extract(detail,'$.locations')=0) AS matching_structure_different_locations,
            sum(strict=0 AND json_extract(detail,'$.imports')=0) AS different_structure_and_imports,
            sum(strict=0 AND json_extract(detail,'$.scopes')=0) AS different_structure_and_scopes
            FROM outcomes WHERE strict IN (0,1) GROUP BY 1,2,3 ORDER BY 1,2,3""")
    export('changes',"""SELECT origin,coalesce(strict,'unknown') AS structural_agreement,
            coalesce(json_extract(detail,'$.scopes'),'unknown') AS same_scope_names,
            coalesce(json_extract(detail,'$.imports'),'unknown') AS same_static_imports,
            count(*) AS files,count(DISTINCT archive) AS archives,count(DISTINCT project) AS projects
            FROM outcomes WHERE state='unique' GROUP BY 1,2,3,4 ORDER BY 1,2,3,4""")
    export('project_rates',"""SELECT origin,project,count(*) AS planned,count(strict) AS compared,
            sum(strict=1) AS matching,sum(strict=0) AS differing,
            count(DISTINCT archive) AS planned_archives,count(DISTINCT sha) AS distinct_readable_pyc
            FROM outcomes WHERE state='unique' GROUP BY origin,project ORDER BY 1,2""")
    export('archive_project_counts',"""SELECT origin,count(DISTINCT archive) AS planned_archives,
            count(DISTINCT CASE WHEN strict IS NOT NULL THEN archive END) AS compared_archives,
            count(DISTINCT CASE WHEN strict=0 THEN archive END) AS archives_with_difference,
            count(DISTINCT project) AS planned_projects,
            count(DISTINCT CASE WHEN strict IS NOT NULL THEN project END) AS compared_projects,
            count(DISTINCT CASE WHEN strict=0 THEN project END) AS projects_with_difference
            FROM outcomes WHERE state='unique' GROUP BY origin""")
    buckets = {}
    for row in db.execute("SELECT origin,kind,magic,local_state,detail FROM outcomes WHERE state='unique'"):
        d = json.loads(row['detail'] or '{}')
        for dimension,value in [('all','all')]+[(k,row[k]) for k in ('kind','magic','local_state')]:
            key = (row['origin'],dimension,value)
            if key not in buckets:
                buckets[key] = {prop:[0,0,0] for prop in PROPERTIES}
            for prop,c in buckets[key].items():
                c[0] += 1
                if d.get(prop) in (0,1):
                    c[1] += 1
                    c[2] += d[prop]
    ratio = lambda x,y: round(x/y,8) if y else None
    write(dest/'properties.csv',
          'origin stratum value property planned comparable agree differ unknown coverage agreement'.split(),
          ((*key,p,n,k,a,k-a,n-k,ratio(k,n),ratio(a,k))
           for key,props in sorted(buckets.items()) for p,(n,k,a) in props.items()))
    export('review_candidates',"""SELECT link,file,origin,archive,ordinal,source_archive,
             json_extract(detail,'$.source_ordinal') AS source_ordinal,
             coalesce(status,'pending') AS status,strict,json_extract(detail,'$.imports') AS imports,
             json_extract(detail,'$.scopes') AS scopes
             FROM outcomes WHERE state='unique' ORDER BY link""")
    (dest/'run.json').write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')
    print(json.dumps({k:meta[k] for k in ('planned','files','pending')}))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd',required=True)
    init = sub.add_parser('plan')
    init.add_argument('--data-dir',type=Path,required=True)
    init.add_argument('--statistics',type=Path)
    init.add_argument('--archive-root',type=Path,help='Map archive identities below this package/version/filename root')
    execute = sub.add_parser('run')
    execute.add_argument('--python',action='append',required=True,help='absolute executable under /usr, repeat per magic')
    execute.add_argument('--limit-groups',type=int)
    summarize = sub.add_parser('report')
    summarize.add_argument('--out',type=Path,required=True)
    review = sub.add_parser('sample-review')
    review.add_argument('--out',type=Path,required=True)
    review.add_argument('--seed',required=True)
    review.add_argument('--per-cell',type=int,required=True)
    for parser in (init,execute,summarize,review):
        parser.add_argument('--db',type=Path,required=True)
    args = p.parse_args(argv)
    if args.cmd=='plan':
        plan(args.data_dir,args.statistics or args.data_dir/'rq1-statistics',args.db,args.archive_root)
    elif args.cmd=='run':
        require(shutil.which('bwrap'),'bubblewrap required')
        require(args.limit_groups is None or args.limit_groups>0,'invalid limit')
        with args.db.open('rb') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            db = open_db(args.db)
            run(db,[profile(x) for x in args.python],limit=args.limit_groups)
            db.close()
    else:
        db = open_db(args.db,True)
        if args.cmd == 'sample-review':
            from .review_sampling import draw
            draw(db,args.out,args.seed,args.per_cell)
        else:
            report(db,args.out)
        db.close()


if __name__=='__main__':
    main()
