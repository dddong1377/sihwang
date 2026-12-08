import hmac
import os
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import streamlit as st

import quant_calc as qc
import quant_ext as qx
import quant_viz as qv
import quant_data as qd

from device import sidebar_state as _sidebar_state

st.set_page_config(page_title="MTNW 퀀트 분석", layout="wide", initial_sidebar_state=_sidebar_state())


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


PERIODS = {"3개월": 63, "6개월": 126, "1년": 252}

CARD_CSS = """
<style>
.qg{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:6px 0 10px}
.qc{border:1px solid rgba(128,128,128,.32);border-radius:12px;padding:9px 12px}
.qc .k{font-size:12px;opacity:.7}
.qc .v{font-size:19px;font-weight:800;margin-top:1px;font-variant-numeric:tabular-nums}
.qc .s{font-size:11.5px;opacity:.65;margin-top:2px;line-height:1.4}
.qc .v.up{color:#e5484d}.qc .v.dn{color:#2f6fed}
@media (max-width:700px){.qg{grid-template-columns:repeat(2,minmax(0,1fr))}.qc .v{font-size:18px}}
</style>
"""


def fmt(value, digits=2, suffix="", sign=False):
    if value is None:
        return "-"

    return f"{value:+.{digits}f}{suffix}" if sign else f"{value:.{digits}f}{suffix}"


def card(label, value, sub="", tone=""):
    return f'<div class="qc"><div class="k">{label}</div><div class="v {tone}">{value}</div><div class="s">{sub}</div></div>'


def tone_of(value):
    return "" if value is None or value == 0 else ("up" if value > 0 else "dn")


def vol_note(vol):
    if vol is None:
        return ""

    return "낮은 편" if vol < 20 else "보통" if vol < 35 else "높은 편" if vol < 50 else "매우 높음"


def rsi_note(value):
    if value is None:
        return ""

    return "과열권" if value >= 70 else "침체권" if value <= 30 else "중립"


def cards_html(s):
    items = [
        card("1개월", fmt(s["r1m"], 2, "%", True), "최근 21거래일", tone_of(s["r1m"])),
        card("3개월", fmt(s["r3m"], 2, "%", True), "최근 63거래일", tone_of(s["r3m"])),
        card("1년", fmt(s["r1y"], 2, "%", True), f"{s['days']}거래일 데이터" if s["r1y"] is None else "최근 252거래일", tone_of(s["r1y"])),
        card("변동성(연환산)", fmt(s["vol"], 1, "%"), f"{vol_note(s['vol'])} · 최근 20일 {fmt(s['vol20'], 1, '%')}"),
        card("최대 낙폭", fmt(s["mdd"], 1, "%"), "기간 중 고점 대비 가장 크게 빠진 폭", "dn" if s["mdd"] else ""),
        card("고점 대비", fmt(s["from_high"], 1, "%", True), f"저점 대비 {fmt(s['from_low'], 1, '%', True)}", tone_of(s["from_high"])),
        card("샤프지수", fmt(s["sharpe"], 2), "위험(변동성) 한 단위당 수익 · 1 이상이면 양호"),
        card("소르티노", fmt(s["sortino"], 2), "하락한 날의 흔들림만 위험으로 계산"),
        card("하루 손실 위험", fmt(s["var95"], 2, "%"), "20일 중 하루쯤은 이 값 이하(95%)", "dn" if s["var95"] else ""),
        card("RSI(14)", fmt(s["rsi"], 0), rsi_note(s["rsi"])),
        card("20일선 이격", fmt(s["ma20"], 1, "%", True), f"60일선 {fmt(s['ma60'], 1, '%', True)}", tone_of(s["ma20"])),
        card("상승한 날 비율", fmt(s["win"], 0, "%"), "일간 수익률이 +인 날"),
    ]

    return CARD_CSS + '<div class="qg">' + "".join(items) + "</div>"


