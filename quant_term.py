"""🖥 퀀트 터미널 — 토너먼트 모의 계좌와 이어진 터미널 스타일 화면 (quant.py 의 탭에서 render() 를 부릅니다).

구성: 상태 줄 · 신호 그리드(+포지션 크기·모의 주문) · 페어 트레이딩 · 국면 지도(어트랙터) · 내 계좌(리스크 모니터·전략 성적표)
데이터는 일봉(토스·네이버·야후)뿐이라 호가창·체결 흐름 같은 것은 없고, 보이는 숫자는 모두 일봉으로 실제 계산한 값입니다.
"""

import datetime
import math
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

import quant_calc as qc
import quant_data as qd
import quant_ext as qx
import quant_pairs as qp

KST = ZoneInfo("Asia/Seoul")

CSS = """
<style>
.qt-strip{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:6px;margin:4px 0 10px}
.qt-c,.qt-p{background:#0a0e13;border:1px solid #1c2733;border-radius:10px;color:#cfe3ff;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.qt-c{padding:7px 9px}.qt-p{padding:10px 12px;margin:6px 0}
.qt-l{font-size:9.5px;letter-spacing:.09em;color:#58748f;text-transform:uppercase}
.qt-v{font-size:15px;font-weight:700;margin-top:2px;font-variant-numeric:tabular-nums;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.qt-s{font-size:10.5px;color:#6f8aa3;margin-top:1px}
.qt-up{color:#ff6b6b}.qt-dn{color:#5aa2ff}.qt-ok{color:#38e08c}.qt-warn{color:#ffb454}
.qt-live{font-size:9px;color:#38e08c;border:1px solid #1f5c43;border-radius:4px;padding:0 4px;margin-left:6px}
.qt-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(112px,1fr));gap:6px;margin:6px 0}
.qt-t{border-radius:10px;padding:8px 9px;color:#fff;font-family:ui-monospace,Menlo,Consolas,monospace;border:1px solid rgba(255,255,255,.08)}
.qt-t .n{font-size:11.5px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.qt-t .k{font-size:21px;font-weight:800;font-variant-numeric:tabular-nums;line-height:1.15}
.qt-t .m{font-size:10px;opacity:.85;line-height:1.35}
.t3{background:#9c2430}.t2{background:#7a2a33}.t1{background:#4a2a30}.t0{background:#1b2430}
.d1{background:#2a3550}.d2{background:#25407a}.d3{background:#1f4aa8}
.qt-bar{height:6px;border-radius:4px;background:#16202b;overflow:hidden;margin-top:5px}.qt-bar i{display:block;height:100%;background:#38e08c}
.qt-tbl{width:100%;border-collapse:collapse;font-size:12px}.qt-tbl td,.qt-tbl th{padding:5px 6px;border-bottom:1px solid #16202b;text-align:right;white-space:nowrap}
.qt-tbl th{color:#58748f;font-weight:500;font-size:10.5px}.qt-tbl td:first-child,.qt-tbl th:first-child{text-align:left}
.qt-wrap{overflow-x:auto}
@media (max-width:700px){.qt-strip{grid-template-columns:repeat(2,minmax(0,1fr))}.qt-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
</style>
"""


def md(text):
    st.markdown(text, unsafe_allow_html=True)


def _tone(v):
    return "qt-up" if (v or 0) > 0 else "qt-dn" if (v or 0) < 0 else ""


def _f(v, d=1, sign=False, suffix=""):
    return "-" if v is None else (f"{v:+.{d}f}{suffix}" if sign else f"{v:.{d}f}{suffix}")


def _won(v, sign=False):
    return f"{v:+,.0f}원" if sign else f"{v:,.0f}원"


def cell(label, value, sub="", tone=""):
    return f'<div class="qt-c"><div class="qt-l">{label}</div><div class="qt-v {tone}">{value}</div><div class="qt-s">{sub}</div></div>'


# ---------------------------------------------------------------
# 종목별 신호 계산
# ---------------------------------------------------------------

@st.cache_data(ttl=900, show_spinner=False)
def default_load(code, name, days):
    """quant.py 의 load 와 같은 일을 하는 캐시 함수 (다른 페이지 하단 패널에서 씁니다)."""

    rows, source, error = qd.closes(code)
    series = qc.to_series(rows)

    return (series.iloc[-days:] if len(series) else series), source, error


