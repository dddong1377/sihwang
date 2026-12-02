"""대결 판정용 '공식 등락률' (증권사 앱에 보이는 값).

문제: 토스·네이버 일봉 종가에는 장마감 뒤 대체거래소(NXT) 체결이 섞일 수 있어, 종가끼리 계산하면 증권사 앱의
등락률(전일 KRX 정규장 종가 = 기준가 대비)과 달라집니다. 두 출처가 같이 어긋나면 서로 대조해도 못 잡습니다.

해법: 오후 시황 페이지와 같은 방식으로 '전일 KRX 기준가'를 따로 구해 검증합니다.
  A) 네이버 모바일 종목 정보: 종가 · 전일비 · 등락률 (KRX 값). 전일비로 기준가를 역산하고 등락률과 맞는지 확인.
  B) 토스 당일 상·하한가(= 기준가 × 130% / 70%)에서 기준가를 역산.
  A와 B의 기준가가 1.5호가 안에서 같으면 확정, 다르면 보류, 한쪽만 있으면 가능한 범위에서만 확정합니다.
당일(대결일 = 오늘) 판정에만 쓰고, 지난 날짜는 상·하한가를 알 수 없어 기존 방식(종가 대조)을 씁니다.
"""

import datetime
import re

import requests

import weekly_market as wm

NAVER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Referer": "https://m.stock.naver.com/",
    "Accept": "application/json",
}
BASE_TICKS = 1.5   # A·B 기준가가 이 호가 수 이상 다르면 불일치


# --- 호가 단위·상하한가 (오후 시황 afternoon.py와 같은 규칙) ---------------------------------

def kr_tick(price):
    for bound, tick in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if price < bound:
            return tick

    return 1000


def limit_prices(base, mode="base"):
    base = int(round(base))

    if mode == "base":
        up_tick = low_tick = kr_tick(base)
    else:
        up_tick = kr_tick(base * 13 / 10)
        low_tick = kr_tick(base * 7 / 10)

    upper = (base * 13 // (10 * up_tick)) * up_tick
    lower = -(-(base * 7) // (10 * low_tick)) * low_tick

    return upper, lower


def derive_base_from_limits(upper, lower):
    """상·하한가에 정확히 맞는 기준가 후보 중 가운데 값. 반환 (기준가 또는 None, 후보 수)."""

    upper, lower = int(round(upper)), int(round(lower))
    center = upper / 1.3
    start = int(center * 0.97)
    price = max(1, start - start % kr_tick(start))
    end = int(center * 1.03) + 1
    found = set()

    while price <= end:
        for mode in ("base", "own"):
            if limit_prices(price, mode) == (upper, lower):
                found.add(price)

        price += kr_tick(price)

    found = sorted(found)

    if found:
        return found[len(found) // 2], len(found)

    estimate = (upper / 1.3 + lower / 0.7) / 2
    tick = kr_tick(estimate)
    snapped = int(round(estimate / tick) * tick)

    return (snapped, 2) if snapped > 0 else (None, 0)


def base_from_limits(symbol):
    """토스 상·하한가로 구한 전일 KRX 기준가 (없으면 None)."""

    try:
        result = wm.api_get("/api/v1/price-limits", {"symbol": symbol})
    except Exception:
        return None

    if not isinstance(result, dict):
        return None

    upper = wm.num(result.get("upperLimitPrice"))
    lower = wm.num(result.get("lowerLimitPrice"))

    if not upper or not lower:
        return None

    base, _ = derive_base_from_limits(upper, lower)

    return base


# --- 네이버 (KRX 종가·전일비) -----------------------------------------------------------------

def parse_naver_basic(data, day):
    """네이버 종목 정보 JSON → {"close","base","pct"} 또는 None.
    전일비(크기)로 기준가를 역산하고, 등락률과 맞지 않으면 버립니다."""

    if not isinstance(data, dict):
        return None

    traded = str(data.get("localTradedAt") or "")[:10]

    if traded and traded != day.isoformat():
        return None   # 오늘 값이 아님

    close = wm.num(data.get("closePrice"))
    ratio = wm.num(data.get("fluctuationsRatio"))
    magnitude = wm.num(data.get("compareToPreviousClosePrice"))

    if None in (close, ratio, magnitude) or close <= 0:
        return None

    magnitude = abs(magnitude)

    for candidate in (close - magnitude, close + magnitude):
        if candidate > 0 and abs((close / candidate - 1) * 100 - ratio) <= 0.05:
            return {"close": close, "base": candidate, "pct": (close / candidate - 1) * 100}

    return None


def naver_official(symbol, day):
    try:
        response = requests.get(
            f"https://m.stock.naver.com/api/stock/{symbol}/basic",
            headers=NAVER_HEADERS,
            timeout=8,
        )

        if response.status_code != 200:
            return None

        return parse_naver_basic(response.json(), day)
    except Exception:
        return None


# --- 합치기 -----------------------------------------------------------------------------------

def official_day(symbol, day):
    """대결일(오늘) 공식 등락률.
    반환 dict: {"status": "ok" | "mismatch" | "unavailable", "base", "close", "pct", "source", "note"}"""

    a = naver_official(symbol, day)
    b = base_from_limits(symbol)

    if a and b:
        tolerance = BASE_TICKS * kr_tick(b)

        if abs(a["base"] - b) <= tolerance:
            return {"status": "ok", "base": a["base"], "close": a["close"], "pct": a["pct"],
                    "source": "네이버 전일비 + 토스 상·하한가 일치", "note": ""}

        return {"status": "mismatch", "base": a["base"], "close": a["close"], "pct": a["pct"], "source": "",
                "note": f"기준가 불일치 (네이버 {a['base']:,.0f} / 토스 상·하한가 {b:,.0f})"}

    if a:
        return {"status": "ok", "base": a["base"], "close": a["close"], "pct": a["pct"],
                "source": "네이버 전일비 (토스 기준가 확인 못함)", "note": ""}

    return {"status": "unavailable", "base": b, "close": None, "pct": None, "source": "",
            "note": "네이버 공식 값을 받지 못했습니다"}
