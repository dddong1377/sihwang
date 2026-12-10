"""드래그 차트용 과거 분봉 이어붙이기.

arena_global.intraday_candles(code)가 주는 짧은 최근 구간 앞에, 야후 파이낸스의 1분봉(최근 약 30일, 한 번에 7일)을 붙여요.
- 코인(업비트)은 차트 안에서 업비트로 직접 과거를 받아오므로 여기서 건드리지 않아요.
- 못 받아오면 빈 목록을 돌려줘서 원래 차트가 그대로 나와요.
- 이어 붙이는 자리에서 가격이 1.5% 넘게 어긋나면(다른 상품·단위) 붙이지 않아요.
캔들 형식: [시작시각(ms), 시가, 고가, 저가, 종가, 거래량]
"""

import time
from concurrent.futures import ThreadPoolExecutor

import requests

MAX_BARS = 4000
_UA = {"User-Agent": "Mozilla/5.0 (compatible; mtnw-arena)"}
ALIAS = {
    "NDX": "^NDX", "NASDAQ100": "^NDX", "NQ": "NQ=F", "IXIC": "^IXIC", "NASDAQ": "^IXIC",
    "SPX": "^GSPC", "SP500": "^GSPC", "GSPC": "^GSPC", "ES": "ES=F", "DJI": "^DJI", "DOW": "^DJI",
    "KOSPI": "^KS11", "KS11": "^KS11", "KOSDAQ": "^KQ11", "KQ11": "^KQ11",
    "N225": "^N225", "NI225": "^N225", "NIKKEI": "^N225", "HSI": "^HSI", "SOX": "^SOX", "VIX": "^VIX",
    "BTC": "BTC-USD", "ETH": "ETH-USD", "GOLD": "GC=F", "WTI": "CL=F", "USDKRW": "KRW=X",
}
_memo = {}


def symbols(code):
    """야후 심볼 후보들 (앞에서부터 시도)."""

    c = str(code or "").strip()
    u = c.upper().replace(" ", "")

    if not c:
        return []

    if u in ALIAS:
        return [ALIAS[u]]

    if c.isdigit() and len(c) == 6:
        return [f"{c}.KS", f"{c}.KQ"]

    return [c if c.startswith("^") or "=" in c or "-" in c or "." in c else u]


def _fetch(sym, p1, p2):
    r = requests.get(
        f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}",
        params={"interval": "1m", "period1": int(p1), "period2": int(p2), "includePrePost": "true"},
        headers=_UA, timeout=(3, 6),
    )
    r.raise_for_status()
    res = ((r.json().get("chart") or {}).get("result") or [None])[0] or {}
    ts = res.get("timestamp") or []
    q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    out = []

    for i, t in enumerate(ts):
        try:
            o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        except (KeyError, IndexError, TypeError):
            continue

        if None in (o, h, l, c):
            continue

        v = (q.get("volume") or [0] * len(ts))[i] or 0
        out.append([int(t) * 1000, float(o), float(h), float(l), float(c), float(v)])

    return out


def fetch(sym, days=14):
    """sym의 최근 days일 1분봉 (7일씩 나눠 동시에 받아요)."""

    now = int(time.time())
    spans = [(now - 7 * 86400 * (i + 1), now - 7 * 86400 * i) for i in range((days + 6) // 7)]

    with ThreadPoolExecutor(max_workers=len(spans)) as pool:
        parts = list(pool.map(lambda s: _safe(sym, *s), spans))

    rows = {}

    for part in parts:
        for c in part:
            rows[c[0]] = c

    return [rows[k] for k in sorted(rows)]


def _safe(sym, p1, p2):
    try:
        return _fetch(sym, p1, p2)
    except Exception:
        return []


def join(base, older):
    """base(최근) 앞에 older(과거)를 붙여요. 겹치는 시각은 base를 써요. 가격이 어긋나면 붙이지 않아요."""

    base = [list(c) for c in base or []]

    if not older:
        return base, "과거 데이터를 받지 못했어요"

    if not base:
        return older[-MAX_BARS:], ""

    first = base[0][0]
    before = [c for c in older if c[0] < first]

    if not before:
        return base, ""

    ref = before[-1][4]

    if ref > 0 and base[0][1] > 0 and abs(base[0][1] / ref - 1) > 0.015:
        return base, "과거 데이터 가격이 현재 차트와 달라 붙이지 않았어요"

    return (before + base)[-MAX_BARS:], ""


def history(code, base, days=14):
    """base 앞에 과거를 이어붙인 (캔들목록, 안내문구). 10분간 기억해요."""

    key = (str(code), days)
    hit = _memo.get(key)

    if hit and time.time() - hit[0] < 600:
        older = hit[1]
    else:
        older = []

        for sym in symbols(code):
            older = fetch(sym, days)

            if older:
                break

        _memo[key] = (time.time(), older)

    return join(base, older)
