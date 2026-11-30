import datetime
import hashlib
import hmac
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from device import sidebar_state as _sidebar_state

st.set_page_config(page_title="MTNW 퀀트 테스트", layout="wide", initial_sidebar_state=_sidebar_state())

import quant_data as qd
import quant_engine as qe
import quant_store as qs
import quant_ui as qui

KST = ZoneInfo("Asia/Seoul")
RED, BLUE = "#d6293a", "#1f5fd1"


def secret(key, default=""):
    try:
        value = st.secrets.get(key)
    except Exception:
        value = None

    return str(value) if value else os.getenv(key, default)


def login():
    if st.session_state.get("pw_ok"):
        return True

    expected = secret("app_password")

    if not expected:
        st.error("Streamlit Secrets에 app_password를 설정하세요.")
        return False

    def verify():
        entered = st.session_state.get("pw", "").encode()
        st.session_state["pw_ok"] = hmac.compare_digest(entered, expected.encode())
        st.session_state["pw"] = ""

    st.title("MTNW 시황")
    st.text_input("비밀번호", type="password", key="pw", on_change=verify)

    if st.session_state.get("pw_ok") is False:
        st.error("비밀번호가 올바르지 않습니다.")

    return False


if not login():
    st.stop()


def pct(x, digits=1):
    return "-" if x is None else f"{x * 100:+.{digits}f}%"


def won(x):
    return f"{x:,.0f}원"


def name_of(code, names):
    return names.get(code, code)


# ---------------------------------------------------------------
# 입력: 종목·전략
# ---------------------------------------------------------------

def universe_input(prefix):
    options = list(qd.DEFAULT_UNIVERSE)
    picked = st.multiselect(
        "종목 (시가총액 상위 대표주)", options, default=options[:10], key=f"{prefix}_codes",
        format_func=lambda c: f"{qd.DEFAULT_UNIVERSE[c]} ({c})",
    )
    extra = st.text_input("직접 추가할 종목코드 (쉼표로 구분, 예: 247540,042700)", key=f"{prefix}_extra")
    codes = list(picked)

    for part in extra.replace(" ", "").split(","):
        if part.isdigit() and len(part) == 6 and part not in codes:
            codes.append(part)

    return codes


def strategy_input(prefix):
    key = st.selectbox("전략", list(qe.STRATEGIES), format_func=lambda k: qe.STRATEGIES[k]["label"], key=f"{prefix}_strategy")
    spec = qe.STRATEGIES[key]
    st.caption(spec["help"])
    params = {}
    cols = st.columns(len(spec["params"]))

    for col, (pkey, label, lo, hi, default, stepv) in zip(cols, spec["params"]):
        params[pkey] = col.slider(label, lo, hi, default, stepv, key=f"{prefix}_{key}_{pkey}")

    return key, params


def cost_input(prefix):
    c1, c2 = st.columns(2)
    fee = c1.number_input("수수료(편도, %)", 0.0, 1.0, qe.DEFAULT_FEE * 100, 0.005, format="%.3f", key=f"{prefix}_fee") / 100
    tax = c2.number_input("매도 거래세(%)", 0.0, 1.0, qe.DEFAULT_TAX * 100, 0.01, format="%.2f", key=f"{prefix}_tax") / 100

    return fee, tax


def get_prices(codes, years, demo):
    if demo:
        return qd.demo_prices(codes, years), {}

    return qd.load_prices(tuple(codes), int(years))


# ---------------------------------------------------------------
# 차트
# ---------------------------------------------------------------

def equity_chart(series_map):
    df = pd.DataFrame(series_map).dropna(how="all")
    df = df / df.iloc[0] * 100
    st.line_chart(df, height=340)


# ---------------------------------------------------------------
# 탭 1: 백테스트
# ---------------------------------------------------------------

