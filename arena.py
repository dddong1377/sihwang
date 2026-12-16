import datetime
import hmac
import os
import random
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

# set_page_config 는 이 페이지에서 가장 먼저 실행되는 화면 명령이어야 합니다.
# (아래의 어떤 st.* 호출보다 먼저 둡니다. 오류 안내도 이 줄 뒤에서만 표시합니다.)
from device import sidebar_state as _sidebar_state

st.set_page_config(page_title="MTNW 주식 대결 (베타)", layout="wide", initial_sidebar_state=_sidebar_state())

ROOT = Path(__file__).resolve().parent

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import arena_logic as logic
    import arena_ui as ui
    import arena_store as store
    import arena_snail
    import arena_tier as tier
    import arena_lp
    import arena_info
    import arena_mobile as mobile
    import arena_fix
    import arena_skins as skins
    import arena_shop_ui as shop
    import arena_wallet as wallet
    import arena_flags as flags
    import arena_prices
    import arena_official
    from weekly_market import fetch_cap_top
except Exception as exc:
    st.error(f"주식 대결 파일을 불러오지 못했습니다: {type(exc).__name__}: {exc}")
    st.code(
        f"이 파일 위치: {Path(__file__).resolve()}\n"
        f"같은 폴더의 .py 파일: {', '.join(sorted(p.name for p in ROOT.glob('*.py')))}\n"
        f"arena_logic.py 있음: {(ROOT / 'arena_logic.py').is_file()}\n"
        f"arena_store.py 있음: {(ROOT / 'arena_store.py').is_file()}\n"
        f"arena_ui.py 있음: {(ROOT / 'arena_ui.py').is_file()}\n"
        f"arena_tier.py 있음: {(ROOT / 'arena_tier.py').is_file()}\n"
        f"arena_fix.py 있음: {(ROOT / 'arena_fix.py').is_file()}\n"
        f"arena_prices.py 있음: {(ROOT / 'arena_prices.py').is_file()}",
        language="text",
    )
    st.code(traceback.format_exc(), language="text")
    st.stop()

KST = ZoneInfo("Asia/Seoul")
WEEKDAYS = "월화수목금토일"

# 토스와 네이버의 등락률 차이가 이보다 크면 판정을 보류합니다(%p).
PRICE_TOLERANCE = 0.3

DISCLAIMER = (
    "이 게임은 시황 도구 안에서만 진행되는 베타 테스트입니다. 종목 선택·선택 비율·랭킹은 "
    "투자 권유나 매수·매도 신호가 아니며, 종목 간 당일 등락률을 맞히는 게임 결과일 뿐 "
    "실제 투자 실력이나 수익을 뜻하지 않습니다."
)


# ===============================================================
# 공통: Secrets / 로그인(다른 시황 페이지와 같은 비밀번호)
# ===============================================================

def secret(key, default=""):
    try:
        value = st.secrets.get(key)
    except Exception:
        value = None

    return str(value) if value else os.getenv(key, default)


def login():
    if st.session_state.get("pw_ok"):
        return True

    expected = secret("app_password")

    if not expected:
        st.error("Streamlit Secrets에 app_password를 설정하세요.")
        return False

    def verify():
        entered = st.session_state.get("pw", "").encode()

        st.session_state["pw_ok"] = hmac.compare_digest(entered, expected.encode())
        st.session_state["pw"] = ""

    st.title("MTNW 시황")

    st.text_input("비밀번호", type="password", key="pw", on_change=verify)

    if st.session_state.get("pw_ok") is False:
        st.error("비밀번호가 올바르지 않습니다.")

    return False


if not login():
    st.stop()


def now_kst():
    return datetime.datetime.now(KST)


def day_text(day):
    return f"{day.month}/{day.day}({WEEKDAYS[day.weekday()]})"


# ===============================================================
# 대진 만들기 · 자동 판정
# ===============================================================

def ensure_round(day):
    """(data, 오류 문구). 대결일의 대진이 없으면 시가총액 상위 종목에서 자동으로 만듭니다."""

    key = day.isoformat()
    data = store.load_cached()

    if key in data["rounds"]:
        return data, ""

    try:
        top = fetch_cap_top(now_kst().date().isoformat())
        matches = logic.make_matches(top, key)
    except Exception as error:
        return data, f"대진 만들기 실패: {str(error)[:200]}"

    def mutate(d):
        d["rounds"].setdefault(key, {
            "matches": matches,
            "created": now_kst().isoformat(),
            "state": "open",
            "results": [],
            "note": "",
        })

    try:
        store.update(mutate)
    except Exception as error:
        return data, f"대진 저장 실패: {str(error)[:200]}"

    return store.load_cached(), ""


def judge_pending(force=False, source="auto"):
    """장마감(15:40) 이후 아직 판정되지 않은 라운드를 판정합니다. 오류 문구를 돌려줍니다.

    source
      "auto"  : 대결일 당일에는 증권사 앱과 같은 '공식 등락률'(네이버 전일비 + 토스 상·하한가 기준가 검증)을 씁니다.
                그 값을 못 받거나 지난 날짜면 토스 일봉(수정주가 아닌 원래 종가)으로 계산하고, 네이버 금융 값과 대조합니다.
                두 값의 등락률 차이가 PRICE_TOLERANCE(%p)보다 크면 잘못된 확정을 막기 위해 판정을 보류합니다.
      "toss"  : 토스 원래 종가만 사용 (대조 없이)
      "naver" : 네이버 금융 일별 시세만 사용 (대조 없이)"""

    state = st.session_state
    now = now_kst()

    if not force and time.time() - state.get("arena_judge_at", 0) < 120:
        return state.get("arena_judge_msg", "")

    state["arena_judge_at"] = time.time()

    data = store.load()
    messages = []

    for key in sorted(data["rounds"]):
        rec = data["rounds"][key]

        if rec.get("state", "open") != "open":
            continue

        day = datetime.date.fromisoformat(key)

        if day > now.date() or (day == now.date() and now.time() < logic.CLOSE_CONFIRM):
            continue

        names = {}
        closes = {}
        others = {}
        official = {}
        use_check = source == "auto" and arena_prices.cross_check_possible()

        try:
            for match in rec["matches"]:
                for side in ("a", "b"):
                    symbol = match[side]["symbol"]
                    names[symbol] = match[side]["name"]

                    if symbol in closes or symbol in official:
                        continue

                    # 이미 공식 값을 확인해 저장해 둔 날짜(지난 날 다시 판정)는 그 값을 그대로 씁니다.
                    saved = (rec.get("official") or {}).get(symbol)

                    if source == "auto" and day < now.date() and saved and saved.get("base") and saved.get("close"):
                        official[symbol] = {"status": "ok", "base": saved["base"], "close": saved["close"],
                                            "pct": saved.get("pct"), "source": saved.get("source", "저장된 공식 값"), "note": ""}
                        closes[symbol] = [(day - datetime.timedelta(days=1), saved["base"]), (day, saved["close"])]
                        continue

                    # 대결일 당일 판정: 증권사 앱 기준(전일 KRX 기준가 대비) 공식 등락률을 먼저 씁니다.
                    # 일봉 종가에는 시간외·대체거래소 체결이 섞일 수 있어서, 기준가를 따로 검증합니다.
                    if source == "auto" and day == now.date():
                        off = arena_prices.official_day(symbol, day)

                        if off["status"] != "unavailable":
                            official[symbol] = off

                            if off["status"] == "ok":
                                closes[symbol] = [(day - datetime.timedelta(days=1), off["base"]), (day, off["close"])]

                            continue

                    if source == "naver":
                        closes[symbol] = arena_prices.closes_naver(symbol)
                    else:
                        closes[symbol] = arena_prices.closes_toss(symbol)

                        if use_check:
                            try:
                                others[symbol] = arena_prices.closes_naver(symbol)
                            except Exception:
                                others[symbol] = None  # 대조용 값을 못 받으면 대조만 건너뜁니다
        except Exception as error:
            messages.append(f"{day_text(day)} 판정 실패: {str(error)[:150]}")
            continue

        bad = [f"{names[sym]}: {off['note']}" for sym, off in official.items() if off["status"] == "mismatch"]

        if bad:
            messages.append(
                f"{day_text(day)} 판정 보류: 전일 기준가가 출처마다 달라요 ({', '.join(bad)}). "
                "관리자 탭 '판정 점검·수정'에서 확인하고 등락률을 직접 입력해 주세요."
            )
            continue

        mismatch = []

        for symbol, other in others.items():
            if not other:
                continue

            p_main = logic.day_return(closes[symbol], day)
            p_other = logic.day_return(other, day)

            if p_main is not None and p_other is not None and abs(p_main - p_other) > PRICE_TOLERANCE:
                mismatch.append(f"{names[symbol]} 토스 {p_main:+.2f}% / 네이버 {p_other:+.2f}%")

        if mismatch:
            messages.append(
                f"{day_text(day)} 판정 보류: 시세 출처마다 등락률이 달라요 ({', '.join(mismatch)}). "
                "관리자 탭 '판정 점검·수정'에서 확인해 주세요."
            )
            continue

        result = logic.judge_round(rec, closes, day, now)

        official_ok = {
            sym: {"base": off["base"], "close": off["close"], "pct": round(off["pct"], 4) if off.get("pct") is not None else None,
                  "source": off["source"]}
            for sym, off in official.items() if off["status"] == "ok"
        }

        if result["state"] == "wait":
            continue

        def mutate(d, key=key, result=result):
            target = d["rounds"].get(key)

            if target and target.get("state", "open") == "open":
                target["state"] = result["state"]
                target["results"] = result["results"]
                target["note"] = result["note"]
                target["source"] = source
                target["judged_at"] = now_kst().isoformat()

                # 확정에 쓴 공식 기준가·종가를 남겨 둡니다. (나중에 다시 판정해도 같은 값, 출처가 바뀌지 않게)
                if official_ok:
                    target["official"] = official_ok

        try:
            store.update(mutate)
        except Exception as error:
            messages.append(f"{day_text(day)} 판정 저장 실패: {str(error)[:150]}")

    state["arena_judge_msg"] = " / ".join(messages)

    return state["arena_judge_msg"]


# ===============================================================
# 로그인(닉네임 + PIN)
# ===============================================================