def one_liner(name, s):
    parts = [f"{name}"]

    if s["r1m"] is not None:
        parts.append(f"최근 1개월 {s['r1m']:+.1f}%")

    if s["vol"] is not None:
        parts.append(f"변동성 연 {s['vol']:.0f}%({vol_note(s['vol'])})")

    if s["mdd"] is not None:
        parts.append(f"최대 낙폭 {s['mdd']:.0f}%")

    if s["rsi"] is not None:
        parts.append(f"RSI {s['rsi']:.0f}({rsi_note(s['rsi'])})")

    return " · ".join(parts)


@st.cache_data(ttl=900, show_spinner=False)
def load(code, name, days):
    rows, source, error = qd.closes(code)
    series = qc.to_series(rows)

    return (series.iloc[-days:] if len(series) else series), source, error


def pick(label, key, default=""):
    text = st.text_input(label, value=default, key=key, placeholder="예: 삼성전자 또는 005930")
    text = text.strip()

    if not text:
        return None

    code, name = qd.find_stock(text)

    if not code:
        st.warning(name)

        return None

    return {"code": code, "name": name}


qv.md(qv.PAGE_CSS)
st.title("📐 퀀트 분석")
st.caption(f"계산 엔진: {qc.engine_label()} · 가격은 토스·네이버 공개 일봉 · 골드만삭스 계정 필요 없음")

snapshot = st.session_state.get("snapshot") or {}
movers = [
    stock for key in ("gainers", "losers") for stock in (snapshot.get(key) or [])
    if isinstance(stock, dict) and stock.get("symbol") and stock.get("name")
]

col_a, col_b, col_c = st.columns([3, 3, 2])

with col_a:
    first = pick("종목 1", "q_first")

with col_b:
    second = pick("종목 2 (비교할 때만)", "q_second")

with col_c:
    period = st.radio("기간", list(PERIODS), index=2, horizontal=True, key="q_period")

with st.expander("설정", expanded=False):
    rf = st.number_input("무위험수익률(연 %) · 샤프/알파 계산에 사용", 0.0, 20.0, 0.0, 0.25, key="q_rf")

days = PERIODS[period]
loaded = []

for entry in (first, second):
    if not entry:
        continue

    series, source, error = load(entry["code"], entry["name"], days)

    if len(series) < 30:
        st.error(f"{entry['name']} 가격을 충분히 불러오지 못했어요. {error}")
        continue

    loaded.append((entry, series, source))

st.markdown(CARD_CSS, unsafe_allow_html=True)

try:   # 터미널 스타일(검정 + 주황 번호 머리띠) 공통 테마
    import terminal_theme as _tt

    st.markdown(f"<style>{_tt.GLOBAL_CSS}</style>", unsafe_allow_html=True)
except Exception:
    pass

tab_main, tab_sig, tab_port, tab_bt, tab_sim, tab_term = st.tabs(["📈 종목 분석", "🧭 신호·국면", "🧺 비교·포트폴리오", "🧪 백테스트", "🎲 시뮬레이션", "🖥 터미널"])


def need_stock():
    if not loaded:
        st.info("위에서 종목 1에 종목 이름이나 6자리 코드를 입력하면 이 탭이 채워져요.")
        return False

    return True


def num_note(text):
    st.caption(text)


# ---------------------------------------------------------------
# 📈 종목 분석
# ---------------------------------------------------------------

