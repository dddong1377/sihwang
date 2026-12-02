"""주식 대결(베타) 규칙. 화면·저장소와 분리해 두어 값만으로 검증할 수 있습니다.

규칙
- 하루 5대결(종목 2개씩). 시가총액 상위 종목에서 자동으로 짝을 짓습니다.
- 투표는 대결일 08:00~08:59에만 할 수 있습니다. 09:00이 되는 순간 투표할 수 없습니다.
  (그 시간 안에서는 몇 번이든 바꿀 수 있습니다.)
- 대결일 장마감(15:40 이후, 종가 확정) 뒤 두 종목의 '당일 등락률'을 비교해 높은 쪽이 승리합니다.
- 휴장·데이터 없음은 무효 처리하고 적중률에서 뺍니다. 등락률이 같으면 무승부(적중률에서 제외).

[수정 내역]
- day_return: 입력 순서와 상관없이 '당일 바로 직전 거래일 종가'를 기준으로 계산하도록 수정
  (날짜 정렬이 섞여 있어도 엉뚱한 날 종가가 기준이 되지 않음)
- 전 거래일 데이터가 너무 멀리 떨어져 있거나(누락 의심), 등락률이 상·하한가(±30%)를 넘으면
  잘못된 데이터로 보고 None(무효) 처리
- 등락률을 화면에 보이는 값(소수 둘째 자리)으로 반올림해 승패를 판정 (보이는 값과 승패가 어긋나지 않게)
- 판정 결과에 a_basis / b_basis(직전 종가 날짜·직전 종가·당일 종가)를 함께 저장 → 증권사 앱 수치와 바로 대조 가능
- rejudge_round: 이미 판정된 라운드를 올바른 종가로 다시 판정하는 도우미 추가
"""

import datetime
import math
import random

N_MATCHES = 5
OPEN_AT = datetime.time(8, 0)
DEADLINE = datetime.time(9, 0)
CLOSE_CONFIRM = datetime.time(15, 40)
GIVE_UP_AFTER = datetime.time(18, 0)   # 이 시각이 지나도 오늘 봉이 없으면 휴장으로 봄
DRAW_EPS = 0.005                        # 등락률 차이가 이보다 작으면 무승부(%p)
MIN_RANKED = {"week": 5, "month": 10, "all": 10}

MAX_PREV_GAP_DAYS = 10                  # 직전 종가가 이보다 오래전이면 데이터 누락으로 봄(추석·설 연휴 감안)
MAX_ABS_PCT = 30.0                      # 국내 주식 가격제한폭. 이를 넘는 등락률은 데이터 오류로 봄
PCT_DIGITS = 2                          # 화면에 보이는 소수 자리. 승패도 이 자리에서 판정

REASONS = (
    "선택 안 함",
    "실적 개선 가능성",
    "산업·업황 전망",
    "기관·외국인 수급",
    "낮은 밸류에이션",
    "차트·기술적 추세",
    "기타",
)


# ---------------------------------------------------------------
# 날짜
# ---------------------------------------------------------------

def next_weekday(day):
    day = day + datetime.timedelta(days=1)

    while day.weekday() >= 5:
        day += datetime.timedelta(days=1)

    return day


def active_round_date(now):
    """지금 참여할 수 있는(또는 가장 최근) 대결일.

    평일 장마감 전이면 오늘, 장마감 후나 주말이면 다음 평일입니다."""

    today = now.date()

    if today.weekday() < 5 and now.time() < CLOSE_CONFIRM:
        return today

    return next_weekday(today)


def deadline_of(day, tz=None):
    return datetime.datetime.combine(day, DEADLINE, tzinfo=tz)


def open_of(day, tz=None):
    return datetime.datetime.combine(day, OPEN_AT, tzinfo=tz)


def deadline_passed(day, now):
    return now >= deadline_of(day, now.tzinfo)


def phase(day, now):
    """'before'(투표 열리기 전) | 'open'(08:00~08:59) | 'closed'(09:00 이후)"""

    if now < open_of(day, now.tzinfo):
        return "before"

    if now >= deadline_of(day, now.tzinfo):
        return "closed"

    return "open"


# ---------------------------------------------------------------
# 대진
# ---------------------------------------------------------------