def render_account(data):
    state = st.session_state
    nick = state.get("arena_nick")

    if nick:
        with st.container(key=mobile.ACCT_KEY):
            col_name, col_out = st.columns([5, 1], vertical_alignment="center")
            col_name.markdown(f"👤 **{nick}** 님으로 참여 중")

            if col_out.button("로그아웃", key="arena_logout", use_container_width=True):
                state["arena_nick"] = None
                state["arena_admin"] = False
                st.rerun()

        return nick

    st.markdown("##### 닉네임으로 참여하기")

    tab_in, tab_new = st.tabs(tab_names("로그인", "처음이에요"))

    with tab_in:
        with st.form("arena_login_form"):
            nick_in = st.text_input("닉네임", key="arena_login_nick")
            pin_in = st.text_input("PIN (숫자 4자리)", type="password", max_chars=4, key="arena_login_pin")
            go = st.form_submit_button("로그인", use_container_width=True)

        if go:
            try:
                ok, message = store.update(lambda d: store.verify(d, nick_in, pin_in))
            except Exception as error:
                ok, message = False, f"저장소 오류: {str(error)[:150]}"

            if ok:
                saved = store.load()["users"].get(store.nick_key(nick_in), {})
                state["arena_nick"] = saved.get("nick", nick_in.strip())
                st.rerun()

            st.error(message)

    with tab_new:
        with st.form("arena_register_form"):
            nick_new = st.text_input("사용할 닉네임 (한글·영문·숫자 2~12자)", key="arena_new_nick")
            pin_new = st.text_input("PIN (숫자 4자리, 잊지 마세요)", type="password", max_chars=4, key="arena_new_pin")
            go = st.form_submit_button("가입하고 시작", use_container_width=True)

        if go:
            try:
                ok, message = store.update(lambda d: store.register(d, nick_new, pin_new))
            except Exception as error:
                ok, message = False, f"저장소 오류: {str(error)[:150]}"

            if ok:
                state["arena_nick"] = nick_new.strip()
                st.rerun()

            st.error(message)

        st.caption("닉네임은 랭킹에 공개됩니다. 실명이나 연락처는 쓰지 마세요. PIN을 잊으면 관리자에게 초기화를 요청하세요.")

    return None


# ===============================================================
# 우승 상품 표시
# ===============================================================

def latest_standings(data):
    """판정이 끝난 가장 최근 라운드의 (날짜, 1등·꼴찌). 없으면 (None, None)"""

    for key in sorted(data["rounds"], reverse=True):
        result = logic.day_standings(data, key)

        if result:
            return key, result

    return None, None


def auto_prize(items, day):
    """그날의 상품을 자동으로 정합니다. 날짜가 같으면 누가 열어도 같은 상품이고, 어제와 같은 상품은 피합니다."""

    items = [str(item) for item in items if str(item).strip()]

    if not items:
        return None

    def pick(d, avoid=None):
        pool = [item for item in items if item != avoid] or items
        return random.Random(f"mtnw-prize-{d.isoformat()}").choice(pool)

    # 고정 시작일부터 하루씩 이어서 뽑아야 '어제와 다른 상품'이 매일 정확히 지켜집니다 (같은 날짜면 항상 같은 결과)
    start = datetime.date(2026, 1, 1)
    chosen = None
    cursor = start

    while cursor <= day:
        chosen = pick(cursor, chosen)
        cursor += datetime.timedelta(days=1)

    return chosen


def prize_info(prizes, today=None):
    """오늘의 상품. 기본은 자동 추첨이고, 관리자가 '오늘' 직접 바꾼 경우에만 그 값을 씁니다."""

    prizes = prizes or {}
    today = today or now_kst().date()
    current = prizes.get("current")

    if current and current.get("name"):
        try:
            set_day = datetime.datetime.fromisoformat(str(current.get("at"))).date()
        except Exception:
            set_day = None

        if set_day == today:
            return current["name"], ("🎲 랜덤 추첨" if current.get("how") == "random" else "✋ 관리자 지정")

    items = prizes.get("list") or list(store.DEFAULT_PRIZES)
    chosen = auto_prize(items, today)

    return (chosen, "🎲 오늘의 자동 추첨") if chosen else ("준비 중", "")


def tab_names(*names):
    """탭 이름에 색을 직접 지정해, 선택 여부와 상관없이 어두운 배경에서도 항상 보이게 합니다."""

    return [f":orange[**{name}**]" for name in names]


def lazy_tabs(labels):
    """선택한 탭의 내용만 실행합니다(탭 7개를 매번 전부 그리면 느려요). 이 기능이 없는 옛 버전이면 예전처럼 전부 그립니다."""
    try:
        return st.tabs(labels, key="arena_main_tabs", on_change="rerun")
    except TypeError:
        return st.tabs(labels)


def is_open(tab):
    return getattr(tab, "open", None) is not False


def md(html_text):
    st.markdown(html_text, unsafe_allow_html=True)


# 대진판은 '조각(fragment)'으로 그려서, 카드를 눌러도 페이지 전체(데이터 읽기·판정 확인)를 다시 실행하지 않습니다.
_fragment = getattr(st, "fragment", None) or getattr(st, "experimental_fragment", None) or (lambda func: func)


def _live_fragment(func):
    """실시간 순위 표시를 위해 대진판을 30초마다 스스로 다시 그리는 조각 (지원하지 않는 버전이면 일반 조각)."""

    maker = getattr(st, "fragment", None)

    if maker:
        try:
            return maker(run_every=30)(func)
        except TypeError:
            pass

    return _fragment(func)


@st.cache_data(ttl=20, show_spinner=False)
def live_day_pcts(symbols, day_text):
    """대결 종목들의 오늘 실시간 등락률(전일 종가 대비 %): {종목코드: % 또는 None}. 20초 캐시."""

    day = datetime.date.fromisoformat(day_text)

    def one(symbol):
        try:
            got = arena_official.naver_official(symbol, day)

            return got["pct"] if got else None
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=6) as pool:
        return dict(zip(symbols, pool.map(one, symbols)))


def lead_of(pa, pb):
    """두 종목 등락률 → (앞선 쪽 'a'|'b'|None, 'strong'|'edge'|'', 라벨). 3%p 이상 차이면 승리 유력, 그 미만이면 우위."""

    if pa is None or pb is None or abs(pa - pb) < 0.005:
        return None, "", ""

    side = "a" if pa > pb else "b"

    return (side, "strong", "승리 유력!") if abs(pa - pb) >= 3 else (side, "edge", "우위!")


def rerun_board():
    """카드를 눌렀을 때 대진판만 다시 그립니다. (옛 Streamlit이면 전체를 다시 실행)"""

    try:
        st.rerun(scope="fragment")
    except Exception:
        st.rerun()


def rename_user(d, old_nick, new_nick):
    """닉네임을 바꾸고 모든 날짜의 투표 기록도 새 이름으로 옮깁니다. 오류 문구(없으면 빈 문자열)."""

    new_nick = str(new_nick or "").strip()
    problem = store.check_nick(new_nick)

    if problem:
        return problem

    old_key = store.nick_key(old_nick)
    new_key = store.nick_key(new_nick)

    if old_key not in d["users"]:
        return "대상 참가자를 찾지 못했습니다."

    if new_key != old_key and new_key in d["users"]:
        return "이미 사용 중인 닉네임입니다."

    user = d["users"].pop(old_key)
    user["nick"] = new_nick
    d["users"][new_key] = user

    if new_key != old_key:
        for bucket in ("shop", "invest"):
            if isinstance(d.get(bucket), dict) and old_key in d[bucket]:
                d[bucket][new_key] = d[bucket].pop(old_key)

        for picks in d["picks"].values():
            if isinstance(picks, dict) and old_key in picks:
                picks[new_key] = picks.pop(old_key)

    return ""


def delete_user(d, nick):
    """참가자와 그 사람의 모든 투표 기록을 지웁니다. 오류 문구(없으면 빈 문자열)."""

    key = store.nick_key(nick)

    if key not in d["users"]:
        return "대상 참가자를 찾지 못했습니다."

    d["users"].pop(key)

    for bucket in ("shop", "invest"):
        if isinstance(d.get(bucket), dict):
            d[bucket].pop(key, None)

    for picks in d["picks"].values():
        if isinstance(picks, dict):
            picks.pop(key, None)

    return ""


def participation_html(data, key):
    """그날 투표한 참가자와 투표하지 않은 참가자를 함께 보여 줍니다."""

    users = data["users"]
    picks = data["picks"].get(key) or {}
    voted = sorted(u["nick"] for k, u in users.items() if k in picks)
    absent = sorted(u["nick"] for k, u in users.items() if k not in picks)

    def chips(names, fg, bg, border):
        if not names:
            return '<span style="color:#8d8d95;font-size:13px">없음</span>'

        return "".join(
            f'<span style="display:inline-block;margin:3px 6px 3px 0;padding:4px 12px;border-radius:999px;'
            f'font-size:13px;font-weight:600;color:{fg};background:{bg};border:1px solid {border}">{ui.esc(n)}</span>'
            for n in names
        )

    label = 'style="font-size:12px;color:#9a9aa2;margin:8px 0 2px"'

    return ui.frag(
        ui.section(f"{day_text(datetime.date.fromisoformat(key))} 참여 현황", "👥")
        + '<div style="background:#111114;border:1px solid #2a2a2f;border-radius:14px;padding:10px 16px 12px">'
        + f'<div {label}>✅ 투표함 · {len(voted)}명</div>'
        + chips(voted, "#7ee0a3", "#12301f", "#1f6b3f")
        + f'<div {label}>⬜ 투표 안 함 · {len(absent)}명</div>'
        + chips(absent, "#b4b4bc", "#1a1a1f", "#2e2e35")
        + "</div>"
    )


def win_race(names, seed, title):
    """공동 우승자 중 상품 받을 한 명을 달팽이 레이스로 정해요. 레이스를 못 그려도 앱은 멈추지 않아요."""

    try:
        arena_snail.render(names, seed, title, mode="win")
    except TypeError:
        st.caption("🏆 우승 수령자 레이스를 쓰려면 arena_snail.py 도 함께 올려 주세요.")
    except Exception as error:
        st.caption(f"우승 수령자 레이스를 표시하지 못했어요: {str(error)[:60]}")


def solo(standing):
    """참가자가 1명뿐이라 우승·꼴찌를 가를 수 없는 경우."""

    return len(standing["rows"]) < 2 if standing else True


def last_text(names, bold=False):
    """꼴찌 표기. 2명 이상이면 '공동 꼴찌'로 쓰고 달팽이 레이스로 정한다고 알립니다."""

    joined = ", ".join(names)

    if len(names) > 1:
        return f"공동 꼴찌 {joined} · 🐌 레이스로 결정"

    return f"꼴찌 {joined}"


