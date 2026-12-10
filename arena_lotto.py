"""MTNW 로또 (상점 탭 안의 '🎟 로또').

- 일일 로또: 평일(월~금) 16:30 추첨 / 주간 로또: 매주 금요일 16:30 추첨. 추첨 시각 이후 등록하면 다음 회차예요.
- 번호는 1~35 중 6개 (실제 6/45보다 1등 확률이 약 5배 높지만 여전히 162만 분의 1).
- 추첨은 서버가 무작위로 뽑아요(번호 6개 + 보너스). 앱이 켜져 있을 때 밀린 회차를 한꺼번에 처리해요.
- 당첨금은 계좌의 '관리자 조정'(arena_wallet 의 adjust) 항목으로 적립돼요. → 시즌 잔고에 바로 더해져요.
- 월간 한도: 일일+주간 합쳐 한 달에 3번까지만 당첨돼요. (정규 당첨자가 없으면 그냥 당첨자 없음)
- 저장 위치: data["lotto"] = {"entries": {"daily:2026-12-10": {닉키: {...}}}, "draws": {"daily:2026-12-09": {...}}}
"""

import datetime
import random
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
DRAW_HOUR = 16
DRAW_MIN = 30
NUM_MAX = 35   # 번호 범위 1~NUM_MAX
MAX_GAMES = 5
MONTH_LIMIT = 3
KINDS = {"daily": "일일 로또", "weekly": "주간 로또"}
PRIZES = {"daily": [100_000, 30_000, 10_000, 3_000, 500], "weekly": [1_000_000, 300_000, 100_000, 30_000, 5_000]}
_DIR = Path(__file__).resolve().parent / "arena_lotto_pick"
_rng = random.SystemRandom()


# ---------------------------------------------------------------
# 회차 계산
# ---------------------------------------------------------------

def draw_time(kind, rid):
    day = datetime.date.fromisoformat(rid)

    return datetime.datetime(day.year, day.month, day.day, DRAW_HOUR, DRAW_MIN, tzinfo=KST)


def next_round(kind, now):
    """지금 등록하면 들어가는 회차 (회차 id = 추첨 날짜). 일일=평일, 주간=금요일."""

    day = now.date()

    if kind == "weekly":
        day += datetime.timedelta(days=(4 - day.weekday()) % 7)

        if now >= draw_time(kind, day.isoformat()):
            day += datetime.timedelta(days=7)
    else:
        if now >= draw_time(kind, day.isoformat()):
            day += datetime.timedelta(days=1)

        while day.weekday() >= 5:
            day += datetime.timedelta(days=1)

    return day.isoformat()


def rank_of(game, nums, bonus):
    hit = len(set(game) & set(nums))

    if hit == 6:
        return 1

    if hit == 5:
        return 2 if bonus in game else 3

    return 4 if hit == 4 else 5 if hit == 3 else 0


def valid_games(games):
    if not isinstance(games, list) or not 1 <= len(games) <= MAX_GAMES:
        return None

    out = []

    for game in games:
        try:
            nums = sorted(int(n) for n in game)
        except (TypeError, ValueError):
            return None

        if len(nums) != 6 or len(set(nums)) != 6 or nums[0] < 1 or nums[-1] > NUM_MAX:
            return None

        out.append(nums)

    return out


# ---------------------------------------------------------------
# 등록 · 추첨 (저장 직전에 다시 읽는 store.update 안에서 실행)
# ---------------------------------------------------------------

def _box(data):
    box = data.setdefault("lotto", {})

    if not isinstance(box.get("entries"), dict):
        box["entries"] = {}

    if not isinstance(box.get("draws"), dict):
        box["draws"] = {}

    return box


def register(data, key, nick, kind, rid, games, mode, now):
    """(성공 여부, 안내). 한 회차에 한 번만 등록할 수 있어요."""

    if kind not in KINDS:
        return False, "알 수 없는 로또예요."

    games = valid_games(games)

    if games is None:
        return False, f"번호가 올바르지 않아요. (게임당 1~{NUM_MAX} 중 6개, 최대 5게임)"

    if rid != next_round(kind, now):
        return False, "이 회차는 이미 마감됐어요. 화면을 새로고침해 주세요."

    if key not in (data.get("users") or {}):
        return False, "회원 정보를 찾지 못했어요."

    box = _box(data)
    bucket = box["entries"].setdefault(f"{kind}:{rid}", {})

    if key in bucket:
        return False, "이미 이 회차에 참여했어요."

    bucket[key] = {"nick": nick, "games": games, "mode": "manual" if mode == "manual" else "auto", "at": now.isoformat(timespec="seconds")}

    return True, f"{KINDS[kind]} {rid[5:].replace('-', '/')} 회차 참여가 등록됐어요."


