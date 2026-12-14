"""홈 탭 도구: 용어 사전(검색 + 초성/알파벳 목차) · 계산기(복리 · 평단 · 손익). 외부 조회 없이 입력값만으로 계산합니다."""

import streamlit as st

import arena_ui as ui

CSS = """
<style>
.tl-idx{color:#b8aaa0;font-size:13px;margin:2px 0 10px}
.tl-term{border:1px solid #2d1c12;border-radius:16px;background:#120d0a;padding:13px 15px;margin:7px 0}
.tl-term .h{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.tl-term b{color:#fff;font-size:15px}
.tl-term .en{color:#b8aaa0;font-size:12.5px}
.tl-term .cat{font-size:12px;color:#ffb27a;border:1px solid #4a2e1c;border-radius:999px;padding:1px 9px}
.tl-term p{margin:6px 0 0;color:#d2c6bd;font-size:13.5px;line-height:1.65}
.tl-res{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:10px 0 6px}
.tl-box{border:1px solid #2d1c12;border-radius:16px;background:#120d0a;padding:13px 14px}
.tl-box span{display:block;color:#b8aaa0;font-size:12.5px}
.tl-box b{display:block;margin-top:4px;color:#fff;font-size:20px;font-variant-numeric:tabular-nums}
.tl-box b.up{color:#ff6b6b}.tl-box b.dn{color:#6ea8ff}
.tl-note{color:#b8aaa0;font-size:12.5px;line-height:1.6;margin:6px 0}
@media (max-width:720px){.tl-res{grid-template-columns:1fr 1fr}}
</style>
"""

