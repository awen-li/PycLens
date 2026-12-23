#!/usr/bin/env python3
"""Recover exact filenames from historical study records without executing packages.

Current PyPI digests verify transport, not identity against the missing original
paper manifest. Release metadata, plans and all download attempts are retained.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request

SCHEMA = 'pyclens-dataset-recovery/v1'
FIELDS = ['task_id', 'package', 'version', 'filename', 'artifact_type', 'cohort',
          'status', 'reason', 'url', 'size', 'sha256', 'digest_source',
          'historical_sha256', 'metadata_capture', 'metadata_sha256', 'local_path']
USER_AGENT = 'PycLens-dataset-recovery/1.0'


def now():
    return datetime.now(timezone.utc).isoformat()


def canonical_project(value):
    return re.sub(r'[-_.]+', '-', value).lower()


def safe_segment(value):
    if not value or value in {'.', '..'} or '/' in value or '\\' in value or any(ord(c) < 32 for c in value):
        raise ValueError('invalid_path_segment')
    return value


def digest_file(path):
    h = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.part')
    with temporary.open('w', encoding='utf-8') as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write('\n')
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def write_csv(path, rows):
    temporary = path.with_name(path.name + '.part')
    with temporary.open('w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def read_targets(path):
    with path.open(newline='', encoding='utf-8') as handle:
        rows = list(csv.DictReader(handle))
    result = {}
    for row in rows:
        package = safe_segment(canonical_project(row['package']))
        version = safe_segment(row['version'])
        filename = safe_segment(row.get('filename') or row['artifact'])
        key = (package, version, filename)
        if key in result:
            raise ValueError(f'duplicate_target: {key}')
        task_id = hashlib.sha256(json.dumps(key, separators=(',', ':')).encode()).hexdigest()
        result[key] = dict.fromkeys(FIELDS, '') | dict(
            task_id=task_id, package=package, version=version, filename=filename,
            artifact_type=row.get('artifact_type', ''), cohort='historical_bytecode_evidence',
            status='planned', local_path=f'artifacts/pypi/{package}/{version}/{filename}')
    return list(result.values())


def read_historical(path):
    result = {}
    if path is None:
        return result
    with path.open(newline='', encoding='utf-8') as handle:
        for row in csv.DictReader(handle):
            if not row.get('filename'):
                continue
            key = (canonical_project(row['package']), row['version'], row['filename'])
            if key in result and (result[key].get('sha256'), result[key].get('url')) != (row.get('sha256'), row.get('url')):
                raise ValueError(f'conflicting_historical_manifest: {key}')
            result[key] = row
    return result


def checked_url(url, host):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname != host or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError('unexpected_download_origin')
    return url


class RestrictedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        checked_url(newurl, urllib.parse.urlsplit(req.full_url).hostname)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, timeout):
    host = urllib.parse.urlsplit(url).hostname
    if host not in {'pypi.org', 'files.pythonhosted.org'}:
        raise ValueError('unexpected_origin')
    checked_url(url, host)
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    return urllib.request.build_opener(RestrictedRedirect()).open(request, timeout=timeout)


def capture_release(package, version, out, timeout, retries):
    url = f'https://pypi.org/pypi/{urllib.parse.quote(package, safe="")}/{urllib.parse.quote(version, safe="")}/json'
    cache_id = hashlib.sha256(url.encode()).hexdigest()
    capture = out / 'metadata' / (cache_id + '.json')
    provenance = capture.with_suffix('.provenance.json')
    if capture.exists() and provenance.exists():
        record = json.loads(provenance.read_text())
        if record.get('url') != url or digest_file(capture) != record.get('sha256'):
            raise ValueError('metadata_cache_integrity_error')
        return json.loads(capture.read_bytes()), capture
    for attempt in range(1, retries + 1):
        try:
            with fetch(url, timeout) as response:
                payload = response.read(64 * 1024 * 1024 + 1)
            if len(payload) > 64 * 1024 * 1024:
                raise ValueError('metadata_size_limit')
            value = json.loads(payload)
            if canonical_project(value['info']['name']) != package or str(value['info']['version']) != version:
                raise ValueError('release_identity_mismatch')
            capture.parent.mkdir(parents=True, exist_ok=True)
            temporary = capture.with_name(capture.name + '.part')
            temporary.write_bytes(payload)
            temporary.replace(capture)
            atomic_json(provenance, dict(schema=SCHEMA, url=url, fetched_at=now(),
                                         sha256=hashlib.sha256(payload).hexdigest(), bytes=len(payload)))
            return value, capture
        except urllib.error.HTTPError as exc:
            if exc.code in {404, 410}:
                raise
            if attempt == retries:
                raise
        except (OSError, TimeoutError):
            if attempt == retries:
                raise
        time.sleep(min(2 ** attempt, 8))


def resolve_target(target, metadata, historical=None):
    row = dict(target)
    if historical is not None:
        source = historical
        row['digest_source'] = 'original_manifest'
        row['historical_sha256'] = source.get('sha256', '')
    else:
        files = [f for f in metadata.get('urls', []) if f.get('filename') == row['filename']]
        if len(files) != 1:
            row.update(status='unavailable' if not files else 'ambiguous', reason='exact_filename_missing' if not files else 'duplicate_exact_filename')
            return row
        source = files[0]
        row['digest_source'] = 'current_pypi_release_metadata'
    sha = source.get('sha256') if historical is not None else source.get('digests', {}).get('sha256')
    if not sha or not re.fullmatch(r'[a-fA-F0-9]{64}', sha):
        row.update(status='unresolved', reason='missing_or_invalid_sha256')
        return row
    checked_url(source['url'], 'files.pythonhosted.org')
    size = int(source['size'])
    if size < 0:
        raise ValueError('invalid_size')
    row.update(status='ready', url=source['url'], sha256=sha.lower(), size=str(size))
    return row


def resolve_release(key, targets, original, args):
    capture = None
    metadata = {}
    need_metadata = any((r['package'], r['version'], r['filename']) not in original for r in targets)
    error = None
    if need_metadata:
        try:
            metadata, capture = capture_release(*key, args.out, args.timeout, args.retries)
        except Exception as exc:
            error = f'{type(exc).__name__}: {exc}'[:500]
    rows = []
    for target in targets:
        historic = original.get((target['package'], target['version'], target['filename']))
        if error and historic is None:
            row = dict(target, status='metadata_unavailable', reason=error)
        else:
            try:
                row = resolve_target(target, metadata, historic)
            except Exception as exc:
                row = dict(target, status='unresolved', reason=f'{type(exc).__name__}: {exc}'[:500])
        if capture is not None and historic is None:
            row.update(metadata_capture=str(capture.relative_to(args.out)), metadata_sha256=digest_file(capture))
        rows.append(row)
    return rows


def summary(rows):
    return dict(count=len(rows), statuses=dict(Counter(r['status'] for r in rows)),
                ready_bytes=sum(int(r['size']) for r in rows if r['status'] == 'ready'),
                historical_digests=sum(bool(r.get('historical_sha256')) for r in rows))


def plan(args):
    rows = read_targets(args.targets)
    if args.limit:
        rows = rows[:args.limit]
    original = read_historical(args.original_manifest)
    args.out.mkdir(parents=True, exist_ok=True)
    runfile = args.out / 'run.json'
    target_digest = digest_file(args.targets)
    original_digest = digest_file(args.original_manifest) if args.original_manifest else None
    if runfile.exists():
        old = json.loads(runfile.read_text())
        if (old['targets_sha256'], old['target_count'], old.get('original_manifest_sha256')) != (target_digest, len(rows), original_digest):
            raise ValueError('run_inputs_changed: choose a new output directory')
    else:
        shutil.copyfile(args.targets, args.out / 'targets.csv')
        if args.original_manifest:
            shutil.copyfile(args.original_manifest, args.out / 'original_manifest.csv')
        atomic_json(runfile, dict(schema=SCHEMA, created_at=now(), targets_sha256=target_digest,
                                 target_count=len(rows), original_manifest_sha256=original_digest,
                                 selection='exact_project_version_filename; no latest-release substitution',
                                 counterparts='pending_original_manifest', negatives='pending_original_scan_and_prespecified_sample'))
    groups = defaultdict(list)
    for row in rows:
        groups[(row['package'], row['version'])].append(row)
    resolved = []
    with (args.out / 'planning_attempts.jsonl').open('a', encoding='utf-8') as journal, ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(resolve_release, key, entries, original, args) for key, entries in groups.items()]
        for index, future in enumerate(as_completed(futures), 1):
            batch = future.result()
            for row in batch:
                journal.write(json.dumps(dict(at=now(), **row), sort_keys=True) + '\n')
            journal.flush()
            resolved.extend(batch)
            if index % 100 == 0 or index == len(groups):
                status = dict(schema=SCHEMA, stage='planning', releases_done=index, releases_total=len(groups), **summary(resolved))
                atomic_json(args.out / 'status.json', status)
                print(json.dumps(status), flush=True)
    resolved.sort(key=lambda r: (r['package'], r['version'], r['filename']))
    assert {r['task_id'] for r in resolved} == {r['task_id'] for r in rows}
    write_csv(args.out / 'plan.csv', resolved)
    atomic_json(args.out / 'status.json', dict(schema=SCHEMA, stage='planned', **summary(resolved)))
    return 0


def download_one(row, args):
    result = dict(task_id=row['task_id'], package=row['package'], version=row['version'], filename=row['filename'],
                  local_path=row['local_path'], expected_sha256=row['sha256'], expected_size=int(row['size']),
                  digest_source=row['digest_source'], historical_sha256=row['historical_sha256'], started_at=now())
    destination = args.out / row['local_path']
    try:
        destination.resolve().relative_to(args.out.resolve())
        if destination.is_symlink():
            raise ValueError('destination_symlink')
        if destination.exists():
            if destination.stat().st_size == int(row['size']) and digest_file(destination) == row['sha256']:
                return result | dict(status='verified_existing', finished_at=now(), reason='')
            return result | dict(status='local_conflict', finished_at=now(), reason='existing_file_does_not_match_plan')
        destination.parent.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(args.out).free < int(row['size']) + 10 * 1024 ** 3:
            return result | dict(status='disk_limit', finished_at=now(), reason='reserve_10GiB')
        for attempt in range(1, args.retries + 1):
            temporary = destination.with_name(destination.name + '.part')
            try:
                checked_url(row['url'], 'files.pythonhosted.org')
                h = hashlib.sha256()
                size = 0
                with fetch(row['url'], args.timeout) as response, temporary.open('wb') as output:
                    for block in iter(lambda: response.read(1024 * 1024), b''):
                        size += len(block)
                        if size > int(row['size']):
                            raise ValueError('size_exceeds_plan')
                        h.update(block)
                        output.write(block)
                    output.flush()
                    os.fsync(output.fileno())
                if size != int(row['size']) or h.hexdigest() != row['sha256']:
                    raise ValueError('size_or_sha256_mismatch')
                temporary.replace(destination)
                return result | dict(status='downloaded_verified', attempt=attempt, actual_sha256=h.hexdigest(),
                                     actual_size=size, finished_at=now(), reason='')
            except Exception as exc:
                if temporary.exists():
                    temporary.unlink()
                if attempt == args.retries or isinstance(exc, ValueError) or isinstance(exc, urllib.error.HTTPError) and exc.code in {404, 410}:
                    raise
                time.sleep(min(2 ** attempt, 8))
    except Exception as exc:
        return result | dict(status='download_failed', finished_at=now(), reason=f'{type(exc).__name__}: {exc}'[:500])


def download(args):
    with (args.out / 'plan.csv').open(newline='') as handle:
        all_rows = list(csv.DictReader(handle))
    rows = [r for r in all_rows if r['status'] == 'ready']
    requested_bytes = sum(int(r['size']) for r in rows)
    if args.max_bytes is not None and requested_bytes > args.max_bytes:
        raise ValueError(f'planned_bytes_exceed_budget: {requested_bytes}')
    print(json.dumps(dict(stage='download_start', ready=len(rows), planned_bytes=requested_bytes)), flush=True)
    selected = {}
    with (args.out / 'download_attempts.jsonl').open('a', encoding='utf-8') as journal, ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(download_one, row, args) for row in rows]
        for index, future in enumerate(as_completed(futures), 1):
            result = future.result()
            selected[result['task_id']] = result
            journal.write(json.dumps(result, sort_keys=True) + '\n')
            journal.flush()
            if index % 50 == 0 or index == len(rows):
                os.fsync(journal.fileno())
                status = dict(schema=SCHEMA, stage='downloading', completed=index, scheduled=len(rows),
                              statuses=dict(Counter(r['status'] for r in selected.values())))
                atomic_json(args.out / 'status.json', status)
                print(json.dumps(status), flush=True)
    verified = [r for r in selected.values() if r['status'] in {'downloaded_verified', 'verified_existing'}]
    final = dict(schema=SCHEMA, stage='download_pass_finished', planned_targets=len(all_rows),
                 resolved_targets=len(rows), verified_artifacts=len(verified), verified_bytes=sum(r['expected_size'] for r in verified),
                 statuses=dict(Counter(r['status'] for r in selected.values())),
                 unresolved_plan_statuses=dict(Counter(r['status'] for r in all_rows if r['status'] != 'ready')),
                 original_manifest_verified_artifacts=sum(bool(r['historical_sha256']) for r in verified),
                 historical_identity_verification='pending_original_manifest' if any(not r['historical_sha256'] for r in verified) else 'original_manifest',
                 counterparts='pending_original_manifest', negatives='pending_original_scan_and_prespecified_sample', finished_at=now())
    atomic_json(args.out / 'status.json', final)
    atomic_json(args.out / 'download_results.json', dict(schema=SCHEMA, results=sorted(selected.values(), key=lambda r: r['task_id'])))
    print(json.dumps(final), flush=True)
    return 0 if len(verified) == len(rows) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['plan', 'download'])
    parser.add_argument('--targets', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--original-manifest', type=Path)
    parser.add_argument('--workers', type=int, default=8)
    parser.add_argument('--timeout', type=int, default=60)
    parser.add_argument('--retries', type=int, default=3)
    parser.add_argument('--limit', type=int)
    parser.add_argument('--max-bytes', type=int)
    args = parser.parse_args()
    if args.workers < 1 or args.retries < 1 or args.timeout < 1 or args.limit is not None and args.limit < 1:
        parser.error('workers, retries, timeout and limit must be positive')
    if args.command == 'plan' and not args.targets:
        parser.error('plan requires --targets')
    return plan(args) if args.command == 'plan' else download(args)


if __name__ == '__main__':
    raise SystemExit(main())
