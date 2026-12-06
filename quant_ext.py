"""퀀트 확장 계산 (pandas · numpy 만 사용, scipy 불필요).

- 모든 함수는 날짜 인덱스의 종가 Series 를 받고, 데이터가 모자라거나 계산이 안 되면 예외 대신 None 을 돌려줍니다.
- 화면(streamlit)에 의존하지 않아서 따로 테스트할 수 있습니다.
- 모든 결과는 과거 가격으로 계산한 참고 지표이며 매수·매도 신호나 투자 권유가 아닙니다.
"""

import html
import math

import numpy as np
import pandas as pd

TD = 252


def _f(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None

    return None if math.isnan(value) or math.isinf(value) else value


def _rets(prices):
    return prices.pct_change().dropna()


def _ok(prices, minimum):
    return prices is not None and len(prices) >= minimum


# ---------------------------------------------------------------
# 1. 리스크 심화
# ---------------------------------------------------------------

def var_cvar(prices, level=95):
    """(VaR, CVaR) % 단위 (음수). VaR = 하위 (100-level)% 하루 수익률, CVaR = 그 이하 날들의 평균 (최악의 날들의 평균)."""

    if not _ok(prices, 31):
        return None, None

    rets = _rets(prices)

    if len(rets) < 30:
        return None, None

    cut = rets.quantile((100 - level) / 100)
    tail = rets[rets <= cut]

    return _f(cut * 100), _f(tail.mean() * 100) if len(tail) else None


def calmar(prices):
    """칼마비율 = 연환산 수익률(%) ÷ |최대 낙폭(%)|. 낙폭이 0 이면 None."""

    if not _ok(prices, 60):
        return None

    years = len(prices) / TD
    total = prices.iloc[-1] / prices.iloc[0]

    if total <= 0 or years <= 0:
        return None

    cagr = (total ** (1 / years) - 1) * 100
    mdd = ((prices / prices.cummax() - 1) * 100).min()

    if not mdd or mdd >= 0:
        return None

    return _f(cagr / abs(mdd))


def drawdown_info(prices):
    """낙폭 상세. 현재 낙폭 중인지, 최대 낙폭이 언제 시작·바닥·회복됐는지 (거래일 수)."""

    if not _ok(prices, 5):
        return None

    peak = prices.cummax()
    dd = (prices / peak - 1) * 100
    mdd = _f(dd.min())
    trough = dd.idxmin()
    peak_day = prices.loc[:trough].idxmax()
    after = prices.loc[trough:]
    back = after[after >= prices.loc[peak_day]]
    recovery = back.index[0] if len(back) else None

    def span(a, b):
        return int(len(prices.loc[a:b]) - 1)

    zeros = dd[dd >= 0]
    last_peak = zeros.index[-1] if len(zeros) else prices.index[0]
    under = dd < 0
    groups = (under != under.shift()).cumsum()
    runs = under.groupby(groups).agg(["first", "sum"])
    longest = int(runs[runs["first"]]["sum"].max()) if bool(runs["first"].any()) else 0

    return {
        "now": _f(dd.iloc[-1]),
        "in_drawdown": bool(dd.iloc[-1] < 0),
        "underwater_days": span(last_peak, prices.index[-1]) if dd.iloc[-1] < 0 else 0,
        "mdd": mdd,
        "peak_day": peak_day,
        "trough_day": trough,
        "fall_days": span(peak_day, trough),
        "recovery_day": recovery,
        "recover_days": span(trough, recovery) if recovery is not None else None,
        "longest_underwater": longest,
    }


# ---------------------------------------------------------------
# 2. 기술 신호 요약
# ---------------------------------------------------------------

def _rsi_series(prices, window=14):
    delta = prices.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / window, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / window, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)

    return 100 - 100 / (1 + rs)


def macd_values(prices):
    """(MACD, 시그널, 히스토그램) 마지막 값."""

    if not _ok(prices, 35):
        return None, None, None

    fast = prices.ewm(span=12, adjust=False).mean()
    slow = prices.ewm(span=26, adjust=False).mean()
    line = fast - slow
    signal = line.ewm(span=9, adjust=False).mean()

    return _f(line.iloc[-1]), _f(signal.iloc[-1]), _f((line - signal).iloc[-1])


