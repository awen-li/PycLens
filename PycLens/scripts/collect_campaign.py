#!/usr/bin/env python3
"""Collect a resumable PyPI census with a fixed lower upload cutoff."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import sys
from packaging.version import InvalidVersion, Version

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cli import fetch_pypi_names
from collectors import (CollectionConfig, PyPICollector, append_download_records,
                        completed_package_names, read_download_records, parse_upload_time)


def project_as_of(project, end_exclusive):
    """Reconstruct available release candidates; never use today's latest pointer."""
    releases = {}
    versions = []
    for version, files in project.get("releases", {}).items():
        available = [item for item in files if (uploaded := parse_upload_time(item)) is not None
                     and uploaded < end_exclusive]
        if not available:
            continue
        releases[version] = available
        try:
            versions.append((Version(version), version))
        except InvalidVersion:
            continue
    stable = [item for item in versions if not item[0].is_prerelease and not item[0].is_devrelease]
    selected = max(stable or versions, default=(None, ""))[1]
    return {**project, "info": {**project.get("info", {}), "version": selected}, "releases": releases}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temp.replace(path)


class CampaignCollector(PyPICollector):
    end_exclusive = None

    def project_metadata(self, package, url):
        key = hashlib.sha256(package.encode()).hexdigest()
        path = self.config.data_dir / "metadata" / key[:2] / (key + ".json")
        if path.exists():
            payload = json.loads(path.read_text())["payload"]
        else:
            payload = super().project_metadata(package, url)
            save(path, {"package": package, "url": url, "fetched_at": datetime.now(timezone.utc).isoformat(), "payload": payload})
        return project_as_of(payload, self.end_exclusive) if self.end_exclusive else payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--end-date", help="Inclusive UTC end date, YYYY-MM-DD")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("workers must be positive")
    root = args.data_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    lock = (root / "campaign.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    config_path = root / "campaign.json"
    names_path = root / "inputs" / "pypi_packages.txt"
    if config_path.exists():
        campaign = json.loads(config_path.read_text())
        if campaign["workers"] != args.workers:
            raise ValueError("Worker count differs from saved campaign")
        if campaign.get("end_date") != args.end_date:
            raise ValueError("End date differs from saved campaign; use a new data directory")
    else:
        now = datetime.now(timezone.utc)
        campaign = {"started_at": now.isoformat(), "cutoff": (now - timedelta(days=1825)).isoformat(),
                    "workers": args.workers, "max_age_days": 1825, "repository_policy": "attribute_only",
                    "selection": "latest at metadata fetch; first wheel and sdist by filename",
                    "snapshot_kind": "frozen package list; per-project metadata captured over collection interval"}
        if args.end_date:
            end = datetime.strptime(args.end_date, "%Y-%m-%d").replace(tzinfo=timezone.utc) + timedelta(days=1)
            campaign.update(end_date=args.end_date, end_exclusive=end.isoformat(),
                            cutoff=(end - timedelta(days=1825)).isoformat(),
                            selection="highest PEP 440 stable release with files uploaded before end; prerelease fallback only if no stable; first eligible wheel and sdist by filename",
                            snapshot_kind="historical-window reconstruction from currently available PyPI index and metadata; not an exact historical snapshot")
        save(config_path, campaign)
    if not names_path.exists():
        print("Fetching current PyPI package index", flush=True)
        names = fetch_pypi_names(120)
        names_path.parent.mkdir(parents=True, exist_ok=True)
        temp = names_path.with_suffix(".tmp")
        temp.write_text("\n".join(names) + "\n")
        temp.replace(names_path)
    raw = names_path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if campaign.get("package_list_sha256", digest) != digest:
        raise ValueError("Frozen package list changed")
    names = raw.decode().splitlines()
    campaign.update(package_list_sha256=digest, packages=len(names))
    save(config_path, campaign)
    config = CollectionConfig(root, None, None, None, ("wheel", "sdist"), 1, 30, 0.2, False, False, 5, args.workers)
    collector = CampaignCollector(config)
    if campaign.get("end_exclusive"):
        collector.end_exclusive = datetime.fromisoformat(campaign["end_exclusive"])
    prior = read_download_records(collector.manifest_path())
    done = completed_package_names(prior)
    # Completed artifacts are not redownloaded merely to retry repository checks.
    pending = [name for name in names if name not in done]
    counts = Counter(record.status for record in prior)
    completed = len(names) - len(pending)
    cutoff = datetime.fromisoformat(campaign["cutoff"])
    def status(state):
        save(root / "status.json", {"state": state, "updated_at": datetime.now(timezone.utc).isoformat(),
             "workers": args.workers, "packages": len(names), "packages_processed": completed,
             "record_status_counts": dict(counts), "cutoff": campaign["cutoff"]})
    status("running")
    print(f"Starting {args.workers} workers: {len(pending)} pending packages; cutoff={cutoff.isoformat()}", flush=True)
    try:
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            for start in range(0, len(pending), 64):
                if shutil.disk_usage(root).free < 20 * 1024**3:
                    raise RuntimeError("Stopping collection: less than 20 GiB free disk space")
                futures = [executor.submit(collector.collect_package, name, start + i + 1,
                           len(pending), collector.artifact_dir(), config.include, cutoff)
                           for i, name in enumerate(pending[start:start + 64])]
                for future in as_completed(futures):
                    records = future.result()
                    append_download_records(collector.manifest_path(), records)
                    counts.update(record.status for record in records)
                    completed += 1
                    status("running")
        status("collection_pass_finished")
    except BaseException:
        status("interrupted_or_failed")
        raise


if __name__ == "__main__":
    main()
