"""일봉 가격 불러오기(야후 금융 공개 데이터, 무료·서버 불필요) + 시험용 가상 데이터."""

import datetime
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
import streamlit as st

KST = ZoneInfo("Asia/Seoul")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json",
}

DEFAULT_UNIVERSE = {
    "005930": "삼성전자", "000660": "SK하이닉스", "373220": "LG에너지솔루션", "207940": "삼성바이오로직스",
    "005380": "현대차", "000270": "기아", "068270": "셀트리온", "105560": "KB금융", "035420": "NAVER",
    "005490": "POSCO홀딩스", "055550": "신한지주", "028260": "삼성물산", "012330": "현대모비스",
    "006400": "삼성SDI", "051910": "LG화학", "035720": "카카오", "086790": "하나금융지주",
    "032830": "삼성생명", "138040": "메리츠금융지주", "012450": "한화에어로스페이스",
    "034020": "두산에너빌리티", "259960": "크래프톤", "086520": "에코프로", "196170": "알테오젠",
    "003670": "포스코퓨처엠",
}


def _fetch_one(code, years):
    last_error = "응답 없음"

    for suffix in (".KS", ".KQ"):
        try:
            response = requests.get(
                f"https://query1.finance.yahoo.com/v8/finance/chart/{code}{suffix}",
                params={"range": f"{int(years)}y", "interval": "1d", "events": "div,splits"},
                headers=HEADERS,
                timeout=(5, 15),
            )

            if response.status_code != 200:
                last_error = f"HTTP {response.status_code}"
                continue

            result = response.json()["chart"]["result"][0]
            stamps = result.get("timestamp") or []
            quote = result["indicators"]["quote"][0].get("close") or []
            adj = (result["indicators"].get("adjclose") or [{}])[0].get("adjclose") or quote
            rows = {
                datetime.datetime.fromtimestamp(ts, KST).date(): value
                for ts, value in zip(stamps, adj) if value
            }

            if len(rows) >= 60:
                series = pd.Series(rows, dtype=float)
                series.index = pd.to_datetime(series.index)

                return code, series.sort_index(), None

            last_error = "데이터가 부족합니다"
        except Exception as error:
            last_error = str(error)[-80:]

    return code, None, last_error


@st.cache_data(ttl=3 * 60 * 60, show_spinner=False)
def load_prices(codes, years):
    """(가격표 DataFrame[수정종가], {종목: 실패 사유}). 배당·분할을 반영한 수정 종가를 씁니다."""

    codes = list(codes)

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda c: _fetch_one(c, years), codes))

    data, errors = {}, {}

    for code, series, error in results:
        if series is None:
            errors[code] = error
        else:
            data[code] = series

    if not data:
        return pd.DataFrame(), errors

    prices = pd.DataFrame(data).sort_index()

    # 대부분 종목에 데이터가 있는 날만 남깁니다 (휴장일·부분 데이터 제거)
    prices = prices[prices.notna().sum(axis=1) >= max(1, int(len(data) * 0.6))]

    return prices, errors


def demo_prices(codes, years, seed=7):
    """인터넷 없이 화면·전략을 시험해 볼 수 있는 가상 가격 (실제 시세가 아닙니다)."""

    end = pd.Timestamp(datetime.datetime.now(KST).date())
    days = pd.bdate_range(end=end, periods=int(252 * years))
    data = {}

    for code in codes:
        rng = np.random.default_rng(seed + int(code))   # 종목마다 고정된 가상 가격 (조합이 달라도 같음)
        drift = rng.normal(0.0004, 0.0003)
        vol = rng.uniform(0.012, 0.03)
        shocks = rng.normal(drift, vol, len(days))
        data[code] = 50000 * np.exp(np.cumsum(shocks))

    return pd.DataFrame(data, index=days)


def latest_closed_date(prices, now=None):
    """마지막 '장마감 확정' 거래일. 오늘 봉은 15:55 이후에만 확정으로 봅니다."""

    now = now or datetime.datetime.now(KST)
    last = prices.index[-1].date()

    if last == now.date() and now.time() < datetime.time(15, 55):
        earlier = [d for d in prices.index if d.date() < now.date()]

        return earlier[-1] if earlier else None

    return prices.index[-1]

