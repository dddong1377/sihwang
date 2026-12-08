"""📟 스켈핑 터미널: 여러 코인의 등락률을 한 차트에 겹쳐 보고, 순위·급변·펀딩비·거래량 급증·보조지표를 한 화면에 모아 봐요.

데이터는 모두 무료 공개 시세예요 (업비트 원화 마켓 + 펀딩비·매크로는 arena_radar). 켜 둔 동안 3초마다 시세를 쌓아서
'최근 1분·5분·15분·1시간' 변화율을 계산해요. 쌓인 게 없을 땐 24시간 등락률로 보여줘요."""

import datetime
import math
import time
from concurrent.futures import ThreadPoolExecutor

import requests
import streamlit as st
import streamlit.components.v1 as components
from pathlib import Path

import arena_radar as rd
import terminal_theme as tt

KST = datetime.timezone(datetime.timedelta(hours=9))
WINDOWS = {"1분": 60, "5분": 300, "15분": 900, "1시간": 3600}
PALETTE = ["#b6ff3c", "#ffd23f", "#ff7a2f", "#ff5b8a", "#c28bff", "#4aa3ff", "#2ee6a0", "#ffa31a"]
_HEAD = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
MAJORS = ["KRW-BTC", "KRW-ETH", "KRW-XRP", "KRW-SOL", "KRW-DOGE", "KRW-ADA", "KRW-AVAX", "KRW-LINK"]


def md(text):
    st.markdown(text, unsafe_allow_html=True)


def sym(market):
    return market.split("-", 1)[-1]


# ---------------------------------------------------------------- 데이터 (캐시)

@st.cache_data(ttl=3600, show_spinner=False)
def _markets():
    return rd.krw_markets()


@st.cache_data(ttl=3, show_spinner=False)
def _tickers(markets):
    return rd.tickers(list(markets))


@st.cache_data(ttl=60, show_spinner=False)
def _spikes(markets):
    return rd.volume_spikes(list(markets), top=15)


@st.cache_data(ttl=120, show_spinner=False)
def _funding():
    return rd.funding()


@st.cache_data(ttl=300, show_spinner=False)
def _fear():
    return rd.fear_greed()


@st.cache_data(ttl=120, show_spinner=False)
def _macro():
    return rd.macro()


@st.cache_data(ttl=600, show_spinner=False)
def _calendar():
    return rd.calendar(8)


@st.cache_data(ttl=900, show_spinner=False)
def _dominance():
    """BTC 도미넌스(%). 못 받으면 None."""

    try:
        r = requests.get("https://api.coingecko.com/api/v3/global", headers=_HEAD, timeout=6)
        r.raise_for_status()

        return float(r.json()["data"]["market_cap_percentage"]["btc"])
    except Exception:
        return None


def _candles(market, count=40):
    """업비트 1분봉 [(시가, 고가, 저가, 종가, 거래량)] 오래된 순."""

    try:
        r = requests.get("https://api.upbit.com/v1/candles/minutes/1", params={"market": market, "count": count}, headers=_HEAD, timeout=5)
        r.raise_for_status()
        rows = r.json()[::-1]

        return [(float(c["opening_price"]), float(c["high_price"]), float(c["low_price"]), float(c["trade_price"]), float(c["candle_acc_trade_volume"])) for c in rows]
    except Exception:
        return []


@st.cache_data(ttl=20, show_spinner=False)
def _btc_candles():
    return _candles("KRW-BTC", 60)