with tab_main:
    if not need_stock():
        pass

    for entry, series, source in loaded:
        stats = qc.summary(series, rf)
        cvar_pair = qx.var_cvar(series)
        calmar = qx.calmar(series)
        dd = qx.drawdown_info(series) or {}

        st.subheader(f"{entry['name']} ({entry['code']})")
        st.caption(f"{series.index[0].date()} ~ {series.index[-1].date()} · {len(series)}거래일 · 출처 {source} · 종가 {stats['last']:,.0f}원")
        st.markdown(cards_html(stats), unsafe_allow_html=True)

        under = dd.get("underwater_days")
        recover = dd.get("recover_days")
        dd_sub = (
            "낙폭 진행 중" if dd.get("in_drawdown") else "고점 회복 완료"
        ) + (f" · 고점 이후 {under}거래일" if under else "")
        st.markdown(
            '<div class="qg">'
            + card("하루 손실 위험 99%", fmt(cvar_pair[0] if cvar_pair else None, 2, "%"), "100일 중 하루쯤은 이 값 이하", "dn")
            + card("CVaR 95%", fmt(cvar_pair[1] if cvar_pair else None, 2, "%"), "나쁜 날(하위 5%)의 평균 손실", "dn")
            + card("칼마 비율", fmt(calmar, 2), "연수익 ÷ 최대낙폭 · 높을수록 낙폭 대비 효율 좋음")
            + card("현재 낙폭", fmt(dd.get("now"), 1, "%", True), dd_sub, "dn" if (dd.get("now") or 0) < -0.05 else "")
            + card("최장 고점 회복 대기", f"{dd.get('longest_underwater')}일" if dd.get("longest_underwater") else "-", "고점을 다시 넘기까지 가장 오래 걸린 기간")
            + card("최대 낙폭 회복", f"{recover}일" if recover else ("미회복" if dd.get("mdd") else "-"), "최대 낙폭 저점 이후 회복까지")
            + "</div>",
            unsafe_allow_html=True,
        )
        st.code(one_liner(entry["name"], stats), language=None)

    if loaded:
        frame = pd.concat({entry["name"]: qc.rebased(series) for entry, series, _ in loaded}, axis=1)

        st.markdown("##### 기간 시작일을 100으로 맞춘 주가 비교" if len(loaded) > 1 else "##### 주가 흐름 (시작일 = 100)")
        qv.line(frame, height=260)

        draw = pd.concat({entry["name"]: qc.drawdown_series(series) for entry, series, _ in loaded}, axis=1)

        st.markdown("##### 고점 대비 낙폭(%)")
        qv.line(draw, height=200)

        vols = pd.concat({entry["name"]: qc.rolling_vol(series) for entry, series, _ in loaded}, axis=1)

        st.markdown("##### 20일 변동성(연환산 %)")
        qv.line(vols, height=200)

    if len(loaded) == 2:
        (e1, s1, _), (e2, s2, _) = loaded
        corr = qc.correlation(s1, s2)
        bet = qc.beta(s1, s2)
        rel = None

        if len(s1) > 1 and len(s2) > 1:
            both = pd.concat([qc.rebased(s1), qc.rebased(s2)], axis=1, join="inner").dropna()
            rel = (both.iloc[-1, 0] / both.iloc[-1, 1] - 1) * 100 if len(both) else None

        st.subheader("두 종목 비교")
        st.markdown(
            '<div class="qg">'
            + card("상관계수", fmt(corr, 2), "1에 가까울수록 같이 움직임, 0 근처면 따로 움직임")
            + card(f"베타 ({e1['name']} / {e2['name']})", fmt(bet, 2), f"{e2['name']}가 1% 움직일 때 {e1['name']} 평균 {fmt(bet, 2)}%")
            + card("기간 상대 성과", fmt(rel, 1, "%", True), f"{e1['name']}가 {e2['name']}보다", tone_of(rel))
            + "</div>",
            unsafe_allow_html=True,
        )

    st.divider()

    with st.expander("📋 오후 시황 급등·급락 종목 한꺼번에 보기", expanded=False):
        if not movers:
            st.caption("오후 시황 페이지에서 '지금 시세 조회'를 한 번 누른 뒤 이 페이지로 오면 급등·급락 종목이 여기에 나타나요.")
        else:
            if st.button("급등·급락 종목 지표 계산", key="q_movers_go", use_container_width=True):
                def work(stock):
                    code = qd.code_of(stock["symbol"])
                    series, _, _ = load(code, stock["name"], 252)

                    if len(series) < 30:
                        return None

                    s = qc.summary(series)
                    daily_sd = s["vol"] / (252 ** 0.5) if s["vol"] else None
                    today_pct = stock.get("pct")
                    sigma = (float(today_pct) / daily_sd) if (daily_sd and today_pct is not None) else None

                    return {
                        "종목": stock["name"],
                        "오늘(%)": today_pct,
                        "오늘 등락(σ)": sigma,
                        "1개월(%)": s["r1m"], "변동성(연 %)": s["vol"], "20일 변동성": s["vol20"],
                        "최대낙폭(%)": s["mdd"], "고점대비(%)": s["from_high"], "RSI": s["rsi"], "20일선 이격(%)": s["ma20"],
                    }

                with st.spinner("가격을 불러와 계산하는 중…"):
                    with ThreadPoolExecutor(max_workers=4) as pool:
                        rows = [row for row in pool.map(work, movers[:10]) if row]

                if rows:
                    qv.table(pd.DataFrame(rows).set_index("종목").round(1), use_container_width=True)
                    st.caption("오늘 등락(σ): 오늘 등락률 ÷ 이 종목의 평소 하루 등락폭(1σ). 2σ를 넘으면 평소보다 이례적인 움직임이에요.")
                else:
                    st.warning("가격을 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.")


