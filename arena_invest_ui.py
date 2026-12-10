"""자유 주식 투자 화면 (상점 탭 안의 '주식 투자'). 계산은 arena_invest.py."""

import datetime
import time
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

import arena_flags as flags
import arena_global as glb
import arena_index as ix
import arena_invest as inv
import arena_margin as mg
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
.ar-ixg{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px;margin:6px 0 12px}
.ar-ixc{background:linear-gradient(155deg,#1a1a20,#121216);border:1px solid #2d2d36;border-radius:12px;padding:10px 12px}
.ar-ixc.ar-up{border-color:#5a2a2a;box-shadow:0 0 14px -8px #ff6b6b}.ar-ixc.ar-dn{border-color:#26385a;box-shadow:0 0 14px -8px #6ea8ff}
.ar-ixc .n{font-size:13px;font-weight:800;color:#f2f2f2}.ar-ixc .p{font-size:18px;font-weight:900;color:#fff;margin-top:2px;font-variant-numeric:tabular-nums}
.ar-ixc .c{font-size:13px;font-weight:800}.ar-ixc .c.ar-up{color:#ff6b6b}.ar-ixc .c.ar-dn{color:#6ea8ff}.ar-ixc .g{font-size:11px;color:#b4b4bd;margin-top:2px}
@media (max-width:560px){.ar-ixg{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""

HUD_CSS = """
.hud-top{display:flex;justify-content:space-between;align-items:flex-end;gap:10px;flex-wrap:wrap;padding:10px 14px;margin:6px 0 10px;border:1px solid #16301f;border-radius:12px;background:radial-gradient(600px 160px at 0 0,rgba(46,230,160,.12),transparent 60%),#06090c;font-family:"JetBrains Mono","SF Mono",Consolas,monospace;box-shadow:0 0 22px -12px #2ee6a0}
.hud-top .t{font-size:10.5px;letter-spacing:.2em;color:#79917f;font-weight:700}.hud-top .t b{color:#2ee6a0}
.hud-top .big{font-size:34px;font-weight:800;line-height:1.05;font-variant-numeric:tabular-nums;color:#e4efe8}
.hud-top .big.ar-up{color:#ff5d73;text-shadow:0 0 16px rgba(255,93,115,.55)}.hud-top .big.ar-dn{color:#5aa2ff;text-shadow:0 0 16px rgba(90,162,255,.55)}
.hud-top .kv{display:flex;gap:16px;flex-wrap:wrap}.hud-top .kv div{font-size:10px;color:#79917f;letter-spacing:.12em}.hud-top .kv b{display:block;font-size:15px;color:#d6e6dc;letter-spacing:0;font-variant-numeric:tabular-nums}
.hud-pos{margin:6px 0 12px;padding:10px 12px;border:1px solid #16301f;border-radius:12px;background:#06090c;font-family:"JetBrains Mono",Consolas,monospace}
.hud-pos .h{font-size:10.5px;letter-spacing:.18em;color:#79917f;font-weight:700;margin-bottom:6px}
.hud-pos .r{display:grid;grid-template-columns:112px 1fr 64px;gap:8px;align-items:center;padding:4px 0;font-size:11.5px;color:#cfe0d5}
.hud-pos .bar{position:relative;height:14px;background:#0e1713;border-radius:3px;overflow:hidden}
.hud-pos .bar i{position:absolute;top:0;bottom:0}.hud-pos .bar u{position:absolute;top:-2px;bottom:-2px;width:2px;background:#fff;box-shadow:0 0 6px #fff}
.hud-pos .r>span:first-child{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.hud-pos .l{color:#2ee6a0}.hud-pos .s{color:#ff5d73}.hud-pos .v{text-align:right;font-weight:800;font-variant-numeric:tabular-nums}
.ar-ixc{font-family:"JetBrains Mono",Consolas,monospace;background:#06090c !important;border-radius:8px !important}
.ar-ixc .p{font-size:17px}
.hud-sec{margin:8px 0 4px;font-family:"JetBrains Mono",Consolas,monospace;font-size:11px;letter-spacing:.16em;color:#79917f;font-weight:700}.hud-sec b{color:#2ee6a0}
.pc-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:10px;margin:4px 0 12px}
.pc{background:linear-gradient(160deg,#10151a,#0a0d11);border:1px solid #232c34;border-radius:12px;padding:12px 12px 10px;font-family:"JetBrains Mono",Consolas,monospace;color:#d6e6dc;box-shadow:0 8px 22px -14px #000}
.pc.dg{border-color:#7a2633;box-shadow:0 0 18px -8px #ff5d73}
.pc-h{display:flex;flex-wrap:wrap;gap:5px;align-items:center;margin-bottom:8px}.pc-n{font-size:14px;font-weight:800;color:#f2f6f3;margin-right:2px}
.pc-b{font-size:10px;font-weight:800;letter-spacing:.06em;padding:2px 6px;border-radius:4px;background:#1b242b;color:#9db0a5}
.pc-b.lg{background:rgba(46,230,160,.16);color:#2ee6a0}.pc-b.sh{background:rgba(255,93,115,.16);color:#ff5d73}.pc-b.sp{background:rgba(255,180,84,.16);color:#ffb454}
.pc-b.st{margin-left:auto}.pc-b.st.danger{background:#ff5d73;color:#1a0509}.pc-b.st.profit{background:rgba(46,230,160,.2);color:#2ee6a0}.pc-b.st.active{background:#1b242b;color:#9db0a5}
.pc-g{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px 10px;margin-bottom:10px}
.pc-g span{display:block;font-size:9.5px;letter-spacing:.12em;color:#6b7f73;font-weight:700}.pc-g b{font-size:14px;font-variant-numeric:tabular-nums;color:#e4efe8}
.pc-bar{position:relative;height:8px;border-radius:4px;background:#161d23;overflow:visible}.pc-bar i{position:absolute;top:0;bottom:0}
.pc-bar i.z{width:2px;background:#4a5a52;top:-3px;bottom:-3px}.pc-bar i.m{width:3px;background:#fff;box-shadow:0 0 6px #fff;top:-3px;bottom:-3px;border-radius:2px}
.pc-l{display:flex;justify-content:space-between;font-size:9px;color:#5f7168;margin-top:5px;letter-spacing:.08em}
@media (max-width:560px){.hud-top .big{font-size:28px}.hud-pos .r{grid-template-columns:70px 1fr 64px}}
"""
CSS = CSS + HUD_CSS
CSS = CSS + getattr(ui, "CONTRAST_CSS", "")


def md(text):
    st.markdown(text, unsafe_allow_html=True)


def _fp(v, x):
    """포지션 가격 표시: 지수·코인은 소수점 값, 주식은 원."""

    return f"{x:,.2f}" if v.get("idx") else _px(x)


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
        if ix.is_coin(code):
            return glb.coin_closes(ix.symbol_of(code))

        if ix.is_index(code):
            return glb.index_closes(ix.symbol_of(code))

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
        codes.extend(inv.codes_of(data, key, month_key))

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
            "balance": s["equity"], "days": len(s["account"]["days"]), "stock_pnl": s["unrealized"] + s["realized"] + s["lev_unrealized"] + s["lev_realized"],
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

    if flags.on(data, "radar"):
        try:
            import arena_radar_ui

            if arena_radar_ui.check_alerts(nick, data):
                st.rerun()
        except Exception:
            pass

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

    if check_margin(nick, data, summary, today):
        sold = True

    if sold:
        cached_quote.clear()
        st.rerun()

    return hits


def _margin_open(nick, code, name, qty, lev, direction, today, rule=None):
    key = store.nick_key(nick)
    fresh = inv.quote(code)

    if not fresh:
        return "현재가를 불러오지 못했어요. 잠시 뒤 다시 눌러 주세요."

    order = {"code": code, "name": name, "dir": direction, "lev": lev, "qty": qty, "price": fresh["price"], "rule": rule or {}}

    if fresh.get("usd"):
        order["usd"], order["fx"] = fresh["usd"], fresh.get("fx")

    now_text = datetime.datetime.now(KST).isoformat(timespec="seconds")

    try:
        return store.update(lambda d: inv.apply_margin_open(d, key, today.year, today.month, order, now_text))
    except Exception as error:
        return f"저장 실패: {str(error)[:120]}"


def _margin_close(nick, pid, code, pct, reason):
    key = store.nick_key(nick)
    fresh = inv.quote(code)

    if not fresh:
        return "현재가를 불러오지 못했어요. 잠시 뒤 다시 눌러 주세요."

    now_text = datetime.datetime.now(KST).isoformat(timespec="seconds")

    try:
        return store.update(lambda d: mg.close_position(d, key, pid, fresh["price"], reason, pct, now_text))
    except Exception as error:
        return f"저장 실패: {str(error)[:120]}"


def check_margin(nick, data, summary, today):
    """열린 롱·숏의 강제청산·손절·익절을 확인해요 (앱이 열려 있을 때). 실행하면 True."""

    key = store.nick_key(nick)
    acted = False

    for b in mg.breaches([v for v in summary.get("lev", []) if v.get("live")]):
        v = b["view"]
        side = "롱" if v["dir"] == "long" else "숏"
        title = f"{side} {v['lev']}배 {b['name']}"

        if b["kind"] == "liq":
            if not _margin_close(nick, b["id"], v["code"], 100, "강제청산"):
                st.warning(f"{title}: 손실이 증거금의 {int(mg.LIQ_LOSS * 100)}%에 닿아 강제 청산됐어요.")
                acted = True

            continue

        label = "손절" if b["kind"] == "stop" else "익절"
        part = f" · {b['sell_pct']}%({b['qty']:,}주)만 청산" if b["partial"] else ""
        text = f"{title}: 증거금 대비 {b['roe']:+.1f}% — {label} 기준에 도달했어요.{part}"

        def run():
            problem = _margin_close(nick, b["id"], v["code"], b["sell_pct"], label)

            if not problem and b["partial"]:
                store.update(lambda d: mg.mark_done(d, key, b["id"], b["kind"]))

            return problem

        if b["auto"]:
            problem = run()

            if problem:
                st.error(f"{text} 자동 청산 실패: {problem}")
            else:
                st.toast(f"자동 {label}: {title}")
                acted = True
        else:
            st.warning(text)

            if st.button(f"{title} {b['sell_pct']}% 청산", key=f"iv_mclose_{b['id']}_{b['kind']}"):
                problem = run()

                if problem:
                    st.error(problem)
                else:
                    cached_quote.clear()
                    st.rerun()

    return acted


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
        kind = row.get("kind")

        if kind == "margin_close":
            problem = _margin_close(nick, row["pid"], row["code"], int(row["qty"]), "예약")
        elif kind == "margin_open":
            if not row.get("idx") and not glb.regular_session(row["code"])[0]:
                continue  # 정규장이 아니면 예약을 지우지 않고 기다려요

            lev = int(row.get("lev") or 1)
            free = (summary or {}).get("free", 0)
            if row.get("idx"):
                margin_amount = free * row["qty"] / 100 if row.get("mode") == "pct" else float(row["qty"])
                qty = margin_amount * lev / q["price"] if q["price"] else 0
            else:
                qty = int(free * row["qty"] / 100 * lev // q["price"]) if row.get("mode") == "pct" else int(row["qty"])
            problem = (_margin_open(nick, row["code"], row["name"], qty, lev, row.get("dir", "long"), today, row.get("rule"))
                       if qty > 0 and (row.get("idx") or qty >= 1) else "수량이 0이라 진입하지 못했어요.")
        else:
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
    """예약 주문 입력: 매수 예약 · 손절/익절(매도) 예약 · 롱/숏 진입 예약."""

    if not flags.on(data, "pending"):
        return

    with st.expander("⏰ 예약 주문 (매수·손절·롱·숏)"):
        side_text = st.radio("구분", ["매수 예약", "매도 예약(손절·익절)", "📈 롱 진입 예약", "📉 숏 진입 예약"], horizontal=True, key=f"iv_ps_{code}")
        margin = "진입" in side_text
        direction = "long" if "롱" in side_text else "short"
        buy = side_text.startswith("매수") or margin
        trig_text = st.radio(
            "조건", ["이 가격 이하가 되면", "이 가격 이상이 되면"], horizontal=True, key=f"iv_pt_{code}",
            help="매수·롱·숏 진입: 이하/이상 가격에 닿으면 실행 / 매도: 이하=손절, 이상=익절",
        )
        trigger = "le" if "이하" in trig_text else "ge"
        c1, c2 = st.columns(2)
        target = c1.number_input("기준 가격(원)", min_value=1.0, value=float(price or 1), step=100.0, key=f"iv_pp_{code}")
        lev, rule = 1, None

        if margin:
            lev = st.slider("레버리지(배)", 1, mg.MAX_LEV, 2, key=f"iv_pl_{code}")

        mode_text = st.radio(
            "수량 방식", ["주 수로", "비율(%)로"], horizontal=True, key=f"iv_pm_{code}",
            help="비율: 매수는 '투자 가능 금액', 롱·숏은 '증거금으로 쓸 투자 가능 금액', 매도는 '보유 수량'의 %를 체결 때 계산해요",
        )
        pct_mode = mode_text.startswith("비율")

        if pct_mode:
            qty = st.slider("비율(%)", 1, 100, 10 if buy else 50, key=f"iv_pq_{code}")
        else:
            qty = c2.number_input("수량(주)", min_value=1, value=1, step=1, key=f"iv_pq_{code}")

        if margin:
            st.markdown("**진입 뒤 적용할 손절·익절 규칙 (선택)**")
            rule = _rule_inputs(f"iv_pmr_{code}")
            rule = rule if (rule["stop"] or rule["take"]) else None
            title = ("롱" if direction == "long" else "숏") + f" {lev}배 진입 예약"
        else:
            title = {("buy", "le"): "매수 예약", ("buy", "ge"): "돌파 매수 예약", ("sell", "le"): "손절 예약", ("sell", "ge"): "익절 예약"}[("buy" if buy else "sell", trigger)]

        if st.button(f"{title} 걸기", key=f"iv_pgo_{code}", use_container_width=True):
            key = store.nick_key(nick)
            now_text = datetime.datetime.now(KST).isoformat(timespec="seconds")
            extra = {"kind": "margin_open", "dir": direction, "lev": lev, "rule": rule} if margin else None

            try:
                problem = store.update(lambda d: inv.add_pending(
                    d, key, code, name, "buy" if buy else "sell", int(qty), trigger, target, now_text, "pct" if pct_mode else "qty", extra))
            except Exception as error:
                problem = f"저장 실패: {str(error)[:120]}"

            if problem:
                st.error(problem)
            else:
                st.toast(f"{title}을 걸었어요. 저장되어 다른 화면에 다녀와도 남아 있어요.")
                st.rerun()

        st.caption("앱이 열려 있을 때(이 화면을 볼 때)만 가격을 확인해요. 체결·진입 때 예치금 500만원 규칙은 그대로 적용돼요.")


def _size_text(r):
    if r.get("kind") == "margin_close":
        return f"포지션의 {r['qty']}% 청산"

    if r.get("kind") == "margin_open":
        base = f"투자 가능 금액의 {r['qty']}%를 증거금으로" if r.get("mode") == "pct" else (f"증거금 {wallet.won(r['qty'])}" if r.get("idx") else f"{r['qty']:,}주")

        return f"{base} ({r.get('lev', 1)}배)"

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
    mode = st.radio("거래 방식", ["현물 (사고팔기)", "롱·숏 (레버리지)"] if flags.on(data, "margin") else ["현물 (사고팔기)"], horizontal=True, key=f"iv_mode_{code}")

    if mode.startswith("롱"):
        margin_form(nick, data, today, code, name, price, summary)

        if flags.on(data, "pending"):
            pending_form(nick, data, code, name, price)

        return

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


def _rule_inputs(prefix, defaults=None):
    """롱·숏 손절·익절 입력 (증거금 대비 %). 반환: dict(stop, take, auto, stop_sell, take_sell)"""

    d = defaults or {}
    c1, c2 = st.columns(2)
    stop = c1.number_input("손절 기준(증거금 대비 %)", -95.0, 0.0, float(d.get("stop") or 0.0), 1.0, key=f"{prefix}_s", help="0이면 사용 안 함. 레버리지가 반영된 수익률이에요")
    take = c2.number_input("익절 기준(증거금 대비 %)", 0.0, 1000.0, float(d.get("take") or 0.0), 1.0, key=f"{prefix}_t", help="0이면 사용 안 함")
    e1, e2 = st.columns(2)
    ss = e1.slider("손절 때 청산 비율(%)", 10, 100, int(d.get("stop_sell") or 100), 10, key=f"{prefix}_ss")
    ts = e2.slider("익절 때 청산 비율(%)", 10, 100, int(d.get("take_sell") or 100), 10, key=f"{prefix}_ts")
    auto = st.checkbox("기준에 닿으면 자동으로 청산", value=bool(d.get("auto")), key=f"{prefix}_a")

    return {"stop": stop or None, "take": take or None, "auto": auto, "stop_sell": ss, "take_sell": ts}


def margin_form(nick, data, today, code, name, price, summary):
    """롱·숏 진입 입력."""

    dir_text = st.radio("방향", ["📈 롱 (오르면 이익)", "📉 숏 (내리면 이익)"], horizontal=True, key=f"iv_md_{code}")
    direction = "long" if "롱" in dir_text else "short"
    lev = st.slider("레버리지(배)", 1, mg.MAX_LEV, 2, key=f"iv_ml_{code}", help="높을수록 이익도 손실도 커지고 청산가가 가까워져요")
    room = summary["free"]
    max_qty = int(room * lev // price) if price else 0
    qty = st.number_input("수량(주)", min_value=1, max_value=10_000_000, value=1, step=1, key=f"iv_mq_{code}")
    margin = qty * price / lev
    liq = mg.liq_price({"entry": price, "dir": direction, "lev": lev})
    st.caption(
        f"포지션 금액 {wallet.won(qty * price)} · 필요 증거금 {wallet.won(margin)} · 청산가 약 {_px(liq)} "
        f"({'−' if direction == 'long' else '+'}{mg.LIQ_LOSS / lev * 100:.1f}%) · 투자 가능 금액 {wallet.won(room)} (최대 {max_qty:,}주)"
    )

    with st.expander("🎯 손절·익절 규칙 같이 걸기 (선택)"):
        rule = _rule_inputs(f"iv_mr_{code}")

    label = ("📈 롱 " if direction == "long" else "📉 숏 ") + f"{lev}배 진입"
    open_now, why = glb.regular_session(code)

    if not open_now:
        st.warning(why + " 지금은 진입할 수 없고, 아래 '가격 예약'은 걸어 두면 정규장이 열린 뒤에 확인해요.")

    if st.button(label, key=f"iv_mgo_{code}", type="primary", use_container_width=True, disabled=max_qty < 1 or not open_now):
        problem = _margin_open(nick, code, name, int(qty), lev, direction, today, rule if (rule["stop"] or rule["take"]) else None)
        _after(problem, f"{name} {label} 완료")

    st.caption("가상 투자예요. 진입가는 누르는 순간의 현재가이고, 손실은 증거금까지만 나요. 앱이 열려 있을 때 청산가·규칙을 확인해요.")


def _autosave_mrule(nick, pid):
    key = store.nick_key(nick)
    g = st.session_state.get
    stop, take = float(g(f"iv_pr_{pid}_s") or 0.0), float(g(f"iv_pr_{pid}_t") or 0.0)
    problem = store.update(lambda d: mg.set_rule(d, key, pid, stop, take, bool(g(f"iv_pr_{pid}_a")), g(f"iv_pr_{pid}_ss") or 100, g(f"iv_pr_{pid}_ts") or 100))
    st.toast(problem or "규칙을 저장했어요.")


def margin_panel(nick, data, summary, today):
    """열린 롱·숏 목록 + 규칙 · 청산 · 청산 예약, 닫힌 기록."""

    md(ui.frag(ui.section("롱·숏 포지션", "📊")))
    key = store.nick_key(nick)
    views = summary.get("lev") or []

    if not views:
        st.caption("열린 롱·숏이 없어요. 종목 화면에서 '롱·숏 (레버리지)'를 골라 진입할 수 있어요.")

    for v in views:
        long_ = v["dir"] == "long"
        tone = _tone(v["pnl"])
        md(
            f'<div class="ar-iv"><div class="nm">{"📈 롱" if long_ else "📉 숏"} {v["lev"]}배 · {ui.esc(v["name"])} <span class="cd">{(v["code"][3:] + " · 포지션 " + wallet.short_won(v["margin"] * v["lev"])) if v.get("idx") else v["code"] + " · " + format(v["qty"], ",") + "주"}</span></div>'
            f'<div class="px {tone}">{wallet.short_won(v["pnl"], sign=True)}<span class="chg">증거금 대비 {v["roe"]:+.1f}%</span></div>'
            f'<div class="cd">진입 {_fp(v, v["entry"])} → 현재 {_fp(v, v["price"])} ({v["move"]:+.2f}%) · 증거금 {wallet.short_won(v["margin"])} · '
            f'청산가 {_fp(v, v["liq"])}</div>'
            + (f'<div class="cd">규칙: {_mrule_text(v)}</div>' if (v.get("stop") or v.get("take")) else "")
            + "</div>"
        )
        c1, c2, c3 = st.columns(3)
        pid = v["id"]

        if c1.button("전량 청산", key=f"iv_mcl_{pid}", use_container_width=True):
            _after(_margin_close(nick, pid, v["code"], 100, "수동"), f"{v['name']} 청산")

        if c2.button("50% 청산", key=f"iv_mcl5_{pid}", use_container_width=True, disabled=(v["qty"] < 2 and not v.get("idx"))):
            _after(_margin_close(nick, pid, v["code"], 50, "수동"), f"{v['name']} 50% 청산")

        if c3.button("25% 청산", key=f"iv_mcl2_{pid}", use_container_width=True, disabled=(v["qty"] < 4 and not v.get("idx"))):
            _after(_margin_close(nick, pid, v["code"], 25, "수동"), f"{v['name']} 25% 청산")

        with st.expander(f"규칙 · 청산 예약 — {v['name']}"):
            p = f"iv_pr_{pid}"
            c1, c2 = st.columns(2)
            c1.number_input("손절 기준(증거금 대비 %)", -95.0, 0.0, float(v.get("stop") or 0.0), 1.0, key=f"{p}_s", on_change=_autosave_mrule, args=(nick, pid))
            c2.number_input("익절 기준(증거금 대비 %)", 0.0, 1000.0, float(v.get("take") or 0.0), 1.0, key=f"{p}_t", on_change=_autosave_mrule, args=(nick, pid))
            e1, e2 = st.columns(2)
            e1.slider("손절 때 청산 비율(%)", 10, 100, int(v.get("stop_sell") or 100), 10, key=f"{p}_ss", on_change=_autosave_mrule, args=(nick, pid))
            e2.slider("익절 때 청산 비율(%)", 10, 100, int(v.get("take_sell") or 100), 10, key=f"{p}_ts", on_change=_autosave_mrule, args=(nick, pid))
            st.checkbox("기준에 닿으면 자동으로 청산", value=bool(v.get("auto")), key=f"{p}_a", on_change=_autosave_mrule, args=(nick, pid))
            st.caption("값을 바꾸면 바로 저장돼요. 한 번 일부만 청산한 규칙은 다시 걸어야 또 실행돼요.")
            st.markdown("**가격으로 청산 예약**")
            r1, r2, r3 = st.columns(3)
            trig = r1.selectbox("조건", ["이 가격 이하", "이 가격 이상"], key=f"iv_mcrt_{pid}")
            target = r2.number_input("가격" if v.get("idx") else "가격(원)", min_value=0.0001, value=float(v["price"]), step=1.0 if v.get("idx") else 100.0, key=f"iv_mcrp_{pid}")
            share = r3.slider("청산 비율(%)", 10, 100, 100, 10, key=f"iv_mcrs_{pid}")

            if st.button("청산 예약 걸기", key=f"iv_mcrg_{pid}", use_container_width=True):
                now_text = datetime.datetime.now(KST).isoformat(timespec="seconds")
                problem = store.update(lambda d: inv.add_pending(
                    d, key, v["code"], v["name"], "sell", int(share), "le" if "이하" in trig else "ge", target, now_text, "pct", {"kind": "margin_close", "pid": pid}))

                if problem:
                    st.error(problem)
                else:
                    st.toast("청산 예약을 걸었어요.")
                    st.rerun()

    closed = sorted(summary.get("lev_closed") or [], key=lambda r: str(r.get("closed_at", "")), reverse=True)[:15]

    if closed:
        table = [
            [str(r.get("closed_at", ""))[5:16].replace("T", " "), r["name"], ("롱 " if r["dir"] == "long" else "숏 ") + f"{r['lev']}배", (wallet.short_won(r["margin"] * r["lev"]) if r.get("idx") else f"{r['qty']:,}주"),
             f"{_fp(r, r['entry'])} → {_fp(r, r['exit'])}", f"{wallet.short_won(r['pnl'], sign=True)} ({r['reason']})"]
            for r in closed
        ]
        md(ui.frag(ui.data_table(
            ["시각", "종목", "방향", "수량", "진입 → 청산", "손익"], table,
            "minmax(0,1fr) minmax(0,1.2fr) minmax(0,.7fr) minmax(0,.7fr) minmax(0,1.5fr) minmax(0,1.2fr)",
        )))


def _mrule_text(v):
    bits = []

    if v.get("stop"):
        bits.append(f"손절 {v['stop']:+.0f}% → {int(v.get('stop_sell') or 100)}% 청산")

    if v.get("take"):
        bits.append(f"익절 {v['take']:+.0f}% → {int(v.get('take_sell') or 100)}% 청산")

    return " · ".join(bits) + (" · 자동" if v.get("auto") else " · 알림만")


def _spark(rows, width=560, height=110):
    """일봉 [(날짜, 종가)] → 작은 선 그래프 SVG."""

    vals = [c for _, c in rows][-120:]

    if len(vals) < 2:
        return ""

    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0
    pts = " ".join(f"{i / (len(vals) - 1) * width:.1f},{height - 8 - (v - lo) / span * (height - 16):.1f}" for i, v in enumerate(vals))
    up = vals[-1] >= vals[0]
    color = "#ff6b6b" if up else "#6ea8ff"

    return (f'<svg viewBox="0 0 {width} {height}" preserveAspectRatio="none" style="width:100%;height:{height}px;display:block">'
            f'<polyline fill="none" stroke="{color}" stroke-width="2.2" points="{pts}"/></svg>')


def _index_cards(codes):
    with ThreadPoolExecutor(max_workers=6) as pool:
        quotes = list(pool.map(cached_quote, codes))

    cards = []

    for (code, name, group, icon), q in zip(ix.ITEMS, quotes):
        if not q:
            cards.append(f'<div class="ar-ixc"><div class="n">{icon} {ui.esc(name)}</div><div class="p">-</div><div class="g">{ui.esc(group)} · 시세 없음</div></div>')
            continue

        tone = _tone(q["pct"])
        cards.append(
            f'<div class="ar-ixc {tone}"><div class="n">{icon} {ui.esc(name)}</div><div class="p">{q["price"]:,.2f}</div>'
            f'<div class="c {tone}">{q["pct"]:+.2f}%</div><div class="g">{ui.esc(group)}</div></div>'
        )

    return '<div class="ar-ixg">' + "".join(cards) + "</div>"


def hud_top(summary, today):
    tone = _tone(summary["equity"] - wallet.START)

    return (
        f'<div class="hud-top"><div><div class="t"><b>●</b> LIVE · {today.month}월 시즌 총 자산</div><div class="big {tone}">{wallet.won(summary["equity"])}</div></div>'
        f'<div class="kv"><div>수익률<b>{summary["ret"]:+.2f}%</b></div><div>투자 가능<b>{wallet.short_won(summary["free"])}</b></div>'
        f'<div>평가손익<b>{wallet.short_won(summary["unrealized"], sign=True)}</b></div><div>실현손익<b>{wallet.short_won(summary["realized"], sign=True)}</b></div></div></div>'
    )


ROE_MIN, ROE_MAX = -90.0, 100.0   # 막대 범위: 청산(-90%) ~ +100%


def position_card(name, direction, lev, entry, roe, pnl, liq=None, margin=None, price=None, spot=False):
    """포지션 한 장짜리 카드 (내 포지션 목록·채팅 공유에서 같이 써요). roe = 증거금 대비 수익률(%), 현물이면 spot=True."""

    win = pnl >= 0 if pnl is not None else roe >= 0
    zero = (0 - ROE_MIN) / (ROE_MAX - ROE_MIN) * 100
    pos = min(max((roe - ROE_MIN) / (ROE_MAX - ROE_MIN) * 100, 0), 100)
    left, width = (zero, pos - zero) if pos >= zero else (pos, zero - pos)
    col = "#2ee6a0" if win else "#ff5d73"
    danger = (not spot) and roe <= -60
    status = "DANGER" if danger else ("PROFIT" if roe >= 0 else "ACTIVE")
    side = "SPOT" if spot else ("LONG" if direction == "long" else "SHORT")
    side_cls = "sp" if spot else ("lg" if direction == "long" else "sh")
    badge2 = "" if spot else f'<span class="pc-b {side_cls}">{side} {lev}x</span>'
    badge1 = f'<span class="pc-b sp">SPOT</span>' if spot else ""
    stats = [("손익", f'<b style="color:{col}">{wallet.short_won(pnl, sign=True)}</b>' if pnl is not None else "-"), ("수익률", f'<b style="color:{col}">{roe:+.1f}%</b>')]

    if not spot:
        stats += [("진입가", f"<b>{entry:,.2f}</b>")]

        if liq:
            stats += [("청산가", f"<b>{liq:,.2f}</b>")]

        if price:
            stats += [("현재가", f"<b>{price:,.2f}</b>")]

        if margin:
            stats += [("증거금", f"<b>{wallet.short_won(margin)}</b>")]

    cells = "".join(f'<div><span>{k}</span>{v}</div>' for k, v in stats)

    return (
        f'<div class="pc {"dg" if danger else ""}"><div class="pc-h"><span class="pc-n">{ui.esc(str(name)[:12])}</span>{badge1}{badge2}'
        f'<span class="pc-b st {status.lower()}">{status}</span></div>'
        f'<div class="pc-g">{cells}</div>'
        f'<div class="pc-bar"><i class="z" style="left:{zero:.1f}%"></i><i class="f" style="left:{left:.1f}%;width:{max(width, .8):.1f}%;background:{col}"></i><i class="m" style="left:{pos:.1f}%"></i></div>'
        f'<div class="pc-l"><span>청산 {ROE_MIN:.0f}%</span><span>START</span><span>+{ROE_MAX:.0f}%</span></div></div>'
    )


def hud_positions(data, key, month, prices):
    """열려 있는 롱·숏을 카드로 보여줘요."""

    cards = []

    for p in mg.open_of(data, key, month)[:8]:
        v = mg.view(p, prices.get(p["code"]))
        cards.append(position_card(p.get("name", ""), p["dir"], p["lev"], p["entry"], v["roe"], v["pnl"], v["liq"], p["margin"], v["price"]))

    if not cards:
        return ""

    return '<div class="hud-sec"><b>▍</b>OPEN POSITIONS</div><div class="pc-grid">' + "".join(cards) + "</div>"


def _set_margin(percent):
    st.session_state["iv_ix_amt"] = float(st.session_state.get("iv_ix_free", 0.0)) * percent / 100


@st.cache_data(ttl=60, show_spinner=False)
def cached_candles(code):
    return glb.intraday_candles(code)


@st.cache_data(ttl=300, show_spinner=False)
def deep_candles(code):
    """최근 분봉 앞에 과거 분봉(최근 약 2주)을 이어 붙여요. (캔들목록, 안내문구)"""

    base = [list(c) for c in cached_candles(code)]

    try:
        import arena_hist

        return arena_hist.history(code, base)
    except Exception as error:
        return base, f"과거 이어붙이기 실패: {str(error)[:60]}"


def _live_fragment(func, every=1):
    """몇 초마다 스스로 다시 그리는 조각 (지원하지 않는 버전이면 일반 함수)."""

    maker = getattr(st, "fragment", None)

    if maker:
        try:
            return maker(run_every=every)(func)
        except TypeError:
            pass

    return func


def _drag_trade(nick, code, name, ev, ticks, lev, amount, today):
    """드래그 한 번 = 한 번 이상의 진입·청산. 방향을 바꾸면 그 순간 지금 포지션을 청산하고 새 방향으로 진입해요.
    가격은 화면이 보낸 값이 아니라 서버가 기록한 시세(시각 t0)와 지금 조회한 현재가만 써요. 한 번의 저장으로 기록해요."""

    key = store.nick_key(nick)
    now_ms = int(time.time() * 1000)
    base = {"id": ev.get("id")}
    legs = ev.get("legs") if isinstance(ev.get("legs"), list) and ev.get("legs") else [{"dir": ev.get("dir"), "t0": ev.get("t0")}]
    legs = legs[:8]
    tick_map = {t: p for t, p in ticks}

    def tick_at(t):
        """시각 t 의 서버 기록 시세. 정확히 같은 시각이 없으면 ±3초 안에서 가장 가까운 기록을 써요."""

        try:
            t = int(t)
        except (TypeError, ValueError):
            return None

        if t in tick_map:
            return tick_map[t]

        near = min(ticks, key=lambda row: abs(row[0] - t), default=None)

        return near[1] if near and abs(near[0] - t) <= 3000 else None

    entries = []

    for leg in legs:
        entry = tick_at(leg.get("t0")) if isinstance(leg, dict) else None

        if leg.get("dir") not in ("long", "short") or entry is None or now_ms - int(leg.get("t0") or 0) > 90 * 1000:
            return {**base, "text": "시세 기록을 찾지 못해 취소했어요", "tone": "lose"}

        entries.append(entry)

    # 청산가 = 손을 뗀 순간(t1) 화면에 보였던 서버 기록 시세. 이후에 새로 조회한 값은 쓰지 않아요 (안 닿은 가격에 청산되는 문제 방지)
    t1 = ev.get("t1")
    exit_price = tick_at(t1) if t1 is not None else None

    if exit_price is None or abs(now_ms - int(t1 or 0)) > 90 * 1000:
        recent = [p for t, p in ticks if now_ms - t <= 30 * 1000]
        exit_price = recent[-1] if recent else None

    if exit_price is None:
        return {**base, "text": "현재가를 불러오지 못해 취소했어요", "tone": "lose"}

    fresh = {"price": exit_price}
    exits = entries[1:] + [fresh["price"]]
    now_text = datetime.datetime.now(KST).isoformat(timespec="seconds")
    state = {"pnl": 0.0, "done": 0, "problem": ""}

    def mutate(d):
        for leg, entry, exit_price in zip(legs, entries, exits):
            qty = amount * lev / entry
            order = {"code": code, "name": name, "dir": leg["dir"], "lev": lev, "qty": qty, "price": entry, "rule": {}}
            problem = inv.apply_margin_open(d, key, today.year, today.month, order, now_text)

            if problem:
                state["problem"] = problem

                return None

            row = d["invest"][key]["margin"][-1]
            problem = mg.close_position(d, key, row["id"], exit_price, "드래그", 100, now_text)

            if problem:
                state["problem"] = problem

                return None

            state["pnl"] += mg.pnl_of({"entry": entry, "qty": qty, "dir": leg["dir"], "margin": amount}, exit_price)
            state["done"] += 1

        return None

    try:
        store.update(mutate)
    except Exception as error:
        return {**base, "text": f"저장 실패: {str(error)[:100]}", "tone": "lose"}

    if not state["done"]:
        return {**base, "text": state["problem"][:60] or "거래하지 못했어요", "tone": "lose"}

    pnl = state["pnl"]
    last_dir = legs[state["done"] - 1]["dir"]
    side = "롱" if last_dir == "long" else "숏"
    last_i = state["done"] - 1
    text = f"{'방향 전환 ' + str(state['done']) + '회 · ' if state['done'] > 1 else ''}{side} {lev}배 {entries[last_i]:,.0f}→{exits[last_i]:,.0f} 청산 {wallet.short_won(pnl, sign=True)}"
    tone = "win" if pnl >= 0 else "lose"

    if state["problem"]:
        text = f"💀 증거금 부족으로 전환 실패 · 여기까지 {wallet.short_won(pnl, sign=True)}"
        tone = "lose"

    return {**base, "text": text, "tone": tone, "exit": exits[state["done"] - 1], "pnl": pnl}


def _roll_candles(candles, price, now_ms):
    """현재가로 1분봉을 갱신해요 (같은 분이면 고·저·종가 갱신, 새 분이면 새 봉)."""

    minute = now_ms // 60000 * 60000

    if candles and candles[-1][0] == minute:
        c = candles[-1]
        c[2], c[3], c[4] = max(c[2], price), min(c[3], price), price
    else:
        prev = candles[-1][4] if candles else price
        candles.append([minute, prev, max(prev, price), min(prev, price), price, 0.0])
        del candles[:-4000]


@_live_fragment
def drag_live(nick, code, name, today):
    """실시간 캔들 차트 + 드래그 트레이딩. 켜져 있을 때만 1초마다 시세를 받아요."""

    try:
        from arena_drag import drag_chart
    except Exception as error:
        st.error(f"드래그 차트를 불러오지 못했어요: {str(error)[:80]} (arena_drag.py와 arena_drag_chart 폴더를 확인해 주세요)")

        return

    state = st.session_state
    tick_key, can_key, mark_key = f"iv_tk_{code}", f"iv_cd_{code}", f"iv_mk_{code}"
    on = bool(state.get("iv_dr_on"))

    if can_key not in state or not state[can_key]:
        deep, note = deep_candles(code)
        state[can_key] = [list(c) for c in deep]
        state[f"iv_hn_{code}"] = note
        state.setdefault(tick_key, [])

    candles, ticks = state[can_key], state[tick_key]
    book, chg, src = None, None, ""
    fresh = inv.quote(code, strict=True) if (on or not candles) else None

    rej_key = f"iv_rej_{code}"

    if fresh and ticks and abs(fresh["price"] / ticks[-1][1] - 1) > 0.03 and state.get(rej_key, 0) < 3:
        state[rej_key] = state.get(rej_key, 0) + 1
        fresh = None  # 직전 값에서 3% 넘게 튄 시세는 오류로 보고 버려요 (3번 연속이면 진짜 급변으로 받아들여요)
    elif fresh:
        state[rej_key] = 0

    if fresh:
        now_ms = int(time.time() * 1000)
        chg, src = fresh.get("pct"), fresh.get("source", "")

        if on:
            ticks.append([now_ms, fresh["price"]])
            del ticks[:-900]

        _roll_candles(candles, fresh["price"], now_ms)

    if on:
        book = glb.coin_orderbook(code)

    last = ticks[-1] if ticks else ([candles[-1][0], candles[-1][4]] if candles else None)
    lev = int(state.get("iv_dr_lev") or 5)
    amount = float(state.get("iv_dr_amt") or 1_000_000)
    shown = candles[-900:] if on else candles   # 켜져 있을 땐 1초마다 다시 보내니 가볍게, 꺼져 있을 땐 과거 전부
    ev = drag_chart(
        shown, last, lev, amount, ix.NAMES.get(code, code), f"{lev}배 · 증거금 {wallet.short_won(amount)}", book=book, stats={"chg": chg, "src": src},
        marks=state.get(mark_key, []), result=state.get(f"iv_dr_res_{code}"), enabled=on, key=f"iv_drag_{code}",
    )
    done = state.setdefault("iv_dr_done", set())

    if on and ev and ev.get("id") and ev["id"] not in done:
        done.add(ev["id"])
        res = _drag_trade(nick, code, name, ev, ticks, lev, amount, today)
        state[f"iv_dr_res_{code}"] = res

        if res.get("exit") is not None:
            state.setdefault(mark_key, []).append({"t": int(time.time() * 1000), "dir": ev.get("dir"), "lev": lev, "exit": res["exit"], "pnl": res["pnl"]})
            del state[mark_key][:-6]

        cached_quote.clear()
        st.rerun()


def render_drag(nick, today, code, name, free):
    md(ui.frag(ui.section("드래그 트레이딩", "🖱")))
    st.caption("차트를 누른 채로 **위로 올리면 롱, 아래로 내리면 숏**을 잡고, **손을 떼면 그 가격에 청산**돼요. 드래그 중 **Space(또는 🔒 고정모드)** 를 누르면 손을 떼도 포지션이 유지되고, 화면을 탭하면 청산돼요. 휠로 확대·축소, 위쪽 버튼으로 분봉을 바꿀 수 있어요. 손익은 증거금 × 레버리지 기준이에요.")
    c1, c2 = st.columns(2)
    c1.slider("레버리지(배)", 1, mg.MAX_LEV, 5, key="iv_dr_lev")
    c2.number_input("증거금(원)", min_value=10_000.0, max_value=float(max(free, 10_000.0)), value=float(min(1_000_000, max(free, 10_000))), step=100_000.0, key="iv_dr_amt")
    on = st.toggle("실시간 차트 켜기 (1초마다 시세 갱신)", key="iv_dr_on")

    if free < 10_000:
        st.warning("투자 가능 금액이 부족해요. (예치금 500만원은 남겨야 해요)")

    drag_live(nick, code, name, today)
    note = st.session_state.get(f"iv_hn_{code}")

    if note:
        st.caption(f"ℹ {note} (코인이 아닌 종목은 최근 구간만 보여요)")

    if not on:
        st.caption("위 스위치를 켜면 차트가 움직이고 드래그할 수 있어요. 다른 화면을 볼 때는 꺼 두면 시세 조회를 아껴요.")

    st.caption("코인은 업비트 원화 시세(약 1초 간격)를 써서 가장 잘 움직여요. 지수는 야후 시세라 지연되거나 장이 닫혀 있으면 거의 안 움직여요.")


def render_index(data, nick, today, summary):
    """지수·코인 선물 (롱·숏 + 레버리지). 증거금(원)을 정하면 레버리지를 곱한 금액만큼 포지션을 잡아요."""

    md(ui.frag(ui.section("지수·코인 선물", "⚡")))
    md(_index_cards([c for c, _, _, _ in ix.ITEMS]))
    code = st.selectbox("거래할 상품", [c for c, _, _, _ in ix.ITEMS], key="iv_ix_pick", format_func=lambda c: ix.NAMES[c])
    name = ix.NAMES[code]
    q = cached_quote(code)

    if not q:
        st.warning("시세를 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.")

        return

    price = q["price"]
    tone = _tone(q["pct"])
    rows = cached_closes(code)
    md(
        f'<div class="ar-iv"><div class="nm">{ui.esc(name)} <span class="cd">{ui.esc(ix.symbol_of(code))} · 출처 {ui.esc(q.get("source", ""))}</span></div>'
        f'<div class="px {tone}">{price:,.2f}<span class="chg">{q["change"]:+,.2f} ({q["pct"]:+.2f}%)</span></div>'
        f'<div class="cd">{"거래 중" if q["status"] == "OPEN" else "마감"} · {ui.esc(q["time"])}</div>{_spark(rows)}</div>'
    )

    free = float(summary["free"])
    st.session_state["iv_ix_free"] = free
    dir_text = st.radio("방향", ["📈 롱 (오르면 이익)", "📉 숏 (내리면 이익)"], horizontal=True, key="iv_ix_dir")
    direction = "long" if "롱" in dir_text else "short"
    lev = st.slider("레버리지(배)", 1, mg.MAX_LEV, 5, key="iv_ix_lev")

    if "iv_ix_amt" not in st.session_state:
        st.session_state["iv_ix_amt"] = float(min(1_000_000, max(free, 10_000)))

    c1, c2, c3, c4 = st.columns(4)

    for col, pct in zip((c1, c2, c3, c4), (10, 25, 50, 100)):
        col.button(f"{pct}%", key=f"iv_ix_p{pct}", use_container_width=True, on_click=_set_margin, args=(pct,))

    amount = st.number_input("증거금(원)", min_value=10_000.0, max_value=float(max(free, 10_000.0)), step=100_000.0, key="iv_ix_amt",
                             help="내가 실제로 거는 돈이에요. 포지션 금액 = 증거금 × 레버리지")
    notional = amount * lev
    qty = notional / price if price else 0.0
    liq = mg.liq_price({"entry": price, "dir": direction, "lev": lev})
    st.caption(
        f"포지션 금액 {wallet.won(notional)} · 청산가 약 {liq:,.2f} ({'−' if direction == 'long' else '+'}{mg.LIQ_LOSS / lev * 100:.1f}%) · "
        f"투자 가능 금액 {wallet.won(free)}"
    )

    with st.expander("🎯 손절·익절 규칙 같이 걸기 (선택)"):
        rule = _rule_inputs(f"iv_ixr_{code}")

    label = ("📈 롱 " if direction == "long" else "📉 숏 ") + f"{lev}배 진입"

    if st.button(label, key="iv_ix_go", type="primary", use_container_width=True, disabled=free < 10_000 or amount > free):
        problem = _margin_open(nick, code, name, qty, lev, direction, today, rule if (rule["stop"] or rule["take"]) else None)
        _after(problem, f"{name} {label} 완료")

    if flags.on(data, "drag"):
        render_drag(nick, today, code, name, free)
        drag_history(data, nick)

    with st.expander("⏰ 가격 예약 (이 가격에 닿으면 진입)"):
        trig_text = st.radio("조건", ["이 가격 이하가 되면", "이 가격 이상이 되면"], horizontal=True, key="iv_ixt")
        target = st.number_input("기준 가격", min_value=0.0001, value=float(price), step=1.0, key="iv_ixp")
        share = st.radio("증거금 방식", ["금액(원)", "투자 가능 금액의 %"], horizontal=True, key="iv_ixm")
        pct_mode = share.startswith("투자")
        size = st.slider("투자 가능 금액의 %", 1, 100, 10, key="iv_ixs") if pct_mode else st.number_input("증거금(원)", min_value=10_000.0, value=float(min(1_000_000, max(free, 10_000))), step=100_000.0, key="iv_ixa")
        title = ("롱" if direction == "long" else "숏") + f" {lev}배 진입 예약"

        if st.button(f"{title} 걸기", key="iv_ixpg", use_container_width=True):
            key = store.nick_key(nick)
            now_text = datetime.datetime.now(KST).isoformat(timespec="seconds")
            extra = {"kind": "margin_open", "idx": True, "dir": direction, "lev": lev, "rule": rule if (rule["stop"] or rule["take"]) else None}
            problem = store.update(lambda d: inv.add_pending(
                d, key, code, name, "buy", int(size), "le" if "이하" in trig_text else "ge", target, now_text, "pct" if pct_mode else "amt", extra))

            if problem:
                st.error(problem)
            else:
                st.toast(f"{title}을 걸었어요.")
                st.rerun()

    st.caption(
        "가상 투자예요. 실제 선물이 아니라 지수·코인 시세(야후 파이낸스, 약간 지연될 수 있어요)를 따라 손익을 계산해요. "
        "코인은 24시간, 지수는 해당 시장이 열려 있는 시간에 움직여요. 앱이 열려 있을 때만 청산가·규칙·예약을 확인해요."
    )


def _refresh_prices():
    """보유 종목 시세 캐시만 비워서 평가손익을 최신으로 다시 불러와요 (화면 전체 새로고침 아님)."""

    cached_quote.clear()
    st.session_state["iv_refresh_at"] = datetime.datetime.now(KST).strftime("%H:%M:%S")


def _holdings(data, nick, today, summary):
    holdings = summary["holdings"]

    if not holdings:
        md(ui.frag('<div class="ar-empty">아직 보유한 종목이 없어요. 왼쪽 탭에서 종목을 찾아 사 보세요.</div>'))
        margin_panel(nick, data, summary, today)
        saved_panel(nick, data)

        return

    c1, c2 = st.columns([1, 3])
    c1.button("🔄 평가손익 새로고침", key="iv_refresh_pnl", use_container_width=True, on_click=_refresh_prices)
    c2.caption(f"최신 시세로 평가손익을 다시 계산해요 · 마지막 갱신 {st.session_state.get('iv_refresh_at') or '자동(30초 캐시)'}")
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

    md(ui.frag(ui.section("매도", "💸")))
    pick = st.selectbox("종목", [h["code"] for h in holdings], format_func=lambda c: next(h["name"] for h in holdings if h["code"] == c), key="iv_sell_pick")
    item = next(h for h in holdings if h["code"] == pick)
    qty = st.number_input("수량(주)", min_value=1, max_value=item["qty"], value=item["qty"], step=1, key=f"iv_sellqty_{pick}")

    if st.button(f"{item['name']} {int(qty):,}주 매도", key="iv_sell_go", use_container_width=True):
        _after(_order(nick, "sell", pick, item["name"], int(qty), today), f"{item['name']} {int(qty):,}주 매도")

    with st.expander("🎯 손절·익절 규칙"):
        rule_pick = st.selectbox("규칙을 걸 종목", [h["code"] for h in holdings], format_func=lambda c: next(h["name"] for h in holdings if h["code"] == c), key="iv_rule_pick")
        rule_item = next(h for h in holdings if h["code"] == rule_pick)
        rule_editor(nick, data, rule_pick, rule_item["name"], rule_item)

    with st.expander("⚡ 롱·숏 포지션 / 예약 주문"):
        margin_panel(nick, data, summary, today)
        saved_panel(nick, data)


def _closed_rows(data, key, month, kind):
    """닫힌 롱·숏 기록. kind: drag(드래그) / future(지수·코인 직접) / stock(주식 롱숏). month 가 None 이면 전체 시즌."""

    out = []

    for r in mg.rows_of(data, key, month):
        if r.get("state") != "closed":
            continue

        is_drag = r.get("reason") == "드래그"
        is_idx = str(r.get("code", "")).startswith("IX:")

        if (kind == "drag" and is_drag) or (kind == "future" and is_idx and not is_drag) or (kind == "stock" and not is_idx):
            out.append(r)

    return sorted(out, key=lambda r: str(r.get("closed_at", "")), reverse=True)


def _stat_line(rows, extra=None):
    """rows 의 통계. extra 는 mg.arch_stat() 으로 얻은 '접어 둔 오래된 기록' 합계를 더해요."""

    pnls = [float(r.get("pnl", 0)) for r in rows]
    ex = extra or {"n": 0, "wins": 0, "pnl": 0.0, "best": 0.0, "worst": 0.0}
    n = len(rows) + ex["n"]
    wins = sum(1 for v in pnls if v > 0) + ex["wins"]

    return {"n": n, "wins": wins, "rate": wins / n * 100 if n else 0.0, "total": sum(pnls) + ex["pnl"],
            "best": max(pnls + [ex["best"]], default=0.0), "worst": min(pnls + [ex["worst"]], default=0.0)}


def _margin_table(rows, limit=30):
    if not rows:
        md(ui.frag('<div class="ar-empty">아직 기록이 없어요.</div>'))

        return

    table = []

    for r in rows[:limit]:
        roe = r.get("pnl", 0) / r["margin"] * 100 if r.get("margin") else 0.0
        table.append([
            str(r.get("closed_at", ""))[5:16].replace("T", " "), str(r.get("name", ""))[:10], f"{'롱' if r['dir'] == 'long' else '숏'} {r['lev']}x",
            f"{_px(r['entry'])} → {_px(r.get('exit', 0))}", f"{wallet.short_won(r.get('pnl', 0), sign=True)} ({roe:+.1f}%)",
        ])

    md(ui.frag(ui.data_table(
        ["청산 시각", "상품", "방향", "진입 → 청산", "손익(증거금 대비)"], table,
        "minmax(0,1fr) minmax(0,1.1fr) minmax(0,.7fr) minmax(0,1.5fr) minmax(0,1.3fr)",
    )))


def _stat_cards(st_):
    md(ui.frag(ui.stat_cards([
        {"k": "거래 수", "v": f"{st_['n']}건", "s": f"승 {st_['wins']} · 패 {st_['n'] - st_['wins']}"},
        {"k": "승률", "v": f"{st_['rate']:.0f}%", "s": "이익으로 닫은 비율"},
        {"k": "손익 합계", "v": wallet.short_won(st_["total"], sign=True), "s": "확정된 손익"},
        {"k": "최고 / 최저", "v": wallet.short_won(st_["best"], sign=True), "s": f"최저 {wallet.short_won(st_['worst'], sign=True)}"},
    ])))


def drag_history(data, nick, limit=6):
    """드래그 트레이딩 차트 아래에 붙는 내 기록 (이번 시즌)."""

    key = store.nick_key(nick)
    rows = _closed_rows(data, key, inv.month_text(datetime.datetime.now(KST).year, datetime.datetime.now(KST).month), "drag")
    md(ui.frag(ui.section("내 드래그 기록", "🖱")))

    month_now = inv.month_text(datetime.datetime.now(KST).year, datetime.datetime.now(KST).month)
    extra = mg.arch_stat(data, key, month_now, "drag")

    if rows or extra["n"]:
        _stat_cards(_stat_line(rows, extra))

    _margin_table(rows, limit)


def _history(data, nick, today, summary):
    key = store.nick_key(nick)
    scope = st.radio("기간", ["이번 시즌", "전체 시즌"], horizontal=True, key="iv_hist_scope")
    month = inv.month_text(today.year, today.month) if scope == "이번 시즌" else None
    drag, fut, stk = (_closed_rows(data, key, month, k) for k in ("drag", "future", "stock"))
    spot = sorted(summary["trades"], key=lambda t: str(t.get("at", "")), reverse=True) if month else []
    sd, sf, ss = (_stat_line(rows_, mg.arch_stat(data, key, month, k)) for rows_, k in ((drag, "drag"), (fut, "future"), (stk, "stock")))
    realized_spot = summary["realized"] if month else 0.0
    open_pnl = (summary["unrealized"] + summary.get("lev_unrealized", 0.0)) if month else 0.0
    total = sd["total"] + sf["total"] + ss["total"] + realized_spot + open_pnl

    md(ui.frag(ui.section("총합 수익", "💰")))
    md(ui.frag(ui.stat_cards([
        {"k": "총합 손익", "v": wallet.short_won(total, sign=True), "s": "아래 항목을 모두 더한 값" + (" (보유 평가손익 포함)" if month else "")},
        {"k": "🖱 드래그", "v": wallet.short_won(sd["total"], sign=True), "s": f"{sd['n']}건 · 승률 {sd['rate']:.0f}%"},
        {"k": "⚡ 지수·코인 선물", "v": wallet.short_won(sf["total"], sign=True), "s": f"{sf['n']}건 · 승률 {sf['rate']:.0f}%"},
        {"k": "📈 주식 투자", "v": wallet.short_won(realized_spot + ss["total"] + (summary["unrealized"] if month else 0), sign=True), "s": "현물 실현·평가 + 주식 롱·숏 청산"},
    ])))

    kind = st.radio("내역 보기", ["🖱 드래그 트레이딩", "⚡ 지수·코인 선물", "📈 주식 투자"], horizontal=True, key="iv_hist_kind")

    if kind.startswith("🖱"):
        _stat_cards(sd)
        _margin_table(drag)
    elif kind.startswith("⚡"):
        _stat_cards(sf)
        _margin_table(fut)
        st.caption("버튼·예약·규칙으로 진입해 닫은 지수·코인 선물이에요. (드래그로 한 건 따로 모아요)")
    else:
        if not spot and not stk:
            md(ui.frag('<div class="ar-empty">주식 거래 내역이 없어요.</div>'))
        if spot:
            table = [
                [str(t["at"])[5:16].replace("T", " "), t["name"], ("매수" if t["side"] == "buy" else "매도") + (f" ({t['note']})" if t.get("note") else ""), f"{t['qty']:,}주", _px(t["price"])]
                for t in spot[:30]
            ]
            md(ui.frag(ui.data_table(
                ["시각", "종목", "구분", "수량", "체결가"], table,
                "minmax(0,1.1fr) minmax(0,1.4fr) minmax(0,.6fr) minmax(0,.8fr) minmax(0,1fr)",
            )))

        if stk:
            st.caption("주식 롱·숏 청산 기록")
            _margin_table(stk)


def render_invest(data, nick, today):
    if not nick:
        st.info("로그인하면 주식 투자를 할 수 있어요. (상단 로그인 · 닉네임 등록)")

        return

    key = store.nick_key(nick)
    md(f"<style>{CSS}</style>")

    held_codes = inv.codes_of(data, key, inv.month_text(today.year, today.month))
    prices = live_prices(held_codes)
    summary = inv.summary(data, key, today.year, today.month, prices.get)

    render_alerts(nick, data, summary, today)

    md(ui.frag(ui.section("주식 투자", "📈")))
    md(hud_top(summary, today))
    md(hud_positions(data, key, inv.month_text(today.year, today.month), prices))
    md(ui.frag(ui.stat_cards([
        {"k": "현금", "v": wallet.short_won(summary["cash"]), "s": f"예치금 {wallet.short_won(inv.RESERVE)}은 항상 남겨요"},
        {"k": "투자 가능", "v": wallet.short_won(summary["free"]), "s": "현금 − 예치금"},
        {"k": "주식 평가", "v": wallet.short_won(summary["value"]), "s": f"평가손익 {wallet.short_won(summary['unrealized'], sign=True)}"},
        {"k": "실현손익", "v": wallet.short_won(summary["realized"], sign=True), "s": "판 종목에서 확정된 손익"},
    ])))

    if summary["lev"] or summary["lev_realized"]:
        st.caption(
            f"📊 롱·숏: 증거금 {wallet.short_won(summary['lev_locked'])} 사용 중 · 평가손익 {wallet.short_won(summary['lev_unrealized'], sign=True)}"
            f" · 청산 손익 {wallet.short_won(summary['lev_realized'], sign=True)} (총 자산에 포함돼 있어요)"
        )

    show_ix, show_rd = flags.on(data, "index"), flags.on(data, "radar")
    labels = ["🔎 종목 찾기"] + (["⚡ 지수·코인 선물"] if show_ix else []) + (["📡 시장 레이더"] if show_rd else []) + ["📦 내 보유", "🧾 주문 내역"]
    tab_find, *rest = st.tabs(labels)
    tab_ix = rest.pop(0) if show_ix else None
    tab_rd = rest.pop(0) if show_rd else None
    tab_have, tab_log = rest.pop(0), rest.pop(0)

    with tab_find:
        text = st.text_input("종목 이름 또는 6자리 코드", key="iv_query", placeholder="예: 삼성전자 · 005930")
        results = cached_search(text.strip()) if text.strip() else []

        if not flags.on(data, "overseas"):
            results = [r for r in results if not glb.is_symbol(r[0])]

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

    if tab_ix is not None:
        with tab_ix:
            render_index(data, nick, today, summary)

    if tab_rd is not None:
        with tab_rd:
            import arena_radar_ui

            arena_radar_ui.render_radar(data, nick, today)

    with tab_have:
        _holdings(data, nick, today, summary)

    with tab_log:
        _history(data, nick, today, summary)

    st.caption(
        "가상 투자예요. 수수료·세금은 없고, 체결가는 누르는 순간 네이버 금융 현재가(마감 후엔 종가)예요. "
        "시즌(월)이 끝나면 보유 종목은 그 달 마지막 거래일 종가로 정산돼요."
    )
