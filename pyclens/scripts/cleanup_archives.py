#!/usr/bin/env python3
"""Plan, verify, and resume deletion of fully inspected source-only archives.

Uses frozen RQ1 evidence; never scans or modifies archive contents. SHA-256 values
are preserved from the completed checksum audit. Current size/inode/mtime/ctime
checks detect changes between planning, verification, and deletion.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import time

DEFAULT = Path(__file__).resolve().parents[2] / 'data/campaigns/rq1-end-2026-07-25'
EVIDENCE = ('summary.json', 'status.json', 'tables.sqlite', 'artifact_inventory.csv',
            'pyc_occurrences.csv', 'bytecode_analysis.csv', 'partial_results.csv',
            'release_pair_inventory.csv')
POLICY = '''CASE WHEN pyc>0 THEN 'keep_bytecode'
 WHEN status IS NOT 'ok' OR pyc IS NULL OR pyc<0 OR unknown IS NULL OR unknown!=0 THEN 'keep_incomplete'
 WHEN release_key IN (SELECT release_key FROM inventory WHERE pyc>0) THEN 'keep_companion'
 WHEN release_key IN (SELECT release_key FROM inventory WHERE status IS NOT 'ok' OR pyc IS NULL OR pyc<0 OR unknown IS NULL OR unknown!=0) THEN 'keep_unresolved_release'
 ELSE 'delete_complete_negative' END'''


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(8*1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def save(path, obj):
    temp = path.with_suffix('.tmp')
    with temp.open('w') as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write('\n'); f.flush(); os.fsync(f.fileno())
    temp.replace(path)


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)


def parts(package, version, filename):
    result = (package, version, filename)
    if any(not x or x in ('.', '..') or '/' in x or '\\' in x or '\0' in x for x in result):
        raise ValueError('Unsafe archive identity: '+repr(result))
    return result


def archive_root(campaign):
    root = campaign/"artifacts/pypi"
    if root.resolve() != root or not root.is_dir():
        raise ValueError("Archive root must contain no symlink components")
    return root


def parent_fd(root, rel):
    """Anchor every lookup to real directories; reject symlinks at every level."""
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for component in rel[:-1]:
            new = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd); fd = new
        return fd
    except BaseException:
        os.close(fd); raise


def inspect(root, rel):
    fd = parent_fd(root, rel)
    try:
        s = os.stat(rel[-1], dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
            raise ValueError('Archive is not a regular, unshared file: '+str(rel))
        return (s.st_size, s.st_dev, s.st_ino, s.st_mtime_ns, s.st_ctime_ns, s.st_blocks*512)
    finally:
        os.close(fd)


def batches(cursor, size=10000):
    while rows := cursor.fetchmany(size):
        yield rows


def build_plan(campaign, report, work, workers):
    if work.exists():
        raise ValueError('Plan already exists; use --verify or select a new --plan-dir')
    stage = work.with_name(work.name+'.building')
    stage.mkdir(parents=True)  # Refuse to overwrite an interrupted plan.
    evidence = stage/'evidence'; evidence.mkdir()
    summary = json.loads((report/'summary.json').read_text())
    if json.loads((report/'status.json').read_text())['state'] != 'finished':
        raise ValueError('RQ1 inventory is not finished')
    manifest = campaign/'sources/pypi/manifest.csv'
    if digest(manifest) != summary['manifest_sha256']:
        raise ValueError('Manifest differs from frozen RQ1 inventory')
    audit = json.loads((campaign/'audit/status.json').read_text())
    if audit['state'] != 'finished' or audit['artifact_issues'] or audit['manifest_sha256'] != summary['manifest_sha256'] or audit.get('checked_artifacts') != summary['counts']['artifacts'] or not audit.get('manifest_unchanged'):
        raise ValueError('Completed clean checksum audit required')
    hashes = {}
    for name, source in [('manifest.csv', manifest), ('audit-status.json', campaign/'audit/status.json'),
                         *[(name, report/name) for name in EVIDENCE]]:
        print('Preserving '+name, flush=True)
        shutil.copyfile(source, evidence/name)
        hashes[name] = digest(evidence/name)
        if digest(source) != hashes[name]:
            raise ValueError('Evidence changed during snapshot: '+name)
    db = sqlite3.connect(stage/'plan.sqlite')
    db.execute('PRAGMA synchronous=FULL')
    db.execute('ATTACH DATABASE ? AS frozen', (str(evidence/'tables.sqlite'),))
    db.execute('CREATE TABLE inventory AS SELECT *, "" AS release_key FROM frozen.artifacts')
    db.execute('CREATE UNIQUE INDEX inventory_id ON inventory(id)')
    db.execute('CREATE TABLE files (id INTEGER PRIMARY KEY, package TEXT, version TEXT, filename TEXT, '
               'url TEXT, sha256 TEXT, size INTEGER, original_path TEXT, relpath TEXT UNIQUE, '
               'dev INTEGER, ino INTEGER, mtime INTEGER, ctime INTEGER, allocated INTEGER, reason TEXT, '
               'state TEXT DEFAULT "present")')
    with (evidence/'manifest.csv').open(newline='') as f:
        for i, row in enumerate(csv.DictReader(f), 1):
            if row['status'] != 'downloaded':
                continue
            rel = parts(row['package'], row['version'], row['filename'])
            if not re.fullmatch('[0-9a-f]{64}', row['sha256']) or not row['url'].startswith('https://'):
                raise ValueError('Missing recovery metadata for '+str(rel))
            inv = db.execute('SELECT package,version,filename FROM inventory WHERE id=?', (i,)).fetchone()
            if inv != rel:
                raise ValueError('Manifest/inventory identity mismatch: '+str(i))
            key = json.dumps([re.sub(r'[-_.]+','-',rel[0]).lower(),rel[1]])
            db.execute('UPDATE inventory SET release_key=? WHERE id=?', (key,i))
            db.execute('INSERT INTO files(id,package,version,filename,url,sha256,size,original_path,relpath) VALUES (?,?,?,?,?,?,?,?,?)',
                       (i,*rel,row['url'],row['sha256'],int(row['size']),row['local_path'],'/'.join(rel)))
    n = db.execute('SELECT count(*) FROM files').fetchone()[0]
    if n != summary['counts']['artifacts'] or n != db.execute('SELECT count(*) FROM inventory').fetchone()[0]:
        raise ValueError('Manifest/inventory counts disagree')
    db.execute('CREATE INDEX release_idx ON inventory(release_key)')
    db.execute('CREATE TABLE decisions AS SELECT id, '+POLICY+' AS reason FROM inventory')
    db.execute('CREATE UNIQUE INDEX decision_id ON decisions(id)')
    db.execute('UPDATE files SET reason=(SELECT reason FROM decisions WHERE decisions.id=files.id)')
    db.commit()
    root = archive_root(campaign)
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for rows in batches(db.execute('SELECT id,relpath,size FROM files ORDER BY id')):
            checks = pool.map(lambda row: inspect(root, tuple(row[1].split('/'))), rows)
            for row, s in zip(rows, checks):
                if row[2] != s[0]:
                    raise ValueError('Size differs from audited manifest: '+row[1])
                db.execute('UPDATE files SET dev=?,ino=?,mtime=?,ctime=?,allocated=? WHERE id=?', (*s[1:], row[0]))
            db.commit(); done += len(rows)
            print(f'Planned {done:,}/{n:,} archives', flush=True)
    counts = dict(db.execute('SELECT reason,count(*) FROM files GROUP BY reason'))
    removable, logical, allocated = db.execute("SELECT count(*),coalesce(sum(size),0),coalesce(sum(allocated),0) FROM files WHERE reason='delete_complete_negative'").fetchone()
    with (stage/'archives.csv').open('w', newline='') as f:
        query = db.execute('SELECT f.*,i.status AS inspection_status,i.pyc,i.py,i.absent,i.unknown FROM files f JOIN inventory i USING(id) ORDER BY id')
        writer=csv.writer(f); writer.writerow([d[0] for d in query.description]); writer.writerows(query)
    db.close()
    hashes['../archives.csv'] = digest(stage/'archives.csv')
    hashes['../plan.sqlite'] = digest(stage/'plan.sqlite')
    save(stage/'plan.json', {'schema':1,'campaign':str(campaign),'report':str(report),'created':time.time(),
        'counts':counts,'removable_archives':removable,'logical_bytes':logical,'allocated_bytes':allocated,
        'recoverable_GB':allocated/1e9,'recoverable_TB':allocated/1e12,'evidence_sha256':hashes,
        'checksum_basis':'Completed pre-cleanup audit; archive payloads are not rehashed by cleanup. Filesystem identity is rechecked.',
        'path_basis':'Current campaign/artifacts/pypi/package/version/filename; original manifest paths preserved.'})
    stage.rename(work)
    print((work/'plan.json').read_text(), flush=True)


def verify(campaign, work, workers):
    plan = json.loads((work/'plan.json').read_text())
    if plan['campaign'] != str(campaign):
        raise ValueError('Plan belongs to another campaign')
    for name, expected in plan['evidence_sha256'].items():
        if digest(work/'evidence'/name) != expected:
            raise ValueError('Frozen plan/evidence changed: '+name)
    db = readonly(work/'plan.sqlite')
    expected = dict(db.execute('SELECT id, '+POLICY+' FROM inventory'))
    for i, reason in db.execute('SELECT id,reason FROM files'):
        if expected.pop(i) != reason:
            raise ValueError('Protection policy mismatch for '+str(i))
    if expected:
        raise ValueError('Inventory records absent from plan')
    # Execution state is separate so the original plan remains immutable.
    journal = sqlite3.connect(work/'execution.sqlite')
    journal.execute('CREATE TABLE IF NOT EXISTS deletion (id INTEGER PRIMARY KEY, state TEXT, updated REAL)')
    states = dict(journal.execute('SELECT id,state FROM deletion'))
    root = archive_root(campaign)
    def check(row):
        i, rel, size, dev, ino, mtime, ctime, allocated, reason = row
        try:
            current = inspect(root, tuple(rel.split('/')))
        except FileNotFoundError:
            if reason == 'delete_complete_negative' and states.get(i) in ('intent','deleted'):
                return 'previously_deleted'
            raise ValueError('Unrecorded missing archive: '+rel)
        if current != (size,dev,ino,mtime,ctime,allocated):
            raise ValueError('Archive changed since planning: '+rel)
        if states.get(i) == 'deleted':
            raise ValueError('Deleted archive reappeared: '+rel)
        return reason
    counts=Counter(); done=0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for rows in batches(db.execute('SELECT id,relpath,size,dev,ino,mtime,ctime,allocated,reason FROM files ORDER BY id')):
            counts.update(pool.map(check, rows)); done += len(rows)
            print(f'Verified {done:,} archives', flush=True)
    db.close(); journal.close()
    save(work/'verification.json', {'verified':time.time(),'plan_sha256':digest(work/'plan.json'),'counts':dict(counts)})
    print(json.dumps(dict(counts), indent=2), flush=True)
    return plan


def execute(campaign, work, workers):
    plan = verify(campaign, work, workers)  # Never trust an old verification marker.
    db = readonly(work/'plan.sqlite')
    journal = sqlite3.connect(work/'execution.sqlite')
    journal.execute('PRAGMA synchronous=FULL')
    states = dict(journal.execute('SELECT id,state FROM deletion'))
    root = archive_root(campaign)
    done = 0
    for rows in batches(db.execute("SELECT id,relpath,size,dev,ino,mtime,ctime,allocated FROM files WHERE reason='delete_complete_negative' ORDER BY id"), 1000):
        pending = [r for r in rows if states.get(r[0]) != 'deleted']
        # Durable write-ahead intent allows safe recovery after unlink but before commit.
        journal.executemany('INSERT OR REPLACE INTO deletion VALUES (?,"intent",?)', [(r[0],time.time()) for r in pending])
        journal.commit()
        for row in pending:
            i, rel, *expected = row
            components=tuple(rel.split('/')); fd=parent_fd(root,components)
            try:
                try:
                    s=os.stat(components[-1],dir_fd=fd,follow_symlinks=False)
                except FileNotFoundError:
                    if states.get(i) != 'intent':
                        raise ValueError('Archive disappeared before deletion: '+rel)
                else:
                    current=[s.st_size,s.st_dev,s.st_ino,s.st_mtime_ns,s.st_ctime_ns,s.st_blocks*512]
                    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or current != expected:
                        raise ValueError('Archive changed before deletion: '+rel)
                    os.unlink(components[-1],dir_fd=fd)
            finally:
                os.close(fd)
        journal.executemany('UPDATE deletion SET state="deleted",updated=? WHERE id=?',[(time.time(),r[0]) for r in pending])
        journal.commit(); done += len(rows)
        if done % 10000 == 0:
            print(f'Deleted {done:,}/{plan["removable_archives"]:,} eligible archives',flush=True)
    journal.close(); db.close()
    # Check protected archives again and reconcile all intentional absences.
    verify(campaign, work, workers)
    save(work/'completed.json', {'finished':time.time(),'deleted_archives':done,
        'removed_logical_bytes':plan['logical_bytes'],'removed_allocated_bytes':plan['allocated_bytes']})
    print((work/'completed.json').read_text(),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    for name in ('plan','verify','execute'):
        mode.add_argument('--'+name,action='store_true')
    p.add_argument('--campaign',type=Path,default=DEFAULT)
    p.add_argument('--report',type=Path)
    p.add_argument('--plan-dir',type=Path)
    p.add_argument('--workers',type=int,default=8)
    args=p.parse_args()
    if args.workers < 1: p.error('workers must be positive')
    campaign=args.campaign.resolve(); report=(args.report or campaign/'rq1-statistics-v6').resolve()
    work=(args.plan_dir or campaign/'archive-cleanup').resolve()
    if work.is_relative_to(campaign/'artifacts'):
        p.error('Cleanup evidence must be outside the archive tree')
    # Shared lock across all plan directories prevents concurrent cleanup writers.
    with (campaign/'archive-cleanup.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.plan: build_plan(campaign,report,work,args.workers)
        elif args.verify: verify(campaign,work,args.workers)
        else: execute(campaign,work,args.workers)


if __name__ == '__main__':
    main()