# (용어, 영문, 분류, 설명)
TERMS = [
    ("가격제한폭", "Price limit", "주식", "하루에 오르내릴 수 있는 한도입니다. 국내 주식은 기준가 대비 ±30%입니다."),
    ("공매도", "Short selling", "주식", "주식을 빌려 먼저 판 뒤, 나중에 싸게 사서 갚아 차익을 노리는 거래입니다. 가격이 오르면 손실이 커집니다."),
    ("거래량", "Volume", "기초", "일정 기간 동안 사고팔린 수량입니다. 가격 움직임에 힘이 실렸는지 볼 때 함께 봅니다."),
    ("골든크로스", "Golden cross", "기술적 분석", "짧은 이동평균선이 긴 이동평균선을 아래에서 위로 뚫는 모양입니다. 상승 전환 신호로 보지만 항상 맞지는 않습니다."),
    ("데드크로스", "Death cross", "기술적 분석", "짧은 이동평균선이 긴 이동평균선을 위에서 아래로 뚫는 모양입니다. 하락 전환 신호로 봅니다."),
    ("레버리지", "Leverage", "파생", "빌린 돈이나 증거금으로 투자 규모를 키우는 것입니다. 수익도 손실도 같은 배수로 커집니다."),
    ("롱", "Long", "파생", "가격이 오를 것을 보고 사는 포지션입니다."),
    ("숏", "Short", "파생", "가격이 내릴 것을 보고 파는 포지션입니다."),
    ("거래소 상장", "Listing", "코인", "코인이 거래소에서 거래되기 시작하는 것입니다. 상장 직후 변동성이 크게 나타나는 경우가 많습니다."),
    ("김치 프리미엄", "Kimchi premium", "코인", "국내 거래소 코인 가격이 해외 거래소보다 비싼 정도를 비율로 나타낸 것입니다. (국내가 ÷ 해외가 − 1)"),
    ("물타기", "Averaging down", "매매", "가격이 내려간 종목을 더 사서 평균 매수 단가를 낮추는 방법입니다. 추세가 계속 나쁘면 손실이 함께 커집니다."),
    ("배당수익률", "Dividend yield", "주식", "1주당 연간 배당금을 현재 주가로 나눈 비율입니다. 주가가 내리면 수익률은 올라가 보입니다."),
    ("변동성", "Volatility", "기초", "가격이 오르내리는 폭의 크기입니다. 클수록 기대수익도 위험도 큽니다."),
    ("분산투자", "Diversification", "기초", "여러 자산에 나눠 담아 한 곳의 충격이 전체에 퍼지지 않게 하는 방법입니다."),
    ("불타기", "Pyramiding", "매매", "가격이 오르는 종목을 추가로 사서 수익 포지션을 키우는 방법입니다."),
    ("손절", "Stop loss", "매매", "손실이 더 커지기 전에 미리 정한 가격에서 파는 것입니다."),
    ("익절", "Take profit", "매매", "수익이 난 상태에서 팔아 이익을 확정하는 것입니다."),
    ("시가총액", "Market cap", "기초", "주가(코인은 가격)에 발행 수량을 곱한 값입니다. 회사나 코인의 전체 몸집을 나타냅니다."),
    ("스프레드", "Spread", "매매", "살 때 가격(매도호가)과 팔 때 가격(매수호가)의 차이입니다. 거래가 적은 종목일수록 큽니다."),
    ("슬리피지", "Slippage", "매매", "주문한 가격과 실제 체결된 가격의 차이입니다. 호가가 얇을 때 크게 벌어집니다."),
    ("시장가 주문", "Market order", "매매", "가격을 정하지 않고 지금 나와 있는 가격으로 바로 체결하는 주문입니다."),
    ("지정가 주문", "Limit order", "매매", "원하는 가격을 정해 두고 그 가격이 되면 체결되는 주문입니다."),
    ("양봉", "Bullish candle", "기술적 분석", "시가보다 종가가 높은 봉입니다. 한국에서는 빨간색으로 표시합니다."),
    ("음봉", "Bearish candle", "기술적 분석", "시가보다 종가가 낮은 봉입니다. 한국에서는 파란색으로 표시합니다."),
    ("이동평균선", "Moving average", "기술적 분석", "일정 기간 종가의 평균을 이어 만든 선입니다. 5일, 20일, 60일, 120일선을 많이 씁니다."),
    ("RSI", "Relative Strength Index", "기술적 분석", "최근 상승폭과 하락폭을 비교해 0~100으로 나타낸 지표입니다. 흔히 70 이상은 과열, 30 이하는 침체로 봅니다."),
    ("MACD", "MACD", "기술적 분석", "단기와 장기 이동평균의 차이로 추세 방향과 강도를 보는 지표입니다."),
    ("볼린저 밴드", "Bollinger Bands", "기술적 분석", "이동평균선 위아래에 표준편차만큼 띠를 그린 지표입니다. 띠가 좁아지면 변동성이 줄었다는 뜻입니다."),
    ("PER", "Price Earnings Ratio", "주식", "주가를 주당순이익으로 나눈 값입니다. 이익 대비 주가가 얼마나 높은지 봅니다."),
    ("PBR", "Price Book-value Ratio", "주식", "주가를 주당순자산으로 나눈 값입니다. 1 미만이면 장부상 순자산보다 싸게 거래된다는 뜻입니다."),
    ("ROE", "Return on Equity", "주식", "자기자본으로 얼마나 이익을 냈는지 보는 비율입니다. (순이익 ÷ 자기자본)"),
    ("EPS", "Earnings Per Share", "주식", "주당순이익입니다. 순이익을 발행 주식 수로 나눈 값입니다."),
    ("ETF", "Exchange Traded Fund", "상품", "지수나 자산 묶음을 따라가도록 만들어 주식처럼 거래하는 펀드입니다."),
    ("펀딩비", "Funding rate", "파생", "무기한 선물에서 롱과 숏 포지션 사이에 주기적으로 주고받는 비용입니다. 선물 가격을 현물에 가깝게 맞추는 장치입니다."),
    ("미결제약정", "Open interest", "파생", "아직 청산되지 않고 남아 있는 선물·옵션 계약의 총량입니다."),
    ("청산", "Liquidation", "파생", "증거금이 모자라 거래소가 포지션을 강제로 정리하는 것입니다."),
    ("증거금", "Margin", "파생", "레버리지 거래를 위해 담보로 맡겨 두는 돈입니다."),
    ("유동성", "Liquidity", "기초", "원하는 가격에 쉽게 사고팔 수 있는 정도입니다. 거래가 활발할수록 유동성이 높습니다."),
    ("호가", "Order book", "매매", "사려는 가격과 팔려는 가격이 수량과 함께 쌓여 있는 목록입니다."),
    ("거래대금", "Trading value", "기초", "일정 기간 거래된 금액의 합입니다. 거래량에 체결 가격을 곱해 더한 값입니다."),
    ("복리", "Compound interest", "기초", "이자에도 이자가 붙는 방식입니다. 기간이 길수록 단리와 차이가 커집니다."),
    ("환율", "Exchange rate", "거시", "한 나라 돈을 다른 나라 돈으로 바꿀 때의 비율입니다."),
    ("기준금리", "Base rate", "거시", "중앙은행이 정하는 정책 금리입니다. 시중 금리와 자산 가격에 영향을 줍니다."),
    ("CPI", "Consumer Price Index", "거시", "소비자물가지수입니다. 물가가 얼마나 올랐는지 보여 주는 대표 지표입니다."),
    ("FOMC", "Federal Open Market Committee", "거시", "미국 연방준비제도의 통화정책 결정 회의입니다. 금리 결정이 전 세계 시장에 영향을 줍니다."),
    ("선물", "Futures", "파생", "정해진 날짜에 정해진 가격으로 사고팔기로 미리 약속하는 계약입니다."),
    ("옵션", "Option", "파생", "정해진 가격에 사거나 팔 수 있는 권리를 거래하는 계약입니다."),
    ("스테이블코인", "Stablecoin", "코인", "달러 같은 자산에 가치를 맞추도록 설계한 코인입니다. USDT, USDC가 대표적입니다."),
    ("도미넌스", "Dominance", "코인", "전체 코인 시가총액에서 특정 코인(주로 비트코인)이 차지하는 비중입니다."),
    ("반감기", "Halving", "코인", "비트코인 채굴 보상이 절반으로 줄어드는 사건입니다. 약 4년마다 돌아옵니다."),
    ("에어드랍", "Airdrop", "코인", "프로젝트가 보유자나 참여자에게 코인을 무상으로 나눠 주는 것입니다."),
    ("디파이", "DeFi", "코인", "은행 같은 중개자 없이 스마트 컨트랙트로 대출·교환 등을 하는 금융 서비스입니다."),
    ("수수료", "Fee", "매매", "거래할 때 거래소나 증권사에 내는 비용입니다. 사고팔 때 각각 붙습니다."),
]

