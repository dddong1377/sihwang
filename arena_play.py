"""🎮 연습실 탭: 과거 구간 매매 연습 · 포커 · 스캘핑 터미널.

모두 가상 수치예요. 계좌 잔고·랭킹과 연결되지 않고 화면을 벗어나면 초기화됩니다."""

import datetime
import random
import time
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

import arena_hist as hist
import arena_ui as ui

_POKER = components.declare_component("arena_poker", path=str(Path(__file__).parent / "arena_poker"))
_REPLAY = components.declare_component("arena_replay_chart", path=str(Path(__file__).parent / "arena_replay_chart"))

SYMBOLS = {
    "비트코인": "BTC-USD", "이더리움": "ETH-USD", "솔라나": "SOL-USD",
    "나스닥 100": "^NDX", "S&P 500": "^GSPC", "엔비디아": "NVDA", "테슬라": "TSLA", "삼성전자": "005930.KS",
}
BARS = 420        # 한 구간 길이(1분봉 7시간)
WARM = 60         # 이동평균용으로 미리 보여 주는 봉 수


def _md(html):
    st.markdown(html, unsafe_allow_html=True)


@st.cache_data(ttl=900, show_spinner=False)
def _history(sym):
    rows = hist.fetch(sym, 7)
    return [list(r) for r in rows]


def _pick_window(rows, seed):
    """연속된 봉(휴장으로 끊긴 곳은 건너뛰기) BARS개를 무작위로 골라요."""
    if len(rows) < BARS:
        return None

    rng = random.Random(seed)
    ok = []

    for s in range(0, len(rows) - BARS, 30):
        seg = rows[s:s + BARS]

        if seg[-1][0] - seg[0][0] <= BARS * 60_000 * 1.6:   # 중간에 긴 공백이 없는 구간만
            ok.append(s)

    if not ok:
        return None

    s = rng.choice(ok)
    return rows[s:s + BARS]


def render_replay():
    _md(ui.frag(ui.section("과거 구간 매매 연습", "🎓")))
    st.caption("실제 과거 1분봉이 한 봉씩 공개돼요. 10,000 USDT 가상 자금으로 롱·숏을 연습해 보세요. 어느 종목·날짜인지는 끝나면 알려드려요.")

    ss = st.session_state
    c1, c2, c3 = st.columns([3, 2, 2], vertical_alignment="bottom")
    name = c1.selectbox("종목", list(SYMBOLS), key="rp_sym")
    hidden = c2.toggle("종목 숨기기 (블라인드)", value=False, key="rp_blind")

    if c3.button("🔀 새 구간", use_container_width=True, key="rp_new"):
        ss["rp_seed"] = random.randrange(1 << 30)

    seed = ss.setdefault("rp_seed", random.randrange(1 << 30))

    try:
        with st.spinner("과거 시세를 불러오는 중…"):
            rows = _history(SYMBOLS[name])
    except Exception as error:
        st.warning(f"시세를 불러오지 못했어요: {str(error)[:120]}")
        return

    seg = _pick_window(rows, seed)

    if not seg:
        st.info("이 종목은 연습에 쓸 만큼 이어진 1분봉이 아직 없어요. 다른 종목을 골라 주세요. (장이 열리는 시간에만 봉이 생기는 종목은 부족할 수 있어요)")
        return

    t0 = datetime.datetime.fromtimestamp(seg[0][0] / 1000, datetime.timezone(datetime.timedelta(hours=9))).strftime("%m/%d %H:%M")
    result = _REPLAY(candles=seg, name="???" if hidden else f"{name} · 1분봉", start=WARM, cash=10000, unit="USDT", key=f"rp_{seed}_{name}_{int(hidden)}", default=None)

    if result:
        sign = "+" if result["ret"] >= 0 else ""
        st.success(f"끝! {name} · 구간 시작 {t0} · 수익률 {sign}{result['ret']:.2f}% · 거래 {result['trades']}회")


def render_poker():
    st.caption("가상 칩 텍사스 홀덤 · 컴퓨터 4명과 대결해요. 칩은 계좌 잔고와 무관하고 화면을 떠나면 초기화돼요.")
    _POKER(key="poker", default=None)


def render_terminal(data, nick):
    try:
        import arena_terminal_ui as tui

        tui.render(data, nick)
    except Exception as error:
        st.warning(f"터미널을 불러오지 못했어요: {str(error)[:150]}")


def render(data, nick):
    view = st.radio("연습실", ["🎓 매매 연습", "🃏 포커", "📟 터미널"], horizontal=True, key="play_view", label_visibility="collapsed")

    if view.startswith("🎓"):
        render_replay()
    elif view.startswith("🃏"):
        render_poker()
    else:
        render_terminal(data, nick)
