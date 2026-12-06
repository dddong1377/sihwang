"""페어 트레이딩 계산 (pandas/numpy만 사용). 입력은 날짜 인덱스 종가 Series.

공적분(Engle-Granger) · 헤지비율 · 스프레드 반감기(OU) · 칼만 동적 헤지비율 · z-score 진입 규칙 백테스트.
일봉 1년(약 250개)은 표본이 짧아서 통계적 검정력이 약합니다. 결과는 참고용이에요.
"""

import itertools
import math

import numpy as np
import pandas as pd

TD = 252
# Engle-Granger(2변수, 상수항) 임계값 — MacKinnon 근사
EG_CRIT = {"1%": -3.90, "5%": -3.34, "10%": -3.04}


def _f(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None

    return None if math.isnan(v) or math.isinf(v) else v


def aligned_logs(a, b):
    both = pd.concat([a, b], axis=1, join="inner").dropna()
    both = both[(both > 0).all(axis=1)]

    if len(both) < 60:
        return None

    return np.log(both.iloc[:, 0]), np.log(both.iloc[:, 1])


def ols(ly, lx):
    """ly = a + b*lx + e → (a, b, e Series)"""

    x = lx.values
    X = np.column_stack([np.ones(len(x)), x])
    coef, *_ = np.linalg.lstsq(X, ly.values, rcond=None)
    resid = ly.values - X @ coef

    return float(coef[0]), float(coef[1]), pd.Series(resid, index=ly.index)


def adf_stat(e, lags=1):
    """상수 없는 ADF t통계량: Δe_t = γ e_{t-1} + Σ δ_i Δe_{t-i} + u. 더 음수일수록 정상(평균회귀)."""

    e = np.asarray(e, dtype=float)
    d = np.diff(e)
    n = len(d)

    if n < 30 + lags:
        return None

    rows = n - lags
    cols = [e[lags:-1]]

    for i in range(1, lags + 1):
        cols.append(d[lags - i:n - i])

    X = np.column_stack(cols)
    y = d[lags:]
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ coef
    dof = rows - X.shape[1]

    if dof <= 0:
        return None

    sigma2 = float(resid @ resid) / dof

    try:
        se = math.sqrt(sigma2 * float(np.linalg.inv(X.T @ X)[0, 0]))
    except Exception:
        return None

    return _f(coef[0] / se) if se > 0 else None


def half_life(spread):
    """OU 반감기(일): s_t = a + φ s_{t-1} → ln2 / (-ln φ). 0<φ<1 이 아니면 None."""

    s = np.asarray(spread, dtype=float)

    if len(s) < 30:
        return None

    X = np.column_stack([np.ones(len(s) - 1), s[:-1]])
    coef, *_ = np.linalg.lstsq(X, s[1:], rcond=None)
    phi = float(coef[1])

    if not (0 < phi < 1):
        return None

    return _f(math.log(2) / -math.log(phi))


def kalman_beta(ly, lx, q=1e-5):
    """칼만 필터로 시간에 따라 변하는 (절편, 헤지비율). 상태는 랜덤워크로 가정. → (beta Series, spread Series)"""

    a0, b0, resid = ols(ly, lx)
    r = max(float(np.var(resid.values)), 1e-8)
    th = np.array([a0, b0])
    P = np.eye(2) * 1e-3
    betas, spreads = [], []

    for x, y in zip(lx.values, ly.values):
        P = P + np.eye(2) * q
        h = np.array([1.0, x])
        e = y - h @ th
        S = float(h @ P @ h + r)
        K = (P @ h) / S
        spreads.append(e)
        th = th + K * e
        P = P - np.outer(K, h) @ P
        betas.append(th[1])

    return pd.Series(betas, index=ly.index), pd.Series(spreads, index=ly.index)


def zscore(spread, window=30):
    mean = spread.rolling(window).mean()
    sd = spread.rolling(window).std(ddof=1)

    return ((spread - mean) / sd.replace(0, np.nan)).replace([np.inf, -np.inf], np.nan)


def positions(z, z_in=2.0, z_out=0.5, z_stop=4.0):
    """z-score 규칙: z>z_in 이면 스프레드 매도(-1), z<-z_in 이면 매수(+1), 0 근처에서 청산, |z|>z_stop 이면 손절."""

    pos, state, cool = [], 0, False

    for v in z.values:
        if v is None or (isinstance(v, float) and math.isnan(v)):
            pos.append(state)
            continue

        if state != 0 and abs(v) >= z_stop:
            state, cool = 0, True
        elif state == 0 and not cool and v > z_in:
            state = -1
        elif state == 0 and not cool and v < -z_in:
            state = 1
        elif (state == 1 and v >= -z_out) or (state == -1 and v <= z_out):
            state = 0

        if abs(v) < z_in:
            cool = False

        pos.append(state)

    return pd.Series(pos, index=z.index, dtype=float)


def analyze(a, b, train_frac=0.6, window=30, z_in=2.0, z_out=0.5, z_stop=4.0, cost_pct=0.1):
    """한 쌍 전체 분석. a=종목 y, b=종목 x. 없는 값은 None.

    {n, beta, adf, coint('1%'|'5%'|'10%'|None), half_life, corr, kalman_beta(last), spread, z, bt{...}}"""

    logs = aligned_logs(a, b)

    if logs is None:
        return None

    ly, lx = logs
    cut = int(len(ly) * train_frac)

    if cut < 40 or len(ly) - cut < 20:
        return None

    alpha, beta, _ = ols(ly.iloc[:cut], lx.iloc[:cut])
    spread = ly - alpha - beta * lx
    adf_all = adf_stat(ols(ly, lx)[2].values)
    coint = None

    if adf_all is not None:
        for name in ("1%", "5%", "10%"):
            if adf_all <= EG_CRIT[name]:
                coint = name
                break

    k_beta, k_spread = kalman_beta(ly, lx)
    z = zscore(spread, window)
    pos = positions(z, z_in, z_out, z_stop)

    ret_spread = ly.diff() - beta * lx.diff()
    held = pos.shift(1).fillna(0.0)
    change = held.diff().abs().fillna(0.0)
    daily = held * ret_spread - change * (cost_pct / 100 / 2) * 2
    test = daily.iloc[cut:]
    equity = 100 * (1 + test).cumprod()
    trades = int((pos.iloc[cut:].diff().abs() > 0).sum() // 2)
    vol = test.std(ddof=1)

    return {
        "n": int(len(ly)), "train": int(cut), "alpha": _f(alpha), "beta": _f(beta), "adf": _f(adf_all), "coint": coint,
        "half_life": half_life(spread.iloc[:cut].values), "corr": _f(np.corrcoef(ly.diff().dropna(), lx.diff().dropna())[0, 1]),
        "kalman_beta": _f(k_beta.iloc[-1]), "kalman_series": k_beta, "kalman_spread": k_spread,
        "spread": spread, "z": z, "pos": pos,
        "bt": {
            "equity": equity, "total": _f(equity.iloc[-1] - 100) if len(equity) else None, "trades": trades,
            "sharpe": _f(test.mean() / vol * math.sqrt(TD)) if vol and not math.isnan(vol) else None,
            "mdd": _f(((equity / equity.cummax() - 1) * 100).min()) if len(equity) else None,
            "exposure": _f((held.iloc[cut:] != 0).mean() * 100),
        },
        "z_now": _f(z.iloc[-1]), "pos_now": int(pos.iloc[-1]),
    }


def scan(series_map):
    """종목들 모든 쌍의 공적분 검정 → [{쌍, ADF, 판정, 헤지비율, 반감기, 상관}] ADF 낮은 순."""

    rows = []

    for (na, sa), (nb, sb) in itertools.combinations(series_map.items(), 2):
        logs = aligned_logs(sa, sb)

        if logs is None:
            continue

        _, beta, resid = ols(*logs)
        adf = adf_stat(resid.values)

        if adf is None:
            continue

        verdict = next((f"공적분 {k}" for k in ("1%", "5%", "10%") if adf <= EG_CRIT[k]), "없음")
        corr = float(np.corrcoef(logs[0].diff().dropna(), logs[1].diff().dropna())[0, 1])
        rows.append({"쌍": f"{na} / {nb}", "ADF": adf, "판정": verdict, "헤지비율": beta, "반감기(일)": half_life(resid.values), "상관": corr, "a": na, "b": nb})

    rows.sort(key=lambda r: r["ADF"])

    return rows