def due_rounds(data, now):
    box = (data.get("lotto") or {})
    draws = box.get("draws") or {}

    return sorted(ek for ek in (box.get("entries") or {}) if ek not in draws and now >= draw_time(*_split(ek)))


def _split(ek):
    kind, rid = ek.split(":", 1)

    return kind, rid


def _wins_in_month(box, month):
    count = {}

    for ek, rec in box["draws"].items():
        if ek.split(":", 1)[1][:7] != month:
            continue

        for w in rec.get("winners", []):
            count[w["key"]] = count.get(w["key"], 0) + 1

    return count


def settle(data, now, rng=None):
    """추첨 시각이 지난 회차를 모두 추첨하고 당첨금을 적립합니다. 처리한 회차 수를 돌려줍니다."""

    rng = rng or _rng
    box = _box(data)
    done = 0

    for ek in due_rounds(data, now):
        kind, rid = _split(ek)
        nums = sorted(rng.sample(range(1, NUM_MAX + 1), 6))
        bonus = rng.choice([n for n in range(1, NUM_MAX + 1) if n not in nums])
        ents = box["entries"][ek]
        month = rid[:7]
        wins = _wins_in_month(box, month)
        eligible = sorted(k for k in ents if wins.get(k, 0) < MONTH_LIMIT)
        found = []

        for k in eligible:
            ranks = [r for r in (rank_of(g, nums, bonus) for g in ents[k]["games"]) if r]

            if ranks:
                found.append({"key": k, "nick": ents[k]["nick"], "rank": min(ranks), "prize": PRIZES[kind][min(ranks) - 1]})

        method = "regular"

        for w in found:
            entry = data.setdefault("shop", {}).setdefault(w["key"], {})
            entry.setdefault("adjust", []).append({
                "at": now.isoformat(timespec="seconds"), "amount": int(w["prize"]), "month": month,
                "note": f"로또 {KINDS[kind]} {rid[5:].replace('-', '/')} " + (f"{w['rank']}등" if w["rank"] else "행운 당첨"),
            })

        box["draws"][ek] = {
            "nums": nums, "bonus": bonus, "at": now.isoformat(timespec="seconds"), "method": method,
            "players": len(ents), "winners": found,
        }
        done += 1

    return done


# ---------------------------------------------------------------
# 화면
# ---------------------------------------------------------------

def _balls(nums, bonus=None, mine=None):
    mine = set(mine or [])
    html = "".join(
        f'<span style="display:inline-grid;place-items:center;width:34px;height:34px;border-radius:50%;margin:2px;font-weight:900;font-size:14px;'
        f'color:#fff;background:{"#e0527a" if n in mine else "#315f91"}">{n}</span>' for n in nums
    )

    if bonus:
        html += f'<span style="margin:0 4px;color:#9e9ea6">+</span><span style="display:inline-grid;place-items:center;width:34px;height:34px;border-radius:50%;font-weight:900;font-size:14px;color:#fff;background:#8a5ad6">{bonus}</span>'

    return html


def _component():
    import streamlit.components.v1 as components

    if not (_DIR / "index.html").is_file():
        return None

    return components.declare_component("arena_lotto_pick", path=str(_DIR))


