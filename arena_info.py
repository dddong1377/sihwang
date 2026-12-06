"""대결 종목 정보 카드: 마우스를 올리면 뜨는 작은 창에 들어갈 데이터와 HTML.

보여 주는 것: 시가총액 · 어제 등락률 · 최근 일주일 등락률 · 최근 공시 · 최근 뉴스 · 토스증권 바로가기

- 가져오기(fetch_info)는 스트림릿 없이 동작하는 순수 파이썬입니다. 캐시는 arena.py 에서 겁니다.
- 항목마다 따로 가져오고, 실패한 항목은 조용히 빼고 보여 줍니다. (하나 막혀도 카드는 뜸)
- 시가총액  : 토스 Open API 발행주식수 × 최근 종가 → 안 되면 네이버 모바일 요약의 시가총액 문구
- 등락률    : 네이버 일별 시세(arena_prices.closes_naver)로 어제·일주일 계산
- 공시·뉴스 : 네이버 모바일 JSON → 안 되면 네이버 금융 종목 페이지(공시/뉴스 표)
"""

import datetime
import html
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import requests

import arena_prices
import weekly_market as wm

TOSS_STOCK_URL = "https://www.tossinvest.com/stocks/{symbol}/order"
TIMEOUT = 6
HEADERS = {
    "User-Agent": wm.NAVER_WEB_HEADERS["User-Agent"],
    "Referer": "https://m.stock.naver.com/",
}
WEB_HEADERS = {
    "User-Agent": wm.NAVER_WEB_HEADERS["User-Agent"],
    "Referer": "https://finance.naver.com/",
}


def code_of(symbol):
    return re.sub(r"^[Aa]", "", str(symbol or "").strip())


def toss_url(symbol):
    code = code_of(symbol)

    if re.fullmatch(r"\d{6}", code):
        return TOSS_STOCK_URL.format(symbol="A" + code)

    return TOSS_STOCK_URL.format(symbol=urllib.parse.quote(str(symbol or ""), safe=""))


# ---------------------------------------------------------------
# 값 정리
# ---------------------------------------------------------------

def cap_text(won):
    """원 단위 시가총액 → '412조 3,456억' / '5,678억'."""

    if not won or won <= 0:
        return ""

    eok = int(round(won / 1e8))
    jo, rest = divmod(eok, 10000)

    if jo:
        return f"{jo:,}조 {rest:,}억" if rest else f"{jo:,}조"

    return f"{eok:,}억"


def _clean(text, limit=44):
    text = re.sub(r"<[^>]+>", "", str(text or ""))
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()

    return text if len(text) <= limit else text[: limit - 1] + "…"


def _short_date(text):
    """'20261203' · '2026.12.03 14:30' · '2026-12-03T14:30:00' → '12.03'"""

    digits = re.sub(r"\D", "", str(text or ""))

    return f"{digits[4:6]}.{digits[6:8]}" if len(digits) >= 8 else ""


# ---------------------------------------------------------------
# 등락률 · 시가총액
# ---------------------------------------------------------------

def returns_from_closes(closes, today):
    """closes: [(날짜, 종가)] 오름차순. 오늘 값은 제외하고 '어제'(가장 최근 마감일)와 5거래일 전 대비를 구합니다."""

    done = [(day, close) for day, close in closes or [] if day < today and close]

    if len(done) < 2:
        return None, None, None

    last_day, last = done[-1]
    prev = done[-2][1]
    day_pct = (last / prev - 1) * 100
    week_pct = (last / done[-6][1] - 1) * 100 if len(done) >= 6 else None

    return day_pct, week_pct, last


