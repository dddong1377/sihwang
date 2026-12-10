"""롱·숏 + 레버리지 모의 포지션 (현물 매수·매도와 별도 기록). 계산만 하고 화면은 arena_invest_ui.py.

- 포지션 금액 = 수량 × 진입가, 증거금 = 포지션 금액 ÷ 레버리지 (증거금만 현금에서 묶임)
- 손익 = 롱: (현재가 − 진입가) × 수량 / 숏: (진입가 − 현재가) × 수량. 손실은 증거금까지만 (그 이상은 잃지 않아요)
- 손실이 증거금의 90%에 닿으면 강제 청산 (앱이 열려 있을 때 확인)
- 손절·익절 % 는 '증거금 대비 수익률'(레버리지가 반영된 값)이에요.
기록: data["invest"][key]["margin"] = [{id, month, code, name, dir, lev, qty, entry, margin, at, state, ...}]
요약: data["invest"][key]["margin_arch"] = {월: {종류: {n, wins, pnl, best, worst}}}  — 오래된 닫힌 기록을 접어 넣은 합계 (종류: drag / future / stock)
      실현손익(realized)과 통계는 상세 기록 + 요약을 더해서 계산하므로, 접어도 잔고와 손익은 그대로예요.
"""

import re
import uuid

MAX_LEV = 10
LIQ_LOSS = 0.9        # 증거금의 90% 손실이면 강제 청산
KEEP_CLOSED = 400     # 닫힌 기록은 최근 이만큼만 상세로 남겨요
COMPACT_AT = 700      # 닫힌 기록이 이만큼 넘으면 오래된 것을 요약으로 접어요 (몇 만 건이어도 저장 크기가 일정해요)
MAX_OPEN = 20


def rows_of(data, key, month=None):
    rows = (((data.get("invest") or {}).get(key) or {}).get("margin")) or []

    return [r for r in rows if month is None or r.get("month") == month]


def open_of(data, key, month):
    return [r for r in rows_of(data, key, month) if r.get("state") == "open"]


def pnl_of(p, price):
    raw = (price - p["entry"]) * p["qty"] if p["dir"] == "long" else (p["entry"] - price) * p["qty"]

    return max(raw, -p["margin"])


def liq_price(p):
    move = LIQ_LOSS / p["lev"]

    return p["entry"] * (1 - move) if p["dir"] == "long" else p["entry"] * (1 + move)


def view(p, price):
    """화면용 값: {…p, price, pnl, roe(증거금 대비 %), move(가격 변화 %), liq, value(증거금+손익)}"""

    price = price or p["entry"]
    pnl = pnl_of(p, price)
    move = (price / p["entry"] - 1) * 100 if p["dir"] == "long" else (1 - price / p["entry"]) * 100

    return {**p, "price": price, "pnl": pnl, "roe": pnl / p["margin"] * 100 if p["margin"] else 0.0, "move": move,
            "liq": liq_price(p), "value": p["margin"] + pnl}


def locked(data, key, month):
    return sum(p["margin"] for p in open_of(data, key, month))


def kind_of(r):
    """닫힌 기록의 종류: drag(드래그) / future(지수·코인 직접) / stock(주식 롱·숏)."""

    if r.get("reason") == "드래그":
        return "drag"

    return "future" if str(r.get("code", "")).startswith("IX:") else "stock"


def _arch(data, key):
    return (((data.get("invest") or {}).get(key) or {}).get("margin_arch")) or {}


def arch_stat(data, key, month=None, kind=None):
    """접어 둔 오래된 기록의 합계 {n, wins, pnl, best, worst}. month/kind 가 None 이면 전체."""

    out = {"n": 0, "wins": 0, "pnl": 0.0, "best": 0.0, "worst": 0.0}

    for m, kinds in _arch(data, key).items():
        if month is not None and m != month:
            continue

        for k, v in kinds.items():
            if kind is not None and k != kind:
                continue

            out["n"] += int(v.get("n", 0))
            out["wins"] += int(v.get("wins", 0))
            out["pnl"] += float(v.get("pnl", 0.0))
            out["best"] = max(out["best"], float(v.get("best", 0.0)))
            out["worst"] = min(out["worst"], float(v.get("worst", 0.0)))

    return out


def realized(data, key, month):
    return sum(r.get("pnl", 0.0) for r in rows_of(data, key, month) if r.get("state") == "closed") + arch_stat(data, key, month)["pnl"]


def compact(data, key):
    """닫힌 기록이 COMPACT_AT 건을 넘으면 오래된 것부터 KEEP_CLOSED 건만 남기고 월·종류별 합계로 접어요. 열린 포지션은 건드리지 않아요."""

    entry = (data.get("invest") or {}).get(key) or {}
    rows = entry.get("margin")

    if not rows:
        return 0

    closed = [r for r in rows if r.get("state") == "closed"]

    if len(closed) <= COMPACT_AT:
        return 0

    closed.sort(key=lambda r: (str(r.get("closed_at", "")), str(r.get("id", ""))))
    fold = closed[: len(closed) - KEEP_CLOSED]
    arch = entry.setdefault("margin_arch", {})

    for r in fold:
        slot = arch.setdefault(str(r.get("month", "")), {}).setdefault(kind_of(r), {"n": 0, "wins": 0, "pnl": 0.0, "best": 0.0, "worst": 0.0})
        pnl = float(r.get("pnl", 0.0))
        slot["n"] += 1
        slot["wins"] += 1 if pnl > 0 else 0
        slot["pnl"] += pnl
        slot["best"] = max(slot["best"], pnl)
        slot["worst"] = min(slot["worst"], pnl)

    gone = {id(r) for r in fold}
    rows[:] = [r for r in rows if id(r) not in gone]

    return len(fold)