def make_matches(top, day_text, n=N_MATCHES):
    """top: [(종목코드, 종목명)] 시가총액 순. 시가총액이 비슷한 종목끼리 짝을 지어 n개 대결을 만듭니다."""

    if len(top) < n * 2:
        raise ValueError("대진을 만들 종목이 부족합니다.")

    rng = random.Random(f"mtnw-arena:{day_text}")
    picked = sorted(rng.sample(range(len(top)), n * 2))

    matches = []

    for i in range(0, n * 2, 2):
        a = top[picked[i]]
        b = top[picked[i + 1]]

        if rng.random() < 0.5:
            a, b = b, a

        matches.append({
            "a": {"symbol": a[0], "name": a[1]},
            "b": {"symbol": b[0], "name": b[1]},
        })

    return matches


# ---------------------------------------------------------------
# 판정
# ---------------------------------------------------------------

def day_return_detail(closes, day, max_gap_days=MAX_PREV_GAP_DAYS):
    """closes: [(date, 종가)] (순서 무관). 그날 등락률(%)과 계산 근거를 돌려줍니다.

    반환: (등락률 또는 None, 근거 dict 또는 None)
    근거 dict: {"prev_date", "prev", "close"} 또는 의심 사유 {"suspect": ...}

    - 기준은 '당일 바로 직전 날짜'의 종가입니다 (입력이 정렬되어 있지 않아도 동일).
    - 당일 종가가 없으면 None.
    - 직전 종가가 없거나, 너무 오래전이거나, 등락률이 ±30%를 넘으면 None(무효 후보)."""

    today_close = None
    prev_date = None
    prev_close = None

    for d, close in closes:
        if d == day:
            today_close = close
        elif d < day and (prev_date is None or d > prev_date):
            prev_date, prev_close = d, close

    if today_close is None:
        return None, None

    if not prev_close or prev_date is None:
        return None, {"suspect": "no_prev"}

    if (day - prev_date).days > max_gap_days:
        return None, {"suspect": "prev_gap", "prev_date": prev_date.isoformat()}

    pct = (today_close - prev_close) / prev_close * 100

    if abs(pct) > MAX_ABS_PCT:
        return None, {
            "suspect": "out_of_limit",
            "prev_date": prev_date.isoformat(),
            "prev": prev_close,
            "close": today_close,
        }

    return pct, {
        "prev_date": prev_date.isoformat(),
        "prev": prev_close,
        "close": today_close,
    }


def day_return(closes, day):
    """그날 등락률(%) 또는 None. (근거가 필요하면 day_return_detail 사용)"""

    return day_return_detail(closes, day)[0]


def judge_round(round_rec, closes_by_symbol, day, now):
    """판정 결과를 돌려줍니다.

    {"state": "wait" | "judged" | "void", "results": [...], "note": 안내}
    results 항목: {"a_pct", "b_pct", "winner": "a" | "b" | "draw" | "void", "a_basis", "b_basis"}
    """

    today = now.date()

    if day > today or (day == today and now.time() < CLOSE_CONFIRM):
        return {"state": "wait", "results": [], "note": "장마감 후 확정됩니다."}

    pcts = []
    market_open = False

    for match in round_rec["matches"]:
        pair = []

        for side in ("a", "b"):
            closes = closes_by_symbol.get(match[side]["symbol"]) or []
            value, basis = day_return_detail(closes, day)

            if value is not None:
                market_open = True
                value = round(value, PCT_DIGITS)

            pair.append((value, basis))

        pcts.append(pair)

    if not market_open:
        if day < today or now.time() >= GIVE_UP_AFTER:
            return {"state": "void", "results": [], "note": "휴장이거나 시세 데이터가 없어 무효 처리했습니다."}

        return {"state": "wait", "results": [], "note": "종가 데이터를 기다리는 중입니다."}

    results = []

    for (pa, a_basis), (pb, b_basis) in pcts:
        if pa is None or pb is None:
            winner = "void"
        elif abs(pa - pb) < DRAW_EPS:
            winner = "draw"
        else:
            winner = "a" if pa > pb else "b"

        results.append({
            "a_pct": pa,
            "b_pct": pb,
            "winner": winner,
            "a_basis": a_basis,
            "b_basis": b_basis,
        })

    return {"state": "judged", "results": results, "note": ""}


def rejudge_round(round_rec, closes_by_symbol, day, now):
    """이미 판정된 라운드를 올바른 종가 데이터로 다시 판정합니다.

    judge_round와 같은 결과 형식을 돌려주며, 저장은 호출하는 쪽에서 합니다.
    예) rec.update(rejudge_round(rec, closes_by_symbol, day, now)) 후 저장소에 저장
    """

    return judge_round(round_rec, closes_by_symbol, day, now)


