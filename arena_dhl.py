"""동행복권 공식 당첨번호 조회 (로또 6/45 · 연금복권 720+). 서버(앱)에서 불러와요.

- 로또 6/45: 예전 주소 common.do?method=getLottoNumber&drwNo=회차 를 먼저 시도하고,
  막혀 있으면 새 주소 lt645/selectPstLt645InfoNew.do?srchDir=center&srchLtEpsd=회차 로 시도해요.
- 연금복권 720+: pt720/selectPstPt720WnList.do (전체 회차 목록).
- 동행복권이 응답 모양을 바꿔도 읽을 수 있게 여러 이름을 같이 찾고, 못 읽으면 원본을 보여 줘요.
"""

import datetime
import html as _html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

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
    response = requests.get(url, headers=HEAD, timeout=(3, 4))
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


MIRROR = "https://smok95.github.io/lotto/results"   # 커뮤니티가 동행복권 결과를 옮겨 둔 공개 JSON (해외 서버에서도 열려요)


def _mirror_row(d):
    nums = [_int(n) for n in (d.get("numbers") or [])]
    prize = {}

    for i, div in enumerate(d.get("divisions") or [], start=1):
        prize[i] = {"count": _int(div.get("winners")), "amount": _int(div.get("prize"))}

    if len(nums) != 6 or not _int(d.get("draw_no")):
        return None

    return {"round": _int(d["draw_no"]), "date": _date(str(d.get("date", ""))[:10]), "nums": sorted(nums), "bonus": _int(d.get("bonus_no")), "prize": prize}


def parse_ety(page_html):
    """ety.kr/lotto.php 화면의 '제 N회 당첨결과' 아래 숫자 6개 + 보너스를 글자로 읽어요."""

    text = _html.unescape(re.sub(r"<(script|style)[\s\S]*?</\1>|<[^>]+>", " ", page_html))
    m = re.search(r"제\s*(\d+)\s*회\s*당첨\s*결과", text)

    if not m:
        return None

    tail = text[m.end(): m.end() + 400]
    dm = re.search(r"(\d{4})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})", tail)
    day = f"{dm.group(1)}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}" if dm else ""
    nums = [int(n) for n in re.findall(r"(?<!\d)\d{1,2}(?!\d)", re.sub(r"\d{4}\s*[-./년]\s*\d{1,2}\s*[-./월]\s*\d{1,2}\s*일?", " ", tail))[:7]]

    if len(nums) < 7 or len(set(nums)) != 7 or not all(1 <= n <= 45 for n in nums):
        return None

    return {"round": int(m.group(1)), "date": day, "nums": sorted(nums[:6]), "bonus": nums[6], "prize": {}}


def _ety(round_no=None):
    """ety.kr 에서 읽기. 회차를 지정하면 흔한 주소 변수 몇 개를 시도하고, 화면의 회차가 같을 때만 받아들여요."""

    urls = ["https://ety.kr/lotto.php"] if round_no is None else [f"https://ety.kr/lotto.php?{k}={round_no}" for k in ("drwNo", "round", "no", "drw")]
    last = ""

    for url in urls:
        try:
            response = requests.get(url, headers=HEAD, timeout=(3, 4))
            last = response.text[:800]
            row = parse_ety(response.text)

            if row and (round_no is None or row["round"] == round_no):
                return row, last
        except Exception:
            continue

    return None, last


def latest_round(today):
    """가장 최근 회차: 미러의 latest.json → 안 열리면 날짜로 계산."""

    try:
        row = _mirror_row(_get(f"{MIRROR}/latest.json")[0])

        if row:
            return row["round"]
    except Exception:
        pass

    row, _ = _ety(None)

    if row:
        return row["round"]

    return latest_estimate(today) - (1 if today.weekday() == 5 else 0)


def lotto(round_no):
    """(행 또는 None, 안내 문구, 원본 일부). 여러 주소를 동시에 불러서 먼저 되는 것(우선순위 순)을 써요."""

    stamp = int(time.time() * 1000)

    def official(url):
        def run():
            payload, text = _get(url)
            row = parse_lotto(payload).get(round_no)

            if not row:
                raise RuntimeError("응답에 그 회차가 없어요")

            return row, text[:1500]

        return run

    def mirror():
        payload, text = _get(f"{MIRROR}/{round_no}.json")
        row = _mirror_row(payload)

        if not row:
            raise RuntimeError("미러에 그 회차가 없어요")

        return row, text[:1500]

    def ety():
        row, text = _ety(round_no)

        if not row:
            raise RuntimeError("ety.kr 에서 읽지 못했어요")

        return row, text

    jobs = [
        official(f"{BASE}/lt645/selectPstLt645Info.do?srchLtEpsd={round_no}&_={stamp}"),
        official(f"{BASE}/common.do?method=getLottoNumber&drwNo={round_no}"),
        mirror,
        ety,
    ]
    row, raw, errors = _first_ok(jobs)

    if row:
        return row, "", raw

    return None, "동행복권 서버가 이 앱 서버의 접속을 받지 않아요(해외 서버 차단으로 보여요). " + " / ".join(errors)[:160], ""


