"""휴대폰 전용 껍데기: 앱 홈 카드 화면 + 아래쪽 이동 바.

- app.py 가 휴대폰일 때만 이 모듈을 씁니다. PC 화면은 예전 그대로입니다.
- 왼쪽 메뉴는 숨기고, 접속하면 홈(카드 화면)이 먼저 나옵니다. 각 시황 화면 아래에는 '홈·장전·오후·주간·지면' 바가 붙습니다.
- 페이지 파일(premarket.py 등)은 고치지 않습니다.
"""

import streamlit as st

# (파일, 이름, 아이콘, 한 줄 설명, 묶음)
CARDS = [
    ("premarket.py", "장전 시황", "🌅", "장 시작 전 지수·이슈 정리, 시황글·카드 이미지", "시황"),
    ("afternoon.py", "오후 시황", "📈", "장 마감 후 정리, 종목 수정, 시황글 저장", "시황"),
    ("weekly.py", "주간 정리", "🗓️", "한 주 성적표와 주간 흐름", "시황"),
    ("paper.py", "오늘의 지면", "📰", "저장한 시황글을 신문 지면과 이미지로", "시황"),
    ("arena.py", "주식 대결", "🥊", "매일 대결·랭킹·상점·로또·포커", "도구"),
    ("quant.py", "퀀트 분석", "📐", "퀀트 신호와 계산 도구", "도구"),
    ("afternoon_pub.py", "오후 시황 (공개 데이터)", "🧪", "공개 데이터로 만드는 오후 시황 테스트", "테스트"),
    ("report_digest.py", "리포트 압축", "📑", "리포트 요약 (지금은 사용하지 않음)", "테스트"),
]

BAR = [("mobile_home.py", "홈", "🏠"), ("premarket.py", "장전", "🌅"), ("afternoon.py", "오후", "📈"), ("weekly.py", "주간", "🗓️"), ("paper.py", "지면", "📰")]

CSS = """
.st-key-mbar{position:fixed;left:0;right:0;bottom:0;z-index:990;display:flex;flex-direction:row;gap:0;
background:Canvas;border-top:1px solid rgba(128,128,128,.35);padding:4px 6px calc(4px + env(safe-area-inset-bottom))}
.st-key-mbar>div{flex:1 1 0;min-width:0}
.st-key-mbar [data-testid="stPageLink-NavLink"]{flex-direction:column;justify-content:center;gap:2px;min-height:52px;padding:4px 0;border-radius:12px;text-align:center}
.st-key-mbar [data-testid="stPageLink-NavLink"] p{font-size:.72rem !important;font-weight:700;line-height:1.1;margin:0}
.st-key-mbar [data-testid="stPageLink-NavLink"] span[data-testid="stIconMaterial"],.st-key-mbar [data-testid="stPageLink-NavLink"] span:first-child{font-size:1.25rem}
.st-key-mhome_fab{position:fixed;left:12px;bottom:88px;z-index:990}
.st-key-mhome_fab [data-testid="stPageLink-NavLink"]{background:Canvas;border:1px solid rgba(128,128,128,.4);border-radius:999px;padding:6px 14px;min-height:44px;box-shadow:0 2px 8px rgba(0,0,0,.18)}
"""


def navigate(main_pages, test_pages):
    """휴대폰용 내비게이션. 홈을 첫 화면으로 두고 왼쪽 메뉴는 숨깁니다. 옛 Streamlit 이라 position 을 못 쓰면 예전 메뉴로 돌아갑니다."""
    try:
        home = st.Page("mobile_home.py", title="홈", icon="🏠", url_path="home", default=True)
        nav = st.navigation([home] + list(main_pages) + list(test_pages), position="hidden")
    except Exception:
        return st.navigation({"": main_pages, "테스트 진행 중": test_pages})

    render_bar(nav)
    return nav


def render_bar(nav):
    title = getattr(nav, "title", "") or ""
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)

    if title == "홈":
        return

    if "대결" in title:   # 주식 대결은 자체 아래 탭바가 있어 작은 홈 버튼만
        with st.container(key="mhome_fab"):
            st.page_link("mobile_home.py", label="홈", icon="🏠")
        return

    with st.container(key="mbar"):
        for file, label, icon in BAR:
            st.page_link(file, label=label, icon=icon, use_container_width=True)