# ---------------------------------------------------------------
# 집계
# ---------------------------------------------------------------

def wilson_lower(hits, total, z=1.64):
    """참여 횟수가 적은 사람이 우연히 100%가 되어 1위가 되지 않도록 하는 보정 점수(0~1)."""

    if total <= 0:
        return 0.0

    p = hits / total
    denominator = 1 + z * z / total
    centre = p + z * z / (2 * total)
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total)

    return max(0.0, (centre - margin) / denominator)


def user_stats(data, since=None):
    """{닉네임키: {"nick", "hits", "total", "rounds", "by_reason": {이유: [맞힘, 전체]}}}

    판정이 끝난 라운드의 선택만 셉니다. 무승부·무효·선택 안 한 대결은 제외합니다."""

    stats = {}

    for day, rec in data["rounds"].items():
        if rec.get("state") != "judged":
            continue

        if since and day < since:
            continue

        for key, pick in (data["picks"].get(day) or {}).items():
            user = data["users"].get(key)

            if not user:
                continue

            entry = stats.setdefault(key, {
                "nick": user["nick"], "hits": 0, "total": 0, "rounds": 0, "by_reason": {},
            })

            counted = False
            reasons = pick.get("reasons") or []

            for index, choice in enumerate(pick.get("choices") or []):
                if choice not in ("a", "b") or index >= len(rec["results"]):
                    continue

                winner = rec["results"][index]["winner"]

                if winner not in ("a", "b"):
                    continue

                hit = choice == winner
                counted = True
                entry["total"] += 1
                entry["hits"] += int(hit)

                reason = reasons[index] if index < len(reasons) else ""

                if reason and reason != REASONS[0]:
                    cell = entry["by_reason"].setdefault(reason, [0, 0])
                    cell[0] += int(hit)
                    cell[1] += 1

            if counted:
                entry["rounds"] += 1

    return stats


def ranking(stats, minimum):
    """(순위표, 집계 중) 목록. 순위표는 보정 점수 순입니다."""

    ranked, waiting = [], []

    for entry in stats.values():
        row = dict(entry)
        row["rate"] = entry["hits"] / entry["total"] if entry["total"] else 0.0
        row["score"] = wilson_lower(entry["hits"], entry["total"])

        (ranked if entry["total"] >= minimum else waiting).append(row)

    ranked.sort(key=lambda r: (-r["score"], -r["total"], r["nick"]))
    waiting.sort(key=lambda r: (-r["total"], r["nick"]))

    return ranked, waiting


def _round_scores(data, day):
    """판정이 끝난 라운드의 {닉네임키: (맞힘, 틀림)}. 셀 수 있는 선택이 없는 사람은 뺍니다.

    무승부·무효·선택하지 않은 대결은 세지 않습니다. 판정 전이거나 없는 라운드면 None."""

    rec = data["rounds"].get(day)

    if not rec or rec.get("state") != "judged":
        return None

    scores = {}

    for key, pick in (data["picks"].get(day) or {}).items():
        if key not in data["users"]:
            continue

        hits = misses = 0

        for index, choice in enumerate(pick.get("choices") or []):
            if choice not in ("a", "b") or index >= len(rec["results"]):
                continue

            winner = rec["results"][index]["winner"]

            if winner not in ("a", "b"):
                continue

            if choice == winner:
                hits += 1
            else:
                misses += 1

        if hits + misses:
            scores[key] = (hits, misses)

    return scores


def _standings(rows):
    """rows: [{"nick","hits","misses",...}] → 1등·꼴찌(동점은 모두). 맞힌 개수 많은 순, 같으면 틀린 개수 적은 순."""

    if not rows:
        return None

    rows.sort(key=lambda r: (-r["hits"], r["misses"], r["nick"]))

    best = (rows[0]["hits"], rows[0]["misses"])
    worst = (rows[-1]["hits"], rows[-1]["misses"])

    return {
        "rows": rows,
        "first": [r["nick"] for r in rows if (r["hits"], r["misses"]) == best],
        "last": [r["nick"] for r in rows if (r["hits"], r["misses"]) == worst],
        "tied_all": best == worst,
    }


def day_standings(data, day):
    """일간 토너먼트: 그날 라운드의 1등·꼴찌. 판정 전이거나 참가자가 없으면 None."""

    scores = _round_scores(data, day)

    if not scores:
        return None

    return _standings([
        {"nick": data["users"][key]["nick"], "hits": h, "misses": m}
        for key, (h, m) in scores.items()
    ])


