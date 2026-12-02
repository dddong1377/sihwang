"""arena.py 관리자 탭에 붙이는 판정 점검·수정 도구.

① 종가 데이터 확인: 토스 일봉에서 받아온 최근 종가와 계산된 등락률을 보여 줍니다.
② 판정 초기화 후 다시 판정: 이미 확정된 라운드를 처음부터 다시 판정합니다.
③ 등락률 직접 입력: 증권사 앱의 실제 등락률을 넣어 한 대결의 승패를 바로잡습니다.

저장소(arena_store)와 규칙(arena_logic)은 건드리지 않고, 기존 함수만 사용합니다.
"""

import datetime

import streamlit as st


def render_fix_tools(store, logic, candle_closes, now_kst, day_text, judge_pending):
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

    st.caption(f"{day_text(day)} · 상태: {state_name}")

    # -----------------------------------------------------------
    # ① 종가 데이터 확인
    # -----------------------------------------------------------
    st.markdown("**① 종가 데이터 확인**")
    st.caption("시세를 지금 다시 불러와, 판정에 쓰이는 종가와 등락률을 보여 줍니다. 증권사 앱의 종가와 비교해 보세요.")

    if st.button("종가 데이터 불러와서 확인", key="fix_check"):
        rows = []

        try:
            for index, match in enumerate(rec["matches"]):
                for side in ("a", "b"):
                    symbol = match[side]["symbol"]
                    closes = list(candle_closes(symbol) or [])
                    pct, basis = logic.day_return_detail(closes, day)
                    recent = sorted(closes, key=lambda c: c[0])[-3:]

                    rows.append({
                        "대결": index + 1,
                        "종목": match[side]["name"],
                        "최근 종가": " / ".join(f"{d.month}/{d.day} {c:,.0f}" for d, c in recent) or "-",
                        "계산 등락률": "-" if pct is None else f"{pct:+.2f}%",
                    })
        except Exception as error:
            st.error(f"종가 확인 실패: {type(error).__name__}: {str(error)[:150]}")
        else:
            st.table(rows)

    # -----------------------------------------------------------
    # ② 처음부터 다시 판정
    # -----------------------------------------------------------
    st.markdown("**② 판정 초기화 후 다시 판정**")
    st.caption("이 날짜의 결과를 지우고 지금 받아오는 종가로 다시 판정합니다. 종가 데이터가 맞을 때만 쓰세요.")

    if st.button("판정 초기화 후 다시 판정", key="fix_rejudge"):
        def mutate_reset(d):
            target = d["rounds"].get(key)

            if target:
                target["state"] = "open"
                target["results"] = []
                target["note"] = ""
                target.pop("judged_at", None)

        try:
            store.update(mutate_reset)
        except Exception as error:
            st.error(f"저장 실패: {str(error)[:150]}")
        else:
            message = judge_pending(force=True)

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
            label = {"a": match["a"]["name"], "b": match["b"]["name"], "draw": "무승부"}[winner]
            st.success(f"대결 {number} 수정 완료 · 승자: {label}. 다른 탭을 누르면 결과가 반영됩니다.")
