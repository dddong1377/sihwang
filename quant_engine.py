"""퀀트 전략 검증(백테스트)·모의 매매 엔진 — 계산만 하는 순수 모듈입니다.

원칙
- 신호는 그날 종가까지의 데이터로만 계산하고, 주문은 '다음 거래일 종가'에 체결합니다 (미래 정보 사용 금지).
- 주식 수는 정수로 사고팔고, 매수 수수료·매도 수수료+거래세를 반영합니다.
- 백테스트와 모의 계좌가 같은 시뮬레이터(step)를 씁니다. 그래서 같은 전략·같은 데이터면 결과가 같습니다.
"""

import math

import numpy as np
import pandas as pd

DEFAULT_FEE = 0.00015      # 매수·매도 수수료(편도) 0.015%
DEFAULT_TAX = 0.0018       # 매도 거래세 0.18% (코스피·코스닥 현행 수준에 가까운 값, 직접 바꿀 수 있음)
TRADING_DAYS = 252


# ---------------------------------------------------------------
# 전략: 가격표(날짜×종목) → 목표 비중표. 값이 NaN인 날은 '주문 없음', 숫자가 있는 날은 그 비중으로 맞춥니다.
# ---------------------------------------------------------------

def _decision_rows(weights, changed):
    """바뀐 날만 비중을 남기고 나머지는 NaN(주문 없음)으로 둡니다."""

    out = weights.copy()
    out[~changed] = np.nan

    return out


def strategy_ma_cross(prices, fast=20, slow=60):
    """이동평균 교차: 단기선이 장기선 위에 있는 종목만 보유 (종목마다 같은 칸 크기, 나머지는 현금)."""

    f = prices.rolling(int(fast)).mean()
    s = prices.rolling(int(slow)).mean()
    sig = ((f > s) & s.notna()).astype(float)
    weights = sig / max(prices.shape[1], 1)
    changed = sig.diff().abs().sum(axis=1) > 0
    changed.iloc[0] = True

    return _decision_rows(weights, changed)


def strategy_momentum(prices, lookback=120, top_n=5, skip=5, rebalance="M"):
    """모멘텀: 최근 lookback일 수익률(최근 skip일 제외) 상위 top_n 종목을 같은 비중으로, 월/주 첫 거래일에 교체."""

    lookback, skip, top_n = int(lookback), int(skip), int(top_n)
    score = prices.shift(skip) / prices.shift(lookback + skip) - 1
    n = prices.shape[1]
    arr = np.zeros(prices.shape)
    cols = list(prices.columns)

    for i in range(len(prices)):
        row = score.iloc[i].dropna()
        row = row[row > 0]                      # 오르는 종목만 (없으면 전액 현금)

        if len(row):
            picks = row.sort_values(ascending=False).index[:min(top_n, n)]
            arr[i, [cols.index(c) for c in picks]] = 1.0 / min(top_n, n)

    weights = pd.DataFrame(arr, index=prices.index, columns=prices.columns)

    idx = prices.index
    key = idx.to_period("M") if rebalance == "M" else idx.to_period("W")
    first_of_period = pd.Series(key, index=idx).ne(pd.Series(key, index=idx).shift())
    first_of_period.iloc[0] = True

    return _decision_rows(weights, first_of_period)


def _rsi(prices, period):
    delta = prices.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = gain / loss.replace(0, np.nan)

    return 100 - 100 / (1 + rs)


def strategy_rsi_rebound(prices, period=14, buy_below=30, sell_above=55):
    """과매도 반등(RSI): RSI가 buy_below 아래로 내려가면 사고, sell_above 위로 오르면 팝니다."""

    rsi = _rsi(prices, int(period))
    hold = pd.DataFrame(0.0, index=prices.index, columns=prices.columns)
    state = pd.Series(0.0, index=prices.columns)

    for i in range(len(prices)):
        r = rsi.iloc[i]
        state[(r < buy_below)] = 1.0
        state[(r > sell_above)] = 0.0
        hold.iloc[i] = state

    weights = hold / max(prices.shape[1], 1)
    changed = hold.diff().abs().sum(axis=1) > 0
    changed.iloc[0] = True

    return _decision_rows(weights, changed)


