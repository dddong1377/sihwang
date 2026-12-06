"""퀀트 지표 계산.

- gs-quant(골드만삭스 오픈소스)가 설치돼 있으면 gs_quant.timeseries 의 함수(변동성·최대낙폭·상관·베타 등)를 쓰고,
  없거나 실패하면 같은 정의의 자체 계산(pandas)으로 대신합니다. 어느 쪽이든 화면과 숫자 모양은 같습니다.
- 골드만삭스 계정(Marquee)이 필요한 데이터·백테스트는 쓰지 않습니다. 우리가 가진 토스·네이버 종가에 계산만 돌립니다.
- 모든 함수는 날짜 인덱스의 pandas Series(종가)를 받습니다. 값이 모자라면 None 을 돌려줍니다.
"""

import math

import pandas as pd

TRADING_DAYS = 252

try:  # gs-quant 는 선택 사항입니다. 없어도 앱은 그대로 동작합니다.
    from gs_quant import timeseries as _gs
    import gs_quant as _gs_pkg

    GS_VERSION = getattr(_gs_pkg, "__version__", "") or ""
except Exception:  # 설치 안 됨 · 버전 충돌 등 어떤 이유든 자체 계산으로
    _gs = None
    GS_VERSION = ""


def engine_label():
    return f"gs-quant {GS_VERSION}".strip() if _gs is not None else "자체 계산 (gs-quant 미설치)"


def to_series(closes):
    """[(날짜, 종가)] → 날짜순 Series (날짜 인덱스, 시간대 없음)."""

    rows = [(pd.Timestamp(day), float(close)) for day, close in closes or [] if close]

    if not rows:
        return pd.Series(dtype=float)

    series = pd.Series({day: close for day, close in rows}).sort_index()

    return series[~series.index.duplicated(keep="last")]


