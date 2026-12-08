"""토너먼트 계좌로 하는 자유 모의 주식 투자 (계산과 시세 조회. 화면은 arena_invest_ui.py).

규칙
- 돈은 토너먼트 계좌와 하나입니다. 계좌 잔고(시작금 + 대결 손익 - 상점 사용) 가 곧 현금의 출발점이에요.
- 대결 1판에 STAKE(100만원)를 거니 5판 몫인 RESERVE(500만원)는 늘 현금으로 남겨야 합니다.
  그 위의 돈만 원하는 종목을 사는 데 쓸 수 있어요. (사는 순간 현금이 500만원 밑으로 내려가면 거절)
- 사고파는 값은 그 순간 네이버 금융 현재가(장 마감 후엔 종가)이고 수수료·세금은 없습니다.
- 시즌(달)이 끝나면 들고 있던 종목은 그 달 마지막 거래일 종가로 정산돼요. 다음 달은 새 돈으로 다시 시작합니다.
- 저장하는 것은 '주문 기록'뿐이고, 보유 수량·평균단가·손익은 항상 기록에서 다시 계산합니다.
"""

import datetime
import re
import uuid
from concurrent.futures import ThreadPoolExecutor

import requests

import arena_flags as flags
import arena_global as glb
import arena_index as ix
import arena_margin as mg
import arena_wallet as wallet

RESERVE = 5 * wallet.STAKE
MAX_TRADES = 400   # 한 사람이 저장할 수 있는 주문 기록 수 (저장소 크기 보호)

_HEAD = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148",
    "Referer": "https://m.stock.naver.com/",
}


def month_text(year, month):
    return f"{year:04d}-{month:02d}"


# ---------------------------------------------------------------
# 기록 → 보유 종목
# ---------------------------------------------------------------

def trades_of(data, key, month=None):
    rows = (((data.get("invest") or {}).get(key) or {}).get("trades")) or []

    return [t for t in rows if month is None or t.get("month") == month]


def replay(trades):
    """주문 기록(오래된 순) → ({코드: {name, qty, cost}}, 실현손익). 평균단가 방식."""

    positions, realized = {}, 0.0

    for t in sorted(trades, key=lambda row: str(row.get("at", ""))):
        code, qty, price = t["code"], int(t["qty"]), float(t["price"])
        pos = positions.setdefault(code, {"name": t.get("name") or code, "qty": 0, "cost": 0.0})

        if t["side"] == "buy":
            pos["qty"] += qty
            pos["cost"] += qty * price
        else:
            sell = min(qty, pos["qty"])

            if sell <= 0:
                continue

            avg = pos["cost"] / pos["qty"]
            realized += (price - avg) * sell
            pos["qty"] -= sell
            pos["cost"] -= avg * sell

    return {code: pos for code, pos in positions.items() if pos["qty"] > 0}, realized


def cash_of(data, key, year, month):
    """지금 쓸 수 있는 현금 = 계좌 잔고 + 실현손익 - 보유 종목에 묶인 원가."""

    balance = wallet.season_account(data, key, year, month)["balance"]
    month_key = month_text(year, month)
    positions, realized = replay(trades_of(data, key, month_key))

    return int(round(balance + realized - sum(p["cost"] for p in positions.values()) + mg.realized(data, key, month_key) - mg.locked(data, key, month_key)))


def codes_of(data, key, month_key):
    """이 시즌에 가격이 필요한 종목 코드: 보유 현물 + 열린 롱·숏."""

    return list(dict.fromkeys(list(replay(trades_of(data, key, month_key))[0]) + mg.codes_open(data, key, month_key)))


def free_cash(data, key, year, month):
    """500만원을 남기고 주식을 사는 데 쓸 수 있는 돈 (0 이상)."""

    return max(0, cash_of(data, key, year, month) - RESERVE)


