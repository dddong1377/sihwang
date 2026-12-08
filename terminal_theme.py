"""터미널 스타일 공통 테마: 검정 바탕 + 주황 번호 패널(01, 02…).

- GLOBAL_CSS : 주식 대결 앱 전체(토너먼트·상점·퀀트)에 덮어쓰는 모양. 글씨는 라이트·다크 시스템 모드와 상관없이 밝게 고정돼요.
- panel()    : 번호 · 제목이 붙은 주황 머리띠 패널 한 칸의 HTML.
순수 파이썬이라 스트림릿 없이도 쓸 수 있어요."""

import html

ORANGE = "#ffa31a"
UP = "#ff5b5b"       # 상승 (한국식: 빨강)
DOWN = "#4aa3ff"     # 하락 (파랑)
GREEN = "#2ee6a0"


def esc(value):
    return html.escape(str(value), quote=True).replace("$", "&#36;")


GLOBAL_CSS = """
.stApp{background:#05080a!important}
.stApp [data-testid="stMainBlockContainer"]{counter-reset:tsec}
.stApp [data-baseweb="tab-panel"]{counter-reset:tsec}
/* 글씨: 시스템 모드와 상관없이 밝게 */
.stApp [data-testid="stCaptionContainer"],.stApp [data-testid="stCaptionContainer"] *,.stApp [data-testid="stWidgetLabel"] p,.stApp [data-testid="stWidgetLabel"] label,
.stApp button[data-baseweb="tab"] p,.stApp [data-testid="stExpander"] summary p,.stApp [data-testid="stMetricLabel"] p{color:#dfe9e3!important;opacity:1!important}
.stApp textarea::placeholder,.stApp input::placeholder{color:#9fb0a6!important;opacity:1!important}
/* 탭: 주황 밑줄 */
.stApp [data-baseweb="tab-list"]{gap:0;border-bottom:1px solid #2a2f33}
.stApp button[data-baseweb="tab"]{background:transparent;border-radius:0;padding:8px 14px;font-weight:800}
.stApp button[data-baseweb="tab"][aria-selected="true"] p{color:#ffa31a!important}
.stApp [data-baseweb="tab-highlight"]{background:#ffa31a!important;height:3px!important}
/* 구역 제목 = 번호 달린 주황 머리띠 */
.ar-sec{display:flex;align-items:center;gap:8px;margin:14px 0 6px!important;padding:6px 10px;background:#ffa31a;color:#111!important;border-radius:3px 3px 0 0;font-size:13.5px!important;font-weight:900!important;letter-spacing:.02em;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.ar-sec::before{counter-increment:tsec;content:counter(tsec,decimal-leading-zero);background:#111;color:#ffa31a;border-radius:2px;padding:0 5px;font-size:12px;font-weight:900}
.ar-sec i{display:none}
.ar-sec,.ar-sec *{color:#111!important}
/* 카드·표 = 각진 터미널 칸 */
.ar-st{border:1px solid #2a2f33!important;border-radius:3px!important;background:#0a0e11!important;padding:10px 12px!important}
.ar-st .k{color:#9fb0a6!important;font-size:12px!important;letter-spacing:.04em}
.ar-st .v{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-variant-numeric:tabular-nums;color:#f2f7f4!important;font-size:clamp(20px,3vw,28px)!important}
.ar-st .s{color:#8aa093!important}
.ar-panel{border-radius:0 0 3px 3px!important;border:1px solid #2a2f33!important;background:#0a0e11!important}
.ar-dt{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-variant-numeric:tabular-nums;border-bottom:1px solid #1b2227!important;color:#e6efe9!important}
.ar-dt.h{background:#161d22!important;border-radius:2px!important;color:#ffa31a!important;font-size:12.5px!important}
.ar-pz,.ar-cta,.ar-team,.ar-rd{border-radius:4px!important}
button[kind="primary"],[data-testid^="stBaseButton-primary"]{border-radius:3px!important}
button[kind="secondary"],[data-testid^="stBaseButton-secondary"]{border-radius:3px!important}
.ar-shopcard,.ar-ach,.ar-wal{border-radius:4px!important;border-color:#2a2f33!important;background:#0a0e11!important}
.ar-wal .v,.ar-st .v{letter-spacing:-.01em}
.stApp [data-testid="stMarkdownContainer"] h3,.stApp [data-testid="stMarkdownContainer"] h4,.stApp [data-testid="stMarkdownContainer"] h5{background:#ffa31a;color:#111!important;padding:5px 10px!important;margin:14px 0 6px!important;font-size:14px!important;font-weight:900!important;border-radius:3px 3px 0 0;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;counter-increment:tsec}
.stApp [data-testid="stMarkdownContainer"] :is(h3,h4,h5)::before{content:counter(tsec,decimal-leading-zero);background:#111;color:#ffa31a;border-radius:2px;padding:0 5px;margin-right:8px;font-size:12px}
.stApp [data-testid="stMarkdownContainer"] :is(h3,h4,h5) *{color:#111!important}
.ar-title,.ar-brand{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}

/* ───── 터미널 패널 격자 ───── */
.tm{--o:#ffa31a;--bg:#0a0e11;--ln:#2a2f33;--tx:#e6efe9;--mut:#8aa093;--up:#ff5b5b;--dn:#4aa3ff;--gr:#2ee6a0;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:var(--tx)}
.tm *{box-sizing:border-box}
.tm-bar{display:flex;flex-wrap:wrap;gap:6px 16px;align-items:center;padding:7px 10px;border:1px solid var(--ln);background:#080b0d;font-size:12.5px;margin-bottom:6px}
.tm-bar b{font-weight:800}.tm-bar .k{color:var(--mut)}
.tm-live{color:var(--gr);font-weight:900}.tm-live::before{content:"●";margin-right:4px}
.tm-tick{display:flex;gap:18px;overflow-x:auto;white-space:nowrap;padding:7px 10px;border:1px solid var(--ln);border-top:0;background:#080b0d;font-size:12.5px;scrollbar-width:none}
.tm-tick::-webkit-scrollbar{display:none}
.tm-tick span b{color:#f2f7f4}
.tm-up{color:var(--up)!important}.tm-dn{color:var(--dn)!important}.tm-gr{color:var(--gr)!important}.tm-or{color:var(--o)!important}.tm-mut{color:var(--mut)!important}
.tm-grid{display:grid;gap:6px;grid-template-columns:repeat(12,minmax(0,1fr));margin:6px 0}
.tm-p{background:var(--bg);border:1px solid var(--ln);min-width:0;display:flex;flex-direction:column}
.tm-h{display:flex;align-items:center;gap:8px;background:var(--o);color:#111;padding:5px 9px;font-weight:900;font-size:13px;white-space:nowrap}
.tm-h .n{background:#111;color:var(--o);padding:0 5px;border-radius:2px;font-size:12px}
.tm-h .r{margin-left:auto;font-size:11.5px;font-weight:800;opacity:.85;overflow:hidden;text-overflow:ellipsis}
.tm-h,.tm-h *{color:#111!important}.tm-h .n{color:var(--o)!important}
.tm-b{padding:8px 10px;font-size:12.5px;overflow:hidden;flex:1}
.tm-b.scroll{overflow-y:auto;max-height:340px}
.tm-c4{grid-column:span 4}.tm-c5{grid-column:span 5}.tm-c6{grid-column:span 6}.tm-c7{grid-column:span 7}.tm-c8{grid-column:span 8}.tm-c9{grid-column:span 9}.tm-c3{grid-column:span 3}.tm-c12{grid-column:span 12}
.tm-two{display:grid;grid-template-columns:1fr 1fr;gap:0 14px}
.tm-sub{font-size:11.5px;font-weight:900;color:var(--o);margin:0 0 4px;letter-spacing:.04em}
.tm-row{display:flex;justify-content:space-between;gap:8px;padding:3px 0;border-bottom:1px dotted #1b2227;font-variant-numeric:tabular-nums;line-height:1.35}
.tm-row:last-child{border-bottom:0}
.tm-row .l{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tm-row .l i{font-style:normal;color:var(--mut);margin-right:6px;display:inline-block;min-width:1.5em;text-align:right}
.tm-row .v{font-weight:800;white-space:nowrap}
.tm-hot{background:linear-gradient(90deg,rgba(255,163,26,.18),transparent)}
.tm-empty{color:var(--mut);text-align:center;padding:26px 6px;font-size:12.5px}
.tm-bar2{height:3px;background:#161d22;margin-top:2px}.tm-bar2 i{display:block;height:100%}
.tm-tbl{color:inherit;width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums}
.tm-tbl th{color:var(--mut);font-weight:700;text-align:right;padding:3px 4px;border-bottom:1px solid var(--ln);font-size:11.5px}
.tm-tbl td{text-align:right;padding:4px;border-bottom:1px dotted #1b2227;white-space:nowrap}
.tm-tbl th:first-child,.tm-tbl td:first-child{text-align:left}
.tm-svg{display:block;width:100%;height:auto}
.tm-news{display:block;padding:7px 9px;margin:5px 0;border:1px solid #1f3a2c;border-left:3px solid var(--gr);background:#0b1510;font-size:12.5px;line-height:1.4}
.tm-news small{color:var(--mut)}
.tm-news.warn{border-color:#3d2e12;border-left-color:var(--o);background:#17110a}
.tm-chip{display:inline-block;border:1px solid var(--ln);padding:1px 7px;border-radius:2px;font-size:11.5px;margin-right:4px;color:var(--tx)}
.tm-note{font-size:11.5px;color:var(--mut);margin-top:6px;line-height:1.45}
@media (max-width:900px){.tm-c4,.tm-c5,.tm-c6,.tm-c7,.tm-c8,.tm-c9,.tm-c3{grid-column:span 12}.tm-two{grid-template-columns:1fr 1fr}}
"""


def panel(num, title, body, right="", span=6, scroll=False):
    """번호·제목 머리띠가 붙은 패널. body 는 이미 만들어진 HTML."""

    r = f'<span class="r">{esc(right)}</span>' if right else ""
    cls = "tm-b scroll" if scroll else "tm-b"

    return f'<div class="tm-p tm-c{span}"><div class="tm-h"><span class="n">{esc(num)}</span>{esc(title)}{r}</div><div class="{cls}">{body}</div></div>'


def row(left, value, tone="", idx=None, hot=False):
    i = f"<i>{idx}</i>" if idx is not None else ""

    return f'<div class="tm-row{" tm-hot" if hot else ""}"><span class="l">{i}{esc(left)}</span><span class="v {tone}">{esc(value)}</span></div>'


def tone(v):
    return "tm-up" if (v or 0) > 0 else "tm-dn" if (v or 0) < 0 else ""


def empty(text):
    return f'<div class="tm-empty">{esc(text)}</div>'


def wrap(inner):
    return f'<div class="tm">{inner}</div>'
