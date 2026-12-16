"""온라인 포커 ↔ 내 계좌(원) 정산.

- 입장·리바인: 20,000원을 계좌에서 먼저 빼고, '에스크로(맡겨둔 돈)' 기록을 남겨요.
- 나갈 때: 방장이 방 서버(Firebase)에 남긴 '현금 기록'(칩 수)을 읽어서 그 금액을 계좌에 넣어요.
  화면(브라우저)이 보내는 금액은 믿지 않고, 항상 방 서버에서 직접 읽어요.
- 화면을 그냥 닫은 경우에도 다음에 포커를 열 때 자동으로 정산돼요 (방 서버에 남은 기록 기준).
- 칩 1개 = 1원. 한 번에 정산되는 최대 금액은 CAP 원이에요.
"""

import datetime
import time

import requests
import streamlit as st

import arena_store as store

BUY = 20_000
CAP = 1_000_000
REFUND_AFTER = 120      # 방에 앉지 못한 바이인을 돌려주기까지 기다리는 시간(초)
STALE_MS = 90_000       # 방장이 이만큼 소식이 없으면 방이 멈춘 것으로 보고 남은 칩을 정산
KST = datetime.timezone(datetime.timedelta(hours=9))

_AUTH = {"tok": None, "exp": 0.0}


def _cfg():
    try:
        cfg = st.secrets["firebase"]
        return str(cfg["apiKey"]).strip(), str(cfg["databaseURL"]).strip().rstrip("/")
    except Exception:
        return None, None


def _token(key):
    if _AUTH["tok"] and time.time() < _AUTH["exp"]:
        return _AUTH["tok"]

    r = requests.post(
        f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={key}",
        json={"returnSecureToken": True},
        timeout=8,
    )
    r.raise_for_status()
    j = r.json()
    _AUTH["tok"], _AUTH["exp"] = j["idToken"], time.time() + 3000

    return _AUTH["tok"]


def _get(path):
    """방 서버(Firebase) 읽기. 없으면 None."""

    key, db = _cfg()

    if not key:
        raise RuntimeError("firebase 설정이 없어요")

    r = requests.get(f"{db}/{path}.json", params={"auth": _token(key)}, timeout=8)
    r.raise_for_status()

    return r.json()


def _now():
    return datetime.datetime.now(KST)


def _balance(data, key, now):
    import arena_wallet as wallet

    return wallet.season_account(data, key, now.year, now.month)["balance"]


def _adjust(data, key, amount, note, now):
    entry = data.setdefault("shop", {}).setdefault(key, {})
    entry.setdefault("adjust", []).append({
        "at": now.isoformat(timespec="seconds"), "amount": int(amount),
        "month": f"{now.year:04d}-{now.month:02d}", "note": note,
    })


def _box(data, key):
    box = data.setdefault("poker", {}).setdefault(key, {"esc": [], "done": []})
    box.setdefault("esc", [])
    box.setdefault("done", [])

    return box


def balance(nick, data=None):
    data = data or store.load_cached()
    key = store.nick_key(nick)

    if key not in (data.get("users") or {}):
        return None

    return _balance(data, key, _now())


def buyin(nick, bid, room, uid, jid):
    """(성공 여부, 안내). 같은 bid 로 다시 불러도 한 번만 빼요."""

    key = store.nick_key(nick)
    now = _now()
    bid, room, uid, jid = (str(x or "")[:40] for x in (bid, room, uid, jid))

    if not (bid and room and uid and jid):
        return False, "요청이 올바르지 않아요."

    def mutate(d):
        if key not in (d.get("users") or {}):
            return False, "회원 정보를 찾지 못했어요."

        box = _box(d, key)

        if any(e["id"] == bid for e in box["esc"]):
            return True, "이미 처리됐어요."

        if len(box["esc"]) >= 30:
            return False, "정산 대기 중인 바이인이 너무 많아요. 잠시 뒤 다시 해 주세요."

        if _balance(d, key, now) < BUY:
            return False, f"계좌 잔고가 부족해요. ({BUY:,}원 필요)"

        _adjust(d, key, -BUY, f"포커 바이인 {room}", now)
        box["esc"].append({"id": bid, "room": room, "uid": uid, "j": jid, "amt": BUY, "at": now.isoformat(timespec="seconds"), "ts": time.time()})

        return True, f"{BUY:,}원이 계좌에서 빠졌어요."

    return store.update(mutate)


