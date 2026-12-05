"""시황 화면(장전·오후·주간·지면)의 휴대폰 전용 보정.

- device.inject_css() 가 모바일일 때만 CSS 를 붙입니다. PC 화면은 바뀌지 않습니다.
- 원칙: 한 줄에 하나(입력칸·버튼은 가로 전체), 누르는 곳은 높이 48px 이상, 표는 옆으로 밀어서 보기,
  종목 수정 줄은 '종목명 / 현재가·등락률 / 이유 / 테마' 카드 하나로.
"""

STOCK_ROW = "stk_row"   # 종목 수정 한 줄을 감싸는 컨테이너 키 접두어 (머리글 줄은 stk_head_)

_OUT_H = '[data-testid="stHorizontalBlock"]:not([data-testid="stColumn"] [data-testid="stHorizontalBlock"])'

CSS = f"""
/* 바탕·글자 */
html body .stApp [data-testid="stMainBlockContainer"]{{padding:.6rem .75rem 5rem!important}}
html body .stApp h1{{font-size:1.4rem!important;line-height:1.3!important;margin-bottom:.2rem}}
html body .stApp h2{{font-size:1.2rem!important}}
html body .stApp h3{{font-size:1.08rem!important;margin-top:.4rem}}
html body .stApp [data-testid="stMarkdownContainer"] p{{font-size:15px;line-height:1.65}}
html body .stApp [data-testid="stMarkdownContainer"] li{{font-size:15px;line-height:1.65}}
html body .stApp [data-testid="stVerticalBlock"]{{gap:.65rem}}

/* 가로로 나뉜 칸은 세로로 쌓기: 입력칸·버튼이 화면 가로 전체 */
html body .stApp [data-testid="stHorizontalBlock"]{{flex-wrap:wrap!important;gap:.5rem!important}}
html body .stApp [data-testid="stHorizontalBlock"]>[data-testid="stColumn"]{{flex:1 1 100%!important;min-width:100%!important;width:100%!important}}
html body .stApp [data-testid="stHorizontalBlock"] .stButton>button,
html body .stApp [data-testid="stHorizontalBlock"] .stDownloadButton>button{{width:100%}}

/* 누르는 곳은 크게 */
html body .stApp [data-testid^="stBaseButton"]{{min-height:48px;font-size:15px!important;border-radius:12px}}
html body .stApp input,html body .stApp textarea,html body .stApp [data-baseweb="select"]>div{{font-size:16px!important}}
html body .stApp [data-testid="stCheckbox"] label{{min-height:40px;align-items:center}}
html body .stApp [data-testid="stCheckbox"] p{{font-size:14.5px!important;line-height:1.45}}

/* 탭: 한 줄로 밀어서 이동 */
html body .stApp [data-baseweb="tab-list"]{{overflow-x:auto;flex-wrap:nowrap!important;gap:4px!important;-webkit-overflow-scrolling:touch;scrollbar-width:none}}
html body .stApp button[data-baseweb="tab"]{{flex:0 0 auto;min-height:46px;padding:.5rem .85rem;white-space:nowrap}}

/* 표: 옆으로 밀어서 보기 */
html body .stApp [data-testid="stMarkdownContainer"] table{{display:block;max-width:100%;overflow-x:auto;white-space:nowrap;-webkit-overflow-scrolling:touch;font-size:13.5px}}
html body .stApp [data-testid="stMarkdownContainer"] td,html body .stApp [data-testid="stMarkdownContainer"] th{{padding:6px 8px!important}}

/* 접는 상자·설명 글 */
html body .stApp [data-testid="stExpander"] summary{{min-height:48px;padding:.5rem .75rem}}
html body .stApp [data-testid="stExpander"] summary p{{font-size:14.5px;line-height:1.45}}
html body .stApp [data-testid="stCaptionContainer"]{{font-size:12.5px!important;line-height:1.55}}
html body .stApp [data-testid="stMetric"]{{padding:.2rem 0}}
html body .stApp [data-testid="stMetricValue"]{{font-size:1.35rem}}

/* 종목 수정 줄: 카드 하나 (종목명 / 현재가·등락률 / 이유 / 테마) */
html body .stApp [class*="st-key-{STOCK_ROW}_"]{{border:1px solid rgba(128,128,128,.28);border-radius:14px;padding:.6rem .7rem .7rem}}
html body .stApp [class*="st-key-{STOCK_ROW}_"] {_OUT_H}{{display:grid!important;grid-template-columns:1fr 1fr;gap:.45rem!important}}
html body .stApp [class*="st-key-{STOCK_ROW}_"] {_OUT_H}>[data-testid="stColumn"]{{min-width:0!important;width:auto!important;grid-column:1/-1}}
html body .stApp [class*="st-key-{STOCK_ROW}_"] {_OUT_H}>[data-testid="stColumn"]:nth-child(2),
html body .stApp [class*="st-key-{STOCK_ROW}_"] {_OUT_H}>[data-testid="stColumn"]:nth-child(3){{grid-column:auto}}
html body .stApp [class*="st-key-{STOCK_ROW}_"] {_OUT_H}>[data-testid="stColumn"]:first-child [data-testid="stMarkdownContainer"] p{{font-size:16px;font-weight:800;margin:0}}
html body .stApp [class*="st-key-{STOCK_ROW}_"] [data-testid="stColumn"] [data-testid="stHorizontalBlock"]{{flex-wrap:nowrap!important}}
html body .stApp [class*="st-key-{STOCK_ROW}_"] [data-testid="stColumn"] [data-testid="stColumn"]{{min-width:0!important;flex:1 1 0!important;width:auto!important;grid-column:auto}}
html body .stApp [class*="st-key-{STOCK_ROW}_"] [data-testid="stColumn"] [data-testid="stColumn"]:last-child{{flex:0 0 52px!important}}
html body .stApp [class*="st-key-stk_head_"]{{display:none}}
"""

# 복사 버튼 iframe(components.html) 안쪽 스타일: 폭이 좁으면 버튼을 세로로 크게
COPY_CSS = """
<style>
button{font:600 15px sans-serif;padding:0 14px;min-height:44px;border-radius:10px;margin:0 6px 8px 0}
#status{font:14px sans-serif}
@media (max-width:640px){
 button{display:block;width:100%;margin:0 0 8px}
}
</style>
"""


def copy_page(page):
    return COPY_CSS + page


def copy_height():
    """복사 버튼 칸 높이: 휴대폰은 버튼 3개를 세로로 쌓으므로 더 높게."""

    try:
        import device
        return 190 if device.is_mobile() else 45
    except Exception:
        return 45