def summary(data, key, year, month, price_of):
    """{cash, free, holdings[], value, cost, unrealized, realized, equity, ret, balance, trades}

    price_of(code) → 현재가(없으면 None → 평균단가로 계산). 수익률은 시즌 시작금(1,000만원) 기준 총자산 수익률."""

    account = wallet.season_account(data, key, year, month)
    trades = trades_of(data, key, month_text(year, month))
    positions, realized = replay(trades)
    holdings, value, cost = [], 0.0, 0.0

    for code, pos in positions.items():
        avg = pos["cost"] / pos["qty"]
        price = price_of(code) or avg
        now = price * pos["qty"]
        holdings.append({
            "code": code, "name": pos["name"], "qty": pos["qty"], "avg": avg, "price": price, "value": now,
            "pnl": now - pos["cost"], "pct": (price / avg - 1) * 100 if avg else 0.0, "live": bool(price_of(code)),
        })
        value += now
        cost += pos["cost"]

    holdings.sort(key=lambda h: -h["value"])
    month_key = month_text(year, month)
    lev_views = [mg.view(p, price_of(p["code"])) for p in mg.open_of(data, key, month_key)]
    lev_views = [{**v, "live": bool(price_of(v["code"]))} for v in lev_views]
    lev_locked = sum(v["margin"] for v in lev_views)
    lev_unreal = sum(v["pnl"] for v in lev_views)
    lev_real = mg.realized(data, key, month_key)
    cash = account["balance"] + realized - cost + lev_real - lev_locked
    equity = cash + value + lev_locked + lev_unreal

    return {
        "cash": int(round(cash)), "free": max(0, int(round(cash - RESERVE))), "holdings": holdings,
        "value": value, "cost": cost, "unrealized": value - cost, "realized": realized, "equity": equity,
        "ret": (equity - wallet.START) / wallet.START * 100, "balance": account["balance"], "trades": trades,
        "account": account, "lev": lev_views, "lev_locked": lev_locked, "lev_unrealized": lev_unreal, "lev_realized": lev_real,
        "lev_closed": [r for r in mg.rows_of(data, key, month_key) if r.get("state") == "closed"],
    }


# ---------------------------------------------------------------
# 주문 (store.update 안에서 부르세요)
# ---------------------------------------------------------------

def apply_margin_open(data, key, year, month, order, now_text):
    """롱·숏 진입. 증거금을 내고도 예치금 500만원이 남아야 해요. 문제가 있으면 안내 문구, 없으면 ''."""

    code = str(order.get("code") or "")
    idx = ix.is_index(code)

    if not (re.fullmatch(r"\d{6}", code) or glb.is_symbol(code) or idx):
        return "종목 코드가 올바르지 않아요."

    if not data["users"].get(key):
        return "회원 정보를 찾지 못했습니다."

    if not flags.on(data, "margin"):
        return flags.off_text("margin")

    if idx and not flags.on(data, "index"):
        return flags.off_text("index")

    if not idx and glb.is_symbol(code) and not flags.on(data, "overseas"):
        return flags.off_text("overseas")

    if not idx:
        open_now, why = glb.regular_session(code)

        if not open_now:
            return why

    price, lev = float(order.get("price") or 0), int(order.get("lev") or 0)
    qty = float(order.get("qty") or 0) if idx else int(order.get("qty") or 0)

    if price > 0 and qty >= (0.000001 if idx else 1) and lev >= 1:
        margin = qty * price / lev
        cash = cash_of(data, key, year, month)

        if cash - margin < RESERVE:
            room = max(0, cash - RESERVE)

            return (f"예치금 {wallet.short_won(RESERVE)}은 남겨야 해요. 증거금 {wallet.won(margin)}이 필요한데 낼 수 있는 돈은 {wallet.won(room)}이에요. "
                    f"(레버리지를 높이거나 수량을 줄여 보세요)")

    return mg.open_position(data, key, month_text(year, month), order, now_text)