def bollinger_b(prices, window=20):
    """볼린저 %B: 0=하단, 0.5=중심, 1=상단 (밴드 폭 2σ)."""

    if not _ok(prices, window + 1):
        return None

    mid = prices.rolling(window).mean()
    sd = prices.rolling(window).std(ddof=0)
    width = 4 * sd.iloc[-1]

    if not width or math.isnan(width):
        return None

    return _f((prices.iloc[-1] - (mid.iloc[-1] - 2 * sd.iloc[-1])) / width)


def stochastic(prices, window=14, smooth=3):
    """종가 기준 스토캐스틱 (%K, %D). 일봉 고가·저가 대신 종가의 최고·최저를 씁니다."""

    if not _ok(prices, window + smooth + 1):
        return None, None

    low = prices.rolling(window).min()
    high = prices.rolling(window).max()
    k = (prices - low) / (high - low).replace(0, np.nan) * 100
    d = k.rolling(smooth).mean()

    return _f(k.iloc[-1]), _f(d.iloc[-1])


SIGNAL_DEFAULTS = {
    "rsi_window": 14, "rsi_bull": 55, "rsi_bear": 45, "rsi_hot": 70, "rsi_cold": 30,
    "bb_window": 20, "bb_bull": 0.6, "bb_bear": 0.4,
    "ma_windows": (5, 20, 60, 120), "stoch_window": 14,
    "w": {"rsi": 1, "macd": 1, "boll": 1, "ma": 1, "stoch": 1},   # 지표별 가중치 (0 = 끄기, 2 = 두 배)
}


def signal_params(custom=None):
    """기본 기준에 사용자 설정을 덮어씌운 dict (잘못된 값은 기본값으로)."""

    out = {**SIGNAL_DEFAULTS, "w": dict(SIGNAL_DEFAULTS["w"])}

    for key, value in (custom or {}).items():
        if key == "w" and isinstance(value, dict):
            out["w"].update({k: max(0, min(3, int(v))) for k, v in value.items() if k in out["w"]})
        elif key in out and key != "w":
            out[key] = value

    return out