def render_prize(data):
    """일간 토너먼트 상품 카드(가운데·크게) + 그날의 우승자·꼴찌."""

    name_day, how_day = prize_info(data["prizes"])
    key, result = latest_standings(data)
    outcome = {"text": "매일 결과가 확정되면 그날의 우승자와 꼴찌가 표시됩니다."}

    if result:
        day = datetime.date.fromisoformat(key)

        if result["tied_all"] and solo(result):
            outcome = {"text": f"{day_text(day)} · 참가자가 1명뿐이라 꼴찌 없이 마무리"}
        elif result["tied_all"]:
            outcome = {
                "date": day_text(day), "win": "전원 공동 우승",
                "lose": "전원 공동 꼴찌", "lose_note": "🐌 레이스로 한 명을 정해요 (우승 상품 수령자도 레이스로 결정)",
            }
        else:
            many = len(result["last"]) > 1
            outcome = {
                "date": day_text(day), "win": " · ".join(result["first"]),
                "lose": " · ".join(result["last"]),
                "lose_label": "공동 꼴찌" if many else "꼴찌",
                "lose_note": "🐌 레이스로 한 명을 정해요" if many else "",
            }

            if len(result["first"]) > 1:
                outcome["win"] += " (공동 · 🐌 레이스로 수령자 결정)"

    md(ui.frag(ui.prize_hero("📅 일간 토너먼트 우승 상품", name_day, how_day, outcome)))


def render_round_strip(data, now, active_day):
    monday = logic.week_start(active_day)
    items = []

    for offset in range(5):
        day = monday + datetime.timedelta(days=offset)
        rec = data["rounds"].get(day.isoformat())
        record_state = (rec or {}).get("state", "")

        if record_state == "judged":
            state, label = "done", "확정"
        elif record_state == "void":
            state, label = "void", "무효"
        elif day == active_day:
            phase = logic.phase(day, now)
            state = "live"
            label = {"before": "08:00 오픈", "open": "투표 중", "closed": "결과 대기"}[phase]
        elif record_state == "open" and day < now.date():
            state, label = "wait", "판정 대기"
        else:
            state, label = "wait", "예정"

        items.append({"name": "월화수목금"[offset], "date": f"{day.month}/{day.day}", "state": state, "label": label})

    md(ui.frag(ui.round_strip(items)))
    return monday


# ===============================================================
# 탭 1: 오늘의 대결
# ===============================================================