def _market_cap(symbol, last_close):
    """(문구, 출처). 못 구하면 ('', '')."""

    code = code_of(symbol)

    if last_close and not wm.public_mode():
        try:
            infos = wm.api_get("/api/v1/stocks", {"symbols": symbol})
            info = infos[0] if isinstance(infos, list) and infos else {}
            shares = wm.num(info.get("sharesOutstanding"))

            if shares:
                return cap_text(shares * last_close), "toss"
        except Exception:
            pass

    try:
        response = requests.get(f"https://m.stock.naver.com/api/stock/{code}/integration", headers=HEADERS, timeout=TIMEOUT)

        if response.ok:
            for item in (response.json() or {}).get("totalInfos") or []:
                if str(item.get("code")) == "marketValue" or "시총" in str(item.get("key", "")) or "시가총액" in str(item.get("key", "")):
                    value = str(item.get("value") or "").strip()

                    if value:
                        return value, "naver"
    except Exception:
        pass

    return "", ""


# ---------------------------------------------------------------
# 공시 · 뉴스
# ---------------------------------------------------------------

_TITLE_KEYS = ("title", "titleFull", "disclosureTitle", "reportName", "headline")
_DATE_KEYS = ("datetime", "dt", "date", "createdAt", "publishedAt", "registerDate", "writeDate")
_PRESS_KEYS = ("officeName", "press", "source", "publisher", "writer")


def _walk_rows(payload, depth=0):
    """응답 안에서 제목이 있는 항목들을 순서대로 모읍니다. (목록 모양이 달라도 동작)"""

    rows = []

    if depth > 4:
        return rows

    if isinstance(payload, list):
        for item in payload:
            rows.extend(_walk_rows(item, depth + 1))
    elif isinstance(payload, dict):
        if any(payload.get(key) for key in _TITLE_KEYS):
            rows.append(payload)
        else:
            for value in payload.values():
                if isinstance(value, (list, dict)):
                    rows.extend(_walk_rows(value, depth + 1))

    return rows


def _first(row, keys):
    for key in keys:
        if row.get(key):
            return row[key]

    return ""


def _json_list(url, params, kind, code):
    response = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)

    if not response.ok:
        return []

    items = []

    for row in _walk_rows(response.json()):
        title = _clean(_first(row, _TITLE_KEYS))

        if not title:
            continue

        if kind == "news":
            office, article = row.get("officeId"), row.get("articleId")
            link = f"https://n.news.naver.com/article/{office}/{article}" if office and article else ""
        else:
            link = ""

        items.append({
            "title": title,
            "meta": _clean(_first(row, _PRESS_KEYS), 14),
            "date": _short_date(_first(row, _DATE_KEYS)),
            "url": link,
        })

    return items


_ROW = re.compile(r'<td class="title">\s*<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?<td class="info">(.*?)</td>\s*<td class="date">(.*?)</td>', re.S)


def _html_list(path, code, extra=""):
    response = requests.get(f"https://finance.naver.com/item/{path}", params={"code": code, "page": 1}, headers=WEB_HEADERS, timeout=TIMEOUT)

    if not response.ok:
        return []

    page = wm._decode(response.content)
    items = []

    for href, title, info, date in _ROW.findall(page):
        items.append({
            "title": _clean(title),
            "meta": _clean(info, 14),
            "date": _short_date(date),
            "url": urllib.parse.urljoin("https://finance.naver.com/item/", html.unescape(href)),
        })

    return items


def _recent(items, count=3):
    seen, out = set(), []

    for item in items:
        if item["title"] in seen:
            continue

        seen.add(item["title"])
        out.append(item)

        if len(out) >= count:
            break

    return out


def fetch_disclosures(symbol):
    code = code_of(symbol)

    for loader in (
        lambda: _json_list(f"https://m.stock.naver.com/api/stock/{code}/disclosure", {"page": 1, "pageSize": 5}, "disclosure", code),
        lambda: _html_list("news_notice.naver", code),
    ):
        try:
            items = _recent(loader())

            if items:
                return items
        except Exception:
            continue

    return []


def fetch_news(symbol):
    code = code_of(symbol)

    for loader in (
        lambda: _json_list(f"https://m.stock.naver.com/api/news/stock/{code}", {"pageSize": 5, "page": 1}, "news", code),
        lambda: _html_list("news_news.naver", code),
    ):
        try:
            items = _recent(loader())

            if items:
                return items
        except Exception:
            continue

    return []