def render(data, nick, now=None):
    import streamlit as st

    import arena_store as store

    now = now or datetime.datetime.now(KST)

    if not nick:
        st.info("로그인하면 로또에 참여할 수 있어요. (상단 로그인 · 닉네임 등록)")
        return

    key = store.nick_key(nick)
    box = data.get("lotto") or {}
    st.markdown(
        '<div style="padding:10px 12px;border:1px solid #2f2f36;border-radius:14px;background:#141417;font-size:13px;color:#c8c8ce;line-height:1.6">'
        '🎟 <b>MTNW 로또</b> · 무료 참여 · 당첨금은 내 계좌 잔고에 바로 더해져요.<br>'
        f'일일: 평일 {DRAW_HOUR}:{DRAW_MIN:02d} 추첨 · 주간: 매주 금요일 {DRAW_HOUR}:{DRAW_MIN:02d} 추첨 · 번호 1~{NUM_MAX} 중 6개 · '
        f'일일+주간 합쳐 <b>월 {MONTH_LIMIT}회</b>까지만 당첨돼요.</div>',
        unsafe_allow_html=True,
    )
    view = st.radio("로또 화면", ["☀ 일일", "▦ 주간", "📜 결과·내 기록", "🏛 동행복권"], horizontal=True, key="lotto_view", label_visibility="collapsed")

    if view in ("☀ 일일", "▦ 주간"):
        kind = "daily" if view == "☀ 일일" else "weekly"
        comp = _component()
        rid = next_round(kind, now)
        mine = ((box.get("entries") or {}).get(f"{kind}:{rid}") or {}).get(key)
        prizes = PRIZES[kind]
        st.markdown(
            f"**{KINDS[kind]}** · 다음 추첨 {rid[5:].replace('-', '/')} {DRAW_HOUR}:{DRAW_MIN:02d} · 참여자 {len((box.get('entries') or {}).get(f'{kind}:{rid}') or {})}명<br>"
            + " · ".join(f"{i + 1}등 {p:,}원" for i, p in enumerate(prizes)),
            unsafe_allow_html=True,
        )

        if comp is None:
            st.error("로또 화면 파일(arena_lotto_pick/index.html)을 찾지 못했어요. 폴더째 올려 주세요.")
            return

        ev = comp(
            kind=kind, rid=rid, mine=(mine or {}).get("games"), mine_mode=(mine or {}).get("mode"),
            label=KINDS[kind], maxn=NUM_MAX, key=f"lotto_{kind}", default=None,
        )
        done = st.session_state.setdefault("lotto_done", set())

        if ev and ev.get("id") and ev["id"] not in done and not mine:
            done.add(ev["id"])
            result = {}

            def mutate(d):
                ok, msg = register(d, key, nick, ev.get("kind"), ev.get("rid"), ev.get("games"), ev.get("mode"), datetime.datetime.now(KST))
                result["ok"], result["msg"] = ok, msg

            try:
                store.update(mutate)
            except Exception as error:
                result = {"ok": False, "msg": f"저장 실패: {str(error)[:100]}"}

            (st.success if result["ok"] else st.error)(result["msg"])

            if result["ok"]:
                st.rerun()
    elif view == "📜 결과·내 기록":
        _render_results(data, key, st)
    else:
        try:
            _render_official(st, now)
        except Exception as error:
            st.error(f"동행복권 화면을 불러오지 못했어요: {str(error)[:120]}")


def _render_results(data, key, st):
    box = data.get("lotto") or {}
    draws = box.get("draws") or {}

    if not draws:
        st.caption("아직 추첨한 회차가 없어요. 첫 추첨이 끝나면 여기에 결과가 나와요.")
    else:
        for kind in KINDS:
            rows = sorted(((ek, r) for ek, r in draws.items() if ek.startswith(kind + ":")), reverse=True)[:3]

            if not rows:
                continue

            st.markdown(f"##### {KINDS[kind]} 최근 결과")

            for ek, rec in rows:
                rid = ek.split(":", 1)[1]
                ents = (box.get("entries") or {}).get(ek) or {}
                games = (ents.get(key) or {}).get("games") or []
                mine_best = [rank_of(g, rec["nums"], rec["bonus"]) for g in games]
                tag = ""

                if games:
                    ranked = [r for r in mine_best if r]
                    mine_win = next((w for w in rec["winners"] if w["key"] == key), None)
                    if mine_win and mine_win["rank"]:
                        tag = f"🎉 {mine_win['rank']}등 {mine_win['prize']:,}원 적립"
                    elif mine_win:
                        tag = f"🍀 행운 당첨! {mine_win['prize']:,}원 적립"
                    elif ranked:
                        tag = "당첨 조건은 맞았지만 월 한도(3회)로 지급되지 않았어요"
                    else:
                        tag = "아쉽게도 낙첨"

                st.markdown(
                    f'<div style="border:1px solid #2f2f36;border-radius:14px;background:#141417;padding:10px 12px;margin:6px 0">'
                    f'<div style="font-size:12px;color:#9e9ea6">{rid[5:].replace("-", "/")} 회차 · 참여 {rec.get("players", 0)}명</div>'
                    f'<div style="margin:6px 0">{_balls(rec["nums"], rec["bonus"])}</div>'
                    + "".join(
                        f'<div style="font-size:12.5px;color:#c8c8ce">{"🍀 행운" if w["rank"] == 0 else str(w["rank"]) + "등"} · {w["nick"]} · {w["prize"]:,}원</div>' for w in rec["winners"]
                    )
                    + ('<div style="font-size:12.5px;color:#9e9ea6">당첨자 없음</div>' if not rec["winners"] else "")
                    + (f'<div style="margin-top:6px;font-weight:800;color:#fff">내 결과: {tag}</div>' if tag else "")
                    + "</div>",
                    unsafe_allow_html=True,
                )

                for i, g in enumerate(games):
                    st.markdown(f'<div style="font-size:12px;color:#9e9ea6">내 {chr(65 + i)}게임 {_balls(g, None, set(g) & set(rec["nums"]))}</div>', unsafe_allow_html=True)

    if st.session_state.get("arena_admin"):
        with st.expander("🔧 관리자: 로또 현황"):
            st.write({"추첨 대기 회차": due_rounds(data, datetime.datetime.now(KST)), "등록된 회차": sorted((box.get("entries") or {}).keys())[-10:]})
            st.caption("추첨은 앱이 켜져 있을 때 자동으로 처리돼요. 번호는 서버가 무작위로 뽑아요.")


