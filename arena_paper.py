"""홈 → 오늘의 지면. 신문 1면처럼 '숫자로 본 아침' + 대결 소식 + 순위 + 오늘의 한 줄을 한 화면에 모읍니다.
시세는 야후 파이낸스 공개 시세를 5분 캐시로 읽고, 못 읽으면 그 칸만 숨깁니다."""

import datetime
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

import requests
import streamlit as st

import arena_logic as logic
import arena_ui as ui

KST = ZoneInfo("Asia/Seoul")
WEEK = "월화수목금토일"

# (표시 이름, 야후 심볼, 소수 자리, 접두, 접미)
TICKERS = [
    ("S&P 500", "^GSPC", 1, "", ""),
    ("나스닥", "^IXIC", 0, "", ""),
    ("코스피", "^KS11", 1, "", ""),
    ("코스닥", "^KQ11", 1, "", ""),
    ("닛케이", "^N225", 0, "", ""),
    ("VIX", "^VIX", 2, "", ""),
    ("금", "GC=F", 1, "$", ""),
    ("원/달러", "KRW=X", 2, "", "원"),
    ("비트코인", "BTC-USD", 0, "$", ""),
    ("이더리움", "ETH-USD", 0, "$", ""),
]

LINES = [
    "손실은 짧게, 이익은 길게. 말은 쉽고 실행이 어렵다.",
    "오늘 틀려도 기록이 남으면 내일의 기준이 된다.",
    "확신이 클수록 비중이 아니라 근거를 다시 본다.",
    "시장은 예측하는 곳이 아니라 대응하는 곳이다.",
    "수익률보다 먼저 지킬 것은 다음 기회에 낼 수 있는 돈이다.",
    "남들이 같은 말을 할 때는 가격에 이미 들어 있을 수 있다.",
    "급할수록 주문 전에 손절 가격부터 적는다.",
]

CSS = """
<style>
.pp{border:1px solid #3a2616;border-radius:22px;background:#120d0a;padding:18px 18px 14px;margin:6px 0 12px}
.pp-mast{text-align:center;border-bottom:2px solid #ff8a3d;padding-bottom:10px;margin-bottom:10px}
.pp-mast .no{display:flex;justify-content:space-between;color:#b8aaa0;font-size:12.5px}
.pp-mast h2{margin:4px 0 0;color:#fff;font-size:34px;letter-spacing:-.02em;font-weight:800}
.pp-mast h2 i{color:#ff8a3d;font-style:normal}
.pp-date{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;color:#d2c6bd;font-size:13px;margin-bottom:12px}
.pp-grid{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:16px}
.pp-kick{color:#ff8a3d;font-size:12.5px;font-weight:700}
.pp-h{margin:6px 0 8px;color:#fff;font-size:26px;line-height:1.25;font-weight:800}
.pp-p{color:#d2c6bd;font-size:14px;line-height:1.7;margin:0 0 10px}
.pp-side{border-left:1px solid #2d1c12;padding-left:16px}
.pp-side h4{margin:0 0 6px;color:#fff;font-size:14px}
.pp-row{display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-bottom:1px solid #1f140d;font-size:13.5px;color:#d2c6bd}
.pp-row b{color:#fff;font-variant-numeric:tabular-nums}
.pp-row em{font-style:normal;font-variant-numeric:tabular-nums;min-width:62px;text-align:right}
.pp-up{color:#ff6b6b}.pp-dn{color:#6ea8ff}.pp-fl{color:#b8aaa0}
.pp-sec{margin:14px 0 6px;color:#fff;font-size:15px;font-weight:800;border-top:1px solid #2d1c12;padding-top:12px}
.pp-quote{margin-top:14px;padding:12px 14px;border-radius:14px;background:#0f0b09;border:1px solid #2d1c12;color:#e8ddd4;font-size:14px}
.pp-note{color:#b8aaa0;font-size:12.5px;margin-top:8px}
@media (max-width:720px){.pp-grid{grid-template-columns:1fr}.pp-side{border-left:0;padding-left:0}.pp-h{font-size:22px}.pp-mast h2{font-size:28px}}
</style>
"""


def _one(item):
    name, sym, dec, pre, suf = item

    try:
        r = requests.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(sym, safe='')}",
            params={"range": "5d", "interval": "1d"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=6,
        )
        meta = r.json()["chart"]["result"][0]["meta"]
        price = float(meta["regularMarketPrice"])
        prev = float(meta.get("chartPreviousClose") or meta.get("previousClose"))
        return {"name": name, "price": price, "chg": (price / prev - 1) * 100 if prev else 0.0, "dec": dec, "pre": pre, "suf": suf}
    except Exception:
        return None


