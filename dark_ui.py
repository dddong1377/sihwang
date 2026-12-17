"""장전 시황 · 오후 시황 · 주간 정리 공통 다크 화면.

페이지 맨 위에서 dark_ui.apply() 한 번만 부르면 됩니다.
배경은 어둡게, 모든 글씨는 밝게 맞추고 입력칸·표·버튼·알림까지 같은 색 체계로 통일합니다.
(페이지를 옮기면 이 스타일은 같이 사라져서 다른 메뉴에는 영향을 주지 않아요.)
"""

import streamlit as st

BG = "#0F1114"
CARD = "#171A1F"
ALT = "#20242B"
LINE = "#343A44"
TEXT = "#F2F4F7"
SUB = "#C9CED6"
ACCENT = "#03C75A"

CSS = f"""
<style>
:root {{
    --bg: {BG}; --card: {CARD}; --alt: {ALT}; --line: {LINE}; --hair: #262B33;
    --text: {TEXT}; --muted: {SUB}; --green: {ACCENT};
    --up: #FF7B7B; --down: #6EA8FF;
    color-scheme: dark;
}}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{ background: {BG} !important; color: {TEXT} !important; }}
header[data-testid="stHeader"] {{ background: {BG} !important; border-bottom: 1px solid #262B33; }}
[data-testid="stSidebar"], [data-testid="stSidebar"] > div {{ background: #12151A !important; }}
[data-testid="stSidebar"] * {{ color: {TEXT} !important; }}
[data-testid="stToolbar"] *, [data-testid="stHeader"] * {{ color: {TEXT} !important; }}

/* 무엇이든 글씨는 밝게 (아래의 개별 규칙이 예외를 다시 덮어씁니다) */
.stApp *:not(svg):not(path):not(rect):not(circle) {{ color: {TEXT} !important; }}
.stApp [data-baseweb="select"] *, .stApp [data-baseweb="popover"] * {{ color: {TEXT} !important; }}
.stApp label, .stApp label *, .stApp [data-testid="stWidgetLabel"], .stApp [data-testid="stWidgetLabel"] * {{ color: {TEXT} !important; opacity: 1 !important; }}
.stApp summary, .stApp summary *, .stApp details summary p {{ color: {TEXT} !important; opacity: 1 !important; }}
.stApp [data-testid="stToggle"] *, .stApp [data-testid="stCheckbox"] * {{ color: {TEXT} !important; opacity: 1 !important; }}
.stApp [data-testid="stTooltipIcon"] svg, .stApp [data-testid="stTooltipHoverTarget"] svg {{ fill: {SUB} !important; color: {SUB} !important; }}

/* 상승(빨강)·하락(파랑) 색은 위의 일괄 밝은 글씨 규칙보다 우선 */
.stApp .mk-up, .stApp .mk-up * {{ color: #FF6B6B !important; }}
.stApp .mk-down, .stApp .mk-down * {{ color: #6EA8FF !important; }}
.stApp .mk-flat {{ color: {SUB} !important; }}

/* 날짜·팝오버·작은 버튼 */
.stApp [data-testid="stDateInput"] *, .stApp [data-testid="stTimeInput"] * {{ background-color: {ALT} !important; color: {TEXT} !important; -webkit-text-fill-color: {TEXT} !important; border-color: {LINE} !important; }}
.stApp [data-testid="stDateInput"] [data-testid="stWidgetLabel"], .stApp [data-testid="stDateInput"] [data-testid="stWidgetLabel"] * {{ background-color: transparent !important; }}
.stApp [data-testid="stPopover"] button, .stApp [data-testid="stPopoverButton"], .stApp [data-testid="stPopover"] > div > button {{
    background: {ALT} !important; border: 1px solid {LINE} !important; }}
.stApp [data-testid="stPopover"] button svg, .stApp [data-testid="stPopoverButton"] svg {{ fill: {TEXT} !important; color: {TEXT} !important; }}
.stApp [data-baseweb="calendar"], .stApp [data-baseweb="calendar"] * {{ background-color: {ALT} !important; color: {TEXT} !important; }}
.stApp [data-baseweb="input"], .stApp [data-baseweb="textarea"], .stApp [data-baseweb="base-input"],
.stApp [data-testid="stTextInput"] > div > div, .stApp [data-testid="stTextArea"] > div > div {{ border-color: {LINE} !important; background: {ALT} !important; }}

/* 글씨는 전부 밝게 */
h1, h2, h3, h4, h5, h6, p, li, span, label, small, strong, b, em, td, th, summary,
.stMarkdown, .stMarkdown *, [data-testid="stMarkdownContainer"] *,
[data-testid="stWidgetLabel"] *, [data-testid="stCheckbox"] *, [data-testid="stRadio"] *,
[data-testid="stExpander"] summary *, [data-testid="stMetric"] *, [data-testid="stTabs"] button * {{
    color: {TEXT} !important;
}}
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] *,
.stApp [data-testid="stMetricLabel"] *, .stApp .stCaption {{ color: {SUB} !important; opacity: 1 !important; }}
.stApp a, .stApp a * {{ color: #7DB8FF !important; }}
code, pre {{ background: {ALT} !important; color: {TEXT} !important; }}

/* 카드·접이식·구분선 */
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stExpander"], [data-testid="stPopoverBody"],
[data-testid="stMetric"] {{
    background: {CARD} !important; border-color: {LINE} !important;
}}
[data-testid="stExpander"] details, [data-testid="stExpander"] summary {{ background: transparent !important; }}
hr {{ border-color: #262B33 !important; }}

/* 입력칸 */
[data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea, [data-testid="stNumberInput"] input,
[data-testid="stSelectbox"] div[data-baseweb="select"] > div, [data-baseweb="input"], [data-baseweb="textarea"] {{
    background: {ALT} !important; color: {TEXT} !important; border-color: {LINE} !important;
    -webkit-text-fill-color: {TEXT} !important;
}}
[data-testid="stTextInput"] input::placeholder, [data-testid="stTextArea"] textarea::placeholder {{
    color: #9AA3AF !important; -webkit-text-fill-color: #9AA3AF !important; opacity: 1 !important;
}}
[data-testid="stTextInput"] input:disabled, [data-testid="stTextArea"] textarea:disabled {{
    color: #AEB5BF !important; -webkit-text-fill-color: #AEB5BF !important;
}}
[data-baseweb="popover"] *, [data-baseweb="menu"], [data-baseweb="select"] ul {{ background: {ALT} !important; color: {TEXT} !important; }}
[data-baseweb="select"] svg, [data-testid="stSelectbox"] svg {{ fill: {TEXT} !important; }}

/* 체크박스·라디오·토글 */
[data-baseweb="checkbox"] > span:first-child {{ border-color: #8A94A3 !important; background: {ALT} !important; }}
[data-baseweb="checkbox"] input:checked + div, [data-baseweb="checkbox"] [aria-checked="true"] > span:first-child {{ background: {ACCENT} !important; border-color: {ACCENT} !important; }}

/* 버튼 */
.stButton > button, .stDownloadButton > button, [data-testid="stBaseButton-secondary"] {{
    background: {ALT} !important; color: {TEXT} !important; border: 1px solid {LINE} !important;
}}
.stButton > button:hover, [data-testid="stBaseButton-secondary"]:hover {{ border-color: {ACCENT} !important; color: #FFFFFF !important; }}
.stButton > button *, [data-testid="stBaseButton-secondary"] * {{ color: {TEXT} !important; }}
[data-testid="stBaseButton-primary"], .stButton > button[kind="primary"] {{
    background: {ACCENT} !important; border-color: {ACCENT} !important; color: #06210F !important;
}}
.stApp [data-testid="stBaseButton-primary"], .stApp [data-testid="stBaseButton-primary"] *, .stApp .stButton > button[kind="primary"] * {{ color: #06210F !important; font-weight: 700 !important; }}
button:disabled, button[disabled] {{ opacity: .55 !important; }}

/* 탭 */
[data-baseweb="tab-list"] {{ border-bottom: 1px solid {LINE}; }}
[data-baseweb="tab"] {{ background: transparent !important; }}
[aria-selected="true"][data-baseweb="tab"] * {{ color: #FFFFFF !important; font-weight: 700 !important; }}

/* 알림 */
[data-testid="stAlert"] {{ background: #1C2128 !important; border: 1px solid {LINE} !important; }}
[data-testid="stAlert"] * {{ color: {TEXT} !important; }}
[data-testid="stProgress"] > div > div {{ background: {ALT} !important; }}

/* 알림 (1.68 구조) */
[data-testid="stAlertContainer"] {{ background: #1C2128 !important; border: 1px solid {LINE} !important; border-radius: 10px; }}
[data-testid="stAlertContainer"] *, [data-testid="stAlertContainer"] p {{ color: {TEXT} !important; }}
[data-testid="stAlertContainer"] svg {{ fill: {TEXT} !important; }}

/* 선택 상자 (react-aria 구조) */
.react-aria-ComboBox, .react-aria-ComboBox [role="group"], .react-aria-ComboBox input,
[data-testid="stSelectbox"] [role="group"], [data-testid="stSelectbox"] input, [data-testid="stMultiSelect"] [role="group"] {{
    background: {ALT} !important; color: {TEXT} !important; border-color: {LINE} !important;
    -webkit-text-fill-color: {TEXT} !important;
}}
.react-aria-ComboBox button, .react-aria-ComboBox svg {{ color: {TEXT} !important; fill: {TEXT} !important; background: transparent !important; }}
[role="listbox"], [role="listbox"] [role="option"], .react-aria-ListBox, .react-aria-Popover {{
    background: {ALT} !important; color: {TEXT} !important;
}}
[role="option"]:hover, [role="option"][data-focused="true"] {{ background: #2C323B !important; }}

/* 표(마크다운 표·표 위젯·데이터프레임) */
table {{ border-color: {LINE} !important; }}
th {{ background: {ALT} !important; }}
td, th {{ border-color: {LINE} !important; }}
[data-testid="stDataFrame"], [data-testid="stTable"] {{ filter: invert(1) hue-rotate(180deg); }}
[data-testid="stTable"] * {{ filter: none; }}

/* 지표 */
[data-testid="stMetricValue"] * {{ color: #FFFFFF !important; }}

/* 시황글 미리보기·이미지는 원래 색 그대로 두기 */
[data-testid="stImage"], [data-testid="stIFrame"], iframe {{ filter: none !important; }}
</style>
"""


def apply():
    st.markdown(CSS, unsafe_allow_html=True)
