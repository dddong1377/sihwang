"""📚 나노 리서치형 검증 카드: 흔히 하는 말을 과거 데이터로 직접 계산해 확인해요.
데이터: 야후 일봉(BTC-USD, 나스닥100) · alternative.me 공포탐욕 이력. 숫자는 전부 이 파일이 그 자리에서 계산해요(고정된 값 없음).
각 카드: {title, claim, sample(표본·기간), rows:[(이름, 값문자열, 톤, 막대비율)], verdict, caveat}. 데이터를 못 받으면 빈 목록."""

import datetime

import pandas as pd
import requests

_HEAD = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"}
HALVINGS = ["2016-07-09", "2020-05-11", "2024-04-20"]
CAVEAT = "과거 데이터에서 보인 관계가 미래에도 반복된다는 뜻은 아니에요. 수수료·슬리피지는 반영하지 않았고, 표본이 적은 구간은 우연일 수 있어요."


def _get(url, params=None):
    r = requests.get(url, params=params, headers=_HEAD, timeout=12)
    r.raise_for_status()

    return r.json()


def daily(symbol):
    """야후 일봉 종가 Series (날짜 인덱스)."""

    try:
        d = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}", {"range": "max", "interval": "1d"})["chart"]["result"][0]
        s = pd.Series(d["indicators"]["quote"][0]["close"], index=pd.to_datetime(d["timestamp"], unit="s").normalize(), dtype="float64").dropna()

        return s[~s.index.duplicated(keep="last")]
    except Exception:
        return pd.Series(dtype="float64")


def fear_greed_history():
    try:
        rows = _get("https://api.alternative.me/fng/", {"limit": 0})["data"]

        return pd.Series({pd.to_datetime(int(r["timestamp"]), unit="s").normalize(): float(r["value"]) for r in rows}).sort_index()
    except Exception:
        return pd.Series(dtype="float64")


def _pct(x):
    return f"{x:+.1f}%"


def _tone(x):
    return "tm-up" if x > 0 else "tm-dn" if x < 0 else ""


def _span(s):
    return f"{s.index[0]:%Y-%m-%d} ~ {s.index[-1]:%Y-%m-%d}"


def _scale(vals):
    m = max([abs(v) for v in vals] + [1e-9])

    return [abs(v) / m for v in vals]


def card_fear_greed(btc, fg):
    """공포·탐욕 구간별 이후 30일 BTC 수익률."""

    if len(btc) < 400 or len(fg) < 200:
        return None

    fwd = (btc.shift(-30) / btc - 1) * 100
    df = pd.DataFrame({"fg": fg, "fwd": fwd}).dropna()
    bins = [(0, 24, "극단 공포 (0~24)"), (25, 44, "공포 (25~44)"), (45, 55, "중립 (45~55)"), (56, 75, "탐욕 (56~75)"), (76, 100, "극단 탐욕 (76~100)")]
    rows, vals = [], []

    for lo, hi, name in bins:
        part = df[(df.fg >= lo) & (df.fg <= hi)]

        if len(part) >= 10:
            m = part.fwd.mean()
            vals.append(m)
            rows.append([name, f"{_pct(m)} · 승률 {(part.fwd > 0).mean() * 100:.0f}% · {len(part)}일", _tone(m)])

    if not rows:
        return None

    for r, v in zip(rows, _scale(vals)):
        r.append(v)

    return {"title": "극단적 공포에서 샀다면", "claim": "공포·탐욕 지수 구간별로 산 뒤 30일 수익률", "sample": f"{_span(df)} · {len(df)}일", "rows": rows,
            "verdict": f"가장 높은 평균은 '{max(zip(vals, [r[0] for r in rows]))[1]}' 구간이에요.", "caveat": CAVEAT}


