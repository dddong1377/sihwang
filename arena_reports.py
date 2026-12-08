"""오류 제보함: 사용자가 오류를 적어 보내면 data["reports"] 에 쌓이고, 관리자가 모아서 확인해요."""

import datetime
import time

KST = datetime.timezone(datetime.timedelta(hours=9))
CATEGORIES = ["드래그 트레이딩", "주식·상점", "롱·숏", "채팅", "화면·표시", "기타"]
MAX_REPORTS = 300
MAX_TEXT = 600
LIMIT_PER_HOUR = 5


def _list(data):
    return data.setdefault("reports", [])


def mine(data, nick, limit=8):
    rows = [r for r in (data.get("reports") or []) if r.get("nick") == nick]

    return rows[::-1][:limit]


def add(data, nick, category, text, diag=None):
    """제보 한 건을 저장해요. 문제가 있으면 안내 문구를 돌려줘요 (없으면 None)."""

    text = (text or "").strip()

    if len(text) < 5:
        return "내용을 5자 이상 적어 주세요."

    rows = _list(data)
    now = time.time()

    if sum(1 for r in rows if r.get("nick") == nick and now - float(r.get("ts", 0)) < 3600) >= LIMIT_PER_HOUR:
        return f"1시간에 {LIMIT_PER_HOUR}건까지 보낼 수 있어요."

    rows.append({
        "id": f"{int(now * 1000):x}", "ts": now, "at": datetime.datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "nick": nick,
        "cat": category if category in CATEGORIES else "기타", "text": text[:MAX_TEXT], "diag": diag or {}, "state": "open",
    })
    del rows[:-MAX_REPORTS]

    return None


def set_state(data, rid, state):
    for r in _list(data):
        if r.get("id") == rid:
            r["state"] = state


def remove(data, rid):
    data["reports"] = [r for r in _list(data) if r.get("id") != rid]


def clear_done(data):
    data["reports"] = [r for r in _list(data) if r.get("state") != "done"]