def week_start(day):
    return day - datetime.timedelta(days=day.weekday())


def week_standings(data, monday):
    """주간 토너먼트: 그 주 월~금 일간 대결의 맞힌·틀린 개수를 합친 순위.

    각 행에 요일별 성적 "days": {요일 번호: (맞힘, 틀림)}이 들어 있습니다. 진행 중인 주도 현재까지 합산합니다."""

    totals = {}

    for offset in range(5):
        day = (monday + datetime.timedelta(days=offset)).isoformat()
        scores = _round_scores(data, day)

        for key, (h, m) in (scores or {}).items():
            row = totals.setdefault(key, {
                "nick": data["users"][key]["nick"], "hits": 0, "misses": 0, "days": {},
            })
            row["hits"] += h
            row["misses"] += m
            row["days"][offset] = (h, m)

    return _standings(list(totals.values()))


def week_complete(data, monday, now):
    """금요일 장마감(15:40) 이후이고 그 주 라운드가 모두 판정(또는 무효) 처리됐으면 True → 주간 우승·꼴찌 확정."""

    friday = monday + datetime.timedelta(days=4)

    if now < datetime.datetime.combine(friday, CLOSE_CONFIRM, tzinfo=now.tzinfo):
        return False

    rounds = [
        data["rounds"][(monday + datetime.timedelta(days=i)).isoformat()]
        for i in range(5)
        if (monday + datetime.timedelta(days=i)).isoformat() in data["rounds"]
    ]

    if not rounds:
        return False

    return all(rec.get("state", "open") != "open" for rec in rounds)


def pick_share(data, day, index):
    """해당 대결의 선택 비율 {'a': 명, 'b': 명}"""

    count = {"a": 0, "b": 0}

    for pick in (data["picks"].get(day) or {}).values():
        choices = pick.get("choices") or []

        if index < len(choices) and choices[index] in count:
            count[choices[index]] += 1

    return count



# ---------------------------------------------------------------
# 시즌(달력 기준 월간 누적) · 개인 심화 통계
# ---------------------------------------------------------------

MIN_SEASON = 10        # 시즌 순위에 들어가려면 그 달에 판정된 선택이 이만큼은 있어야 함
BANNER_DAYS = 7        # 시즌 MVP 배너를 거는 기간(다음 달 1일부터 7일간)


def month_bounds(year, month):
    first = datetime.date(year, month, 1)
    last = (datetime.date(year + (month == 12), month % 12 + 1, 1)) - datetime.timedelta(days=1)

    return first, last


def month_standings(data, year, month):
    """그 달에 판정된 선택만 모아 낸 시즌 순위. {"rows": [...], "judged_days": n, "ranked": 순위권 수}

    각 행: nick, hits, total, rate, score(보정 점수), days(참여 일수). 순위권(MIN_SEASON 이상)이 먼저 옵니다."""

    first, last = month_bounds(year, month)
    since, until = first.isoformat(), last.isoformat()

    totals = {}
    judged_days = 0

    for day, rec in data["rounds"].items():
        if rec.get("state") != "judged" or not (since <= day <= until):
            continue

        scores = _round_scores(data, day)
        judged_days += 1

        for key, (h, m) in (scores or {}).items():
            row = totals.setdefault(key, {
                "nick": data["users"][key]["nick"], "hits": 0, "total": 0, "days": 0,
            })
            row["hits"] += h
            row["total"] += h + m
            row["days"] += 1

    rows = []

    for row in totals.values():
        row["rate"] = row["hits"] / row["total"] if row["total"] else 0.0
        row["score"] = wilson_lower(row["hits"], row["total"])
        rows.append(row)

    qualified = [r for r in rows if r["total"] >= MIN_SEASON]
    others = [r for r in rows if r["total"] < MIN_SEASON]

    qualified.sort(key=lambda r: (-r["score"], -r["total"], r["nick"]))
    others.sort(key=lambda r: (-r["total"], r["nick"]))

    return {"rows": qualified + others, "judged_days": judged_days, "ranked": len(qualified)}


def season_months(data):
    """판정된 라운드가 있는 달 [(연, 월)] 최근 순."""

    found = set()

    for day, rec in data["rounds"].items():
        if rec.get("state") == "judged":
            found.add((int(day[:4]), int(day[5:7])))

    return sorted(found, reverse=True)


