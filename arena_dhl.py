"""동행복권 공식 당첨번호 조회 (로또 6/45 · 연금복권 720+). 서버(앱)에서 불러와요.

- 로또 6/45: 예전 주소 common.do?method=getLottoNumber&drwNo=회차 를 먼저 시도하고,
  막혀 있으면 새 주소 lt645/selectPstLt645InfoNew.do?srchDir=center&srchLtEpsd=회차 로 시도해요.
- 연금복권 720+: pt720/selectPstPt720WnList.do (전체 회차 목록).
- 동행복권이 응답 모양을 바꿔도 읽을 수 있게 여러 이름을 같이 찾고, 못 읽으면 원본을 보여 줘요.
"""

import datetime
import json
import re
import time

import requests

BASE = "https://www.dhlottery.co.kr"
HEAD = {"User-Agent": "Mozilla/5.0 (compatible; MTNW-arena)", "Accept": "application/json, text/plain, */*", "Referer": BASE + "/"}
FIRST_DRAW = datetime.date(2002, 12, 7)   # 로또 1회 (토요일)


def latest_estimate(today):
    """오늘 기준 가장 최근 추첨 회차 (토요일 21시 이후 올라온다고 보고 계산)."""

    days = (today - FIRST_DRAW).days
    n = days // 7 + 1

    return n


def _get(url):
    response = requests.get(url, headers=HEAD, timeout=8)
    text = response.text.strip()

    if response.status_code != 200:
        raise RuntimeError(f"HTTP {response.status_code}")

    if not text.startswith(("{", "[")):
        raise RuntimeError("JSON이 아닌 응답(접속 차단·점검 안내일 수 있어요)")

    return json.loads(text), text


def _walk(obj):
    if isinstance(obj, dict):
        yield obj

        for value in obj.values():
            yield from _walk(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _walk(value)


def _int(value):
    try:
        return int(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _date(value):
    text = re.sub(r"\D", "", str(value or ""))

    return f"{text[:4]}-{text[4:6]}-{text[6:8]}" if len(text) >= 8 else str(value or "")


def parse_lotto(payload):
    """어떤 모양이든 6/45 회차 목록 [{round, date, nums, bonus, prize}] 로."""

    rows = {}

    for d in _walk(payload):
        if "tm1WnNo" in d:   # 새 형식
            rnd = _int(d.get("ltEpsd"))
            nums = [_int(d.get(f"tm{i}WnNo")) for i in range(1, 7)]
            bonus, day = _int(d.get("bnsWnNo")), d.get("ltRflYmd") or d.get("ltDt") or d.get("drwNoDate")
        elif "drwtNo1" in d:   # 예전 형식
            rnd = _int(d.get("drwNo"))
            nums = [_int(d.get(f"drwtNo{i}")) for i in range(1, 7)]
            bonus, day = _int(d.get("bnusNo")), d.get("drwNoDate")
        else:
            continue

        if rnd and all(nums):
            prize = {}

            for i in range(1, 6):
                if d.get(f"rnk{i}WnAmt") is not None:
                    prize[i] = {"count": _int(d.get(f"rnk{i}WnNope")), "amount": _int(d.get(f"rnk{i}WnAmt"))}

            if not prize and d.get("firstWinamnt") is not None:   # 예전 형식은 1등만
                prize[1] = {"count": _int(d.get("firstPrzwnerCo")), "amount": _int(d.get("firstWinamnt"))}
            rows[rnd] = {"round": rnd, "date": _date(day), "nums": sorted(nums), "bonus": bonus, "prize": prize}

    return rows


def lotto(round_no):
    """(행 또는 None, 안내 문구, 원본 일부)"""

    errors, raw = [], ""

    stamp = int(time.time() * 1000)

    for url in (
        f"{BASE}/lt645/selectPstLt645Info.do?srchLtEpsd={round_no}&_={stamp}",   # 현재 공식 주소 (data.list[0])
        f"{BASE}/common.do?method=getLottoNumber&drwNo={round_no}",              # 예전 주소
        f"{BASE}/lt645/selectPstLt645InfoNew.do?srchDir=center&srchLtEpsd={round_no}",
    ):
        try:
            payload, text = _get(url)
            raw = text[:1500]
            row = parse_lotto(payload).get(round_no)

            if row:
                return row, "", raw

            errors.append("응답에 그 회차가 없어요")
        except Exception as error:
            errors.append(str(error)[:80])

    return None, " / ".join(errors), raw


def parse_pension(payload):
    """연금복권 720+ 회차별 {round, date, rows:[(등수 라벨, 조, 번호)], extra} 최근 회차 먼저."""

    groups = {}

    for d in _walk(payload):
        rnd = next((_int(d[k]) for k in d if k.lower().endswith("epsd") and _int(d[k])), None)

        if not rnd or not any(k in d for k in ("wnRnkVl", "wnBndNo", "bnsRnkVl", "wnNo", "wnRnk")):
            continue

        g = groups.setdefault(rnd, {"round": rnd, "date": "", "rows": []})
        g["date"] = g["date"] or _date(d.get("psltRflYmd") or d.get("rflYmd") or d.get("drwDt") or d.get("ltRflYmd"))
        number = str(d.get("wnRnkVl") or d.get("wnNo") or "").strip()
        bnd = str(d.get("wnBndNo") or "").strip()
        rank = d.get("wnRnk") if d.get("wnRnk") not in (None, "") else d.get("rank")

        if number or bnd:
            g["rows"].append((str(rank) if rank not in (None, "") else "", bnd, number))

    return sorted(groups.values(), key=lambda g: -g["round"])


def pension():
    """(회차 목록, 안내 문구, 원본 일부)"""

    try:
        payload, text = _get(f"{BASE}/pt720/selectPstPt720WnList.do")
        rows = parse_pension(payload)

        return rows, ("" if rows else "응답을 읽지 못했어요(형식이 바뀌었을 수 있어요)"), text[:1500]
    except Exception as error:
        return [], str(error)[:100], ""
