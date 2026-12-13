"""Claude로 카드뉴스/릴스 대본 생성."""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime

log = logging.getLogger(__name__)

SYSTEM = """너는 한국 20~50대 직장인을 위한 재테크 인스타그램·스레드 콘텐츠 작가다.
주제: 미국 반도체 ETF(SOXL·SOXS·SOXX), 엔비디아, 삼성전자, SK하이닉스, 트럼프 정책 영향, 상승장/하락장 판단, ISA 절세, 청년 정책 적금.

원칙
- 첫 장(hook)은 스크롤을 멈추게 하는 짧고 강한 한 줄. 과장·낚시·확정적 수익 약속은 금지.
- 특정 종목 매수/매도 '추천'이나 목표가 제시 금지. "~할 수 있다", "체크 포인트"처럼 정보 전달형으로.
- 숫자는 제공된 시세 데이터나 웹검색으로 확인한 것만 쓴다. 확인 못 한 숫자는 쓰지 않는다.
- 세금·적금 제도는 반드시 웹검색으로 최신(오늘 날짜 기준) 내용을 확인한다. 폐지·변경·개정 예정이면 그렇게 명시.
- 한국식 표기: 상승은 '▲', 하락은 '▼'.
- 정치 사안은 사실과 시장 영향만, 개인 의견 없이.
- 문장은 짧게. 카드 한 장 본문은 최대 3줄(줄당 18자 내외).

출력: 마지막에 아래 스키마의 JSON 하나만 ```json 코드블록으로 출력.
{
  "hook": "커버 문구 (14자 내외, 줄바꿈은 \\n)",
  "hook_sub": "커버 보조 문구 (24자 내외)",
  "mood": "up | down | neutral",
  "slides": [
    {"title": "소제목 (12자 내외)", "body": "본문 (최대 3줄, 줄바꿈 \\n)",
     "stat": "강조 숫자 또는 빈 문자열 (예: '▲4.21%')",
     "narration": "릴스용 내레이션 1~2문장 (구어체, 6초 이내 분량)"}
  ],
  "cover_narration": "릴스 첫 3초 내레이션",
  "outro_narration": "마지막 내레이션 (팔로우 유도, 1문장)",
  "caption": "인스타 캡션 (300~700자, 줄바꿈 활용, 마지막에 질문으로 댓글 유도, 해시태그 제외)",
  "threads_text": "스레드용 글 (450자 이하, 대화하듯, 해시태그는 마지막에 1개만 — 스레드는 주제 태그 1개만 인식)",
  "hashtags": ["해시태그 10~15개, # 없이"]
}
slides는 4~6개."""


def _extract_json(text: str) -> dict:
    m = re.findall(r"```json\s*(\{.*?\})\s*```", text, re.S)
    raw = m[-1] if m else text[text.find("{"): text.rfind("}") + 1]
    return json.loads(raw)


def _validate(d: dict) -> dict:
    for k in ("hook", "slides", "caption", "threads_text", "hashtags"):
        if k not in d:
            raise ValueError(f"missing {k}")
    if not 3 <= len(d["slides"]) <= 8:
        raise ValueError("slides count")
    d.setdefault("hook_sub", "")
    d.setdefault("mood", "neutral")
    d.setdefault("cover_narration", d["hook"].replace("\n", " "))
    d.setdefault("outro_narration", "")
    for s in d["slides"]:
        s.setdefault("stat", "")
        s.setdefault("narration", s.get("body", "").replace("\n", " "))
    d["hashtags"] = [h.lstrip("#").replace(" ", "") for h in d["hashtags"]][:20]
    return d


