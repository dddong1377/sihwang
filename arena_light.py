"""토너먼트(대결 앱) 밝은 화면 (토스 느낌).

기존 화면은 어두운 색을 직접 박아 넣은 CSS·HTML 이라, 색만 규칙에 따라 밝게 바꿔서 화면 전체를 한 번에 밝게 만듭니다.
 - 어두운 배경 → 흰색/연회색 카드, 밝은 글씨 → 진한 글씨, 주황 포인트 → 파란색 포인트
 - st.markdown 으로 들어가는 CSS·HTML 안의 색(#rgb, #rrggbb, rgb/rgba)만 바꾸고 글자·구조는 건드리지 않아요.
 - 이 화면(대결 페이지)이 그려질 때만 적용돼요. 다른 페이지에는 영향이 없어요.
 - 끄면 원래 어두운 화면 그대로예요 (화면 맨 위 토글).
"""

import colorsys
import re

import streamlit as st

_HEX = re.compile(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})(?![0-9a-zA-Z])")
_RGBA = re.compile(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,\s*([0-9.]+)\s*)?\)")
_STYLE = re.compile(r"<style[^>]*>.*?</style>", re.S)
BLUE = 216 / 360

_ON = {}   # 세션 id → 대결 페이지의 page_script_hash (이 페이지를 그리는 동안에만 변환)


def _light(l, s):
    if s > 0.5 and 0.35 < l < 0.82:   # 포인트 색(초록·노랑·빨강 등)은 채도를 살리고 흰 바탕에서 읽히도록 조금 진하게
        return min(l, 0.5)

    if l <= 0.04:
        return 0.955   # 페이지 바탕

    if l <= 0.30:
        return 0.995 - (l - 0.05) * 0.46   # 카드·패널: 바탕보다 밝게(거의 흰색) → 테두리·진한 면은 연한 회색

    return 0.88 * (1 - l) / 0.70   # 글씨: 밝은 글씨는 진하게, 회색 글씨는 읽을 수 있는 회색으로


def _convert(r, g, b):
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)

    if s > 0.12 and 8 / 360 <= h <= 45 / 360:   # 주황·갈색 계열 → 파랑
        h = BLUE
        s = min(s, 0.85)

    l2 = _light(l, s)

    if s < 0.35:
        s *= 0.6   # 탁한 갈색 바탕은 거의 회색으로

    return tuple(round(x * 255) for x in colorsys.hls_to_rgb(h, max(0, min(1, l2)), s))


def _hex(m):
    t = m.group(1)

    if len(t) == 3:
        t = "".join(c * 2 for c in t)

    r, g, b = _convert(int(t[0:2], 16), int(t[2:4], 16), int(t[4:6], 16))
    return f"#{r:02x}{g:02x}{b:02x}"


def _rgba(m):
    r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
    a = m.group(4)

    if a is None:
        r2, g2, b2 = _convert(r, g, b)
        return f"rgb({r2},{g2},{b2})"

    alpha = float(a)

    if max(r, g, b) < 30:   # 검은 그림자: 색은 그대로, 진하기만 줄임
        return f"rgba(0,0,0,{alpha * 0.35:.3f})"

    r2, g2, b2 = _convert(r, g, b)

    if min(r, g, b) > 225:   # 흰 반투명 → 검은 반투명
        return f"rgba(0,0,0,{alpha * 0.6:.3f})"

    return f"rgba({r2},{g2},{b2},{alpha})"


_ATTR = re.compile(r'(style\s*=\s*)("[^"]*"|\'[^\']*\')')


def _sub(css):
    return _RGBA.sub(_rgba, _HEX.sub(_hex, css))


def to_light(text):
    """<style> 블록과 style="…" 안의 색만 바꿔요. (본문 글자 속 '#001' 같은 것은 그대로)"""

    if not isinstance(text, str) or ("#" not in text and "rgb" not in text):
        return text

    text = _STYLE.sub(lambda m: _sub(m.group(0)), text)
    return _ATTR.sub(lambda m: m.group(1) + _sub(m.group(2)), text)


# 화면을 직접 만지는 마무리 CSS (이미 밝은 색으로 작성: 변환하지 않음)
TOSS = """
html body .stApp{background:#f2f4f6!important}
html body .stApp [data-testid="stHeader"]{background:transparent!important}
html body .stApp :is([data-testid="stMain"],[data-testid="stMainBlockContainer"]){color:#191f28}
html body .stApp .ar-panel,html body .stApp .ar-st,html body .stApp .ar-pz,html body .stApp .ar-cta{box-shadow:0 1px 2px rgba(0,27,55,.06),0 4px 14px rgba(0,27,55,.05)}
html body .stApp .ar-panel{border-radius:22px;border:0}
html body .stApp .ar-st{border-radius:18px;border:0}
html body .stApp .ar-st .v{letter-spacing:-.01em}
html body .stApp .ar-title,html body .stApp .ar-title b{font-style:normal}
html body .stApp button[data-baseweb="tab"]{box-shadow:none!important}
html body .stApp :is([data-testid="stBaseButton-primary"]){background:#3182f6!important;border-color:#3182f6!important}
html body .stApp :is([data-testid="stBaseButton-primary"]) *{color:#fff!important}
html body .stApp [data-testid="stCaptionContainer"],html body .stApp [data-testid="stCaptionContainer"] *{color:#6b7684!important}
html body .stApp :is(input,textarea){color:#191f28!important}
html{color-scheme:light}
html body .stApp .ar-t1{background:#ffe08a}html body .stApp .ar-t2{background:#e5e8eb}html body .stApp .ar-t3{background:#ffd7b0}
html body .stApp .ar-pbody{border:1px solid #e5e8eb;border-top:0}html body .stApp .ar-ptop{background:#e8f0fe}
html body .stApp .ar-pzh .v{background:none!important;-webkit-text-fill-color:#191f28!important;color:#191f28!important;text-shadow:none!important}
.ar-mtrack span{font-style:normal!important}
"""


def enabled():
    return bool(st.session_state.get("arena_light", True))


def install():
    """st.markdown 을 한 번 감싸서, 대결 페이지가 그려지는 동안 밝은 색으로 바꿔 줍니다."""

    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        ctx = get_script_run_ctx()
        _ON[ctx.session_id] = ctx.page_script_hash if enabled() else None
    except Exception:
        return

    if getattr(st.markdown, "_arena_light", False):
        return

    original = st.markdown

    def wrapped(body="", *args, **kwargs):
        try:
            ctx = get_script_run_ctx()

            if ctx and _ON.get(ctx.session_id) and _ON[ctx.session_id] == ctx.page_script_hash and kwargs.get("unsafe_allow_html"):
                body = to_light(body)
        except Exception:
            pass

        return original(body, *args, **kwargs)

    wrapped._arena_light = True
    wrapped._orig = original
    st.markdown = wrapped


def finish():
    """마무리 CSS (맨 마지막에 한 번)."""

    if enabled():
        getattr(st.markdown, "_orig", st.markdown)(f"<style>{TOSS}</style>", unsafe_allow_html=True)
