"""장전 · 오후 · 주간 시황 페이지 맨 아래에 붙는 '퀀트 신호' 패널 (app.py 가 페이지 실행 뒤에 부릅니다).

페이지 파일은 건드리지 않고, 스위치를 켠 사람에게만 계산해서 보여 줍니다. 종목은
- 오후 시황: 방금 조회한 급등·급락 종목(오후 시황에서 '지금 시세 조회'를 눌렀을 때)
- 공통: 내 모의 계좌 보유 종목 + 퀀트 터미널에 입력해 둔 관심 종목
"""

import datetime
from zoneinfo import ZoneInfo

import streamlit as st

KST = ZoneInfo("Asia/Seoul")
PATHS = {"premarket": "장전", "afternoon": "오후", "afternoon_pub": "오후", "weekly": "주간"}
TITLES = {"장전 시황": "장전", "오후 시황": "오후", "오후 시황(공개 데이터 테스트)": "오후", "주간 정리": "주간"}


def render(url_path="", title=""):
    kind = PATHS.get(url_path) or TITLES.get(title)

    if not kind:
        return

    import quant_data as qd
    import quant_term as qt

    st.divider()

    if not st.toggle("📡 퀀트 신호 보기", key=f"qf_on_{kind}", help="이 페이지의 종목들을 기술 신호·평소 하루 등락폭으로 한눈에 봅니다. 켤 때만 계산해요."):
        return

    qt.md(qt.CSS)
    stocks = []

    def add(code, name):
        if code and code not in [c for c, _ in stocks]:
            stocks.append((code, name))

    if kind == "오후":
        snapshot = st.session_state.get("snapshot") or {}

        for k in ("gainers", "losers"):
            for s in (snapshot.get(k) or [])[:6]:
                if isinstance(s, dict) and s.get("symbol") and s.get("name"):
                    add(qd.code_of(s["symbol"]), s["name"])

    try:
        import arena_invest as inv
        import arena_store as store

        nick = st.session_state.get("arena_nick")

        if nick:
            data = store.load()
            today = datetime.datetime.now(KST).date()
            held = inv.replay(inv.trades_of(data, store.nick_key(nick), inv.month_text(today.year, today.month)))[0]

            for code, pos in held.items():
                add(code, pos["name"])
    except Exception:
        pass

    for text in [t.strip() for t in str(st.session_state.get("qt_watch", "")).replace("，", ",").split(",") if t.strip()][:8]:
        code, name = qd.find_stock(text)
        add(code, name)

    stocks = stocks[:14]

    if not stocks:
        st.caption(
            "보여 줄 종목이 없어요. "
            + ("먼저 위에서 '지금 시세 조회'를 눌러 급등·급락 종목을 불러오거나, " if kind == "오후" else "")
            + "퀀트 분석 › 🖥 터미널에 관심 종목을 입력해 두거나 토너먼트 계좌에서 종목을 사면 여기에 나타나요."
        )
        return

    mets = qt.load_many(qt.default_load, stocks, 252)

    if not mets:
        st.warning("가격을 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.")
        return

    mets.sort(key=lambda m: -m["score"])
    qt.md(qt.grid_html(mets))
    st.caption("타일 숫자 = 기술 신호 점수(RSI·MACD·볼린저·이평 배열·스토캐스틱, 기본 기준). 빨강=강세, 파랑=약세. ±% = 평소 하루 등락폭(1σ). 참고용이며 투자 권유가 아니에요. 기준 조절·주문은 퀀트 터미널에서 할 수 있어요.")

    try:
        st.page_link("quant.py", label="🖥 퀀트 터미널에서 자세히 보기")
    except Exception:
        pass
