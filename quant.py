import hmac
import os
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import streamlit as st

import quant_calc as qc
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
    rf = st.number_input("무위험수익률(연 %) · 샤프/소르티노 계산에 사용", 0.0, 20.0, 0.0, 0.25, key="q_rf")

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

if not loaded and not (first or second):
    st.info("종목 이름이나 6자리 코드를 입력하면 수익률·변동성·낙폭·샤프 등을 계산해 보여줘요.")

for entry, series, source in loaded:
    stats = qc.summary(series, rf)

    st.subheader(f"{entry['name']} ({entry['code']})")
    st.caption(f"{series.index[0].date()} ~ {series.index[-1].date()} · {len(series)}거래일 · 출처 {source} · 종가 {stats['last']:,.0f}원")
    st.markdown(cards_html(stats), unsafe_allow_html=True)
    st.code(one_liner(entry["name"], stats), language=None)

if loaded:
    frame = pd.concat({entry["name"]: qc.rebased(series) for entry, series, _ in loaded}, axis=1)

    st.markdown("##### 기간 시작일을 100으로 맞춘 주가 비교" if len(loaded) > 1 else "##### 주가 흐름 (시작일 = 100)")
    st.line_chart(frame, height=260)

    draw = pd.concat({entry["name"]: qc.drawdown_series(series) for entry, series, _ in loaded}, axis=1)

    st.markdown("##### 고점 대비 낙폭(%)")
    st.line_chart(draw, height=200)

    vols = pd.concat({entry["name"]: qc.rolling_vol(series) for entry, series, _ in loaded}, axis=1)

    st.markdown("##### 20일 변동성(연환산 %)")
    st.line_chart(vols, height=200)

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
        CARD_CSS + '<div class="qg">'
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

                return {
                    "종목": stock["name"],
                    "1개월(%)": s["r1m"], "변동성(연 %)": s["vol"], "20일 변동성": s["vol20"],
                    "최대낙폭(%)": s["mdd"], "고점대비(%)": s["from_high"], "RSI": s["rsi"], "20일선 이격(%)": s["ma20"],
                }

            with st.spinner("가격을 불러와 계산하는 중…"):
                with ThreadPoolExecutor(max_workers=4) as pool:
                    rows = [row for row in pool.map(work, movers[:10]) if row]

            if rows:
                st.dataframe(pd.DataFrame(rows).set_index("종목").round(1), use_container_width=True)
            else:
                st.warning("가격을 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.")

with st.expander("지표 설명", expanded=False):
    st.markdown(
        "- **변동성**: 하루 등락폭이 얼마나 들쭉날쭉한지(연 환산). 클수록 위험하지만 기회도 커요.\n"
        "- **최대 낙폭**: 고점에서 저점까지 가장 크게 빠진 폭. 보유했다면 겪었을 최악의 구간이에요.\n"
        "- **샤프/소르티노**: 같은 위험으로 얼마나 벌었는지. 높을수록 효율이 좋아요.\n"
        "- **RSI**: 70 이상 과열, 30 이하 침체로 흔히 봐요. 매수·매도 신호가 아니라 참고용이에요.\n"
        "- **하루 손실 위험**: 과거 데이터상 하위 5% 하루 수익률. 미래를 보장하지 않아요.\n"
        "- 과거 가격으로 계산한 참고 지표이며 투자 권유가 아닙니다."
    )
