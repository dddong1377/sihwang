"""휴대폰 첫 화면: 기능별 카드. 로그인 없이 보이고, 카드를 누르면 각 화면(비밀번호는 그 화면에서)으로 이동합니다."""

import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from device import inject_css

st.set_page_config(page_title="MTNW 시황", layout="wide", initial_sidebar_state="collapsed")

import mobile_shell

KST = ZoneInfo("Asia/Seoul")
WEEK = "월화수목금토일"

CSS = """
.mh-top{margin:2px 0 10px}
.mh-top .mh-t{margin:0 0 2px;font-size:1.6rem;font-weight:900;line-height:1.25}
.mh-top span{font-size:.9rem;opacity:.75}
.mh-now{border:1px solid rgba(255,138,61,.55);background:rgba(255,138,61,.09);border-radius:16px;padding:12px 14px;margin:6px 0 14px;font-size:.95rem;line-height:1.5}
.mh-now b{font-size:1rem}
.mh-sec{margin:16px 2px 6px;font-size:.95rem;font-weight:800;opacity:.8}
[class*="st-key-mh_grid_"]{display:grid !important;grid-template-columns:repeat(2,minmax(0,1fr));gap:.6rem !important}
[class*="st-key-mh_grid_"] [class*="st-key-mhc_"]{border:1px solid rgba(128,128,128,.32);border-radius:18px;padding:.7rem .8rem .6rem;background:rgba(128,128,128,.06);gap:.1rem !important}
[class*="st-key-mh_grid_"] [class*="st-key-mhc_"][class*="_rec"]{border-color:rgba(255,138,61,.8);background:rgba(255,138,61,.1)}
[class*="st-key-mh_grid_"] [data-testid="stPageLink-NavLink"]{min-height:48px;padding:0;font-weight:800}
[class*="st-key-mh_grid_"] [data-testid="stPageLink-NavLink"] p{font-size:1.02rem !important;font-weight:800;line-height:1.25}
[class*="st-key-mh_grid_"] [data-testid="stCaptionContainer"]{margin:0;font-size:.78rem !important;line-height:1.45}
[class*="st-key-mh_grid_"]>div{display:flex}
[class*="st-key-mh_grid_"]>div>div{flex:1}
@media (max-width:360px){[class*="st-key-mh_grid_"]{grid-template-columns:1fr}}
"""


def now_hint(now):
    """지금 시각에 맞는 추천 한 줄 (공휴일은 반영하지 않습니다). 반환: (문구, 추천 파일)."""
    mins = now.hour * 60 + now.minute

    if now.weekday() >= 5:
        return "주말이에요. 한 주를 돌아보려면 주간 정리를 열어 보세요.", "weekly.py"

    if mins < 9 * 60:
        return "장 시작 전이에요. 장전 시황을 준비할 시간입니다.", "premarket.py"

    if mins < 15 * 60 + 30:
        return "지금은 장중이에요. 장전 시황과 지면을 확인해 보세요.", "paper.py"

    if now.weekday() == 4:
        return "금요일 장 마감 후예요. 오후 시황 뒤에 주간 정리까지 이어서 보세요.", "afternoon.py"

    return "장이 마감됐어요. 오후 시황을 정리할 시간입니다.", "afternoon.py"


def render():
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)
    inject_css()
    now = datetime.datetime.now(KST)
    hint, rec = now_hint(now)

    st.markdown(
        f'<div class="mh-top"><div class="mh-t">MTNW 시황</div><span>{now.month}월 {now.day}일 {WEEK[now.weekday()]}요일 · {now.strftime("%H:%M")}</span></div>'
        f'<div class="mh-now"><b>지금 추천</b><br>{hint}</div>',
        unsafe_allow_html=True,
    )

    groups = []

    for card in mobile_shell.CARDS:
        if card[4] not in groups:
            groups.append(card[4])

    for group in groups:
        st.markdown(f'<div class="mh-sec">{group}</div>', unsafe_allow_html=True)

        with st.container(key=f"mh_grid_{groups.index(group)}"):
            for file, name, icon, desc, g in mobile_shell.CARDS:
                if g != group:
                    continue

                with st.container(key=f"mhc_{file.split('.')[0]}" + ("_rec" if file == rec else "")):
                    st.page_link(file, label=name, icon=icon, use_container_width=True)
                    st.caption(desc)

    st.caption("PC 화면으로 보려면 브라우저 메뉴의 '데스크톱 사이트'를 켜세요.")


render()
