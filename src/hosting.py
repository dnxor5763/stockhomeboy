"""미디어를 공개 URL로 올리기. 인스타/스레드 API는 파일 업로드가 아니라 'URL'을 받아서 직접 가져간다."""
from __future__ import annotations

import logging
import mimetypes
import os
import shutil
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests

log = logging.getLogger(__name__)


def _run(cmd: list[str], cwd: Path | None = None) -> str:
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _pages_base() -> str:
    if os.getenv("PAGES_BASE_URL"):
        return os.environ["PAGES_BASE_URL"].rstrip("/") + "/"
    repo = os.environ["GITHUB_REPOSITORY"]  # owner/name
    owner, name = repo.split("/")
    if name.lower() == f"{owner.lower()}.github.io":
        return f"https://{owner.lower()}.github.io/"
    return f"https://{owner.lower()}.github.io/{name}/"


def _wait_public(urls: list[str], timeout: int = 900) -> None:
    deadline = time.time() + timeout
    pending = list(urls)
    while pending and time.time() < deadline:
        still = []
        for u in pending:
            try:
                r = requests.head(u, timeout=15, allow_redirects=True)
                if r.status_code != 200:
                    still.append(u)
            except requests.RequestException:
                still.append(u)
        pending = still
        if pending:
            time.sleep(15)
    if pending:
        raise TimeoutError(f"공개 URL 준비 안 됨: {pending}")


def upload_github_pages(files: list[Path], run_id: str, keep_days: int) -> list[str]:
    # 현재 체크아웃의 인증 정보를 그대로 쓰도록 git worktree 사용
    work = Path("_pages").resolve()
    if work.exists():
        subprocess.run(["git", "worktree", "remove", "--force", str(work)], capture_output=True)
        shutil.rmtree(work, ignore_errors=True)
    has_branch = subprocess.run(["git", "fetch", "--depth", "1", "origin", "gh-pages:refs/remotes/origin/gh-pages"],
                                capture_output=True).returncode == 0
    if has_branch:
        _run(["git", "worktree", "add", "-B", "gh-pages", str(work), "origin/gh-pages"])
    else:
        _run(["git", "worktree", "add", "--detach", str(work)])
        _run(["git", "checkout", "--orphan", "gh-pages"], work)
        _run(["git", "rm", "-rf", "--quiet", "."], work)
    for k, default in (("user.name", "github-actions[bot]"),
                       ("user.email", "41898282+github-actions[bot]@users.noreply.github.com")):
        if subprocess.run(["git", "config", "--get", k], capture_output=True).returncode != 0:
            _run(["git", "config", k, default], work)

    media = work / "media"
    media.mkdir(parents=True, exist_ok=True)
    (work / ".nojekyll").touch()
    cutoff = datetime.now() - timedelta(days=keep_days)
    for d in media.iterdir():
        try:
            if datetime.strptime(d.name[:8], "%Y%m%d") < cutoff:
                shutil.rmtree(d)
        except ValueError:
            pass

    dest = media / run_id
    dest.mkdir(exist_ok=True)
    for f in files:
        shutil.copy2(f, dest / f.name)
    _run(["git", "add", "-A"], work)
    _run(["git", "commit", "-m", f"media {run_id}"], work)
    _run(["git", "push", "origin", "HEAD:gh-pages"], work)

    base = _pages_base()
    urls = [f"{base}media/{run_id}/{f.name}" for f in files]
    log.info("GitHub Pages 배포 대기...")
    _wait_public(urls)
    return urls


def upload_s3(files: list[Path], run_id: str) -> list[str]:
    import boto3
    s3 = boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT_URL") or None)
    bucket = os.environ["S3_BUCKET"]
    base = os.environ["S3_PUBLIC_BASE_URL"].rstrip("/")
    urls = []
    for f in files:
        key = f"media/{run_id}/{f.name}"
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        s3.upload_file(str(f), bucket, key, ExtraArgs={"ContentType": ctype})
        urls.append(f"{base}/{key}")
    _wait_public(urls, timeout=120)
    return urls


def upload(files: list[Path], run_id: str, hcfg: dict) -> list[str]:
    provider = hcfg.get("provider", "github_pages")
    if provider == "s3":
        return upload_s3(files, run_id)
    return upload_github_pages(files, run_id, hcfg.get("keep_days", 14))