def codes_open(data, key, month):
    return list(dict.fromkeys(p["code"] for p in open_of(data, key, month)))


def open_position(data, key, month, order, now_text):
    """order: {code,name,dir,lev,qty,price, rule?, usd?, fx?}. 현금 확인은 arena_invest.apply_margin_open 에서 해요. 문제가 있으면 문구."""

    code, direction = str(order.get("code") or ""), order.get("dir")
    idx = code.startswith("IX:")   # 지수·코인은 소수 수량(금액 기준)
    lev, price = int(order.get("lev") or 0), float(order.get("price") or 0)
    qty = float(order.get("qty") or 0) if idx else int(order.get("qty") or 0)

    if not code or direction not in ("long", "short") or not 1 <= lev <= MAX_LEV or qty < (0.000001 if idx else 1) or price <= 0:
        return "주문 내용이 올바르지 않아요."

    rows = data.setdefault("invest", {}).setdefault(key, {}).setdefault("margin", [])
    compact(data, key)

    if len([r for r in rows if r.get("month") == month and r.get("state") == "open"]) >= MAX_OPEN:
        return f"동시에 열 수 있는 포지션은 {MAX_OPEN}개까지예요."

    row = {"id": uuid.uuid4().hex[:8], "month": month, "code": code, "name": str(order.get("name") or code)[:30], "dir": direction, "lev": lev,
           "qty": qty, "entry": price, "margin": qty * price / lev, "at": now_text, "state": "open"}

    if idx:
        row["idx"] = True

    if order.get("usd"):
        row["usd"], row["fx"] = round(float(order["usd"]), 4), round(float(order.get("fx") or 0), 2)

    rule = order.get("rule") or {}

    if rule.get("stop") or rule.get("take"):
        row.update(rule_fields(rule.get("stop"), rule.get("take"), rule.get("auto"), rule.get("stop_sell"), rule.get("take_sell")))

    rows.append(row)

    return ""


def rule_fields(stop, take, auto, stop_sell=100, take_sell=100):
    stop = None if not stop else float(stop)
    take = None if not take else float(take)

    return {"stop": stop, "take": take, "auto": bool(auto), "stop_sell": max(1, min(100, int(stop_sell or 100))),
            "take_sell": max(1, min(100, int(take_sell or 100))), "stop_done": False, "take_done": False}


def set_rule(data, key, pid, stop, take, auto, stop_sell=100, take_sell=100):
    if stop is not None and stop != 0 and not (-95 <= float(stop) <= -1):
        return "손절은 −1% ~ −95% (증거금 대비) 사이로 정해 주세요."

    if take is not None and take != 0 and float(take) < 1:
        return "익절은 +1% 이상으로 정해 주세요."

    for p in rows_of(data, key):
        if p["id"] == pid and p.get("state") == "open":
            p.update(rule_fields(stop, take, auto, stop_sell, take_sell))

            return ""

    return "포지션을 찾지 못했어요."


def close_position(data, key, pid, price, reason, pct=100, now_text=""):
    """pct(1~100)%만큼 청산. 일부만 청산하면 닫힌 기록을 새로 만들고 남은 포지션을 줄여요. 문제가 있으면 문구."""

    rows = ((data.get("invest") or {}).get(key) or {}).get("margin") or []
    pos = next((p for p in rows if p["id"] == pid and p.get("state") == "open"), None)

    if not pos or not price or price <= 0:
        return "청산할 포지션을 찾지 못했어요."

    if pos.get("idx"):
        qty = pos["qty"] if pct >= 100 else pos["qty"] * pct / 100
    else:
        qty = pos["qty"] if pct >= 100 else max(1, pos["qty"] * int(pct) // 100)

    if qty >= pos["qty"]:
        pos.update({"state": "closed", "exit": price, "closed_at": now_text, "pnl": pnl_of(pos, price), "reason": reason})

        return ""

    ratio = qty / pos["qty"]
    part = {**pos, "id": uuid.uuid4().hex[:8], "qty": qty, "margin": pos["margin"] * ratio, "state": "closed", "exit": price,
            "closed_at": now_text, "reason": reason}
    part["pnl"] = pnl_of(part, price)
    pos["qty"] -= qty
    pos["margin"] -= part["margin"]
    rows.append(part)

    return ""


def mark_done(data, key, pid, kind):
    for p in rows_of(data, key):
        if p["id"] == pid:
            p[kind + "_done"] = True

    return ""


def breaches(views):
    """열린 포지션 중 규칙·청산 조건에 닿은 것: [{id, name, kind('liq'|'stop'|'take'), roe, qty, auto, sell_pct, partial, view}]"""

    out = []

    for v in views:
        if v["dir"] == "long" and v["price"] <= v["liq"] or v["dir"] == "short" and v["price"] >= v["liq"]:
            out.append({"id": v["id"], "name": v["name"], "kind": "liq", "roe": v["roe"], "qty": v["qty"], "auto": True, "sell_pct": 100, "partial": False, "view": v})
            continue

        stop, take = v.get("stop"), v.get("take")
        kind = "stop" if stop and v["roe"] <= stop and not v.get("stop_done") else "take" if take and v["roe"] >= take and not v.get("take_done") else None

        if not kind:
            continue

        pct = int(v.get(kind + "_sell") or 100)
        qty = v["qty"] if pct >= 100 else (v["qty"] * pct / 100 if v.get("idx") else max(1, v["qty"] * pct // 100))
        out.append({"id": v["id"], "name": v["name"], "kind": kind, "roe": v["roe"], "qty": qty, "auto": bool(v.get("auto")), "sell_pct": pct,
                    "partial": pct < 100 and qty < v["qty"], "view": v})

    return out
