"""자유 주식 투자 화면 (상점 탭 안의 '주식 투자'). 계산은 arena_invest.py."""

import datetime
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

import arena_global as glb
import arena_invest as inv
import arena_store as store
import arena_ui as ui
import arena_wallet as wallet

KST = ZoneInfo("Asia/Seoul")

CSS = """
.ar-iv{border:1px solid rgba(255,255,255,.10);border-radius:16px;padding:12px 14px;margin:8px 0;background:rgba(255,255,255,.03)}
.ar-iv .nm{font-weight:800;font-size:16px}.ar-iv .cd{font-size:12px;opacity:.65}
.ar-iv .px{font-size:26px;font-weight:900;font-variant-numeric:tabular-nums;margin-top:2px}
.ar-iv .chg{font-size:14px;font-weight:700;margin-left:8px}
.ar-rt{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;margin:8px 0}
.ar-rt div{border:1px solid rgba(255,255,255,.10);border-radius:12px;padding:6px 4px;text-align:center}
.ar-rt span{display:block;font-size:11px;opacity:.65}.ar-rt b{font-size:14px;font-variant-numeric:tabular-nums}
.ar-nw{padding:8px 2px;border-bottom:1px solid rgba(255,255,255,.08);font-size:13.5px;line-height:1.4}
.ar-nw a{color:inherit;text-decoration:none}.ar-nw a:hover{text-decoration:underline}
.ar-nw small{display:block;opacity:.55;font-size:11.5px;margin-top:1px}
.iv-wbar{height:7px;border-radius:5px;background:rgba(255,255,255,.10);overflow:hidden;margin-top:4px}
.iv-wbar i{display:block;height:100%;background:#ffb454}
@media (max-width:560px){.ar-rt{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""


def md(text):
    st.markdown(text, unsafe_allow_html=True)


def _tone(value):
    return "ar-up" if value > 0 else "ar-dn" if value < 0 else ""


def _px(value):
    return f"{value:,.0f}원"


def _pct(value):
    return "-" if value is None else f"{value:+.2f}%"


# ---------------------------------------------------------------
# 캐시된 조회
# ---------------------------------------------------------------

@st.cache_data(ttl=30, show_spinner=False)
def cached_quote(code):
    return inv.quote(code)


@st.cache_data(ttl=600, show_spinner=False)
def cached_search(query):
    return inv.search(query)


@st.cache_data(ttl=600, show_spinner=False)
def cached_feed(kind, code):
    return inv.disclosures(code, 8) if kind == "disclosure" else inv.news(code, 8)


@st.cache_data(ttl=900, show_spinner=False)
def cached_closes(code):
    """[(날짜, 종가)] 1년. 못 받으면 []."""

    try:
        if glb.is_symbol(code):
            return glb.closes(code)

        import quant_data as qd

        rows, _, _ = qd.closes(code)

        return rows
    except Exception:
        return []


def live_prices(codes):
    codes = list(dict.fromkeys(codes))

    if not codes:
        return {}

    with ThreadPoolExecutor(max_workers=5) as pool:
        quotes = list(pool.map(cached_quote, codes))

    return {code: q["price"] for code, q in zip(codes, quotes) if q}


def price_table(data, keys, year, month, today):
    """그 시즌에 보유 중인 종목들의 가격표. 이번 달은 현재가, 지난 달은 그 달 마지막 거래일 종가."""

    month_key = inv.month_text(year, month)
    codes = []

    for key in keys:
        positions, _ = inv.replay(inv.trades_of(data, key, month_key))
        codes.extend(positions)

    codes = list(dict.fromkeys(codes))

    if (year, month) >= (today.year, today.month):
        return live_prices(codes)

    out = {}

    for code in codes:
        price = inv.settle_price(cached_closes(code), year, month)

        if price:
            out[code] = price

    return out


def season_summary(data, key, year, month, today):
    prices = price_table(data, [key], year, month, today)

    return inv.summary(data, key, year, month, prices.get)


def board_rows(data, year, month, today):
    """시즌 수익률 순위 (주식 평가 포함). 대결 투자나 주식 거래가 있는 사람만."""

    keys = list((data.get("users") or {}))
    prices = price_table(data, keys, year, month, today)
    rows = []

    for key, user in (data.get("users") or {}).items():
        s = inv.summary(data, key, year, month, prices.get)

        if not s["account"]["days"] and not s["trades"]:
            continue

        rows.append({
            "nick": user["nick"], "ret": s["ret"], "pnl": s["equity"] - wallet.START + s["account"]["spent"],
            "balance": s["equity"], "days": len(s["account"]["days"]), "stock_pnl": s["unrealized"] + s["realized"],
        })

    rows.sort(key=lambda r: (-r["ret"], -r["pnl"], r["nick"]))

    return rows


# ---------------------------------------------------------------
# 주문
# ---------------------------------------------------------------

def _order(nick, side, code, name, qty, today, note=""):
    key = store.nick_key(nick)
    fresh = inv.quote(code)

    if not fresh:
        return "현재가를 불러오지 못했어요. 잠시 뒤 다시 눌러 주세요."

    order = {"code": code, "name": name, "side": side, "qty": qty, "price": fresh["price"], "note": note}

    if fresh.get("usd"):
        order["usd"], order["fx"] = fresh["usd"], fresh.get("fx")
    now_text = datetime.datetime.now(KST).isoformat(timespec="seconds")

    def mutate(d):
        return inv.apply_order(d, key, today.year, today.month, order, now_text)

    try:
        return store.update(mutate)
    except Exception as error:
        return f"저장 실패: {str(error)[:120]}"


def save_rule(nick, code, stop, take, auto, stop_sell=100, take_sell=100):
    key = store.nick_key(nick)

    try:
        return store.update(lambda d: inv.set_rule(d, key, code, stop, take, auto, stop_sell, take_sell))
    except Exception as error:
        return f"저장 실패: {str(error)[:120]}"


def _done(key, b):
    try:
        store.update(lambda d: inv.mark_done(d, key, b["code"], b["kind"], b["remain"]))
    except Exception:
        pass


def render_alerts(nick, data, summary, today):
    """손절·익절 규칙에 걸린 종목을 알리고, '자동 청산'을 켜 둔 종목은 바로 팔아요. 한 번 팔면 새로고침합니다."""

    key = store.nick_key(nick)
    check_pending(nick, data, today, summary)
    hits = inv.breaches(summary["holdings"], inv.rules_of(data, key))
    sold = False

    for b in hits:
        label = "손절" if b["kind"] == "stop" else "익절"
        part = f" · {b['sell_pct']}%({b['qty']:,}주)만 매도" if b["sell_pct"] < 100 else ""
        text = f"{b['name']}: 평균단가 대비 {b['pct']:+.1f}% — {label} 기준({b['level']:+.1f}%)에 도달했어요.{part}"

        if b["auto"]:
            problem = _order(nick, "sell", b["code"], b["name"], b["qty"], datetime.datetime.now(KST).date(), note=f"자동{label}")

            if not problem:
                _done(key, b)

            if problem:
                st.error(f"{text} 자동 청산 실패: {problem}")
            else:
                st.toast(f"자동 {label}: {b['name']} {b['qty']:,}주 매도")
                sold = True
        else:
            st.warning(text)

            if st.button(f"{b['name']} {'전량' if b['sell_pct'] >= 100 else str(b['sell_pct']) + '%'} 매도 ({b['qty']:,}주)", key=f"iv_rule_{b['code']}"):
                problem = _order(nick, "sell", b["code"], b["name"], b["qty"], today, note=label)

                if not problem:
                    _done(key, b)

                _after(problem, f"{b['name']} {label} 매도")

    if sold:
        cached_quote.clear()
        st.rerun()

    return hits


def check_pending(nick, data, today, summary=None):
    """예약 주문을 확인해 조건에 닿은 것을 체결합니다 (앱이 열려 있을 때만). 체결·실패한 예약은 지우고 새로고침해요."""

    key = store.nick_key(nick)
    rows = inv.pending_of(data, key)
    done = False

    for row in rows:
        q = cached_quote(row["code"])

        if not q or not inv.pending_hit(row, q["price"]):
            continue

        label = inv.pending_label(row)
        held = next((h for h in (summary or {}).get("holdings", []) if h["code"] == row["code"]), None)
        qty = inv.pending_qty(row, q["price"], (summary or {}).get("free", 0), held["qty"] if held else 0)
        problem = _order(nick, row["side"], row["code"], row["name"], qty, today, note=label[:6]) if qty >= 1 else "수량이 0주라 체결하지 못했어요."

        try:
            store.update(lambda d, pid=row["id"]: inv.cancel_pending(d, key, pid))
        except Exception:
            pass

        if problem:
            st.warning(f"{row['name']} {label}이(가) 조건에 닿았지만 체결하지 못했어요: {problem}")
        else:
            st.toast(f"{label} 체결: {row['name']} {row['qty']:,}주")

        done = True

    if done:
        cached_quote.clear()
        st.rerun()


def pending_form(nick, data, code, name, price):
    """예약 주문 입력 (매수 예약 · 손절/익절 예약)."""

    with st.expander("⏰ 예약 주문 (매수 예약 · 손절 예약)"):
        side_text = st.radio("구분", ["매수 예약", "매도 예약(손절·익절)"], horizontal=True, key=f"iv_ps_{code}")
        buy = side_text.startswith("매수")
        trig_text = st.radio(
            "조건", ["이 가격 이하가 되면" if True else "", "이 가격 이상이 되면"], horizontal=True, key=f"iv_pt_{code}",
            help="매수: 이하=눌림목 매수, 이상=돌파 매수 / 매도: 이하=손절, 이상=익절",
        )
        trigger = "le" if "이하" in trig_text else "ge"
        c1, c2 = st.columns(2)
        target = c1.number_input("기준 가격(원)", min_value=1.0, value=float(price or 1), step=100.0, key=f"iv_pp_{code}")
        mode_text = st.radio("수량 방식", ["주 수로", "비율(%)로"], horizontal=True, key=f"iv_pm_{code}",
                             help="비율: 매수는 '투자 가능 금액'의 %, 매도는 '보유 수량'의 %를 체결 때 계산해요")
        pct_mode = mode_text.startswith("비율")

        if pct_mode:
            qty = st.slider("비율(%)", 1, 100, 10 if buy else 50, key=f"iv_pq_{code}")
        else:
            qty = c2.number_input("수량(주)", min_value=1, value=1, step=1, key=f"iv_pq_{code}")
        title = {("buy", "le"): "매수 예약", ("buy", "ge"): "돌파 매수 예약", ("sell", "le"): "손절 예약", ("sell", "ge"): "익절 예약"}[("buy" if buy else "sell", trigger)]

        if st.button(f"{title} 걸기", key=f"iv_pgo_{code}", use_container_width=True):
            key = store.nick_key(nick)
            now_text = datetime.datetime.now(KST).isoformat(timespec="seconds")

            try:
                problem = store.update(lambda d: inv.add_pending(d, key, code, name, "buy" if buy else "sell", int(qty), trigger, target, now_text, "pct" if pct_mode else "qty"))
            except Exception as error:
                problem = f"저장 실패: {str(error)[:120]}"

            if problem:
                st.error(problem)
            else:
                st.toast(f"{title}을 걸었어요. 저장되어 다른 화면에 다녀와도 남아 있어요.")
                st.rerun()

        st.caption("앱이 열려 있을 때(이 화면을 볼 때)만 가격을 확인해요. 체결 때 예치금 500만원 규칙은 그대로 적용돼요.")


def _size_text(r):
    if r.get("mode") == "pct":
        return f"{'투자 가능 금액' if r['side'] == 'buy' else '보유 수량'}의 {r['qty']}%"

    return f"{r['qty']:,}주"


def rule_text(r):
    stop = f"손절 {r['stop']:+.1f}% → {int(r.get('stop_sell') or 100)}% 매도" if r.get("stop") else "손절 없음"
    take = f"익절 {r['take']:+.1f}% → {int(r.get('take_sell') or 100)}% 매도" if r.get("take") else "익절 없음"

    return f"{stop} · {take} · {'자동 매도' if r.get('auto') else '알림만'}"


def saved_panel(nick, data):
    """저장된 손절·익절 규칙과 예약 주문 목록 (삭제 가능)."""

    key = store.nick_key(nick)
    rules = inv.rules_of(data, key)
    pend = inv.pending_of(data, key)
    names = {}

    for t in (((data.get("invest") or {}).get(key) or {}).get("trades") or []):
        names[t.get("code")] = t.get("name")

    for r in pend:
        names.setdefault(r["code"], r["name"])

    md(ui.frag(ui.section("저장된 손절·익절 규칙", "🎯")))

    if not rules:
        st.caption("저장된 규칙이 없어요. 보유 종목에서 손절·익절 기준을 정하면 바로 저장돼요.")

    for code, r in rules.items():
        c1, c2 = st.columns([5, 1])
        c1.markdown(f"**{names.get(code, code)}** `{code}` · {rule_text(r)}")

        if c2.button("삭제", key=f"iv_rdel_{code}"):
            store.update(lambda d, c=code: inv.delete_rule(d, key, c))
            st.rerun()

    md(ui.frag(ui.section("예약 주문", "⏰")))

    if not pend:
        st.caption("걸어 둔 예약이 없어요. 종목 화면의 '예약 주문'에서 걸 수 있어요.")

    for r in pend:
        c1, c2 = st.columns([5, 1])
        sign = "≤" if r["trigger"] == "le" else "≥"
        c1.markdown(f"**{r['name']}** `{r['code']}` · {inv.pending_label(r)} · 현재가 {sign} {r['price']:,.0f}원이면 {_size_text(r)}")

        if c2.button("취소", key=f"iv_pdel_{r['id']}"):
            store.update(lambda d, pid=r["id"]: inv.cancel_pending(d, key, pid))
            st.rerun()


def _autosave_rule(nick, code):
    stop = float(st.session_state.get(f"iv_stop_{code}") or 0.0)
    take = float(st.session_state.get(f"iv_take_{code}") or 0.0)
    auto = bool(st.session_state.get(f"iv_auto_{code}"))
    problem = save_rule(nick, code, stop, take, auto, st.session_state.get(f"iv_ssell_{code}") or 100, st.session_state.get(f"iv_tsell_{code}") or 100)
    st.toast(problem or "규칙을 저장했어요.")


def rule_editor(nick, data, code, name, held):
    """손절·익절 규칙 입력. 값을 바꾸면 바로 저장돼요 (보유 전 종목에도 미리 걸 수 있어요)."""

    if not held:
        st.caption("아직 보유하지 않은 종목이에요. 미리 걸어 두면 산 뒤부터 적용돼요.")

    rule = inv.rules_of(data, store.nick_key(nick)).get(code) or {}
    c1, c2 = st.columns(2)
    c1.number_input("손절 기준(%)", -95.0, 0.0, float(rule.get("stop") or 0.0), 0.5, key=f"iv_stop_{code}", help="평균단가 대비. 0이면 사용 안 함",
                    on_change=_autosave_rule, args=(nick, code))
    c2.number_input("익절 기준(%)", 0.0, 1000.0, float(rule.get("take") or 0.0), 0.5, key=f"iv_take_{code}", help="평균단가 대비. 0이면 사용 안 함",
                    on_change=_autosave_rule, args=(nick, code))
    d1, d2 = st.columns(2)
    d1.slider("손절 때 매도 비율(%)", 10, 100, int(rule.get("stop_sell") or 100), 10, key=f"iv_ssell_{code}", on_change=_autosave_rule, args=(nick, code),
              help="100이면 전량, 50이면 보유 수량의 절반만 팔아요")
    d2.slider("익절 때 매도 비율(%)", 10, 100, int(rule.get("take_sell") or 100), 10, key=f"iv_tsell_{code}", on_change=_autosave_rule, args=(nick, code))
    st.checkbox("기준에 닿으면 자동으로 매도", value=bool(rule.get("auto")), key=f"iv_auto_{code}", on_change=_autosave_rule, args=(nick, code))
    st.caption("값을 바꾸면 바로 저장돼요. 앱이 열려 있을 때(이 화면을 볼 때)만 확인해요.")


def _after(problem, text):
    if problem:
        st.error(problem)
    else:
        st.toast(text)
        cached_quote.clear()
        st.rerun()


# ---------------------------------------------------------------
# 화면
# ---------------------------------------------------------------

def _return_cells(rows, quote_pct):
    """일봉에서 1주·1개월·3개월·1년 수익률."""

    closes = [c for _, c in rows if c]

    def back(days):
        return (closes[-1] / closes[-1 - days] - 1) * 100 if len(closes) > days else None

    return [("오늘", quote_pct), ("1주", back(5)), ("1개월", back(21)), ("3개월", back(63)), ("6개월", back(126)), ("1년", back(250))]


def _quant_line(rows):
    """한 줄 퀀트 요약 (변동성·최대낙폭·RSI·신호). 모듈이 없거나 데이터가 모자라면 빈 문자열."""

    try:
        import quant_calc as qc

        series = qc.to_series(rows)

        if len(series) < 30:
            return ""

        s = qc.summary(series)
        parts = []

        if s["vol"] is not None:
            parts.append(f"변동성 연 {s['vol']:.0f}%")

        if s["mdd"] is not None:
            parts.append(f"1년 최대낙폭 {s['mdd']:.0f}%")

        if s["rsi"] is not None:
            parts.append(f"RSI {s['rsi']:.0f}")

        try:
            import quant_ext as qx

            sig = qx.signals(series)

            if sig:
                parts.append(f"기술 신호 {sig['label']}")
        except Exception:
            pass

        return " · ".join(parts)
    except Exception:
        return ""


def _feed_html(items, empty, fallback_url):
    if not items:
        return f'<div class="ar-nw">{ui.esc(empty)}</div>'

    out = []

    for item in items:
        link = item.get("url") or fallback_url
        meta = " · ".join(x for x in (item.get("date"), item.get("meta")) if x)
        out.append(f'<div class="ar-nw"><a href="{ui.esc(link)}" target="_blank" rel="noopener">{ui.esc(item["title"])}</a><small>{ui.esc(meta)}</small></div>')

    return "".join(out)


def _detail(data, nick, today, code, name, summary):
    q = cached_quote(code)
    rows = cached_closes(code)

    if not q:
        st.warning("현재가를 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.")

        return

    tone = _tone(q["pct"])
    state = "장중 현재가" if q["status"].upper() == "OPEN" else "마감 종가"
    md(
        f'<div class="ar-iv"><div class="nm">{ui.esc(name)} <span class="cd">{code}</span></div>'
        f'<div class="px {tone}">{_px(q["price"])}<span class="chg">{q["change"]:+,.0f} ({q["pct"]:+.2f}%)</span></div>'
        f'<div class="cd">{state} · {ui.esc(q["time"])}'
        + (f' · ${q["usd"]:,.2f} × 환율 {q["fx"]:,.0f}원 · 출처 {q.get("source", "")} · 원화로 환산해 거래해요' if q.get("usd") else "")
        + '</div></div>'
    )

    cells = _return_cells(rows, q["pct"])
    md('<div class="ar-rt">' + "".join(f'<div><span>{label}</span><b class="{_tone(v or 0)}">{_pct(v)}</b></div>' for label, v in cells) + "</div>")

    line = _quant_line(rows)

    if line:
        st.caption("📐 " + line + " (참고용)")

    if len(rows) >= 5:
        frame = pd.Series({pd.Timestamp(d): c for d, c in rows[-63:]}, name="종가")
        st.line_chart(frame, height=170)

    toss = f"https://www.tossinvest.com/stocks/A{code}/order"
    notice_url = f"https://finance.naver.com/item/news_notice.naver?code={code}"
    news_url = f"https://finance.naver.com/item/news.naver?code={code}"

    tab_n, tab_d = st.tabs(["📰 최근 뉴스", "📢 최근 공시"])

    if q.get("usd"):
        y = f"https://finance.yahoo.com/quote/{code}"
        st.caption(f"해외 종목은 뉴스·공시를 앱 안에 가져오지 않아요. [야후 파이낸스에서 보기]({y}) · [SEC 공시]( https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={code}&type=&dateb=&owner=include&count=20)")

    with tab_n:
        md(_feed_html(cached_feed("news", code), "불러온 뉴스가 없어요.", news_url))
        st.caption(f"[네이버 금융에서 더 보기]({news_url}) · [토스증권에서 보기]({toss})")

    with tab_d:
        md(_feed_html(cached_feed("disclosure", code), "불러온 공시가 없어요.", notice_url))
        st.caption(f"[네이버 금융 공시 더 보기]({notice_url})")

    # 주문
    held = next((h for h in summary["holdings"] if h["code"] == code), None)
    price = q["price"]
    room = summary["free"]
    max_qty = int(room // price) if price else 0

    md(ui.frag(ui.section("주문", "🧾")))
    st.caption(
        f"투자 가능 금액 {wallet.won(room)} (현금 {wallet.won(summary['cash'])} − 예치금 {wallet.short_won(inv.RESERVE)}) · 최대 {max_qty:,}주"
        + (f" · 보유 {held['qty']:,}주 (평균 {_px(held['avg'])})" if held else "")
    )

    qty = st.number_input("수량(주)", min_value=1, max_value=10_000_000, value=1, step=1, key=f"iv_qty_{code}")
    st.caption(f"예상 금액 {wallet.won(qty * price)} · 실제 체결가는 누르는 순간의 현재가예요.")

    col_buy, col_sell = st.columns(2)

    if col_buy.button("매수", key=f"iv_buy_{code}", type="primary", use_container_width=True, disabled=max_qty < 1):
        _after(_order(nick, "buy", code, name, int(qty), today), f"{name} {int(qty):,}주 매수")

    if col_sell.button("매도", key=f"iv_sell_{code}", use_container_width=True, disabled=not held):
        _after(_order(nick, "sell", code, name, int(qty), today), f"{name} {int(qty):,}주 매도")

    pending_form(nick, data, code, name, price)


def _holdings(data, nick, today, summary):
    holdings = summary["holdings"]

    if not holdings:
        md(ui.frag('<div class="ar-empty">아직 보유한 종목이 없어요. 왼쪽 탭에서 종목을 찾아 사 보세요.</div>'))
        saved_panel(nick, data)

        return

    total = sum(h["value"] for h in holdings) or 1
    my_rules = inv.rules_of(data, store.nick_key(nick))

    def short_rule(code):
        r = my_rules.get(code)

        if not r:
            return "-"

        bits = []

        if r.get("stop"):
            bits.append(f"손절 {r['stop']:+.0f}%·{int(r.get('stop_sell') or 100)}%")

        if r.get("take"):
            bits.append(f"익절 {r['take']:+.0f}%·{int(r.get('take_sell') or 100)}%")

        return " / ".join(bits) or "-"

    table = [
        [h["name"], f"{h['qty']:,}", _px(h["avg"]), _px(h["price"]), f"{wallet.short_won(h['pnl'], sign=True)} ({h['pct']:+.1f}%)", short_rule(h["code"])]
        for h in holdings
    ]
    md(ui.frag(ui.data_table(
        ["종목", "수량", "평균단가", "현재가", "평가손익", "손절·익절 규칙"], table,
        "minmax(0,1.4fr) minmax(0,.6fr) minmax(0,.9fr) minmax(0,.9fr) minmax(0,1.2fr) minmax(0,1.3fr)",
    )))
    md("".join(
        f'<div style="font-size:12px;margin-top:6px">{ui.esc(h["name"])} <b>{h["value"] / total * 100:.0f}%</b>'
        f'<div class="iv-wbar"><i style="width:{h["value"] / total * 100:.0f}%"></i></div></div>' for h in holdings
    ))

    if not all(h["live"] for h in holdings):
        st.caption("일부 종목은 현재가를 못 불러와 평균단가로 계산했어요.")

    md(ui.frag(ui.section("손절·익절 규칙", "🎯")))
    rule_pick = st.selectbox("규칙을 걸 종목", [h["code"] for h in holdings], format_func=lambda c: next(h["name"] for h in holdings if h["code"] == c), key="iv_rule_pick")
    rule_item = next(h for h in holdings if h["code"] == rule_pick)
    rule_editor(nick, data, rule_pick, rule_item["name"], rule_item)

    saved_panel(nick, data)

    md(ui.frag(ui.section("매도", "💸")))
    pick = st.selectbox("종목", [h["code"] for h in holdings], format_func=lambda c: next(h["name"] for h in holdings if h["code"] == c), key="iv_sell_pick")
    item = next(h for h in holdings if h["code"] == pick)
    qty = st.number_input("수량(주)", min_value=1, max_value=item["qty"], value=item["qty"], step=1, key=f"iv_sellqty_{pick}")

    if st.button(f"{item['name']} {int(qty):,}주 매도", key="iv_sell_go", use_container_width=True):
        _after(_order(nick, "sell", pick, item["name"], int(qty), today), f"{item['name']} {int(qty):,}주 매도")


def _history(summary):
    trades = sorted(summary["trades"], key=lambda t: str(t.get("at", "")), reverse=True)[:30]

    if not trades:
        md(ui.frag('<div class="ar-empty">이번 시즌 주문 내역이 없어요.</div>'))

        return

    table = [
        [str(t["at"])[5:16].replace("T", " "), t["name"], ("매수" if t["side"] == "buy" else "매도") + (f" ({t['note']})" if t.get("note") else ""), f"{t['qty']:,}주", _px(t["price"])]
        for t in trades
    ]
    md(ui.frag(ui.data_table(
        ["시각", "종목", "구분", "수량", "체결가"], table,
        "minmax(0,1.1fr) minmax(0,1.4fr) minmax(0,.6fr) minmax(0,.8fr) minmax(0,1fr)",
    )))


def render_invest(data, nick, today):
    if not nick:
        st.info("로그인하면 주식 투자를 할 수 있어요. (상단 로그인 · 닉네임 등록)")

        return

    key = store.nick_key(nick)
    md(f"<style>{CSS}</style>")

    held_codes = [c for c in inv.replay(inv.trades_of(data, key, inv.month_text(today.year, today.month)))[0]]
    prices = live_prices(held_codes)
    summary = inv.summary(data, key, today.year, today.month, prices.get)

    render_alerts(nick, data, summary, today)

    md(ui.frag(ui.section("주식 투자", "📈")))
    md(
        f'<div class="ar-wal"><div class="k">{today.month}월 시즌 총 자산 (현금 + 주식)</div>'
        f'<div class="v {_tone(summary["equity"] - wallet.START)}">{wallet.won(summary["equity"])}</div>'
        f'<div class="s">총 수익률 {summary["ret"]:+.2f}% · 시작 {wallet.short_won(wallet.START)}</div></div>'
    )
    md(ui.frag(ui.stat_cards([
        {"k": "현금", "v": wallet.short_won(summary["cash"]), "s": f"예치금 {wallet.short_won(inv.RESERVE)}은 항상 남겨요"},
        {"k": "투자 가능", "v": wallet.short_won(summary["free"]), "s": "현금 − 예치금"},
        {"k": "주식 평가", "v": wallet.short_won(summary["value"]), "s": f"평가손익 {wallet.short_won(summary['unrealized'], sign=True)}"},
        {"k": "실현손익", "v": wallet.short_won(summary["realized"], sign=True), "s": "판 종목에서 확정된 손익"},
    ])))

    tab_find, tab_have, tab_log = st.tabs(["🔎 종목 찾기", "📦 내 보유", "🧾 주문 내역"])

    with tab_find:
        text = st.text_input("종목 이름 또는 6자리 코드", key="iv_query", placeholder="예: 삼성전자 · 005930")
        results = cached_search(text.strip()) if text.strip() else []

        if text.strip() and not results:
            st.warning("종목을 찾지 못했어요. 이름을 바꾸거나 6자리 코드로 입력해 보세요.")
        elif results:
            pick = st.selectbox(
                "검색 결과", [r[0] for r in results], key="iv_pick",
                format_func=lambda c: next(f"{n} ({c}{' · ' + m if m else ''})" for code, n, m in results if code == c),
            )
            name = next(n for code, n, _ in results if code == pick)
            _detail(data, nick, today, pick, name, summary)
        else:
            st.caption("종목을 검색하면 현재가·최근 상승률·뉴스·공시를 보고 바로 사고팔 수 있어요.")

    with tab_have:
        _holdings(data, nick, today, summary)

    with tab_log:
        _history(summary)

    st.caption(
        "가상 투자예요. 수수료·세금은 없고, 체결가는 누르는 순간 네이버 금융 현재가(마감 후엔 종가)예요. "
        "시즌(월)이 끝나면 보유 종목은 그 달 마지막 거래일 종가로 정산돼요."
    )
