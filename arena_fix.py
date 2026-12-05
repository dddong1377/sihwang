"""arena.py 관리자 탭에 붙이는 판정 점검·수정 도구.

① 종가 확인: 토스(원래 종가)와 네이버 금융 값을 나란히 보여 줍니다.
② 판정 초기화 후 다시 판정: 쓸 종가 출처를 골라 처음부터 다시 판정합니다.
③ 등락률 직접 입력: 증권사 앱의 실제 등락률을 넣어 한 대결의 승패를 바로잡습니다.

저장소(arena_store)와 규칙(arena_logic)은 건드리지 않고, 기존 함수만 사용합니다.
"""

import datetime

import streamlit as st

SOURCES = {
    "자동 (당일은 공식 등락률, 아니면 토스 원래 종가 + 네이버 대조)": "auto",
    "네이버 금융 종가만": "naver",
    "토스 원래 종가만 (대조 없이)": "toss",
}


COMPARE_CSS = (
    "<style>"
    ".fxw{margin:6px 0 12px}"
    ".fxt{width:100%;border-collapse:collapse;font-size:13.5px}"
    ".fxt th,.fxt td{border:1px solid rgba(128,128,128,.35);padding:6px 8px;text-align:left;vertical-align:top}"
    ".fxl{display:none;flex-direction:column;gap:8px}"
    ".fxc{border:1px solid rgba(128,128,128,.4);border-radius:14px;padding:10px 12px}"
    ".fxc .h{display:flex;justify-content:space-between;gap:8px;font-weight:800;font-size:15px}"
    ".fxc .h em{font-style:normal;font-size:12px;opacity:.65;margin-right:6px}"
    ".fxc .ok{color:#16a34a;font-size:12px;font-weight:800;white-space:nowrap}"
    ".fxc .bad{color:#d97706;font-size:12px;font-weight:800;white-space:nowrap}"
    ".fxc .r{display:grid;grid-template-columns:46px minmax(0,1fr) auto;gap:6px;margin-top:6px;font-size:13px}"
    ".fxc .r b{opacity:.65;font-weight:700}.fxc .r i{font-style:normal;font-weight:800}"
    ".fxc .r span{overflow-wrap:anywhere}"
    "@media (max-width:700px){.fxt{display:none}.fxl{display:flex}}"
    "</style>"
)


def compare_html(rows):
    """종가 비교 결과: 넓은 화면은 표, 좁은 화면(휴대폰)은 종목별 카드. (기기 판별 없이 화면 너비로 바뀜)"""

    import html as _h

    def e(value):
        return _h.escape(str(value if value is not None else ""))

    heads = ["대결", "종목", "토스 종가", "토스 등락률", "네이버 종가", "네이버 등락률", "대조", "공식(앱 기준)"]
    table = "<table class='fxt'><tr>" + "".join(f"<th>{h}</th>" for h in heads) + "</tr>"
    cards = []

    for row in rows:
        table += "<tr>" + "".join(f"<td>{e(row.get(h, ''))}</td>" for h in heads) + "</tr>"
        diff = str(row.get("대조", "-"))
        flag = "" if diff == "-" else f"<span class='{'ok' if diff == '일치' else 'bad'}'>{e(diff)}</span>"
        official = str(row.get("공식(앱 기준)", "") or "")
        off_html = "" if (not official or official.startswith("- (")) else f"<div class='r'><b>공식</b><span>{e(official)}</span><i></i></div>"
        cards.append(
            f"<div class='fxc'><div class='h'><span><em>대결 {e(row.get('대결'))}</em>{e(row.get('종목'))}</span>{flag}</div>"
            f"<div class='r'><b>토스</b><span>{e(row.get('토스 종가'))}</span><i>{e(row.get('토스 등락률'))}</i></div>"
            f"<div class='r'><b>네이버</b><span>{e(row.get('네이버 종가'))}</span><i>{e(row.get('네이버 등락률'))}</i></div>"
            f"{off_html}</div>"
        )

    return COMPARE_CSS + "<div class='fxw'>" + table + "</table><div class='fxl'>" + "".join(cards) + "</div></div>"



def _pct(logic, closes, day):
    if not closes:
        return None

    return logic.day_return(closes, day)


def _show(value):
    return "-" if value is None else f"{value:+.2f}%"