def apply_order(data, key, year, month, order, now_text):
    """order: {code, name, side, qty, price}. 문제가 있으면 안내 문구를, 괜찮으면 ''를 돌려주고 기록을 추가합니다."""

    code = str(order.get("code") or "")
    side = order.get("side")
    qty = int(order.get("qty") or 0)
    price = float(order.get("price") or 0)

    if not (re.fullmatch(r"\d{6}", code) or glb.is_symbol(code)) or side not in ("buy", "sell") or qty < 1 or price <= 0:
        return "주문 내용이 올바르지 않아요."

    if not data["users"].get(key):
        return "회원 정보를 찾지 못했습니다."

    if not flags.on(data, "invest"):
        return flags.off_text("invest")

    if side == "buy" and glb.is_symbol(code) and not flags.on(data, "overseas"):
        return flags.off_text("overseas")

    entry = data.setdefault("invest", {}).setdefault(key, {})
    trades = entry.setdefault("trades", [])

    if len(trades) >= MAX_TRADES:
        return f"주문 기록이 너무 많아요. (최대 {MAX_TRADES}건)"

    month_key = month_text(year, month)
    positions, _ = replay(trades_of(data, key, month_key))

    if side == "buy":
        cost = qty * price
        cash = cash_of(data, key, year, month)

        if cash - cost < RESERVE:
            room = max(0, cash - RESERVE)

            return (
                f"예치금 {wallet.short_won(RESERVE)}은 남겨야 해요. 지금 살 수 있는 최대 금액은 {wallet.won(room)}이에요."
                f" (현금 {wallet.won(cash)})"
            )
    else:
        held = positions.get(code, {}).get("qty", 0)

        if held < qty:
            return f"보유 수량({held}주)보다 많이 팔 수 없어요."

    row = {
        "id": uuid.uuid4().hex[:8], "month": month_key, "at": now_text, "code": code,
        "name": str(order.get("name") or code)[:30], "side": side, "qty": qty, "price": price,
    }

    if order.get("note"):
        row["note"] = str(order["note"])[:12]

    if order.get("usd"):
        row["usd"] = round(float(order["usd"]), 4)
        row["fx"] = round(float(order.get("fx") or 0), 2)

    trades.append(row)

    return ""


# ---------------------------------------------------------------
# 손절 · 익절 규칙 (평균단가 대비 %). 앱이 열려 있을 때만 확인해요 (백그라운드로 감시하지 않음)
# ---------------------------------------------------------------

MAX_PENDING = 20


MAX_ALERTS = 20


def alerts_of(data, key):
    return list((((data.get("invest") or {}).get(key) or {}).get("alerts")) or [])


def add_alert(data, key, code, name, trigger, price, now_text):
    """가격 알림: trigger 'ge'(이 가격 이상) / 'le'(이 가격 이하). 문제가 있으면 안내 문구."""

    code, price = str(code or ""), float(price or 0)

    if not (re.fullmatch(r"\d{6}", code) or glb.is_symbol(code) or ix.is_index(code)) or trigger not in ("ge", "le") or price <= 0:
        return "알림 내용이 올바르지 않아요."

    if not data["users"].get(key):
        return "회원 정보를 찾지 못했습니다."

    rows = data.setdefault("invest", {}).setdefault(key, {}).setdefault("alerts", [])

    if len(rows) >= MAX_ALERTS:
        return f"알림은 최대 {MAX_ALERTS}개까지예요."

    rows.append({"id": uuid.uuid4().hex[:8], "code": code, "name": str(name or code)[:30], "trigger": trigger, "price": price, "at": now_text})

    return ""


def remove_alert(data, key, aid):
    rows = ((data.get("invest") or {}).get(key) or {}).get("alerts")

    if rows is not None:
        rows[:] = [a for a in rows if a.get("id") != aid]

    return ""


def pending_of(data, key):
    return list((((data.get("invest") or {}).get(key) or {}).get("pending")) or [])


def add_pending(data, key, code, name, side, qty, trigger, price, now_text, mode="qty", extra=None):
    """예약 주문: trigger 'le'(이 가격 이하가 되면) / 'ge'(이 가격 이상이 되면). 문제가 있으면 안내 문구, 없으면 ''."""

    code = str(code or "")
    qty = int(qty or 0)
    price = float(price or 0)

    if mode == "pct" and not 1 <= qty <= 100:
        return "비율은 1~100% 사이로 정해 주세요."

    if not (re.fullmatch(r"\d{6}", code) or glb.is_symbol(code) or ix.is_index(code)) or side not in ("buy", "sell") or trigger not in ("le", "ge") or qty < 1 or price <= 0:
        return "예약 내용이 올바르지 않아요."

    if not data["users"].get(key):
        return "회원 정보를 찾지 못했습니다."

    if not flags.on(data, "pending"):
        return flags.off_text("pending")

    rows = data.setdefault("invest", {}).setdefault(key, {}).setdefault("pending", [])

    if len(rows) >= MAX_PENDING:
        return f"예약은 최대 {MAX_PENDING}건까지 걸 수 있어요."

    rows.append({"id": uuid.uuid4().hex[:8], "code": code, "name": str(name or code)[:30], "side": side, "qty": qty,
                 "trigger": trigger, "price": price, "at": now_text, "mode": "pct" if mode == "pct" else "qty", **(extra or {})})

    return ""


def cancel_pending(data, key, pending_id):
    rows = ((data.get("invest") or {}).get(key) or {}).get("pending")

    if rows is not None:
        rows[:] = [r for r in rows if r.get("id") != pending_id]

    return ""


