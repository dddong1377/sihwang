"""📟 터미널 탭: 스켈핑 · 뉴스/상장 속보 · 토큰 언락 · 리서치 · 기관 13F · 펀드레이징."""

import datetime

import streamlit as st

import arena_funds as funds
import arena_news as news
import arena_research as research
import arena_term as term
import terminal_theme as tt

KST = datetime.timezone(datetime.timedelta(hours=9))


def md(text):
    st.markdown(text, unsafe_allow_html=True)


@st.cache_data(ttl=120, show_spinner=False)
def _news():
    return news.listing_news()


@st.cache_data(ttl=1800, show_spinner=False)
def _unlocks():
    return news.unlocks()


@st.cache_data(ttl=1800, show_spinner=False)
def _raises():
    return news.raises()


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _research():
    return research.build()


@st.cache_data(ttl=12 * 3600, show_spinner=False)
def _portfolio(cik):
    return funds.portfolio(cik)


def _money(v):
    return "-" if v is None else f"${v / 1e9:,.1f}B" if v >= 1e9 else f"${v / 1e6:,.1f}M"


def render_news():
    rows, ok = _news()

    if not rows:
        md(tt.wrap(tt.panel("01", "상장·공지 속보", tt.empty("거래소 공지를 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요. (해외 거래소 접속이 막힌 서버일 수 있어요)"), span=12)))

        return

    only = st.toggle("상장·신규 거래 공지만 보기", value=True, key="tn_only")
    shown = [r for r in rows if r["hot"]] if only else rows
    body = "".join(
        f'<a class="tm-news{"" if r["hot"] else " warn"}" href="{tt.esc(r["url"])}" target="_blank" rel="noopener" style="text-decoration:none;color:inherit">'
        f'<b class="tm-gr">{tt.esc(r["src"])}</b> · {tt.esc(r["title"])}<br><small>{news.ago(r["ts"])}</small></a>' for r in shown[:30]
    ) or tt.empty("조건에 맞는 공지가 없어요")
    md(tt.wrap(tt.panel("01", "상장·공지 속보", body, right=" · ".join(ok), span=12) + '<div class="tm-note">거래소 공식 공지 제목을 그대로 보여줘요. 상장 공지가 가격에 어떤 영향을 줄지는 별개로 판단해야 해요.</div>'))


def render_unlocks():
    rows = _unlocks()

    if not rows:
        md(tt.wrap(tt.panel("01", "토큰 언락 일정", tt.empty("언락 일정을 불러오지 못했어요."), span=12)))

        return

    head = "<tr><th>토큰</th><th>언락 일시</th><th>규모</th><th>유통량 대비</th></tr>"
    body = "".join(
        f'<tr><td>{tt.esc(r["name"])} <span class="tm-mut">{tt.esc(r["symbol"])}</span></td><td>{datetime.datetime.fromtimestamp(r["ts"], KST):%m/%d %H:%M}</td>'
        f'<td>{_money(r["usd"]) if r["usd"] else "-"}</td><td class="{"tm-or" if (r["pct"] or 0) >= 2 else ""}">{"-" if r["pct"] is None else f"{r['pct']:.2f}%"}</td></tr>' for r in rows
    )
    md(tt.wrap(
        tt.panel("01", "토큰 언락 일정", f'<table class="tm-tbl">{head}{body}</table>', right="가까운 순", span=12, scroll=True)
        + '<div class="tm-note">언락 물량이 곧바로 모두 매도되는 것은 아니에요. 보유 주체(팀·초기 투자자·생태계)와 실제 매도 여부를 따로 봐야 해요. 데이터: 디파이라마 공개 자료.</div>'
    ))


def render_research():
    cards = _research()

    if not cards:
        md(tt.wrap(tt.panel("01", "나노 리서치", tt.empty("과거 가격 데이터를 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요."), span=12)))

        return

    out = ""

    for i, c in enumerate(cards):
        lines = ""

        for name, val, tone, ratio in c["rows"]:
            lines += tt.row(name, val, tone) + f'<div class="tm-bar2"><i style="width:{ratio * 100:.0f}%;background:{"#ff5b5b" if tone == "tm-up" else "#4aa3ff" if tone == "tm-dn" else "#8aa093"}"></i></div>'

        body = (
            f'<div class="tm-sub">{tt.esc(c["claim"])}</div>{lines}'
            f'<div class="tm-note"><b class="tm-or">표본</b> {tt.esc(c["sample"])}</div>'
            f'<div class="tm-note"><b class="tm-gr">결과</b> {tt.esc(c["verdict"])}</div><div class="tm-note">⚠ {tt.esc(c["caveat"])}</div>'
        )
        out += tt.panel(f"{i + 1:02d}", c["title"], body, right="직접 계산", span=6)

    md(tt.wrap(f'<div class="tm-grid">{out}</div>'))
    st.caption("숫자는 야후 BTC·나스닥 일봉과 공포·탐욕 지수 이력으로 이 앱이 지금 계산한 값이에요. 6시간마다 다시 계산해요.")


