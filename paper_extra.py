"""오늘의 지면 부록: 지면 화면의 체크박스로 켜고 끄는 추가 내용 (코인 지표 줄 · 최근 3개월 차트).
시황글(마크다운)은 건드리지 않고, 공개 시세를 5분 캐시로 읽어 지면 아래에 붙입니다. 못 읽은 항목은 빼고 이유를 한 줄로 알려요."""

import html
from concurrent.futures import ThreadPoolExecutor

import requests
import streamlit as st

HEAD = {"User-Agent": "Mozilla/5.0"}

CHARTS = [("코스피", "^KS11", 1, ""), ("S&P 500", "^GSPC", 1, ""), ("비트코인", "BTC-USD", 0, "$")]

CSS = """
.xp{--paper:#F5F0E6;--ink:#16130E;--muted:#6B6254;--rule:#CFC6B4;--acc:#E8590C;--up:#D6282B;--down:#1D5FD0;
max-width:1080px;margin:14px auto 0;padding:18px 36px 16px;background:var(--paper);color:var(--ink);border:1px solid var(--rule);border-radius:6px;
font-family:'Noto Sans KR','Pretendard','Apple SD Gothic Neo','Malgun Gothic',sans-serif;line-height:1.5}
.xp *{box-sizing:border-box}
.xp h3{margin:0 0 8px;font-size:18px;font-weight:800;border-top:2px solid var(--ink);padding-top:10px}
.xp .row{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.xp .c{border-top:1px solid var(--rule);padding-top:8px}
.xp .c span{display:block;font-size:12.5px;color:var(--muted)}
.xp .c b{display:block;font-size:22px;font-weight:800;font-variant-numeric:tabular-nums}
.xp .c i{display:block;font-style:normal;font-size:12.5px;color:var(--muted)}
.xp .up{color:var(--up)}.xp .dn{color:var(--down)}
.xp .charts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
.xp .ch b{font-size:15px}.xp .ch em{font-style:normal;font-weight:800;margin-left:6px;font-variant-numeric:tabular-nums}
.xp svg{width:100%;height:92px;display:block;margin-top:4px}
.xp .src{font-size:12px;color:var(--muted);margin-top:6px}
@media (max-width:720px){.xp{padding:14px 16px}.xp .row,.xp .charts{grid-template-columns:1fr 1fr}.xp .charts{grid-template-columns:1fr}}
"""


def _get(url, **kw):
    r = requests.get(url, headers=HEAD, timeout=7, **kw)
    r.raise_for_status()
    return r.json()


def fetch_fng():
    d = _get("https://api.alternative.me/fng/", params={"limit": 2})["data"]
    return {"value": int(d[0]["value"]), "label": d[0]["value_classification"], "prev": int(d[1]["value"]) if len(d) > 1 else None}


def fetch_dominance():
    return float(_get("https://api.coingecko.com/api/v3/global")["data"]["market_cap_percentage"]["btc"])


def fetch_funding():
    r = requests.post("https://api.hyperliquid.xyz/info", json={"type": "metaAndAssetCtxs"}, headers=HEAD, timeout=7)
    r.raise_for_status()
    meta, ctxs = r.json()
    names = [u["name"] for u in meta["universe"]]
    hourly = float(ctxs[names.index("BTC")]["funding"])
    return {"hourly": hourly * 100, "annual": hourly * 24 * 365 * 100}


def fetch_series(symbol):
    res = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(symbol, safe='')}", params={"range": "3mo", "interval": "1d"})["chart"]["result"][0]
    closes = [c for c in res["indicators"]["quote"][0]["close"] if c is not None]
    return closes


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception:
        return None


@st.cache_data(ttl=300, show_spinner=False)
def fetch_all():
    with ThreadPoolExecutor(max_workers=6) as ex:
        jobs = {"fng": ex.submit(_safe, fetch_fng), "dom": ex.submit(_safe, fetch_dominance), "fund": ex.submit(_safe, fetch_funding)}
        series = {n: ex.submit(_safe, fetch_series, s) for n, s, _, _ in CHARTS}
        out = {k: j.result() for k, j in jobs.items()}
        out["series"] = {n: j.result() for n, j in series.items()}

    return out


