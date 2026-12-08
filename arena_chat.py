"""실시간 채팅 (서버 메모리에만 저장).

- 저장소(깃허브)를 쓰지 않아서 아무리 많이 써도 저장 부하가 없어요.
- 1시간이 지난 글은 읽거나 쓸 때마다 지워요. 앱이 재시작하면 대화는 비워져요. (채팅은 휘발되는 용도)
- 닉네임당 1.5초에 한 번만 보낼 수 있어요. 한 번에 최대 200자, 전체 최대 300개."""

import threading
import time
import uuid

import streamlit as st

KEEP_SECONDS = 3600
MAX_TEXT = 200
MAX_MSGS = 300
GAP = 1.5


@st.cache_resource
def _room():
    return {"lock": threading.Lock(), "msgs": [], "last": {}, "seen": {}}


def _prune(room, now):
    room["msgs"][:] = [m for m in room["msgs"] if now - m["t"] < KEEP_SECONDS][-MAX_MSGS:]


def post(nick, text="", kind="text", pos=None):
    """문제가 있으면 안내 문구, 없으면 ''."""

    text = " ".join(str(text or "").split())[:MAX_TEXT]

    if kind == "text" and not text:
        return "내용을 입력해 주세요."

    if kind == "pos" and not pos:
        return "공유할 포지션이 없어요."

    room, now = _room(), time.time()

    with room["lock"]:
        if now - room["last"].get(nick, 0) < GAP:
            return "너무 빨리 보내고 있어요. 잠깐만 기다려 주세요."

        room["last"][nick] = now
        _prune(room, now)
        room["msgs"].append({"id": uuid.uuid4().hex[:8], "t": now, "nick": str(nick)[:12], "text": text, "kind": kind, "pos": pos})

    return ""


def recent(limit=60):
    room, now = _room(), time.time()

    with room["lock"]:
        _prune(room, now)

        return list(room["msgs"][-limit:])


def clear():
    room = _room()

    with room["lock"]:
        room["msgs"].clear()


def remove(mid):
    room = _room()

    with room["lock"]:
        room["msgs"][:] = [m for m in room["msgs"] if m["id"] != mid]


ONLINE_SECONDS = 180


def touch(nick):
    """지금 이 닉네임이 접속해 있다고 표시해요."""

    room = _room()

    with room["lock"]:
        now = time.time()
        room["seen"][str(nick)] = now

        for k in [k for k, t in room["seen"].items() if now - t > ONLINE_SECONDS * 3]:
            room["seen"].pop(k, None)


def online():
    room, now = _room(), time.time()

    with room["lock"]:
        return sum(1 for t in room["seen"].values() if now - t <= ONLINE_SECONDS)


def unread(since, me):
    """since(시각) 이후에 다른 사람이 쓴 글 수."""

    return sum(1 for m in recent(MAX_MSGS) if m["t"] > since and m["nick"] != me)