def render_backtest():
    st.caption("과거 데이터로 전략을 돌려 봅니다. 신호는 그날 종가로 계산하고 체결은 다음 거래일 종가로 가정하며, 수수료·거래세를 반영합니다.")
    demo = st.checkbox("가상 데이터로 시험 (실제 시세 아님 · 화면 점검용)", key="bt_demo")
    codes = universe_input("bt")
    key, params = strategy_input("bt")
    c1, c2, c3 = st.columns(3)
    years = c1.slider("기간(년)", 1, 10, 5, key="bt_years")
    cash = c2.number_input("시작 자금(원)", 1_000_000, 10_000_000_000, 10_000_000, 1_000_000, key="bt_cash")
    holdout = c3.slider("검증 구간 비율(%)", 0, 50, 30, 5, key="bt_hold", help="뒤쪽 일부를 따로 떼어 성과를 비교합니다. 개발 구간만 좋고 검증 구간이 나쁘면 과최적화를 의심하세요.")
    fee, tax = cost_input("bt")

    if not st.button("백테스트 실행", type="primary", key="bt_go"):
        return

    if len(codes) < 1:
        st.warning("종목을 1개 이상 고르세요.")
        return

    with st.spinner("가격 불러오는 중…"):
        prices, errors = get_prices(codes, years, demo)

    if prices.empty:
        st.error("가격을 불러오지 못했습니다. " + " / ".join(f"{c}: {e}" for c, e in errors.items())[:300])
        return

    if errors:
        st.warning("일부 종목 제외: " + ", ".join(f"{c}({e})" for c, e in errors.items()))

    targets = qe.make_targets(key, params, prices)
    equity, trades = qe.run(prices, targets, qe.blank_state(cash), fee, tax)
    bench = qe.buy_hold_equal(prices, cash, fee)
    m, b = qe.metrics(equity), qe.metrics(bench)

    if not m:
        st.error("데이터가 부족합니다.")
        return

    ts = qe.trade_stats(trades)
    names = {**qd.DEFAULT_UNIVERSE}

    st.subheader("성과")
    cols = st.columns(4)
    cols[0].metric("총수익률", pct(m["total"]), pct(m["total"] - b["total"]) + " vs 단순보유")
    cols[1].metric("연환산(CAGR)", pct(m["cagr"]))
    cols[2].metric("최대낙폭(MDD)", pct(m["mdd"]))
    cols[3].metric("샤프지수", f"{m['sharpe']:.2f}")
    cols = st.columns(4)
    cols[0].metric("매매 횟수", f"{ts['count']}회")
    cols[1].metric("청산 승률", "-" if ts["win_rate"] is None else f"{ts['win_rate'] * 100:.0f}%")
    cols[2].metric("거래비용 합계", won(ts["cost"]))
    cols[3].metric("종목 수 · 기간", f"{prices.shape[1]}개 · {m['days']}일")

    st.caption(f"기간 {m['start'].date()} ~ {m['end'].date()} · 비교 기준은 같은 종목을 첫날 균등 매수 후 보유한 결과(총 {pct(b['total'])}, MDD {pct(b['mdd'])})")
    st.markdown("**자산 추이 (시작=100)**")
    equity_chart({"전략": equity, "단순 보유": bench})
    st.markdown("**낙폭**")
    st.area_chart(pd.DataFrame({"전략": qe.drawdown(equity) * 100, "단순 보유": qe.drawdown(bench) * 100}), height=180)

    if holdout:
        sp = qe.split_metrics(equity, holdout / 100)

        if sp:
            st.markdown(f"**개발 vs 검증 구간** (경계 {sp['cut'].date()})")
            table = pd.DataFrame({
                "구간": ["개발", "검증"],
                "총수익률": [pct(sp["train"]["total"]), pct(sp["test"]["total"])],
                "연환산": [pct(sp["train"]["cagr"]), pct(sp["test"]["cagr"])],
                "MDD": [pct(sp["train"]["mdd"]), pct(sp["test"]["mdd"])],
                "샤프": [f"{sp['train']['sharpe']:.2f}", f"{sp['test']['sharpe']:.2f}"],
            })
            st.dataframe(table, hide_index=True, use_container_width=True)

            if sp["test"]["sharpe"] < sp["train"]["sharpe"] * 0.5:
                st.warning("검증 구간 성과가 개발 구간보다 많이 낮습니다. 과최적화 가능성을 의심해 보세요.")

    if trades:
        st.markdown("**매매 내역 (최근 200건)**")
        df = pd.DataFrame(trades[-200:])
        df["종목"] = df["symbol"].map(lambda c: name_of(c, names))
        df["구분"] = df["side"].map({"BUY": "매수", "SELL": "매도"})
        df["수익률"] = df.apply(lambda r: pct(r["ret"]) if r["side"] == "SELL" else "", axis=1)
        out = df.rename(columns={"date": "날짜", "qty": "수량", "price": "체결가", "cost": "비용", "pnl": "실현손익"})
        st.dataframe(out[["날짜", "종목", "구분", "수량", "체결가", "비용", "실현손익", "수익률"]].iloc[::-1],
                     hide_index=True, use_container_width=True)

    st.info("과거 성과가 미래 수익을 보장하지 않습니다. 이 도구는 아이디어 검증·연습용이며 투자 권유가 아닙니다.")


