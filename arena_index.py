"""지수·코인 선물 거래 대상 목록 (야후 파이낸스 시세). 코드는 'IX:' + 야후 심볼."""

PREFIX = "IX:"

# (코드, 이름, 분류, 아이콘)
ITEMS = [
    ("IX:^KS200", "코스피200", "한국 지수", "🇰🇷"),
    ("IX:^KQ11", "코스닥", "한국 지수", "🇰🇷"),
    ("IX:^GSPC", "S&P 500", "미국 지수", "🇺🇸"),
    ("IX:^NDX", "나스닥 100", "미국 지수", "🇺🇸"),
    ("IX:^DJI", "다우존스", "미국 지수", "🇺🇸"),
    ("IX:^N225", "니케이 225", "아시아 지수", "🇯🇵"),
    ("IX:^HSI", "항셍", "아시아 지수", "🇭🇰"),
    ("IX:KRW-BTC", "비트코인", "코인 · 업비트 원화", "₿"),
    ("IX:KRW-ETH", "이더리움", "코인 · 업비트 원화", "Ξ"),
    ("IX:KRW-SOL", "솔라나", "코인 · 업비트 원화", "◎"),
    ("IX:KRW-XRP", "리플", "코인 · 업비트 원화", "✕"),
    ("IX:KRW-DOGE", "도지코인", "코인 · 업비트 원화", "Ð"),
    ("IX:KRW-ADA", "에이다", "코인 · 업비트 원화", "₳"),
    ("IX:KRW-AVAX", "아발란체", "코인 · 업비트 원화", "▲"),
    ("IX:KRW-LINK", "체인링크", "코인 · 업비트 원화", "⬡"),
    ("IX:KRW-SUI", "수이", "코인 · 업비트 원화", "💧"),
    ("IX:GC=F", "금 선물", "원자재 · 야후", "🥇"),
    ("IX:CL=F", "WTI 원유 선물", "원자재 · 야후", "🛢"),
]
NAMES = {code: name for code, name, _, _ in ITEMS}
# 예전에 야후 달러 시세로 연 코인 포지션이 남아 있어도 계속 조회·청산할 수 있게 이름만 유지
NAMES.update({"IX:BTC-USD": "비트코인(USD)", "IX:ETH-USD": "이더리움(USD)", "IX:SOL-USD": "솔라나(USD)", "IX:XRP-USD": "리플(USD)"})


def is_index(code):
    return str(code or "").startswith(PREFIX) and str(code) in NAMES


def symbol_of(code):
    return str(code)[len(PREFIX):]


def is_coin(code):
    """업비트 원화 시세로 조회하는 코인 (코드 'IX:KRW-BTC')."""

    return str(code or "").startswith(PREFIX + "KRW-") and str(code) in NAMES