STRATEGIES = {
    "ma_cross": {
        "label": "이동평균 교차 (추세 추종)",
        "fn": strategy_ma_cross,
        "params": [("fast", "단기 이동평균(일)", 5, 60, 20, 1), ("slow", "장기 이동평균(일)", 20, 250, 60, 5)],
        "help": "단기선이 장기선을 위로 뚫은 종목을 보유하고, 아래로 내려가면 팝니다. 종목마다 자금을 균등하게 나눠 둡니다.",
    },
    "momentum": {
        "label": "모멘텀 상위 N (월간 교체)",
        "fn": strategy_momentum,
        "params": [("lookback", "수익률 계산 기간(일)", 20, 250, 120, 5), ("top_n", "보유 종목 수", 1, 20, 5, 1)],
        "help": "매월 첫 거래일에 최근 수익률이 높은(그리고 플러스인) 상위 N개 종목을 같은 비중으로 담습니다.",
    },
    "rsi_rebound": {
        "label": "과매도 반등 (RSI)",
        "fn": strategy_rsi_rebound,
        "params": [("period", "RSI 기간(일)", 5, 30, 14, 1), ("buy_below", "이 값 아래면 매수", 10, 45, 30, 1), ("sell_above", "이 값 위면 매도", 45, 80, 55, 1)],
        "help": "많이 떨어져 RSI가 낮아진 종목을 사서, 어느 정도 회복하면 파는 역추세 전략입니다.",
    },
}


def make_targets(strategy, params, prices):
    spec = STRATEGIES[strategy]
    kwargs = {k: params[k] for k, *_ in spec["params"] if k in params}

    return spec["fn"](prices, **kwargs)


# ---------------------------------------------------------------
# 시뮬레이터
# ---------------------------------------------------------------

def blank_state(cash):
    return {"cash": float(cash), "positions": {}}


def _value(state, row):
    return state["cash"] + sum(p["qty"] * row.get(sym, np.nan) for sym, p in state["positions"].items()
                               if not math.isnan(row.get(sym, np.nan)))