def card_ma200(btc):
    if len(btc) < 400:
        return None

    ma = btc.rolling(200).mean()
    fwd = (btc.shift(-30) / btc - 1) * 100
    df = pd.DataFrame({"above": btc > ma, "fwd": fwd, "ok": ma.notna()}).dropna()
    df = df[df.ok]
    rows, vals = [], []

    for flag, name in ((True, "200일선 위에서 산 경우"), (False, "200일선 아래에서 산 경우")):
        part = df[df.above == flag]

        if len(part) >= 30:
            m = part.fwd.mean()
            vals.append(m)
            rows.append([name, f"{_pct(m)} · 승률 {(part.fwd > 0).mean() * 100:.0f}% · {len(part)}일", _tone(m)])

    if len(rows) < 2:
        return None

    for r, v in zip(rows, _scale(vals)):
        r.append(v)

    now = "위" if btc.iloc[-1] > ma.iloc[-1] else "아래"

    return {"title": "비트코인 일봉 200일선, 정말 중요할까", "claim": "200일 이동평균 위·아래에서 산 뒤 30일 수익률", "sample": f"{_span(df)} · {len(df)}일", "rows": rows,
            "verdict": f"지금은 200일선 {now}에 있어요 (종가 {btc.iloc[-1]:,.0f}달러 / 200일선 {ma.iloc[-1]:,.0f}달러).", "caveat": CAVEAT}


def card_months(btc):
    m = btc.resample("ME").last().pct_change().dropna() * 100

    if len(m) < 36:
        return None

    by = m.groupby(m.index.month)
    rows, vals = [], []

    for mo in range(1, 13):
        g = by.get_group(mo)
        vals.append(g.mean())
        rows.append([f"{mo}월", f"평균 {_pct(g.mean())} · 중앙값 {_pct(g.median())} · 오른 해 {(g > 0).sum()}/{len(g)}", _tone(g.mean())])

    for r, v in zip(rows, _scale(vals)):
        r.append(v)

    sep = by.get_group(9)

    return {"title": "9월은 정말 비트코인 최악의 달일까", "claim": "월별 평균 수익률", "sample": f"{_span(btc)} · {len(m)}개월", "rows": rows,
            "verdict": f"9월 평균은 {_pct(sep.mean())}로, 12개월 중 낮은 순으로 {int((pd.Series(vals) < sep.mean()).sum()) + 1}위예요 (1위가 가장 낮음).", "caveat": CAVEAT}


def card_weekday(btc):
    r = btc.pct_change().dropna() * 100

    if len(r) < 500:
        return None

    g = r.groupby(r.index.dayofweek)
    names = ["월", "화", "수", "목", "금", "토", "일"]
    vals = [g.get_group(i).mean() for i in range(7)]
    rows = [[f"{names[i]}요일", f"평균 {vals[i]:+.2f}% · 오른 날 {(g.get_group(i) > 0).mean() * 100:.0f}%", _tone(vals[i])] for i in range(7)]

    for row, v in zip(rows, _scale(vals)):
        row.append(v)

    return {"title": "코인은 요일에 따라 다르게 움직일까", "claim": "요일별 평균 일간 수익률 (UTC 기준 일봉)", "sample": f"{_span(btc)} · {len(r)}일", "rows": rows,
            "verdict": f"평균이 가장 높은 요일은 {names[vals.index(max(vals))]}요일, 가장 낮은 요일은 {names[vals.index(min(vals))]}요일이에요.", "caveat": CAVEAT}