# ---------------------------------------------------------------
# 🧭 신호·국면
# ---------------------------------------------------------------

def tone_of_score(score):
    return "up" if score > 0 else "dn" if score < 0 else ""


with tab_sig:
    if need_stock():
        for entry, series, source in loaded:
            sig = qx.signals(series)
            reg = qx.regime(series)
            mom = qx.momentum(series) or {}
            trend = qx.trend_strength(series)

            st.subheader(f"{entry['name']} 기술 신호")

            if not sig:
                st.caption("신호를 계산하기엔 가격 데이터가 모자라요.")
            else:
                st.markdown(
                    '<div class="qg">'
                    + card("종합", sig["label"], f"{sig['total']:+d} / ±{sig['max']} · 참고용이며 매수·매도 신호가 아니에요", tone_of_score(sig["total"]))
                    + "".join(card(i["name"], i["value"], i["note"], tone_of_score(i["score"])) for i in sig["items"])
                    + "</div>",
                    unsafe_allow_html=True,
                )

                for text in sig.get("caution") or []:
                    st.caption(f"⚠️ {text}")

            st.markdown(
                '<div class="qg">'
                + card("모멘텀 12-1M", fmt(mom.get("m12_1"), 1, "%", True), "최근 1개월을 뺀 12개월 수익률", tone_of(mom.get("m12_1")))
                + card("모멘텀 6-1M", fmt(mom.get("m6_1"), 1, "%", True), "최근 1개월을 뺀 6개월 수익률", tone_of(mom.get("m6_1")))
                + card("추세 강도", fmt(trend[1] if trend else None, 2), f"60일 기울기 {fmt(trend[0] if trend else None, 1, '%', True)} · 1에 가까울수록 일관된 추세")
                + "</div>",
                unsafe_allow_html=True,
            )

            if reg:
                st.markdown(
                    '<div class="qg">'
                    + card("현재 국면", reg["label"] + (" · 고변동" if reg.get("high_vol") else ""), f"60일선 대비 {fmt(reg.get('gap'), 1, '%', True)} · 기울기 {fmt(reg.get('slope'), 1, '%', True)}")
                    + card("변동성 위치", fmt(reg.get("vol_pct"), 0, "%"), "최근 변동성이 과거 중 몇 % 수준인지(100%에 가까울수록 요란)")
                    + "</div>",
                    unsafe_allow_html=True,
                )
                qv.table(pd.DataFrame(reg["rows"]).set_index("국면").round(1), use_container_width=True)
                st.caption(f"이 종목의 과거 {reg['days']}거래일 기준. '이후 20일 평균'은 그 국면이던 날로부터 20거래일 뒤 수익률의 평균이에요.")

        st.subheader("시장 대비 (팩터)")
        market = st.radio("기준 지수", list(qd.INDEXES), horizontal=True, key="q_index")
        rows, err = qd.index_closes(market)
        index_series = qc.to_series(rows)

        if len(index_series) < 60:
            st.warning(f"{market} 지수를 불러오지 못했어요. {err}")
        else:
            for entry, series, source in loaded:
                f = qx.factor_stats(series, index_series, rf)

                if not f:
                    st.caption(f"{entry['name']}: 겹치는 기간이 짧아 계산하지 못했어요.")
                    continue

                st.markdown(f"**{entry['name']}** vs {market} · {f['days']}거래일")
                st.markdown(
                    '<div class="qg">'
                    + card("베타", fmt(f["beta"], 2), f"{market} 1% 움직일 때 평균 {fmt(f['beta'], 2)}%")
                    + card("알파(연)", fmt(f["alpha"], 1, "%", True), "시장으로 설명되지 않는 초과수익", tone_of(f["alpha"]))
                    + card("R²", fmt(f["r2"], 2), "움직임의 몇 %가 시장으로 설명되는지")
                    + card("상관", fmt(f["corr"], 2), "")
                    + card("상승장 포착률", fmt(f["up_capture"], 0, "%"), "시장이 오른 날 얼마나 따라 올랐나")
                    + card("하락장 포착률", fmt(f["down_capture"], 0, "%"), "시장이 내린 날 얼마나 따라 내렸나(낮을수록 방어적)")
                    + "</div>",
                    unsafe_allow_html=True,
                )

            idx_reg = qx.regime(index_series)

            if idx_reg:
                st.caption(f"{market} 지금 국면: {idx_reg['label']}{' · 고변동' if idx_reg.get('high_vol') else ''} (60일선 대비 {fmt(idx_reg.get('gap'), 1, '%', True)})")


