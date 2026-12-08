"""토너먼트 모의 계좌.

규칙
- 모든 계정이 같은 돈으로 시작합니다. 시즌(=달)이 바뀌는 1일마다 START 로 새로 시작합니다.
- 대결 하나마다 STAKE 를 '내가 고른 종목'에 넣은 것으로 보고, 그날 그 종목의 등락률만큼 손익이 납니다.
  (고른 종목이 +3% → +3만원, -2% → -2만원)
- 고르지 않은 대결, 무효(시세 없음) 대결은 투자하지 않은 것으로 손익 0.
- 잔고 = 시작금 + 누적 손익 - 상점에서 쓴 돈 (그 달 안에서). 수익률 = (잔고 - 시작금) / 시작금.
- 저장하는 것은 투표 기록과 상점 구매 기록뿐이고, 잔고·손익은 항상 판정된 결과에서 다시 계산합니다.
  (그래서 판정을 바로잡으면 계좌도 자동으로 바로잡힙니다.)
"""

import datetime

START = 10_000_000
STAKE = 1_000_000


def won(value, sign=False):
    value = int(round(value))

    return f"{value:+,}원" if sign else f"{value:,}원"


def short_won(value, sign=False):
    """만원 단위로 짧게. 1,234,000 → 123.4만원"""

    man = value / 10_000
    text = f"{man:+,.1f}" if sign else f"{man:,.1f}"

    return text.replace(".0", "") + "만원"


def _pct_of(result, side):
    value = result.get(f"{side}_pct")

    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def day_bets(data, day, key):
    """그 날의 내 베팅 [{index, name, side, pct, pnl}]. 판정 전이거나 투표 기록이 없으면 None."""

    rec = data["rounds"].get(day)
    pick = (data["picks"].get(day) or {}).get(key)

    if not rec or rec.get("state") != "judged" or not pick:
        return None

    bets = []

    for index, choice in enumerate(pick.get("choices") or []):
        if choice not in ("a", "b") or index >= len(rec["results"]) or index >= len(rec["matches"]):
            continue

        pct = _pct_of(rec["results"][index], choice)

        if pct is None:
            continue

        bets.append({
            "index": index, "name": rec["matches"][index][choice]["name"], "side": choice,
            "pct": pct, "pnl": int(round(STAKE * pct / 100)),
        })

    return bets or None


def day_pnl(data, day, key):
    bets = day_bets(data, day, key)

    return None if bets is None else sum(b["pnl"] for b in bets)


def _spent(data, key, month_text):
    """그 달에 상점에서 쓴 돈 [(날짜, 금액)]."""

    log = ((data.get("shop") or {}).get(key) or {}).get("log") or []

    return [(str(row.get("at", ""))[:10], int(row.get("cost", 0))) for row in log if str(row.get("month", "")) == month_text]


def _adjusts(data, key, month_text):
    """관리자가 그 달에 넣거나 뺀 돈 [(시각, 금액, 메모)]."""

    rows = ((data.get("shop") or {}).get(key) or {}).get("adjust") or []

    return [(str(r.get("at", "")), int(r.get("amount", 0)), str(r.get("note", ""))) for r in rows if str(r.get("month", "")) == month_text]


def season_account(data, key, year, month):
    """한 시즌(달)의 계좌.

    {"start","pnl","spent","balance","ret","invested","days":[{day,pnl,equity}],"curve":[(라벨, 잔고)], "peak"}
    peak = 그 달 안에서 (시작금 + 누적 손익)이 가장 높았던 값 (구매로 줄어든 것은 빼지 않음: 업적용)."""

    month_text = f"{year:04d}-{month:02d}"
    spends = sorted(_spent(data, key, month_text))
    days = []
    pnl_total = 0
    invested = 0
    peak = START
    curve = [("시작", START)]

    for day in sorted(d for d, rec in data["rounds"].items() if rec.get("state") == "judged" and d.startswith(month_text)):
        bets = day_bets(data, day, key)

        if bets is None:
            continue

        pnl = sum(b["pnl"] for b in bets)
        pnl_total += pnl
        invested += STAKE * len(bets)
        peak = max(peak, START + pnl_total)
        spent_so_far = sum(cost for when, cost in spends if when <= day)
        equity = START + pnl_total - spent_so_far
        days.append({"day": day, "pnl": pnl, "equity": equity, "bets": len(bets)})
        curve.append((day[5:].replace("-", "/"), equity))

    spent = sum(cost for _, cost in spends)
    adjust = sum(amount for _, amount, _ in _adjusts(data, key, month_text))
    balance = START + pnl_total - spent + adjust

    return {
        "start": START, "pnl": pnl_total, "spent": spent, "adjust": adjust, "balance": balance,
        "ret": (balance - START) / START * 100, "invested": invested, "days": days, "curve": curve, "peak": peak,
    }


