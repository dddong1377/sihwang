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