def signals(prices, params=None):
    """기술 신호 요약 (기준은 params 로 조절 가능, 기본은 SIGNAL_DEFAULTS).

    {"items":[{name,value,score,weight,note}], "total", "max", "label", "caution"}
    score: +1 강세 쪽 / 0 중립 / -1 약세 쪽. total = 가중치를 곱해 더한 값. 매수·매도 신호가 아니라 지금 모양을 요약한 참고용입니다."""

    if not _ok(prices, 35):
        return None

    p = signal_params(params)
    w = p["w"]
    items = []

    def add(key, name, value, score, note):
        if w.get(key, 1) > 0:
            items.append({"name": name, "value": value, "score": score, "weight": w[key], "note": note})

    rsi_window = int(p["rsi_window"])
    rsi_now = _f(_rsi_series(prices, rsi_window).iloc[-1])

    if rsi_now is not None:
        score = 1 if rsi_now > p["rsi_bull"] else -1 if rsi_now < p["rsi_bear"] else 0
        add("rsi", f"RSI({rsi_window})", f"{rsi_now:.0f}", score,
            "상승 힘이 우세" if score > 0 else "하락 힘이 우세" if score < 0 else "힘의 균형")

    line, sig, hist = macd_values(prices)

    if hist is not None:
        score = 1 if hist > 0 else -1 if hist < 0 else 0
        add("macd", "MACD(12·26·9)", f"{hist:+.2f}", score,
            "시그널선 위 (상승 모멘텀)" if score > 0 else "시그널선 아래 (하락 모멘텀)" if score < 0 else "시그널선과 같음")

    bb_window = int(p["bb_window"])
    pb = bollinger_b(prices, bb_window)

    if pb is not None:
        score = 1 if pb > p["bb_bull"] else -1 if pb < p["bb_bear"] else 0
        add("boll", f"볼린저 %B({bb_window})", f"{pb:.2f}", score,
            "밴드 위쪽" if score > 0 else "밴드 아래쪽" if score < 0 else "밴드 중간")

    windows = sorted({int(x) for x in p["ma_windows"] if int(x) > 1 and len(prices) >= int(x)})

    if len(windows) >= 3:
        means = [prices.iloc[-x:].mean() for x in windows]
        chain = [prices.iloc[-1]] + means
        bull = all(chain[i] > chain[i + 1] for i in range(len(chain) - 1))
        bear = all(chain[i] < chain[i + 1] for i in range(len(chain) - 1))
        score = 1 if bull else -1 if bear else 0
        label = "/".join(str(x) for x in windows)
        add("ma", f"이평 배열({label})", "정배열" if bull else "역배열" if bear else "혼조", score,
            "주가 > 단기선 > 장기선 순서" if bull else "주가 < 단기선 < 장기선 순서" if bear else "선들이 뒤엉켜 있음")

    stoch_window = int(p["stoch_window"])
    k, d = stochastic(prices, stoch_window)

    if k is not None and d is not None:
        score = 1 if k > d and k > 50 else -1 if k < d and k < 50 else 0
        add("stoch", f"스토캐스틱({stoch_window}·3)", f"%K {k:.0f} / %D {d:.0f}", score,
            "50 위에서 상승 전환 중" if score > 0 else "50 아래에서 하락 중" if score < 0 else "방향 혼조")

    if not items:
        return None

    total = sum(item["score"] * item["weight"] for item in items)
    top = sum(item["weight"] for item in items)
    label = (
        "강세" if total >= top * 0.6 else "다소 강세" if total > 0 else
        "약세" if total <= -top * 0.6 else "다소 약세" if total < 0 else "중립"
    )

    warn = []
    hot, cold = p["rsi_hot"], p["rsi_cold"]

    if (rsi_now is not None and rsi_now >= hot) or (pb is not None and pb > 1) or (k is not None and k > 80):
        warn.append(f"단기 과열권 (RSI {hot:g}↑ · 볼린저 상단 이탈 · 스토캐스틱 80↑ 중 하나 이상)")

    if (rsi_now is not None and rsi_now <= cold) or (pb is not None and pb < 0) or (k is not None and k < 20):
        warn.append(f"단기 침체권 (RSI {cold:g}↓ · 볼린저 하단 이탈 · 스토캐스틱 20↓ 중 하나 이상)")

    return {"items": items, "total": total, "max": top, "label": label, "caution": warn}


# ---------------------------------------------------------------
# 3. 포트폴리오 · 상관
# ---------------------------------------------------------------

def returns_frame(series_map, minimum=30):
    """{이름: 종가 Series} → 공통 날짜의 일간 수익률 DataFrame. 겹치는 날이 모자라면 None."""

    parts = {}

    for name, prices in (series_map or {}).items():
        if _ok(prices, 5):
            parts[name] = prices.pct_change()

    if len(parts) < 2:
        return None

    frame = pd.concat(parts, axis=1, join="inner").dropna()

    return frame if len(frame) >= minimum else None


def min_variance_weights(cov):
    """공매도 없는 최소분산 비중. 음수가 나오는 종목을 하나씩 빼며 다시 계산(반복 제거법)."""

    n = cov.shape[0]
    idx = list(range(n))
    weights = np.ones(len(idx)) / len(idx)

    while True:
        sub = cov[np.ix_(idx, idx)]
        raw = np.linalg.pinv(sub) @ np.ones(len(idx))
        total = raw.sum()
        weights = raw / total if abs(total) > 1e-12 else np.ones(len(idx)) / len(idx)

        if len(idx) == 1 or (weights >= -1e-9).all():
            break

        idx.pop(int(np.argmin(weights)))

    full = np.zeros(n)
    full[idx] = np.clip(weights, 0, None)
    total = full.sum()

    return full / total if total > 0 else np.ones(n) / n