# ---------------------------------------------------------------
# 한 종목 · 여러 종목
# ---------------------------------------------------------------

def _daily_band(vol):
    """연환산 변동성(%) → 평소 하루 등락폭(±%) 문구. 변동성 ÷ √252 (표준편차 1배)."""

    try:
        return f"±{float(vol) / 252 ** 0.5:.1f}%"
    except (TypeError, ValueError):
        return "-"


def fetch_info(symbol, name, today):
    """{name, symbol, url, cap, day_pct, week_pct, disclosures, news}. 못 구한 항목은 빈 값."""

    info = {"name": name, "symbol": symbol, "url": toss_url(symbol), "cap": "", "day_pct": None, "week_pct": None,
            "disclosures": [], "news": [], "vol": None, "mdd": None, "risk_days": 0}
    last = None

    try:
        closes = arena_prices.closes_naver(symbol)
        info["day_pct"], info["week_pct"], last = returns_from_closes(closes, today)
    except Exception:
        closes = []

    try:  # 최근 며칠 가격으로 본 변동성·낙폭 (퀀트 계산: gs-quant 가 있으면 그것을, 없으면 자체 계산)
        import quant_calc

        series = quant_calc.to_series([(day, close) for day, close in closes if day < today])
        info["vol"], info["mdd"] = quant_calc.short_risk(series) if len(series) >= 6 else (None, None)
        info["risk_days"] = len(series)
    except Exception:
        pass

    with ThreadPoolExecutor(max_workers=3) as pool:
        cap_job = pool.submit(_market_cap, symbol, last)
        disc_job = pool.submit(fetch_disclosures, symbol)
        news_job = pool.submit(fetch_news, symbol)

        for key, job in (("cap", cap_job), ("disclosures", disc_job), ("news", news_job)):
            try:
                value = job.result(timeout=20)
                info[key] = value[0] if key == "cap" else value
            except Exception:
                pass

    return info


def fetch_many(stocks, today, fetch=fetch_info):
    """stocks: [(symbol, name)] → {symbol: info}. 종목끼리 병렬."""

    stocks = list(dict.fromkeys(stocks))

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda pair: fetch(pair[0], pair[1], today), stocks))

    return {pair[0]: result for pair, result in zip(stocks, results)}


# ---------------------------------------------------------------
# HTML
# ---------------------------------------------------------------

HV = '[class*="st-key-arena_hv"]'

CSS = (
    f"{HV}{{position:relative}}"
    f"{HV}:hover{{z-index:60}}"
    f'{HV}>[data-testid="stElementContainer"]:has(.ar-pop){{position:absolute;top:0;left:0;width:100%;height:0;margin:0;pointer-events:none}}'
    ".ar-pop{display:none;position:absolute;top:-6px;width:min(300px,86vw);z-index:70;background:#16161a;border:1px solid #34343a;"
    "border-radius:14px;padding:14px 16px 12px;box-shadow:0 14px 34px rgba(0,0,0,.6);text-align:left;font-size:12.5px;color:#d7d7dc;line-height:1.45;"
    "white-space:normal;pointer-events:auto}"
    ".ar-pop::before{content:'';position:absolute;top:0;bottom:0;width:14px}"
    ".ar-pop.r{left:calc(100% + 10px)}.ar-pop.r::before{left:-14px}"
    ".ar-pop.l{right:calc(100% + 10px)}.ar-pop.l::before{right:-14px}"
    f"{HV}:hover .ar-pop{{display:block}}"
    "@media (pointer:coarse) and (any-hover:none){.ar-pop{display:none!important}}"
    ".ar-pop .pn{font-size:15px;font-weight:800;color:#fff}.ar-pop .pc{margin-top:2px;color:#a3a3ab;font-size:12px}"
    ".ar-pop .pg{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:10px 0 2px;padding:8px 0;border-top:1px solid #2a2a30;border-bottom:1px solid #2a2a30}"
    ".ar-pop .pg2{grid-template-columns:repeat(2,1fr);margin-top:0;border-top:0}"
    ".ar-pop .pg div{display:flex;flex-direction:column;gap:2px}.ar-pop .pg span{font-size:10.5px;color:#8b8b93}"
    ".ar-pop .pg b{font-size:13px;font-weight:800;color:#eee;font-variant-numeric:tabular-nums}"
    ".ar-pop .up{color:#ff5a5f!important}.ar-pop .dn{color:#4c8dff!important}"
    ".ar-pop .ph{margin:10px 0 4px;font-size:11px;font-weight:800;color:#8b8b93}"
    ".ar-pop ul{list-style:none;margin:0;padding:0}.ar-pop li{display:flex;gap:6px;padding:2px 0}"
    ".ar-pop li i{flex:0 0 auto;font-style:normal;color:#6d6d75;font-size:11px;width:34px}"
    ".ar-pop li a,.ar-pop li em{color:#d7d7dc;text-decoration:none;font-style:normal}.ar-pop li a:hover{text-decoration:underline}"
    ".ar-pop .none{color:#6d6d75}"
    ".ar-pop .go{display:block;margin-top:12px;padding:9px 0;border-radius:10px;background:#0064ff;color:#fff!important;text-align:center;"
    "font-weight:800;font-size:13px;text-decoration:none}.ar-pop .go:hover{background:#1a73ff}"
)