# ---------------------------------------------------------------
# 동행복권 공식 당첨번호: 로또 6/45 · 연금복권 720+ 를 카드 두 장으로 한 화면에
# ---------------------------------------------------------------

_BALL = [(10, "#e09b00"), (20, "#0a64c8"), (30, "#d94040"), (40, "#707482"), (45, "#2f9e44")]
_DIGIT = ["#e5531e", "#f08c00", "#f5c000", "#2a9fe0", "#9a6fd6", "#aaaaaf"]


def _lotto_ball(n):
    color = next(c for top, c in _BALL if n <= top)

    return (f'<span style="display:inline-grid;place-items:center;width:34px;height:34px;border-radius:50%;margin:2px;font-weight:900;font-size:14px;color:#fff;background:{color}">{n}</span>')


def _digit_ball(d, i):
    return (f'<span style="display:inline-grid;place-items:center;width:32px;height:32px;border-radius:50%;margin:2px;font-weight:900;font-size:15px;'
            f'color:#e9e9ee;border:3px solid {_DIGIT[i % 6]};background:#101013">{d}</span>')


def _eok(value):
    return f"{value / 1e8:,.1f}억원"


def _nav(st, key, label_html, can_prev, can_next):
    """카드 위쪽: ‹ [회차·날짜] › . (이전=더 옛날 회차)"""

    left, mid, right = st.columns([1, 3, 1], vertical_alignment="center")
    prev = left.button("‹", key=f"{key}_prev", disabled=not can_prev, use_container_width=True)
    nxt = right.button("›", key=f"{key}_next", disabled=not can_next, use_container_width=True)
    mid.markdown(label_html, unsafe_allow_html=True)

    return prev, nxt