# ---------------------------------------------------------------
# 탭 2: 모의 계좌
# ---------------------------------------------------------------

def is_admin():
    expected = secret("admin_password")

    if not expected:
        return False

    if st.session_state.get("quant_admin"):
        return True

    with st.expander("관리자 로그인 (모든 계좌 삭제 가능)"):
        entered = st.text_input("관리자 비밀번호", type="password", key="quant_admin_pw")

        if st.button("확인", key="quant_admin_go"):
            if hmac.compare_digest(entered.encode(), expected.encode()):
                st.session_state["quant_admin"] = True
                st.rerun()

            st.error("비밀번호가 올바르지 않습니다.")

    return False


def advance(account, prices):
    """모의 계좌를 마지막 확정 거래일까지 이어서 돌립니다. 새로 반영한 거래일 수를 돌려줍니다."""

    closed = qd.latest_closed_date(prices)

    if closed is None:
        return 0

    prices = prices[prices.index <= closed]
    last = pd.Timestamp(account["last_date"])

    if prices.index[-1] <= last:
        return 0

    targets = qe.make_targets(account["strategy"], account["params"], prices)
    equity, trades = qe.run(prices, targets, account["state"], account["fee"], account["tax"], start_after=last)

    for day, value in equity.items():
        account["equity"].append([str(day.date()), float(value)])

    account["trades"].extend(trades)
    account["last_date"] = str(prices.index[-1].date())

    return len(equity)


MAX_ACCOUNTS = 20
NICK_OK = lambda n: 2 <= len(n) <= 12 and all(ch.isalnum() or ch == "_" for ch in n)


def pin_hash(name, pin):
    return hashlib.sha256(f"{name}:{pin}".encode()).hexdigest()


def load_group_prices(accounts, demo):
    """같은 종류(실데이터/가상)의 모든 계좌가 쓰는 종목을 한 번에 불러옵니다."""

    codes = sorted({c for a in accounts.values() if bool(a.get("demo")) == demo for c in a["codes"]})

    if not codes:
        return pd.DataFrame(), {}

    return get_prices(tuple(codes), 3, demo)


def catch_up_all(accounts):
    """모든 계좌를 최신 확정 거래일까지 따라잡습니다. (처리한 계좌 수, 실패 메시지)"""

    frames, problems = {}, []

    for demo in (False, True):
        prices, errors = load_group_prices(accounts, demo)
        frames[demo] = prices

        if prices.empty and any(bool(a.get("demo")) == demo for a in accounts.values()):
            problems.append("가격을 불러오지 못했습니다: " + " / ".join(f"{c}: {e}" for c, e in list(errors.items())[:3]))

    def mutate(d):
        done = 0

        for name, acc in d["accounts"].items():
            prices = frames[bool(acc.get("demo"))]
            missing = [c for c in acc["codes"] if c not in prices.columns]

            if prices.empty or missing:
                continue

            done += 1 if advance(acc, prices[acc["codes"]]) else 0

        return done

    done = qs.update(mutate) if any(not f.empty for f in frames.values()) else 0

    return done, problems, frames


