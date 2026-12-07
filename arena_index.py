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
    ("IX:BTC-USD", "비트코인", "코인 · 24시간", "₿"),
    ("IX:ETH-USD", "이더리움", "코인 · 24시간", "Ξ"),
    ("IX:SOL-USD", "솔라나", "코인 · 24시간", "◎"),
    ("IX:XRP-USD", "리플", "코인 · 24시간", "✕"),
]
NAMES = {code: name for code, name, _, _ in ITEMS}


def is_index(code):
    return str(code or "").startswith(PREFIX) and str(code) in NAMES


def symbol_of(code):
    return str(code)[len(PREFIX):]