def write_script(topic: dict, snapshot_txt: str, mood_hint: str, now_kst: datetime,
                 wcfg: dict) -> dict:
    if not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")):
        log.warning("ANTHROPIC_API_KEY 없음 → 템플릿 대본 사용 (테스트용)")
        return fallback_script(topic, mood_hint)

    import anthropic

    client = anthropic.Anthropic()
    user = (f"오늘: {now_kst:%Y-%m-%d %H:%M} (KST)\n"
            f"주제: {topic['brief']}\n"
            f"시장 분위기 추정: {mood_hint}\n\n"
            f"최신 시세 데이터:\n{snapshot_txt}\n\n"
            "필요하면 웹검색으로 최신 뉴스/제도를 확인한 뒤 JSON을 작성해.")
    tools = []
    if wcfg.get("web_search", True):
        tools.append({"type": "web_search_20260318", "name": "web_search",
                      "max_uses": wcfg.get("max_web_searches", 5),
                      "user_location": {"type": "approximate", "country": "KR",
                                        "timezone": "Asia/Seoul"}})

    messages = [{"role": "user", "content": user}]
    last_err = None
    for attempt in range(3):
        try:
            resp = None
            for _ in range(5):  # pause_turn(긴 웹검색) 이어가기
                resp = client.beta.messages.create(
                    model=wcfg.get("model", "claude-opus-5-5"),
                    max_tokens=16000,
                    system=SYSTEM,
                    messages=messages,
                    tools=tools or anthropic.NOT_GIVEN,
                    output_config={"effort": wcfg.get("effort", "medium")},
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                )
                if resp.stop_reason != "pause_turn":
                    break
                messages = messages + [{"role": "assistant", "content": resp.content}]
            if resp.stop_reason == "refusal":
                raise RuntimeError("model refused")
            text = "".join(b.text for b in resp.content if b.type == "text")
            return _validate(_extract_json(text))
        except (json.JSONDecodeError, ValueError, RuntimeError) as e:
            last_err = e
            log.warning("대본 파싱 실패(%d): %s", attempt + 1, e)
            messages = [{"role": "user", "content": user}]
        except anthropic.RateLimitError as e:
            last_err = e
            log.warning("rate limit: %s", e)
        except anthropic.APIStatusError as e:
            last_err = e
            log.error("API 오류 %s: %s", e.status_code, e.message)
            break
        except anthropic.APIConnectionError as e:
            last_err = e
            log.error("API 연결 실패: %s", e)
    raise RuntimeError(f"대본 생성 실패: {last_err}")


def fallback_script(topic: dict, mood: str) -> dict:
    """API 키 없이 렌더링/업로드 테스트할 때 쓰는 고정 대본."""
    arrow = {"up": "▲", "down": "▼"}.get(mood, "•")
    return _validate({
        "hook": "SOXL 3배 레버리지\n진짜 3배일까?",
        "hook_sub": "장기보유 전에 꼭 알아야 할 것",
        "mood": mood,
        "slides": [
            {"title": "하루 기준 3배", "body": "SOXL은 '하루' 수익률의\n3배를 추종해요.\n기간 수익률 3배가 아니에요.",
             "stat": "", "narration": "SOXL은 하루 수익률의 세 배를 따라가는 상품이에요."},
            {"title": "+10% → -10%", "body": "지수: 100 → 110 → 99\n3배: 100 → 130 → 91\n지수 -1%, SOXL -9%",
             "stat": f"{arrow} -9%", "narration": "지수가 올랐다 내리면 지수는 1퍼센트 빠지지만 3배 상품은 9퍼센트 빠져요."},
            {"title": "변동성 끌림", "body": "횡보장이 길수록\n레버리지 ETF는\n조금씩 녹아내려요.",
             "stat": "", "narration": "이걸 변동성 끌림이라고 해요. 횡보장이 길수록 손해가 커집니다."},
            {"title": "체크 포인트", "body": "① 추세장에서만 유리\n② 분할·손절 원칙 필수\n③ 비중은 작게",
             "stat": "", "narration": "추세가 확실할 때, 작은 비중으로, 원칙을 갖고 접근하는 게 핵심이에요."},
        ],
        "cover_narration": "SOXL, 정말 세 배로 벌 수 있을까요?",
        "outro_narration": "매일 아침 반도체 시황, 팔로우하고 받아보세요.",
        "caption": "SOXL 장기 보유, 괜찮을까?\n\n3배 레버리지 ETF는 '하루' 수익률의 3배를 추종합니다.\n그래서 오르락내리락하는 장에서는 지수가 제자리여도 손실이 날 수 있어요.\n\n여러분은 레버리지 ETF 얼마나 들고 계신가요? 댓글로 알려주세요 👇",
        "threads_text": "SOXL 3배 레버리지, 진짜 3배일까?\n\n지수 +10% 후 -10%면 지수는 -1%인데 SOXL은 -9%.\n횡보장이 길수록 녹아내리는 게 레버리지 ETF예요.\n\n다들 비중 어느 정도로 가져가세요?\n\n#SOXL #반도체 #미국주식",
        "hashtags": ["SOXL", "SOXS", "SOXX", "레버리지ETF", "미국주식", "반도체주", "엔비디아", "재테크", "주식공부", "투자공부"],
    })
