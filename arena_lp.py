"""티어 점수(LP) — 하루 적중 수로 점수가 정해지고, 최근 성적(MMR)에 따라 배율이 붙고, 매달 초기화됩니다.

저장은 따로 하지 않습니다. 판정이 끝난 날짜를 처음부터 다시 계산(replay)하므로 기록이 고쳐지면 점수도 같이 고쳐집니다.

① 하루 기본 점수 (그날 판정된 내 선택 중 맞힌 비율. 5문제 기준: 5/5=+30 · 4/5=+20 · 3/5=+10 · 2/5=-10 · 1/5=-20 · 0/5=-30)
   문제 수가 5개가 아닌 날(무승부·무효 제외)은 비율로 같은 구간에 넣습니다.
② MMR 배율 (롤의 숨은 실력 점수처럼): 내 최근 MMR_WINDOW 일의 적중률이 높을수록 오를 때 더 오르고 내릴 때 덜 내려갑니다.
   적중률이 낮으면 반대로 오를 때 조금 덜 오르고(최저 ×0.85) 내릴 때 더 내려갑니다. (오를 때 ×0.85 ~ ×1.5, 내릴 때 ×0.5 ~ ×1.5)
③ 배치고사: 매달 첫 번째 월~금 5일. 이 기간에는 얻는 점수(+)가 2배입니다. 내려가는 점수는 그대로입니다.
④ 매달 첫 날에 LP 가 0(실버 IV)으로 초기화되고, MMR(최근 성적)은 이어집니다. 점수는 0 아래로 내려가지 않습니다(실버 IV 가 바닥).
⑤ 배치고사가 끝나면 티어가 공개됩니다. 배치고사 기간에 MIN_DAYS 일 이상 참여하지 못했으면 그 기간 점수는 없던 것이 되고 가장 기본인 실버 IV(0 LP)부터 시작합니다. 그 전에는 '배치 중'.
투표하지 않은 날은 변화가 없습니다. 🐌 달팽이 레이스는 점수와 무관합니다.
"""

import datetime

LP_START_DAY = "2026-12-01"   # 이 날짜 이전 기록은 점수에 넣지 않습니다 (전체 초기화 시점)

TABLE = [  # (최소 적중 비율, 점수) — 위에서부터 처음 맞는 것
    (1.0, 30),
    (0.8, 20),
    (0.6, 10),
]
MID_BAND_LOW = 0.4        # 이 비율을 넘고 0.6 미만이면 0점
MINUS_MID = -10           # 적중 비율 40% 이하 (5문제 중 2개)
MINUS_LOW = -20           # 적중 비율 20% 이하 (5문제 중 1개)
ZERO_PENALTY = -30        # 0 적중

MMR_WINDOW = 5            # 최근 며칠(참여한 대결일 기준)의 성적으로 MMR 을 계산하는지 — 대결은 평일만 열리므로 5일 = 일주일
MMR_PRIOR = 5             # 처음 시작할 때 50% 로 보는 가상의 경기 수 (적을 때 널뛰지 않게)
MMR_SPREAD = 0.25         # 적중률이 50% 에서 이만큼 벗어나면 배율이 끝(0.5 / 1.5)까지 갑니다
MMR_SWING = 0.5           # 실력이 높을 때 오르는 점수의 배율 폭 (최대 ×1.5), 그리고 내리는 점수의 폭(×0.5 ~ ×1.5)
MMR_SWING_LOW = 0.15      # 실력이 낮을 때 오르는 점수는 조금만 깎임 (최저 ×0.85)
PLACEMENT_BONUS = 2       # 배치고사 기간 얻는 점수 배수
MIN_DAYS = 3              # 배치고사 기간에 이만큼 참여해야 그 기간 점수가 인정됩니다 (못 채우면 실버 IV 부터 시작)
PREVIEW_MONTHS = set()  # 여기에 (연, 월)을 넣으면 그 달은 배치고사 기간에도 티어를 미리 보여 줍니다 (지금은 사용 안 함)

# 티어가 시작되는 그 달 누적 점수. Silver 가 바닥입니다. Silver~Diamond 는 4단계(IV·III·II·I)
TIER_STARTS = [0, 40, 100, 170, 250, 340, 450, 600]
DIVISION_TIERS = 5
DIVISIONS = ["IV", "III", "II", "I"]


def base_points(hits, counted):
    """그날 맞힌 개수 → 기본 점수."""

    if counted <= 0:
        return 0

    rate = hits / counted

    for floor, points in TABLE:
        if rate >= floor - 1e-9:
            return points

    if rate > MID_BAND_LOW + 1e-9:
        return 0

    if hits == 0:
        return ZERO_PENALTY

    return MINUS_LOW if rate <= 0.2 + 1e-9 else MINUS_MID


def mmr_rate(history):
    """최근 성적의 적중률(가상 5경기 보정). history: [(맞힘, 판정수)] 최근순서 뒤쪽이 최신."""

    hits = sum(h for h, c in history[-MMR_WINDOW:])
    counted = sum(c for h, c in history[-MMR_WINDOW:])

    return (hits + MMR_PRIOR * 0.5) / (counted + MMR_PRIOR)


def mmr_value(rate):
    """화면에 보여 주는 MMR 숫자 (1000 이 평균)."""

    return int(round(1000 + (rate - 0.5) * 800))


def multiplier(rate, points):
    """오를 때는 실력이 높을수록 크게, 내릴 때는 실력이 높을수록 작게."""

    s = max(-1.0, min(1.0, (rate - 0.5) / MMR_SPREAD))

    if points > 0:
        return 1 + (MMR_SWING if s > 0 else MMR_SWING_LOW) * s

    return 1 - MMR_SWING * s


