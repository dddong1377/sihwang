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


_NAVER = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148", "Referer": "https://m.stock.naver.com/"}
_EXCH = {}


def _num(v):
    try:
        return float(str(v).replace(",", "").replace("+", "").strip())
    except (TypeError, ValueError):
        return None


def _naver_fx():
    for url in ("https://api.stock.naver.com/marketindex/exchange/FX_USDKRW", "https://m.stock.naver.com/front-api/marketIndex/productDetail?category=exchange&reutersCode=FX_USDKRW"):
        try:
            r = requests.get(url, headers=_NAVER, timeout=5)
            body = r.json()
            body = body.get("result", body) if isinstance(body, dict) else {}
            value = _num(body.get("closePrice") or body.get("calcPrice") or (body.get("exchangeInfo") or {}).get("closePrice"))

            if value and 500 < value < 5000:
                return value
        except Exception:
            continue

    return None


def _naver_quote(symbol, rate):
    """네이버 해외주식 시세(시간외 가격 포함). 못 구하면 None → 야후로 대체."""

    names = [_EXCH[symbol]] if symbol in _EXCH else [symbol + ".O", symbol + ".K", symbol + ".A", symbol]

    for rc in names:
        try:
            r = requests.get(f"https://api.stock.naver.com/stock/{rc}/basic", headers=_NAVER, timeout=5)

            if not r.ok:
                continue

            info = r.json()
            usd = _num(info.get("closePrice"))

            if not usd or str(((info.get("currencyType") or {}).get("code")) or "USD").upper() != "USD":
                continue

            _EXCH[symbol] = rc
            over = info.get("overMarketPriceInfo") or {}
            over_price = _num(over.get("overPrice"))
            use_over = bool(over_price) and str(over.get("overMarketStatus") or "").upper() == "OPEN"
            price_usd = over_price if use_over else usd
            pct = _num(info.get("fluctuationsRatio")) or 0.0
            change = _num(info.get("compareToPreviousClosePrice")) or 0.0

            if str(((info.get("compareToPreviousPrice") or {}).get("name")) or "").upper() in ("FALLING", "LOWER_LIMIT"):
                pct, change = -abs(pct), -abs(change)

            return {
                "name": str(info.get("stockName") or symbol), "price": price_usd * rate, "usd": price_usd, "fx": rate, "change": change * rate, "pct": pct,
                "status": "OPEN" if use_over or str(info.get("marketStatus") or "").upper() == "OPEN" else "CLOSE",
                "time": str(info.get("localTradedAt") or "")[:16].replace("T", " "), "global": True, "source": "네이버" + (" (시간외)" if use_over else ""),
            }
        except Exception:
            continue

    return None


def fx():
    """달러→원 환율. 10분 캐시. 네이버 → 야후 순. 못 구하면 None."""

    if _FX["v"] and time.time() - _FX["t"] < 600:
        return _FX["v"]

    naver = _naver_fx()

    if naver:
        _FX["v"], _FX["t"] = naver, time.time()

        return naver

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

    found = _naver_quote(symbol, rate)

    if found:
        return found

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
            "time": datetime.datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M") if stamp else "", "global": True, "source": "야후",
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


def index_quote(symbol, name=""):
    """지수·코인 시세(원 환산 없이 그 자체 값). {name, price, change, pct, status, time, global, idx}"""

    try:
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}", params={"range": "5d", "interval": "1d"}, headers=_HEAD, timeout=6)

        if not r.ok:
            return None

        meta = r.json()["chart"]["result"][0]["meta"]
        price = float(meta["regularMarketPrice"])
        prev = float(meta.get("chartPreviousClose") or meta.get("previousClose") or price)
        stamp = int(meta.get("regularMarketTime") or 0)

        return {
            "name": name or str(meta.get("shortName") or symbol), "price": price, "change": price - prev, "pct": (price / prev - 1) * 100 if prev else 0.0,
            "status": "OPEN" if stamp and time.time() - stamp < 20 * 60 else "CLOSE",
            "time": datetime.datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M") if stamp else "", "global": True, "idx": True, "source": "야후",
        }
    except Exception:
        return None


def index_closes(symbol):
    """[(날짜, 종가)] 1년, 환산 없이 그대로."""

    try:
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}", params={"range": "1y", "interval": "1d"}, headers=_HEAD, timeout=8)
        res = r.json()["chart"]["result"][0]

        return sorted(
            (datetime.date.fromtimestamp(ts), close)
            for ts, close in zip(res.get("timestamp") or [], res["indicators"]["quote"][0].get("close") or []) if close
        )
    except Exception:
        return []


# --- 코인: 업비트 원화 시세 (실시간에 가까움, 실패하면 야후 달러 시세 × 환율) -------------------

def _upbit(path, params):
    r = requests.get("https://api.upbit.com/v1/" + path, params=params, headers=_HEAD, timeout=5)

    return r.json() if r.ok else None