def _first_ok(jobs, wait=6.0):
    """jobs 를 한꺼번에 시작해서, 우선순위가 높은 것부터 성공한 첫 결과를 돌려줘요. (결과, 원본, 오류들)"""

    pool = ThreadPoolExecutor(max_workers=max(1, len(jobs)))
    futures = [pool.submit(job) for job in jobs]
    errors = []
    end = time.time() + wait

    try:
        for future in futures:
            try:
                result = future.result(timeout=max(0.1, end - time.time()))
                return result[0], result[1], errors
            except Exception as error:
                errors.append(str(error)[:50])
    finally:
        pool.shutdown(wait=False)

    return None, "", errors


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


def parse_pyony(page_html):
    """pyony.com 연금복권 회차 목록(글자만 뽑아서 읽음) → parse_pension 과 같은 모양."""

    text = _html.unescape(re.sub(r"<[^>]+>", " ", page_html))
    heads = list(re.finditer(r"(\d+)\s*회\s*\(\s*(\d{4})\s*년\s*(\d+)\s*월\s*(\d+)\s*일\s*추첨", text))
    out = []

    for i, m in enumerate(heads):
        chunk = text[m.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        pat = r"(?<!\d)\d(?:\s+\d){5}(?!\d)"
        seqs = re.findall(pat, chunk)
        grp = re.search(r"(\d)\s*조", chunk)

        if not seqs or not grp:
            continue

        rows = [("1", grp.group(1), re.sub(r"\s+", "", seqs[0]))]
        cut = chunk.find("보너스")
        bonus = re.search(pat, chunk[cut:]) if cut >= 0 else None   # 2등(1등 번호와 같은 숫자)이 중간에 있어도 '보너스' 뒤의 번호를 써요

        if bonus:
            rows.append(("보너스", "", re.sub(r"\s+", "", bonus.group(0))))

        out.append({"round": int(m.group(1)), "date": f"{m.group(2)}-{int(m.group(3)):02d}-{int(m.group(4)):02d}", "rows": rows})

    return out


def pension():
    """(회차 목록, 안내 문구, 원본 일부). 공식 주소와 pyony.com 을 동시에 불러서 공식이 되면 공식을 써요."""

    def official():
        payload, text = _get(f"{BASE}/pt720/selectPstPt720WnList.do")
        rows = parse_pension(payload)

        if not rows:
            raise RuntimeError("공식 응답을 읽지 못했어요")

        return rows, text[:1500]

    def pyony():
        response = requests.get("https://pyony.com/lotto720/rounds/", headers=HEAD, timeout=(3, 4))
        rows = parse_pyony(response.text)

        if not rows:
            raise RuntimeError("pyony 응답을 읽지 못했어요")

        return rows, response.text[:800]

    pool = ThreadPoolExecutor(max_workers=2)
    futures = [("", pool.submit(official)), ("공식 사이트 접속이 안 돼 pyony.com(연금복권 번호 모음 사이트)에서 읽어 왔어요.", pool.submit(pyony))]
    errors = []
    end = time.time() + 6.0

    try:
        for note, future in futures:
            try:
                rows, raw = future.result(timeout=max(0.1, end - time.time()))

                return rows, note, raw
            except Exception as error:
                errors.append(str(error)[:50])
    finally:
        pool.shutdown(wait=False)

    return [], " / ".join(errors)[:120], ""


# ---------------------------------------------------------------
# 앱 전체가 함께 쓰는 짧은 기억 (성공 10분 · 실패 1분). 실패한 주소를 계속 두드려 화면이 느려지지 않게 해요.
# ---------------------------------------------------------------

_MEMO = {}


def memo(key, make, ok, ttl_ok=600, ttl_fail=60):
    hit = _MEMO.get(key)

    if hit and time.time() - hit[0] < hit[1]:
        return hit[2]

    value = make()
    _MEMO[key] = (time.time(), ttl_ok if ok(value) else ttl_fail, value)

    return value


def cached_lotto(round_no):
    return memo(("lotto", round_no), lambda: lotto(round_no), lambda v: bool(v[0]))


def cached_pension():
    return memo(("pension",), pension, lambda v: bool(v[0]))


def cached_latest(today):
    return memo(("latest", today), lambda: latest_round(today), lambda v: True, ttl_ok=300)