def metrics(load, code, name, days, params=None):
    series, _, _ = load(code, name, days)

    if len(series) < 60:
        return None

    s = qc.summary(series)
    sig = qx.signals(series, params) or {}
    reg = qx.regime(series) or {}
    vol = s["vol"]

    return {
        "code": code, "name": name, "series": series, "last": s["last"], "score": sig.get("total", 0), "label": sig.get("label", "-"),
        "items": sig.get("items", []), "regime": reg.get("label", "-"), "high_vol": bool(reg.get("high_vol")), "rsi": s["rsi"], "vol": vol,
        "band": vol / math.sqrt(252) if vol else None, "r1m": s["r1m"], "day": (series.iloc[-1] / series.iloc[-2] - 1) * 100 if len(series) > 1 else None,
        "mdd": s["mdd"], "var95": s["var95"],
    }


def load_many(load, stocks, days, params=None):
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda st_: metrics(load, st_[0], st_[1], days, params), stocks))

    return [m for m in results if m]


_SET_DEFAULTS = {
    "qt_s_rsiw": 14, "qt_s_bull": 55, "qt_s_bear": 45, "qt_s_hot": 70, "qt_s_cold": 30, "qt_s_bbw": 20, "qt_s_bbbull": 0.6,
    "qt_s_bbbear": 0.4, "qt_s_ma": "5, 20, 60, 120", "qt_s_stw": 14,
    "qt_w_rsi": 1, "qt_w_macd": 1, "qt_w_boll": 1, "qt_w_ma": 1, "qt_w_stoch": 1,
}


def _reset_settings():
    for k, v in _SET_DEFAULTS.items():
        st.session_state[k] = v


def signal_settings():
    """신호 기준 설정 화면 → quant_ext.signals 에 넘길 params. 설정을 안 건드리면 기본값과 같아요."""

    with st.expander("⚙ 신호 기준 설정", expanded=False):
        ss = st.session_state
        c1, c2 = st.columns(2)
        rsi_w = int(c1.number_input("RSI 기간(일)", 5, 30, _SET_DEFAULTS["qt_s_rsiw"], 1, key="qt_s_rsiw"))
        bull = float(c1.number_input("RSI 강세 기준(이 값 초과)", 50, 80, _SET_DEFAULTS["qt_s_bull"], 1, key="qt_s_bull"))
        bear = float(c2.number_input("RSI 약세 기준(이 값 미만)", 20, 50, _SET_DEFAULTS["qt_s_bear"], 1, key="qt_s_bear"))
        hot = float(c1.number_input("과열 경고 RSI", 60, 90, _SET_DEFAULTS["qt_s_hot"], 1, key="qt_s_hot"))
        cold = float(c2.number_input("침체 경고 RSI", 10, 40, _SET_DEFAULTS["qt_s_cold"], 1, key="qt_s_cold"))
        bb_w = int(c1.number_input("볼린저 기간(일)", 10, 60, _SET_DEFAULTS["qt_s_bbw"], 1, key="qt_s_bbw"))
        bb_bull = float(c1.number_input("%B 강세 기준(초과)", 0.5, 1.0, _SET_DEFAULTS["qt_s_bbbull"], 0.05, key="qt_s_bbbull"))
        bb_bear = float(c2.number_input("%B 약세 기준(미만)", 0.0, 0.5, _SET_DEFAULTS["qt_s_bbbear"], 0.05, key="qt_s_bbbear"))
        st_w = int(c2.number_input("스토캐스틱 기간(일)", 5, 30, _SET_DEFAULTS["qt_s_stw"], 1, key="qt_s_stw"))
        ma_text = st.text_input("이평 배열에 쓸 기간(일, 쉼표로 3~5개)", _SET_DEFAULTS["qt_s_ma"], key="qt_s_ma")
        names = {"rsi": "RSI", "macd": "MACD", "boll": "볼린저", "ma": "이평 배열", "stoch": "스토캐스틱"}
        cols = st.columns(5)
        weights = {}

        for col, (k, label) in zip(cols, names.items()):
            weights[k] = col.selectbox(label, [0, 1, 2], index=1, format_func=lambda v: ["끄기", "1배", "2배"][v], key=f"qt_w_{k}")

        st.button("기본값으로 되돌리기", key="qt_s_reset", on_click=_reset_settings)

    try:
        ma = tuple(int(x) for x in ma_text.replace("，", ",").split(",") if x.strip())
    except ValueError:
        ma = ()

    ma = ma if 3 <= len(ma) <= 5 and all(2 <= x <= 250 for x in ma) else qx.SIGNAL_DEFAULTS["ma_windows"]

    return {
        "rsi_window": rsi_w, "rsi_bull": bull, "rsi_bear": bear, "rsi_hot": hot, "rsi_cold": cold, "bb_window": bb_w,
        "bb_bull": bb_bull, "bb_bear": bb_bear, "ma_windows": ma, "stoch_window": st_w, "w": weights,
    }