def render_fix_tools(store, logic, prices, now_kst, day_text, judge_pending):
    st.markdown("#### 🛠 판정 점검 · 수정")

    data = store.load()
    keys = sorted(data["rounds"], reverse=True)[:14]

    if not keys:
        st.caption("아직 대결 기록이 없습니다.")
        return

    key = st.selectbox("대결일", keys, key="fix_day")
    rec = data["rounds"][key]
    day = datetime.date.fromisoformat(key)
    state_name = rec.get("state", "open")

    st.caption(f"{day_text(day)} · 상태: {state_name}" + (f" · 판정 출처: {rec['source']}" if rec.get("source") else ""))

    # -----------------------------------------------------------
    # ① 종가 확인 (토스 vs 네이버)
    # -----------------------------------------------------------
    st.markdown("**① 종가 데이터 확인**")
    st.caption("토스(수정주가 아닌 원래 종가)와 네이버 금융에서 지금 받아온 값을 비교합니다. 증권사 앱의 등락률과도 맞춰 보세요.")

    if st.button("종가 데이터 불러와서 비교", key="fix_check"):
        rows = []

        for index, match in enumerate(rec["matches"]):
            for side in ("a", "b"):
                symbol = match[side]["symbol"]
                toss_pct = naver_pct = None
                toss_text = naver_text = ""

                try:
                    toss_closes = prices.closes_toss(symbol)
                    toss_pct = _pct(logic, toss_closes, day)
                    recent = sorted(toss_closes, key=lambda c: c[0])[-2:]
                    toss_text = " / ".join(f"{d.month}/{d.day} {c:,.0f}" for d, c in recent)
                except Exception as error:
                    toss_text = f"오류: {str(error)[:60]}"

                try:
                    naver_closes = prices.closes_naver(symbol)
                    naver_pct = _pct(logic, naver_closes, day)
                    recent = sorted(naver_closes, key=lambda c: c[0])[-2:]
                    naver_text = " / ".join(f"{d.month}/{d.day} {c:,.0f}" for d, c in recent)
                except Exception as error:
                    naver_text = f"오류: {str(error)[:60]}"

                official_text = ""

                if day == now_kst().date():
                    try:
                        off = prices.official_day(symbol, day)
                        official_text = (
                            f"{off['pct']:+.2f}% (기준가 {off['base']:,.0f} → 종가 {off['close']:,.0f}) {off['source']}"
                            if off["status"] == "ok" else f"{off['status']}: {off['note']}"
                        )
                    except Exception as error:
                        official_text = f"오류: {str(error)[:60]}"

                if toss_pct is not None and naver_pct is not None:
                    diff = "일치" if abs(toss_pct - naver_pct) <= 0.3 else f"차이 {abs(toss_pct - naver_pct):.2f}%p ⚠️"
                else:
                    diff = "-"

                rows.append({
                    "대결": index + 1,
                    "종목": match[side]["name"],
                    "토스 종가": toss_text,
                    "토스 등락률": _show(toss_pct),
                    "네이버 종가": naver_text,
                    "네이버 등락률": _show(naver_pct),
                    "대조": diff,
                    "공식(앱 기준)": official_text or "- (당일만 조회)",
                })

        st.markdown(compare_html(rows), unsafe_allow_html=True)

    # -----------------------------------------------------------
    # ② 처음부터 다시 판정
    # -----------------------------------------------------------
    st.markdown("**② 판정 초기화 후 다시 판정**")
    st.caption("이 날짜의 결과를 지우고, 고른 출처의 종가로 다시 판정합니다. 투표 기록은 그대로 유지돼요.")

    label = st.selectbox("판정에 쓸 종가", list(SOURCES), key=f"fix_source_{key}")

    if st.button("판정 초기화 후 다시 판정", key="fix_rejudge"):
        def mutate_reset(d):
            target = d["rounds"].get(key)

            if target:
                target["state"] = "open"
                target["results"] = []
                target["note"] = ""
                target.pop("judged_at", None)
                target.pop("source", None)
                target.pop("fixed_at", None)

        try:
            store.update(mutate_reset)
        except Exception as error:
            st.error(f"저장 실패: {str(error)[:150]}")
        else:
            message = judge_pending(force=True, source=SOURCES[label])

            if message:
                st.warning(message)
            else:
                st.success("다시 판정했습니다. 다른 탭을 누르면 결과가 반영됩니다.")

    # -----------------------------------------------------------
    # ③ 등락률 직접 입력
    # -----------------------------------------------------------
    st.markdown("**③ 등락률 직접 입력**")

    if state_name != "judged" or not rec.get("results"):
        st.caption("판정이 끝난 라운드에서만 쓸 수 있어요.")
        return

    count = len(rec["results"])
    number = st.selectbox("대결 번호", list(range(1, count + 1)), key=f"fix_no_{key}")
    index = number - 1
    match = rec["matches"][index]
    current = rec["results"][index]

    col_a, col_b = st.columns(2)

    a_value = col_a.number_input(
        f"{match['a']['name']} 등락률(%)",
        value=float(current.get("a_pct") or 0.0),
        step=0.01,
        format="%.2f",
        key=f"fix_a_{key}_{index}",
    )
    b_value = col_b.number_input(
        f"{match['b']['name']} 등락률(%)",
        value=float(current.get("b_pct") or 0.0),
        step=0.01,
        format="%.2f",
        key=f"fix_b_{key}_{index}",
    )

    if st.button("이 값으로 수정", key=f"fix_apply_{key}_{index}"):
        a_pct = round(a_value, 2)
        b_pct = round(b_value, 2)

        if abs(a_pct - b_pct) < logic.DRAW_EPS:
            winner = "draw"
        else:
            winner = "a" if a_pct > b_pct else "b"

        def mutate_fix(d):
            target = d["rounds"].get(key)

            if not target or target.get("state") != "judged":
                return "판정이 끝난 라운드가 아니라 수정하지 못했습니다."

            if index >= len(target["results"]):
                return "대결 번호를 찾지 못했습니다."

            target["results"][index] = {
                "a_pct": a_pct,
                "b_pct": b_pct,
                "winner": winner,
                "manual": True,
            }
            target["note"] = "관리자가 일부 대결의 등락률을 직접 수정했습니다."
            target["fixed_at"] = now_kst().isoformat()

            return ""

        try:
            problem = store.update(mutate_fix)
        except Exception as error:
            problem = f"저장 실패: {str(error)[:150]}"

        if problem:
            st.error(problem)
        else:
            label_name = {"a": match["a"]["name"], "b": match["b"]["name"], "draw": "무승부"}[winner]
            st.success(f"대결 {number} 수정 완료 · 승자: {label_name}. 다른 탭을 누르면 결과가 반영됩니다.")
