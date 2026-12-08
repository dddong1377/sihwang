"""시장 레이더: 코인 급등락·거래량·상대강도, 매크로 지표, 공포탐욕지수, 펀딩비·미결제약정, 경제 캘린더.

모두 무료 공개 시세를 쓰고, 어느 하나가 안 열려도 나머지는 그대로 보여주도록 각각 실패해도 빈 값을 돌려줘요.
(화면에서 st.cache_data 로 감싸서 쓰세요.)"""

import datetime
import time
from concurrent.futures import ThreadPoolExecutor

import requests

_HEAD = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
MACRO = [("^VIX", "VIX 공포지수"), ("GC=F", "금"), ("CL=F", "WTI 원유"), ("DX-Y.NYB", "달러 지수"), ("^GSPC", "S&P 500"), ("^NDX", "나스닥 100"), ("^TNX", "미 10년물 금리")]


def _get(url, params=None, timeout=6):
    r = requests.get(url, params=params, headers=_HEAD, timeout=timeout)
    r.raise_for_status()

    return r.json()


def krw_markets():
    """{마켓: 한글이름} 업비트 원화 마켓 전체."""

    try:
        rows = _get("https://api.upbit.com/v1/market/all", {"isDetails": "false"})

        return {r["market"]: r["korean_name"] for r in rows if r["market"].startswith("KRW-")}
    except Exception:
        return {}


def tickers(markets):
    """업비트 현재가 목록 [{market, price, rate(등락률 %), value(24h 거래대금)}] (한 번에)."""

    out = []

    try:
        for i in range(0, len(markets), 100):
            rows = _get("https://api.upbit.com/v1/ticker", {"markets": ",".join(markets[i:i + 100])})
            out += [{"market": r["market"], "price": float(r["trade_price"]), "rate": float(r.get("signed_change_rate") or 0) * 100, "value": float(r.get("acc_trade_price_24h") or 0)} for r in rows]
    except Exception:
        pass

    return out


def volume_spikes(markets, top=15):
    """거래대금 상위 코인의 방금 끝난 1분봉 거래량이 직전 20분 평균의 몇 배인지. [{market, ratio, rate1m}] 큰 순."""

    def one(m):
        try:
            rows = _get("https://api.upbit.com/v1/candles/minutes/1", {"market": m, "count": 22}, timeout=5)
            vols = [float(r["candle_acc_trade_volume"]) for r in rows]
            last, base = vols[1], sum(vols[2:]) / max(len(vols[2:]), 1)
            c = rows[1]

            return {"market": m, "ratio": last / base if base else 0.0, "rate1m": (float(c["trade_price"]) / float(c["opening_price"]) - 1) * 100}
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = [r for r in pool.map(one, markets[:top]) if r]

    return sorted(rows, key=lambda r: r["ratio"], reverse=True)


def macro():
    """[(이름, 가격, 등락%)] 야후 시세."""

    import arena_global as glb

    def one(item):
        sym, name = item
        q = glb.index_quote(sym, name)

        return (name, q["price"], q["pct"]) if q else (name, None, None)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(one, MACRO))


def fear_greed():
    try:
        row = _get("https://api.alternative.me/fng/", {"limit": 1})["data"][0]

        return {"value": int(row["value"]), "label": row["value_classification"]}
    except Exception:
        return None


def funding():
    """펀딩비·미결제약정. {"source", "rows": [{symbol, rate(%), oi(달러, 없으면 0)}]} — 접속 가능한 거래소를 차례로 시도해요."""

    try:
        rows = _get("https://fapi.binance.com/fapi/v1/premiumIndex")
        out = [{"symbol": r["symbol"][:-4], "rate": float(r["lastFundingRate"]) * 100, "oi": 0.0} for r in rows if r["symbol"].endswith("USDT") and r.get("lastFundingRate") not in (None, "")]

        if out:
            return {"source": "바이낸스", "rows": out}
    except Exception:
        pass

    try:
        rows = _get("https://api.bybit.com/v5/market/tickers", {"category": "linear"})["result"]["list"]
        out = [{"symbol": r["symbol"][:-4], "rate": float(r["fundingRate"]) * 100, "oi": float(r.get("openInterestValue") or 0)} for r in rows if r["symbol"].endswith("USDT") and r.get("fundingRate") not in (None, "")]

        if out:
            return {"source": "바이비트", "rows": out}
    except Exception:
        pass

    try:
        oi = {r["instId"]: float(r.get("oiUsd") or 0) for r in _get("https://www.okx.com/api/v5/public/open-interest", {"instType": "SWAP"})["data"]}
        ids = [i for i in oi if i.endswith("-USDT-SWAP")]
        ids = sorted(ids, key=lambda i: oi[i], reverse=True)[:25]

        def one(i):
            try:
                d = _get("https://www.okx.com/api/v5/public/funding-rate", {"instId": i}, timeout=5)["data"][0]

                return {"symbol": i.split("-")[0], "rate": float(d["fundingRate"]) * 100, "oi": oi[i]}
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=5) as pool:
            out = [r for r in pool.map(one, ids) if r]

        if out:
            return {"source": "OKX", "rows": out}
    except Exception:
        pass

    return {"source": "", "rows": []}


def calendar(limit=14):
    """이번 주 경제 일정 중 중요도 높음·중간만. [{when(KST), country, title, impact, forecast, previous}] 앞으로 올 순."""

    try:
        rows = _get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", timeout=7)
    except Exception:
        return []

    now = datetime.datetime.now(datetime.timezone.utc)
    kst = datetime.timezone(datetime.timedelta(hours=9))
    out = []

    for r in rows:
        if r.get("impact") not in ("High", "Medium") or r.get("country") not in ("USD", "KRW", "CNY", "EUR", "JPY"):
            continue

        try:
            t = datetime.datetime.fromisoformat(r["date"]).astimezone(datetime.timezone.utc)
        except Exception:
            continue

        if t < now - datetime.timedelta(hours=1):
            continue

        out.append({"t": t, "when": t.astimezone(kst).strftime("%m/%d %H:%M"), "country": r["country"], "title": r.get("title", ""), "impact": r["impact"], "forecast": r.get("forecast", ""), "previous": r.get("previous", "")})

    return sorted(out, key=lambda r: r["t"])[:limit]


def surges(history, now=None, window=10.0, threshold=0.25):
    """history: [(시각, {마켓: 가격})] 오래된 순. 최근 window초 전과 비교한 변화율 [(마켓, %)] → (급등, 급락) 각각 큰 순."""

    if len(history) < 2:
        return [], []

    now_t, cur = history[-1]
    base = next((snap for t, snap in history if now_t - t <= window + 1.5), history[0][1])

    moves = [(m, (p / base[m] - 1) * 100) for m, p in cur.items() if base.get(m)]
    up = sorted([x for x in moves if x[1] >= threshold], key=lambda x: -x[1])
    down = sorted([x for x in moves if x[1] <= -threshold], key=lambda x: x[1])

    return up, down