def grid_html(rows):
    out = []

    for m in rows:
        score = m["score"]
        cls = f"t{min(3, score)}" if score > 0 else f"d{min(3, -score)}" if score < 0 else "t0"
        out.append(
            f'<div class="qt-t {cls}"><div class="n">{m["name"]}</div><div class="k">{score:+d}</div>'
            f'<div class="m">{m["label"]}<br>{m["regime"]}{" · 고변동" if m["high_vol"] else ""}<br>'
            f'±{_f(m["band"], 1)}% · RSI {_f(m["rsi"], 0)}</div></div>'
        )

    return '<div class="qt-grid">' + "".join(out) + "</div>"


# ---------------------------------------------------------------
# 국면 지도 (모멘텀 · 변동성 · 낙폭 3축 궤적)
# ---------------------------------------------------------------

def attractor_svg(series, window=150):
    prices = series.iloc[-(window + 40):]

    if len(prices) < 80:
        return ""

    mom = prices.pct_change(20) * 100
    vol = prices.pct_change().rolling(20).std() * math.sqrt(252) * 100
    dd = (prices / prices.cummax() - 1) * 100
    frame = pd.concat([mom, vol, dd], axis=1).dropna().iloc[-window:]

    if len(frame) < 30:
        return ""

    norm = frame.apply(lambda c: (c - c.min()) / ((c.max() - c.min()) or 1) * 2 - 1)
    az, el = math.radians(38), math.radians(24)
    w, h = 360, 280

    def project(x, y, z):
        px = x * math.cos(az) - y * math.sin(az)
        py = (x * math.sin(az) + y * math.cos(az)) * math.sin(el) + z * math.cos(el)

        return w / 2 + px * 105, h / 2 - py * 95

    corners = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    edges = [(a, b) for i, a in enumerate(corners) for b in corners[i + 1:] if sum(p != q for p, q in zip(a, b)) == 1]
    box = "".join(
        '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#2a3b4d" stroke-width="1"/>' % (*project(*a), *project(*b)) for a, b in edges
    )
    pts = [project(*row) for row in norm.values]
    segs = []

    for i in range(1, len(pts)):
        t = i / (len(pts) - 1)
        hue = 220 - 200 * t   # 파랑 → 주황/빨강
        segs.append(
            '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="hsl(%d,85%%,%d%%)" stroke-width="%.1f" stroke-linecap="round"/>'
            % (*pts[i - 1], *pts[i], hue, 45 + 15 * t, 1.1 + 1.6 * t)
        )

    lx, ly = pts[-1]
    now = frame.iloc[-1]
    label = f"NOW 모멘텀 {now.iloc[0]:+.1f}% · 변동성 {now.iloc[1]:.0f}% · 낙폭 {now.iloc[2]:.1f}%"
    axes = (
        f'<text x="8" y="14" font-size="10" fill="#58748f">PHASE-SPACE · 모멘텀(20일)×변동성×낙폭</text>'
        f'<text x="8" y="{h - 8}" font-size="10" fill="#58748f">파랑=과거 → 주황=최근</text>'
    )

    return (
        f'<svg viewBox="0 0 {w} {h}" width="100%" style="background:#0a0e13;border:1px solid #1c2733;border-radius:10px;display:block">'
        f'{box}{"".join(segs)}<circle cx="{lx:.1f}" cy="{ly:.1f}" r="5" fill="none" stroke="#fff" stroke-width="1.4"/>'
        f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="1.8" fill="#fff"/>{axes}'
        f'<text x="{w - 8}" y="{h - 8}" text-anchor="end" font-size="10" fill="#cfe3ff">{label}</text></svg>'
    )


# ---------------------------------------------------------------
# 전략 성적표 (내 주문 기록)
# ---------------------------------------------------------------