def step(state, day, row, target, fee, tax, trades):
    """한 거래일(day)의 종가(row)에서 목표 비중(target: Series, None이면 주문 없음)대로 맞춥니다. state를 직접 고칩니다."""

    if target is None:
        return

    equity = _value(state, row)
    wanted = {}

    for sym, w in target.items():
        price = row.get(sym, np.nan)

        if w and w > 0 and not math.isnan(price) and price > 0:
            wanted[sym] = int((w * equity) // price)

    # 먼저 파는 것
    for sym in list(state["positions"]):
        price = row.get(sym, np.nan)

        if math.isnan(price):
            continue

        have = state["positions"][sym]["qty"]
        want = wanted.get(sym, 0)

        if have > want:
            qty = have - want
            gross = qty * price
            cost = gross * (fee + tax)
            pos = state["positions"][sym]
            pnl = (price - pos["avg"]) * qty - cost
            state["cash"] += gross - cost
            pos["qty"] -= qty
            trades.append({"date": str(day.date()), "symbol": sym, "side": "SELL", "qty": qty, "price": float(price),
                           "cost": float(cost), "pnl": float(pnl), "ret": float(price / pos["avg"] - 1)})

            if pos["qty"] <= 0:
                del state["positions"][sym]

    # 그다음 사는 것 (현금이 모자라면 비례해서 줄임)
    buys = []

    for sym, want in wanted.items():
        have = state["positions"].get(sym, {}).get("qty", 0)

        if want > have:
            buys.append((sym, want - have, row[sym]))

    need = sum(q * p * (1 + fee) for _, q, p in buys)
    scale = min(1.0, state["cash"] / need) if need > 0 else 1.0

    for sym, qty, price in buys:
        qty = int(qty * scale)

        while qty > 0 and qty * price * (1 + fee) > state["cash"]:
            qty -= 1

        if qty <= 0:
            continue

        gross = qty * price
        cost = gross * fee
        state["cash"] -= gross + cost
        pos = state["positions"].setdefault(sym, {"qty": 0, "avg": float(price)})
        pos["avg"] = (pos["avg"] * pos["qty"] + gross + cost) / (pos["qty"] + qty)
        pos["qty"] += qty
        trades.append({"date": str(day.date()), "symbol": sym, "side": "BUY", "qty": qty, "price": float(price),
                       "cost": float(cost), "pnl": 0.0, "ret": 0.0})


def run(prices, targets, state, fee=DEFAULT_FEE, tax=DEFAULT_TAX, start_after=None):
    """prices 가격표 위에서 state를 이어서 시뮬레이션합니다.

    start_after: 이 날짜 '다음 거래일'부터 체결 (모의 계좌 이어 달리기). None이면 처음부터.
    반환: (equity 시리즈, 거래 목록). state는 마지막 날 기준으로 갱신됩니다."""

    prices = prices.ffill()
    equity, trades = {}, []
    days = list(prices.index)

    for i, day in enumerate(days):
        if start_after is not None and day <= start_after:
            continue

        row = prices.iloc[i]
        prev = targets.iloc[i - 1] if i > 0 else None

        if prev is not None and not prev.isna().all():
            step(state, day, row, prev.fillna(0.0), fee, tax, trades)

        equity[day] = _value(state, row)

    return pd.Series(equity, dtype=float), trades


def buy_hold_equal(prices, cash, fee=DEFAULT_FEE):
    """비교 기준: 첫날 같은 금액씩 사서 계속 보유(수수료만 반영)."""

    prices = prices.ffill()
    first = prices.iloc[0]
    ok = first.dropna().index
    per = cash / max(len(ok), 1)
    qty = {s: int(per // (first[s] * (1 + fee))) for s in ok}
    spent = sum(qty[s] * first[s] * (1 + fee) for s in ok)
    rest = cash - spent
    series = (prices[ok] * pd.Series(qty)).sum(axis=1) + rest

    return series


# ---------------------------------------------------------------
# 성과 지표
# ---------------------------------------------------------------

def metrics(equity):
    """equity: 날짜별 평가금액. 지표 dict (비율은 0.1 = 10%)."""

    equity = equity.dropna()

    if len(equity) < 3 or equity.iloc[0] <= 0:
        return None

    ret = equity.pct_change().dropna()
    years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1e-9)
    total = equity.iloc[-1] / equity.iloc[0] - 1
    cagr = (equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1 if equity.iloc[-1] > 0 else -1.0
    vol = ret.std() * math.sqrt(TRADING_DAYS) if len(ret) > 1 else 0.0
    sharpe = (ret.mean() * TRADING_DAYS) / vol if vol else 0.0
    drawdown = equity / equity.cummax() - 1
    mdd = drawdown.min()

    return {
        "total": float(total), "cagr": float(cagr), "vol": float(vol), "sharpe": float(sharpe),
        "mdd": float(mdd), "calmar": float(cagr / abs(mdd)) if mdd < 0 else 0.0,
        "days": int(len(equity)), "start": equity.index[0], "end": equity.index[-1],
    }


def trade_stats(trades):
    sells = [t for t in trades if t["side"] == "SELL"]
    wins = [t for t in sells if t["pnl"] > 0]

    return {
        "count": len(trades),
        "round": len(sells),
        "win_rate": len(wins) / len(sells) if sells else None,
        "avg_ret": float(np.mean([t["ret"] for t in sells])) if sells else None,
        "cost": float(sum(t["cost"] for t in trades)),
    }


def drawdown(equity):
    return equity / equity.cummax() - 1


def split_metrics(equity, ratio):
    """앞쪽 (1-ratio)는 '개발 구간', 뒤쪽 ratio는 '검증 구간'. 검증 구간 성과가 많이 나쁘면 과최적화를 의심하세요."""

    cut = int(len(equity) * (1 - ratio))

    if cut < 30 or len(equity) - cut < 30:
        return None

    train, test = equity.iloc[:cut], equity.iloc[cut - 1:]

    return {"train": metrics(train), "test": metrics(test), "cut": equity.index[cut]}


def plan_orders(state, row, target):
    """다음 거래일에 낼 예정 주문(기준가=최근 종가). target이 None/전부 NaN이면 '주문 없음'."""

    if target is None or target.isna().all():
        return []

    target = target.fillna(0.0)
    equity = _value(state, row)
    orders = []

    for sym in sorted(set(target.index) | set(state["positions"])):
        price = row.get(sym, np.nan)

        if price is None or math.isnan(price) or price <= 0:
            continue

        want = int((target.get(sym, 0.0) * equity) // price) if target.get(sym, 0.0) > 0 else 0
        have = state["positions"].get(sym, {}).get("qty", 0)

        if want > have:
            orders.append((sym, "BUY", want - have, float(price)))
        elif have > want:
            orders.append((sym, "SELL", have - want, float(price)))

    orders.sort(key=lambda o: (o[1] != "SELL", o[0]))

    return orders