def render_portfolio():
    names = list(funds.INSTITUTIONS)
    pick = st.selectbox("기관", names, key="tn_inst")
    st.caption("미국 SEC 13F 공시(분기 말 보유 현황, 사후 공개)예요. 실시간 매매 내역이 아니고, 공매도·일부 파생상품은 빠져 있어요. 큰 기관은 불러오는 데 시간이 걸려요.")

    if not st.button("📥 불러오기", key="tn_inst_go", type="primary"):
        st.session_state.setdefault("tn_inst_last", None)

        if st.session_state.get("tn_inst_last") != pick:
            return

    st.session_state["tn_inst_last"] = pick

    with st.spinner("SEC 공시를 읽는 중이에요…"):
        p = _portfolio(funds.INSTITUTIONS[pick])

    if not p:
        md(tt.wrap(tt.panel("01", pick, tt.empty("공시를 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요."), span=12)))

        return

    head = (
        f'<div class="tm-bar"><span><span class="k">기준일</span> <b>{tt.esc(p["period"])}</b></span><span><span class="k">13F 자산</span> <b>{_money(p["total"])}</b></span>'
        f'<span><span class="k">보유 종목</span> <b>{p["count"]:,}개</b></span><span><span class="k">상위 10 비중</span> <b>{p["top10"]:.1f}%</b></span><span><span class="k">공시일</span> <b>{tt.esc(p["filed"])}</b></span></div>'
    )
    tbl = "<tr><th>종목</th><th>비중</th><th>평가액</th><th>보유량 변화</th></tr>" + "".join(
        f'<tr><td>{tt.esc(r["name"][:22])}</td><td>{r["weight"]:.2f}%</td><td>{_money(r["value"])}</td>'
        f'<td class="{tt.tone(r["change"])}">{"-" if r["change"] is None else f"{r['change']:+,.0f}주"}</td></tr>' for r in p["rows"]
    )
    md(tt.wrap(head + tt.panel("01", f"{pick} 주요 보유 종목", f'<table class="tm-tbl">{tbl}</table>', right=f"직전 분기({p['prev_period']}) 대비", span=12, scroll=True)))


def render_raises():
    rows = _raises()

    if not rows:
        md(tt.wrap(tt.panel("01", "펀드레이징", tt.empty("투자 유치 데이터를 불러오지 못했어요."), span=12)))

        return

    q = st.text_input("프로젝트·투자자 검색", key="tn_raise_q", placeholder="예: Polymarket, a16z").strip().lower()
    shown = [r for r in rows if not q or q in r["name"].lower() or any(q in x.lower() for x in r["leads"] + r["others"])] if q else rows[:30]
    head = "<tr><th>프로젝트</th><th>라운드</th><th>금액</th><th>날짜</th><th>투자자</th></tr>"
    body = "".join(
        f'<tr><td>{tt.esc(r["name"])}</td><td>{tt.esc(r["round"])}</td><td>{"-" if not r["amount"] else f"${r['amount']:,.1f}M"}</td><td>{news.day_text(r["ts"])}</td>'
        f'<td style="white-space:normal;text-align:left;min-width:140px">{tt.esc(", ".join((r["leads"] + r["others"])[:4]) or "-")}</td></tr>' for r in shown[:40]
    )
    md(tt.wrap(tt.panel("01", "최근 투자 유치", f'<table class="tm-tbl">{head}{body}</table>', right=f"{len(rows):,}건 중", span=12, scroll=True)
               + '<div class="tm-note">투자 유치 금액이 크다고 토큰 가격 상승이 보장되는 것은 아니에요. 공개 자료라 누락·지연이 있을 수 있어요. 데이터: 디파이라마.</div>'))


def render(data=None, nick=None):
    md(f"<style>{tt.GLOBAL_CSS}</style>")
    tabs = st.tabs(["📟 스켈핑", "📰 뉴스·상장", "🔓 토큰 언락", "📚 리서치", "🏛 기관 13F", "💰 펀드레이징"])

    with tabs[0]:
        term.render()

    with tabs[1]:
        render_news()

    with tabs[2]:
        render_unlocks()

    with tabs[3]:
        render_research()

    with tabs[4]:
        render_portfolio()

    with tabs[5]:
        render_raises()