def risk_parity_weights(cov, iterations=500):
    """위험균등 비중: 종목마다 포트 변동성에 기여하는 몫이 같아지도록 고정점 반복."""

    n = cov.shape[0]
    sigma = np.sqrt(np.clip(np.diag(cov), 0, None))

    if (sigma <= 0).any():
        return np.ones(n) / n

    weights = (1 / sigma) / (1 / sigma).sum()

    for _ in range(iterations):
        contrib = weights * (cov @ weights)
        total = contrib.sum()

        if total <= 0 or (contrib <= 0).any():
            break

        updated = weights * np.sqrt((total / n) / contrib)
        updated = updated / updated.sum()

        if np.abs(updated - weights).max() < 1e-10:
            weights = updated
            break

        weights = updated

    return weights


def _port_stats(daily, rf_pct=0.0):
    if len(daily) < 20:
        return None

    equity = (1 + daily).cumprod()
    vol = daily.std(ddof=1) * math.sqrt(TD) * 100
    annual = daily.mean() * TD * 100

    return {
        "ret": _f(annual),
        "vol": _f(vol),
        "sharpe": _f((annual - rf_pct) / vol) if vol else None,
        "mdd": _f(((equity / equity.cummax() - 1) * 100).min()),
        "total": _f((equity.iloc[-1] - 1) * 100),
        "equity": equity * 100,
    }


def portfolio_report(series_map, rf_pct=0.0):
    """2~6종목 포트폴리오 비교.

    {"names","corr"(DataFrame),"days","avg_corr","portfolios":[{label,weights{이름:%},...stats}],"diversification"(동일비중 기준 분산효과 %)}"""

    frame = returns_frame(series_map)

    if frame is None or frame.shape[1] > 6:
        return None

    names = list(frame.columns)
    cov = frame.cov().values * TD
    sigma = np.sqrt(np.clip(np.diag(cov), 0, None))
    corr = frame.corr()
    n = len(names)
    ones = np.ones(n) / n

    choices = [("동일비중", ones), ("최소분산", min_variance_weights(cov)), ("위험균등", risk_parity_weights(cov))]
    out = []

    for label, weights in choices:
        stats = _port_stats(frame @ weights, rf_pct)

        if stats is None:
            continue

        stats["label"] = label
        stats["weights"] = {name: float(w * 100) for name, w in zip(names, weights)}
        out.append(stats)

    if not out:
        return None

    port_vol = math.sqrt(float(ones @ cov @ ones))
    weighted = float((ones * sigma).sum())
    diversification = (1 - port_vol / weighted) * 100 if weighted else None
    mask = ~np.eye(n, dtype=bool)

    return {
        "names": names, "corr": corr, "days": len(frame),
        "avg_corr": _f(corr.values[mask].mean()), "portfolios": out, "diversification": _f(diversification),
        "single_vol": {name: _f(s * 100) for name, s in zip(names, sigma)},
    }


def corr_html(corr):
    """상관행렬 색칠 표 HTML. 붉을수록 같이 움직이고, 푸를수록 반대로 움직입니다."""

    names = list(corr.columns)
    head = "".join(f"<th>{html.escape(str(name))}</th>" for name in names)
    rows = []

    for name in names:
        cells = []

        for other in names:
            value = _f(corr.loc[name, other])

            if value is None:
                cells.append("<td>-</td>")
            elif name == other:
                cells.append('<td style="background:rgba(128,128,128,.18)">1.00</td>')
            else:
                color = f"rgba(229,72,77,{min(abs(value), 1) * .55:.2f})" if value >= 0 else f"rgba(47,111,237,{min(abs(value), 1) * .55:.2f})"
                cells.append(f'<td style="background:{color}">{value:.2f}</td>')

        rows.append(f"<tr><th>{html.escape(str(name))}</th>{''.join(cells)}</tr>")

    return (
        '<style>.qh{overflow-x:auto;margin:6px 0}.qh table{border-collapse:collapse;font-size:12.5px;width:100%}'
        '.qh th,.qh td{border:1px solid rgba(128,128,128,.28);padding:6px 8px;text-align:center;white-space:nowrap;'
        'font-variant-numeric:tabular-nums}.qh th{font-weight:700;opacity:.85}</style>'
        f'<div class="qh"><table><tr><th></th>{head}</tr>{"".join(rows)}</table></div>'
    )