def current_account(data, key, today):
    return season_account(data, key, today.year, today.month)


def trading_peak(data, key):
    """지금까지 어느 달이든 '시작금 + 누적 손익'이 가장 높았던 값. (업적: 계좌 잔고 도달)"""

    months = sorted({d[:7] for d, rec in data["rounds"].items() if rec.get("state") == "judged"})
    best = START

    for month_text in months:
        year, month = int(month_text[:4]), int(month_text[5:7])
        best = max(best, season_account(data, key, year, month)["peak"])

    return best


def hit_miss_streaks(data, key):
    """시간순 적중/실패 연속 기록의 (최고 연속 적중, 최고 연속 실패). 무승부·무효·미선택은 건너뜁니다."""

    best_hit = best_miss = run_hit = run_miss = 0

    for day in sorted(d for d, rec in data["rounds"].items() if rec.get("state") == "judged"):
        rec = data["rounds"][day]
        pick = (data["picks"].get(day) or {}).get(key)

        if not pick:
            continue

        for index, choice in enumerate(pick.get("choices") or []):
            if choice not in ("a", "b") or index >= len(rec["results"]):
                continue

            winner = rec["results"][index]["winner"]

            if winner not in ("a", "b"):
                continue

            if choice == winner:
                run_hit += 1
                run_miss = 0
            else:
                run_miss += 1
                run_hit = 0

            best_hit = max(best_hit, run_hit)
            best_miss = max(best_miss, run_miss)

    return best_hit, best_miss


def perfect_days(data, key):
    """5개(3개 이상) 전부 맞힌 날 수."""

    count = 0

    for day, rec in data["rounds"].items():
        if rec.get("state") != "judged":
            continue

        pick = (data["picks"].get(day) or {}).get(key)

        if not pick:
            continue

        hits = total = 0

        for index, choice in enumerate(pick.get("choices") or []):
            if choice not in ("a", "b") or index >= len(rec["results"]):
                continue

            winner = rec["results"][index]["winner"]

            if winner in ("a", "b"):
                total += 1
                hits += int(choice == winner)

        count += int(total >= 3 and hits == total)

    return count


def month_board(data, year, month):
    """그 달 수익률 순위. 판정된 대결에 투자한 사람만. [{nick, ret, pnl, balance, days}] 수익률 순."""

    rows = []

    for key, user in (data.get("users") or {}).items():
        account = season_account(data, key, year, month)

        if account["days"]:
            rows.append({
                "nick": user["nick"], "ret": account["ret"], "pnl": account["pnl"],
                "balance": account["balance"], "days": len(account["days"]),
            })

    rows.sort(key=lambda r: (-r["ret"], -r["pnl"], r["nick"]))

    return rows


def past_seasons(data, key, today):
    """지난 시즌들 [(연, 월, 계좌)] 최근 순 (이번 달 제외, 투자 기록이 있는 달만)."""

    out = []

    for month_text in sorted({d[:7] for d, rec in data["rounds"].items() if rec.get("state") == "judged"}, reverse=True):
        year, month = int(month_text[:4]), int(month_text[5:7])

        if (year, month) >= (today.year, today.month):
            continue

        account = season_account(data, key, year, month)

        if account["days"]:
            out.append((year, month, account))

    return out