def _pct_cls(x):
    return "up" if x > 0 else "dn" if x < 0 else ""


def sparkline(values, width=300, height=92, pad=6):
    """추이선과 최고점 표시. 값이 2개 미만이면 빈 문자열."""
    if len(values) < 2:
        return ""

    lo, hi = min(values), max(values)
    span = (hi - lo) or 1.0
    step = (width - pad * 2) / (len(values) - 1)
    pts = [(pad + i * step, height - pad - (v - lo) / span * (height - pad * 2)) for i, v in enumerate(values)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    hi_i = values.index(hi)
    hx, hy = pts[hi_i]
    color = "#D6282B" if values[-1] >= values[0] else "#1D5FD0"
    return (
        f'<svg viewBox="0 0 {width} {height}" preserveAspectRatio="none" role="img" aria-label="최근 3개월 추이">'
        f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{line}"/>'
        f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="3" fill="#16130E"/></svg>'
    )


def coin_html(d):
    cells, missing = [], []
    f = d.get("fng")

    if f:
        delta = "" if f["prev"] is None else f' · 어제 {f["prev"]}'
        cells.append(f'<div class="c"><span>공포·탐욕</span><b>{f["value"]}</b><i>{html.escape(f["label"])}{delta}</i></div>')
    else:
        missing.append("공포·탐욕")

    if d.get("dom") is not None:
        cells.append(f'<div class="c"><span>BTC 도미넌스</span><b>{d["dom"]:.1f}%</b><i>코인 시총 중 비트코인 몫</i></div>')
    else:
        missing.append("BTC 도미넌스")

    fu = d.get("fund")

    if fu:
        cells.append(f'<div class="c"><span>BTC 펀딩비</span><b class="{_pct_cls(fu["annual"])}">{fu["annual"]:+.1f}%</b><i>연환산 · 1시간 {fu["hourly"]:.4f}%</i></div>')
    else:
        missing.append("BTC 펀딩비")

    if not cells:
        return "", missing

    return f'<h3>코인 지표</h3><div class="row">{"".join(cells)}</div><div class="src">공포·탐욕 alternative.me · 도미넌스 CoinGecko · 펀딩비 하이퍼리퀴드(1시간 값×24×365)</div>', missing


def chart_html(d):
    blocks, missing = [], []

    for name, _, dec, pre in CHARTS:
        v = (d.get("series") or {}).get(name)

        if not v or len(v) < 2:
            missing.append(f"{name} 차트")
            continue

        chg = (v[-1] / v[0] - 1) * 100
        blocks.append(
            f'<div class="ch"><b>{name}</b><em class="{_pct_cls(chg)}">{chg:+.1f}%</em>'
            f'<div class="src">현재 {pre}{v[-1]:,.{dec}f} · 최고 {pre}{max(v):,.{dec}f}</div>{sparkline(v)}</div>'
        )

    if not blocks:
        return "", missing

    return f'<h3>최근 3개월</h3><div class="charts">{"".join(blocks)}</div><div class="src">일 종가 기준 · 점은 구간 최고점 · 자료 = 야후 파이낸스</div>', missing


def extra_html(options, data=None):
    """options: {'coin': bool, 'chart': bool}. 켠 항목이 없거나 전부 못 읽으면 빈 문자열."""
    if not any(options.values()):
        return ""

    d = data if data is not None else fetch_all()
    parts, missing = [], []

    for key, fn in (("coin", coin_html), ("chart", chart_html)):
        if options.get(key):
            h, m = fn(d)
            parts.append(h)
            missing += m

    body = "".join(p for p in parts if p)
    note = f'<div class="src">불러오지 못해 뺀 항목: {html.escape(", ".join(missing))}</div>' if missing else ""

    if not body and not note:
        return ""

    return f'<style>{CSS}</style><div class="xp">{body}{note}</div>'


def inject(document, extra):
    """지면 문서 맨 끝 스크립트 앞에 부록을 끼워 넣습니다."""
    if not extra or "<script>" not in document:
        return document

    head, tail = document.rsplit("<script>", 1)
    return head + extra + "<script>" + tail