def season_champions(standing):
    """시즌 순위의 1위(동점이면 모두). 순위권이 없으면 []."""

    rows = standing["rows"][:standing["ranked"]]

    if not rows:
        return []

    top = (round(rows[0]["score"], 9), rows[0]["total"])

    return [r for r in rows if (round(r["score"], 9), r["total"]) == top]


def season_banner(data, today):
    """다음 달 1일부터 7일간(월말 시즌 종료 후 일주일) 걸 배너 정보. 걸 게 없으면 None.

    {"year","month","champions":[행...],"until": 마지막 게시일, "left": 남은 일수(오늘 포함)}"""

    this_first = today.replace(day=1)
    until = this_first + datetime.timedelta(days=BANNER_DAYS - 1)

    if today > until:
        return None

    prev_last = this_first - datetime.timedelta(days=1)
    standing = month_standings(data, prev_last.year, prev_last.month)
    champions = season_champions(standing)

    if not champions:
        return None

    return {
        "year": prev_last.year,
        "month": prev_last.month,
        "champions": champions,
        "until": until,
        "left": (until - today).days + 1,
    }


def deep_stats(data, key, now_date=None):
    """개인 심화 통계. 판정된 선택이 없으면 None.

    무승부·무효·선택 안 한 대결은 뺍니다."""

    days = sorted(d for d, rec in data["rounds"].items() if rec.get("state") == "judged")
    per_day = []          # (날짜, 맞힘, 전체)
    seq = []              # 시간순 적중 여부
    stocks = {}           # 종목명 -> [맞힘, 전체]
    contrarian = [0, 0]   # 소수 의견 [맞힘, 전체]
    weekday = {i: [0, 0] for i in range(5)}
    months = {}
    participated = set()

    for day in days:
        rec = data["rounds"][day]
        pick = (data["picks"].get(day) or {}).get(key)

        if not pick:
            continue

        h = t = 0
        choices = pick.get("choices") or []

        for index, choice in enumerate(choices):
            if choice not in ("a", "b") or index >= len(rec["results"]) or index >= len(rec["matches"]):
                continue

            winner = rec["results"][index]["winner"]

            if winner not in ("a", "b"):
                continue

            hit = choice == winner
            h += int(hit)
            t += 1
            seq.append(hit)

            name = rec["matches"][index][choice]["name"]
            cell = stocks.setdefault(name, [0, 0])
            cell[0] += int(hit)
            cell[1] += 1

            share = pick_share(data, day, index)
            voters = share["a"] + share["b"]

            if voters >= 3 and share[choice] < share["a" if choice == "b" else "b"]:
                contrarian[0] += int(hit)
                contrarian[1] += 1

        if t:
            d = datetime.date.fromisoformat(day)

            if d.weekday() < 5:
                weekday[d.weekday()][0] += h
                weekday[d.weekday()][1] += t

            cell = months.setdefault(day[:7], [0, 0])
            cell[0] += h
            cell[1] += t
            per_day.append((day, h, t))
            participated.add(day)

    if not seq:
        return None

    # 연속 참여(판정된 라운드 기준) · 연속 적중(선택 기준)
    cur_part = best_part = run = 0

    for day in days:
        if day in participated:
            run += 1
            best_part = max(best_part, run)
        else:
            run = 0

    cur_part = run

    cur_hit = best_hit = run = 0

    for hit in seq:
        run = run + 1 if hit else 0
        best_hit = max(best_hit, run)

    cur_hit = run

    best_day = max(per_day, key=lambda r: (r[1] / r[2], r[2], r[0]))
    perfect = sum(1 for _, h, t in per_day if t >= 3 and h == t)

    liked = sorted(stocks.items(), key=lambda kv: (-kv[1][1], -kv[1][0], kv[0]))
    proven = [kv for kv in stocks.items() if kv[1][1] >= 2]
    best_stock = max(proven, key=lambda kv: (kv[1][0] / kv[1][1], kv[1][1])) if proven else None

    return {
        "hits": sum(1 for x in seq if x),
        "total": len(seq),
        "days": len(per_day),
        "per_day": per_day,
        "weekday": weekday,
        "months": dict(sorted(months.items())),
        "streak_part": (cur_part, best_part),
        "streak_hit": (cur_hit, best_hit),
        "best_day": best_day,
        "perfect": perfect,
        "contrarian": contrarian,
        "liked": liked[:5],
        "best_stock": best_stock,
        "stock_count": len(stocks),
    }