# ---------------------------------------------------------------
# 🧺 비교·포트폴리오
# ---------------------------------------------------------------

with tab_port:
    st.caption("종목을 2~6개 넣으면 서로 얼마나 같이 움직이는지(상관)와 비중을 어떻게 나누면 위험이 줄어드는지 계산해요. 쉼표로 구분해 주세요.")
    raw = st.text_input("종목들", key="q_port_raw", placeholder="예: 삼성전자, SK하이닉스, 현대차, 카카오")
    names = [t.strip() for t in raw.replace("，", ",").split(",") if t.strip()][:6]

    if len(names) < 2:
        st.info("종목을 2개 이상 입력해 주세요.")
    else:
        series_map = {}

        for text in names:
            code, name = qd.find_stock(text)

            if not code:
                st.warning(name)
                continue

            series, _, error = load(code, name, days)

            if len(series) < 30:
                st.warning(f"{name} 가격을 불러오지 못했어요. {error}")
                continue

            series_map[name] = series

        report = qx.portfolio_report(series_map, rf) if len(series_map) >= 2 else None

        if not report:
            st.warning("계산에 쓸 종목이 2개 미만이에요.")
        else:
            st.markdown("##### 상관행렬 (일간 수익률)")
            st.markdown(qx.corr_html(report["corr"]), unsafe_allow_html=True)
            st.markdown(
                '<div class="qg">'
                + card("평균 상관", fmt(report["avg_corr"], 2), "낮을수록 분산 효과가 큼")
                + card("분산 효과", fmt(report["diversification"], 1, "%"), "개별 변동성 가중평균 대비 포트폴리오 변동성이 줄어든 정도")
                + card("겹친 기간", f"{report['days']}거래일", "")
                + "</div>",
                unsafe_allow_html=True,
            )

            table = []

            for p in report["portfolios"]:
                table.append({
                    "방식": p["label"], "누적수익(%)": p["total"], "연수익(%)": p["ret"], "변동성(%)": p["vol"],
                    "샤프": p["sharpe"], "최대낙폭(%)": p["mdd"],
                    **{f"비중 {n}": w for n, w in p["weights"].items()},
                })

            st.markdown("##### 비중 방식별 결과")
            qv.table(pd.DataFrame(table).set_index("방식").round(2), use_container_width=True)
            qv.line(pd.concat({p["label"]: p["equity"] for p in report["portfolios"]}, axis=1), height=240)
            st.caption("최소분산·위험균등 비중은 과거 데이터로 계산한 값이라 미래에도 그대로 좋다는 뜻은 아니에요. 매 기간 리밸런싱 없이 처음 비중을 유지한 것으로 단순 계산했어요.")