def rsi(closes, n=14):
    if len(closes) <= n:
        return None

    gains = [max(closes[i] - closes[i - 1], 0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0) for i in range(1, len(closes))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n

    for g, l in zip(gains[n:], losses[n:]):
        ag, al = (ag * (n - 1) + g) / n, (al * (n - 1) + l) / n

    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


@st.cache_data(ttl=30, show_spinner=False)
def _indicators(markets):
    """{마켓: {rvol, rsi}}  RVOL = 방금 끝난 1분 거래량 / 직전 20분 평균."""

    def one(m):
        c = _candles(m, 40)

        if len(c) < 22:
            return m, None

        vols = [x[4] for x in c]
        base = sum(vols[-21:-1]) / 20

        return m, {"rvol": vols[-2] / base if base else 0.0, "rsi": rsi([x[3] for x in c])}

    with ThreadPoolExecutor(max_workers=4) as pool:
        return {m: v for m, v in pool.map(one, markets) if v}


# ---------------------------------------------------------------- 계산

def window_moves(hist, seconds, ticks):
    """{마켓: 변화율%}, 기준 설명. 쌓인 시세가 모자라면 24시간 등락률."""

    if len(hist) >= 3:
        now_t, cur = hist[-1]
        base_t, base = next(((t, s) for t, s in hist if now_t - t <= seconds + 1.5), hist[0])

        if now_t - base_t >= 5:
            return {m: (p / base[m] - 1) * 100 for m, p in cur.items() if base.get(m)}, f"최근 {int(now_t - base_t)}초"

    return {t["market"]: t["rate"] for t in ticks}, "24시간"


def _fmt_price(p):
    return f"{p:,.0f}" if p >= 100 else f"{p:,.2f}" if p >= 1 else f"{p:.4f}"


def line_chart_svg(hist, seconds, leaders, laggards, others):
    """등락률 레이스 차트. 시작점을 0%로 맞춰 겹쳐 그려요."""

    if len(hist) < 3:
        return tt.empty("시세를 모으는 중이에요… 몇 초 뒤 선이 그려져요")

    now_t = hist[-1][0]
    pts = [(t, s) for t, s in hist if now_t - t <= seconds + 1.5] or hist
    t0 = pts[0][0]
    span = max(now_t - t0, 1.0)
    chosen = list(dict.fromkeys(leaders + laggards))
    series = {}

    for m in chosen + others:
        base = pts[0][1].get(m)

        if not base:
            continue

        series[m] = [(t - t0, (s[m] / base - 1) * 100) for t, s in pts if s.get(m)]

    if not series:
        return tt.empty("차트에 그릴 시세가 없어요")

    ys = [v for line in series.values() for _, v in line]
    lo, hi = min(ys + [0]), max(ys + [0])
    pad = max((hi - lo) * 0.08, 0.02)
    lo, hi = lo - pad, hi + pad
    W, H, L, R, T, B = 640, 300, 8, 74, 10, 22
    X = lambda x: L + (W - L - R) * x / span
    Y = lambda v: T + (H - T - B) * (hi - v) / (hi - lo)
    out = [f'<svg class="tm-svg" viewBox="0 0 {W} {H}" preserveAspectRatio="none" style="min-height:240px;background:#070a0c">']

    for k in range(6):
        v = lo + (hi - lo) * k / 5
        out.append(f'<line x1="{L}" y1="{Y(v):.1f}" x2="{W - R}" y2="{Y(v):.1f}" stroke="#1a2228" stroke-width="1"/>'
                   f'<text x="{W - R + 4}" y="{Y(v) + 3:.1f}" fill="#4f6a5d" font-size="9.5">{v:+.2f}%</text>')

    out.append(f'<line x1="{L}" y1="{Y(0):.1f}" x2="{W - R}" y2="{Y(0):.1f}" stroke="#3b4a44" stroke-dasharray="3 3"/>')

    for m in others:
        if m in series and len(series[m]) > 1:
            d = " ".join(f"{X(x):.1f},{Y(v):.1f}" for x, v in series[m])
            out.append(f'<polyline points="{d}" fill="none" stroke="#33434b" stroke-width="1" opacity=".7"/>')

    labels = []

    for i, m in enumerate(chosen):
        line = series.get(m)

        if not line or len(line) < 2:
            continue

        color = PALETTE[i % len(PALETTE)] if m in leaders[:1] or True else "#888"
        color = "#b6ff3c" if i == 0 else PALETTE[(i % (len(PALETTE) - 1)) + 1]
        d = " ".join(f"{X(x):.1f},{Y(v):.1f}" for x, v in line)
        out.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{2.4 if i == 0 else 1.4}" stroke-linejoin="round"/>')
        ex, ev = X(line[-1][0]), Y(line[-1][1])
        out.append(f'<circle cx="{ex:.1f}" cy="{ev:.1f}" r="{3.4 if i == 0 else 2.2}" fill="{color}"/>')
        labels.append([ev, f"{sym(m)} {line[-1][1]:+.2f}%", color])

    labels.sort()

    for i in range(1, len(labels)):   # 글자끼리 겹치지 않게 아래로 밀어요
        if labels[i][0] - labels[i - 1][0] < 10.5:
            labels[i][0] = labels[i - 1][0] + 10.5

    for y, text, color in labels:
        out.append(f'<text x="{W - R + 4}" y="{min(y + 3, H - B - 2):.1f}" fill="{color}" font-size="9.8" font-weight="700">{tt.esc(text)}</text>')

    for k in range(4):
        x = L + (W - L - R) * k / 3
        stamp = datetime.datetime.fromtimestamp(t0 + span * k / 3, KST).strftime("%H:%M:%S")
        out.append(f'<text x="{x:.1f}" y="{H - 6}" fill="#4f6a5d" font-size="9.5" text-anchor="{"start" if k == 0 else "end" if k == 3 else "middle"}">{stamp}</text>')

    out.append("</svg>")

    return "".join(out)


def candle_svg(candles):
    if len(candles) < 5:
        return tt.empty("캔들을 불러오지 못했어요")

    W, H = 320, 170
    hi, lo = max(c[1] for c in candles), min(c[2] for c in candles)
    pad = max((hi - lo) * 0.06, 1e-9)
    hi, lo = hi + pad, lo - pad
    Y = lambda v: 6 + (H - 22) * (hi - v) / (hi - lo)
    step = (W - 56) / len(candles)
    out = [f'<svg class="tm-svg" viewBox="0 0 {W} {H}" style="background:#070a0c">']

    for k in range(4):
        v = lo + (hi - lo) * k / 3
        out.append(f'<line x1="0" y1="{Y(v):.1f}" x2="{W - 52}" y2="{Y(v):.1f}" stroke="#1a2228"/><text x="{W - 50}" y="{Y(v) + 3:.1f}" fill="#4f6a5d" font-size="9">{_fmt_price(v)}</text>')

    for i, (o, h, l, c, _) in enumerate(candles):
        x = 4 + i * step + step / 2
        color = "#ff5b5b" if c >= o else "#4aa3ff"
        out.append(f'<line x1="{x:.1f}" y1="{Y(h):.1f}" x2="{x:.1f}" y2="{Y(l):.1f}" stroke="{color}"/>'
                   f'<rect x="{x - step * .34:.1f}" y="{min(Y(o), Y(c)):.1f}" width="{step * .68:.1f}" height="{max(abs(Y(o) - Y(c)), 1):.1f}" fill="{color}"/>')

    out.append(f'<rect x="{W - 52}" y="{Y(candles[-1][3]) - 7:.1f}" width="50" height="14" fill="#ffa31a"/>'
               f'<text x="{W - 50}" y="{Y(candles[-1][3]) + 3:.1f}" fill="#111" font-size="9.5" font-weight="800">{_fmt_price(candles[-1][3])}</text></svg>')

    return "".join(out)


# ---------------------------------------------------------------- 화면

def _events(state, up, down, names):
    log = state.setdefault("tm_ev", [])
    now = time.time()
    stamp = datetime.datetime.now(KST).strftime("%H:%M:%S")

    for kind, rows in (("up", up), ("dn", down)):
        for m, pct in rows[:6]:
            if not any(e["m"] == m and e["k"] == kind and now - e["t"] < 25 for e in log):
                log.append({"t": now, "ts": stamp, "m": m, "k": kind, "p": pct})

    del log[:-40]

    return log


_CHART_DIR = Path(__file__).parent / "arena_term_chart"
# 폴더가 아직 안 올라왔으면 None → 예전 방식(서버가 그리는 차트)으로 대신 보여줘요
_CHART = components.declare_component("arena_term_chart", path=str(_CHART_DIR)) if (_CHART_DIR / "index.html").exists() else None


def _context(state, append=False):
    """현재 시세·변화율 묶음. append=True 면 쌓아 둔 시세(hist)에 이번 시세를 추가해요."""

    names = _markets()
    markets = tuple(names) or tuple(MAJORS)
    ticks = _tickers(markets)

    if not ticks:
        return None

    hist = state.setdefault("tm_hist", [])

    if append and (not hist or time.time() - hist[-1][0] >= 1.5):
        hist.append((time.time(), {t["market"]: t["price"] for t in ticks}))
        del hist[:-700]

    seconds = WINDOWS.get(state.get("tm_win") or "5분", 300)
    moves, basis = window_moves(hist, seconds, ticks)

    return {
        "ticks": ticks, "hist": hist, "seconds": seconds, "moves": moves, "basis": basis, "names": names,
        "rank": sorted(moves.items(), key=lambda x: x[1], reverse=True), "price": {t["market"]: t for t in ticks},
    }


def top_html(state):
    c = _context(state)

    if not c:
        return tt.wrap(tt.panel("--", "시세", tt.empty("업비트 시세를 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요."), span=12))

    moves, rank, price, ticks = c["moves"], c["rank"], c["price"], c["ticks"]
    avg = sum(moves.values()) / len(moves) if moves else 0.0
    vol = (sum((v - avg) ** 2 for v in moves.values()) / len(moves)) ** 0.5 if moves else 0.0
    n_up, n_dn = sum(1 for v in moves.values() if v > 0), sum(1 for v in moves.values() if v < 0)
    stamp = datetime.datetime.now(KST).strftime("%H:%M:%S")

    try:
        import arena_chat as chat

        online = chat.online()
    except Exception:
        online = 1

    top1, bot1 = (rank[0], rank[-1]) if rank else (("-", 0), ("-", 0))
    bar = (
        f'<div class="tm-bar"><span><span class="k">상승</span> <b class="tm-up">▲ {n_up}</b></span><span><span class="k">하락</span> <b class="tm-dn">▼ {n_dn}</b></span>'
        f'<span><span class="k">평균</span> <b class="{tt.tone(avg)}">{avg:+.2f}%</b></span><span><span class="k">변동성</span> <b>{vol:.2f}%</b></span>'
        f'<span><span class="k">강세</span> <b class="tm-up">{tt.esc(sym(top1[0]))} {top1[1]:+.2f}%</b></span><span><span class="k">약세</span> <b class="tm-dn">{tt.esc(sym(bot1[0]))} {bot1[1]:+.2f}%</b></span>'
        f'<span class="tm-live">LIVE</span><span class="k">접속 {online}명 · {len(ticks)}개 페어 · {c["basis"]} 기준 · {stamp} KST</span></div>'
    )
    tick_html = "".join(
        f'<span>{sym(m)} <b>{_fmt_price(price[m]["price"])}</b> <span class="{tt.tone(price[m]["rate"])}">{price[m]["rate"]:+.2f}%</span></span>' for m in MAJORS if m in price
    )

    for name, p, pct in _macro():
        if p is not None:
            tick_html += f'<span>{tt.esc(name)} <b>{p:,.2f}</b> <span class="{tt.tone(pct)}">{pct:+.2f}%</span></span>'

    return tt.wrap(bar + f'<div class="tm-tick">{tick_html}</div>')


def rank_html(state):
    c = _context(state)

    if not c:
        return ""

    rank = c["rank"]

    def rank_col(rows, label):
        lines = "".join(tt.row(sym(m), f"{v:+.2f}%", tt.tone(v), idx=i + 1, hot=(i == 0)) for i, (m, v) in enumerate(rows[:14]))

        return f'<div><div class="tm-sub">{label}</div>{lines}</div>'

    body = f'<div class="tm-two">{rank_col(rank, "상승 순위")}{rank_col(rank[::-1], "하락 순위")}</div>'

    return tt.wrap(f'<div class="tm-grid">{tt.panel("02", "상승·하락 순위", body, right=c["basis"], span=12)}</div>')


def grid_html(state):
    c = _context(state)

    if not c:
        return ""

    moves, rank, price, ticks, hist = c["moves"], c["rank"], c["price"], c["ticks"], c["hist"]
    names = c["names"]

    # 03 급변 피드
    up_ev, dn_ev = rd.surges(hist, window=10.0)
    log = _events(state, up_ev, dn_ev, names)
    cols = ""

    for kind, label in (("up", "급등"), ("dn", "급락")):
        items = [e for e in log if e["k"] == kind][::-1][:8]
        lines = "".join(tt.row(f'{e["ts"]} {sym(e["m"])}', f'{e["p"]:+.2f}%', "tm-up" if kind == "up" else "tm-dn") for e in items) or tt.empty("아직 없어요")
        cols += f'<div><div class="tm-sub">{label}</div>{lines}</div>'

    p03 = tt.panel("03", "급변 피드", f'<div class="tm-two">{cols}</div>', right="최근 10초 ±0.25%", span=4)

    # 04 펀딩비
    fund = _funding()

    if fund["rows"]:
        longs = sorted(fund["rows"], key=lambda r: r["rate"], reverse=True)[:7]
        shorts = sorted(fund["rows"], key=lambda r: r["rate"])[:7]
        top = max([abs(r["rate"]) for r in longs + shorts] + [1e-9])

        def fcol(rows, label, color):
            lines = "".join(
                tt.row(r["symbol"], f'{r["rate"]:+.3f}%', "tm-up" if r["rate"] > 0 else "tm-dn")
                + f'<div class="tm-bar2"><i style="width:{abs(r["rate"]) / top * 100:.0f}%;background:{color}"></i></div>' for r in rows
            )

            return f'<div><div class="tm-sub">{label}</div>{lines}</div>'

        fbody = f'<div class="tm-two">{fcol(longs, "롱 과열 (펀딩 +)", "#ff5b5b")}{fcol(shorts, "숏 과열 (펀딩 −)", "#4aa3ff")}</div>'
    else:
        fbody = tt.empty("펀딩비를 못 불러왔어요 (해외 거래소 접속이 막힌 서버일 수 있어요)")

    p04 = tt.panel("04", "펀딩비 익스트림", fbody, right=fund.get("source") or "", span=4)

    # 05 거래량 급증
    spikes = _spikes(tuple(t["market"] for t in sorted(ticks, key=lambda t: t["value"], reverse=True)[:15]))
    sbody = "".join(
        tt.row(sym(s["market"]), f'{s["ratio"]:.1f}배 · {s["rate1m"]:+.2f}%', "tm-or" if s["ratio"] >= 2 else "", idx=i + 1)
        for i, s in enumerate(spikes[:9])
    ) or tt.empty("데이터 수집 중")
    p05 = tt.panel("05", "거래량 급증", sbody, right="1분 vs 직전 20분", span=4)

    # 06 BTC 캔들
    btc = price.get("KRW-BTC")
    p06 = tt.panel("06", "BTC / KRW", candle_svg(_btc_candles()), right=f"업비트 · {_fmt_price(btc['price'])}" if btc else "업비트", span=4)

    # 07 캘린더
    cal = _calendar()
    cbody = "".join(
        tt.row(f'{x["when"]} {x["country"]} {x["title"][:18]}', "★" * (2 if x["impact"] == "High" else 1), "tm-or" if x["impact"] == "High" else "") for x in cal
    ) or tt.empty("이번 주 중요 일정을 불러오지 못했어요")
    p07 = tt.panel("07", "거시경제 캘린더", cbody, right="미·한·중·유럽·일", span=4, scroll=True)

    # 08 보조지표
    pick = tuple(dict.fromkeys([m for m, _ in rank[:6]] + [m for m, _ in rank[::-1][:6]]))
    ind = _indicators(pick)

    def irows(ms):
        out = ""

        for m in ms:
            i = ind.get(m)

            if not i:
                continue

            rs = i["rsi"]
            rs_cls = "tm-up" if rs and rs >= 70 else "tm-dn" if rs and rs <= 30 else ""
            out += f'<tr><td>{sym(m)}</td><td class="{tt.tone(moves.get(m))}">{moves.get(m, 0):+.2f}%</td><td>{i["rvol"]:.1f}×</td><td class="{rs_cls}">{"-" if rs is None else f"{rs:.0f}"}</td></tr>'

        return out or '<tr><td colspan="4" class="tm-mut">수집 중</td></tr>'

    head = "<tr><th>심볼</th><th>등락</th><th>RVOL</th><th>RSI</th></tr>"
    p08 = tt.panel("08", "급등·급락 보조지표", f'<div class="tm-sub">급등</div><table class="tm-tbl">{head}{irows(pick[:6])}</table><div class="tm-sub" style="margin-top:8px">급락</div><table class="tm-tbl">{head}{irows(pick[6:])}</table>', right="RVOL·RSI(14)", span=4)

    # 09 주요 지수·심리
    fg, dom = _fear(), _dominance()
    mbody = "".join(tt.row(name, f"{p:,.2f}  {pct:+.2f}%" if p is not None else "-", tt.tone(pct)) for name, p, pct in _macro())
    mbody += tt.row("공포·탐욕", f'{fg["value"]} · {fg["label"]}' if fg else "-", "tm-or")
    mbody += tt.row("BTC 도미넌스", f"{dom:.1f}%" if dom else "-")
    p09 = tt.panel("09", "주요지수 현황", mbody, right="유가·VIX·금·달러·S&P·나스닥", span=12)

    return tt.wrap(f'<div class="tm-grid">{p03}{p04}{p05}{p06}{p07}{p08}{p09}</div>'
                   '<div class="tm-note">시세는 업비트 원화 마켓과 무료 공개 데이터예요. 보조지표(RVOL·RSI)는 1분봉으로 계산해요. 투자 권유가 아니에요.</div>')


def body_html(state):
    """테스트용: 화면 전체를 한 번에 만든 HTML (차트 제외)."""

    _context(state, append=True)

    return top_html(state) + rank_html(state) + grid_html(state)


# ---------------------------------------------------------------- 조각(fragment): 차트는 빠르게, 나머지는 느리게

def _chart_frag():
    """차트: 서버는 2초마다 시세만 넘기고, 선은 브라우저가 부드럽게 그려요 (브라우저가 직접 1초 조회도 해요)."""

    state = st.session_state
    c = _context(state, append=True)

    if not c:
        st.caption("업비트 시세를 불러오지 못했어요.")

        return

    if _CHART is None:
        seconds = c["seconds"]
        leaders = [m for m, _ in c["rank"][:5]]
        laggards = [m for m, _ in c["rank"][::-1][:3]]
        others = [m for m, _ in c["rank"][5:-3][::7]][:30]
        svg = line_chart_svg(c["hist"], seconds, leaders, laggards, others)
        md(tt.wrap(tt.panel("01", "NANOTRADING 스캘핑 차트", svg, right=f"{state.get('tm_win') or '5분'} · 시작=0% · arena_term_chart 폴더를 올리면 더 부드러워져요", span=12)))

        return

    snap = {"t": int(time.time() * 1000), "p": {t["market"]: t["price"] for t in c["ticks"]}}
    seed = None
    got = state.get("tm_js") or {}

    if (got.get("ready") or 0) < 5 and len(c["hist"]) > 3:    # 브라우저가 막 열렸을 때만 지난 기록을 한 번 채워 줘요
        top = [t["market"] for t in sorted(c["ticks"], key=lambda t: t["value"], reverse=True)[:60]]
        seed = [[int(t * 1000), {m: s[m] for m in top if m in s}] for t, s in c["hist"][::3][-120:]]

    out = _CHART(
        snap=snap, names=[t["market"] for t in c["ticks"]], win=c["seconds"], seed=seed, height=380 if state.get("tm_big") else 340,
        key="tm_chart", default=None,
    )

    if out:
        state["tm_js"] = out


_CHART_LIVE = st.fragment(run_every=2)(_chart_frag)
_CHART_ONCE = st.fragment(_chart_frag)
_TOP_LIVE = st.fragment(run_every=4)(lambda: md(top_html(st.session_state)))
_RANK_LIVE = st.fragment(run_every=4)(lambda: md(rank_html(st.session_state)))
_GRID_LIVE = st.fragment(run_every=8)(lambda: md(grid_html(st.session_state)))
_TOP_ONCE = st.fragment(lambda: md(top_html(st.session_state)))
_RANK_ONCE = st.fragment(lambda: md(rank_html(st.session_state)))
_GRID_ONCE = st.fragment(lambda: md(grid_html(st.session_state)))


def render():
    md(f"<style>{tt.GLOBAL_CSS}</style>")
    c1, c2 = st.columns([3, 2])
    c1.radio("차트 구간", list(WINDOWS), index=1, horizontal=True, key="tm_win")
    live = c2.toggle("실시간", value=True, key="tm_live")
    (_TOP_LIVE if live else _TOP_ONCE)()
    left, right = st.columns([2, 1])

    with left:
        (_CHART_LIVE if live else _CHART_ONCE)()

    with right:
        (_RANK_LIVE if live else _RANK_ONCE)()

    (_GRID_LIVE if live else _GRID_ONCE)()
