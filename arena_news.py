"""거래소 공지(상장 속보) + 토큰 언락 일정 + 프로젝트 투자 유치. 모두 무료 공개 주소를 쓰고, 안 열리는 곳은 건너뛰어요.
각 함수는 실패해도 빈 목록을 돌려줘요 (화면에서 st.cache_data 로 감싸세요)."""

import datetime
import time
from concurrent.futures import ThreadPoolExecutor

import requests

_HEAD = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36", "Accept": "application/json"}
KST = datetime.timezone(datetime.timedelta(hours=9))
LISTING_WORDS = ("listing", "list ", "상장", "launch", "perpetual", "new crypto", "신규", "거래지원", "delist", "상장폐지", "유의")


def _get(url, params=None, timeout=7):
    r = requests.get(url, params=params, headers=_HEAD, timeout=timeout)
    r.raise_for_status()

    return r.json()


def _upbit():
    d = _get("https://api-manager.upbit.com/api/v1/announcements", {"os": "web", "page": 1, "per_page": 20, "category": "all"})
    out = []

    for n in (d.get("data") or {}).get("notices", []):
        try:
            ts = datetime.datetime.fromisoformat(n.get("listed_at") or n.get("first_listed_at")).timestamp()
        except Exception:
            ts = 0

        out.append({"src": "업비트", "title": n.get("title", ""), "ts": ts, "url": f"https://upbit.com/service_center/notice?id={n.get('id')}"})

    return out


def _binance():
    d = _get("https://www.binance.com/bapi/composite/v1/public/cms/article/list/query", {"type": 1, "catalogId": 48, "pageNo": 1, "pageSize": 20})
    out = []

    for c in (d.get("data") or {}).get("catalogs", []):
        for a in c.get("articles", []):
            out.append({"src": "바이낸스", "title": a.get("title", ""), "ts": (a.get("releaseDate") or 0) / 1000, "url": f"https://www.binance.com/en/support/announcement/{a.get('code')}"})

    return out


def _bybit():
    d = _get("https://api.bybit.com/v5/announcements/index", {"locale": "en-US", "type": "new_crypto", "limit": 20})
    out = []

    for a in (d.get("result") or {}).get("list", []):
        out.append({"src": "바이비트", "title": a.get("title", ""), "ts": (a.get("dateTimestamp") or 0) / 1000, "url": a.get("url", "")})

    return out


def listing_news(limit=40):
    """[{src, title, ts, url, hot}] 최신순 + 불러온 곳 목록."""

    ok, rows = [], []

    def run(item):
        name, fn = item

        try:
            return name, fn()
        except Exception:
            return name, None

    with ThreadPoolExecutor(max_workers=3) as pool:
        for name, got in pool.map(run, [("업비트", _upbit), ("바이낸스", _binance), ("바이비트", _bybit)]):
            if got:
                ok.append(name)
                rows += got

    for r in rows:
        low = r["title"].lower()
        r["hot"] = any(w in low for w in LISTING_WORDS)

    rows.sort(key=lambda r: r["ts"], reverse=True)

    return rows[:limit], ok


def ago(ts):
    if not ts:
        return ""

    sec = max(time.time() - ts, 0)

    return f"{int(sec // 60)}분 전" if sec < 3600 else f"{int(sec // 3600)}시간 전" if sec < 86400 else f"{int(sec // 86400)}일 전"


def unlocks(limit=25):
    """앞으로 풀릴 토큰 [{name, symbol, ts, usd(달러 가치, 없으면 0), pct(유통량 대비 %, 없으면 None)}] 가까운 순.
    데이터는 디파이라마 공개 주소. 응답 모양이 바뀌었을 수 있어서 여러 이름을 시도해요."""

    try:
        data = _get("https://api.llama.fi/emissions", timeout=12)
    except Exception:
        return []

    now = time.time()
    out = []

    for t in data if isinstance(data, list) else []:
        ev = t.get("nextEvent")
        ev = ev[0] if isinstance(ev, list) and ev else ev

        if not isinstance(ev, dict):
            continue

        ts = ev.get("date") or ev.get("timestamp")

        try:
            ts = float(ts)
        except (TypeError, ValueError):
            continue

        ts = ts / 1000 if ts > 1e11 else ts

        if ts < now:
            continue

        price = 0.0
        mcap = float(t.get("mcap") or 0)
        circ = float(t.get("circSupply") or 0)
        amount = ev.get("toUnlock") or ev.get("tokens") or ev.get("amount") or 0

        try:
            amount = float(amount)
        except (TypeError, ValueError):
            amount = 0.0

        if mcap and circ:
            price = mcap / circ

        out.append({
            "name": t.get("name") or t.get("gecko_id") or "?", "symbol": (t.get("tSymbol") or "").upper(), "ts": ts,
            "usd": amount * price if price else 0.0, "pct": (amount / circ * 100) if circ and amount else None,
        })

    return sorted(out, key=lambda r: r["ts"])[:limit]


def raises(limit=40):
    """최근 투자 유치 [{name, round, amount(백만달러), ts, sector, leads, others}] 최신순. 디파이라마 공개 주소."""

    try:
        data = _get("https://api.llama.fi/raises", timeout=12)
    except Exception:
        return []

    out = []

    for r in data.get("raises", []) if isinstance(data, dict) else []:
        try:
            ts = float(r.get("date") or 0)
        except (TypeError, ValueError):
            continue

        out.append({
            "name": r.get("name", "?"), "round": r.get("round") or "", "amount": r.get("amount"), "ts": ts, "sector": r.get("sector") or r.get("category") or "",
            "leads": list(r.get("leadInvestors") or []), "others": list(r.get("otherInvestors") or []),
        })

    out.sort(key=lambda r: r["ts"], reverse=True)

    return out[:limit]


def day_text(ts):
    return datetime.datetime.fromtimestamp(ts, KST).strftime("%Y-%m-%d") if ts else "-"