@_live_fragment
def render_play(data, nick, day, error):
    state = st.session_state
    now = now_kst()
    key = day.isoformat()
    rec = data["rounds"].get(key)
    phase = logic.phase(day, now)
    closed = phase == "closed"
    judged = bool(rec) and rec.get("state") == "judged"
    admin_test = bool(state.get("arena_admin"))

    flash = state.pop("arena_flash", "")

    if flash:
        st.success(flash)

    if phase == "before" and not admin_test:
        md(ui.frag(ui.cta_panel(
            f"{day_text(day)} 대결은 오전 8시에 열려요",
            ["8시 정각에 오늘의 5대결이 공개되고", "8시 59분까지 투표할 수 있어요"],
            "08:00 오픈",
            "승패 기준: 그날 장마감 등락률 · 꼴찌가 상품을 쏩니다 (공동 꼴찌는 🐌 레이스로 결정)",
        )))
        return

    if not rec:
        st.warning(error or "대진을 준비 중입니다.")

        if st.button("대진 다시 만들기", key="arena_retry_round"):
            st.rerun()

        return

    waiting_close = day == now.date() and now.time() < logic.CLOSE_CONFIRM

    if closed and not judged and waiting_close:
        md(ui.frag(ui.cta_panel(
            "오늘 투표는 마감되었습니다!",
            ["투표는 08:00~08:59에만 할 수 있어요", "결과는 장마감(15:40) 이후 확정돼요"],
            "09:00 마감",
        )))

    matches = rec["matches"]
    count = len(matches)
    nkey = store.nick_key(nick) if nick else ""
    mine = ((data["picks"].get(key) or {}).get(nkey) or {}) if nick else {}
    saved = list(mine.get("choices") or [])
    saved = (saved + [None] * count)[:count]
    saved_reasons = mine.get("reasons") or []
    has_pick = bool(mine)
    can_vote = bool(nick) and (phase == "open" or (admin_test and not judged))
    show_share = has_pick or closed
    results = list(rec.get("results") or []) if judged else []

    live = {}

    if day == now.date() and phase == "closed" and not judged and not can_vote:
        syms = tuple(dict.fromkeys(m[s_]["symbol"] for m in matches for s_ in ("a", "b")))
        live = live_day_pcts(syms, key)

    draft_key = f"arena_draft_{nkey or 'guest'}_{key}"

    if draft_key not in state:
        state[draft_key] = list(saved)

    draft = state[draft_key]

    def share_text(index, side):
        if not show_share:
            return None

        share = logic.pick_share(data, key, index)
        total = share["a"] + share["b"]

        return f"{share[side] / total * 100:.0f}%" if total else "0%"

    on_phone = mobile.is_mobile()   # 휴대폰은 마우스 호버가 없으므로 종목 정보 창과 그 데이터 조회를 생략

    try:
        infos = {} if on_phone else stock_infos(
            tuple((m[side]["symbol"], m[side]["name"]) for m in matches for side in ("a", "b")),
            now.date().isoformat(),
        )
    except Exception:
        infos = {}

    def hover(symbol, name, index):
        """종목 위에 마우스를 올리면 뜨는 정보 창 HTML (왼쪽 열은 오른쪽으로, 오른쪽 열은 왼쪽으로 펼침)."""

        info = infos.get(symbol) or {"name": name, "symbol": symbol, "url": arena_info.toss_url(symbol), "cap": "",
                                     "day_pct": None, "week_pct": None, "disclosures": [], "news": []}

        return arena_info.popup(info, "r" if index < (count + 1) // 2 else "l")

    def draw_card(index):
        match = matches[index]
        result = results[index] if index < len(results) else None
        winner = result["winner"] if result else None

        with st.container(key=f"arena_card_{index}"):
            pa, pb = live.get(match["a"]["symbol"]), live.get(match["b"]["symbol"])
            lead_side, lead_kind, lead_label = lead_of(pa, pb)
            md(ui.frag(ui.tag(f"대결 {index + 1}") if pa is None or pb is None else ui.tag(f"대결 {index + 1}  ·  ● 실시간")))

            for side in ("a", "b"):
                name = match[side]["name"]
                pct = share_text(index, side)

                with st.container(key=f"arena_hv_{key}_{index}_{side}"):
                    if not on_phone:
                        md(hover(match[side]["symbol"], name, index))

                    draw_side(index, side, match, name, pct, result, winner, (lead_kind if side == lead_side else ""), lead_label, live.get(match[side]["symbol"]))

                if side == "a":
                    md(ui.frag(ui.vs_chip()))

    def draw_side(index, side, match, name, pct, result, winner, lead_kind="", lead_label="", live_pct=None):
        if can_vote:
            chosen = draft[index] == side
            label = ("✓ " if chosen else "") + name + (f"   ·   {pct}" if pct else "")

            if st.button(
                label,
                key=f"arena_btn_{key}_{index}_{side}",
                type="primary" if chosen else "secondary",
                use_container_width=True,
            ):
                draft[index] = None if chosen else side
                state[draft_key] = draft
                rerun_board()
        else:
            row_state, mark, extra = "", "", ""
            my = saved[index]

            if winner in ("a", "b"):
                row_state = "win" if side == winner else "lose"
                value = result.get(f"{side}_pct")
                extra = "" if value is None else f"{value:+.2f}%"

                if my == side:
                    mark = "✅" if winner == side else "❌"
            elif my == side:
                row_state = "pick"
                mark = "👈"

            if winner not in ("a", "b") and live_pct is not None:
                extra = f"{live_pct:+.2f}%"

            md(ui.frag(ui.team_row(name, row_state, pct, mark, extra, lead_kind, lead_label)))

    # 가운데 안내 패널
    picked = sum(1 for c in draft if c)

    if judged:
        total_hit = total_all = 0

        for index, res in enumerate(results):
            if saved[index] in ("a", "b") and res["winner"] in ("a", "b"):
                total_all += 1
                total_hit += int(saved[index] == res["winner"])

        lines = ["장마감 등락률로 확정된 결과예요"]

        if nick and total_all:
            lines.append(f"내 적중 {total_hit} / {total_all}")

        cta = ui.cta_panel("오늘의 결과 확정", lines, "노란 테두리가 승리한 종목", rec.get("note") or "")
    elif closed and not can_vote:
        if waiting_close or day != now.date():
            cta = ui.cta_panel("투표가 마감됐어요", ["09:00에 마감되어 더 이상 바꿀 수 없어요", "결과는 장마감(15:40) 이후 확정"], "09:00 마감")
        else:
            cta = ui.cta_panel("장마감 결과를 집계하고 있어요", ["투표는 마감됐고 결과를 확정하는 중이에요", "잠시 뒤 새로고침하면 결과가 보여요"], "결과 집계 중")
    elif not nick:
        cta = ui.cta_panel("오늘의 대결에 참여하세요", ["5개 대결 · 08:00~08:59 투표", "위에서 로그인하면 종목을 고를 수 있어요"], "", "투표 전에는 선택 비율이 보이지 않아요")
    elif phase != "open":
        cta = ui.cta_panel(
            "종목을 눌러 승자를 고르세요",
            [f"내 선택 {picked} / {count}", "관리자 테스트 모드라 투표 시간과 상관없이 고를 수 있어요"],
            "🔧 관리자 테스트 모드",
            "고른 뒤 아래 '예측 저장'을 꼭 눌러 주세요 (결과 확정 전까지)",
        )
    else:
        remain = logic.deadline_of(day, now.tzinfo) - now
        minutes = max(int(remain.total_seconds() // 60), 0)
        cta = ui.cta_panel(
            "종목을 눌러 승자를 고르세요",
            [f"내 선택 {picked} / {count}", "마음이 바뀌면 09:00 전까지 몇 번이든 바꿀 수 있어요"],
            f"마감까지 약 {minutes}분",
            "고른 뒤 아래 '예측 저장'을 꼭 눌러 주세요",
        )

    half = (count + 1) // 2

    if on_phone:   # 휴대폰: 안내 → 대결 1~5 를 한 줄로 차례대로
        md(ui.frag(cta))

        for index in range(count):
            draw_card(index)
    else:
        col_left, col_mid, col_right = st.columns([5, 4, 5], gap="medium", vertical_alignment="center")

        with col_left:
            for index in range(half):
                draw_card(index)

        with col_mid:
            md(ui.frag(cta))

        with col_right:
            for index in range(half, count):
                draw_card(index)

    if admin_test and nick and phase != "open":
        st.caption("🔧 관리자 테스트 모드: 투표 시간 제한 없이 투표할 수 있어요 (결과 확정 전까지). 일반 참가자는 08:00~08:59만 가능합니다.")

    if can_vote:
        reasons = []

        with st.expander("선택 이유 (선택 사항 · 나중에 이유별 적중률이 쌓여요)"):
            for index, match in enumerate(matches):
                prev_reason = saved_reasons[index] if index < len(saved_reasons) else logic.REASONS[0]
                reason_index = logic.REASONS.index(prev_reason) if prev_reason in logic.REASONS else 0

                reasons.append(st.selectbox(
                    f"대결 {index + 1} · {match['a']['name']} vs {match['b']['name']}",
                    logic.REASONS,
                    index=reason_index,
                    key=f"arena_reason_{nkey}_{key}_{index}",
                ))

        changed = list(draft[:count]) != saved

        if changed:
            st.caption("저장하지 않은 변경이 있어요. 아래 버튼을 눌러 저장하세요.")
        elif has_pick:
            st.caption("저장되어 있어요 ✓")

        with st.container(key="arena_save"):
            submitted = st.button("예측 저장", type="primary", use_container_width=True, key="arena_save_btn")

        if on_phone:   # 화면 아래에 떠 있는 저장 버튼이 마지막 내용을 가리지 않게 자리 확보
            md('<div style="height:64px"></div>')

        if submitted:
            choices = [c if c in ("a", "b") else None for c in draft[:count]]

            def mutate(d):
                current_phase = logic.phase(day, now_kst())

                if admin_test:
                    if (d["rounds"].get(key) or {}).get("state", "open") != "open":
                        return "결과가 이미 확정된 대결이라 저장하지 못했습니다."
                elif current_phase == "closed":
                    return "09:00이 지나 투표가 마감되어 저장하지 못했습니다."
                elif current_phase == "before":
                    return "아직 투표 시간(08:00~08:59)이 아닙니다."

                if nkey not in d["users"]:
                    return "참가자 정보를 찾지 못했습니다. 다시 로그인해 주세요."

                d["picks"].setdefault(key, {})[nkey] = {
                    "choices": choices,
                    "reasons": reasons,
                    "at": now_kst().isoformat(),
                }

                return ""

            try:
                problem = store.update(mutate)
            except Exception as error_:
                problem = f"저장 실패: {str(error_)[:150]}"

            if problem:
                st.error(problem)
            else:
                state["arena_flash"] = f"저장했습니다 · 선택 {sum(1 for c in choices if c)}/{len(choices)}개"
                st.rerun()

    if closed or judged:
        md(participation_html(data, key))

    st.caption(
        f"투표 {day.month}/{day.day} 08:00~08:59 · 승패: 그날 장마감(15:40 이후 확정) 등락률이 더 높은 종목 · "
        "선택 비율은 내가 저장했거나 마감된 뒤에만 보여요. 참가자들의 의견일 뿐 매수·매도 신호가 아닙니다."
    )


# ===============================================================
# 탭 2: 결과 · 내 기록
# ===============================================================

def render_results(data, nick):
    now = now_kst()

    if nick:
        stats = logic.user_stats(data).get(store.nick_key(nick))

        md(ui.frag(ui.section("내 기록", "👤")))

        if stats and stats["total"]:
            md(ui.frag(ui.stat_cards([
                {"k": "적중률", "v": f"{stats['hits'] / stats['total'] * 100:.0f}", "unit": "%", "s": "판정된 선택 기준"},
                {"k": "맞힌 대결", "v": str(stats["hits"]), "unit": f" / {stats['total']}"},
                {"k": "참여 라운드", "v": str(stats["rounds"]), "unit": "회"},
                {"k": "보정 점수", "v": f"{logic.wilson_lower(stats['hits'], stats['total']) * 100:.0f}", "s": "참여가 적어도 공정하게"},
            ])))

            if stats["by_reason"]:
                rows = [
                    [reason, f"{h} / {t}", f"{h / t * 100:.0f}%"]
                    for reason, (h, t) in sorted(stats["by_reason"].items(), key=lambda kv: -kv[1][1])
                ]
                md(ui.frag(ui.data_table(["선택 이유", "적중", "적중률"], rows, "minmax(0,2fr) minmax(0,1fr) minmax(0,1fr)")))
        else:
            st.caption("아직 판정이 끝난 예측이 없습니다. 결과는 대결일 장마감(15:40) 이후에 확정됩니다.")

    md(ui.frag(ui.section("최근 대결 결과", "📋")))

    days = sorted(data["rounds"], reverse=True)[:7]

    if not days:
        st.caption("아직 진행된 대결이 없습니다.")
        return

    for key in days:
        rec = data["rounds"][key]
        day = datetime.date.fromisoformat(key)
        state_name = rec.get("state", "open")
        label = {"judged": "결과 확정", "void": "무효", "open": "판정 대기"}.get(state_name, state_name)

        with st.expander(f"{day_text(day)} · {label}", expanded=(key == days[0])):
            md(participation_html(data, key))

            if state_name != "judged":
                st.caption(rec.get("note") or "장마감(15:40) 이후 결과가 확정됩니다.")
                continue

            standing = logic.day_standings(data, key)

            if standing and standing["tied_all"] and solo(standing):
                st.markdown("🤝 참가자가 1명뿐이라 꼴찌 없이 마무리됐어요.")
            elif standing and standing["tied_all"]:
                st.markdown(
                    f"🤝 참가자 전원({len(standing['rows'])}명)이 같은 성적이라 **전원 공동 우승이자 공동 꼴찌**예요 "
                    "(상품 받을 사람과 꼴찌 한 명은 🐌 레이스로 결정)"
                )
                win_race(standing["first"], f"day:{key}", "🏆 우승 상품 수령자 레이스")
                arena_snail.render(standing["last"], f"day:{key}", "🐌 오늘의 꼴찌 뽑기 레이스")
            elif standing:
                st.markdown(
                    f"🥇 우승 **{', '.join(standing['first'])}** · "
                    f"🥄 **{last_text(standing['last'])}** (꼴찌가 상품을 쏩니다)"
                )

                if len(standing["first"]) > 1:
                    st.caption("🏆 공동 우승이라 상품 받을 한 명은 레이스로 정해요 (점수·순위에는 영향 없어요)")
                    win_race(standing["first"], f"day:{key}", "🏆 우승 상품 수령자 레이스")

                if len(standing["last"]) > 1:
                    arena_snail.render(standing["last"], f"day:{key}", "🐌 오늘의 꼴찌 뽑기 레이스")
            else:
                st.caption("이날은 판정된 선택이 있는 참가자가 없습니다.")

            mine = ((data["picks"].get(key) or {}).get(store.nick_key(nick)) or {}) if nick else {}
            choices = mine.get("choices") or []
            rows = []

            for index, (match, result) in enumerate(zip(rec["matches"], rec["results"])):
                def pct(value):
                    return "-" if value is None else f"{value:+.2f}%"

                winner = result["winner"]
                win_name = {
                    "a": match["a"]["name"],
                    "b": match["b"]["name"],
                    "draw": "무승부",
                    "void": "무효",
                }[winner]

                pick = choices[index] if index < len(choices) else None
                mark = "-"

                if pick in ("a", "b") and winner in ("a", "b"):
                    mark = "✅ 적중" if pick == winner else "❌ 미적중"
                elif pick in ("a", "b"):
                    mark = "제외"

                rows.append([
                    f"대결 {index + 1}",
                    f"{match['a']['name']} {pct(result['a_pct'])}",
                    f"{match['b']['name']} {pct(result['b_pct'])}",
                    win_name,
                    mark,
                ])

            md(ui.frag(ui.data_table(
                ["대결", "A", "B", "승자", "내 선택"],
                rows,
                "minmax(54px,.6fr) minmax(0,1.3fr) minmax(0,1.3fr) minmax(0,1fr) minmax(0,1fr)",
            )))


# ===============================================================
# 탭 3: 랭킹
# ===============================================================

def render_board(key, entries, rows, headers, title, sub, nick, note=""):
    md(ui.frag(ui.podium(entries)))

    if nick:
        names = [row["nick"] for row in rows]

        if nick in names:
            md(ui.frag(ui.me_pill(f"내 순위 <b>{names.index(nick) + 1}위</b> · 전체 {len(rows)}명")))
        else:
            md(ui.frag(ui.me_pill(note or "아직 순위에 들지 않았어요")))

    show_all = len(rows) > 10 and st.toggle("전체 보기", key=f"arena_all_{key}")

    md(ui.frag(ui.top_table(title, sub, headers, rows if show_all else rows[:10], mine=nick)))


DIAG_HTML = r"""
<div id="d" style="font:13px/1.7 monospace;color:#eee;background:#16161a;border:1px solid #34343a;border-radius:10px;padding:10px 14px;white-space:pre-wrap"></div>
<script>
(function(){
  var out=[], P=window.parent, D=null;
  var box=document.getElementById("d");
  try{
  try{D=P.document}catch(e){out.push("부모 문서 접근 불가: "+e)}
  function q(x){try{return matchMedia(x).matches}catch(e){return "오류"}}
  out.push("hover:none = "+q("(hover:none)")+"   any-hover:none = "+q("(any-hover:none)"));
  out.push("pointer:coarse = "+q("(pointer:coarse)")+"   any-pointer:coarse = "+q("(any-pointer:coarse)"));
  out.push("터치 지점 수 = "+(navigator.maxTouchPoints||0));
  out.push("창 너비 = "+(P.innerWidth||innerWidth)+"px   배율 = "+(P.devicePixelRatio||devicePixelRatio));
  try{out.push(":has 지원 = "+CSS.supports("selector(:has(a))"))}catch(e){out.push(":has 지원 = 모름")}
  if(D){
    out.push("정보 창(.ar-pop) 개수 = "+D.querySelectorAll(".ar-pop").length+"  (정상 10)");
    out.push("종목 컨테이너 개수 = "+D.querySelectorAll('[class*="st-key-arena_hv"]').length+"  (정상 10)");
    var pop=D.querySelector(".ar-pop");
    if(pop){var r=pop.getBoundingClientRect();out.push("첫 창 위치/크기 = "+Math.round(r.left)+","+Math.round(r.top)+" / "+Math.round(r.width)+"x"+Math.round(r.height)+" (숨김 상태면 0x0)")}
  }
  out.push("브라우저 = "+navigator.userAgent);
  box.textContent=out.join("\n");
  }catch(e){box.textContent="진단 오류: "+e}
})();
</script>
"""


def render_diag():
    """주소 뒤에 ?diag=1 을 붙이면 종목 정보 창이 안 뜨는 원인을 화면에 보여 줍니다. (평소에는 나오지 않음)"""

    try:
        if str(st.query_params.get("diag", "")) != "1":
            return

        import streamlit.components.v1 as components

        st.caption("🔍 진단 결과: 이 줄을 통째로 캡처해서 보내 주세요")
        components.html(DIAG_HTML, height=250)
    except Exception as error:
        st.caption(f"진단 표시 실패: {error}")


@st.cache_data(ttl=600, show_spinner=False)
def stock_infos(pairs, today_text):
    """대결 종목 정보 카드 데이터 (10분 캐시). pairs: ((종목코드, 이름), ...)"""

    return arena_info.fetch_many(list(pairs), datetime.date.fromisoformat(today_text))


def render_lp_board(data, nick, minimum):
    ranked, _ = lp_ranking(data)
    today = now_kst().date()
    entries = [
        {"nick": r["nick"], "big": str(r["lp"]), "unit": " LP", "label": tier.label_of(r["nick"]),
         "small": f"MMR {r['mmr']} · {r['days']}일 참여"}
        for r in ranked[:3]
    ]
    rows = [
        {"nick": r["nick"], "cells": [tier.label_of(r["nick"]), f"{r['lp']}", f"{r['mmr']}", f"{r['days']}일"]}
        for r in ranked
    ]

    if ranked:
        render_board("all", entries, rows, ["순위", "닉네임", "티어", "LP", "MMR", "참여"],
                     "Top Users", f"{today.month}월 티어 점수 순", nick, "이번 달 대결에 참여하면 순위에 들어가요")
    else:
        md(ui.frag(ui.podium([])))
        st.caption("이번 달 판정된 대결에 참여한 참가자부터 순위에 들어갑니다.")

    if not tier._SEASON["placed"]:
        if tier._SEASON["preview"]:
            st.caption(f"🎓 이번 달 배치고사 {arena_lp.placement_text(today)} 진행 중 · 이 기간 얻는 점수는 2배 · 이번 달은 테스트라 티어를 미리 보여 드려요")
        else:
            st.caption(f"🎓 이번 달 배치고사 {arena_lp.placement_text(today)} 진행 중 · 이 기간 얻는 점수는 2배 · 끝나면 티어가 공개돼요")

    with st.expander("티어 점수(LP)는 어떻게 오르내리나요?"):
        st.markdown(
            "**하루 점수**는 그날 내가 맞힌 종목 수로 정해져요 (5문제 기준)\n\n"
            "| 적중 | 5/5 | 4/5 | 3/5 | 2/5 | 1/5 | 0/5 |\n|---|---|---|---|---|---|---|\n"
            "| 점수 | +30 | +20 | +10 | −10 | −20 | −30 |\n\n"
            f"- **MMR**(숨은 실력): 최근 {arena_lp.MMR_WINDOW}일 적중률이 높을수록 오를 때 더 오르고(최대 ×1.5) 내릴 때 덜 내려가요. 낮으면 오를 때 조금 덜 오르고(최저 ×0.85) 내릴 때 더 내려가요\n"
            f"- **배치고사**: 매달 첫 번째 월~금(이번 달 {arena_lp.placement_text(today)}) 동안은 얻는 점수가 ×{arena_lp.PLACEMENT_BONUS}\n"
            f"- **매달 초기화**: 점수는 매달 0(실버 IV)에서 다시 시작하고 MMR 은 이어져요. 실버 IV 아래로는 내려가지 않아요\n"
            f"- 배치고사가 끝나면 티어가 공개돼요. 배치고사 기간에 {arena_lp.MIN_DAYS}일 이상 참여하지 않으면 그 기간 점수는 없어지고 실버 IV(0 LP)부터 시작해요\n"
            "- 투표하지 않은 날은 점수가 변하지 않아요 · 🐌 달팽이 레이스는 점수와 무관해요"
        )


def render_ranking(data, nick=None):
    today = now_kst().date()

    tab_season, tab_month, tab_all, tab_money = st.tabs(
        tab_names("🗓 시즌 (월간 누적)", "최근 30일", "이번 달 티어", "💰 수익률")
    )

    with tab_season:
        render_season(data, nick)

    with tab_money:
        shop.render_money_board(data, nick, today)

    views = (
        (tab_month, "month", (today - datetime.timedelta(days=30)).isoformat(), "최근 30일 · 보정 점수 순"),
        (tab_all, "all", None, "이번 달 티어 점수 순"),
    )

    for tab, mode, since, sub in views:
        with tab:
            minimum = logic.MIN_RANKED[mode]

            if mode == "all":
                render_lp_board(data, nick, minimum)
                continue

            ranked, waiting = logic.ranking(logic.user_stats(data, since), minimum)

            entries = [
                {
                    "nick": r["nick"],
                    "big": f"{r['rate'] * 100:.0f}",
                    "unit": "%",
                    "label": "적중률",
                    "small": f"{r['hits']} / {r['total']} 적중",
                }
                for r in ranked[:3]
            ]
            rows = [
                {
                    "nick": r["nick"],
                    "cells": [f"{r['hits']} / {r['total']}", f"{r['score'] * 100:.0f}", f"{r['rate'] * 100:.0f}%"],
                }
                for r in ranked
            ]

            if ranked:
                render_board(
                    mode, entries, rows, ["순위", "닉네임", "적중", "보정 점수", "적중률"],
                    "Top Users", sub, nick, f"판정된 대결 {minimum}개 이상부터 순위에 들어가요",
                )
            else:
                md(ui.frag(ui.podium([])))
                st.caption(f"판정된 대결이 {minimum}개 이상인 참가자부터 순위에 들어갑니다.")

            if waiting:
                with st.expander(f"집계 중 ({minimum}개 미만 · {len(waiting)}명)"):
                    md(ui.frag(ui.data_table(
                        ["닉네임", "적중"],
                        [[r["nick"], f"{r['hits']} / {r['total']}"] for r in waiting],
                    )))

    st.caption(
        "시즌·최근 30일 순위는 참여 횟수가 적은 사람이 우연히 100%가 되어도 1위가 되지 않도록 보정한 점수 순이고, 이번 달 티어 순위는 티어 점수(LP) 순입니다. "
        "무승부·무효·선택하지 않은 대결은 집계하지 않습니다."
    )


# ===============================================================
# 시즌(월간 누적) 배너 · 개인 심화 통계
# ===============================================================

WEEKDAY_NAMES = ("월", "화", "수", "목", "금")


def render_season_banner(data, now):
    """지난달 시즌 MVP 배너. 다음 달 1일부터 일주일 동안만 페이지 맨 위에 겁니다."""

    info = logic.season_banner(data, now.date())

    if not info:
        return

    champions = info["champions"]
    top = champions[0]
    names = [c["nick"] for c in champions]
    season = f"{info['month']}월 시즌"
    meta = ""
    note = ""

    md(ui.frag(ui.season_banner(season, names, meta, note, joint=len(champions) > 1)))


def render_season(data, nick):
    """달력 기준 월간 시즌 순위(보정 점수 순)와 지난 시즌 MVP."""

    months = logic.season_months(data)
    today = now_kst().date()

    if not months:
        md(ui.frag(ui.podium([])))
        st.caption("아직 판정된 대결이 없어 시즌 순위가 없습니다.")
        return

    labels = [f"{y}년 {m}월" + (" (진행 중)" if (y, m) == (today.year, today.month) else "") for y, m in months]
    label = st.selectbox("시즌 선택", labels, key="arena_season_pick") if len(months) > 1 else labels[0]
    year, month = months[labels.index(label)]

    standing = logic.month_standings(data, year, month)
    ranked = standing["rows"][:standing["ranked"]]
    waiting = standing["rows"][standing["ranked"]:]
    first, last = logic.month_bounds(year, month)
    closed = today > last

    st.caption(
        f"{month}월 시즌 · 판정된 대결일 {standing['judged_days']}일 · "
        + ("확정" if closed else "진행 중 (월말까지 누적)")
    )

    entries = [
        {
            "nick": r["nick"], "big": f"{r['rate'] * 100:.0f}", "unit": "%", "label": "적중률",
            "small": f"{r['hits']} / {r['total']} 적중",
        }
        for r in ranked[:3]
    ]
    rows = [
        {
            "nick": r["nick"],
            "cells": [f"{r['hits']} / {r['total']}", f"{r['score'] * 100:.0f}", f"{r['rate'] * 100:.0f}%", f"{r['days']}일"],
        }
        for r in ranked
    ]

    if ranked:
        render_board(
            f"season_{year}{month}", entries, rows, ["순위", "닉네임", "적중", "보정 점수", "적중률", "참여"],
            "Season Top", f"{year}년 {month}월 · 보정 점수 순", nick,
            f"그 달 판정된 대결 {logic.MIN_SEASON}개 이상부터 순위에 들어가요",
        )

        if closed:
            champs = logic.season_champions(standing)
            md(ui.frag(ui.me_pill(
                f"🏆 {month}월 시즌 MVP <b>{ui.esc(', '.join(c['nick'] for c in champs))}</b>"
            )))

            if len(champs) > 1:
                st.caption("공동 MVP라 상품 받을 한 명은 🐌 레이스로 정해요 (기록·순위에는 영향 없어요)")
                win_race([c["nick"] for c in champs], f"season:{year}-{month}", "🏆 시즌 상품 수령자 레이스")
    else:
        md(ui.frag(ui.podium([])))
        st.caption(f"그 달 판정된 대결이 {logic.MIN_SEASON}개 이상인 참가자부터 시즌 순위에 들어갑니다.")

    if waiting:
        with st.expander(f"집계 중 ({logic.MIN_SEASON}개 미만 · {len(waiting)}명)"):
            md(ui.frag(ui.data_table(
                ["닉네임", "적중"], [[r["nick"], f"{r['hits']} / {r['total']}"] for r in waiting],
            )))

    past = [(y, m) for y, m in months if logic.month_bounds(y, m)[1] < today]

    if past:
        md(ui.frag(ui.section("지난 시즌 MVP", "🏆")))
        history = []

        for y, m in past[:12]:
            champs = logic.season_champions(logic.month_standings(data, y, m))

            if champs:
                top = champs[0]
                history.append([
                    f"{y}.{m:02d}", ", ".join(c["nick"] for c in champs),
                    f"{top['rate'] * 100:.0f}% ({top['hits']}/{top['total']})",
                ])

        if history:
            md(ui.frag(ui.data_table(["시즌", "MVP", "적중률"], history, "minmax(0,.8fr) minmax(0,1.4fr) minmax(0,1.2fr)")))
        else:
            st.caption("아직 순위권에 든 시즌이 없습니다.")

    st.caption(
        f"시즌은 달력 기준 한 달 동안의 적중을 합산합니다. 참여가 적은 사람이 우연히 100%가 되어도 1위가 되지 않도록 "
        f"보정 점수 순으로 정하고, 시즌이 끝나면 MVP 배너를 {logic.BANNER_DAYS}일 동안 페이지 맨 위에 겁니다."
    )


def save_avatar(nick, face):
    """고른 프로필 이모티콘을 저장합니다. face가 None이면 자동(닉네임 기반 기본값)으로 되돌립니다."""

    key = store.nick_key(nick)

    def mutate(d):
        user = d["users"].get(key)

        if not user:
            return "회원 정보를 찾지 못했습니다."

        if face is None:
            user.pop("avatar", None)
        elif face in ui.ALL_AVATARS:
            user["avatar"] = face
        else:
            return "고를 수 없는 이모티콘입니다."

        return ""

    try:
        return store.update(mutate)
    except Exception as error:
        return f"저장 실패: {str(error)[:120]}"


def apply_tiers(data):
    """이번 달 티어 점수(LP)로 참가자별 티어를 계산해 둡니다. (엠블럼·날개 테두리가 이 값을 씁니다)"""

    try:
        today = now_kst().date()
        points = arena_lp.replay(data, logic.day_standings, today)
        rows = []

        for key, user in (data.get("users") or {}).items():
            if user.get("nick"):
                rows.append((user["nick"], points.get(user["nick"])))

        tier.set_tiers(rows, {
            "placed": arena_lp.placement_over(data, today), "text": arena_lp.placement_text(today),
            "preview": arena_lp.preview(today),
        })
    except Exception:
        tier.set_tiers([], None)


def lp_ranking(data):
    """이번 달 순위: 티어 점수(LP) 순. 이번 달 판정된 대결에 참여한 사람. 같으면 MMR → 이름 순."""

    ranked = []

    for r in logic.user_stats(data).values():
        info = tier._STATS.get(r["nick"])

        if info and info.get("days", 0) >= 1:
            ranked.append({"nick": r["nick"], "lp": info["lp"], "mmr": info.get("mmr", 1000), "days": info["days"]})

    ranked.sort(key=lambda r: (-r["lp"], -r["mmr"], r["nick"]))

    return ranked, []


def render_profile(nick):
    """내 통계 맨 위: 프로필 이모티콘(티어 날개 테두리) + 티어 엠블럼. 누르면 이모티콘 모음이 열리고 거기서 고릅니다."""

    hue = ui.hue_of(nick)
    md(
        f'<style>[class*="st-key-ar_avpick"] button{{background:linear-gradient(135deg,hsl({hue},62%,52%),'
        f'hsl({(hue + 40) % 360},62%,30%))!important}}</style>'
    )
    md(tier.profile_css(nick, 88))

    col_pic, col_name, col_tier = st.columns([2, 3, 3], vertical_alignment="center")

    with col_pic:
        with st.container(key="ar_avpick"):
            with st.popover(ui.face_of(nick)):
                st.markdown("**프로필 이모티콘 고르기**")
                tabs = st.tabs(list(ui.AVATAR_GROUPS))
                picked = None

                for tab, (group, faces) in zip(tabs, ui.AVATAR_GROUPS.items()):
                    with tab:
                        for start in range(0, len(faces), 5):
                            cols = st.columns(5)

                            for col, face in zip(cols, faces[start:start + 5]):
                                if col.button(face, key=f"avpick_{face}", use_container_width=True):
                                    picked = face

                with st.container(key="ar_avreset"):
                    if st.button("기본 이모티콘으로 되돌리기", key="avpick_reset", use_container_width=True):
                        picked = ""

                if picked is not None:
                    problem = save_avatar(nick, picked or None)

                    if problem:
                        st.error(problem)
                    else:
                        st.rerun()

    col_name.markdown(
        f'<div class="ar-prof"><div><div class="nm">{ui.esc(nick)}</div>'
        f'<div class="hint">프로필 사진을 눌러 이모티콘을 바꿀 수 있어요</div></div></div>',
        unsafe_allow_html=True,
    )

    col_tier.markdown(tier.emblem_for(nick), unsafe_allow_html=True)


def render_mystats(data, nick):
    """개인 심화 통계: 연속 기록, 요일·월별 성적, 자주 고른 종목, 소수 의견 적중."""

    if not nick:
        st.info("로그인하면 내 통계를 볼 수 있어요. (상단 로그인 · 닉네임 등록)")
        return

    render_profile(nick)

    key = store.nick_key(nick)
    now = now_kst()

    # 모의 계좌 · 꾸미기 · 업적 (업적은 달성하는 순간 저장되어 영구 해방)
    lp_now = (tier._STATS.get(nick) or {}).get("lp", 0)
    values = shop.sync(data, nick, lp_now)
    shop.render_account(data, nick, now.date())
    shop.render_customize(data, nick, values)

    stats = logic.deep_stats(data, key)

    if not stats:
        st.caption("아직 판정이 끝난 예측이 없습니다. 결과는 대결일 장마감(15:40) 이후에 확정됩니다.")
        return

    rate = stats["hits"] / stats["total"]
    ranked, waiting = lp_ranking(data)
    names = [r["nick"] for r in ranked]
    rank_text = f"{names.index(nick) + 1}위 / {len(names)}명" if nick in names else "집계 중"

    md(ui.frag(ui.section("내 통계", "📊")))
    md(ui.frag(ui.stat_cards([
        {"k": "누적 적중률", "v": f"{rate * 100:.0f}", "unit": "%", "s": f"{stats['hits']} / {stats['total']} 적중"},
        {"k": "티어 순위", "v": rank_text.split(" ")[0] if nick in names else "-", "s": rank_text if nick in names else "이번 달 참여하면 집계"},
        {"k": "참여한 날", "v": str(stats["days"]), "unit": "일"},
        {"k": "만점의 날", "v": str(stats["perfect"]), "unit": "회", "s": "하루 3개 이상 전부 적중"},
    ])))

    cur_part, best_part = stats["streak_part"]
    cur_hit, best_hit = stats["streak_hit"]

    md(ui.frag(ui.stat_cards([
        {"k": "연속 참여", "v": str(cur_part), "unit": "일", "s": f"최고 {best_part}일"},
        {"k": "연속 적중", "v": str(cur_hit), "unit": "개", "s": f"최고 {best_hit}개"},
        {"k": "역발상 적중", "v": f"{stats['contrarian'][0]}", "unit": f" / {stats['contrarian'][1]}", "s": "다수와 반대로 골라 맞힌 수"},
        {"k": "고른 종목 수", "v": str(stats["stock_count"]), "unit": "개"},
    ])))

    # 배지
    badge_list = []

    if cur_part >= 3:
        badge_list.append(f"🔥 {cur_part}일 연속 참여")

    if cur_hit >= 3:
        badge_list.append(f"🎯 {cur_hit}연속 적중 중")

    if stats["perfect"]:
        badge_list.append(f"💯 만점의 날 {stats['perfect']}회")

    if stats["contrarian"][0] >= 3:
        badge_list.append(f"🦊 역발상 적중 {stats['contrarian'][0]}회")

    if rate >= 0.6 and stats["total"] >= logic.MIN_RANKED["all"]:
        badge_list.append("📈 적중률 60% 이상")

    if badge_list:
        md(ui.frag(ui.badges(badge_list)))

    # 최근 일별 적중률
    recent = stats["per_day"][-14:]
    items = []

    for day, h, t in recent:
        d = datetime.date.fromisoformat(day)
        ratio = h / t
        items.append({
            "label": f"{d.month}/{d.day}", "value": ratio,
            "tone": "g" if ratio >= 0.6 else ("y" if ratio >= 0.4 else "o"),
            "tip": f"{d.month}/{d.day} {h}/{t} 적중",
        })

    md(ui.frag(ui.section("최근 일별 적중률", "📅")))
    md(ui.frag(ui.bars(items)))
    st.caption("초록 60% 이상 · 노랑 40% 이상 · 주황 그 미만 (최근 14번 참여 기준)")

    # 요일별
    weekday_items = []

    for index, name in enumerate(WEEKDAY_NAMES):
        h, t = stats["weekday"][index]
        ratio = h / t if t else 0

        weekday_items.append({
            "label": f"{name} {h}/{t}" if t else f"{name} -", "value": ratio,
            "tone": "g" if t and ratio >= 0.6 else ("y" if t and ratio >= 0.4 else "o"),
            "tip": f"{name}요일 {h}/{t}",
        })

    md(ui.frag(ui.section("요일별 적중률", "🗓")))
    md(ui.frag(ui.bars(weekday_items)))

    played = {i: v for i, v in stats["weekday"].items() if v[1] >= 3}

    if played:
        best = max(played, key=lambda i: played[i][0] / played[i][1])
        st.caption(f"{WEEKDAY_NAMES[best]}요일에 가장 잘 맞혔어요 ({played[best][0]}/{played[best][1]}). 표본이 3개 이상인 요일만 비교합니다.")

    # 월별
    if len(stats["months"]) >= 1:
        md(ui.frag(ui.section("월별 성적", "🗂")))
        md(ui.frag(ui.data_table(
            ["월", "적중", "적중률"],
            [[m, f"{h} / {t}", f"{h / t * 100:.0f}%"] for m, (h, t) in stats["months"].items()],
        )))

    # 종목
    if stats["liked"]:
        md(ui.frag(ui.section("자주 고른 종목", "🧾")))
        md(ui.frag(ui.data_table(
            ["종목", "고른 횟수", "적중"],
            [[name, f"{t}회", f"{h} / {t} ({h / t * 100:.0f}%)"] for name, (h, t) in stats["liked"]],
            "minmax(0,1.6fr) minmax(0,1fr) minmax(0,1.4fr)",
        )))

        if stats["best_stock"]:
            name, (h, t) = stats["best_stock"]
            st.caption(f"가장 믿을 만한 종목은 {name}이에요 ({h}/{t}). 2번 이상 고른 종목만 비교합니다.")

    # 시즌 이력
    medals = []

    for y, m in logic.season_months(data):
        if logic.month_bounds(y, m)[1] < now.date():
            champs = logic.season_champions(logic.month_standings(data, y, m))

            if any(c["nick"] == nick for c in champs):
                medals.append(f"{y}.{m:02d}")

    if medals:
        md(ui.frag(ui.me_pill(f"🏆 시즌 MVP {len(medals)}회 · {', '.join(medals)}")))

    st.caption("무승부·무효·선택하지 않은 대결은 집계하지 않습니다. 역발상은 3명 이상이 참여한 대결에서 소수 쪽을 골라 맞힌 경우입니다.")


# ===============================================================
# 탭 4: 관리자 (우승 상품 · PIN 초기화)
# ===============================================================

def _render_reports_admin(data):
    """관리자: 사용자 오류 제보함."""

    import json

    import arena_reports as rep

    rows = (data.get("reports") or [])[::-1]
    open_n = sum(1 for r in rows if r.get("state") != "done")
    st.subheader(f"🐞 오류 제보함 ({open_n}건 대기 / 전체 {len(rows)}건)")

    if not rows:
        st.caption("아직 들어온 제보가 없어요.")

        return

    view = st.radio("보기", ["대기", "처리됨", "전체"], horizontal=True, key="arena_rep_view")
    shown = [r for r in rows if view == "전체" or (view == "대기") == (r.get("state") != "done")]

    for r in shown[:60]:
        with st.expander(f"{'✅' if r.get('state') == 'done' else '⏳'} {r.get('at', '')} · {r.get('nick', '')} · {r.get('cat', '')}"):
            st.write(r.get("text", ""))

            if r.get("diag"):
                st.caption("첨부된 진단 정보")
                st.code(json.dumps(r["diag"], ensure_ascii=False, indent=1)[:1500], language="json")

            c1, c2 = st.columns(2)
            done = r.get("state") == "done"

            if c1.button("다시 대기로" if done else "처리 완료", key=f"arena_rep_s_{r['id']}"):
                store.update(lambda d, rid=r["id"], v=("open" if done else "done"): rep.set_state(d, rid, v))
                st.rerun()

            if c2.button("삭제", key=f"arena_rep_d_{r['id']}"):
                store.update(lambda d, rid=r["id"]: rep.remove(d, rid))
                st.rerun()

    st.download_button("제보 전체 내려받기 (JSON)", json.dumps(rows, ensure_ascii=False, indent=1), "reports.json", "application/json", key="arena_rep_dl")

    if any(r.get("state") == "done" for r in rows) and st.button("처리된 제보 모두 삭제", key="arena_rep_clear"):
        store.update(rep.clear_done)
        st.rerun()


def render_admin(data):
    state = st.session_state
    expected = secret("admin_password")

    if not expected:
        st.info("Streamlit Secrets에 admin_password를 추가하면 관리자 기능을 쓸 수 있습니다.")
        return

    if not state.get("arena_admin"):
        with st.form("arena_admin_form"):
            entered = st.text_input("관리자 비밀번호", type="password")
            go = st.form_submit_button("확인")

        if go:
            if hmac.compare_digest(entered.encode(), expected.encode()):
                state["arena_admin"] = True
                st.rerun()

            st.error("관리자 비밀번호가 올바르지 않습니다.")

        return

    admin_msg = state.pop("arena_admin_msg", "")

    if admin_msg:
        st.success(admin_msg)

    prizes = data["prizes"]
    items = [str(item) for item in prizes.get("list") or []] or list(store.DEFAULT_PRIZES)

    st.markdown("#### 🎁 우승 상품 목록")
    st.info(f"오늘의 상품은 자동으로 정해집니다: **{prize_info(prizes)[0]}** · 매일 바뀌고, 어제와 같은 상품은 나오지 않아요. 목록만 관리하면 됩니다.")

    text = st.text_area(
        "상품 목록 (한 줄에 하나)",
        value="\n".join(items),
        height=160,
        key=f"arena_prize_text_{len(items)}",
    )

    if st.button("목록 저장", key="arena_prize_save"):
        new_items = [line.strip() for line in text.splitlines() if line.strip()]

        def mutate(d):
            d["prizes"]["list"] = new_items

        try:
            store.update(mutate)
            st.success(f"{len(new_items)}개 저장했습니다.")
            st.rerun()
        except Exception as error:
            st.error(f"저장 실패: {str(error)[:150]}")

    target = "일간 토너먼트"
    slot = "current"

    if not items:
        st.caption("목록을 저장하면 랜덤 뽑기와 직접 선택을 쓸 수 있습니다.")
    else:
        st.caption("꼭 오늘만 다른 상품으로 하고 싶을 때만 아래를 쓰세요. 내일이 되면 자동으로 돌아갑니다.")
        col_rand, col_pick = st.columns(2)

        with col_rand:
            st.markdown("**🎲 랜덤으로 뽑기**")

            if st.button("랜덤 뽑기", key="arena_prize_random", type="primary", use_container_width=True):
                chosen = random.SystemRandom().choice(items)

                def mutate_random(d):
                    d["prizes"][slot] = {"name": chosen, "how": "random", "at": now_kst().isoformat()}

                try:
                    store.update(mutate_random)
                    st.balloons()
                    st.rerun()
                except Exception as error:
                    st.error(f"저장 실패: {str(error)[:150]}")

        with col_pick:
            st.markdown("**✋ 목록에서 직접 선택**")

            selected = st.selectbox("상품", items, key="arena_prize_select", label_visibility="collapsed")

            if st.button("이 상품으로 지정", key="arena_prize_set", use_container_width=True):
                def mutate_set(d):
                    d["prizes"][slot] = {"name": selected, "how": "manual", "at": now_kst().isoformat()}

                try:
                    store.update(mutate_set)
                    st.rerun()
                except Exception as error:
                    st.error(f"저장 실패: {str(error)[:150]}")

    if prizes.get(slot) and st.button("직접 바꾼 상품 취소 (자동으로 되돌리기)", key="arena_prize_clear"):
        try:
            store.update(lambda d: d["prizes"].__setitem__(slot, None))
            st.rerun()
        except Exception as error:
            st.error(f"저장 실패: {str(error)[:150]}")

    st.divider()
    st.markdown("#### 🔑 PIN 초기화")

    users = sorted(user["nick"] for user in data["users"].values())

    if users:
        target = st.selectbox("닉네임", users, key="arena_reset_nick")
        new_pin = st.text_input("새 PIN (숫자 4자리)", type="password", max_chars=4, key="arena_reset_pin")

        if st.button("PIN 바꾸기", key="arena_reset_go"):
            problem = store.check_pin(new_pin)

            if problem:
                st.error(problem)
            else:
                def mutate_pin(d):
                    user = d["users"][store.nick_key(target)]
                    user["pin_hash"] = store.hash_pin(new_pin, user["salt"])
                    user["fails"] = 0
                    user["locked_until"] = ""

                try:
                    store.update(mutate_pin)
                    st.success("바꿨습니다. 새 PIN을 참가자에게 알려 주세요.")
                except Exception as error:
                    st.error(f"저장 실패: {str(error)[:150]}")
    else:
        st.caption("아직 가입한 참가자가 없습니다.")

    st.divider()
    st.markdown("#### 👤 계정 이름 변경 · 삭제")

    if users:
        acc_target = st.selectbox("대상 닉네임", users, key="arena_acc_target")
        acc_new = st.text_input("새 닉네임 (한글·영문·숫자 2~12자)", key="arena_acc_new")

        if st.button("이름 바꾸기", key="arena_acc_rename"):
            outcome = {"problem": ""}

            def mutate_rename(d):
                outcome["problem"] = rename_user(d, acc_target, acc_new)

            try:
                store.update(mutate_rename)
            except Exception as error:
                outcome["problem"] = f"저장 실패: {str(error)[:150]}"

            if outcome["problem"]:
                st.error(outcome["problem"])
            else:
                if state.get("arena_nick") == acc_target:
                    state["arena_nick"] = acc_new.strip()

                state["arena_admin_msg"] = f"'{acc_target}' → '{acc_new.strip()}' 로 바꿨습니다. 투표 기록도 함께 옮겨졌어요."
                st.rerun()

        st.caption("삭제하면 그 참가자의 모든 투표 기록이 사라지고 지난 순위·적중률에서도 빠집니다. 되돌릴 수 없어요.")
        confirmed = st.checkbox(f"'{acc_target}' 계정과 투표 기록을 삭제합니다", key="arena_acc_confirm")

        if st.button("계정 삭제", key="arena_acc_delete", disabled=not confirmed):
            if state.get("arena_nick") == acc_target:
                st.error("지금 로그인한 계정은 지울 수 없어요. 로그아웃하거나 다른 계정으로 로그인한 뒤 지워 주세요.")
            else:
                outcome = {"problem": ""}

                def mutate_delete(d):
                    outcome["problem"] = delete_user(d, acc_target)

                try:
                    store.update(mutate_delete)
                except Exception as error:
                    outcome["problem"] = f"저장 실패: {str(error)[:150]}"

                if outcome["problem"]:
                    st.error(outcome["problem"])
                else:
                    state["arena_admin_msg"] = f"'{acc_target}' 계정을 삭제했습니다."
                    st.rerun()

    st.divider()
    st.markdown("#### 💰 계정 돈 넣기 · 빼기")

    if users:
        pay_nick = st.selectbox("대상 닉네임", users, key="arena_pay_nick")
        pay_key = store.nick_key(pay_nick)
        today_kst = now_kst()
        acct = wallet.season_account(data, pay_key, today_kst.year, today_kst.month)
        st.caption(f"{today_kst.month}월 시즌 잔고 **{wallet.won(acct['balance'])}** (이번 달 관리자 조정 합계 {wallet.won(acct['adjust'], sign=True)}) · 시즌이 바뀌는 1일에는 조정도 초기화돼요.")
        pay_mode = st.radio("작업", ["➕ 넣기", "➖ 빼기"], horizontal=True, key="arena_pay_mode")
        pay_amount = st.number_input("금액(원)", min_value=0, max_value=1_000_000_000, value=1_000_000, step=100_000, key="arena_pay_amt")
        pay_note = st.text_input("메모 (선택)", max_chars=40, key="arena_pay_note")
        delta = int(pay_amount) * (1 if pay_mode.startswith("➕") else -1)
        after = acct["balance"] + delta
        st.caption(f"적용 후 잔고 {wallet.won(after)}")

        if st.button("적용", key="arena_pay_go", type="primary", disabled=pay_amount <= 0 or after < 0):
            def mutate_pay(d):
                entry = d["shop"].setdefault(pay_key, {})
                entry.setdefault("adjust", []).append({
                    "at": now_kst().isoformat(timespec="seconds"), "month": f"{today_kst.year:04d}-{today_kst.month:02d}", "amount": delta, "note": pay_note.strip(),
                })
                del entry["adjust"][:-200]

            try:
                store.update(mutate_pay)
                state["arena_admin_msg"] = f"'{pay_nick}' 계정에 {wallet.won(delta, sign=True)} 반영했어요. (잔고 {wallet.won(after)})"
                st.rerun()
            except Exception as error:
                st.error(f"저장 실패: {str(error)[:150]}")

        if after < 0:
            st.error("잔고가 0원 밑으로 내려가서 뺄 수 없어요.")

        rows = ((data.get("shop") or {}).get(pay_key) or {}).get("adjust") or []

        if rows:
            st.caption("최근 조정 기록")
            st.dataframe([{"시각": r.get("at", "")[:16].replace("T", " "), "금액": wallet.won(int(r.get("amount", 0)), sign=True), "메모": r.get("note", "")} for r in reversed(rows[-10:])], hide_index=True, use_container_width=True)

    st.divider()
    st.markdown("#### 🎛 기능 켜기 · 끄기")
    st.caption("끈 기능은 참가자 화면에서 사라지고 서버에서도 막혀요. 다시 켜면 그대로 돌아와요. (기록은 지워지지 않아요)")
    current = {fid: flags.on(data, fid) for fid in flags.IDS}
    wanted = {}

    for fid, label, hint in flags.FEATURES:
        wanted[fid] = st.toggle(label, value=current[fid], key=f"arena_flag_{fid}", help=hint)

    if wanted != current:
        if st.button("기능 설정 저장", key="arena_flag_save", type="primary"):
            try:
                store.update(lambda d: flags.set_flags(d, wanted))
                state["arena_admin_msg"] = "기능 설정을 저장했어요. " + (", ".join(label for fid, label, _ in flags.FEATURES if not wanted[fid]) + " 꺼짐" if not all(wanted.values()) else "모두 켜져 있어요.")
                st.rerun()
            except Exception as error:
                st.error(f"저장 실패: {str(error)[:150]}")
    else:
        st.caption("변경한 내용이 없어요." if all(current.values()) else "꺼 둔 기능: " + ", ".join(label for fid, label, _ in flags.FEATURES if not current[fid]))

    try:
        import arena_chat

        msgs = arena_chat.recent(300)
        st.caption(f"💬 채팅에 지금 {len(msgs)}개의 글이 있어요. (1시간이 지나면 자동으로 지워져요)")

        if msgs and st.button("채팅 전부 비우기", key="arena_chat_clear"):
            arena_chat.clear()
            state["arena_admin_msg"] = "채팅을 모두 비웠어요."
            st.rerun()
    except Exception:
        pass

    st.divider()
    _render_reports_admin(data)

    st.divider()

    # 판정 점검 · 수정 도구 (종가 확인 / 다시 판정 / 등락률 직접 입력)
    arena_fix.render_fix_tools(store, logic, arena_prices, now_kst, day_text, judge_pending)

    st.divider()

    if st.button("판정 다시 시도", key="arena_judge_force"):
        message = judge_pending(force=True)

        if message:
            st.error(message)
        else:
            st.success("판정을 확인했습니다. 다른 탭을 누르면 결과가 반영됩니다.")


# ===============================================================
# 화면
# ===============================================================

def main():
    now = now_kst()
    day = logic.active_round_date(now)

    md(ui.css_only())

    # 8시 전에는 대진을 만들지도 공개하지도 않습니다. (관리자 테스트 모드는 예외)
    if logic.phase(day, now) == "before" and not st.session_state.get("arena_admin"):
        data, round_error = store.load_cached(), ""
    else:
        data, round_error = ensure_round(day)

    ui.set_avatars(data.get("users"))
    skins.set_equipped(data)
    apply_tiers(data)

    judged_at = st.session_state.get("arena_judge_at")
    judge_error = judge_pending()

    # 판정을 실제로 실행했을 때만(2분 간격) 결과가 바뀌었을 수 있으니 다시 읽음
    if st.session_state.get("arena_judge_at") != judged_at:
        data = store.load_cached()
        ui.set_avatars(data.get("users"))
        skins.set_equipped(data)
        apply_tiers(data)

    try:   # 로또: 추첨 시각이 지난 회차를 처리하고 당첨금을 계좌에 적립 (처리할 게 없으면 아무것도 안 함)
        import arena_lotto

        if flags.on(data, "lotto") and arena_lotto.due_rounds(data, now):
            store.update(lambda d: arena_lotto.settle(d, now))
            data = store.load_cached()
            ui.set_avatars(data.get("users"))
            skins.set_equipped(data)
            apply_tiers(data)

        due = arena_lotto.due_official(data, now) if flags.on(data, "lotto") else []

        if due:   # 동행복권 구매 정산: 공식 결과를 읽을 수 있는 회차만 (못 읽으면 다음 실행에 다시)
            found = arena_lotto.fetch_official(due)

            if found:
                store.update(lambda d: arena_lotto.settle_official(d, found, now))
                data = store.load_cached()
                ui.set_avatars(data.get("users"))
                skins.set_equipped(data)
                apply_tiers(data)
    except Exception:
        pass

    # 티어 날개 그림(지금 참가자들이 가진 티어 것만)
    md(tier.css())
    md(f"<style>{arena_info.CSS}{skins.CSS}</style>")

    try:   # 터미널 스타일 공통 테마 (검정 + 주황 번호 머리띠)
        import terminal_theme

        md(f"<style>{terminal_theme.GLOBAL_CSS}</style>")
    except Exception:
        pass

    on_phone = mobile.is_mobile()

    if on_phone:   # 휴대폰 전용 화면: PC 화면과 CSS·배치가 따로 있습니다 (arena_mobile.py)
        md(f"<style>{mobile.CSS}</style>")

    render_diag()

    # 투표가 열리기 전(예: 장마감 후 저녁)에는 '내일 열려요' 안내 아래에 가장 최근 대결 결과를 계속 보여 줍니다.
    before_open = logic.phase(day, now) == "before" and not st.session_state.get("arena_admin")
    past_keys = [k for k in data["rounds"] if k < day.isoformat()] if before_open else []
    prev_day = datetime.date.fromisoformat(max(past_keys)) if past_keys else None
    view_day = prev_day or day

    monday = logic.week_start(view_day)
    friday = monday + datetime.timedelta(days=4)

    md(
        '<div style="padding:2px 2px 6px"><div style="display:flex;align-items:baseline;justify-content:space-between;gap:8px;flex-wrap:wrap">'
        '<span style="font-size:24px;font-weight:900;font-style:italic;color:#fff;line-height:1.2">주식 대결 <b style="color:var(--green,#4ade80)">브래킷</b></span>'
        f'<span style="font-size:12.5px;color:#9e9ea6">{day_text(monday)} – {day_text(friday)}</span></div>'
        '<div style="margin-top:3px;font-size:12.5px;color:#a3a3ab">투표 08:00~08:59 · 15:40 이후 확정 · 꼴찌가 쏩니다</div></div>'
    )

    render_season_banner(data, now)
    render_round_strip(data, now, view_day)
    render_prize(data)

    nick = render_account(data)

    if nick:   # 업적은 내 통계 탭을 열지 않아도 달성하는 대로 저장돼요 (스킨·칭호 즉시 해방)
        try:
            shop.sync(data, nick, (tier._STATS.get(nick) or {}).get("lp", 0))
            skins.set_equipped(data)
        except Exception:
            pass

    # 채팅·제보 상자는 항상 같은 '그릇' 하나 안에 그려요.
    # (열고 닫을 때 화면 위쪽 요소 개수가 바뀌면, 아래쪽 포커 화면이 통째로 새로 불러와져서 처음으로 돌아갔어요)
    with st.container(key="dock_root"):
        st.markdown("<style>.st-key-dock_root{height:0!important;min-height:0!important;overflow:visible!important}</style>", unsafe_allow_html=True)

        try:
            import arena_radar_ui

            arena_radar_ui.render_dock(data, nick, now.date() if hasattr(now, "date") else datetime.date.today())
        except Exception:
            pass

    if judge_error:
        st.warning(judge_error)

        if "HTTP 403" in judge_error or "IP address not allowed" in judge_error:
            try:
                from ip_notice import render_ip_help

                render_ip_help("ip_help_arena")
            except Exception:
                pass

    if on_phone:   # 아래쪽 탭바 (엄지로 닿는 곳)
        with st.container(key=mobile.NAV_KEY):
            tab_home, tab_play, tab_result, tab_stats, tab_rank, tab_shop, tab_admin = lazy_tabs(tab_names(*mobile.TAB_LABELS))

        try:
            import streamlit.components.v1 as components

            components.html(mobile.NAV_JS, height=0)
        except Exception:
            pass
    else:
        tab_home, tab_play, tab_result, tab_stats, tab_rank, tab_shop, tab_admin = lazy_tabs(
            tab_names("🏠 홈", "🎯 오늘의 대결", "📋 결과·내 기록", "📊 내 통계", "🏆 랭킹", "🛒 상점", "🔧 관리자")
        )

    if is_open(tab_home):
        with tab_home:
            try:
                import arena_home

                arena_home.render(data, nick)
            except Exception as error:
                st.warning(f"홈 화면을 불러오지 못했어요: {str(error)[:150]}")

    if is_open(tab_play):
        with tab_play:
            render_play(data, nick, day, round_error)

            if prev_day:
                md(ui.frag(ui.section(f"{day_text(prev_day)} 대결 결과", "📋")))
                render_play(data, nick, prev_day, "")

    if is_open(tab_result):
        with tab_result:
            render_results(data, nick)

    if is_open(tab_stats):
        with tab_stats:
            render_mystats(data, nick)

    if is_open(tab_rank):
        with tab_rank:
            render_ranking(data, nick)

    if is_open(tab_shop):
        with tab_shop:
            shop.render_shop(data, nick, now.date())

    if is_open(tab_admin):
        with tab_admin:
            render_admin(data)

    st.caption(DISCLAIMER)


main()