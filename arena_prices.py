"""주식 대결 판정용 종가 조회.

weekly_market.candle_closes()는 토스 일봉을 '수정주가(adjusted=true)'로 받아옵니다.
주간 등락률 계산에는 괜찮지만, 대결은 그날 '실제 종가' 기준 등락률(증권사 앱에 보이는 값)로
승패를 가려야 하므로, 여기서는 수정주가를 쓰지 않고(adjusted=false) 따로 받아옵니다.

- closes_toss : 토스 Open API 원래 종가 (공개 데이터 모드이거나 auto에서 막히면 네이버로 대체)
- closes_naver: 네이버 금융 일별 시세 (수정주가 아님). 토스 값과 대조하는 용도로도 씁니다.

weekly_market.py는 고치지 않고 그 안의 함수만 가져다 씁니다.
"""

import datetime

import arena_official as official
import weekly_market as wm


def _toss_raw(symbol):
    """[(날짜, 종가)] 오름차순. 토스 일봉, 수정주가 아님."""

    result = wm.api_get(
        "/api/v1/candles",
        {
            "symbol": symbol,
            "interval": "1d",
            "count": wm.CANDLE_COUNT,
            "adjusted": "false",
        },
    )

    closes = []
    candles = (result.get("candles") or []) if isinstance(result, dict) else []

    for candle in candles:
        try:
            day = datetime.date.fromisoformat(str(candle.get("timestamp", ""))[:10])
        except ValueError:
            continue

        close = wm.num(candle.get("closePrice"))

        if close:
            closes.append((day, close))

    closes.sort()

    return closes


def closes_toss(symbol):
    """판정용 종가(원래 종가). 모드에 따라 토스 또는 네이버."""

    if not wm.public_mode():
        try:
            return _toss_raw(symbol)

        except Exception as error:
            if wm.openapi_mode() != "auto":
                raise

            wm._note_failure(error)

    return wm._candle_closes_public(symbol)


def closes_naver(symbol):
    """네이버 금융 일별 시세 [(날짜, 종가)] 오름차순 (수정주가 아님)."""

    return wm._candle_closes_public(symbol)


def cross_check_possible():
    """토스와 네이버가 서로 다른 출처일 때만 대조할 수 있습니다."""

    return not wm.public_mode()


def official_day(symbol, day):
    """대결일(오늘) 증권사 앱 기준 공식 등락률 (arena_official 참고)."""

    return official.official_day(symbol, day)