# ---------------------------------------------------------------
# 4. 팩터 (지수 대비)
# ---------------------------------------------------------------

def factor_stats(prices, index_prices, rf_pct=0.0):
    """시장(지수) 대비 베타·알파(연 %)·R²·상관·상승장/하락장 포착률. 겹치는 날이 모자라면 None."""

    if not _ok(prices, 30) or not _ok(index_prices, 30):
        return None

    both = pd.concat([prices.pct_change(), index_prices.pct_change()], axis=1, join="inner").dropna()

    if len(both) < 30:
        return None

    a, m = both.iloc[:, 0], both.iloc[:, 1]
    var_m = m.var()

    if not var_m or math.isnan(var_m):
        return None

    beta = a.cov(m) / var_m
    rf_d = rf_pct / 100 / TD
    alpha = ((a.mean() - rf_d) - beta * (m.mean() - rf_d)) * TD * 100
    corr = a.corr(m)
    up, down = m > 0, m < 0
    up_cap = a[up].mean() / m[up].mean() * 100 if up.any() and m[up].mean() else None
    down_cap = a[down].mean() / m[down].mean() * 100 if down.any() and m[down].mean() else None

    return {
        "days": len(both), "beta": _f(beta), "alpha": _f(alpha), "corr": _f(corr), "r2": _f(corr ** 2) if _f(corr) is not None else None,
        "up_capture": _f(up_cap), "down_capture": _f(down_cap),
    }


def momentum(prices):
    """모멘텀 (%): 12-1M(최근 1개월 제외한 12개월), 6-1M. 데이터가 모자라면 None."""

    def span(total, skip=21):
        if len(prices) <= total:
            return None

        return _f((prices.iloc[-1 - skip] / prices.iloc[-1 - total] - 1) * 100)

    return {"m12_1": span(252), "m6_1": span(126)}


def trend_strength(prices, window=60):
    """최근 window일 로그가격 직선 추세: (월 환산 기울기 %, 추세 일관성 R² 0~1)."""

    if not _ok(prices, window) or (prices.iloc[-window:] <= 0).any():
        return None, None

    y = np.log(prices.iloc[-window:].values)
    x = np.arange(window)
    slope, intercept = np.polyfit(x, y, 1)
    fit = slope * x + intercept
    ss_res = ((y - fit) ** 2).sum()
    ss_tot = ((y - y.mean()) ** 2).sum()
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0

    return _f((math.exp(slope * 21) - 1) * 100), _f(r2)


# ---------------------------------------------------------------
# 5. 백테스트 (신호가 난 다음 거래일 가격으로 체결 → 미래를 미리 보지 않음)
# ---------------------------------------------------------------

STRATEGIES = {
    "hold": "매수 후 보유",
    "ma": "이동평균 교차",
    "rsi": "RSI 역추세",
    "breakout": "N일 돌파 / M일 이탈",
    "boll": "볼린저 밴드 회귀",
}

DEFAULTS = {
    "hold": {},
    "ma": {"short": 20, "long": 60},
    "rsi": {"low": 30, "high": 55},
    "breakout": {"enter": 20, "exit": 10},
    "boll": {"window": 20},
}


def _stateful(enter, leave):
    pos, state = [], False

    for e, x in zip(enter.values, leave.values):
        if not state and bool(e):
            state = True
        elif state and bool(x):
            state = False

        pos.append(1.0 if state else 0.0)

    return pd.Series(pos, index=enter.index)