def card_halving(btc):
    rows, vals = [], []

    for h in HALVINGS:
        t = pd.Timestamp(h)

        if t < btc.index[0] or t > btc.index[-1]:
            continue

        base = btc[btc.index >= t].iloc[0]
        parts = []

        for d in (90, 180, 365):
            tt = t + pd.Timedelta(days=d)
            parts.append(f"{d}일 {_pct((btc[btc.index >= tt].iloc[0] / base - 1) * 100)}" if tt <= btc.index[-1] else f"{d}일 -")

        got = btc[btc.index >= t + pd.Timedelta(days=180)]
        v = (got.iloc[0] / base - 1) * 100 if len(got) else 0.0
        vals.append(v)
        rows.append([f"{h[:4]}년 반감기", " · ".join(parts), _tone(v)])

    if not rows:
        return None

    for r, v in zip(rows, _scale(vals)):
        r.append(v)

    return {"title": "반감기 뒤 비트코인은 어떻게 움직였나", "claim": "반감기 당일 종가 대비 90·180·365일 뒤 수익률", "sample": f"야후 일봉은 2014년부터라 {len(rows)}번의 반감기만 비교해요", "rows": rows,
            "verdict": "표본이 3번뿐이라 평균을 내는 것은 의미가 약해요. 사이클마다 상승 폭이 줄었는지 직접 비교해 보세요.", "caveat": CAVEAT}


def card_nasdaq(btc, ndx):
    if len(btc) < 300 or len(ndx) < 300:
        return None

    df = pd.DataFrame({"btc": btc, "ndx": ndx}).dropna().pct_change().dropna()

    if len(df) < 250:
        return None

    corr_all = df.btc.corr(df.ndx)
    corr_1y = df.tail(250).btc.corr(df.tail(250).ndx)
    corr_60 = df.tail(60).btc.corr(df.tail(60).ndx)
    beta = df.btc.cov(df.ndx) / df.ndx.var()
    rows = [
        ["전체 기간 상관계수", f"{corr_all:+.2f}", _tone(corr_all), abs(corr_all)],
        ["최근 1년 상관계수", f"{corr_1y:+.2f}", _tone(corr_1y), abs(corr_1y)],
        ["최근 60일 상관계수", f"{corr_60:+.2f}", _tone(corr_60), abs(corr_60)],
        ["나스닥 대비 베타", f"{beta:.2f}배", "", min(abs(beta) / 3, 1)],
    ]

    return {"title": "비트코인과 나스닥은 같이 움직일까", "claim": "일간 수익률의 상관계수와 베타 (거래일이 겹치는 날만)", "sample": f"{_span(df)} · {len(df)}일", "rows": rows,
            "verdict": "상관계수가 1에 가까울수록 같은 방향으로, 0에 가까우면 따로 움직였다는 뜻이에요.", "caveat": CAVEAT}


def card_drawdown(btc):
    peak = btc.cummax()
    dd = btc / peak - 1
    eps, start, low = [], None, None

    for t, v in dd.items():
        if v < 0 and start is None:
            start, low = t, (t, v)
        elif v < 0 and v < low[1]:
            low = (t, v)
        elif v == 0 and start is not None:
            eps.append((start, low[0], t, low[1]))
            start = None

    if start is not None:
        eps.append((start, low[0], None, low[1]))

    deep = sorted([e for e in eps if e[3] <= -0.3], key=lambda e: e[3])[:6]

    if not deep:
        return None

    rows = [[f"{s:%Y-%m} 고점 이후", f"최대 {l * 100:.0f}% · 저점까지 {(lo - s).days}일" + ("" if e is None else f" · 회복 {(e - s).days}일") + (" (진행 중)" if e is None else ""), "tm-dn", abs(l)] for s, lo, e, l in deep]

    return {"title": "비트코인 하락장은 얼마나 깊고 길었나", "claim": "직전 고점 대비 30% 이상 빠졌던 구간", "sample": f"{_span(btc)}", "rows": rows,
            "verdict": f"가장 깊었던 하락은 {min(e[3] for e in deep) * 100:.0f}%였어요.", "caveat": CAVEAT}


def build():
    """모든 카드를 계산해요. 데이터 못 받으면 []"""

    btc, ndx, fg = daily("BTC-USD"), daily("^NDX"), fear_greed_history()

    if len(btc) < 400:
        return []

    cards = [card_fear_greed(btc, fg), card_ma200(btc), card_months(btc), card_weekday(btc), card_halving(btc), card_nasdaq(btc, ndx), card_drawdown(btc)]

    return [c for c in cards if c]