# ---------------------------------------------------------------
# 🧪 백테스트
# ---------------------------------------------------------------

STRATEGIES = {
    "ma": "이동평균 교차 (단기선이 장기선 위면 보유)",
    "rsi": "RSI 역추세 (과매도에 사고 과매수에 팔기)",
    "breakout": "돌파 (N일 신고가 매수, M일 신저가 이탈 매도)",
    "boll": "볼린저 회귀 (하단 이탈에 사고 중심선에서 팔기)",
}

with tab_bt:
    if need_stock():
        entry, series, _ = loaded[0]
        kind = st.selectbox("전략", list(STRATEGIES), format_func=lambda k: STRATEGIES[k], key="q_bt_kind")
        fee = st.number_input("왕복 수수료·세금(%)", 0.0, 2.0, 0.1, 0.05, key="q_bt_fee")
        params = {}
        c1, c2 = st.columns(2)

        if kind == "ma":
            params["short"] = c1.number_input("단기선(일)", 2, 100, 20, key="q_bt_s")
            params["long"] = c2.number_input("장기선(일)", 5, 250, 60, key="q_bt_l")
        elif kind == "rsi":
            params["low"] = c1.number_input("이하일 때 매수", 5, 50, 30, key="q_bt_lo")
            params["high"] = c2.number_input("이상일 때 매도", 50, 95, 70, key="q_bt_hi")
        elif kind == "breakout":
            params["enter"] = c1.number_input("신고가 기준(일)", 5, 120, 20, key="q_bt_n")
            params["exit"] = c2.number_input("이탈 기준(일)", 3, 60, 10, key="q_bt_m")
        else:
            params["window"] = c1.number_input("기준 기간(일)", 5, 60, 20, key="q_bt_w")

        result = qx.backtest(series, kind, params, fee)

        if not result:
            st.warning("이 설정으로는 계산할 데이터가 모자라요. 기간을 1년으로 늘리거나 기간 값을 줄여 보세요.")
        else:
            s = result["stats"]
            st.markdown(
                '<div class="qg">'
                + card("전략 누적수익", fmt(s["total"], 1, "%", True), f"연환산 {fmt(s['cagr'], 1, '%', True)}", tone_of(s["total"]))
                + card("매수후보유", fmt(s["bh_total"], 1, "%", True), f"전략이 {fmt(s['excess'], 1, '%p', True)}", tone_of(s["bh_total"]))
                + card("최대 낙폭", fmt(s["mdd"], 1, "%"), "전략 자산곡선 기준", "dn")
                + card("거래 횟수", f"{s['trades']}회", f"승률 {fmt(s['win'], 0, '%')} · 보유 비중 {fmt(s['exposure'], 0, '%')}")
                + card("샤프", fmt(s["sharpe"], 2), "")
                + card("지금 상태", "보유 중" if result["holding"] else "현금", f"다음 거래일: {result['pending']}")
                + "</div>",
                unsafe_allow_html=True,
            )
            qv.line(pd.concat({result["name"]: result["equity"], "매수후보유": result["buyhold"]}, axis=1), height=260)

            if result["trades"]:
                trade_rows = [
                    {"진입": t["in"].date(), "청산": ("보유 중" if t.get("open") else t["out"].date()), "수익(%)": round(t["ret"], 2)}
                    for t in result["trades"][-15:]
                ]
                qv.table(pd.DataFrame(trade_rows).set_index("진입"), use_container_width=True)

        with st.expander("전략 한눈에 비교 (기본 설정)", expanded=False):
            qv.table(pd.DataFrame(qx.compare_strategies(series, fee)).set_index("전략").round(1), use_container_width=True)

        st.caption("신호가 난 다음 거래일 종가에 체결한 것으로 계산했어요(미래를 미리 보지 않도록). 과거 성과는 미래를 보장하지 않으며, 투자 권유가 아닙니다.")