def desired_position(prices, kind, params):
    """종가 기준 '보유(1)/현금(0)' 목표 포지션. 체결은 다음 거래일."""

    params = {**DEFAULTS.get(kind, {}), **(params or {})}

    if kind == "hold":
        return pd.Series(1.0, index=prices.index)

    if kind == "ma":
        short, long = sorted((int(params["short"]), int(params["long"])))

        if short == long or len(prices) < long + 5:
            return None

        return (prices.rolling(short).mean() > prices.rolling(long).mean()).astype(float)

    if kind == "rsi":
        rsi = _rsi_series(prices)

        return _stateful(rsi < float(params["low"]), rsi > float(params["high"]))

    if kind == "breakout":
        n, m = int(params["enter"]), int(params["exit"])

        if len(prices) < max(n, m) + 5:
            return None

        high = prices.shift(1).rolling(n).max()
        low = prices.shift(1).rolling(m).min()

        return _stateful(prices > high, prices < low)

    if kind == "boll":
        window = int(params["window"])

        if len(prices) < window + 5:
            return None

        mid = prices.rolling(window).mean()
        sd = prices.rolling(window).std(ddof=0)

        return _stateful(prices < mid - 2 * sd, prices > mid)

    return None


def backtest(prices, kind="ma", params=None, fee_pct=0.1):
    """백테스트 한 번.

    fee_pct: 왕복(사고 팔기) 수수료·세금 합계 %. 사고팔 때 절반씩 냅니다.
    {"name","equity","buyhold","stats":{total,cagr,mdd,trades,win,exposure,bh_total,excess,sharpe},"trades","holding","pending"}"""

    if not _ok(prices, 60) or kind not in STRATEGIES:
        return None

    want = desired_position(prices, kind, params)

    if want is None:
        return None

    rets = prices.pct_change().fillna(0.0)
    fee = float(fee_pct) / 100 / 2

    def run(target):
        held = target.shift(1).fillna(0.0)
        change = held.diff().abs().fillna(held.iloc[0])
        daily = held * rets - change * fee

        return held, daily, 100 * (1 + daily).cumprod()

    held, daily, equity = run(want)
    _, bh_daily, bh_equity = run(pd.Series(1.0, index=prices.index))

    trades, start, entry_index = [], None, None
    values = held.values

    for i, value in enumerate(values):
        if value > 0 and start is None:
            start, entry_index = prices.index[i], i
        elif value == 0 and start is not None:
            trades.append({"in": start, "out": prices.index[i], "ret": _f(((1 + daily.iloc[entry_index:i + 1]).prod() - 1) * 100), "open": False})
            start = None

    if start is not None:
        trades.append({"in": start, "out": None, "ret": _f(((1 + daily.iloc[entry_index:]).prod() - 1) * 100), "open": True})

    closed = [t for t in trades if not t["open"] and t["ret"] is not None]
    years = len(prices) / TD
    final = float(equity.iloc[-1])
    vol = daily.std(ddof=1)

    stats = {
        "total": _f(final - 100),
        "cagr": _f(((final / 100) ** (1 / years) - 1) * 100) if years >= 0.25 and final > 0 else None,
        "mdd": _f(((equity / equity.cummax() - 1) * 100).min()),
        "trades": len(trades),
        "win": _f(sum(1 for t in closed if t["ret"] > 0) / len(closed) * 100) if closed else None,
        "exposure": _f(held.mean() * 100),
        "bh_total": _f(float(bh_equity.iloc[-1]) - 100),
        "sharpe": _f(daily.mean() / vol * math.sqrt(TD)) if vol and not math.isnan(vol) else None,
    }
    stats["excess"] = _f(stats["total"] - stats["bh_total"]) if stats["total"] is not None and stats["bh_total"] is not None else None

    holding = bool(want.iloc[-1] > 0)
    pending = "변경 없음"

    if len(want) >= 2 and want.iloc[-1] != held.iloc[-1]:
        pending = "다음 거래일에 매수 체결 예정" if holding else "다음 거래일에 매도 체결 예정"

    return {"name": STRATEGIES[kind], "equity": equity, "buyhold": bh_equity, "stats": stats, "trades": trades, "holding": holding, "pending": pending}


def compare_strategies(prices, fee_pct=0.1):
    """기본 설정으로 5가지 전략을 한꺼번에: [{전략, 누적수익, MDD, 거래, 승률, 매수보유 대비}]"""

    rows = []

    for kind, label in STRATEGIES.items():
        result = backtest(prices, kind, None, fee_pct)

        if result is None:
            continue

        s = result["stats"]
        rows.append({"전략": label, "누적수익(%)": s["total"], "최대낙폭(%)": s["mdd"], "거래(회)": s["trades"],
                     "승률(%)": s["win"], "매수보유 대비(%p)": s["excess"]})

    return rows


