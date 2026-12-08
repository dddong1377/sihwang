"""휴대폰 전용 토너먼트 화면.

- 접속 기기 판단은 device.is_mobile() 을 그대로 씁니다. (아이폰·안드로이드 폰 = 모바일, 브라우저의 'PC 버전 보기' = PC 화면)
- PC 화면은 건드리지 않습니다. 이 파일의 CSS 와 조각은 모바일일 때만 arena.py 가 꺼내 씁니다.

휴대폰 화면의 원칙
  1) 맨 위는 짧게: 제목 한 줄 → 이번 주 5일 → 상품 → 로그인 줄 (예전의 큰 배너·흐르는 띠는 뺌)
  2) 이동은 아래쪽 탭바(엄지로 닿는 곳): 대결 · 결과 · 내 통계 · 랭킹 · 관리
  3) 대결 카드는 한 줄에 두 종목을 나란히(A | VS | B), 눌러야 하는 곳은 높이 68px 이상
  4) 저장 버튼은 화면 아래에 떠 있어서 스크롤하지 않고 누를 수 있음
  5) 글자는 14~15px, 보조 글자는 12px 이상, 줄 간격은 넉넉하게
"""

import device

TAB_LABELS = ["🎯 대결", "📋 결과", "📊 통계", "🏆 랭킹", "🛒 상점", "📟 터미널", "🔧 관리"]

NAV_KEY = "arena_nav"      # 아래쪽 탭바를 감싸는 컨테이너 키
ACCT_KEY = "arena_acct"    # 로그인 상태 줄 컨테이너 키


def is_mobile():
    return device.is_mobile()


def hero(date_text):
    """맨 위 제목: 한 줄 제목 + 한 줄 안내. (흐르는 띠·큰 글자 없음)"""

    return (
        '<div class="ar-mh"><div class="r1"><span class="ar-brand">MTNW · 베타</span>'
        f'<span class="dt">{date_text}</span></div>'
        '<div class="r2">주식 대결 <b>브래킷</b></div>'
        '<div class="r3">투표 08:00~08:59 · 15:40 이후 확정</div></div>'
    )


_NAV = "html body .stApp .ar-bnav"   # 아래쪽 탭바: NAV_JS 가 탭 글자('대결'·'상점')로 찾아 이 클래스를 붙입니다

# 화면에 숨은 작은 조각으로 실행됩니다. 하는 일: ① 메인 탭 줄에 ar-bnav 클래스를 붙임
# ② 화면 고정(position:fixed)을 막는 조상 요소의 transform/filter 등을 풀어 줌 (스트림릿 버전에 따라 있을 수 있음)
NAV_JS = """
<script>
(function(){
  var P; try{P=window.parent.document}catch(e){return}
  function run(){
    var lists=[].slice.call(P.querySelectorAll('[role="tablist"]'));
    var nav=lists.filter(function(l){var t=l.textContent||'';return t.indexOf('대결')>-1&&t.indexOf('상점')>-1})[0];
    if(!nav) return;
    if(!nav.classList.contains('ar-bnav')) nav.classList.add('ar-bnav');
    var el=nav.parentElement;
    while(el&&el!==P.body&&el!==P.documentElement){
      var cs=P.defaultView.getComputedStyle(el);
      if(cs.transform!=='none'||cs.filter!=='none'||cs.perspective!=='none'||/paint|layout|strict|content/.test(cs.contain)||/transform|filter/.test(cs.willChange)){
        ['transform','filter','perspective'].forEach(function(k){el.style.setProperty(k,'none','important')});
        el.style.setProperty('contain','none','important');el.style.setProperty('will-change','auto','important');
      }
      el=el.parentElement;
    }
  }
  run(); setInterval(run,700);
})();
</script>
"""

