"""주제 풀. category: market(시황/종목) | money(절세/적금)."""
from __future__ import annotations

import random
from datetime import datetime, timedelta

TOPICS = [
    # ── 시황 / 종목 ──────────────────────────────────────────────
    {"id": "sox_bull_bear", "category": "market", "weight": 3,
     "brief": "오늘 반도체 지수(필라델피아 반도체 SOX)와 SOXX 흐름으로 본 상승장/하락장 체크리스트. 지표와 근거를 균형 있게."},
    {"id": "soxl_vs_soxs", "category": "market", "weight": 3,
     "brief": "SOXL(3배 롱) vs SOXS(3배 숏) 오늘 등락 비교, 3배 레버리지 ETF의 변동성 끌림(음의 복리) 구조를 숫자 예시로 설명."},
    {"id": "soxl_decay", "category": "market", "weight": 2,
     "brief": "SOXL 장기보유 시 생기는 변동성 끌림을 '+10% / -10% 반복' 같은 간단한 계산 예시로 설명. 레버리지 ETF 위험 고지 포함."},
    {"id": "soxx_core", "category": "market", "weight": 2,
     "brief": "SOXX(1배 반도체 ETF)와 레버리지 ETF의 차이, 구성 상위 종목, 장기투자 관점 포인트."},
    {"id": "nvda_today", "category": "market", "weight": 3,
     "brief": "엔비디아 오늘 주가 움직임과 최근 이슈(실적, AI 수요, 신제품, 규제 등) 핵심 3가지."},
    {"id": "trump_semis", "category": "market", "weight": 2,
     "brief": "트럼프 행정부의 최근 관세·반도체·대중국 정책 뉴스가 반도체주(엔비디아, 삼성전자, SK하이닉스)에 미칠 수 있는 영향. 정치적 의견 없이 사실 위주."},
    {"id": "samsung_today", "category": "market", "weight": 3,
     "brief": "삼성전자 오늘 주가와 최근 이슈(HBM, 파운드리, 메모리 가격, 외국인 수급 등) 핵심 정리."},
    {"id": "hynix_today", "category": "market", "weight": 3,
     "brief": "SK하이닉스 오늘 주가와 최근 이슈(HBM, 엔비디아 공급, 메모리 사이클) 핵심 정리."},
    {"id": "samsung_vs_hynix", "category": "market", "weight": 2,
     "brief": "삼성전자 vs SK하이닉스 최근 1개월 수익률과 사업 포인트 비교. 어느 쪽 매수 추천은 하지 말 것."},
    {"id": "kr_us_link", "category": "market", "weight": 2,
     "brief": "간밤 미국 반도체(엔비디아·SOX) 흐름이 오늘 한국 반도체주(삼성전자·SK하이닉스)에 주는 시사점. 환율도 언급."},
    {"id": "weekly_recap", "category": "market", "weight": 1,
     "brief": "이번 주 반도체 관련 종목/ETF 주간 등락 요약과 다음 주 체크할 일정(실적 발표, FOMC, 지표 등)."},

    # ── 절세 / 적금 ──────────────────────────────────────────────
    {"id": "isa_basics", "category": "money", "weight": 2,
     "brief": "ISA 계좌로 세금 아끼는 법: 비과세 한도, 초과분 분리과세, 의무가입기간, 납입한도. 최신 제도 기준으로."},
    {"id": "isa_us_etf", "category": "money", "weight": 2,
     "brief": "ISA에서 국내 상장 미국/반도체 ETF 투자 시 일반계좌 대비 세금 차이를 간단한 숫자 예시로."},
    {"id": "isa_to_pension", "category": "money", "weight": 1,
     "brief": "ISA 만기 자금을 연금저축/IRP로 옮길 때 추가 세액공제 혜택. 최신 기준으로."},
    {"id": "youth_account", "category": "money", "weight": 2,
     "brief": "청년도약계좌 / 청년 대상 정책 적금(청년미래적금 등 최신 상품)의 가입 조건, 정부기여금, 비과세 혜택. 현재 신규 가입 가능 여부를 반드시 최신 정보로 확인."},
    {"id": "youth_savings_compare", "category": "money", "weight": 1,
     "brief": "청년 정책 적금 vs 일반 적금 vs ISA, 20대 사회초년생에게 맞는 순서 정리. 최신 제도 기준."},
    {"id": "tax_overseas_stock", "category": "money", "weight": 1,
     "brief": "해외주식(엔비디아, SOXL 등) 양도소득세 기본공제 250만원, 연말 손익통산·절세 매도 팁. 최신 기준 확인."},
    {"id": "age_plan", "category": "money", "weight": 1,
     "brief": "20대/30대/40대/50대 연령별 절세 계좌 활용 순서(ISA, 연금저축, IRP, 청년 상품) 한 장 정리."},
]


def pick_topic(history: list[dict], now_kst: datetime, cfg: dict, rng: random.Random) -> dict:
    cooldown = timedelta(days=cfg.get("topic_cooldown_days", 4))
    recent = {h["topic"] for h in history
              if now_kst - datetime.fromisoformat(h["at"]) < cooldown}

    boost: dict[str, float] = {}
    for slot in cfg.get("time_slots", {}).values():
        lo, hi = slot["hours"]
        if lo <= now_kst.hour <= hi:
            boost = slot.get("boost", {})

    pool = [t for t in TOPICS if t["id"] not in recent] or TOPICS
    weights = [t["weight"] * boost.get(t["category"], 1.0) for t in pool]
    return rng.choices(pool, weights=weights, k=1)[0]