def scorecard(trades, index_rows=None):
    """주문 기록 → 청산된 거래(선입선출) 목록과 요약.

    {"closed": [{name, code, buy, sell, ret, pnl, days, bench}], "stats": {...}}"""

    lots = {}
    closed = []
    index = {d: c for d, c in (index_rows or [])}
    index_days = sorted(index)

    def bench(start, end):
        a = next((index[d] for d in index_days if d >= start), None)
        b = next((index[d] for d in reversed(index_days) if d <= end), None)

        return (b / a - 1) * 100 if a and b else None

    for t in sorted(trades, key=lambda r: str(r.get("at", ""))):
        day = datetime.date.fromisoformat(str(t["at"])[:10])
        queue = lots.setdefault(t["code"], [])

        if t["side"] == "buy":
            queue.append([int(t["qty"]), float(t["price"]), day])
            continue

        remain = int(t["qty"])

        while remain > 0 and queue:
            take = min(remain, queue[0][0])
            qty, cost, opened = queue[0][0], queue[0][1], queue[0][2]
            ret = (float(t["price"]) / cost - 1) * 100
            closed.append({
                "name": t.get("name") or t["code"], "code": t["code"], "buy": opened, "sell": day, "ret": ret,
                "pnl": (float(t["price"]) - cost) * take, "days": (day - opened).days, "bench": bench(opened, day),
            })
            queue[0][0] -= take
            remain -= take

            if queue[0][0] <= 0:
                queue.pop(0)

    wins = [c for c in closed if c["ret"] > 0]
    losses = [c for c in closed if c["ret"] <= 0]
    excess = [c["ret"] - c["bench"] for c in closed if c["bench"] is not None]
    avg_win = sum(c["ret"] for c in wins) / len(wins) if wins else None
    avg_loss = sum(c["ret"] for c in losses) / len(losses) if losses else None
    stats = {
        "n": len(closed), "win": len(wins) / len(closed) * 100 if closed else None, "avg_win": avg_win, "avg_loss": avg_loss,
        "payoff": (avg_win / abs(avg_loss)) if avg_win and avg_loss else None, "hold": sum(c["days"] for c in closed) / len(closed) if closed else None,
        "pnl": sum(c["pnl"] for c in closed), "excess": sum(excess) / len(excess) if excess else None,
        "best": max(closed, key=lambda c: c["ret"]) if closed else None, "worst": min(closed, key=lambda c: c["ret"]) if closed else None,
    }

    return {"closed": closed, "stats": stats}


# ---------------------------------------------------------------
# 화면
# ---------------------------------------------------------------

def _strip(nick, summary, market_label, now):
    cells = [
        cell("계정", nick or "게스트", "토너먼트 로그인" if nick else "토너먼트에서 로그인", ""),
        cell("총 자산", f"{summary['equity'] / 10000:,.0f}만" if summary else "-", f"수익률 {_f(summary['ret'], 2, True, '%')}" if summary else "계좌 연동 전", _tone(summary["ret"]) if summary else ""),
        cell("투자 가능", f"{summary['free'] / 10000:,.0f}만" if summary else "-", "현금 − 예치금 500만" if summary else "", "qt-ok"),
        cell("주식 평가", f"{summary['value'] / 10000:,.0f}만" if summary else "-", f"평가손익 {summary['unrealized'] / 10000:+,.0f}만" if summary else "", ""),
        cell("시장 국면", market_label or "-", "KOSPI 60일선 기준", ""),
        cell("시각", now.strftime("%H:%M"), now.strftime("%m/%d") + ' <span class="qt-live">LIVE</span>', ""),
    ]
    md('<div class="qt-strip">' + "".join(cells) + "</div>")


