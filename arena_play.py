"""🃏 포커 화면 (직접 만든 Streamlit 컴포넌트: arena_poker/index.html).

- PLAY(컴퓨터와 하기): 가상 칩이라 계좌와 무관해요.
- ONLINE(사람들과 하기): 내 계좌(원)와 연결돼요. 입장·리바인은 20,000원, 나갈 때 남은 칩이 계좌로 돌아와요.
  Streamlit Secrets 의 [firebase] 설정이 있을 때만 켜져요."""

import time
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

_POKER = components.declare_component("arena_poker", path=str(Path(__file__).parent / "arena_poker"))


def _firebase():
    """Secrets 의 [firebase] apiKey / databaseURL 만 화면으로 넘겨요 (없으면 None)."""
    try:
        cfg = st.secrets["firebase"]
        key = str(cfg["apiKey"]).strip()
        url = str(cfg["databaseURL"]).strip()
        if key and url.startswith("https://"):
            return {"apiKey": key, "databaseURL": url}
    except Exception:
        pass
    return None


def _handle(msg, nick):
    """화면이 보낸 요청 처리. 금액은 화면 말을 믿지 않고 서버에서 정해요."""
    import arena_poker_bank as bank

    kind = msg.get("t")

    if kind == "buyin":
        ok, text = bank.buyin(nick, msg.get("bid"), msg.get("room"), msg.get("uid"), msg.get("j"))
        return {"ok": ok, "msg": text}

    if kind == "settle":
        notes = bank.settle(nick)
        return {"ok": True, "msg": " · ".join(notes)}

    return {"ok": False, "msg": "알 수 없는 요청이에요."}


def render(data=None, nick=None):
    st.caption("PLAY는 가상 칩이고, ONLINE은 내 계좌(원)와 연결돼요.")

    fb = _firebase()
    state = st.session_state
    bal, nk = None, ""

    if fb and nick:
        try:
            import arena_poker_bank as bank
            import arena_store as store

            nk = store.nick_key(nick)
            box = ((data or {}).get("poker") or {}).get(nk) or {}

            if box.get("esc") and time.time() - state.get("pk_last_settle", 0) > 20:   # 화면을 그냥 닫았던 판이 남아 있으면 자동 정산
                state["pk_last_settle"] = time.time()
                notes = bank.settle(nick)
                if notes:
                    st.toast(" · ".join(notes))

            bal = bank.balance(nick)
        except Exception:
            bal = None

    try:
        import arena_store as _store
        prizes = [str(x).strip() for x in ((data or {}).get("prizes") or {}).get("list") or list(_store.DEFAULT_PRIZES) if str(x).strip()]
    except Exception:
        prizes = []

    val = _POKER(key="poker", default=None, fb=fb, nick=nick or "", nk=nk, bal=bal, buy=20000, pz=prizes, ack=state.get("pk_ack"))

    if isinstance(val, dict) and val.get("id") and nick and fb:
        seen = state.setdefault("pk_seen", [])

        if val["id"] not in seen:
            seen.append(val["id"])
            del seen[:-60]

            try:
                ack = _handle(val, nick)
            except Exception as error:
                ack = {"ok": False, "msg": f"처리하지 못했어요 ({str(error)[:60]})"}

            try:
                import arena_poker_bank as bank

                ack["bal"] = bank.balance(nick)
            except Exception:
                pass

            ack["id"] = val["id"]
            state["pk_ack"] = ack
            st.rerun()