def _render_official(st, now):
    import arena_dhl as dhl

    today = now.date()
    latest = dhl.cached_latest(today)
    st.session_state.setdefault("dhl_lotto_n", latest)
    st.session_state.setdefault("dhl_pen_i", 0)
    n = min(max(1, st.session_state["dhl_lotto_n"]), latest + 1)
    rows, pnote, praw = dhl.cached_pension()
    pi = min(max(0, st.session_state["dhl_pen_i"]), max(0, len(rows) - 1))
    left, right = st.columns(2, gap="medium")

    with left:
        card_l = st.container(border=True)

    with right:
        card_r = st.container(border=True)

    # 이동 버튼은 카드 안에서 먼저 처리(누르면 번호만 바꾸고 다시 그려요)
    with card_l:
        st.markdown('<div style="text-align:center;font-size:20px;font-weight:900;color:#e9e9ee">Lotto <span style="color:#2f9e44">6/45</span></div>', unsafe_allow_html=True)
        row, note, raw = dhl.cached_lotto(n)
        title = f'<div style="text-align:center"><div style="font-size:17px;font-weight:800;color:#fff">{n}회</div><div style="font-size:12px;color:#9e9ea6">{(row or {}).get("date", "")}</div></div>'
        p, nx = _nav(st, "dhl_l", title, n > 1, n < latest)

        if p:
            st.session_state["dhl_lotto_n"] = n - 1
            st.rerun()

        if nx:
            st.session_state["dhl_lotto_n"] = n + 1
            st.rerun()

        if row:
            balls = "".join(_lotto_ball(x) for x in row["nums"]) + '<span style="margin:0 4px;color:#9e9ea6;font-size:20px">+</span>' + _lotto_ball(row["bonus"])
            first = row["prize"].get(1)
            big = ""

            if first and first["amount"]:
                total = (first["count"] or 0) * first["amount"]
                big = (f'<div style="text-align:center;margin-top:10px;font-size:11.5px;color:#9e9ea6">1등 당첨금</div>'
                       f'<div style="text-align:center;font-size:22px;font-weight:900;color:#fff">{_eok(total) if total else _eok(first["amount"])}'
                       f'<span style="font-size:12px;font-weight:600;color:#9e9ea6"> ({first["count"] or 0}명/{_eok(first["amount"])})</span></div>')

            st.markdown(f'<div style="text-align:center;margin:10px 0 2px">{balls}</div>{big}', unsafe_allow_html=True)

            if len(row["prize"]) > 1:
                with st.expander("등수별 당첨금"):
                    st.markdown(
                        "".join(f'<div style="display:flex;justify-content:space-between;font-size:13px;padding:3px 0;color:#e9e9ee"><span>{r}등</span><span>{(v["count"] or 0):,}명 · {(v["amount"] or 0):,}원</span></div>'
                                for r, v in sorted(row["prize"].items())),
                        unsafe_allow_html=True,
                    )
        else:
            st.warning("불러오지 못했어요.")
            st.caption(note or "알 수 없는 오류")

        st.link_button("추첨결과 상세", f"https://www.dhlottery.co.kr/lt645/result?ltEpsd={n}", use_container_width=True)

    with card_r:
        st.markdown('<div style="text-align:center;font-size:20px;font-weight:900;color:#e9e9ee">연금복권 <span style="color:#ec4899">720+</span></div>', unsafe_allow_html=True)

        if rows:
            g = rows[pi]
            title = f'<div style="text-align:center"><div style="font-size:17px;font-weight:800;color:#fff">{g["round"]}회</div><div style="font-size:12px;color:#9e9ea6">{g["date"]}</div></div>'
            p, nx = _nav(st, "dhl_p", title, pi < len(rows) - 1, pi > 0)

            if p:
                st.session_state["dhl_pen_i"] = pi + 1
                st.rerun()

            if nx:
                st.session_state["dhl_pen_i"] = pi - 1
                st.rerun()

            lines = ""

            for label, group, number in g["rows"]:
                name = f"{label}등" if str(label).isdigit() else label
                digits = "".join(_digit_ball(d, i) for i, d in enumerate(number))
                grp = (f'<span style="display:inline-grid;place-items:center;width:32px;height:32px;border-radius:50%;margin:2px;font-weight:900;font-size:14px;color:#cfcfd6;border:3px solid #6b6b73">{group}</span>'
                       '<span style="font-size:11px;color:#9e9ea6;margin:0 4px 0 1px">조</span>') if group else '<span style="font-size:11px;color:#9e9ea6;margin:0 6px">각조</span>'
                lines += f'<div style="display:flex;align-items:center;gap:6px;margin:6px 0"><span style="width:44px;font-size:12.5px;color:#c8c8ce">{name}</span>{grp}{digits}</div>'

            st.markdown(
                f'<div style="margin:10px 0 2px">{lines}</div>'
                '<div style="text-align:center;margin-top:10px;font-size:11.5px;color:#9e9ea6">1등 당첨금</div>'
                '<div style="text-align:center;font-size:20px;font-weight:900;color:#fff">월 700<span style="font-size:13px">만원</span> <span style="color:#9e9ea6">×</span> 20<span style="font-size:13px">년</span></div>',
                unsafe_allow_html=True,
            )
            st.link_button("추첨결과 상세", f"https://www.dhlottery.co.kr/pt720/result?psltEpsd={g['round']}", use_container_width=True)

            if pnote:
                st.caption(pnote)
        else:
            st.warning("불러오지 못했어요.")
            st.caption(pnote or "알 수 없는 오류")

    st.caption("출처: 동행복권 공식 사이트(접속이 안 되면 공개 미러·외부 사이트로 대신 읽어요). 이 앱의 MTNW 로또와는 별개의 실제 복권 번호예요. 10분 동안 기억해 둬요.")

    if st.toggle("원본 응답 보기", key="dhl_raw"):
        st.code((raw or "") + "\n---\n" + (praw or ""), language="json")