def pending_qty(row, price, free, held_qty):
    """예약 수량. 비율 예약이면 매수는 '투자 가능 금액'의 %만큼, 매도는 '보유 수량'의 %만큼."""

    if row.get("mode") != "pct":
        return int(row["qty"])

    if row["side"] == "buy":
        return int(free * row["qty"] / 100 // price) if price else 0

    return max(1, int(held_qty * row["qty"] // 100)) if held_qty else 0


def pending_hit(row, price):
    if not price:
        return False

    return price <= row["price"] if row["trigger"] == "le" else price >= row["price"]


def pending_label(row):
    if row.get("kind") == "margin_open":
        return ("롱" if row.get("dir") == "long" else "숏") + f" {row.get('lev', 1)}배 진입 예약"

    if row.get("kind") == "margin_close":
        return "롱·숏 청산 예약"

    if row["side"] == "buy":
        return "매수 예약" if row["trigger"] == "le" else "돌파 매수 예약"

    return "손절 예약" if row["trigger"] == "le" else "익절 예약"


def delete_rule(data, key, code):
    rules = ((data.get("invest") or {}).get(key) or {}).get("rules")

    if rules is not None:
        rules.pop(str(code), None)

    return ""


def rules_of(data, key):
    return dict((((data.get("invest") or {}).get(key) or {}).get("rules")) or {})


def set_rule(data, key, code, stop, take, auto, stop_sell=100, take_sell=100):
    """stop: 음수 % (예 -8), take: 양수 % (예 15). 둘 다 비면 규칙 삭제. 문제가 있으면 안내 문구, 없으면 ''."""

    if not (re.fullmatch(r"\d{6}", str(code)) or glb.is_symbol(str(code))):
        return "종목 코드가 올바르지 않아요."

    stop = None if stop in (None, 0) else float(stop)
    take = None if take in (None, 0) else float(take)

    if stop is not None and not (-95 <= stop <= -0.5):
        return "손절은 -0.5% ~ -95% 사이로 정해 주세요."

    if take is not None and not (0.5 <= take <= 1000):
        return "익절은 +0.5% 이상으로 정해 주세요."

    entry = data.setdefault("invest", {}).setdefault(key, {})
    rules = entry.setdefault("rules", {})

    if stop is None and take is None:
        rules.pop(str(code), None)
    else:
        stop_sell = max(1, min(100, int(stop_sell or 100)))
        take_sell = max(1, min(100, int(take_sell or 100)))
        rules[str(code)] = {"stop": stop, "take": take, "auto": bool(auto), "stop_sell": stop_sell, "take_sell": take_sell}

    return ""


def breaches(holdings, rules):
    """보유 종목 중 규칙에 걸린 것 [{code, name, kind, pct, level, qty, auto, sell_pct, remain}]. 현재가를 못 구한 종목은 건너뜀.
    일부만 매도하는 규칙(예 50%)은 한 번 실행하면 '남은 수량'을 기록해 두고, 더 사서 수량이 늘기 전엔 다시 실행하지 않아요."""

    out = []

    for h in holdings:
        rule = rules.get(h["code"])

        if not rule or not h.get("live"):
            continue

        stop, take = rule.get("stop"), rule.get("take")
        kind = "stop" if stop is not None and h["pct"] <= stop else "take" if take is not None and h["pct"] >= take else None

        if not kind:
            continue

        done = rule.get(kind + "_done")

        if done is not None and h["qty"] <= done:
            continue

        sell_pct = int(rule.get(kind + "_sell") or 100)
        qty = h["qty"] if sell_pct >= 100 else max(1, h["qty"] * sell_pct // 100)
        out.append({"code": h["code"], "name": h["name"], "kind": kind, "pct": h["pct"], "level": stop if kind == "stop" else take,
                    "qty": qty, "auto": bool(rule.get("auto")), "sell_pct": sell_pct, "remain": h["qty"] - qty})

    return out


def mark_done(data, key, code, kind, remain):
    rule = (((data.get("invest") or {}).get(key) or {}).get("rules") or {}).get(str(code))

    if rule is not None:
        rule[kind + "_done"] = int(remain)

    return ""


# ---------------------------------------------------------------
# 시세 · 검색 (네이버 금융 공개 데이터)
# ---------------------------------------------------------------

def _num(value):
    try:
        return float(str(value).replace(",", "").replace("+", "").strip())
    except (TypeError, ValueError):
        return None


def quote(code, strict=False):
    """{name, price, change, pct, status, time} 또는 None. 장중엔 현재가, 마감 후엔 종가. 해외 심볼은 원화로 환산.
    strict=True 는 거래용: 코인은 업비트 값만 써요 (못 받으면 None)."""

    if ix.is_coin(code):
        return glb.coin_quote(ix.symbol_of(code), ix.NAMES.get(code, ""), fallback=not strict)

    if ix.is_index(code):
        return glb.index_quote(ix.symbol_of(code), ix.NAMES.get(code, ""))

    if glb.is_symbol(code):
        return glb.quote(code)

    try:
        response = requests.get(f"https://m.stock.naver.com/api/stock/{code}/basic", headers=_HEAD, timeout=6)

        if not response.ok:
            return None

        info = response.json()
        price = _num(info.get("closePrice"))

        if not price:
            return None

        change = _num(info.get("compareToPreviousClosePrice")) or 0.0
        pct = _num(info.get("fluctuationsRatio"))
        direction = str(((info.get("compareToPreviousPrice") or {}).get("name")) or "").upper()

        if direction in ("FALLING", "LOWER_LIMIT") and change > 0:
            change = -change

        if direction in ("FALLING", "LOWER_LIMIT") and pct is not None and pct > 0:
            pct = -pct

        if pct is None:
            prev = price - change
            pct = change / prev * 100 if prev else 0.0

        return {
            "name": str(info.get("stockName") or code), "price": price, "change": change, "pct": pct,
            "status": str(info.get("marketStatus") or ""), "time": str(info.get("localTradedAt") or "")[:16].replace("T", " "),
        }
    except Exception:
        return None


def search(query, limit=8):
    """이름 또는 코드 → [(코드, 이름, 시장)]."""

    query = str(query or "").strip()

    if not query:
        return []

    if re.fullmatch(r"[Aa]?\d{6}", query):
        code = re.sub(r"^[Aa]", "", query)
        found = quote(code)

        return [(code, found["name"] if found else code, "")]

    ascii_name = bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9.\- ]{0,19}", query))
    out = []

    try:
        response = requests.get("https://ac.stock.naver.com/ac", params={"q": query, "target": "stock"}, headers=_HEAD, timeout=6)
        for item in (response.json().get("items") or []):
            code = str(item.get("code") or "")

            if re.fullmatch(r"\d{6}", code):
                out.append((code, str(item.get("name") or code), str(item.get("typeName") or item.get("market") or "")))

            if len(out) >= limit:
                break

    except Exception:
        pass

    if ascii_name and len(out) < limit:
        seen = {c for c, _, _ in out}
        out += [r for r in (glb.search(query) or []) if r[0] not in seen][: limit - len(out)]

    return out


def quotes(codes):
    """여러 종목을 병렬로: {코드: quote}"""

    codes = list(dict.fromkeys(codes))

    if not codes:
        return {}

    with ThreadPoolExecutor(max_workers=5) as pool:
        return dict(zip(codes, pool.map(quote, codes)))


def settle_price(rows, year, month):
    """일봉 [(날짜, 종가)] 에서 그 달 마지막 거래일 종가 (시즌 종료 정산가). 없으면 None."""

    last = None
    end = datetime.date(year + (month == 12), month % 12 + 1, 1)

    for day, close in rows or []:
        if day < end and close:
            last = close

    return last


# ---------------------------------------------------------------
# 공시 · 뉴스 (arena_info 의 조회 함수를 그대로 씁니다)
# ---------------------------------------------------------------

def disclosures(code, count=8):
    return _feed("disclosure", code, count)


def news(code, count=8):
    return _feed("news", code, count)


def _feed(kind, code, count):
    import arena_info as info

    if kind == "disclosure":
        loaders = (
            lambda: info._json_list(f"https://m.stock.naver.com/api/stock/{code}/disclosure", {"page": 1, "pageSize": count}, "disclosure", code),
            lambda: info._html_list("news_notice.naver", code),
        )
    else:
        loaders = (
            lambda: info._json_list(f"https://m.stock.naver.com/api/news/stock/{code}", {"pageSize": count, "page": 1}, "news", code),
            lambda: info._html_list("news_news.naver", code),
        )

    for loader in loaders:
        try:
            items = info._recent(loader(), count)

            if items:
                return items
        except Exception:
            continue

    return []
