"""🃏 포커 화면 (직접 만든 Streamlit 컴포넌트: arena_poker/index.html).

칩은 모두 가상 점수예요. 계좌 잔고·랭킹과 연결되지 않고, 보유 칩은 이 브라우저에만 저장됩니다."""

from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

_POKER = components.declare_component("arena_poker", path=str(Path(__file__).parent / "arena_poker"))


def render(data=None, nick=None):
    st.caption("가상 칩으로 즐기는 무료 텍사스 홀덤이에요. 계좌 잔고와 무관하고 현금 가치가 없어요.")
    _POKER(key="poker", default=None)
