"""접속 기기에 따라 '모바일 사이트'와 '데스크탑 사이트'를 나눕니다.

- 접속 정보(User-Agent)로 판단합니다. 휴대폰 브라우저의 '데스크톱 사이트(PC 버전) 보기'를 켜면
  기기가 PC로 접속한 것처럼 알려 주므로 PC 화면이 나오고, 끄면 모바일 화면이 나옵니다.
- 이미지(카드·지면)를 그리는 방식은 어느 쪽이든 같습니다. 달라지는 것은 화면 배치와 저장 방법뿐입니다.
"""

import re

import streamlit as st

_MOBILE_UA = re.compile(r"iPhone|iPod|Mobi", re.I)   # 아이패드·안드로이드 태블릿은 데스크탑 취급


def user_agent():
    try:
        return str(st.context.headers.get("User-Agent", "") or "")
    except Exception:
        return ""


def is_mobile():
    """접속 정보로 판단하되, 주소에 ?mobile=1 (또는 0)을 붙이면 그 값을 따릅니다. 한 번 정하면 그 접속 동안 유지됩니다."""
    try:
        flag = str(st.query_params.get("mobile", "") or "").lower()

        if flag in ("1", "true"):
            st.session_state["_force_mobile"] = True
        elif flag in ("0", "false"):
            st.session_state["_force_mobile"] = False

        forced = st.session_state.get("_force_mobile")

        if forced is not None:
            return bool(forced)
    except Exception:
        pass

    return bool(_MOBILE_UA.search(user_agent()))


def sidebar_state():
    """휴대폰에서는 왼쪽 메뉴를 접어 두고 본문부터 보여 줍니다."""

    return "collapsed" if is_mobile() else "auto"


# 모바일 사이트에서만 적용
MOBILE_SITE_CSS = """
[data-testid="stMainBlockContainer"], .block-container { padding: 1rem .8rem 5rem !important; }
h1 { font-size: 1.55rem !important; line-height: 1.25 !important; }
h2 { font-size: 1.3rem !important; }
h3 { font-size: 1.12rem !important; }
[data-testid="stSidebarNavLink"] span, [data-testid="stSidebarNavLink"] p { font-size: 1.15rem !important; }
.stButton > button, .stDownloadButton > button { width: 100%; }
button[data-baseweb="tab"] { min-height: 44px; padding: .55rem .8rem; }
[data-testid="stMarkdownContainer"] table { display: block; overflow-x: auto; white-space: nowrap; -webkit-overflow-scrolling: touch; }
[data-testid="stHorizontalBlock"] { gap: .5rem !important; }
iframe { max-width: 100%; }
"""

# 터치 화면이면 모바일·데스크탑 사이트 모두 적용 (손가락으로 누르기 편하게)
TOUCH_CSS = """
@media (pointer: coarse) {
  .stButton > button, .stDownloadButton > button, [data-testid^="stBaseButton"] { min-height: 48px; font-size: 16px !important; }
  textarea, input, [data-baseweb="select"] * { font-size: 16px !important; }
}
"""


def inject_css():
    css = TOUCH_CSS
    if is_mobile():
        css += MOBILE_SITE_CSS
        try:
            import site_mobile

            css += site_mobile.CSS
        except Exception:
            pass

    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