def render_create(accounts):
    left = MAX_ACCOUNTS - len(accounts)

    with st.expander(f"➕ 내 모의 계좌 만들기 (남은 자리 {left}/{MAX_ACCOUNTS})", expanded=not accounts):
        if left <= 0:
            st.info("참가 자리가 모두 찼습니다. 기존 계좌를 삭제하면 새로 만들 수 있습니다.")
            return

        c1, c2 = st.columns(2)
        name = c1.text_input("닉네임 (2~12자, 한글·영문·숫자·_)", key="pa_name").strip()
        pin = c2.text_input("삭제용 PIN (숫자 4자리)", type="password", max_chars=4, key="pa_pin")
        cash = st.number_input("시작 자금(원)", 100_000, 10_000_000_000, 10_000_000, 100_000, key="pa_cash",
                               help="계좌마다 다르게 정할 수 있습니다. 같은 전략이라도 금액에 따라 정수 주식 수가 달라집니다.")
        st.caption(f"시작 자금: {won(cash)}")
        demo = st.checkbox("가상 데이터 사용 (화면 점검용, 실제 시세 아님)", key="pa_demo")
        codes = universe_input("pa")
        key, params = strategy_input("pa")
        fee, tax = cost_input("pa")

        if st.button("계좌 만들기", type="primary", key="pa_create"):
            if not NICK_OK(name):
                st.error("닉네임은 2~12자의 한글·영문·숫자·_ 만 쓸 수 있습니다.")
            elif name in accounts:
                st.error("이미 있는 닉네임입니다.")
            elif not (pin.isdigit() and len(pin) == 4):
                st.error("PIN은 숫자 4자리입니다.")
            elif not codes:
                st.error("종목을 고르세요.")
            else:
                prices, errors = get_prices(tuple(codes), 3, demo)
                closed = qd.latest_closed_date(prices) if not prices.empty else None

                if closed is None:
                    st.error("가격을 불러오지 못해 계좌를 만들 수 없습니다.")
                    return

                usable = [c for c in codes if c in prices.columns]

                def create(d):
                    if len(d["accounts"]) >= MAX_ACCOUNTS or name in d["accounts"]:
                        return False

                    d["accounts"][name] = {
                        "strategy": key, "params": params, "codes": usable, "cash0": float(cash),
                        "fee": fee, "tax": tax, "demo": bool(demo), "pin": pin_hash(name, pin),
                        "created": datetime.datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
                        "last_date": str(closed.date()), "state": qe.blank_state(cash),
                        "trades": [], "equity": [[str(closed.date()), float(cash)]],
                    }

                    return True

                if qs.update(create):
                    st.success(f"'{name}' 계좌를 만들었습니다. 다음 거래일 종가부터 매매가 시작됩니다.")
                    st.rerun()
                else:
                    st.error("만들지 못했습니다. (자리가 찼거나 같은 닉네임이 방금 생겼습니다)")


def account_summary(name, acc, last_row):
    state = acc["state"]
    stock = 0.0

    for sym, pos in state["positions"].items():
        price = last_row.get(sym, pos["avg"])
        stock += (pos["avg"] if pd.isna(price) else float(price)) * pos["qty"]

    total = state["cash"] + stock

    return total, stock


