"""MTNW 로또 (상점 탭 안의 '🎟 로또').

- 일일 로또: 평일(월~금) 16:30 추첨 / 주간 로또: 매주 금요일 16:30 추첨. 추첨 시각 이후 등록하면 다음 회차예요.
- 번호는 1~35 중 6개 (실제 6/45보다 1등 확률이 약 5배 높지만 여전히 162만 분의 1).
- 추첨은 서버가 무작위로 뽑아요(번호 6개 + 보너스). 앱이 켜져 있을 때 밀린 회차를 한꺼번에 처리해요.
- 당첨금은 계좌의 '관리자 조정'(arena_wallet 의 adjust) 항목으로 적립돼요. → 시즌 잔고에 바로 더해져요.
- 월 당첨 한도 없음. 번호가 맞으면 당첨, 아니면 낙첨이에요.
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
KINDS = {"daily": "일일 로또", "weekly": "주간 로또"}
PRIZES = {"daily": [500_000, 150_000, 50_000, 15_000, 2_500], "weekly": [10_000_000, 3_000_000, 1_000_000, 300_000, 50_000]}
PRICE = 1_000   # 1게임(1장) 값. 내 계좌 잔고에서 빠져요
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


def valid_games(games, nmax=None):
    nmax = nmax or NUM_MAX

    if not isinstance(games, list) or not 1 <= len(games) <= MAX_GAMES:
        return None

    out = []

    for game in games:
        try:
            nums = sorted(int(n) for n in game)
        except (TypeError, ValueError):
            return None

        if len(nums) != 6 or len(set(nums)) != 6 or nums[0] < 1 or nums[-1] > nmax:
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

    cost = PRICE * len(games)

    if _balance(data, key, now) < cost:
        return False, f"잔고가 부족해요. ({cost:,}원 필요)"

    _adjust(data, key, -cost, f"로또 구매 {KINDS[kind]} {rid[5:].replace('-', '/')} {len(games)}게임", now)
    bucket[key] = {"nick": nick, "games": games, "mode": "manual" if mode == "manual" else "auto", "at": now.isoformat(timespec="seconds"), "paid": cost}

    return True, f"{KINDS[kind]} {rid[5:].replace('-', '/')} 회차 참여가 등록됐어요. ({cost:,}원 차감)"


def _balance(data, key, now):
    import arena_wallet as wallet

    return wallet.season_account(data, key, now.year, now.month)["balance"]


def _adjust(data, key, amount, note, now):
    """계좌 조정 내역(+는 입금, -는 출금)을 남겨요. 시즌 잔고에 바로 반영돼요."""

    entry = data.setdefault("shop", {}).setdefault(key, {})
    entry.setdefault("adjust", []).append({"at": now.isoformat(timespec="seconds"), "amount": int(amount), "month": f"{now.year:04d}-{now.month:02d}", "note": note})


def due_rounds(data, now):
    box = (data.get("lotto") or {})
    draws = box.get("draws") or {}

    return sorted(ek for ek in (box.get("entries") or {}) if ek not in draws and now >= draw_time(*_split(ek)))


def _split(ek):
    kind, rid = ek.split(":", 1)

    return kind, rid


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
        eligible = sorted(ents)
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
# 동행복권 구매 (앱 안에서만 사요 · 실제 구매 아님)
#  - 가격 1게임/1장 1,000원을 내 계좌에서 빼고, 공식 추첨 결과가 나오면 공식 당첨금 그대로 계좌에 넣어요.
#  - 로또 6/45: 매주 토요일 20:00 판매 마감 · 연금복권 720+: 매주 목요일 19:00 판매 마감
# ---------------------------------------------------------------

OFFICIAL = {"lt645": "로또 6/45", "pt720": "연금복권 720+"}
_EPOCH = {"lt645": datetime.date(2002, 12, 7), "pt720": datetime.date(2020, 5, 7)}   # 1회 추첨일
_WEEKDAY = {"lt645": 5, "pt720": 3}                                                   # 토 / 목
_CLOSE = {"lt645": (20, 0), "pt720": (19, 0)}                                         # 판매 마감
_READY = {"lt645": (21, 0), "pt720": (20, 0)}                                         # 결과 읽기 시작 시각
PT_PRIZES = {1: 1_680_000_000, 2: 120_000_000, 3: 1_000_000, 4: 100_000, 5: 50_000, 6: 5_000, 7: 1_000, "bonus": 120_000_000}   # 1등 월700만×20년 · 2등/보너스 월100만×10년 → 한 번에 입금
LT_FIXED = {4: 50_000, 5: 5_000}
PT_MAX = 5


def _at(kind, day, hm):
    return datetime.datetime(day.year, day.month, day.day, hm[0], hm[1], tzinfo=KST)


def official_round(kind, n):
    """회차 번호 → 추첨 날짜."""

    return _EPOCH[kind] + datetime.timedelta(days=7 * (n - 1))


def official_next(kind, now):
    """지금 사면 들어가는 (회차 번호, 추첨 날짜)."""

    day = now.date() + datetime.timedelta(days=(_WEEKDAY[kind] - now.weekday()) % 7)

    if now >= _at(kind, day, _CLOSE[kind]):
        day += datetime.timedelta(days=7)

    return (day - _EPOCH[kind]).days // 7 + 1, day


def pt_rank(ticket, first, bonus):
    """연금복권 720+ 등수. ticket=(조, 6자리 문자열) · first=(조, 6자리) · bonus=6자리. 반환 1~7 / "bonus" / 0"""

    grp, num = ticket

    if num == first[1] and grp == first[0]:
        return 1

    if num == first[1]:
        return 2

    if bonus and num == bonus:
        return "bonus"

    for k in range(5, 0, -1):
        if num[-k:] == first[1][-k:]:
            return 8 - k

    return 0


def valid_pension(games):
    if not isinstance(games, list) or not 1 <= len(games) <= PT_MAX:
        return None

    out = []

    for g in games:
        try:
            grp, num = int(g[0]), str(g[1])
        except (TypeError, ValueError, IndexError, KeyError):
            return None

        if not 1 <= grp <= 5 or len(num) != 6 or not num.isdigit():
            return None

        out.append([grp, num])

    return out


def _obox(data):
    box = _box(data)

    for name in ("oentries", "odraws"):
        if not isinstance(box.get(name), dict):
            box[name] = {}

    return box


def buy_official(data, key, nick, kind, n, games, mode, now):
    """(성공 여부, 안내). 한 회차에 한 번만 살 수 있어요. 최대 5게임(장)."""

    if kind not in OFFICIAL:
        return False, "알 수 없는 복권이에요."

    games = valid_games(games, 45) if kind == "lt645" else valid_pension(games)

    if games is None:
        return False, "번호가 올바르지 않아요."

    if int(n) != official_next(kind, now)[0]:
        return False, "이 회차는 이미 마감됐어요. 화면을 새로고침해 주세요."

    if key not in (data.get("users") or {}):
        return False, "회원 정보를 찾지 못했어요."

    box = _obox(data)
    bucket = box["oentries"].setdefault(f"{kind}:{int(n)}", {})

    if key in bucket:
        return False, "이미 이 회차를 샀어요."

    cost = PRICE * len(games)

    if _balance(data, key, now) < cost:
        return False, f"잔고가 부족해요. ({cost:,}원 필요)"

    _adjust(data, key, -cost, f"동행복권 {OFFICIAL[kind]} {int(n)}회 {len(games)}{'게임' if kind == 'lt645' else '장'} 구매", now)
    bucket[key] = {"nick": nick, "games": games, "mode": "manual" if mode == "manual" else "auto", "at": now.isoformat(timespec="seconds"), "paid": cost}

    return True, f"{OFFICIAL[kind]} {int(n)}회 구매 완료 ({cost:,}원 차감)"


def due_official(data, now):
    box = data.get("lotto") or {}
    done = box.get("odraws") or {}
    out = []

    for ek in (box.get("oentries") or {}):
        if ek in done:
            continue

        kind, n = _split(ek)

        if kind in OFFICIAL and now >= _at(kind, official_round(kind, int(n)), _READY[kind]):
            out.append(ek)

    return sorted(out)


def fetch_official(eks):
    """공식 결과를 읽어 {ek: 결과}. 읽지 못한 회차는 빼요(다음에 다시 시도)."""

    import arena_dhl as dhl

    out = {}

    for ek in eks:
        kind, n = _split(ek)
        n = int(n)

        try:
            if kind == "lt645":
                row = dhl.cached_lotto(n)[0]

                if row and row.get("round") == n and len(row.get("nums") or []) == 6:
                    out[ek] = row
            else:
                for g in dhl.cached_pension()[0]:
                    if g["round"] == n:
                        out[ek] = g
        except Exception:
            continue

    return out


def _pt_numbers(group):
    first = bonus = None

    for label, grp, num in group.get("rows") or []:
        if str(label) == "1" and grp and num:
            first = (int(grp), str(num))
        elif "보너스" in str(label) or "bonus" in str(label).lower():
            bonus = str(num)

    return first, bonus


def settle_official(data, results, now):
    """읽어 온 공식 결과로 구매 내역을 정산하고 당첨금을 계좌에 넣어요. 처리한 회차 수."""

    box = _obox(data)
    done = 0

    for ek in due_official(data, now):
        res = results.get(ek)

        if not res:
            continue

        kind, n = _split(ek)
        ents = box["oentries"][ek]
        winners = []
        ok = True

        for k in sorted(ents):
            total, hits = 0, []

            if kind == "lt645":
                for g in ents[k]["games"]:
                    r = rank_of(g, res["nums"], res["bonus"])

                    if not r:
                        continue

                    amount = LT_FIXED.get(r) or ((res.get("prize") or {}).get(r) or {}).get("amount") or 0

                    if not amount:
                        ok = False   # 1~3등 금액을 아직 못 읽었으면 나중에 다시 해요
                        break

                    total += amount
                    hits.append(r)
            else:
                first, bonus = _pt_numbers(res)

                if not first:
                    ok = False
                    break

                for g in ents[k]["games"]:
                    r = pt_rank((int(g[0]), str(g[1])), first, bonus)

                    if r:
                        total += PT_PRIZES[r]
                        hits.append(r)

            if not ok:
                break

            if hits:
                winners.append({"key": k, "nick": ents[k]["nick"], "total": total, "hits": hits})

        if not ok:
            continue

        for w in winners:
            _adjust(data, w["key"], w["total"], f"동행복권 {OFFICIAL[kind]} {int(n)}회 당첨", now)

        rec = {"at": now.isoformat(timespec="seconds"), "players": len(ents), "winners": winners}

        if kind == "lt645":
            rec.update(nums=res["nums"], bonus=res["bonus"])
        else:
            first, bonus = _pt_numbers(res)
            rec.update(first=list(first), bonus_no=bonus)

        box["odraws"][ek] = rec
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
        f'🎟 <b>MTNW 로또</b> · 1게임 {PRICE:,}원(계좌에서 차감) · 당첨금은 내 계좌 잔고에 바로 더해져요.<br>'
        f'일일: 평일 {DRAW_HOUR}:{DRAW_MIN:02d} 추첨 · 주간: 매주 금요일 {DRAW_HOUR}:{DRAW_MIN:02d} 추첨 · 번호 1~{NUM_MAX} 중 6개 · 번호가 맞으면 당첨이에요.</div>',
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

        try:
            _render_buy(st, data, key, nick, now)
        except Exception as error:
            st.error(f"동행복권 구매 화면을 불러오지 못했어요: {str(error)[:120]}")


def _buy(st, kind, n, games, mode, now, key, nick):
    import arena_store as store

    result = {}

    def mutate(d):
        result["ok"], result["msg"] = buy_official(d, key, nick, kind, n, games, mode, datetime.datetime.now(KST))

    try:
        store.update(mutate)
    except Exception as error:
        result = {"ok": False, "msg": f"저장 실패: {str(error)[:100]}"}

    return result


def _render_buy(st, data, key, nick, now):
    """동행복권을 앱에서 사요 (실제 구매 아님). 가격만큼 내 계좌에서 빠지고, 당첨금은 공식 금액 그대로 계좌에 들어와요."""

    st.markdown("---")
    st.markdown("#### 🎫 동행복권 사기 (앱 안에서만)")
    st.caption(
        f"실제 구매가 아니에요. 1게임(1장) {PRICE:,}원이 내 계좌에서 빠지고, 추첨 결과가 나오면 실제 동행복권 당첨금 그대로 계좌에 들어와요. "
        "연금복권은 월 지급이 아니라 한 번에 입금돼요. 회차당 최대 5게임(장)."
    )
    box = data.get("lotto") or {}
    done = st.session_state.setdefault("lotto_done", set())
    pick = st.radio("살 복권", ["로또 6/45", "연금복권 720+"], horizontal=True, key="buy_pick")

    if pick == "로또 6/45":
        n, day = official_next("lt645", now)
        mine = ((box.get("oentries") or {}).get(f"lt645:{n}") or {}).get(key)
        st.markdown(f"**{n}회** · 추첨 {day.month}/{day.day}(토) · 판매 마감 20:00 · 번호 1~45 중 6개")
        comp = _component()

        if comp is None:
            st.error("로또 화면 파일(arena_lotto_pick/index.html)을 찾지 못했어요.")
        else:
            ev = comp(kind="official", rid=day.isoformat(), mine=(mine or {}).get("games"), mine_mode=(mine or {}).get("mode"),
                      label=f"동행복권 로또 6/45 {n}회", maxn=45, key="lotto_official", default=None)

            if ev and ev.get("id") and ev["id"] not in done and not mine and ev.get("kind") == "official":
                done.add(ev["id"])
                res = _buy(st, "lt645", n, ev.get("games"), ev.get("mode"), now, key, nick)
                (st.success if res["ok"] else st.error)(res["msg"])

                if res["ok"]:
                    st.rerun()
    else:
        n, day = official_next("pt720", now)
        mine = ((box.get("oentries") or {}).get(f"pt720:{n}") or {}).get(key)
        st.markdown(f"**{n}회** · 추첨 {day.month}/{day.day}(목) · 판매 마감 19:00 · 조(1~5) + 6자리 숫자")

        if mine:
            st.success(f"이번 회차 구매 완료 · {len(mine['games'])}장")
            st.markdown("".join(f'<div style="font-size:14px;margin:3px 0">{chr(65 + i)} · <b>{g[0]}조</b> {" ".join(g[1])}</div>' for i, g in enumerate(mine["games"])), unsafe_allow_html=True)
        else:
            cart_key = f"pen_cart_{n}"
            cart = st.session_state.setdefault(cart_key, [])
            c1, c2 = st.columns([1, 2])
            grp = c1.selectbox("조", [1, 2, 3, 4, 5], key="pen_g")
            digits = c2.text_input("번호 6자리", max_chars=6, key="pen_d", placeholder="예: 123456")
            b1, b2, b3 = st.columns(3)

            if b1.button("수동 추가", use_container_width=True, key="pen_add"):
                if len(cart) >= PT_MAX:
                    st.warning(f"최대 {PT_MAX}장까지예요.")
                elif not (len(digits) == 6 and digits.isdigit()):
                    st.warning("번호는 숫자 6자리로 입력해 주세요.")
                else:
                    cart.append([grp, digits, "manual"])
                    st.rerun()

            if b2.button("자동 추가", use_container_width=True, key="pen_auto"):
                if len(cart) >= PT_MAX:
                    st.warning(f"최대 {PT_MAX}장까지예요.")
                else:
                    cart.append([_rng.randint(1, 5), "".join(str(_rng.randint(0, 9)) for _ in range(6)), "auto"])
                    st.rerun()

            if b3.button("비우기", use_container_width=True, key="pen_clear") and cart:
                cart.clear()
                st.rerun()

            for i, c in enumerate(cart):
                st.markdown(f'<div style="font-size:14px;margin:3px 0">{chr(65 + i)} · <b>{c[0]}조</b> {" ".join(c[1])} <span style="color:#9e9ea6;font-size:12px">({"자동" if c[2] == "auto" else "수동"})</span></div>', unsafe_allow_html=True)

            if cart and st.button(f"구매하기 · {len(cart) * PRICE:,}원", type="primary", use_container_width=True, key="pen_buy"):
                modes = {c[2] for c in cart}
                res = _buy(st, "pt720", n, [[c[0], c[1]] for c in cart], "auto" if modes == {"auto"} else "manual", now, key, nick)

                if res["ok"]:
                    cart.clear()
                    st.success(res["msg"])
                    st.rerun()
                else:
                    st.error(res["msg"])

    _render_my_official(st, box, key)


def _render_my_official(st, box, key):
    ents = box.get("oentries") or {}
    draws = box.get("odraws") or {}
    mine = sorted(((ek, e[key]) for ek, e in ents.items() if key in e), reverse=True)[:6]

    if not mine:
        return

    with st.expander("내 동행복권 구매 내역", expanded=False):
        for ek, e in mine:
            kind, n = _split(ek)
            rec = draws.get(ek)
            tag = "추첨 대기" if not rec else "낙첨"

            if rec:
                w = next((w for w in rec["winners"] if w["key"] == key), None)
                tag = f"🎉 당첨 {w['total']:,}원 입금" if w else "낙첨"

            if kind == "lt645":
                games = "<br>".join(f"{chr(65 + i)} · " + " ".join(f"{x:02d}" for x in g) for i, g in enumerate(e["games"]))
            else:
                games = "<br>".join(f"{chr(65 + i)} · {g[0]}조 {' '.join(g[1])}" for i, g in enumerate(e["games"]))

            st.markdown(
                f'<div style="border:1px solid #2f2f36;border-radius:12px;background:#141417;padding:8px 12px;margin:6px 0;font-size:13px;color:#c8c8ce">'
                f'<b>{OFFICIAL[kind]} {n}회</b> · {len(e["games"])}게임 · {e.get("paid", 0):,}원 · <b>{tag}</b><div style="margin-top:4px;color:#9e9ea6">{games}</div></div>',
                unsafe_allow_html=True,
            )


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
                        tag = "당첨 처리 기록이 없어요"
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
