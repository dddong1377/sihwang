"""시황 화면(장전·오후·주간·지면)의 휴대폰 전용 보정.

- device.inject_css() 가 모바일일 때만 이 CSS 를 붙입니다. PC 화면은 바뀌지 않습니다.
- 시황 페이지 파일(afternoon.py 등)은 고치지 않고, 화면에 나온 모양(5칸짜리 종목 줄 등)만 보고 CSS 로 맞춥니다.
- 원칙: 한 줄에 하나(입력칸·버튼은 가로 전체), 누르는 곳은 높이 48px 이상, 표는 옆으로 밀어서 보기,
  종목 수정 줄은 '종목명 / 현재가·등락률 / 이유 / 테마' 카드 하나로.
"""

_H = '[data-testid="stHorizontalBlock"]'
_C = '[data-testid="stColumn"]'
_ROW5 = f'{_H}:has(>{_C}:nth-child(5):last-child)'          # 종목 수정 줄(칸 5개)
_NEST = f':not({_C} {_H})'                                      # 바깥 줄만 (칸 안의 작은 줄 제외)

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
html body .stApp {_H}{{flex-wrap:wrap!important;gap:.5rem!important}}
html body .stApp {_H}>{_C}{{flex:1 1 100%!important;min-width:100%!important;width:100%!important}}
html body .stApp {_H} .stButton>button,
html body .stApp {_H} .stDownloadButton>button{{width:100%}}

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

/* 복사 버튼 칸(iframe): 버튼 3개가 줄바꿈되어도 잘리지 않게 높이를 늘림 */
html body .stApp iframe[height="45"]{{height:128px!important}}

/* 종목 수정 줄(칸 5개): 카드 하나 = 종목명 / 현재가 | 등락률 / 이유 / 테마 */
html body .stApp {_ROW5}{_NEST}:has(input){{display:grid!important;grid-template-columns:1fr 1fr;gap:.45rem!important;
border:1px solid rgba(128,128,128,.28);border-radius:14px;padding:.6rem .7rem .7rem}}
html body .stApp {_ROW5}{_NEST}:has(input)>{_C}{{min-width:0!important;width:auto!important;grid-column:1/-1}}
html body .stApp {_ROW5}{_NEST}:has(input)>{_C}:nth-child(2),
html body .stApp {_ROW5}{_NEST}:has(input)>{_C}:nth-child(3){{grid-column:auto}}
html body .stApp {_ROW5}{_NEST}:has(input)>{_C}:first-child [data-testid="stMarkdownContainer"] p{{font-size:16px;font-weight:800;margin:0}}
html body .stApp {_ROW5}{_NEST}:has(input) {_C} {_H}{{flex-wrap:nowrap!important}}
html body .stApp {_ROW5}{_NEST}:has(input) {_C} {_C}{{min-width:0!important;flex:1 1 0!important;width:auto!important}}
html body .stApp {_ROW5}{_NEST}:has(input) {_C} {_C}:last-child{{flex:0 0 52px!important}}
/* 그 위의 머리글 줄(종목·현재가·등락률…)은 숨김 */
html body .stApp {_ROW5}{_NEST}:has([data-testid="stCaptionContainer"]):not(:has(input)){{display:none!important}}
"""

# 토너먼트 화면(st-key-arena_ 컨테이너가 있는 페이지)은 arena_mobile.py 가 따로 맡으므로 여기 규칙은 적용하지 않습니다.
_SCOPE = 'html body .stApp:not(:has([class*="st-key-arena_"]))'
CSS = CSS.replace("html body .stApp ", _SCOPE + " ")
