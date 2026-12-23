"""Data collectors for PycLens study inputs."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Sequence


PYPI_JSON_URL = "https://pypi.org/pypi/{name}/json"
PYPI_DISTRIBUTIONS = ("wheel", "sdist")
DOWNLOAD_FIELDNAMES = [
    "package",
    "version",
    "filename",
    "packagetype",
    "python_version",
    "url",
    "size",
    "sha256",
    "local_path",
    "status",
    "error",
]


@dataclass(frozen=True)
class CollectionConfig:
    data_dir: Path
    out_dir: Path | None
    csv_out: Path | None
    json_out: Path | None
    include: Sequence[str]
    max_files_per_kind: int
    timeout: int
    delay: float
    force: bool
    quiet: bool
    max_age_years: int | None
    workers: int


@dataclass
class DownloadRecord:
    package: str
    version: str
    filename: str
    packagetype: str
    python_version: str
    url: str
    size: int
    sha256: str
    local_path: str
    status: str
    error: str = ""


class DataCollector(ABC):
    source_name: str

    def __init__(self, config: CollectionConfig) -> None:
        self.config = config

    @abstractmethod
    def collect(self, packages: Sequence[str]) -> list[DownloadRecord]:
        """Collect source data for the supplied package names."""

    @abstractmethod
    def default_artifact_dir(self) -> Path:
        """Return the default artifact directory for this source."""

    @abstractmethod
    def default_manifest_path(self) -> Path:
        """Return the default CSV manifest path for this source."""

    def artifact_dir(self) -> Path:
        return self.config.out_dir or self.default_artifact_dir()

    def manifest_path(self) -> Path:
        return self.config.csv_out or self.default_manifest_path()

    def progress(self, message: str) -> None:
        if not self.config.quiet:
            print(message)

    def write_outputs(self, records: Sequence[DownloadRecord]) -> Path:
        csv_out = self.manifest_path()
        csv_out.parent.mkdir(parents=True, exist_ok=True)
        with csv_out.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=DOWNLOAD_FIELDNAMES)
            writer.writeheader()
            writer.writerows(asdict(record) for record in records)

        if self.config.json_out:
            self.config.json_out.parent.mkdir(parents=True, exist_ok=True)
            manifest = {
                "component": "data_collection",
                "source": self.source_name,
                "records": [asdict(record) for record in records],
            }
            self.config.json_out.write_text(
                json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )

        return csv_out


class PyPICollector(DataCollector):
    source_name = "pypi"

    def project_metadata(self, package: str, url: str) -> dict:
        return fetch_json(url, self.config.timeout)

    def default_artifact_dir(self) -> Path:
        return self.config.data_dir / "artifacts" / self.source_name

    def default_manifest_path(self) -> Path:
        return self.config.data_dir / "sources" / self.source_name / "manifest.csv"

    def repository_evidence_path(self, package: str) -> Path:
        key = hashlib.sha256(package.encode("utf-8")).hexdigest()
        return self.manifest_path().parent / "repository_checks" / f"{key}.json"

    def has_repository_evidence(self, package: str) -> bool:
        try:
            evidence = json.loads(self.repository_evidence_path(package).read_text())
            return evidence.get("policy") == "repository-attribute-v1" and evidence.get("status") != "unresolved"
        except (OSError, ValueError):
            return False

    def collect(self, packages: Sequence[str]) -> list[DownloadRecord]:
        out_dir = self.artifact_dir()
        include = tuple(self.config.include or PYPI_DISTRIBUTIONS)
        cutoff = upload_cutoff(self.config.max_age_years)
        workers = max(1, self.config.workers)
        existing_records = [] if self.config.force else read_download_records(self.manifest_path())
        completed_packages = completed_package_names(existing_records)
        completed_packages = {name for name in completed_packages if self.has_repository_evidence(name)}
        pending_packages = [package for package in packages if package not in completed_packages]
        records: list[DownloadRecord] = list(existing_records)

        self.progress(
            "collecting PyPI artifacts: packages={packages}, pending={pending}, skipped={skipped}, include={include}, max_age_years={age}, workers={workers}, output={out}".format(
                packages=len(packages),
                pending=len(pending_packages),
                skipped=len(packages) - len(pending_packages),
                include=",".join(include),
                age=self.config.max_age_years if self.config.max_age_years is not None else "all",
                workers=workers,
                out=out_dir,
            )
        )

        if not pending_packages:
            return records

        if workers == 1:
            for package_index, package in enumerate(pending_packages, start=1):
                package_records = self.collect_package(package, package_index, len(pending_packages), out_dir, include, cutoff)
                append_download_records(self.manifest_path(), package_records)
                records.extend(package_records)
            return records

        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(
                    self.collect_package,
                    package,
                    package_index,
                    len(pending_packages),
                    out_dir,
                    include,
                    cutoff,
                ): package
                for package_index, package in enumerate(pending_packages, start=1)
            }
            for future in as_completed(futures):
                package_records = future.result()
                append_download_records(self.manifest_path(), package_records)
                records.extend(package_records)

        return records

    def collect_package(
        self,
        package: str,
        package_index: int,
        package_count: int,
        out_dir: Path,
        include: Sequence[str],
        cutoff: datetime | None,
    ) -> list[DownloadRecord]:
        records: list[DownloadRecord] = []
        package_key = urllib.parse.quote(package)
        metadata_url = PYPI_JSON_URL.format(name=package_key)
        self.progress(f"[{package_index}/{package_count}] metadata {package}")
        try:
            project = self.project_metadata(package, metadata_url)
            version = project["info"]["version"]
            evidence = verify_public_repository(project, self.config.timeout)
            evidence.update(package=package, version=version, policy="repository-attribute-v1")
            evidence_path = self.repository_evidence_path(package)
            evidence_path.parent.mkdir(parents=True, exist_ok=True)
            with evidence_path.with_suffix(".jsonl").open("a", encoding="utf-8") as history:
                history.write(json.dumps(evidence, sort_keys=True) + "\n")
            temporary = evidence_path.with_suffix(".tmp")
            temporary.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            temporary.replace(evidence_path)
            release_files = select_release_files(
                project,
                include,
                self.config.max_files_per_kind,
                cutoff,
            )
            if not release_files:
                self.progress(
                    f"[{package_index}/{package_count}] no recent matching release files for {package} {version}"
                )
                return [
                    DownloadRecord(
                        package=package,
                        version=version,
                        filename="",
                        packagetype="",
                        python_version="",
                        url=metadata_url,
                        size=0,
                        sha256="",
                        local_path="",
                        status="no_recent_release_files",
                    )
                ]

            for file_index, file_info in enumerate(release_files, start=1):
                filename = file_info["filename"]
                dest = out_dir / package / version / filename
                expected_sha256 = file_info.get("digests", {}).get("sha256", "")
                expected_size = int(file_info.get("size", 0))
                if dest.exists() and not self.config.force and file_is_complete(dest, expected_sha256, expected_size):
                    status = "exists"
                else:
                    self.progress(
                        f"[{package_index}/{package_count}] download {file_index}/{len(release_files)} {filename}"
                    )
                    download_file(file_info["url"], dest, self.config.timeout, expected_size)
                    status = "downloaded" if not dest.exists() else "downloaded"

                actual_sha256 = sha256_file(dest)
                if expected_sha256 and actual_sha256 != expected_sha256:
                    status = "sha256_mismatch"

                records.append(
                    DownloadRecord(
                        package=package,
                        version=version,
                        filename=filename,
                        packagetype=file_info.get("packagetype", ""),
                        python_version=file_info.get("python_version", ""),
                        url=file_info["url"],
                        size=int(file_info.get("size", 0)),
                        sha256=actual_sha256,
                        local_path=str(dest),
                        status=status,
                    )
                )
                self.progress(
                    f"[{package_index}/{package_count}] {status} {filename} sha256={actual_sha256[:12]}"
                )
                time.sleep(self.config.delay)
        except (OSError, urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
            self.progress(f"[{package_index}/{package_count}] error {package}: {type(exc).__name__}: {exc}")
            records.append(
                DownloadRecord(
                    package=package,
                    version="",
                    filename="",
                    packagetype="",
                    python_version="",
                    url=metadata_url,
                    size=0,
                    sha256="",
                    local_path="",
                    status="error",
                    error=f"{type(exc).__name__}: {exc}",
                )
            )
        return records


class SuspiciousPyPICollector(PyPICollector):
    source_name = "suspicious_pypi"


class GitHubReleaseCollector(DataCollector):
    source_name = "github_releases"

    def default_artifact_dir(self) -> Path:
        return self.config.data_dir / "artifacts" / self.source_name

    def default_manifest_path(self) -> Path:
        return self.config.data_dir / "sources" / self.source_name / "manifest.csv"

    def collect(self, repos: Sequence[str]) -> list[DownloadRecord]:
        out_dir = self.artifact_dir()
        records: list[DownloadRecord] = []
        self.progress(f"collecting GitHub release assets: repos={len(repos)}, output={out_dir}")

        for repo_index, repo in enumerate(repos, start=1):
            api_url = f"https://api.github.com/repos/{repo}/releases/latest"
            self.progress(f"[{repo_index}/{len(repos)}] metadata {repo}")
            try:
                release = fetch_json(api_url, self.config.timeout)
                tag = release.get("tag_name", "")
                assets = select_github_assets(release, self.config.include, self.config.max_files_per_kind)
                assets.extend(select_github_source_archives(release, self.config.include))
                if not assets:
                    self.progress(f"[{repo_index}/{len(repos)}] no matching release assets for {repo} {tag}")
                    records.append(
                        DownloadRecord(
                            package=repo,
                            version=tag,
                            filename="",
                            packagetype="github_release",
                            python_version="",
                            url=api_url,
                            size=0,
                            sha256="",
                            local_path="",
                            status="no_release_assets",
                        )
                    )
                    continue

                owner_repo = repo.replace("/", "__")
                for asset_index, asset in enumerate(assets, start=1):
                    filename = asset["name"]
                    dest = out_dir / owner_repo / tag / filename
                    expected_size = int(asset.get("size", 0))
                    if dest.exists() and not self.config.force and file_is_complete(dest, "", expected_size):
                        status = "exists"
                    else:
                        self.progress(
                            f"[{repo_index}/{len(repos)}] download {asset_index}/{len(assets)} {filename}"
                        )
                        download_file(asset["browser_download_url"], dest, self.config.timeout, expected_size)
                        status = "downloaded"
                    digest = sha256_file(dest)
                    records.append(
                        DownloadRecord(
                            package=repo,
                            version=tag,
                            filename=filename,
                            packagetype=artifact_kind(Path(filename)),
                            python_version="",
                            url=asset["browser_download_url"],
                            size=int(asset.get("size", 0)),
                            sha256=digest,
                            local_path=str(dest),
                            status=status,
                        )
                    )
                    self.progress(f"[{repo_index}/{len(repos)}] {status} {filename} sha256={digest[:12]}")
                    time.sleep(self.config.delay)
            except (OSError, urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
                self.progress(f"[{repo_index}/{len(repos)}] error {repo}: {type(exc).__name__}: {exc}")
                records.append(
                    DownloadRecord(
                        package=repo,
                        version="",
                        filename="",
                        packagetype="github_release",
                        python_version="",
                        url=api_url,
                        size=0,
                        sha256="",
                        local_path="",
                        status="error",
                        error=f"{type(exc).__name__}: {exc}",
                    )
                )

        return records


def repository_candidates(project: dict) -> list[dict]:
    """Extract declared links, without guessing a repository from package names."""
    info = project.get("info") or {}
    links = dict(info.get("project_urls") or {})
    links["home_page"] = info.get("home_page")
    links["download_url"] = info.get("download_url")
    candidates = {}
    for label, raw in sorted(links.items()):
        if not isinstance(raw, str):
            continue
        try:
            parsed = urllib.parse.urlsplit(raw.strip())
            if parsed.scheme not in {"http", "https"} or parsed.username or parsed.password or parsed.port:
                continue
            host = parsed.hostname
            parts = parsed.path.strip("/").split("/")
            if host == "github.com":
                parts = parts[:2]
            elif host == "gitlab.com":
                # GitLab uses /-/ for issue, tree and other project subpages.
                parts = parts[:parts.index("-")] if "-" in parts else parts
            else:
                continue
            if len(parts) < 2:
                continue
            parts[-1] = parts[-1].removesuffix(".git")
            if any(not re.fullmatch(r"[A-Za-z0-9_.-]+", part) or part in {".", ".."} for part in parts):
                continue
            name = "/".join(parts)
            url = f"https://{host}/{name}"
            api = (f"https://api.github.com/repos/{name}" if host == "github.com" else
                   "https://gitlab.com/api/v4/projects/" + urllib.parse.quote(name, safe=""))
            candidates.setdefault(url, dict(url=url, api_url=api, host=host, metadata_label=label, metadata_url=raw))
        except ValueError:
            continue
    return [candidates[key] for key in sorted(candidates)]


class RepositoryRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlsplit(newurl)
        if parsed.scheme != "https" or parsed.netloc != urllib.parse.urlsplit(req.full_url).netloc:
            raise urllib.error.URLError("Repository API redirected outside its HTTPS host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_repository_json(url: str, timeout: int) -> dict:
    # Explicit anonymous access: no credentials, cookies or environment tokens.
    request = urllib.request.Request(url, headers={"User-Agent": "PycLens-study-tool/0.1", "Accept": "application/json"})
    with urllib.request.build_opener(RepositoryRedirectHandler()).open(request, timeout=timeout) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Repository response too large")
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("Repository response is not an object")
    return payload


def verify_public_repository(project: dict, timeout: int) -> dict:
    checks = []
    info = project.get("info") or {}
    result = dict(checked_at=datetime.now(timezone.utc).isoformat(), status="no_supported_link", checks=checks,
                  declared_links={key: info.get(key) for key in ("project_urls", "home_page", "download_url")})
    for candidate in repository_candidates(project):
        check = dict(candidate)
        checks.append(check)
        try:
            payload = fetch_repository_json(candidate["api_url"], timeout)
            public = (payload.get("private") is False if candidate["host"] == "github.com" else
                      payload.get("visibility") == "public")
            # A valid project identity is required, not merely an HTTP 200 page.
            canonical = payload.get("html_url") if candidate["host"] == "github.com" else payload.get("web_url")
            identity = payload.get("full_name") if candidate["host"] == "github.com" else payload.get("path_with_namespace")
            valid = bool(payload.get("id") and identity and isinstance(canonical, str) and
                         canonical.startswith("https://" + candidate["host"] + "/"))
            check.update(status="verified_public" if public and valid else "not_verified",
                         repository_id=payload.get("id"), canonical_url=canonical,
                         visibility=payload.get("visibility"), private=payload.get("private"))
            if check["status"] == "verified_public":
                result.update(status="verified_public", repository_url=canonical)
                return result
        except urllib.error.HTTPError as exc:
            check.update(status="unavailable" if exc.code in {404, 410} else "unresolved", http_status=exc.code,
                         retry_after=exc.headers.get("Retry-After") if exc.headers else None)
        except (OSError, ValueError, urllib.error.URLError) as exc:
            check.update(status="unresolved", error=f"{type(exc).__name__}: {exc}")
    if checks:
        result["status"] = "unresolved" if any(c["status"] == "unresolved" for c in checks) else "not_verified"
    return result


def fetch_json(url: str, timeout: int) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "PycLens-study-tool/0.1"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def read_download_records(path: Path) -> list[DownloadRecord]:
    if not path.exists():
        return []
    records: list[DownloadRecord] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            records.append(
                DownloadRecord(
                    package=row.get("package", ""),
                    version=row.get("version", ""),
                    filename=row.get("filename", ""),
                    packagetype=row.get("packagetype", ""),
                    python_version=row.get("python_version", ""),
                    url=row.get("url", ""),
                    size=int(row.get("size") or 0),
                    sha256=row.get("sha256", ""),
                    local_path=row.get("local_path", ""),
                    status=row.get("status", ""),
                    error=row.get("error", ""),
                )
            )
    return records


def append_download_records(path: Path, records: Sequence[DownloadRecord]) -> None:
    if not records:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=DOWNLOAD_FIELDNAMES)
        if write_header:
            writer.writeheader()
        writer.writerows(asdict(record) for record in records)


def completed_package_names(records: Sequence[DownloadRecord]) -> set[str]:
    package_records: dict[str, list[DownloadRecord]] = {}
    for record in records:
        if record.package:
            package_records.setdefault(record.package, []).append(record)

    completed: set[str] = set()
    for package, items in package_records.items():
        terminal_missing = [
            record for record in items
            if record.status in {"package_not_found", "no_recent_release_files"}
        ]
        if terminal_missing:
            completed.add(package)
            continue

        successful = [
            record for record in items
            if record.status not in {"error", "sha256_mismatch"}
            and record.filename
            and record.local_path
        ]
        if successful and all(local_record_available(record) for record in successful):
            completed.add(package)
    return completed


def local_record_available(record: DownloadRecord) -> bool:
    return bool(record.local_path) and file_is_complete(Path(record.local_path), record.sha256, record.size)


def distribution_kind(file_info: dict) -> str:
    packagetype = file_info.get("packagetype", "")
    if packagetype == "bdist_wheel":
        return "wheel"
    if packagetype == "sdist":
        return "sdist"
    return "other"


def select_release_files(
    project: dict,
    include: Sequence[str],
    max_files_per_kind: int,
    cutoff: datetime | None,
) -> list[dict]:
    version = project["info"]["version"]
    files = list(project["releases"].get(version, []))
    selected: list[dict] = []

    for kind in include:
        kind_files = [
            item
            for item in files
            if distribution_kind(item) == kind and is_recent_upload(item, cutoff)
        ]
        kind_files.sort(key=lambda item: item.get("filename", ""))
        selected.extend(kind_files[:max_files_per_kind])

    return selected


def upload_cutoff(max_age_years: int | None) -> datetime | None:
    if max_age_years is None:
        return None
    if max_age_years < 1:
        raise ValueError("max_age_years must be positive")
    return datetime.now(timezone.utc) - timedelta(days=365 * max_age_years)


def is_recent_upload(file_info: dict, cutoff: datetime | None) -> bool:
    if cutoff is None:
        return True
    uploaded_at = parse_upload_time(file_info)
    return uploaded_at is not None and uploaded_at >= cutoff


def parse_upload_time(file_info: dict) -> datetime | None:
    raw = file_info.get("upload_time_iso_8601") or file_info.get("upload_time")
    if not raw:
        return None
    value = str(raw).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def select_github_assets(release: dict, include: Sequence[str], max_files_per_kind: int) -> list[dict]:
    assets = list(release.get("assets", []))
    if not include:
        selected = assets[:max_files_per_kind]
    else:
        selected = [
            asset
            for asset in assets
            if artifact_kind(Path(asset.get("name", ""))) in include
        ][:max_files_per_kind]
    return [asset for asset in selected if asset.get("browser_download_url")]


def select_github_source_archives(release: dict, include: Sequence[str]) -> list[dict]:
    if include and "archive" not in include:
        return []
    tag = release.get("tag_name", "latest")
    archives = []
    if release.get("zipball_url"):
        archives.append(
            {
                "name": f"{tag}.zip",
                "browser_download_url": release["zipball_url"],
                "size": 0,
            }
        )
    if release.get("tarball_url"):
        archives.append(
            {
                "name": f"{tag}.tar.gz",
                "browser_download_url": release["tarball_url"],
                "size": 0,
            }
        )
    return archives


def artifact_kind(path: Path) -> str:
    suffixes = "".join(path.suffixes).lower()
    if suffixes.endswith(".whl"):
        return "wheel"
    if suffixes.endswith(".zip"):
        return "zip"
    if suffixes.endswith((".tar.gz", ".tgz", ".tar", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")):
        return "archive"
    if suffixes.endswith(".pyc"):
        return "pyc"
    if suffixes.endswith(".py"):
        return "source"
    return "other"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_is_complete(path: Path, expected_sha256: str, expected_size: int) -> bool:
    try:
        if expected_size and path.stat().st_size != expected_size:
            return False
        if expected_sha256 and sha256_file(path) != expected_sha256:
            return False
        return True
    except OSError:
        return False


def download_file(url: str, dest: Path, timeout: int, expected_size: int = 0) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    resume_at = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": "PycLens-study-tool/0.1"}
    if resume_at:
        headers["Range"] = f"bytes={resume_at}-"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        mode = "ab" if resume_at and getattr(response, "status", None) == 206 else "wb"
        with part.open(mode) as handle:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
    if expected_size and part.stat().st_size != expected_size:
        raise OSError(f"incomplete download for {dest}: expected {expected_size}, got {part.stat().st_size}")
    os.replace(part, dest)
