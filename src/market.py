"""시세 수집 (yfinance). 실패해도 전체 파이프라인은 계속 돈다."""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)

TICKERS = {
    "SOXL": "SOXL",
    "SOXS": "SOXS",
    "SOXX": "SOXX",
    "필라델피아반도체(SOX)": "^SOX",
    "엔비디아(NVDA)": "NVDA",
    "나스닥": "^IXIC",
    "삼성전자": "005930.KS",
    "SK하이닉스": "000660.KS",
    "코스피": "^KS11",
    "원/달러 환율": "KRW=X",
}


def _pct(a: float, b: float) -> float:
    return round((a / b - 1) * 100, 2) if b else 0.0


def fetch_snapshot() -> dict:
    """{이름: {close, chg_1d, chg_5d, chg_1m, date}}"""
    try:
        import yfinance as yf
    except ImportError:
        log.warning("yfinance 미설치 → 시세 없이 진행")
        return {}

    out = {}
    try:
        data = yf.download(list(TICKERS.values()), period="2mo", interval="1d",
                           auto_adjust=False, progress=False, group_by="ticker", threads=True)
    except Exception as e:  # noqa: BLE001
        log.warning("시세 다운로드 실패: %s", e)
        return {}

    for name, tk in TICKERS.items():
        try:
            closes = data[tk]["Close"].dropna()
            if len(closes) < 2:
                continue
            c = closes.iloc
            out[name] = {
                "close": round(float(c[-1]), 2),
                "chg_1d": _pct(c[-1], c[-2]),
                "chg_5d": _pct(c[-1], c[-6]) if len(closes) > 5 else None,
                "chg_1m": _pct(c[-1], c[-22]) if len(closes) > 21 else None,
                "date": str(closes.index[-1].date()),
            }
        except Exception as e:  # noqa: BLE001
            log.warning("%s 처리 실패: %s", name, e)
    return out


def market_mood(snap: dict) -> str:
    """up / down / neutral — 카드 색상과 음악 분위기 결정용."""
    keys = ["필라델피아반도체(SOX)", "엔비디아(NVDA)", "SK하이닉스", "삼성전자"]
    vals = [snap[k]["chg_1d"] for k in keys if k in snap]
    if not vals:
        return "neutral"
    avg = sum(vals) / len(vals)
    return "up" if avg > 0.7 else "down" if avg < -0.7 else "neutral"


def snapshot_text(snap: dict) -> str:
    if not snap:
        return "(시세 데이터 없음 — 구체적인 가격/등락률 숫자를 지어내지 말 것)"
    lines = []
    for k, v in snap.items():
        parts = [f"종가 {v['close']:,}", f"1일 {v['chg_1d']:+.2f}%"]
        if v.get("chg_5d") is not None:
            parts.append(f"5일 {v['chg_5d']:+.2f}%")
        if v.get("chg_1m") is not None:
            parts.append(f"1개월 {v['chg_1m']:+.2f}%")
        lines.append(f"- {k} ({v['date']}): " + ", ".join(parts))
    return "\n".join(lines)