def day_points(hits, counted, rate, placement):
    """(최종 점수, 기본 점수, 배율). rate: 이 날 이전 MMR 적중률."""

    base = base_points(hits, counted)

    if base == 0:
        return 0, 0, 1.0

    mult = multiplier(rate, base)
    value = base * mult * (PLACEMENT_BONUS if placement and base > 0 else 1)

    return int(round(value)), base, mult


# ---------------------------------------------------------------
# 달력: 배치고사 기간
# ---------------------------------------------------------------

PLACEMENT_OVERRIDE = {  # 테스트 달만 배치고사 기간을 직접 지정 (1월부터는 아래 기본 규칙)
    (2026, 12): (datetime.date(2026, 12, 1), datetime.date(2026, 12, 4)),
}


def placement_range(year, month):
    """그 달 첫 번째 월요일부터 그 주 금요일까지. (PLACEMENT_OVERRIDE 에 있는 달은 그 기간)"""

    if (year, month) in PLACEMENT_OVERRIDE:
        return PLACEMENT_OVERRIDE[(year, month)]

    day = datetime.date(year, month, 1)

    while day.weekday() != 0:
        day += datetime.timedelta(days=1)

    return day, day + datetime.timedelta(days=4)


def in_placement(day):
    start, end = placement_range(day.year, day.month)

    return start <= day <= end


def placement_over(data, today):
    """이번 달 배치고사가 끝났나: 그 주 금요일이 지났거나, 금요일 대결이 판정(무효 포함)됐으면."""

    _, end = placement_range(today.year, today.month)

    if today > end:
        return True

    rec = (data.get("rounds") or {}).get(end.isoformat())

    return bool(rec) and rec.get("state", "open") != "open"


def preview(today):
    """이번 달이 '티어 미리보기' 테스트 달인가."""

    return (today.year, today.month) in PREVIEW_MONTHS


def placement_text(today):
    start, end = placement_range(today.year, today.month)

    return f"{start.month}/{start.day}~{end.month}/{end.day}"


# ---------------------------------------------------------------
# 재생
# ---------------------------------------------------------------

def replay(data, day_standings, today):
    """{닉네임: {"lp","mmr","days","last_delta","last_day","last_hits","last_counted","last_placement"}} — 이번 달(today 가 속한 달) 기준.

    이번 달에 판정된 기록이 없는 사람은 들어 있지 않습니다. day_standings: arena_logic.day_standings"""

    state = {}
    this_month = (today.year, today.month)
    over = placement_over(data, today)

    def settle(entry):
        """배치고사 정산: 조건을 못 채웠으면 그 기간 점수를 없애고 실버 IV 부터 시작."""

        if not entry["settled"]:
            entry["settled"] = True

            if entry["placed_days"] < MIN_DAYS:
                entry["lp"] = 0
                entry["forfeit"] = True
                entry.pop("last_day", None)   # 없어진 배치 점수가 '최근 결과'로 남지 않게

    for day in sorted(data["rounds"]):
        if day < LP_START_DAY or day > today.isoformat():
            continue

        standing = day_standings(data, day)

        if not standing:
            continue

        date = datetime.date.fromisoformat(day)
        month = (date.year, date.month)
        placement = in_placement(date)

        for row in standing["rows"]:
            counted = row["hits"] + row["misses"]

            if counted <= 0:
                continue

            entry = state.setdefault(row["nick"], {"history": [], "month": month, "lp": 0, "days": 0,
                                                   "placed_days": 0, "settled": False, "forfeit": False})

            if entry["month"] != month:      # 새 달: LP 만 초기화, MMR(history)은 이어짐
                entry.update({"month": month, "lp": 0, "days": 0, "placed_days": 0, "settled": False, "forfeit": False})
                entry.pop("last_day", None)

            if date > placement_range(*month)[1]:
                settle(entry)

            rate = mmr_rate(entry["history"])
            points, base, mult = day_points(row["hits"], counted, rate, placement)
            before = entry["lp"]
            entry["lp"] = max(0, before + points)
            entry["days"] += 1
            entry["placed_days"] += 1 if placement else 0
            entry["last_delta"] = entry["lp"] - before
            entry["last_day"] = day
            entry["last_hits"], entry["last_counted"] = row["hits"], counted
            entry["last_placement"] = placement
            entry["history"].append((row["hits"], counted))

    result = {}

    for nick, entry in state.items():
        if entry["month"] != this_month:
            continue

        if over:
            settle(entry)

        result[nick] = {
            "lp": entry["lp"], "mmr": mmr_value(mmr_rate(entry["history"])), "days": entry["days"],
            "last_delta": entry.get("last_delta", 0), "last_day": entry.get("last_day"),
            "last_hits": entry.get("last_hits", 0), "last_counted": entry.get("last_counted", 0),
            "last_placement": entry.get("last_placement", False),
            "forfeit": entry["forfeit"], "placed_days": entry["placed_days"],
        }

    return result


def tier_index(lp):
    index = 0

    for i, start in enumerate(TIER_STARTS):
        if lp >= start:
            index = i

    return index


def division(lp):
    """(티어 번호, 단계 문자열 또는 '', 다음 단계/티어 시작 점수, 'tier'|'division')"""

    index = tier_index(lp)

    if index >= DIVISION_TIERS:
        nxt = TIER_STARTS[index + 1] if index + 1 < len(TIER_STARTS) else None
        return index, "", nxt, "tier"

    start, end = TIER_STARTS[index], TIER_STARTS[index + 1]
    width = (end - start) / 4
    step = min(3, int((lp - start) // width))
    nxt = end if step == 3 else start + width * (step + 1)

    return index, DIVISIONS[step], int(round(nxt)), "tier" if step == 3 else "division"