def coin_quote(market, name="", fallback=True):
    """market 예: 'KRW-BTC'. 원화 가격 그대로. fallback=False 면 업비트만 써요 (거래용: 다른 출처 가격이 섞이면 안 되니까)."""

    for attempt in range(2):
        try:
            rows = _upbit("ticker", {"markets": market})
            row = rows[0]
            price = float(row["trade_price"])

            return {
                "name": name or market, "price": price, "change": float(row.get("signed_change_price") or 0.0),
                "pct": float(row.get("signed_change_rate") or 0.0) * 100, "status": "OPEN",
                "time": datetime.datetime.fromtimestamp(int(row.get("timestamp") or 0) / 1000).strftime("%Y-%m-%d %H:%M:%S") if row.get("timestamp") else "",
                "global": True, "idx": True, "source": "업비트",
            }
        except Exception:
            time.sleep(0.25)

    if not fallback:
        return None

    rate = fx()
    got = index_quote(market.split("-")[1] + "-USD", name) if rate else None

    if got:
        got.update({"price": got["price"] * rate, "change": got["change"] * rate, "source": "야후×환율"})

    return got


def coin_closes(market):
    try:
        rows = _upbit("candles/days", {"market": market, "count": 200}) or []

        return sorted((datetime.date.fromisoformat(r["candle_date_time_kst"][:10]), float(r["trade_price"])) for r in rows)
    except Exception:
        return []


def intraday(code):
    """실시간 차트의 첫 화면용 최근 1분봉 [(ms, 가격)] (오래된 순). 못 받으면 []."""

    import arena_index as ix

    try:
        if ix.is_coin(code):
            rows = _upbit("candles/minutes/1", {"market": ix.symbol_of(code), "count": 120}) or []

            return sorted((int(r["timestamp"]), float(r["trade_price"])) for r in rows)

        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ix.symbol_of(code)}", params={"range": "1d", "interval": "1m"}, headers=_HEAD, timeout=7)
        res = r.json()["chart"]["result"][0]
        pts = [(int(ts) * 1000, float(c)) for ts, c in zip(res.get("timestamp") or [], res["indicators"]["quote"][0].get("close") or []) if c]

        return pts[-120:]
    except Exception:
        return []


def intraday_candles(code):
    """실시간 차트 첫 화면용 1분봉 [[ms, 시, 고, 저, 종, 거래량], ...] (오래된 순). 못 받으면 []."""

    import arena_index as ix

    try:
        if ix.is_coin(code):
            rows = _upbit("candles/minutes/1", {"market": ix.symbol_of(code), "count": 80}) or []
            out = [[int(r["timestamp"]) // 60000 * 60000, float(r["opening_price"]), float(r["high_price"]), float(r["low_price"]), float(r["trade_price"]), float(r.get("candle_acc_trade_volume") or 0)] for r in rows]

            return sorted(out)

        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ix.symbol_of(code)}", params={"range": "1d", "interval": "1m"}, headers=_HEAD, timeout=7)
        res = r.json()["chart"]["result"][0]
        q = res["indicators"]["quote"][0]
        out = []

        for i, ts in enumerate(res.get("timestamp") or []):
            o, h, lo, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]

            if None in (o, h, lo, c):
                continue

            out.append([int(ts) * 1000, float(o), float(h), float(lo), float(c), float((q.get("volume") or [0] * (i + 1))[i] or 0)])

        return out[-80:]
    except Exception:
        return []


def coin_orderbook(code):
    """업비트 호가 {asks:[[가격,수량]..가까운 순], bids:[..]}. 코인이 아니거나 실패하면 None."""

    import arena_index as ix

    try:
        if not ix.is_coin(code):
            return None

        rows = _upbit("orderbook", {"markets": ix.symbol_of(code)})
        units = rows[0]["orderbook_units"]

        return {"asks": [[float(u["ask_price"]), float(u["ask_size"])] for u in units[:8]], "bids": [[float(u["bid_price"]), float(u["bid_size"])] for u in units[:8]]}
    except Exception:
        return None


def regular_session(code, now=None):
    """주식(국내 6자리·해외 티커)의 정규장 여부. (열림 여부, 안내 문구). 휴장일은 알 수 없어 평일 시간만 봐요."""

    import re
    from zoneinfo import ZoneInfo

    code = str(code or "")

    if re.fullmatch(r"\d{6}", code):
        zone, start, end, label = "Asia/Seoul", (9, 0), (15, 30), "한국 정규장 09:00~15:30"
    elif is_symbol(code):
        zone, start, end, label = "America/New_York", (9, 30), (16, 0), "미국 정규장 09:30~16:00(뉴욕 시간, 한국은 보통 밤 11:30~새벽 6시)"
    else:
        return True, ""

    t = (now or datetime.datetime.now(datetime.timezone.utc)).astimezone(ZoneInfo(zone))
    minutes = t.hour * 60 + t.minute
    ok = t.weekday() < 5 and start[0] * 60 + start[1] <= minutes < end[0] * 60 + end[1]

    return ok, "" if ok else f"롱·숏(레버리지)은 정규장에서만 가능해요. ({label})"