def _clean(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None

    return None if math.isnan(value) or math.isinf(value) else value


def _gs_try(fn_name, *args, **kwargs):
    """gs-quant 함수를 불러 보고 실패하면 None (그러면 호출한 쪽이 자체 계산을 씁니다)."""

    if _gs is None:
        return None

    try:
        return getattr(_gs, fn_name)(*args, **kwargs)
    except Exception:
        return None


def daily_returns(prices):
    return prices.pct_change().dropna()


def period_return(prices, days):
    """최근 days 거래일 수익률(%)."""

    if len(prices) <= days:
        return None

    return _clean((prices.iloc[-1] / prices.iloc[-1 - days] - 1) * 100)


def volatility(prices, window=None):
    """연환산 변동성(%). 일간 수익률 표준편차 × √252."""

    series = prices.iloc[-(window + 1):] if window else prices

    if len(series) < 6:
        return None

    out = _gs_try("volatility", series)

    if out is not None and len(out) and _clean(out.iloc[-1]) is not None:
        return _clean(out.iloc[-1])

    return _clean(daily_returns(series).std(ddof=1) * math.sqrt(TRADING_DAYS) * 100)


def drawdown_series(prices):
    """고점 대비 하락률(%) 시계열 (0 이하)."""

    if prices.empty:
        return prices

    return (prices / prices.cummax() - 1) * 100


def max_drawdown(prices):
    """기간 중 최대 낙폭(%, 음수)."""

    if len(prices) < 3:
        return None

    out = _gs_try("max_drawdown", prices)

    if out is not None and len(out) and _clean(out.iloc[-1]) is not None:
        value = _clean(out.iloc[-1])

        # gs-quant 는 비율(-0.2)로 돌려주는 버전이 있어 % 단위로 맞춥니다.
        return value * 100 if abs(value) <= 1 else value

    return _clean(drawdown_series(prices).min())


def sharpe(prices, risk_free_pct=0.0):
    """샤프지수 = (연환산 평균수익률 - 무위험수익률) / 연환산 변동성. 무위험수익률은 직접 입력(기본 0%)."""

    rets = daily_returns(prices)

    if len(rets) < 20 or rets.std(ddof=1) == 0:
        return None

    annual = rets.mean() * TRADING_DAYS * 100

    return _clean((annual - risk_free_pct) / (rets.std(ddof=1) * math.sqrt(TRADING_DAYS) * 100))


def sortino(prices, risk_free_pct=0.0):
    """소르티노지수: 위험을 '하락한 날'의 흔들림으로만 계산."""

    rets = daily_returns(prices)

    if len(rets) < 20:
        return None

    down = rets[rets < 0]

    if len(down) < 3 or down.std(ddof=1) == 0:
        return None

    annual = rets.mean() * TRADING_DAYS * 100

    return _clean((annual - risk_free_pct) / (down.std(ddof=1) * math.sqrt(TRADING_DAYS) * 100))


def var_95(prices):
    """하루 손실 위험(95%): 과거 수익률 하위 5% 값(%). 예) -3.2 → 20일 중 하루쯤은 -3.2% 이하."""

    rets = daily_returns(prices)

    if len(rets) < 30:
        return None

    return _clean(rets.quantile(0.05) * 100)


def win_rate(prices):
    rets = daily_returns(prices)

    if rets.empty:
        return None

    return _clean((rets > 0).mean() * 100)


def rsi(prices, window=14):
    """RSI(0~100). 70 이상 과열권, 30 이하 침체권으로 흔히 봅니다."""

    if len(prices) < window + 2:
        return None

    delta = prices.diff().dropna()
    gain = delta.clip(lower=0).ewm(alpha=1 / window, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / window, adjust=False).mean()

    if loss.iloc[-1] == 0:
        return 100.0

    return _clean(100 - 100 / (1 + gain.iloc[-1] / loss.iloc[-1]))


def ma_gap(prices, window):
    """현재가가 window일 이동평균보다 몇 % 위(+)/아래(-)인지."""

    if len(prices) < window:
        return None

    return _clean((prices.iloc[-1] / prices.iloc[-window:].mean() - 1) * 100)


def high_low_position(prices):
    """기간 내 고점 대비(%)·저점 대비(%)."""

    if prices.empty:
        return None, None

    return _clean((prices.iloc[-1] / prices.max() - 1) * 100), _clean((prices.iloc[-1] / prices.min() - 1) * 100)


def correlation(a, b):
    """두 종목 일간 수익률의 상관계수(-1~1). 1에 가까울수록 같이 움직임."""

    both = pd.concat([daily_returns(a), daily_returns(b)], axis=1, join="inner").dropna()

    if len(both) < 20:
        return None

    return _clean(both.iloc[:, 0].corr(both.iloc[:, 1]))


def beta(a, b):
    """b(기준) 대비 a의 민감도. 1.5 → b가 1% 움직일 때 a는 평균 1.5% 움직임."""

    both = pd.concat([daily_returns(a), daily_returns(b)], axis=1, join="inner").dropna()

    if len(both) < 20 or both.iloc[:, 1].var() == 0:
        return None

    return _clean(both.iloc[:, 0].cov(both.iloc[:, 1]) / both.iloc[:, 1].var())


def rebased(prices):
    """첫날을 100으로 맞춘 비교용 시계열."""

    if prices.empty:
        return prices

    return prices / prices.iloc[0] * 100


def rolling_vol(prices, window=20):
    return daily_returns(prices).rolling(window).std(ddof=1).dropna() * math.sqrt(TRADING_DAYS) * 100


def summary(prices, risk_free_pct=0.0):
    """한 종목의 핵심 지표 모음 (dict)."""

    high_gap, low_gap = high_low_position(prices)

    return {
        "last": _clean(prices.iloc[-1]) if len(prices) else None,
        "days": int(len(prices)),
        "r1m": period_return(prices, 21),
        "r3m": period_return(prices, 63),
        "r6m": period_return(prices, 126),
        "r1y": period_return(prices, 252),
        "vol": volatility(prices),
        "vol20": volatility(prices, 20),
        "mdd": max_drawdown(prices),
        "sharpe": sharpe(prices, risk_free_pct),
        "sortino": sortino(prices, risk_free_pct),
        "var95": var_95(prices),
        "win": win_rate(prices),
        "rsi": rsi(prices),
        "ma20": ma_gap(prices, 20),
        "ma60": ma_gap(prices, 60),
        "from_high": high_gap,
        "from_low": low_gap,
    }


def short_risk(prices):
    """짧은 기간(최근 10~20일)용: (연환산 변동성%, 최대낙폭%). 토너먼트 종목 카드에서 씁니다."""

    return volatility(prices), max_drawdown(prices)
