#!/usr/bin/env python3
"""하루 1회(또는 여러 번) 실행: 주제 선정 → 대본 → 카드/릴스 렌더 → 업로드 → 인스타·스레드 게시.

사용법
  python main.py --dry-run              # 만들기만 하고 업로드 안 함 (out/ 폴더 확인)
  python main.py                        # 실제 게시
  python main.py --format reel --topic nvda_today
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from src import hosting, market, publish
from src.render_cards import render_slides
from src.render_reel import build_reel
from src.topics import TOPICS, pick_topic
from src.writer import write_script

ROOT = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))
HISTORY = ROOT / "state/history.json"
log = logging.getLogger("main")


def load_history() -> list[dict]:
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def save_history(h: list[dict]) -> None:
    HISTORY.parent.mkdir(exist_ok=True)
    HISTORY.write_text(json.dumps(h[-200:], ensure_ascii=False, indent=1))


def build_caption(script: dict, cfg: dict) -> str:
    tags = list(dict.fromkeys(script["hashtags"] + cfg.get("hashtags_base", [])))[:25]
    cap = (f"{script['caption'].strip()}\n\n"
           f"⚠️ {cfg['brand']['disclaimer']}\n\n"
           + " ".join(f"#{t}" for t in tags))
    return cap[:2200]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--format", choices=["reel", "card"])
    ap.add_argument("--topic", choices=[t["id"] for t in TOPICS])
    ap.add_argument("--jitter-min", type=int, default=0, help="시작 전 0~N분 랜덤 대기 (자연스러운 게시 시간)")
    ap.add_argument("--no-instagram", action="store_true")
    ap.add_argument("--no-threads", action="store_true")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    if not os.getenv("IG_USER_ID", "").strip() and cfg.get("instagram_user_id"):
        os.environ["IG_USER_ID"] = str(cfg["instagram_user_id"])

    if args.jitter_min > 0:
        wait = random.randint(0, args.jitter_min * 60)
        log.info("랜덤 대기 %d초", wait)
        time.sleep(wait)

    now = datetime.now(KST)
    seed = int(now.timestamp())
    rng = random.Random(seed)
    run_id = now.strftime("%Y%m%d-%H%M%S")
    out = ROOT / "out" / run_id
    out.mkdir(parents=True, exist_ok=True)

    history = load_history()
    topic = next(t for t in TOPICS if t["id"] == args.topic) if args.topic else pick_topic(history, now, cfg, rng)
    fw = cfg["format_weights"]
    fmt = args.format or rng.choices(list(fw), weights=list(fw.values()))[0]
    log.info("주제=%s 포맷=%s", topic["id"], fmt)

    snap = market.fetch_snapshot()
    mood_hint = market.market_mood(snap) if topic["category"] == "market" else "neutral"
    script = write_script(topic, market.snapshot_text(snap), mood_hint, now, cfg["writer"])
    if topic["category"] != "market":
        script["mood"] = "neutral"
    (out / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2))

    as_video = fmt == "reel" or cfg.get("card_upload_mode") == "reel"
    if as_video:
        rc = cfg["reel"]
        slides = render_slides(script, cfg, (rc["width"], rc["height"]), out / "frames", topic["category"], seed)
        narr = ([script["cover_narration"]] + [s["narration"] for s in script["slides"]]
                + [script.get("outro_narration") or cfg["brand"]["cta"]])
        media = [build_reel(slides, narr, script["mood"], rc, out / f"{run_id}.mp4", seed)]
        kind = "reel"
    else:
        cc = cfg["card"]
        media = render_slides(script, cfg, (cc["width"], cc["height"]), out / "cards", topic["category"], seed)
        kind = "carousel"

    caption = build_caption(script, cfg)
    threads_text = script["threads_text"].strip()
    if cfg["brand"]["disclaimer"] and len(threads_text) < 430:
        threads_text += "\n\n※ 투자 권유 아님"
    (out / "caption.txt").write_text(caption)
    (out / "threads.txt").write_text(threads_text)
    log.info("생성 완료 → %s", out)

    if args.dry_run:
        print(f"\n[DRY RUN] 결과물: {out}\n")
        return 0

    urls = hosting.upload(media, run_id, cfg["hosting"])
    results, ok = {}, False
    api = cfg["api"]
    if cfg["platforms"].get("instagram") and not args.no_instagram:
        try:
            results["instagram"] = publish.instagram(kind, urls, caption, api["instagram_base"])
            ok = True
        except Exception as e:  # noqa: BLE001
            log.error("Instagram 실패: %s", e)
            results["instagram_error"] = str(e)
    if cfg["platforms"].get("threads") and not args.no_threads:
        try:
            results["threads"] = publish.threads(kind, urls, threads_text, api["threads_base"])
            ok = True
        except Exception as e:  # noqa: BLE001
            log.error("Threads 실패: %s", e)
            results["threads_error"] = str(e)

    history.append({"at": now.isoformat(), "topic": topic["id"], "format": fmt, "kind": kind,
                    "hook": script["hook"], **results})
    save_history(history)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
