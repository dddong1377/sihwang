"""퀀트 페이지 전용 '터미널' 화면 부품: 페이지 전체 다크 테마 CSS, 패널, SVG 차트, 표.

st.line_chart / st.dataframe 은 사이트 테마(밝은 화면)를 따라가서 어두운 터미널 화면과 어울리지 않으므로,
같은 모양의 호출(line / bars / table)로 어두운 SVG·HTML 을 직접 그립니다.
"""

import html
import math

import pandas as pd
import streamlit as st

GREEN, RED, BLUE, AMBER, CYAN = "#38e08c", "#ff5d5d", "#4da3ff", "#ffb454", "#5fd7ff"
PALETTE = [CYAN, AMBER, "#c792ea", GREEN, "#ff8fab", "#9ad1ff"]
MUTED = "#8fb0cf"

PAGE_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700;800&display=swap');
html body .stApp{background:#04070a!important;color:#cfe3ff;font-family:'JetBrains Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
html body .stApp [data-testid="stHeader"]{background:transparent!important}
html body .stApp [data-testid="stSidebar"]{background:#070b10!important;border-right:1px solid #121b25}
html body .stApp [data-testid="stSidebar"] *{color:#9db6cf!important}
html body .stApp [data-testid="stMainBlockContainer"],html body .stApp .block-container{padding-top:1.2rem!important;max-width:1500px}
html body .stApp h1,html body .stApp h2,html body .stApp h3,html body .stApp h4,html body .stApp h5{color:#e6f1ff!important;font-family:inherit!important;letter-spacing:-.01em}
html body .stApp h1{font-size:1.35rem!important;font-weight:800!important}
html body .stApp h5{font-size:.82rem!important;color:#8fb0cf!important;letter-spacing:.09em;text-transform:uppercase;font-weight:700!important;margin-top:.9rem!important}
html body .stApp [data-testid="stMarkdownContainer"] p,html body .stApp [data-testid="stMarkdownContainer"] li,html body .stApp label,html body .stApp [data-testid="stWidgetLabel"] p{color:#a9bfd6!important}
html body .stApp [data-testid="stCaptionContainer"],html body .stApp [data-testid="stCaptionContainer"] *{color:#a3bdd6!important;opacity:1!important;font-size:.78rem!important}
html body .stApp [data-testid="stMarkdownContainer"] a{color:#5fd7ff!important}
html body .stApp hr{border-color:#121b25!important}
html body .stApp input,html body .stApp textarea,html body .stApp [data-baseweb="select"]>div,html body .stApp [data-baseweb="input"],html body .stApp [data-baseweb="base-input"]{background:#0a0e13!important;color:#e6f1ff!important;border-color:#1c2733!important;font-family:inherit!important}
html body .stApp input::placeholder,html body .stApp textarea::placeholder{color:#7f98b0!important}
html body .stApp [data-baseweb="select"] *{color:#e6f1ff!important}
html body .stApp .stButton>button,html body .stApp [data-testid^="stBaseButton"]{background:#0c131b!important;color:#cfe3ff!important;border:1px solid #1f2d3b!important;border-radius:8px!important;font-family:inherit!important}
html body .stApp .stButton>button:hover{border-color:#38e08c!important;color:#38e08c!important}
html body .stApp [data-testid="stBaseButton-primary"],html body .stApp .stButton>button[kind="primary"]{background:#0f3a2a!important;border-color:#38e08c!important;color:#38e08c!important}
html body .stApp button[data-baseweb="tab"] p{color:#8fb0cf!important;font-weight:700!important;font-family:inherit!important;font-size:.82rem!important}
html body .stApp button[data-baseweb="tab"][aria-selected="true"] p{color:#38e08c!important}
html body .stApp [data-baseweb="tab-highlight"]{background:#38e08c!important}
html body .stApp [data-baseweb="tab-border"]{background:#121b25!important}
html body .stApp [data-testid="stExpander"]{background:#0a0e13;border:1px solid #16202b!important;border-radius:10px}
html body .stApp [data-testid="stExpander"] summary p{color:#a9bfd6!important}
html body .stApp [data-testid="stAlert"]{background:#0e151d!important;border:1px solid #1f2d3b;border-radius:8px}
html body .stApp [data-testid="stAlert"] *{color:#cfe3ff!important}
html body .stApp [data-testid="stCode"],html body .stApp pre{background:#0a0e13!important;border:1px solid #16202b;border-radius:8px}
html body .stApp [data-testid="stCode"] *{color:#9ad1ff!important}
html body .stApp [data-testid="stCheckbox"] label span,html body .stApp [data-testid="stToggle"] label span{color:#a9bfd6!important}

/* 공통 패널 */
.qv-p{background:#090d12;border:1px solid #16202b;border-radius:10px;padding:10px 12px;margin:0;min-width:0;position:relative}
.qv-h{display:flex;justify-content:space-between;align-items:center;font-size:11.6px;letter-spacing:.1em;color:#8fb0cf;text-transform:uppercase;margin-bottom:6px;gap:8px}
.qv-h b{color:#7fa0bf;font-weight:700}.qv-tag{color:#38e08c;font-size:11px;white-space:nowrap}.qv-tag.am{color:#ffb454}.qv-tag.rd{color:#ff5d5d}
.qv-row{display:grid;gap:8px;margin:8px 0}
.qv-r3{grid-template-columns:minmax(0,1fr) minmax(0,1.35fr) minmax(0,1.5fr)}
.qv-r2{grid-template-columns:repeat(2,minmax(0,1fr))}
.qv-stack{display:grid;gap:8px;align-content:start}
.qv-head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:10px;padding:2px 2px 8px;border-bottom:1px solid #121b25;margin-bottom:6px}
.qv-brand{font-size:24px;font-weight:800;color:#ffb454;letter-spacing:.02em;line-height:1}
.qv-brand i{font-style:normal;color:#38e08c;font-size:15px;margin-left:6px}
.qv-sub{font-size:11px;color:#8fb0cf;letter-spacing:.08em;margin-top:5px}
.qv-hr{display:flex;gap:18px;flex-wrap:wrap}
.qv-hr div{font-size:11px;color:#8fb0cf;letter-spacing:.08em;text-transform:uppercase}.qv-hr b{display:block;font-size:17px;color:#cfe3ff;letter-spacing:0;margin-top:1px;font-variant-numeric:tabular-nums}
.qv-chip{display:inline-block;border:1px solid #243a52;border-radius:4px;padding:1px 6px;font-size:11px;color:#7fa0bf;margin:0 4px 3px 0;letter-spacing:.05em}
.qv-chip.g{border-color:#1f5c43;color:#38e08c}.qv-chip.a{border-color:#6b4a1c;color:#ffb454}.qv-chip.r{border-color:#6b2a2a;color:#ff7b7b}
.qv-ticker{overflow:hidden;white-space:nowrap;border-top:1px solid #121b25;border-bottom:1px solid #121b25;padding:4px 0;margin:6px 0;font-size:12.2px;color:#8fb0cf;letter-spacing:.06em}
.qv-ticker span{display:inline-block;padding-left:100%;animation:qvmq 60s linear infinite}
@keyframes qvmq{to{transform:translateX(-100%)}}
.qv-ticker b{color:#9db6cf;font-weight:500;margin-right:26px}.qv-ticker .u{color:#ff7b7b}.qv-ticker .d{color:#6fb1ff}.qv-ticker .g{color:#38e08c}
.qv-big{font-size:58px;font-weight:800;color:#38e08c;line-height:1;letter-spacing:-.03em;text-shadow:0 0 18px rgba(56,224,140,.25);font-variant-numeric:tabular-nums}
.qv-big small{font-size:18px;font-weight:700;margin-left:4px;color:#2c9d68}
.qv-kv{display:grid;grid-template-columns:1fr 1fr;gap:6px 10px;margin-top:10px}
.qv-kv div{font-size:11px;color:#8fb0cf;letter-spacing:.07em;text-transform:uppercase}.qv-kv b{display:block;font-size:16.5px;color:#cfe3ff;letter-spacing:0;margin-top:1px;font-variant-numeric:tabular-nums}
.qv-badge{display:inline-block;background:#0f3a2a;border:1px solid #38e08c;color:#38e08c;font-size:11px;border-radius:3px;padding:0 5px;margin-left:6px}
.qv-badge.r{background:#3a1212;border-color:#ff5d5d;color:#ff5d5d}.qv-badge.a{background:#3a2a0f;border-color:#ffb454;color:#ffb454}
.qv-bar{height:5px;border-radius:3px;background:#121b25;overflow:hidden;margin-top:4px}.qv-bar i{display:block;height:100%;background:#38e08c}
.up{color:#ff6b6b!important}.dn{color:#6fb1ff!important}.ok{color:#38e08c!important}.am{color:#ffb454!important}
.qv-sig{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr) 66px;gap:6px;align-items:center;font-size:12.8px;padding:3px 0;border-top:1px solid #101820}
.qv-sig span:first-child{color:#bcd3ea;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.qv-sig b{text-align:right;font-variant-numeric:tabular-nums}
.qv-life{display:grid;grid-template-columns:78px minmax(0,1fr) 64px;gap:6px;align-items:center;font-size:12.2px;padding:3px 0}
.qv-life span:first-child{color:#bcd3ea;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.qv-life b{text-align:right;font-variant-numeric:tabular-nums}
.qv-heat{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:4px}
.qv-tile{border-radius:5px;padding:5px 3px;text-align:center;color:#fff;font-family:inherit;min-width:0}
.qv-tile .k{font-size:15px;font-weight:800;font-variant-numeric:tabular-nums;line-height:1.1}.qv-tile .n{font-size:10.4px;opacity:.9;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.qv-tile .m{font-size:10.4px;opacity:.8}
.h3{background:#a82c38}.h2{background:#7b2c36}.h1{background:#4d2b32}.h0{background:#1a232e}.c1{background:#26364f}.c2{background:#25437f}.c3{background:#1f50b5}
.qv-tbl{width:100%;border-collapse:collapse;font-size:14px}.qv-tbl th,.qv-tbl td{padding:5px 7px;border-bottom:1px solid #121b25;text-align:right;white-space:nowrap;color:#cfe3ff}
.qv-tbl th{color:#8fb0cf;font-weight:500;font-size:12.2px;letter-spacing:.06em}.qv-tbl td:first-child,.qv-tbl th:first-child{text-align:left}
.qv-scroll{overflow-x:auto}
.qv-cap{font-size:12.2px;color:#8fb0cf;margin-top:4px;line-height:1.45}
/* 기존 지표 카드(.qc)를 터미널 색으로 */
html body .stApp .qc{background:#090d12;border:1px solid #16202b!important;border-radius:10px}
html body .stApp .qc .k{color:#8fb0cf;opacity:1;font-size:12.2px;letter-spacing:.07em}
html body .stApp .qc .v{color:#e6f1ff}html body .stApp .qc .v.up{color:#ff6b6b}html body .stApp .qc .v.dn{color:#6fb1ff}
html body .stApp .qc .s{color:#a3bdd6;opacity:1}

/* ===== NEON 레이어: 더 화려하고 입체적으로 ===== */
html body .stApp{background:
 radial-gradient(900px 420px at 12% -8%,rgba(56,224,140,.10),transparent 60%),
 radial-gradient(800px 420px at 92% 0%,rgba(77,163,255,.12),transparent 60%),
 radial-gradient(700px 500px at 50% 110%,rgba(199,146,234,.07),transparent 60%),
 linear-gradient(rgba(95,215,255,.035) 1px,transparent 1px) 0 0/44px 44px,
 linear-gradient(90deg,rgba(95,215,255,.035) 1px,transparent 1px) 0 0/44px 44px,#04070a!important;background-attachment:fixed!important}
html body .stApp h5{display:flex;align-items:center;gap:9px;color:#8fb4d6!important;margin-top:1.3rem!important}
html body .stApp h5::before{content:"";width:3px;height:14px;border-radius:2px;background:linear-gradient(#38e08c,#4da3ff);box-shadow:0 0 10px rgba(56,224,140,.7)}
html body .stApp h5::after{content:"";flex:1;height:1px;background:linear-gradient(90deg,#1c2c3c,transparent)}
html body .stApp h1{background:linear-gradient(90deg,#e6f1ff,#5fd7ff 60%,#38e08c);-webkit-background-clip:text;background-clip:text;color:transparent!important;-webkit-text-fill-color:transparent;text-shadow:none;font-size:1.7rem!important;letter-spacing:.01em}
/* 패널 */
.qv-p{background:linear-gradient(160deg,#0c1219 0%,#080c11 70%);border:1px solid #1a2a3a;border-radius:12px;box-shadow:0 0 0 1px rgba(95,215,255,.03) inset,0 10px 30px -14px rgba(0,0,0,.9),0 0 22px -12px rgba(77,163,255,.45);overflow:hidden}
.qv-p::before{content:"";position:absolute;left:0;right:0;top:0;height:2px;background:linear-gradient(90deg,transparent,#38e08c 30%,#4da3ff 70%,transparent);opacity:.8}
.qv-h{padding-bottom:6px;border-bottom:1px dashed #16222f;margin-bottom:8px}
.qv-h b{display:inline-flex;align-items:center;gap:6px;color:#9cc0e3}
.qv-h b::before{content:"";width:6px;height:6px;border-radius:50%;background:#38e08c;box-shadow:0 0 8px #38e08c;animation:qvp 2.4s ease-in-out infinite}
@keyframes qvp{50%{opacity:.35;transform:scale(.7)}}
.qv-tag{border:1px solid currentColor;border-radius:999px;padding:0 7px;line-height:15px;background:rgba(56,224,140,.07)}
.qv-big{background:linear-gradient(180deg,#9bffd0,#38e08c 60%,#1f9d62);-webkit-background-clip:text;background-clip:text;color:transparent;-webkit-text-fill-color:transparent;filter:drop-shadow(0 0 14px rgba(56,224,140,.45))}
.qv-brand{text-shadow:0 0 22px rgba(255,180,84,.55)}
/* 지표 카드 */
html body .stApp .qc{position:relative;overflow:hidden;background:linear-gradient(155deg,#0d151d,#080c11);border:1px solid #1a2a3a!important;border-radius:12px;padding:12px 14px 12px 17px;box-shadow:0 8px 24px -14px #000,0 0 18px -12px rgba(77,163,255,.5);transition:transform .15s,border-color .15s,box-shadow .15s}
html body .stApp .qc::before{content:"";position:absolute;left:0;top:0;bottom:0;width:3px;background:linear-gradient(#4da3ff,#38e08c);box-shadow:0 0 12px rgba(77,163,255,.8)}
html body .stApp .qc::after{content:"";position:absolute;right:-30px;top:-30px;width:90px;height:90px;border-radius:50%;background:radial-gradient(circle,rgba(77,163,255,.16),transparent 70%)}
html body .stApp .qc:hover{transform:translateY(-2px);border-color:#2f5b86!important;box-shadow:0 12px 28px -14px #000,0 0 26px -8px rgba(77,163,255,.7)}
html body .stApp .qc .k{color:#9fc0df;font-size:11.6px;letter-spacing:.12em;text-transform:uppercase;font-weight:700}
html body .stApp .qc .v{font-size:1.75rem;font-weight:800;letter-spacing:-.02em;color:#f0f7ff;text-shadow:0 0 16px rgba(160,210,255,.28);font-variant-numeric:tabular-nums}
html body .stApp .qc .v.up{color:#ff6b6b;text-shadow:0 0 18px rgba(255,93,93,.55)}
html body .stApp .qc .v.dn{color:#6fb1ff;text-shadow:0 0 18px rgba(77,163,255,.6)}
html body .stApp .qc:has(.v.up)::before{background:linear-gradient(#ff5d5d,#ff9a5d);box-shadow:0 0 12px rgba(255,93,93,.8)}
html body .stApp .qc:has(.v.up)::after{background:radial-gradient(circle,rgba(255,93,93,.16),transparent 70%)}
html body .stApp .qc .s{color:#9ab6d0;font-size:12.8px}
/* 탭 */
html body .stApp [data-baseweb="tab-list"]{gap:6px;background:#070b10;border:1px solid #14202c;border-radius:12px;padding:5px;overflow-x:auto}
html body .stApp button[data-baseweb="tab"]{border-radius:8px;padding:6px 14px;height:auto;background:transparent;transition:background .15s}
html body .stApp button[data-baseweb="tab"]:hover{background:#0e1721}
html body .stApp button[data-baseweb="tab"][aria-selected="true"]{background:linear-gradient(135deg,#0f3a2a,#0b2b3f);box-shadow:0 0 16px -4px rgba(56,224,140,.6) inset,0 0 0 1px #1f5c43}
html body .stApp [data-baseweb="tab-highlight"],html body .stApp [data-baseweb="tab-border"]{display:none}
/* 버튼 · 입력 */
html body .stApp .stButton>button,html body .stApp [data-testid^="stBaseButton"]{background:linear-gradient(160deg,#101a24,#0a1118)!important;border:1px solid #223548!important;box-shadow:0 4px 14px -8px #000;transition:all .15s}
html body .stApp .stButton>button:hover{box-shadow:0 0 16px -2px rgba(56,224,140,.55);transform:translateY(-1px)}
html body .stApp [data-testid="stBaseButton-primary"],html body .stApp .stButton>button[kind="primary"]{background:linear-gradient(135deg,#12513a,#0d3a4f)!important;box-shadow:0 0 18px -4px rgba(56,224,140,.6)}
html body .stApp input:focus,html body .stApp textarea:focus{box-shadow:0 0 0 1px #38e08c,0 0 14px -3px rgba(56,224,140,.6)!important}
html body .stApp [data-testid="stExpander"]{background:linear-gradient(160deg,#0c1219,#080c11);border-color:#1a2a3a!important;box-shadow:0 0 18px -14px rgba(77,163,255,.6)}
/* SVG 차트 선 발광 */
.qv-p svg path[stroke-width],.qv-p svg polyline{filter:drop-shadow(0 0 3px rgba(95,215,255,.45))}
.qt-c,.qt-p{background:linear-gradient(155deg,#0d151d,#080c11)!important;border:1px solid #1a2a3a!important;border-radius:12px;box-shadow:0 8px 22px -14px #000,0 0 16px -12px rgba(77,163,255,.6);position:relative;overflow:hidden}
.qt-c::before{content:"";position:absolute;left:0;top:0;bottom:0;width:2px;background:linear-gradient(#4da3ff,#38e08c);box-shadow:0 0 10px rgba(77,163,255,.8)}
.qt-l{color:#9fc0df!important;font-weight:700}
.qt-v{text-shadow:0 0 14px rgba(160,210,255,.25)}.qt-up{text-shadow:0 0 14px rgba(255,93,93,.5)}.qt-dn{text-shadow:0 0 14px rgba(77,163,255,.55)}.qt-ok{text-shadow:0 0 14px rgba(56,224,140,.5)}
.qt-t{box-shadow:0 6px 16px -10px #000,0 0 14px -8px currentColor}
/* 표 */
.qv-tbl tbody tr:hover td{background:rgba(77,163,255,.07)}
.qv-tbl th{border-bottom:1px solid #223548;color:#9fc0df}
@media (max-width:640px){html body .stApp .qc .v{font-size:1.45rem}html body .stApp [data-baseweb="tab-list"]{padding:3px}}

/* ===== 가독성 · 다크 고정 ===== */
html body .stApp,html body .stApp [data-testid="stAppViewContainer"],html body .stApp [data-testid="stMain"]{color-scheme:dark}
html body .stApp [data-testid="stMarkdownContainer"] p,html body .stApp [data-testid="stMarkdownContainer"] li{font-size:.97rem;color:#d3e4f6!important}
html body .stApp label,html body .stApp [data-testid="stWidgetLabel"] p{font-size:.92rem!important;color:#dbe9f8!important;font-weight:600}
html body .stApp [data-testid="stCaptionContainer"],html body .stApp [data-testid="stCaptionContainer"] *{font-size:.86rem!important;color:#9fbad4!important}
html body .stApp [data-testid="stAlert"],html body .stApp [data-testid="stAlertContainer"],html body .stApp [data-baseweb="notification"]{background:linear-gradient(160deg,#0f1b27,#0a131c)!important;border:1px solid #24405a!important;border-radius:12px!important;color:#e6f1ff!important}
html body .stApp [data-testid="stAlert"] *,html body .stApp [data-testid="stAlertContainer"] *{color:#e6f1ff!important;font-size:.95rem}
html body .stApp [data-testid="stRadio"] label p,html body .stApp [data-testid="stCheckbox"] label p{color:#dbe9f8!important;font-size:.92rem!important}
html body .stApp button[data-baseweb="tab"] p{font-size:.95rem!important;color:#a9c4de!important}
html body .stApp button[data-baseweb="tab"][aria-selected="true"] p{color:#5dffb0!important;text-shadow:0 0 12px rgba(56,224,140,.6)}
html body .stApp input,html body .stApp textarea{font-size:.95rem!important}
html body .stApp input::placeholder,html body .stApp textarea::placeholder{color:#7f98b0!important}
html body .stApp [data-testid="stExpander"] summary p{font-size:.95rem!important;color:#dbe9f8!important}
html body .stApp [data-baseweb="select"]>div,html body .stApp [data-baseweb="select"] input{background:#0c1219!important;color:#eaf3ff!important;-webkit-text-fill-color:#eaf3ff!important}
html body .stApp [data-baseweb="select"] *,html body .stApp [data-baseweb="select"] svg{color:#eaf3ff!important;fill:#eaf3ff!important}
html body .stApp [data-baseweb="input"],html body .stApp [data-baseweb="base-input"],html body .stApp [data-testid="stNumberInputContainer"],html body .stApp textarea{background:#0c1219!important;border-color:#223548!important}
html body .stApp [data-testid="stNumberInput"] input,html body .stApp [data-testid="stTextInput"] input,html body .stApp textarea{color:#eaf3ff!important;-webkit-text-fill-color:#eaf3ff!important}
html body .stApp [data-testid="stSlider"] *{color:#dbe9f8!important}
html body [data-baseweb="popover"] ul,html body [data-baseweb="popover"] li,html body [data-baseweb="menu"]{background:#0f1822!important;color:#eaf3ff!important}
html body [data-baseweb="popover"] li *{color:#eaf3ff!important}
.qv-ticker{font-size:13px}.qv-tbl{font-size:13.5px}
@media (max-width:900px){.qv-r3,.qv-r2{grid-template-columns:minmax(0,1fr)}.qv-big{font-size:50px}.qv-brand{font-size:20px}.qv-hr{gap:12px}}
</style>
"""


def md(text):
    st.markdown(text, unsafe_allow_html=True)


def esc(value):
    return html.escape(str(value))


def panel(title, body, tag="", tone="", extra=""):
    tag_html = f'<span class="qv-tag {tone}">{tag}</span>' if tag else ""

    return f'<div class="qv-p {extra}"><div class="qv-h"><b>{title}</b>{tag_html}</div>{body}</div>'


# ---------------------------------------------------------------
# SVG 부품
# ---------------------------------------------------------------

def _scale(values, low=None, high=None, pad=0.06):
    vals = [v for v in values if v is not None and not math.isnan(v)]

    if not vals:
        return 0.0, 1.0

    lo = min(vals) if low is None else low
    hi = max(vals) if high is None else high

    if hi == lo:
        hi, lo = hi + 1, lo - 1

    margin = (hi - lo) * pad

    return lo - margin, hi + margin


def _fmt(v):
    a = abs(v)

    return f"{v:,.0f}" if a >= 1000 else f"{v:,.1f}" if a >= 100 else f"{v:,.2f}"


def svg_lines(series, width=520, height=200, colors=None, fill_first=False, hlines=None, mark_last=True, y_low=None, y_high=None):
    """series: {이름: [값…]} 같은 길이. 날짜 라벨은 호출한 쪽이 붙입니다. 끝값 태그를 오른쪽에 달아요."""

    names = list(series)
    colors = colors or PALETTE
    n = max((len(v) for v in series.values()), default=0)

    if n < 2:
        return ""

    all_vals = [x for v in series.values() for x in v]
    lo, hi = _scale(all_vals + list((hlines or {}).values()), y_low, y_high)
    left, right, top, bottom = 6, 62, 8, 8
    plot_w, plot_h = width - left - right, height - top - bottom

    def xy(i, v):
        return left + i * plot_w / (n - 1), top + (hi - v) / (hi - lo) * plot_h

    grid = "".join(
        f'<line x1="{left}" x2="{width - right}" y1="{top + k * plot_h / 4:.1f}" y2="{top + k * plot_h / 4:.1f}" stroke="#121b25" stroke-width="1"/>'
        f'<text x="{width - right + 4}" y="{top + k * plot_h / 4 + 3:.1f}" font-size="11" fill="#3f566c">{_fmt(hi - k * (hi - lo) / 4)}</text>'
        for k in range(5)
    )
    extra = "".join(
        f'<line x1="{left}" x2="{width - right}" y1="{xy(0, v)[1]:.1f}" y2="{xy(0, v)[1]:.1f}" stroke="{AMBER}" stroke-width="1" stroke-dasharray="3 3" opacity=".7"/>'
        f'<text x="{left + 2}" y="{xy(0, v)[1] - 3:.1f}" font-size="10.5" fill="{AMBER}">{esc(k)}</text>'
        for k, v in (hlines or {}).items()
    )
    body = []

    for idx, name in enumerate(names):
        vals = series[name]
        color = colors[idx % len(colors)]
        pts = [(xy(i, v)) for i, v in enumerate(vals) if v is not None and not math.isnan(v)]

        if len(pts) < 2:
            continue

        line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)

        if fill_first and idx == 0:
            area = f"{pts[0][0]:.1f},{top + plot_h:.1f} {line} {pts[-1][0]:.1f},{top + plot_h:.1f}"
            body.append(f'<polygon points="{area}" fill="{color}" opacity=".12"/>')

        body.append(f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="{1.6 if idx == 0 else 1.1}" stroke-linejoin="round"/>')

        if mark_last:
            ly = pts[-1][1]
            body.append(
                f'<rect x="{width - right + 1}" y="{ly - 7:.1f}" width="{right - 3}" height="14" rx="2" fill="{color}"/>'
                f'<text x="{width - right + 4}" y="{ly + 3:.1f}" font-size="11" font-weight="700" fill="#04070a">{_fmt(vals[-1])}</text>'
            )

    return f'<svg viewBox="0 0 {width} {height}" width="100%" preserveAspectRatio="none" style="display:block;height:{height}px">{grid}{extra}{"".join(body)}</svg>'


def svg_bars(values, width=520, height=150, colors=(RED, BLUE), overlay=None, zero=True):
    """양수는 colors[0], 음수는 colors[1] 막대. overlay=[…] 는 같은 길이 곡선(누적 등)을 노란 선으로."""

    n = len(values)

    if n < 2:
        return ""

    lo, hi = _scale(list(values) + [0], pad=0.1)
    plot_w, plot_h = width, height - 6
    bw = plot_w / n
    zero_y = 3 + (hi - 0) / (hi - lo) * plot_h
    out = []

    for i, v in enumerate(values):
        if v is None or math.isnan(v):
            continue

        y = 3 + (hi - v) / (hi - lo) * plot_h
        top, h = (y, zero_y - y) if v >= 0 else (zero_y, y - zero_y)
        out.append(f'<rect x="{i * bw + .5:.1f}" y="{top:.1f}" width="{max(bw - 1, .8):.1f}" height="{max(h, .6):.1f}" fill="{colors[0] if v >= 0 else colors[1]}" opacity=".85"/>')

    if zero:
        out.append(f'<line x1="0" x2="{width}" y1="{zero_y:.1f}" y2="{zero_y:.1f}" stroke="#2a3b4d" stroke-width="1"/>')

    if overlay and len(overlay) == n:
        olo, ohi = _scale(overlay)
        pts = " ".join(f"{i * bw + bw / 2:.1f},{3 + (ohi - v) / (ohi - olo) * plot_h:.1f}" for i, v in enumerate(overlay))
        out.append(f'<polyline points="{pts}" fill="none" stroke="{AMBER}" stroke-width="1.4"/>')

    return f'<svg viewBox="0 0 {width} {height}" width="100%" preserveAspectRatio="none" style="display:block;height:{height}px">{"".join(out)}</svg>'


def svg_hist(values, marks=None, bins=28, width=520, height=150):
    """수익률 분포 히스토그램. marks={'VaR95': -2.3, …} 세로 점선."""

    vals = [v for v in values if v is not None and not math.isnan(v)]

    if len(vals) < 20:
        return ""

    lo, hi = min(vals), max(vals)
    step = (hi - lo) / bins or 1
    counts = [0] * bins

    for v in vals:
        counts[min(bins - 1, int((v - lo) / step))] += 1

    peak = max(counts)
    bw = width / bins
    out = []

    for i, c in enumerate(counts):
        mid = lo + (i + .5) * step
        h = c / peak * (height - 24)
        out.append(f'<rect x="{i * bw + 1:.1f}" y="{height - 14 - h:.1f}" width="{bw - 2:.1f}" height="{h:.1f}" fill="{RED if mid >= 0 else BLUE}" opacity=".8"/>')

    for n_mark, (label, v) in enumerate((marks or {}).items()):
        x = (v - lo) / (hi - lo or 1) * width
        out.append(
            f'<line x1="{x:.1f}" x2="{x:.1f}" y1="4" y2="{height - 14}" stroke="{AMBER}" stroke-dasharray="3 3"/>'
            f'<text x="{min(max(x + 3, 2), width - 44):.1f}" y="{12 + 11 * n_mark}" font-size="11" fill="{AMBER}">{esc(label)} {v:+.1f}%</text>'
        )

    out.append(f'<text x="2" y="{height - 2}" font-size="11" fill="#3f566c">{lo:+.1f}%</text><text x="{width - 2}" y="{height - 2}" font-size="11" text-anchor="end" fill="#3f566c">{hi:+.1f}%</text>')

    return f'<svg viewBox="0 0 {width} {height}" width="100%" preserveAspectRatio="none" style="display:block;height:{height}px">{"".join(out)}</svg>'


def svg_spark(values, width=240, height=46, color=GREEN, base=None):
    vals = [v for v in values if v is not None and not math.isnan(v)]

    if len(vals) < 2:
        return ""

    lo, hi = _scale(vals + ([base] if base is not None else []), pad=0.1)
    pts = [(i * (width - 2) / (len(vals) - 1) + 1, 2 + (hi - v) / (hi - lo) * (height - 4)) for i, v in enumerate(vals)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"1,{height} {line} {width - 1},{height}"
    base_line = ""

    if base is not None:
        by = 2 + (hi - base) / (hi - lo) * (height - 4)
        base_line = f'<line x1="0" x2="{width}" y1="{by:.1f}" y2="{by:.1f}" stroke="#2a3b4d" stroke-dasharray="3 3"/>'

    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" preserveAspectRatio="none" style="display:block;height:{height}px">{base_line}'
        f'<polygon points="{area}" fill="{color}" opacity=".13"/><polyline points="{line}" fill="none" stroke="{color}" stroke-width="1.5"/></svg>'
    )


def svg_track(pos, low, high, mark=0.0, width=200, height=16, zero_label=True):
    """수평 트랙: low~high 범위에서 mark(기준선)와 pos(현재) 위치. 왼쪽 빨강(손절 쪽) · 오른쪽 초록(익절 쪽) 구간."""

    span = (high - low) or 1
    px = lambda v: min(max((v - low) / span * width, 2), width - 2)
    zx = px(mark)
    cur = px(pos)
    color = RED if pos >= mark else BLUE
    x1, x2 = sorted((zx, cur))

    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" preserveAspectRatio="none" style="display:block;height:{height}px">'
        f'<rect x="0" y="{height / 2 - 1}" width="{width}" height="2" fill="#121b25"/>'
        f'<rect x="{x1:.1f}" y="{height / 2 - 3}" width="{max(x2 - x1, 1):.1f}" height="6" fill="{color}" opacity=".75"/>'
        f'<line x1="{zx:.1f}" x2="{zx:.1f}" y1="1" y2="{height - 1}" stroke="#8fb0cf" stroke-width="1"/>'
        f'<line x1="{cur:.1f}" x2="{cur:.1f}" y1="0" y2="{height}" stroke="#fff" stroke-width="2"/></svg>'
    )


# ---------------------------------------------------------------
# st.line_chart / st.bar_chart / st.dataframe 대체
# ---------------------------------------------------------------

def line(data, height=200, **_):
    frame = data if isinstance(data, pd.DataFrame) else pd.DataFrame({"": data})
    frame = frame.copy()

    if len(frame) < 2:
        return

    cols = {str(c): [None if pd.isna(v) else float(v) for v in frame[c].values] for c in frame.columns}
    legend = "".join(f'<span class="qv-chip" style="color:{PALETTE[i % len(PALETTE)]};border-color:{PALETTE[i % len(PALETTE)]}55">{esc(c)}</span>' for i, c in enumerate(cols) if c)
    first, last = frame.index[0], frame.index[-1]
    fmt = lambda x: x.strftime("%y.%m.%d") if hasattr(x, "strftime") else str(x)
    svg = svg_lines(cols, height=height, fill_first=len(cols) == 1)
    md(f'<div class="qv-p" style="margin:6px 0">{legend}{svg}<div class="qv-h" style="margin:2px 0 0"><span>{esc(fmt(first))}</span><span>{esc(fmt(last))}</span></div></div>')


def bars(data, height=170, **_):
    frame = data if isinstance(data, pd.DataFrame) else pd.DataFrame({"": data})
    col = frame.columns[0]
    values = [float(v) for v in frame[col].values]
    n = len(values)

    if n < 2:
        return

    peak = max(values) or 1
    bw = 100 / n
    rects = "".join(
        f'<rect x="{i * bw + .2:.2f}%" y="{(1 - v / peak) * (height - 22):.1f}" width="{bw - .4:.2f}%" height="{v / peak * (height - 22):.1f}" fill="{CYAN}" opacity=".8"/>'
        for i, v in enumerate(values)
    )
    labels = f'<text x="2" y="{height - 4}" font-size="11" fill="#3f566c">{esc(frame.index[0])}</text><text x="99%" y="{height - 4}" text-anchor="end" font-size="11" fill="#3f566c">{esc(frame.index[-1])}</text>'
    md(f'<div class="qv-p" style="margin:6px 0"><svg width="100%" height="{height}" style="display:block">{rects}{labels}</svg></div>')


def table(data, **_):
    frame = data if isinstance(data, pd.DataFrame) else pd.DataFrame(data)

    if frame.empty:
        return

    def cell(v):
        if v is None or (isinstance(v, float) and math.isnan(v)):
            return "-"

        if isinstance(v, float):
            return f"{v:,.2f}"

        return esc(v)

    head = "".join(f"<th>{esc(c)}</th>" for c in [frame.index.name or ""] + [str(c) for c in frame.columns])
    rows = "".join(
        "<tr>" + f"<td>{esc(idx)}</td>" + "".join(f"<td>{cell(v)}</td>" for v in row) + "</tr>"
        for idx, row in zip(frame.index, frame.values)
    )
    md(f'<div class="qv-p qv-scroll" style="margin:6px 0"><table class="qv-tbl"><tr>{head}</tr>{rows}</table></div>')