def _decide(esc_group, key):
    """한 자리(방·uid·jid)의 정산 금액을 방 서버에서 읽어 정해요. (금액 or None=아직 진행 중, 설명)"""

    room, uid, jid = esc_group[0]["room"], esc_group[0]["uid"], esc_group[0]["j"]
    spent = sum(e["amt"] for e in esc_group)
    age = time.time() - min(e.get("ts", 0) for e in esc_group)
    rec = _get(f"rooms/{room}/cash/{uid}")

    if isinstance(rec, dict) and rec.get("j") == jid and rec.get("k") == key:
        return min(max(int(rec.get("a", 0)), 0), CAP), "정산"

    pub = _get(f"rooms/{room}/pub")

    if not isinstance(pub, dict):
        return (spent, "환불(방 없음)") if age > REFUND_AFTER else (None, "")

    waiting = any(isinstance(q, dict) and q.get("u") == uid and q.get("j") == jid for q in _as_list(pub.get("wq")))
    seats = _as_list(pub.get("seats"))
    mine = None

    for i, s in enumerate(seats):
        if isinstance(s, dict) and s.get("u") == uid and s.get("j") == jid and s.get("h") and s.get("k") == key:
            mine = i

    if mine is None:
        if waiting or age <= REFUND_AFTER:
            return None, ""

        return spent, "환불(자리 없음)"

    stale = (time.time() * 1000 - float(pub.get("hbt") or 0)) > STALE_MS if pub.get("hbt") else False

    if not stale and pub.get("st") != "closed":
        return None, ""

    plist = _as_list(pub.get("P"))
    p = plist[mine] if mine < len(plist) and isinstance(plist[mine], dict) else {}
    chips = int(p.get("c", 0)) + (0 if pub.get("res") else int(p.get("t", 0)))

    return min(max(chips, 0), CAP), "정산(방 멈춤)"


def _as_list(x):
    if isinstance(x, list):
        return x

    if isinstance(x, dict):
        return [x[k] for k in sorted(x, key=lambda v: int(v) if str(v).isdigit() else 0)]

    return []


def settle(nick, data=None):
    """맡겨둔 바이인 중 정산할 수 있는 것을 정산해요. 안내 문구 목록을 돌려줘요."""

    key = store.nick_key(nick)
    data = data or store.load()
    box = ((data.get("poker") or {}).get(key)) or {}
    esc = box.get("esc") or []

    if not esc:
        return []

    groups = {}

    for e in esc:
        groups.setdefault((e["room"], e["uid"], e["j"]), []).append(e)

    decided = []

    for gk, rows in groups.items():
        try:
            amount, why = _decide(rows, key)
        except Exception:
            continue

        if amount is not None:
            decided.append((gk, rows, amount, why))

    if not decided:
        return []

    now = _now()
    notes = []

    def mutate(d):
        b = _box(d, key)

        for gk, rows, amount, why in decided:
            ids = {e["id"] for e in rows}
            live = [e for e in b["esc"] if e["id"] in ids]

            if not live:
                continue

            tag = f"{gk[0]}/{gk[2]}"

            if tag in b["done"]:
                b["esc"] = [e for e in b["esc"] if e["id"] not in ids]
                continue

            b["esc"] = [e for e in b["esc"] if e["id"] not in ids]
            b["done"].append(tag)
            del b["done"][:-300]

            if amount > 0:
                _adjust(d, key, amount, f"포커 {why} {gk[0]}", now)

            spent = sum(e["amt"] for e in live)
            notes.append(f"{why}: {amount:,}원이 계좌에 들어왔어요 (넣은 돈 {spent:,}원 → {amount - spent:+,}원)")

    store.update(mutate)

    return notes
