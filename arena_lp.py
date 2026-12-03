"""티어 점수(LP): 리그 오브 레전드처럼 매일의 결과로 점수가 오르내리고, 점수 구간이 티어·단계(IV~I)가 됩니다.

저장은 따로 하지 않습니다. 판정이 끝난 모든 날짜를 처음부터 다시 계산(replay)하므로, 기록이 고쳐지면 점수도 같이 고쳐집니다.

하루의 점수 변화 (그날 참가자 순위는 화면에 보이는 우승·꼴찌와 같은 기준: 맞힌 수 많은 순, 같으면 틀린 수 적은 순)
  · 우승(공동 포함)        : +WIN_PER_HIT × 맞힌 수 + WIN_BONUS
  · 중간(우승도 꼴찌도 아님): +MID_PER_HIT × 맞힌 수          ← 같은 맞힌 수라도 우승보다 항상 적게
  · 꼴찌(공동 포함)        : −(LOSE_BASE + LOSE_PER_MISS × 틀린 수)
  · 전원 동률(모두 우승이자 꼴찌): 변동 없음 (우승 보너스와 꼴찌 감점이 서로 상쇄)
  · 참가자가 1명뿐: 중간과 같이 계산 (우승·꼴찌를 가를 수 없음)
  · 꼴찌가 여러 명이면 모두 감점. 🐌 달팽이 레이스 결과는 점수에 영향이 없습니다.
점수는 0 아래로 내려가지 않습니다. 투표하지 않은 날은 변화가 없습니다(감점 없음).
"""

WIN_PER_HIT = 5
WIN_BONUS = 6
MID_PER_HIT = 3
LOSE_BASE = 8
LOSE_PER_MISS = 3

# 티어가 시작되는 누적 점수 (리그처럼 위로 갈수록 넓고 어렵게). Iron~Diamond 는 4단계(IV·III·II·I)로 나뉩니다.
TIER_STARTS = [0, 80, 200, 380, 600, 900, 1250, 1700, 2300, 3000]
DIVISION_TIERS = 7  # 앞의 7개 티어(Iron~Diamond)만 단계가 있습니다
DIVISIONS = ["IV", "III", "II", "I"]


def day_delta(role, hits, misses):
    """role: first / mid / last / both"""

    if role == "both":
        return 0

    if role == "first":
        return WIN_PER_HIT * hits + WIN_BONUS

    if role == "last":
        return -(LOSE_BASE + LOSE_PER_MISS * misses)

    return MID_PER_HIT * hits


def replay(data, day_standings):
    """{닉네임: {"lp", "last_delta", "last_day", "last_role", "history": [(날짜, 변화, 역할)]}}

    day_standings: arena_logic.day_standings (data, 날짜문자열) → 순위 정보 또는 None"""

    result = {}

    for day in sorted(data["rounds"]):
        standing = day_standings(data, day)

        if not standing:
            continue

        rows = standing["rows"]
        first, last = set(standing["first"]), set(standing["last"])
        solo = len(rows) < 2

        for row in rows:
            nick = row["nick"]

            if solo:
                role = "mid"
            elif standing["tied_all"]:
                role = "both"
            elif nick in first:
                role = "first"
            elif nick in last:
                role = "last"
            else:
                role = "mid"

            delta = day_delta(role, row["hits"], row["misses"])
            entry = result.setdefault(nick, {"lp": 0, "last_delta": 0, "last_day": None, "last_role": None, "history": []})
            before = entry["lp"]
            entry["lp"] = max(0, before + delta)
            applied = entry["lp"] - before   # 0 아래로 내려가지 않게 잘린 값
            entry["last_delta"] = applied
            entry["last_day"] = day
            entry["last_role"] = role
            entry["history"].append((day, applied, role))

    return result


def tier_index(lp):
    index = 0

    for i, start in enumerate(TIER_STARTS):
        if lp >= start:
            index = i

    return index


def division(lp):
    """(티어 번호, 단계 문자열 또는 '', 다음 단계/티어 시작 점수, 다음 이름 종류) — 다음 이름은 호출한 쪽이 붙입니다."""

    index = tier_index(lp)

    if index >= DIVISION_TIERS:
        nxt = TIER_STARTS[index + 1] if index + 1 < len(TIER_STARTS) else None
        return index, "", nxt, "tier"

    start, end = TIER_STARTS[index], TIER_STARTS[index + 1]
    width = (end - start) / 4
    step = min(3, int((lp - start) // width))
    nxt = end if step == 3 else start + width * (step + 1)

    return index, DIVISIONS[step], int(round(nxt)), "tier" if step == 3 else "division"
