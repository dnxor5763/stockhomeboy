"""Instagram Graph API / Threads API 업로드.

Instagram (Instagram 로그인 방식 API, 비즈니스/크리에이터 계정 필요)
  IG_USER_ID, IG_ACCESS_TOKEN
Threads
  THREADS_USER_ID, THREADS_ACCESS_TOKEN
"""
from __future__ import annotations

import logging
import os
import time

import requests

log = logging.getLogger(__name__)


class PublishError(RuntimeError):
    pass


def _env(*names: str) -> list[str]:
    missing = [n for n in names if not os.getenv(n, "").strip()]
    if missing:
        raise PublishError(f"GitHub Secrets에 값이 없음: {', '.join(missing)}")
    return [os.environ[n].strip() for n in names]


def _call(method: str, url: str, **params) -> dict:
    for attempt in range(4):
        r = requests.request(method, url, params=params, timeout=60)
        if r.status_code < 500 and r.status_code != 429:
            break
        time.sleep(5 * (attempt + 1))
    data = r.json() if r.content else {}
    if r.status_code >= 400 or "error" in data:
        raise PublishError(f"{url} → {r.status_code} {data}")
    return data


def _wait(base: str, cid: str, token: str, field: str, ok: str, bad: set[str], timeout: int = 600):
    deadline = time.time() + timeout
    while time.time() < deadline:
        st = _call("GET", f"{base}/{cid}", fields=field, access_token=token).get(field)
        if st == ok:
            return
        if st in bad:
            detail = _call("GET", f"{base}/{cid}", fields="id,status,error_message" if "threads" in base
                           else "id,status,status_code", access_token=token)
            raise PublishError(f"컨테이너 {cid} 처리 실패: {detail}")
        time.sleep(6)
    raise PublishError(f"컨테이너 {cid} 처리 시간 초과")


# ── Instagram ──────────────────────────────────────────────────
def instagram(kind: str, urls: list[str], caption: str, base: str) -> str:
    uid, tok = _env("IG_USER_ID", "IG_ACCESS_TOKEN")
    ep = f"{base}/{uid}/media"
    wait = lambda c: _wait(base, c, tok, "status_code", "FINISHED", {"ERROR", "EXPIRED"})  # noqa: E731

    if kind == "reel":
        cid = _call("POST", ep, media_type="REELS", video_url=urls[0], caption=caption,
                    share_to_feed="true", access_token=tok)["id"]
        wait(cid)
    elif kind == "carousel":
        children = []
        for u in urls[:10]:
            c = _call("POST", ep, image_url=u, is_carousel_item="true", access_token=tok)["id"]
            children.append(c)
        for c in children:
            wait(c)
        cid = _call("POST", ep, media_type="CAROUSEL", children=",".join(children),
                    caption=caption, access_token=tok)["id"]
        wait(cid)
    else:
        cid = _call("POST", ep, image_url=urls[0], caption=caption, access_token=tok)["id"]
        wait(cid)

    media_id = _call("POST", f"{base}/{uid}/media_publish", creation_id=cid, access_token=tok)["id"]
    log.info("Instagram 게시 완료: %s", media_id)
    return media_id


# ── Threads ────────────────────────────────────────────────────
def threads(kind: str, urls: list[str], text: str, base: str) -> str:
    uid, tok = _env("THREADS_USER_ID", "THREADS_ACCESS_TOKEN")
    ep = f"{base}/{uid}/threads"
    text = text[:500]
    wait = lambda c: _wait(base, c, tok, "status", "FINISHED", {"ERROR", "EXPIRED"})  # noqa: E731

    if kind == "reel":
        cid = _call("POST", ep, media_type="VIDEO", video_url=urls[0], text=text, access_token=tok)["id"]
    elif kind == "carousel":
        children = [_call("POST", ep, media_type="IMAGE", image_url=u, is_carousel_item="true",
                          access_token=tok)["id"] for u in urls[:20]]
        for c in children:
            wait(c)
        cid = _call("POST", ep, media_type="CAROUSEL", children=",".join(children), text=text,
                    access_token=tok)["id"]
    else:
        cid = _call("POST", ep, media_type="IMAGE", image_url=urls[0], text=text, access_token=tok)["id"]
    wait(cid)
    post_id = _call("POST", f"{base}/{uid}/threads_publish", creation_id=cid, access_token=tok)["id"]
    log.info("Threads 게시 완료: %s", post_id)
    return post_id