# ---------------------------------------------------------------
# 6. 몬테카를로
# ---------------------------------------------------------------

def monte_carlo(prices, horizon=63, paths=1000, seed=42):
    """과거 일간 수익률을 무작위로 다시 뽑아(부트스트랩) 앞으로 horizon 거래일의 가능한 흐름을 시뮬레이션.

    {"fan": DataFrame(0~horizon일 x 5/25/50/75/95 분위, 시작=100), "prob_up", "prob_loss10", "median", "p5", "p95", "hist": (구간 중심, 개수)}"""

    if not _ok(prices, 61):
        return None

    rets = _rets(prices).values

    if len(rets) < 60 or not np.isfinite(rets).all():
        return None

    rng = np.random.default_rng(seed)
    sample = rng.choice(rets, size=(paths, int(horizon)), replace=True)
    curve = np.cumprod(1 + sample, axis=1)
    quant = np.percentile(curve, [5, 25, 50, 75, 95], axis=0) * 100
    quant = np.hstack([np.full((5, 1), 100.0), quant])
    fan = pd.DataFrame(quant.T, columns=["5%", "25%", "중앙값", "75%", "95%"])
    final = (curve[:, -1] - 1) * 100
    counts, edges = np.histogram(final, bins=20)

    return {
        "fan": fan, "prob_up": _f((final > 0).mean() * 100), "prob_loss10": _f((final <= -10).mean() * 100),
        "median": _f(np.median(final)), "p5": _f(np.percentile(final, 5)), "p95": _f(np.percentile(final, 95)),
        "hist": ([float((edges[i] + edges[i + 1]) / 2) for i in range(len(counts))], [int(c) for c in counts]),
        "paths": int(paths), "horizon": int(horizon),
    }


# ---------------------------------------------------------------
# 7. 시장 국면
# ---------------------------------------------------------------

def regime(prices, forward=20):
    """국면 판별 (60일선 기울기 · 주가 위치 · 변동성 백분위).

    {"label","high_vol","slope","gap","vol_pct","rows":[{국면,일수,비중,이후20일 평균,상승 비율}],"days"}"""

    if not _ok(prices, 140):
        return None

    ma = prices.rolling(60).mean()
    slope = (ma / ma.shift(20) - 1) * 100
    gap = (prices / ma - 1) * 100
    vol = _rets(prices).rolling(20).std(ddof=1).reindex(prices.index) * math.sqrt(TD) * 100
    valid = slope.notna()

    label = pd.Series(np.where((slope > 1.5) & (gap > 0), "상승", np.where((slope < -1.5) & (gap < 0), "하락", "횡보")), index=prices.index)
    label = label.where(valid)
    vol_valid = vol.dropna()

    if vol_valid.empty or not valid.any():
        return None

    cut = vol_valid.quantile(0.8)
    high = (vol >= cut) & vol.notna()
    ahead = (prices.shift(-forward) / prices - 1) * 100
    total = int(valid.sum())

    def row(name, mask):
        days = int(mask.sum())
        fwd = ahead[mask].dropna()

        return {
            "국면": name, "일수": days, "비중(%)": _f(days / total * 100) if total else None,
            f"이후 {forward}일 평균(%)": _f(fwd.mean()) if len(fwd) else None,
            "상승 비율(%)": _f((fwd > 0).mean() * 100) if len(fwd) else None, "표본": int(len(fwd)),
        }

    rows = [row(name, label == name) for name in ("상승", "횡보", "하락")] + [row("고변동(변동성 상위 20%)", high & valid)]

    return {
        "label": str(label.iloc[-1]) if pd.notna(label.iloc[-1]) else None,
        "high_vol": bool(high.iloc[-1]),
        "slope": _f(slope.iloc[-1]), "gap": _f(gap.iloc[-1]),
        "vol_pct": _f((vol_valid <= vol_valid.iloc[-1]).mean() * 100),
        "rows": rows, "days": total,
    }