INITIALS = "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ"
_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_CHO_MAP = {"ㄲ": "ㄱ", "ㄸ": "ㄷ", "ㅃ": "ㅂ", "ㅆ": "ㅅ", "ㅉ": "ㅈ"}


def group_of(term):
    """첫 글자의 초성(ㄱ~ㅎ) 또는 알파벳(A~Z). 그 밖은 '기타'."""
    ch = term[:1]

    if "가" <= ch <= "힣":
        cho = _CHO[(ord(ch) - 0xAC00) // 588]
        return _CHO_MAP.get(cho, cho)

    return ch.upper() if ch.isalpha() else "기타"


def search_terms(terms, query="", group="전체"):
    q = (query or "").strip().lower()
    out = []

    for t in sorted(terms, key=lambda x: x[0].lower()):
        if group != "전체" and group_of(t[0]) != group:
            continue

        if q and not any(q in s.lower() for s in t):
            continue

        out.append(t)

    return out


def _groups(terms):
    have = {group_of(t[0]) for t in terms}
    ko = [g for g in INITIALS if g in have]
    en = sorted(g for g in have if g.isascii() and g.isalpha())
    return ["전체"] + ko + en


def glossary_html(rows):
    if not rows:
        return '<div class="ar-empty">찾는 용어가 없습니다. 다른 단어로 검색해 보세요.</div>'

    return "".join(
        f'<div class="tl-term"><div class="h"><b>{ui.esc(t)}</b><span class="en">{ui.esc(en)}</span><span class="cat">{ui.esc(c)}</span></div><p>{ui.esc(d)}</p></div>'
        for t, en, c, d in rows
    )


# ── 계산 (화면과 분리해 단독으로 검증 가능) ──

def compound(principal, monthly, annual_pct, years):
    """월복리, 월 적립은 매월 말 납입. 반환: (최종금액, 원금합계, 수익)."""
    n = int(round(years * 12))
    r = (1 + annual_pct / 100.0) ** (1 / 12.0) - 1
    bal = float(principal)

    for _ in range(n):
        bal = bal * (1 + r) + monthly

    paid = principal + monthly * n
    return bal, paid, bal - paid


def average_price(qty, avg, add_qty, add_price):
    """추가 매수 후 (총 수량, 새 평단)."""
    total = qty + add_qty

    if total <= 0:
        return 0.0, 0.0

    return total, (qty * avg + add_qty * add_price) / total


def pnl(entry, exit_, qty, fee_pct, short=False):
    """수수료는 매수·매도 양쪽 금액에 각각 부과. 반환: (손익, 투입금 대비 수익률%)."""
    gross = (entry - exit_ if short else exit_ - entry) * qty
    fee = (entry + exit_) * qty * fee_pct / 100.0
    cost = entry * qty
    net = gross - fee
    return net, (net / cost * 100.0 if cost else 0.0)


def target_price(entry, target_pct, short=False):
    return entry * (1 - target_pct / 100.0) if short else entry * (1 + target_pct / 100.0)


def _won(x):
    return f"{x:,.0f}"


def _box(label, value, cls=""):
    return f'<div class="tl-box"><span>{ui.esc(label)}</span><b class="{cls}">{ui.esc(value)}</b></div>'


def _res(*boxes):
    st.markdown(f'<div class="tl-res">{"".join(boxes)}</div>', unsafe_allow_html=True)


def _updn(x):
    return "up" if x > 0 else "dn" if x < 0 else ""


def render_glossary():
    st.markdown(CSS, unsafe_allow_html=True)
    q = st.text_input("용어 검색", key="tl_q", placeholder="예: 공매도, RSI, leverage")
    group = st.radio("목차", _groups(TERMS), horizontal=True, key="tl_group", label_visibility="collapsed")
    rows = search_terms(TERMS, q, group)
    st.markdown(f'<div class="tl-idx">{len(rows)}개 용어 · 투자 판단이 아니라 뜻풀이입니다</div>' + glossary_html(rows), unsafe_allow_html=True)


def render_calc():
    st.markdown(CSS, unsafe_allow_html=True)
    kind = st.radio("계산기 종류", ["복리·적립", "평단·물타기", "손익·목표가"], horizontal=True, key="tl_calc", label_visibility="collapsed")

    if kind == "복리·적립":
        c1, c2 = st.columns(2)
        principal = c1.number_input("시작 금액 (원)", min_value=0, value=10_000_000, step=1_000_000, key="cp_p")
        monthly = c2.number_input("매달 적립 (원)", min_value=0, value=500_000, step=100_000, key="cp_m")
        rate = c1.number_input("연 수익률 (%)", min_value=-50.0, max_value=200.0, value=7.0, step=0.5, key="cp_r")
        years = c2.number_input("기간 (년)", min_value=1, max_value=50, value=10, step=1, key="cp_y")
        final, paid, gain = compound(principal, monthly, rate, years)
        _res(_box("최종 금액", _won(final) + "원"), _box("낸 원금 합계", _won(paid) + "원"), _box("수익", f"{gain:+,.0f}원", _updn(gain)))
        st.markdown('<div class="tl-note">월복리 · 적립은 매달 말 납입 · 세금과 수수료 제외 · 수익률이 매년 일정하다고 가정한 계산이며 실제 결과와 다릅니다.</div>', unsafe_allow_html=True)
        return

    if kind == "평단·물타기":
        c1, c2 = st.columns(2)
        qty = c1.number_input("보유 수량", min_value=0.0, value=10.0, step=1.0, format="%.4f", key="av_q")
        avg = c2.number_input("현재 평단 (원)", min_value=0.0, value=100_000.0, step=1000.0, key="av_a")
        aq = c1.number_input("추가 매수 수량", min_value=0.0, value=10.0, step=1.0, format="%.4f", key="av_aq")
        ap = c2.number_input("추가 매수 가격 (원)", min_value=0.0, value=80_000.0, step=1000.0, key="av_ap")
        total, new_avg = average_price(qty, avg, aq, ap)

        if total <= 0:
            st.markdown('<div class="ar-empty">수량을 입력해 주세요.</div>', unsafe_allow_html=True)
            return

        cost = qty * avg + aq * ap
        gap = (new_avg / avg - 1) * 100 if avg else 0.0
        _res(_box("새 평단", _won(new_avg) + "원"), _box("총 수량", f"{total:,.4f}".rstrip("0").rstrip(".")), _box("평단 변화", f"{gap:+.1f}%", _updn(-gap)))
        st.markdown(f'<div class="tl-note">총 투입 {_won(cost)}원 · 추가 매수 가격으로 다시 오르면 본전은 새 평단 {_won(new_avg)}원입니다.</div>', unsafe_allow_html=True)
        return

    c1, c2 = st.columns(2)
    side = c1.radio("방향", ["롱(매수)", "숏(매도)"], horizontal=True, key="pl_side")
    short = side.startswith("숏")
    fee = c2.number_input("수수료 (%, 한쪽 기준)", min_value=0.0, max_value=5.0, value=0.05, step=0.01, format="%.3f", key="pl_fee")
    entry = c1.number_input("진입 가격", min_value=0.0, value=100_000.0, step=1000.0, key="pl_e")
    exit_ = c2.number_input("청산 가격", min_value=0.0, value=110_000.0, step=1000.0, key="pl_x")
    qty = c1.number_input("수량", min_value=0.0, value=1.0, step=0.1, format="%.4f", key="pl_q")
    target = c2.number_input("목표 수익률 (%)", min_value=0.0, max_value=1000.0, value=10.0, step=1.0, key="pl_t")
    net, ret = pnl(entry, exit_, qty, fee, short)
    _res(_box("손익", f"{net:+,.0f}원", _updn(net)), _box("수익률", f"{ret:+.2f}%", _updn(ret)), _box(f"{target:g}% 목표가", _won(target_price(entry, target, short))))
    st.markdown('<div class="tl-note">수수료는 진입·청산 금액에 각각 부과해 계산합니다. 목표가는 수수료 전 기준이며, 레버리지는 반영하지 않았습니다.</div>', unsafe_allow_html=True)