# ---------------------------------------------------------------
# 🎲 시뮬레이션
# ---------------------------------------------------------------

with tab_sim:
    if need_stock():
        entry, series, _ = loaded[0]
        horizon = st.radio("앞으로", [21, 63, 126], index=1, horizontal=True, format_func=lambda d: f"{d}거래일(약 {round(d / 21)}개월)", key="q_mc_h")
        mc = qx.monte_carlo(series, horizon=horizon)

        if not mc:
            st.warning("시뮬레이션에 쓸 데이터가 모자라요.")
        else:
            st.markdown(
                '<div class="qg">'
                + card("상승 확률", fmt(mc["prob_up"], 0, "%"), f"{mc['paths']:,}개 가상 경로 중")
                + card("-10% 이하 확률", fmt(mc["prob_loss10"], 0, "%"), "", "dn")
                + card("중앙값", fmt(mc["median"], 1, "%", True), "절반은 이보다 위, 절반은 아래", tone_of(mc["median"]))
                + card("하위 5%", fmt(mc["p5"], 1, "%", True), "나쁜 경우", "dn")
                + card("상위 5%", fmt(mc["p95"], 1, "%", True), "좋은 경우", "up")
                + "</div>",
                unsafe_allow_html=True,
            )
            st.markdown("##### 가격 부채꼴 (현재가 = 100)")
            qv.line(mc["fan"], height=260)
            edges, counts = mc["hist"]
            hist = pd.DataFrame({"경로 수": counts}, index=[f"{e:+.0f}%" for e in edges])
            st.markdown("##### 마지막 날 수익률 분포")
            qv.bars(hist, height=200)
            st.caption("과거 일간 수익률을 무작위로 다시 뽑아 만든 가상 경로예요. 앞으로의 예측이 아니라 '과거 같은 흔들림이 반복된다면'의 범위입니다.")


# ---------------------------------------------------------------
# 🖥 터미널 (토너먼트 모의 계좌와 연동)
# ---------------------------------------------------------------

with tab_term:
    try:
        import quant_term as qt

        qt.render(load, days, rf)
    except Exception as error:
        st.error(f"터미널을 불러오지 못했어요: {str(error)[:200]}")


with st.expander("지표 설명", expanded=False):
    st.markdown(
        "- **변동성**: 하루 등락폭이 얼마나 들쭉날쭉한지(연 환산). 클수록 위험하지만 기회도 커요.\n"
        "- **최대 낙폭**: 고점에서 저점까지 가장 크게 빠진 폭. 보유했다면 겪었을 최악의 구간이에요.\n"
        "- **샤프/소르티노**: 같은 위험으로 얼마나 벌었는지. 높을수록 효율이 좋아요.\n"
        "- **RSI**: 70 이상 과열, 30 이하 침체로 흔히 봐요. 매수·매도 신호가 아니라 참고용이에요.\n"
        "- **하루 손실 위험**: 과거 데이터상 하위 5% 하루 수익률. 미래를 보장하지 않아요.\n"
        "- 과거 가격으로 계산한 참고 지표이며 투자 권유가 아닙니다."
    )