def render_paper():
    st.caption(
        f"가상 계좌로 전략을 실전처럼 이어서 돌립니다. 누구나 자기 계좌를 만들 수 있고(최대 {MAX_ACCOUNTS}명), 서로 수익률을 비교합니다. "
        "계좌를 만든 다음 거래일부터 장마감 종가로 체결하며, 화면을 열 때 아직 처리하지 않은 거래일을 자동으로 따라잡습니다."
    )
    st.caption("저장 위치: " + qs.storage_kind())
    admin = is_admin()
    accounts = qs.load()["accounts"]

    render_create(accounts)
    accounts = qs.load()["accounts"]

    if not accounts:
        st.info("아직 모의 계좌가 없습니다. 위에서 첫 계좌를 만들어 보세요.")
        return

    done, problems, frames = catch_up_all(accounts)
    accounts = qs.load()["accounts"]

    if done:
        st.toast(f"{done}개 계좌에 새 거래일을 반영했습니다")

    for message in problems:
        st.warning(message)

    # ---- 순위표 ----
    rows, curves = [], {}

    for name, acc in accounts.items():
        prices = frames[bool(acc.get("demo"))]
        last_row = prices.ffill().iloc[-1] if not prices.empty else {}
        total, stock = account_summary(name, acc, last_row)
        eq = pd.Series({pd.Timestamp(d): v for d, v in acc["equity"]})
        m = qe.metrics(eq) if len(eq) >= 3 else None
        curves[name] = eq
        rows.append({
            "name": name, "strategy": qe.STRATEGIES.get(acc["strategy"], {}).get("label", acc["strategy"]),
            "cash0": acc["cash0"], "total": total, "ret": total / acc["cash0"] - 1,
            "mdd": m["mdd"] if m else None, "trades": len(acc["trades"]),
        })

    rows.sort(key=lambda r: -r["ret"])

    for i, r in enumerate(rows):
        r["rank"] = i + 1

    st.markdown(qui.CSS, unsafe_allow_html=True)
    st.subheader(f"참가자 순위 ({len(accounts)}/{MAX_ACCOUNTS})")
    st.caption("시작 자금이 달라도 비교할 수 있도록 수익률 기준 순위입니다.")
    pick = st.selectbox("내 계좌 선택", [r["name"] for r in rows], key="pa_pick", format_func=lambda n: f"{n}")
    st.markdown(qui.board_table(rows, pick), unsafe_allow_html=True)

    # ---- 계좌 상세 (HTS 스타일) ----
    acc = accounts[pick]
    prices = frames[bool(acc.get("demo"))]
    clean = prices.ffill() if not prices.empty else prices
    last_row = clean.iloc[-1] if len(clean) else {}
    prev_row = clean.iloc[-2] if len(clean) > 1 else {}
    state = acc["state"]
    names = qd.DEFAULT_UNIVERSE
    label = qe.STRATEGIES.get(acc["strategy"], {}).get("label", acc["strategy"])
    holdings = []

    for sym, pos in state["positions"].items():
        price = last_row.get(sym, pos["avg"]) if len(clean) else pos["avg"]
        price = pos["avg"] if pd.isna(price) else float(price)
        prev = prev_row.get(sym) if len(clean) > 1 else None
        holdings.append({"name": name_of(sym, names), "code": sym, "qty": pos["qty"], "avg": pos["avg"], "price": price,
                         "prev": None if prev is None or pd.isna(prev) else float(prev), "value": price * pos["qty"]})

    total, stock = account_summary(pick, acc, last_row)
    eq = curves[pick]
    m = qe.metrics(eq) if len(eq) >= 3 else None

    st.markdown(qui.header(pick, label, acc["created"], acc["last_date"], total, acc["cash0"], state["cash"], stock,
                           m["mdd"] if m else None, acc.get("demo", False)), unsafe_allow_html=True)

    t_hold, t_orders, t_fills, t_curve = st.tabs(["잔고", "예정 주문", "체결 내역", "계좌 추이"])

    with t_hold:
        st.markdown(qui.holdings_table(holdings, state["cash"], total), unsafe_allow_html=True)

    with t_orders:
        orders, note = [], "다음 거래일에 예정된 주문이 없습니다. 현재 보유를 유지합니다."

        if len(clean):
            try:
                targets = qe.make_targets(acc["strategy"], acc["params"], clean[acc["codes"]])
                orders = qe.plan_orders(state, clean[acc["codes"]].iloc[-1], targets.iloc[-1])
            except Exception:
                orders = []

        if orders:
            note = "전략이 마지막 종가 기준으로 낸 신호입니다. 다음 거래일 종가에 체결되며, 실제 수량은 그날 종가·잔고에 따라 조금 달라질 수 있습니다."

        st.markdown(qui.orders_table(orders, lambda c: name_of(c, names), note), unsafe_allow_html=True)

    with t_fills:
        st.markdown(qui.trades_table(acc["trades"], lambda c: name_of(c, names)), unsafe_allow_html=True)

    with t_curve:
        if len(eq) >= 2:
            equity_chart({pick: eq, **({"참가자 평균": pd.DataFrame({n: s / s.iloc[0] for n, s in curves.items() if len(s) >= 2}).mean(axis=1) * eq.iloc[0]}
                                        if len(curves) > 1 else {})})
        else:
            st.caption("아직 거래일이 지나지 않아 추이가 없습니다. 다음 거래일 장마감 후 다시 열면 반영됩니다.")

        multi = {n: s for n, s in curves.items() if len(s) >= 2}

        if len(multi) > 1:
            st.markdown("**전체 참가자 추이 (시작=100)**")
            equity_chart(multi)

    with st.expander("🗑 계좌 삭제"):
        pin = "" if admin else st.text_input("계좌 PIN", type="password", max_chars=4, key="pa_del_pin")
        sure = st.checkbox(f"'{pick}' 계좌를 삭제합니다", key="pa_del_ok")

        if sure and st.button("삭제", key="pa_del"):
            ok = admin or (acc.get("pin") and hmac.compare_digest(acc["pin"], pin_hash(pick, pin)))

            if ok:
                qs.update(lambda d: d["accounts"].pop(pick, None))
                st.rerun()
            else:
                st.error("PIN이 맞지 않습니다.")


st.title("📊 퀀트 테스트")
tab_bt, tab_pa = st.tabs(["🔬 백테스트", "💼 모의 계좌"])

with tab_bt:
    render_backtest()

with tab_pa:
    render_paper()
