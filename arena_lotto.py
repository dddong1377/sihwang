"""MTNW 로또 (상점 탭 안의 '🎟 로또').

- 일일 로또: 매일 20:00 추첨 / 주간 로또: 매주 토요일 20:00 추첨. 20:00 이후 등록하면 다음 회차예요.
- 추첨은 서버가 무작위로 뽑아요(번호 6개 + 보너스). 앱이 켜져 있을 때 밀린 회차를 한꺼번에 처리해요.
- 당첨금은 계좌의 '관리자 조정'(arena_wallet 의 adjust) 항목으로 적립돼요. → 시즌 잔고에 바로 더해져요.
- 월간 한도: 일일+주간 합쳐 한 달에 3번까지만 당첨돼요. 정규 당첨자가 없으면 한도가 남은 참여자 중 1명이 '행운 당첨'이에요.
- 저장 위치: data["lotto"] = {"entries": {"daily:2026-12-10": {닉키: {...}}}, "draws": {"daily:2026-12-09": {...}}}
"""

import datetime
import random
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
DRAW_HOUR = 20
MAX_GAMES = 5
MONTH_LIMIT = 3
KINDS = {"daily": "일일 로또", "weekly": "주간 로또"}
PRIZES = {"daily": [100_000, 30_000, 10_000, 3_000, 500], "weekly": [1_000_000, 300_000, 100_000, 30_000, 5_000]}
LUCKY = {"daily": 3_000, "weekly": 30_000}   # 행운 당첨 지급액 (정규 4등과 같게)
_DIR = Path(__file__).resolve().parent / "arena_lotto_pick"
_rng = random.SystemRandom()


# ---------------------------------------------------------------
# 회차 계산
# ---------------------------------------------------------------

def draw_time(kind, rid):
    day = datetime.date.fromisoformat(rid)

    return datetime.datetime(day.year, day.month, day.day, DRAW_HOUR, 0, tzinfo=KST)


