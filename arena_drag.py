"""드래그 트레이딩 차트 (직접 만든 Streamlit 컴포넌트, 빌드 없이 arena_drag_chart/index.html 을 씁니다).

화면(JS)이 손가락·마우스 움직임을 읽어 {id, dir('long'|'short'), t0(눌렀을 때 마지막 시세 시각)} 를 파이썬에 돌려줘요.
진입가는 화면이 보낸 값이 아니라 파이썬이 기록해 둔 시세(t0 시각)에서 찾고, 청산가는 그 순간 서버가 조회한 현재가를 써요.
"""

from pathlib import Path

import streamlit.components.v1 as components

_DIR = Path(__file__).parent / "arena_drag_chart"
_component = components.declare_component("arena_drag_chart", path=str(_DIR))


def drag_chart(candles, last, lev, margin, name, sub="", book=None, stats=None, marks=None, result=None, enabled=True, height=440, key=None):
    """candles: [[ms,시,고,저,종,거래량]..], last: [ms, 가격], book: {asks,bids}|None, marks: 내 청산 기록.
    반환: 마지막으로 보낸 드래그 결과 dict 또는 None (같은 값이 다시 올 수 있으니 id 로 중복을 거르세요)."""

    return _component(candles=candles, last=last, lev=lev, margin=margin, name=name, sub=sub, book=book, stats=stats or {}, marks=marks or [], result=result, enabled=enabled, height=height, key=key, default=None)
