"""퀀트 분석용 가격 데이터: 종목 이름/코드 찾기 + 1년치 일별 종가.

모두 공개 데이터(토스 Open API, 네이버 금융)이며, 못 받으면 예외 대신 빈 값/메시지를 돌려줍니다.
다른 파일은 고치지 않고 weekly_market(wm) 안의 함수만 가져다 씁니다.
"""

import datetime
import re

import requests
import streamlit as st

import weekly_market as wm

DAYS = 260  # 약 1년 + 여유

_HEAD = {"User-Agent": wm.NAVER_WEB_HEADERS["User-Agent"], "Referer": "https://finance.naver.com/"}


def code_of(text):
    return re.sub(r"^[Aa]", "", str(text or "").strip())


@st.cache_data(ttl=3600, show_spinner=False)
def find_stock(query):
    """이름 또는 6자리 코드 → (코드, 이름). 못 찾으면 (None, 메시지)."""

    query = str(query or "").strip()

    if not query:
        return None, "종목 이름이나 6자리 코드를 입력해 주세요."

    if re.fullmatch(r"[Aa]?\d{6}", query):
        code = code_of(query)

        return code, _name_of(code) or code

    try:
        response = requests.get(
            "https://ac.stock.naver.com/ac",
            params={"q": query, "target": "stock"},
            headers=_HEAD,
            timeout=6,
        )
        items = response.json().get("items") or []

        for item in items:
            code = str(item.get("code") or "")

            if re.fullmatch(r"\d{6}", code):
                return code, str(item.get("name") or query)

    except Exception:
        pass

    return None, f"'{query}' 종목을 찾지 못했어요. 6자리 종목코드로 입력해 보세요."


def _name_of(code):
    try:
        response = requests.get(f"https://m.stock.naver.com/api/stock/{code}/basic", headers=wm.NAVER_MOBILE_HEADERS, timeout=6)

        return str(response.json().get("stockName") or "")
    except Exception:
        return ""


def _naver_long(code, days):
    """네이버 모바일 일별 시세를 여러 쪽 받아 이어 붙입니다. [(날짜, 종가)]"""

    out = {}
    page = 1

    while len(out) < days and page <= 15:
        response = requests.get(
            f"https://m.stock.naver.com/api/stock/{code}/price",
            params={"pageSize": 60, "page": page},
            headers=wm.NAVER_MOBILE_HEADERS,
            timeout=8,
        )

        if response.status_code != 200:
            break

        data = response.json()
        items = data if isinstance(data, list) else (data.get("priceInfos") or [])

        if not items:
            break

        for item in items:
            try:
                day = datetime.date.fromisoformat(str(item.get("localTradedAt", ""))[:10])
            except ValueError:
                continue

            close = wm.num(item.get("closePrice"))

            if close:
                out[day] = close

        page += 1

    return sorted(out.items())


def _yahoo_long(code):
    for suffix in (".KS", ".KQ"):
        try:
            response = requests.get(
                f"https://query1.finance.yahoo.com/v8/finance/chart/{code}{suffix}",
                params={"range": "2y", "interval": "1d"},
                headers=wm.YAHOO_HEADERS,
                timeout=8,
            )

            if response.status_code != 200:
                continue

            result = response.json()["chart"]["result"][0]
            rows = [
                (datetime.datetime.fromtimestamp(ts, wm.KST).date(), close)
                for ts, close in zip(result.get("timestamp") or [], result["indicators"]["quote"][0].get("close") or [])
                if close
            ]

            if rows:
                return sorted(rows)

        except Exception:
            continue

    return []


@st.cache_data(ttl=900, show_spinner=False)
def closes(code, days=DAYS):
    """(종가 목록, 출처 이름, 오류 메시지). 오래된 순. 실패하면 목록이 비어 있습니다."""

    code = code_of(code)
    errors = []

    for name, fn in (("네이버 금융", lambda: _naver_long(code, days)), ("야후 파이낸스", lambda: _yahoo_long(code))):
        try:
            rows = fn()

            if len(rows) >= 30:
                return rows[-days:], name, ""

            errors.append(f"{name}: 데이터 {len(rows)}개뿐")

        except Exception as error:
            errors.append(f"{name}: {str(error)[:60]}")

    return [], "", " / ".join(errors) or "가격을 불러오지 못했어요."


INDEXES = {"KOSPI": "^KS11", "KOSDAQ": "^KQ11"}


@st.cache_data(ttl=1800, show_spinner=False)
def index_closes(name="KOSPI"):
    """(지수 종가 목록, 오류 메시지). 야후 파이낸스 지수 일봉 2년. 실패하면 빈 목록."""

    symbol = INDEXES.get(name, name)

    try:
        response = requests.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
            params={"range": "2y", "interval": "1d"},
            headers=wm.YAHOO_HEADERS,
            timeout=8,
        )

        if response.status_code != 200:
            return [], f"야후 응답 {response.status_code}"

        result = response.json()["chart"]["result"][0]
        rows = [
            (datetime.datetime.fromtimestamp(ts, wm.KST).date(), close)
            for ts, close in zip(result.get("timestamp") or [], result["indicators"]["quote"][0].get("close") or [])
            if close
        ]

        return sorted(rows), "" if rows else "지수 데이터가 비어 있어요."
    except Exception as error:
        return [], str(error)[:80]