def _sizing_and_order(nick, summary, m, today, inv, iv, data):
    st.markdown(f"##### {m['name']} · 포지션 크기와 주문")
    q = iv.cached_quote(m["code"])
    price = q["price"] if q else m["last"]

    if not price:
        st.warning("현재가를 불러오지 못했어요.")
        return

    md(
        '<div class="qt-strip">'
        + cell("현재가", _won(price), f"{_f(q['pct'], 2, True, '%')} 오늘" if q else "마지막 종가", _tone(q["pct"]) if q else "")
        + cell("신호", f"{m['score']:+d}", m["label"], _tone(m["score"]))
        + cell("평소 하루 폭(1σ)", f"±{_f(m['band'], 1)}%", f"연 변동성 {_f(m['vol'], 0)}%", "")
        + cell("하루 손실 위험", _f(m["var95"], 2, False, "%"), "하위 5% 날의 경계", "qt-dn")
        + "</div>"
    )

    for item in m["items"]:
        st.caption(f"{'▲' if item['score'] > 0 else '▼' if item['score'] < 0 else '·'} {item['name']} {item['value']} — {item['note']}")

    if not nick or not summary:
        st.info("계좌와 연결하려면 토너먼트 페이지에서 로그인하세요. 로그인하면 아래에서 바로 모의 주문을 낼 수 있어요.")
        return

    c1, c2 = st.columns(2)
    risk_pct = c1.number_input("1회 허용 손실(총 자산의 %)", 0.1, 5.0, 1.0, 0.1, key="qt_risk")
    stop_k = c2.number_input("손절 폭(하루 1σ의 몇 배)", 1.0, 10.0, 3.0, 0.5, key="qt_stopk")
    stop_pct = (m["band"] or 2.0) * stop_k
    risk_amount = summary["equity"] * risk_pct / 100
    qty_risk = int(risk_amount / (price * stop_pct / 100)) if stop_pct else 0
    qty_cash = int(summary["free"] // price)
    qty = max(0, min(qty_risk, qty_cash))
    cost = qty * price

    md(
        '<div class="qt-strip">'
        + cell("손절가", _won(price * (1 - stop_pct / 100)), f"−{stop_pct:.1f}% (1σ×{stop_k:g})", "qt-dn")
        + cell("위험 기준 수량", f"{qty_risk:,}주", f"손실 {risk_amount / 10000:,.1f}만원 이내", "")
        + cell("현금 기준 수량", f"{qty_cash:,}주", f"투자 가능 {summary['free'] / 10000:,.0f}만", "")
        + cell("추천 수량", f"{qty:,}주", f"{cost / 10000:,.0f}만원 · 투자 가능의 {cost / summary['free'] * 100 if summary['free'] else 0:.0f}%", "qt-ok")
        + "</div>"
    )
    st.caption("추천 수량 = min(허용 손실 ÷ 손절 폭, 투자 가능 금액). 손절가는 참고용이고, 모의 계좌에는 자동 손절이 없어요.")

    held = next((h for h in summary["holdings"] if h["code"] == m["code"]), None)
    order_qty = int(st.number_input("주문 수량(주)", 1, 10_000_000, max(1, qty), 1, key=f"qt_qty_{m['code']}"))
    b, s_ = st.columns(2)

    if b.button(f"매수 {order_qty:,}주", key=f"qt_buy_{m['code']}", type="primary", use_container_width=True, disabled=qty_cash < 1):
        iv._after(iv._order(nick, "buy", m["code"], m["name"], order_qty, today), f"{m['name']} {order_qty:,}주 매수")

    if s_.button(f"매도 {order_qty:,}주", key=f"qt_sell_{m['code']}", use_container_width=True, disabled=not held):
        iv._after(iv._order(nick, "sell", m["code"], m["name"], order_qty, today), f"{m['name']} {order_qty:,}주 매도")

    if held:
        st.caption(f"보유 {held['qty']:,}주 · 평균 {held['avg']:,.0f}원 · 평가손익 {held['pct']:+.1f}%")

    st.markdown("##### 손절·익절 규칙")
    iv.rule_editor(nick, data, m["code"], m["name"], held)


def render(load, days, rf, now=None):
    now = now or datetime.datetime.now(KST)
    today = now.date()
    md(CSS)

    try:
        import arena_invest as inv
        import arena_invest_ui as iv
        import arena_store as store

        nick = st.session_state.get("arena_nick")
        data = store.load() if nick else None
    except Exception:
        inv = iv = store = nick = data = None

    key = store.nick_key(nick) if nick and store else None
    summary = None
    holdings = []

    if data is not None:
        held_codes = list(inv.replay(inv.trades_of(data, key, inv.month_text(today.year, today.month)))[0])
        prices = iv.live_prices(held_codes)
        summary = inv.summary(data, key, today.year, today.month, prices.get)
        holdings = summary["holdings"]

    rows, _ = qd.index_closes("KOSPI")
    index_series = qc.to_series(rows)
    regime = qx.regime(index_series) if len(index_series) >= 120 else None
    _strip(nick, summary, (regime["label"] + (" · 고변동" if regime and regime.get("high_vol") else "")) if regime else "", now)

    watch = st.text_input("관심 종목 (쉼표로 구분, 최대 10개)", key="qt_watch", placeholder="예: 삼성전자, SK하이닉스, 현대차")
    stocks = [(h["code"], h["name"]) for h in holdings]

    for text in [t.strip() for t in watch.replace("，", ",").split(",") if t.strip()][:10]:
        code, name = qd.find_stock(text)

        if code and code not in [c for c, _ in stocks]:
            stocks.append((code, name))

    snapshot = st.session_state.get("snapshot") or {}

    if st.checkbox("오후 시황 급등·급락 종목도 넣기", key="qt_movers", value=False):
        for k in ("gainers", "losers"):
            for s_ in (snapshot.get(k) or [])[:5]:
                if isinstance(s_, dict) and s_.get("symbol") and s_.get("name"):
                    code = qd.code_of(s_["symbol"])

                    if code not in [c for c, _ in stocks]:
                        stocks.append((code, s_["name"]))

    stocks = stocks[:14]
    params = signal_settings()

    if summary:
        iv.render_alerts(nick, data, summary, today)

    tab_grid, tab_pair, tab_map, tab_acct = st.tabs(["📡 신호 그리드", "⚖️ 페어", "🌀 국면 지도", "💼 내 계좌"])
    mets = load_many(load, stocks, days, params) if stocks else []
    by_code = {m["code"]: m for m in mets}

    with tab_grid:
        if not mets:
            st.info("관심 종목을 입력하거나 토너먼트 계좌에서 종목을 사면 신호 그리드가 채워져요.")
        else:
            mets.sort(key=lambda m: -m["score"])
            md(grid_html(mets))
            st.caption("타일 숫자 = 기술 신호 점수(−5~+5): RSI·MACD·볼린저·이평 배열·스토캐스틱. 빨강=강세, 파랑=약세. 참고용이며 매수·매도 지시가 아니에요. ±% = 평소 하루 등락폭(1σ).")
            pick = st.selectbox("자세히 볼 종목", [m["code"] for m in mets], format_func=lambda c: by_code[c]["name"], key="qt_pick")

            _sizing_and_order(nick, summary, by_code[pick], today, inv, iv, data)

    with tab_pair:
        names = {m["name"]: m for m in mets}

        if len(names) < 2:
            st.info("관심 종목을 2개 이상 넣어 주세요.")
        else:
            table = qp.scan({n: m["series"] for n, m in names.items()})

            if table:
                st.markdown("##### 공적분 스캔 (모든 쌍)")
                st.dataframe(pd.DataFrame(table).drop(columns=["a", "b"]).set_index("쌍").round(2), use_container_width=True)
                st.caption("ADF가 −3.34 이하(5%)면 두 종목의 스프레드가 평균으로 돌아오는 경향이 통계적으로 있다는 뜻이에요. 1년 일봉은 표본이 짧아 우연히 나오는 경우도 많아요.")

            c1, c2 = st.columns(2)
            na = c1.selectbox("종목 A", list(names), key="qt_pa")
            nb = c2.selectbox("종목 B", [n for n in names if n != na], key="qt_pb")
            c3, c4, c5 = st.columns(3)
            window = int(c3.number_input("z-score 기간(일)", 10, 90, 30, key="qt_zw"))
            z_in = float(c4.number_input("진입 |z|", 1.0, 4.0, 2.0, 0.25, key="qt_zin"))
            z_out = float(c5.number_input("청산 |z|", 0.0, 2.0, 0.5, 0.25, key="qt_zout"))
            res = qp.analyze(names[na]["series"], names[nb]["series"], window=window, z_in=z_in, z_out=z_out)

            if not res:
                st.warning("겹치는 가격 데이터가 모자라요. 기간을 1년으로 늘려 보세요.")
            else:
                coint = f"공적분 {res['coint']}" if res["coint"] else "공적분 아님"
                bt = res["bt"]
                md(
                    '<div class="qt-strip">'
                    + cell("ADF(EG)", _f(res["adf"], 2), coint, "qt-ok" if res["coint"] else "qt-warn")
                    + cell("헤지비율 β", _f(res["beta"], 2), f"칼만 현재 {_f(res['kalman_beta'], 2)}", "")
                    + cell("반감기", _f(res["half_life"], 1, False, "일"), "스프레드가 절반 돌아오는 기간", "")
                    + cell("현재 z", _f(res["z_now"], 2, True), {1: f"{na} 매수 쪽(스프레드 저평가)", -1: f"{na} 매도 쪽(스프레드 고평가)", 0: "대기"}[res["pos_now"]], _tone(-(res["z_now"] or 0)))
                    + cell("규칙 성적(검증구간)", _f(bt["total"], 1, True, "%"), f"거래 {bt['trades']}회 · 샤프 {_f(bt['sharpe'], 2)}", _tone(bt["total"]))
                    + cell("최대 낙폭", _f(bt["mdd"], 1, False, "%"), f"보유 비중 {_f(bt['exposure'], 0, False, '%')}", "qt-dn")
                    + "</div>"
                )
                st.line_chart(pd.DataFrame({"스프레드": res["spread"]}), height=170)
                st.line_chart(pd.DataFrame({"z-score": res["z"], "+진입": z_in, "-진입": -z_in}), height=170)
                st.line_chart(pd.DataFrame({"정적 β": res["beta"], "칼만 β": res["kalman_series"]}), height=140)

                if len(bt["equity"]):
                    st.line_chart(bt["equity"].rename("규칙 자산곡선(검증구간)"), height=150)

                st.caption(
                    f"앞 {res['train']}일로 β를 정하고 나머지 구간에서 z-score 규칙(왕복 비용 0.1%)을 시험했어요. 실제 페어 트레이딩은 한쪽을 공매도해야 하는데 모의 계좌는 매수만 되니, "
                    "여기서는 '어느 쪽이 싸게 보이는지'를 참고하는 용도로 쓰세요. 투자 권유가 아닙니다."
                )

    with tab_map:
        if not mets:
            st.info("관심 종목을 넣으면 국면 지도가 그려져요.")
        else:
            pick = st.selectbox("종목", [m["code"] for m in mets], format_func=lambda c: by_code[c]["name"], key="qt_map")
            m = by_code[pick]
            svg = attractor_svg(m["series"])

            if svg:
                md(svg)

            reg = qx.regime(m["series"])

            if reg:
                md(
                    '<div class="qt-strip">'
                    + cell("현재 국면", reg["label"] + (" · 고변동" if reg["high_vol"] else ""), f"60일선 대비 {_f(reg.get('gap'), 1, True, '%')}", "")
                    + cell("변동성 위치", _f(reg.get("vol_pct"), 0, False, "%"), "과거 중 상위 몇 %인지", "")
                    + cell("신호", f"{m['score']:+d}", m["label"], _tone(m["score"]))
                    + "</div>"
                )
                st.dataframe(pd.DataFrame(reg["rows"]).set_index("국면").round(1), use_container_width=True)

            st.caption("3축(20일 모멘텀 × 20일 변동성 × 고점 대비 낙폭)에 최근 150일의 궤적을 그렸어요. 파랑이 과거, 주황이 최근이고 하얀 동그라미가 오늘이에요. 모양이 비슷하면 비슷한 국면이라는 뜻일 뿐 미래를 알려 주진 않아요.")

    with tab_acct:
        if not summary:
            st.info("토너먼트 페이지에서 로그인하면 내 보유 종목 리스크와 전략 성적표가 여기에 나와요.")
        else:
            _account_tab(load, days, summary, data, key, inv, index_series, params)


def _account_tab(load, days, summary, data, key, inv, index_series, params=None):
    holdings = summary["holdings"]
    st.markdown("##### 보유 종목 리스크 모니터")

    if not holdings:
        st.caption("지금 보유한 종목이 없어요. 신호 그리드에서 종목을 골라 모의 매수를 해 보세요.")
    else:
        mets = load_many(load, [(h["code"], h["name"]) for h in holdings], days, params)
        by = {m["code"]: m for m in mets}
        total = sum(h["value"] for h in holdings) or 1
        rows_html, alerts = [], []
        daily = {}

        for h in holdings:
            m = by.get(h["code"])
            weight = h["value"] / total * 100
            var_won = h["value"] * abs(m["var95"]) / 100 if m and m["var95"] is not None else None

            if m:
                daily[h["name"]] = m["series"].pct_change().dropna()

            rows_html.append(
                f'<tr><td>{h["name"]}</td><td>{weight:.0f}%</td><td class="{_tone(h["pct"])}">{h["pct"]:+.1f}%</td>'
                f'<td>{_f(m["vol"], 0, False, "%") if m else "-"}</td><td>{_won(var_won) if var_won else "-"}</td>'
                f'<td class="{_tone(m["score"]) if m else ""}">{(str(m["score"]) + " " + m["label"]) if m else "-"}</td></tr>'
            )

            if m and h["pct"] <= -8 and m["score"] <= -2:
                alerts.append(f"{h['name']}: 손실 {h['pct']:.1f}%인데 신호도 약세({m['label']}) — 손절 기준을 점검해 보세요.")

            if weight > 50 and len(holdings) > 1:
                alerts.append(f"{h['name']}: 보유 비중 {weight:.0f}% — 한 종목에 몰려 있어요.")

        port_var = None

        if len(daily) >= 1:
            frame = pd.concat(daily, axis=1, join="inner").dropna()

            if len(frame) >= 30:
                weights = pd.Series({h["name"]: h["value"] / total for h in holdings if h["name"] in frame.columns})
                weights = weights / weights.sum()
                port = (frame[weights.index] * weights).sum(axis=1)
                port_var = abs(port.quantile(0.05)) * total

        md(
            '<div class="qt-strip">'
            + cell("보유 평가액", f"{total / 10000:,.0f}만", f"{len(holdings)}종목", "")
            + cell("포트 1일 VaR 95%", _won(port_var) if port_var else "-", "과거 기준 20일 중 하루쯤은 이만큼 손실", "qt-dn")
            + cell("VaR / 총자산", _f(port_var / summary["equity"] * 100, 2, False, "%") if port_var else "-", "", "")
            + cell("실현손익", f"{summary['realized'] / 10000:+,.1f}만", "판 종목 확정분", _tone(summary["realized"]))
            + cell("평가손익", f"{summary['unrealized'] / 10000:+,.1f}만", "들고 있는 종목", _tone(summary["unrealized"]))
            + cell("현금 / 예치금", f"{summary['cash'] / 10000:,.0f}만", "500만원은 항상 남겨요", "")
            + "</div>"
        )
        md(
            '<div class="qt-p qt-wrap"><table class="qt-tbl"><tr><th>종목</th><th>비중</th><th>손익</th><th>변동성</th><th>1일 VaR</th><th>신호</th></tr>'
            + "".join(rows_html) + "</table></div>"
        )

        for text in alerts:
            st.warning(text)

    rules = inv.rules_of(data, key)

    if rules:
        names = {h["code"]: h["name"] for h in holdings}
        rule_rows = [
            f'<tr><td>{names.get(code, code)}</td><td>{_f(r.get("stop"), 1, True, "%")}</td><td>{_f(r.get("take"), 1, True, "%")}</td><td>{"자동" if r.get("auto") else "알림"}</td>'
            f'<td>{"보유 중" if code in names else "미보유"}</td></tr>'
            for code, r in rules.items()
        ]
        st.markdown("##### 손절·익절 규칙 현황")
        md('<div class="qt-p qt-wrap"><table class="qt-tbl"><tr><th>종목</th><th>손절</th><th>익절</th><th>방식</th><th>상태</th></tr>' + "".join(rule_rows) + "</table></div>")

    st.markdown("##### 내 전략 성적표")
    index_rows = [(d.date(), float(v)) for d, v in index_series.items()] if len(index_series) else []
    card = scorecard(inv.trades_of(data, key), index_rows)
    s = card["stats"]

    if not s["n"]:
        st.caption("아직 청산(매도)한 거래가 없어요. 사고 판 기록이 쌓이면 승률·손익비·시장 대비 성과가 계산돼요.")
        return

    md(
        '<div class="qt-strip">'
        + cell("청산 거래", f"{s['n']}건", f"실현손익 {s['pnl'] / 10000:+,.1f}만", _tone(s["pnl"]))
        + cell("승률", _f(s["win"], 0, False, "%"), f"평균 이익 {_f(s['avg_win'], 1, True, '%')} / 평균 손실 {_f(s['avg_loss'], 1, True, '%')}", "")
        + cell("손익비", _f(s["payoff"], 2), "평균 이익 ÷ 평균 손실(1 이상이면 양호)", "")
        + cell("평균 보유", _f(s["hold"], 1, False, "일"), "", "")
        + cell("시장 대비", _f(s["excess"], 1, True, "%p"), "같은 기간 KOSPI보다 거래당 평균", _tone(s["excess"]))
        + cell("최고/최악", f"{_f(s['best']['ret'], 0, True, '%')} / {_f(s['worst']['ret'], 0, True, '%')}", f"{s['best']['name']} / {s['worst']['name']}", "")
        + "</div>"
    )
    table = [
        {"종목": c["name"], "매수일": c["buy"], "매도일": c["sell"], "수익(%)": round(c["ret"], 2), "손익(원)": round(c["pnl"]), "보유(일)": c["days"], "KOSPI(%)": None if c["bench"] is None else round(c["bench"], 2)}
        for c in card["closed"][-20:]
    ]
    st.dataframe(pd.DataFrame(table).set_index("종목"), use_container_width=True)