def _plain(value, suffix=""):
    return "-" if value is None else f"{value:.1f}{suffix}"


def _pct(value):
    if value is None:
        return '<b>-</b>'

    tone = "up" if value > 0 else "dn" if value < 0 else ""

    return f'<b class="{tone}">{value:+.2f}%</b>'


def _list(items, empty):
    if not items:
        return f'<ul><li class="none">{html.escape(empty)}</li></ul>'

    rows = []

    for item in items:
        title = html.escape(item["title"])
        body = (f'<a href="{html.escape(item["url"], quote=True)}" target="_blank" rel="noopener noreferrer">{title}</a>'
                if item.get("url") else f'<em>{title}</em>')
        rows.append(f'<li><i>{html.escape(item.get("date", ""))}</i>{body}</li>')

    return "<ul>" + "".join(rows) + "</ul>"


def popup(info, side):
    """info: fetch_info 결과. side: 'r'(종목 오른쪽으로 펼침) 또는 'l'(왼쪽으로 펼침).

    arena.py 가 종목 한 줄을 key 가 'arena_hv' 로 시작하는 컨테이너에 담고 그 안에 이 HTML 을 함께 넣습니다."""

    code = code_of(info["symbol"])
    sub = html.escape(code) if re.fullmatch(r"\d{6}", code) else ""

    return (
        f'<div class="ar-pop {side}"><div class="pn">{html.escape(info["name"])}</div><div class="pc">{sub}</div>'
        f'<div class="pg"><div><span>시가총액</span><b>{html.escape(info["cap"]) or "-"}</b></div>'
        f'<div><span>어제</span>{_pct(info["day_pct"])}</div>'
        f'<div><span>최근 일주일</span>{_pct(info["week_pct"])}</div></div>'
        f'<div class="pg pg2"><div><span>변동성(연, 최근 {info.get("risk_days", 0)}일)</span><b>{_plain(info.get("vol"), "%")}</b></div>'
        f'<div><span>최대 낙폭</span><b>{_plain(info.get("mdd"), "%")}</b></div>'
        f'<div><span>평소 하루 등락폭(1σ)</span><b>{_daily_band(info.get("vol"))}</b></div></div>'
        f'<div class="ph">최근 공시</div>{_list(info["disclosures"], "최근 공시가 없어요")}'
        f'<div class="ph">최근 뉴스</div>{_list(info["news"], "불러온 뉴스가 없어요")}'
        f'<a class="go" href="{html.escape(info["url"], quote=True)}" target="_blank" rel="noopener noreferrer">토스증권에서 보기 ↗</a></div>'
    )