CSS = f"""
/* ---------- 바탕·여백·글자 ---------- */
html body .stApp [data-testid="stMainBlockContainer"]{{padding:.5rem .7rem 7.5rem!important}}
html body .stApp [data-testid="stVerticalBlock"]{{gap:.6rem}}
html body .stApp [data-testid="stMarkdownContainer"] p{{font-size:14.5px;line-height:1.55}}
html body .stApp [data-testid="stCaptionContainer"] p{{font-size:12px!important;line-height:1.5}}
html body .stApp [data-testid="stMarkdownContainer"] h5{{font-size:1rem}}
html body .stApp [data-testid="stHeader"]{{height:2.4rem}}

/* ---------- 맨 위 압축 ---------- */
.ar-mh{{padding:2px 2px 0}}
.ar-mh .r1{{display:flex;align-items:center;justify-content:space-between;gap:8px}}
.ar-mh .dt{{font-size:12px;color:#9e9ea6}}
.ar-mh .r2{{margin-top:6px;font-size:24px;font-weight:900;font-style:italic;color:#fff;line-height:1.15}}
.ar-mh .r2 b{{color:var(--green)}}
.ar-mh .r3{{margin-top:3px;font-size:12px;color:#a3a3ab}}
.ar-rounds{{margin:2px 0 6px;gap:4px}}
.ar-rd{{padding:5px 0}}
.ar-rd .n{{font-size:13px}}.ar-rd .d{{font-size:11px}}.ar-rd .s{{font-size:10.5px}}
.ar-pzh{{margin:4px 0 8px;border-radius:18px;padding:12px 12px 12px}}
.ar-pzh .k{{font-size:11.5px;padding:3px 10px}}
.ar-pzh .v{{margin:8px 0 6px;font-size:30px}}
.ar-pzh .t{{margin-top:6px;font-size:14px}}
.ar-pzh .res{{margin-top:10px;padding-top:10px}}
.ar-pzh .rw{{grid-template-columns:1fr 1fr;gap:8px}}
.ar-pzh .bx{{padding:8px 8px;border-radius:14px}}
.ar-pzh .bx span{{font-size:11.5px}}.ar-pzh .bx b{{font-size:17px}}
.ar-ban{{margin:4px 0 8px;padding:12px 12px;border-radius:18px}}
.ar-ban .nm{{font-size:30px}}.ar-ban .mv{{font-size:22px}}
.ar-cta{{padding:12px 12px;border-radius:16px}}
.ar-cta .a{{font-size:18px}}.ar-cta .b{{margin-top:6px;font-size:13px}}.ar-cta .c{{font-size:12.5px}}

/* ---------- 로그인 상태 줄 (한 줄 유지) ---------- */
.st-key-{ACCT_KEY} [data-testid="stHorizontalBlock"]{{flex-direction:row!important;flex-wrap:nowrap!important;gap:8px!important;align-items:center}}
.st-key-{ACCT_KEY} [data-testid="stColumn"]{{min-width:0!important;flex:1 1 0!important;width:auto!important}}
.st-key-{ACCT_KEY} [data-testid="stColumn"]:last-child{{flex:0 0 92px!important}}
.st-key-{ACCT_KEY} button{{min-height:38px!important;font-size:13px!important;padding:0 8px!important}}

/* ---------- 아래쪽 탭바 ---------- */
{_NAV}{{position:fixed!important;left:0!important;right:0!important;bottom:0!important;z-index:1000!important;
display:flex!important;flex-wrap:nowrap!important;gap:0!important;margin:0!important;overflow:visible!important;
padding:6px 6px calc(6px + env(safe-area-inset-bottom))!important;
background:rgba(13,13,16,.97)!important;border-top:1px solid #2a2a30!important;box-shadow:0 -6px 20px rgba(0,0,0,.45)}}
/* 숨은 조각(iframe)이 차지하는 줄 없애기 */
html body .stApp [data-testid="stElementContainer"]:has(iframe[height="0"]){{display:none}}
{_NAV} button[data-baseweb="tab"]{{flex:1 1 0!important;min-width:0!important;height:48px!important;
border:0!important;border-radius:12px!important;background:transparent!important;padding:0 2px!important;justify-content:center}}
{_NAV} button[data-baseweb="tab"][aria-selected="true"]{{background:#3a1a08!important}}
{_NAV} button[data-baseweb="tab"] p{{font-size:11.5px!important;white-space:nowrap}}

/* ---------- 대결 카드: [제목] 위 · A | VS | B 아래 (flex: 칸 높이가 달라도 서로 겹치지 않음) ---------- */
html body .stApp [class*="st-key-arena_card_"]{{display:flex!important;flex-direction:row!important;flex-wrap:wrap!important;
align-items:stretch;gap:6px!important;padding:10px 10px 12px;border-radius:16px}}
html body .stApp [class*="st-key-arena_card_"]>*{{min-width:0;width:auto!important;margin:0!important}}
html body .stApp [class*="st-key-arena_card_"]>*:has(.ar-tag){{flex:0 0 100%!important}}
html body .stApp [class*="st-key-arena_card_"]>*:has(.ar-vs){{flex:0 0 22px!important;align-self:center}}
html body .stApp [class*="st-key-arena_card_"]>[class*="st-key-arena_hv_"],
html body .stApp [class*="st-key-arena_card_"]>*:has([class*="st-key-arena_hv_"]){{flex:1 1 0!important}}
html body .stApp [class*="st-key-arena_card_"] [class*="st-key-arena_hv_"]{{height:100%}}
html body .stApp [class*="st-key-arena_card_"] button{{min-height:56px!important;justify-content:center!important;text-align:center!important;
padding:6px 6px!important;font-size:14px!important;line-height:1.3!important;white-space:normal!important;word-break:keep-all}}
html body .stApp [class*="st-key-arena_card_"] button p{{white-space:normal!important;text-align:center!important;margin:0}}
[class*="st-key-arena_card_"] .ar-vs{{margin:0;letter-spacing:0;font-size:10.5px}}
/* 결과 칸: 이름 → (등락률 · 표시 · 비율) 두 줄로 작게 */
[class*="st-key-arena_card_"] .ar-team{{flex-direction:row;flex-wrap:wrap;justify-content:center;align-content:center;text-align:center;
gap:2px 6px;min-height:56px;margin:0;padding:7px 6px;height:100%;box-sizing:border-box}}
[class*="st-key-arena_card_"] .ar-team .nm{{flex:0 0 100%;white-space:normal;font-size:14px;word-break:keep-all}}
[class*="st-key-arena_card_"] .ar-team .ar-tk{{display:none}}
[class*="st-key-arena_card_"] .ar-team .ex{{font-size:12.5px}}
[class*="st-key-arena_card_"] .ar-team .mk{{font-size:13px}}
[class*="st-key-arena_card_"] .ar-team .pc{{font-size:12px;padding:1px 7px;min-width:0}}
.ar-tag{{position:relative;z-index:2;margin:0 0 2px 2px;font-size:11.5px}}

/* ---------- 예측 저장: 화면 아래에 떠 있는 큰 버튼 ---------- */
html body .stApp [class*="st-key-arena_save"]{{position:fixed!important;left:10px;right:10px;bottom:calc(66px + env(safe-area-inset-bottom));
z-index:999;margin:0!important;width:auto!important}}
html body .stApp [class*="st-key-arena_save"]::before{{content:"";position:absolute;left:-10px;right:-10px;top:-16px;bottom:-8px;
background:linear-gradient(rgba(11,11,13,0),rgba(11,11,13,.94) 45%);z-index:-1;pointer-events:none}}
html body .stApp [class*="st-key-arena_save"] button{{min-height:52px;box-shadow:0 0 0 1px #4ade80,0 8px 24px rgba(0,0,0,.55),0 0 22px rgba(74,222,128,.28)}}

/* ---------- 표·시상대·통계·탭 ---------- */
.ar-panel{{margin:10px 0 6px;border-radius:20px;padding:12px 8px 8px}}
.ar-ph b{{font-size:18px}}.ar-ph span{{font-size:12px}}
.ar-sec{{margin:12px 0 6px;font-size:16px}}
.ar-st{{padding:10px 12px;border-radius:14px}}.ar-st .v{{font-size:22px}}
.ar-badge{{padding:4px 10px;font-size:12px}}
html body .stApp [data-baseweb="tab-list"]{{overflow-x:auto;flex-wrap:nowrap!important;gap:6px!important}}
html body .stApp [data-testid="stExpander"] summary p{{font-size:14px}}
html body .stApp [data-testid="stBaseButton-secondary"],html body .stApp [data-testid="stBaseButton-primary"]{{min-height:46px}}

/* ---------- TOP3 시상대: 날개가 칸보다 넓어도 가운데 정렬 ---------- */
.ar-pcol{{display:flex;flex-direction:column;align-items:stretch}}
.ar-pcol>*:first-child{{align-self:center}}
.ar-pcol .ar-wa{{zoom:.72}}
.ar-p1 .ar-wa{{zoom:.78}}

/* ---------- 종가 비교(관리자): 표 대신 카드 ---------- */
.ar-fxl{{display:flex;flex-direction:column;gap:8px;margin:6px 0 10px}}
.ar-fx{{border:1px solid #2f2f36;border-radius:14px;background:#141417;padding:10px 12px}}
.ar-fx .h{{display:flex;align-items:center;justify-content:space-between;gap:8px;font-weight:800;color:#fff;font-size:14.5px}}
.ar-fx .h em{{font-style:normal;font-size:11.5px;color:#8d8d95;font-weight:700;margin-right:6px}}
.ar-fx .ok{{font-size:11.5px;font-weight:800;color:#4ade80;white-space:nowrap}}
.ar-fx .bad{{font-size:11.5px;font-weight:800;color:#ffd166;white-space:nowrap}}
.ar-fx .r{{display:grid;grid-template-columns:44px minmax(0,1fr) auto;gap:6px;align-items:baseline;margin-top:6px;font-size:12.5px;color:#c8c8ce}}
.ar-fx .r b{{color:#8d8d95;font-weight:700}}
.ar-fx .r span{{overflow-wrap:anywhere}}
.ar-fx .r i{{font-style:normal;font-weight:800;color:#fff}}
"""


def fix_cards(rows):
    """관리자 '종가 비교' 결과를 휴대폰용 카드로. rows 는 arena_fix 가 만든 dict 목록."""

    import html

    def e(value):
        return html.escape(str(value if value is not None else ""))

    out = []

    for row in rows:
        diff = str(row.get("대조", "-"))
        klass = "ok" if diff == "일치" else "bad" if diff != "-" else ""
        flag = f'<span class="{klass}">{e(diff)}</span>' if klass else ""
        official = e(row.get("공식(앱 기준)", ""))
        out.append(
            '<div class="ar-fx"><div class="h"><span><em>대결 %s</em>%s</span>%s</div>'
            '<div class="r"><b>토스</b><span>%s</span><i>%s</i></div>'
            '<div class="r"><b>네이버</b><span>%s</span><i>%s</i></div>'
            '%s</div>' % (
                e(row.get("대결")), e(row.get("종목")), flag,
                e(row.get("토스 종가")), e(row.get("토스 등락률")),
                e(row.get("네이버 종가")), e(row.get("네이버 등락률")),
                f'<div class="r"><b>공식</b><span>{official}</span><i></i></div>' if official and not official.startswith("-") else "",
            )
        )

    return '<div class="ar-fxl">' + "".join(out) + "</div>"