def next_round(kind, now):
    """지금 등록하면 들어가는 회차 (회차 id = 추첨 날짜)."""

    day = now.date()

    if kind == "weekly":
        day += datetime.timedelta(days=(5 - day.weekday()) % 7)

    if now >= draw_time(kind, day.isoformat()):
        day += datetime.timedelta(days=7 if kind == "weekly" else 1)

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

        if len(nums) != 6 or len(set(nums)) != 6 or nums[0] < 1 or nums[-1] > 45:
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
        return False, "번호가 올바르지 않아요. (게임당 1~45 중 6개, 최대 5게임)"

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
        nums = sorted(rng.sample(range(1, 46), 6))
        bonus = rng.choice([n for n in range(1, 46) if n not in nums])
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

        if not found and eligible:
            pick = rng.choice(eligible)
            found = [{"key": pick, "nick": ents[pick]["nick"], "rank": 0, "prize": LUCKY[kind]}]
            method = "lucky"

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
        f'일일: 매일 {DRAW_HOUR}시 추첨 · 주간: 매주 토요일 {DRAW_HOUR}시 추첨 · 일일+주간 합쳐 <b>월 {MONTH_LIMIT}회</b>까지만 당첨돼요. '
        '정규 당첨자가 없으면 한도가 남은 참여자 중 1명이 <b>행운 당첨</b>으로 뽑혀요.</div>',
        unsafe_allow_html=True,
    )
    comp = _component()
    tabs = st.tabs(["☀ 일일 로또", "▦ 주간 로또", "📜 결과·내 기록", "🏛 동행복권"])

    for tab, kind in zip(tabs[:2], ("daily", "weekly")):
        with tab:
            rid = next_round(kind, now)
            mine = ((box.get("entries") or {}).get(f"{kind}:{rid}") or {}).get(key)
            prizes = PRIZES[kind]
            st.markdown(
                f"**{KINDS[kind]}** · 다음 추첨 {rid[5:].replace('-', '/')} {DRAW_HOUR}:00 · 참여자 {len((box.get('entries') or {}).get(f'{kind}:{rid}') or {})}명<br>"
                + " · ".join(f"{i + 1}등 {p:,}원" for i, p in enumerate(prizes)),
                unsafe_allow_html=True,
            )

            if comp is None:
                st.error("로또 화면 파일(arena_lotto_pick/index.html)을 찾지 못했어요. 폴더째 올려 주세요.")
                continue

            ev = comp(
                kind=kind, rid=rid, mine=(mine or {}).get("games"), mine_mode=(mine or {}).get("mode"),
                label=KINDS[kind], key=f"lotto_{kind}", default=None,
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

    with tabs[2]:
        _render_results(data, key, st)

    with tabs[3]:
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
# 동행복권 공식 당첨번호 (로또 6/45 · 연금복권 720+)
# ---------------------------------------------------------------

_LATEST = [None]


def _latest(dhl, today):
    return _LATEST[0](today) if _LATEST[0] else dhl.latest_estimate(today)


def _official_cache():
    import streamlit as st

    import arena_dhl as dhl

    @st.cache_data(ttl=600, show_spinner=False)
    def lotto(n):
        return dhl.lotto(n)

    @st.cache_data(ttl=600, show_spinner=False)
    def latest(today):
        return dhl.latest_round(today)

    @st.cache_data(ttl=600, show_spinner=False)
    def pension():
        return dhl.pension()

    _LATEST[0] = latest

    return dhl, lotto, pension


def _render_official(st, now):
    dhl, lotto, pension = _official_cache()
    kind = st.radio("복권", ["로또 6/45", "연금복권 720+"], horizontal=True, key="dhl_kind", label_visibility="collapsed")

    if kind == "로또 6/45":
        latest = _latest(dhl, now.date())
        n = int(st.number_input("조회 회차", min_value=1, max_value=latest + 1, value=latest, step=1, key="dhl_round"))
        row, note, raw = lotto(n)

        if row:
            mine = ""
            st.markdown(
                f'<div style="border:1px solid #2f2f36;border-radius:14px;background:#141417;padding:12px">'
                f'<div style="font-size:13px;color:#9e9ea6">제 {row["round"]}회 · {row["date"]}</div>'
                f'<div style="margin:8px 0">{_balls(row["nums"], row["bonus"])}</div>'
                '<div style="font-size:11.5px;color:#9e9ea6">파란색: 당첨번호 · 보라색: 보너스 번호</div></div>',
                unsafe_allow_html=True,
            )

            if row["prize"]:
                body = "".join(
                    f'<tr><td style="padding:5px 8px">{rank}등</td><td style="padding:5px 8px;text-align:right">{(v["count"] if v["count"] is not None else 0):,}명</td>'
                    f'<td style="padding:5px 8px;text-align:right">{(v["amount"] or 0):,}원</td></tr>' for rank, v in sorted(row["prize"].items())
                )
                st.markdown(
                    '<table style="width:100%;border-collapse:collapse;font-size:13px;color:#e9e9ee;margin-top:8px"><thead><tr style="color:#9e9ea6"><th style="text-align:left;padding:5px 8px">등수</th>'
                    f'<th style="text-align:right;padding:5px 8px">당첨자</th><th style="text-align:right;padding:5px 8px">1인당 당첨금</th></tr></thead><tbody>{body}</tbody></table>',
                    unsafe_allow_html=True,
                )
        else:
            st.warning(f"{n}회 당첨번호를 불러오지 못했어요. ({note or '알 수 없는 오류'})")
            st.caption("동행복권이 이 앱 서버의 접속을 막았거나 아직 집계 전일 수 있어요. 잠시 뒤 다시 시도해 주세요.")

        if raw and st.toggle("원본 응답 보기", key="dhl_raw1"):
            st.code(raw, language="json")

        st.caption("출처: 동행복권 공식 사이트. 이 앱의 MTNW 로또와는 별개의 실제 복권 번호예요.")
        return

    rows, note, raw = pension()

    if not rows:
        st.warning(f"연금복권 720+ 결과를 불러오지 못했어요. ({note or '알 수 없는 오류'})")
        st.caption("동행복권이 이 앱 서버의 접속을 막았을 수 있어요.")
    else:
        if note:
            st.caption(note)

        rounds = [r["round"] for r in rows]
        pick = st.selectbox("회차", rounds, key="dhl_pround", format_func=lambda r: f"제 {r}회")
        g = next(r for r in rows if r["round"] == pick)
        lines = "".join(
            f'<div style="padding:6px 0;border-top:1px solid #26262c;font-size:14px;color:#e9e9ee"><b style="color:#ffd166">{(a + "등") if a.isdigit() else a or "당첨"}</b> '
            f'{(b + "조 ") if b else ""}<span style="font-weight:900;letter-spacing:2px">{c}</span></div>' for a, b, c in g["rows"]
        )
        st.markdown(
            f'<div style="border:1px solid #2f2f36;border-radius:14px;background:#141417;padding:12px"><div style="font-size:13px;color:#9e9ea6">제 {g["round"]}회 {g["date"]}</div>{lines}</div>',
            unsafe_allow_html=True,
        )

    if raw and st.toggle("원본 응답 보기", key="dhl_raw2"):
        st.code(raw, language="json")

    st.caption("출처: 동행복권 공식 사이트(연금복권 720+). 등수·번호 표시는 응답 형식에 따라 달라질 수 있어요.")
