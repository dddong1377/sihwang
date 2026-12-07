"""해외 주식 시세·검색 (야후 파이낸스 공개 데이터). 모의 계좌는 원화라서 달러 가격에 환율을 곱해 원으로 바꿉니다.

가격 정보는 지연될 수 있고, 야후가 응답하지 않으면 None / [] 를 돌려줘요 (화면에서 안내).
"""

import datetime
import re
import time

import requests

_HEAD = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
SYMBOL = re.compile(r"[A-Z][A-Z0-9]{0,5}([.\-][A-Z0-9]{1,3})?")
_FX = {"t": 0.0, "v": None}


def is_symbol(code):
    return bool(SYMBOL.fullmatch(str(code or "")))


def fx():
    """달러→원 환율. 10분 캐시. 못 구하면 None."""

    if _FX["v"] and time.time() - _FX["t"] < 600:
        return _FX["v"]

    try:
        r = requests.get("https://query1.finance.yahoo.com/v8/finance/chart/KRW=X", params={"range": "5d", "interval": "1d"}, headers=_HEAD, timeout=6)
        value = float(r.json()["chart"]["result"][0]["meta"]["regularMarketPrice"])

        if 500 < value < 5000:
            _FX["v"], _FX["t"] = value, time.time()

            return value
    except Exception:
        pass

    return _FX["v"]


def quote(symbol):
    """{name, price(원), usd, fx, change, pct, status, time, global: True} 또는 None."""

    rate = fx()

    if not rate:
        return None

    try:
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}", params={"range": "5d", "interval": "1d"}, headers=_HEAD, timeout=6)

        if not r.ok:
            return None

        meta = r.json()["chart"]["result"][0]["meta"]
        usd = float(meta["regularMarketPrice"])
        prev = float(meta.get("chartPreviousClose") or meta.get("previousClose") or usd)
        stamp = int(meta.get("regularMarketTime") or 0)
        live = stamp and time.time() - stamp < 20 * 60

        return {
            "name": str(meta.get("shortName") or meta.get("longName") or symbol), "price": usd * rate, "usd": usd, "fx": rate,
            "change": (usd - prev) * rate, "pct": (usd / prev - 1) * 100 if prev else 0.0, "status": "OPEN" if live else "CLOSE",
            "time": datetime.datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M") if stamp else "", "global": True,
        }
    except Exception:
        return None


def search(query, limit=8):
    """[(심볼, 이름, 거래소)] 미국 등 해외 주식·ETF."""

    try:
        r = requests.get("https://query2.finance.yahoo.com/v1/finance/search", params={"q": query, "quotesCount": 10, "newsCount": 0}, headers=_HEAD, timeout=6)
        out = []

        for item in r.json().get("quotes") or []:
            sym = str(item.get("symbol") or "")

            if item.get("quoteType") in ("EQUITY", "ETF") and is_symbol(sym):
                out.append((sym, str(item.get("shortname") or item.get("longname") or sym), "해외 · " + str(item.get("exchDisp") or item.get("exchange") or "")))

            if len(out) >= limit:
                break

        return out
    except Exception:
        return []


def closes(symbol):
    """[(날짜, 종가원)] 1년 (현재 환율로 환산한 근사값)."""

    rate = fx()

    if not rate:
        return []

    try:
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}", params={"range": "1y", "interval": "1d"}, headers=_HEAD, timeout=8)
        res = r.json()["chart"]["result"][0]
        rows = [
            (datetime.date.fromtimestamp(ts), close * rate)
            for ts, close in zip(res.get("timestamp") or [], res["indicators"]["quote"][0].get("close") or []) if close
        ]

        return sorted(rows)
    except Exception:
        return []
