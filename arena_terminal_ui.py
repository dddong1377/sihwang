"""📟 터미널 탭: 스켈핑 · 뉴스/상장 속보."""

import streamlit as st

import arena_news as news
import arena_term as term
import terminal_theme as tt


def md(text):
    st.markdown(text, unsafe_allow_html=True)


@st.cache_data(ttl=120, show_spinner=False)
def _news():
    return news.listing_news()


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


def render(data=None, nick=None):
    md(f"<style>{tt.GLOBAL_CSS}</style>")
    tabs = st.tabs(["📟 스켈핑", "📰 뉴스·상장"])

    with tabs[0]:
        term.render()

    with tabs[1]:
        render_news()