@st.cache_data(ttl=300, show_spinner=False)
def fetch_quotes():
    with ThreadPoolExecutor(max_workers=6) as ex:
        return [q for q in ex.map(_one, TICKERS) if q]


def _cls(x):
    return "pp-up" if x > 0.005 else "pp-dn" if x < -0.005 else "pp-fl"


def _sign(x):
    return f"{x:+.2f}%".replace("-", "−")


def headline(quotes):
    """가장 크게 움직인 지표 하나를 1면 제목으로. 해석은 붙이지 않고 숫자만 말한다."""
    if not quotes:
        return None

    q = max(quotes, key=lambda x: abs(x["chg"]))
    way = "올랐습니다" if q["chg"] > 0 else "내렸습니다" if q["chg"] < 0 else "보합입니다"
    return f'{q["name"]}, 전일 대비 {_sign(q["chg"])} {way}' if q["chg"] else f'{q["name"]} 보합'


def quote_of(day):
    return LINES[day.toordinal() % len(LINES)]


def _ticker_html(quotes):
    rows = "".join(
        f'<div class="pp-row"><span>{ui.esc(q["name"])}</span><b>{q["pre"]}{q["price"]:,.{q["dec"]}f}{q["suf"]}</b><em class="{_cls(q["chg"])}">{_sign(q["chg"])}</em></div>'
        for q in quotes
    )
    return f'<h4>숫자로 본 아침</h4>{rows}<div class="pp-note">야후 파이낸스 · 5분마다 갱신 · 장이 닫힌 곳은 마지막 종가 기준</div>'


def _arena_html(data, nick, now):
    today = now.date().isoformat()
    rounds = data.get("rounds") or {}
    picks = data.get("picks") or {}
    judged = sorted(d for d, r in rounds.items() if r.get("state") == "judged")
    last = judged[-1] if judged else None
    since = (now.date() - datetime.timedelta(days=7)).isoformat()

    try:
        ranked, _ = logic.ranking(logic.user_stats(data, since=since), logic.MIN_RANKED["week"])
    except Exception:
        ranked = []

    out = f'<div class="pp-sec">오늘의 대결</div><div class="pp-p">오늘 {len(picks.get(today) or {})}명이 참여했습니다.'

    if last:
        import arena_home

        rate = arena_home._hit_rate(data, last)
        out += f' 가장 최근 판정({last})은 {len(picks.get(last) or {})}명 참여' + (f', 적중률 {rate:.1f}%였습니다.' if rate is not None else "였습니다.")

    out += "</div>"

    if ranked:
        out += '<div class="pp-sec">이번 주 TOP 5</div>' + "".join(
            f'<div class="pp-row"><span>{i}위 {ui.esc(r["nick"])}</span><b>{r["hits"]}/{r["total"]}</b><em>{r["rate"] * 100:.0f}%</em></div>'
            for i, r in enumerate(ranked[:5], 1)
        )

    return out


def page_html(quotes, data, nick, now):
    head = headline(quotes)
    left = (
        f'<div class="pp-kick">1면 · 시장</div><div class="pp-h">{ui.esc(head)}</div>'
        '<div class="pp-p">오른쪽 표에서 지수·환율·코인을 한눈에 확인하세요. 제목은 오늘 가장 크게 움직인 지표를 자동으로 고른 것입니다.</div>'
        if head
        else '<div class="pp-kick">1면 · 시장</div><div class="pp-h">시세를 불러오지 못했습니다</div><div class="pp-p">잠시 뒤 다시 열어 주세요. 대결 소식은 아래에서 볼 수 있습니다.</div>'
    )
    side = _ticker_html(quotes) if quotes else ""
    return (
        '<div class="pp"><div class="pp-mast"><div class="no"><span>MTNW</span><span>시황</span></div><h2>시황 지면<i>.</i></h2></div>'
        f'<div class="pp-date"><span>{now.year}년 {now.month}월 {now.day}일 {WEEK[now.weekday()]}요일</span><span>{now.strftime("%H:%M")} 기준</span></div>'
        f'<div class="pp-grid"><div>{left}{_arena_html(data, nick, now)}</div><div class="pp-side">{side}</div></div>'
        f'<div class="pp-quote">오늘의 한 줄 · {ui.esc(quote_of(now.date()))}</div></div>'
    )


def render(data, nick):
    st.markdown(CSS, unsafe_allow_html=True)
    now = datetime.datetime.now(KST)
    st.markdown(ui.frag(page_html(fetch_quotes(), data, nick, now)), unsafe_allow_html=True)
