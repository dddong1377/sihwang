"""프로필 스킨 · 칭호 · 업적 목록과 그리는 방법.

- 스킨은 프로필 사진(이모티콘 동그라미)의 배경·테두리·빛을 바꿉니다. 티어 날개는 그대로 그 바깥에 붙습니다.
- 칭호는 닉네임 옆에 붙는 작은 배지입니다.
- 얻는 방법: ① 업적(조건을 한 번이라도 채우면 영구 해방)  ② 상점 구매(잔고에서 차감)
- 저장 모양 data["shop"][닉네임키] = {"bought":[id...], "earned":[id...], "log":[{id,cost,at,month}],
                                      "skin": 장착한 스킨 id, "title": 장착한 칭호 id, "max_lp": 지금까지 최고 LP}
"""

import html

import arena_wallet as wallet

# ---------------------------------------------------------------
# 업적 : id → (이름, 설명, 지표, 목표)
#   지표: peak(계좌 최고 평가액) · hit(최고 연속 적중) · miss(최고 연속 실패) · lp(이번 달 포함 최고 LP) · perfect(만점의 날 수)
# ---------------------------------------------------------------
ACHIEVEMENTS = {
    "bal_1100": ("작은 수익", "계좌가 1,100만원에 도달", "peak", 11_000_000),
    "bal_1200": ("꾸준한 복리", "계좌가 1,200만원에 도달", "peak", 12_000_000),
    "bal_1500": ("고수의 길", "계좌가 1,500만원에 도달", "peak", 15_000_000),
    "bal_2000": ("두 배의 꿈", "계좌가 2,000만원에 도달", "peak", 20_000_000),
    "lp_100": ("골드 입성", "티어 점수(LP) 100 도달", "lp", 100),
    "lp_250": ("에메랄드 입성", "티어 점수(LP) 250 도달", "lp", 250),
    "lp_450": ("마스터 입성", "티어 점수(LP) 450 도달", "lp", 450),
    "hit_5": ("불붙은 손", "5연속 적중", "hit", 5),
    "hit_8": ("번개 손가락", "8연속 적중", "hit", 8),
    "hit_12": ("신의 눈", "12연속 적중", "hit", 12),
    "miss_5": ("눈물의 서리", "5연속 실패", "miss", 5),
    "miss_8": ("오뚜기 정신", "8연속 실패 (그래도 계속 도전!)", "miss", 8),
    "perfect_3": ("만점러", "하루 전부 적중 3번", "perfect", 3),
}

# ---------------------------------------------------------------
# 스킨 : id → 이름, 등급, 배경(CSS), 테두리·빛(CSS box-shadow), 가격(0 이면 구매 불가), 업적(없으면 None)
# ---------------------------------------------------------------
SKINS = {
    "basic": {"name": "기본", "rarity": "기본", "bg": None, "ring": None, "price": 0, "ach": None},
    "mint": {"name": "민트 소다", "rarity": "일반", "bg": "linear-gradient(135deg,#7ee8c7,#2bb3a0)", "ring": "0 0 0 2px #c8fff0", "price": 300_000, "ach": None},
    "sunset": {"name": "선셋", "rarity": "일반", "bg": "linear-gradient(135deg,#ffb36b,#ff5e7e)", "ring": "0 0 0 2px #ffe0c2", "price": 300_000, "ach": None},
    "sakura": {"name": "체리 블로섬", "rarity": "고급", "bg": "linear-gradient(135deg,#ffd1e8,#f58ac0)", "ring": "0 0 0 2px #fff,0 0 12px rgba(245,138,192,.7)", "price": 800_000, "ach": None},
    "aurora": {"name": "오로라", "rarity": "고급", "bg": "linear-gradient(135deg,#5ef0c2,#4a7bff 55%,#b25cff)", "ring": "0 0 0 2px #d9e6ff,0 0 14px rgba(120,140,255,.75)", "price": 800_000, "ach": None},
    "lava": {"name": "다크 라바", "rarity": "희귀", "bg": "radial-gradient(circle at 30% 30%,#ff8a3d,#b01e14 60%,#2a0a08)", "ring": "0 0 0 2px #ffb277,0 0 16px rgba(255,90,30,.8)", "price": 1_500_000, "ach": None},
    "neon": {"name": "네온 시티", "rarity": "희귀", "bg": "linear-gradient(135deg,#1b1038,#3a0f7a)", "ring": "0 0 0 2px #35f3ff,0 0 16px rgba(53,243,255,.85)", "price": 1_500_000, "ach": None},
    "gold": {"name": "골드 러시", "rarity": "전설", "bg": "linear-gradient(135deg,#ffe58a,#d9a417 55%,#8a5a00)", "ring": "0 0 0 3px #fff3b8,0 0 20px rgba(255,200,40,.9)", "price": 3_000_000, "ach": None},
    # 업적으로만 얻는 스킨
    "money": {"name": "머니 그린", "rarity": "업적", "bg": "linear-gradient(135deg,#9af0a8,#1f9d4d)", "ring": "0 0 0 2px #e6ffe9,0 0 12px rgba(60,200,100,.7)", "price": 0, "ach": "bal_1100"},
    "platinum": {"name": "플래티넘 스타", "rarity": "업적", "bg": "linear-gradient(135deg,#f2f6ff,#9fb2d4 60%,#5d7099)", "ring": "0 0 0 2px #fff,0 0 14px rgba(190,210,255,.85)", "price": 0, "ach": "bal_1200"},
    "diamond": {"name": "다이아몬드", "rarity": "업적", "bg": "linear-gradient(135deg,#d6fbff,#59d2ff 55%,#2b6ee8)", "ring": "0 0 0 3px #ecfdff,0 0 20px rgba(90,210,255,.95)", "price": 0, "ach": "bal_1500"},
    "emperor": {"name": "황제의 금고", "rarity": "업적", "bg": "linear-gradient(135deg,#ffefad,#ffc400 40%,#7a1fff)", "ring": "0 0 0 3px #fff6c9,0 0 24px rgba(255,196,0,.95)", "price": 0, "ach": "bal_2000"},
    "flame": {"name": "불꽃 연승", "rarity": "업적", "bg": "radial-gradient(circle at 50% 80%,#ffd23d,#ff6a1a 55%,#9c1a00)", "ring": "0 0 0 2px #ffd9a0,0 0 16px rgba(255,110,20,.9)", "price": 0, "ach": "hit_5"},
    "thunder": {"name": "번개", "rarity": "업적", "bg": "linear-gradient(135deg,#2b2f6b,#6a5cff 55%,#ffe94d)", "ring": "0 0 0 2px #fff7a8,0 0 18px rgba(255,233,77,.9)", "price": 0, "ach": "hit_8"},
    "frost": {"name": "눈물의 서리", "rarity": "업적", "bg": "linear-gradient(135deg,#e4f3ff,#8fb8e6 60%,#4b6fa0)", "ring": "0 0 0 2px #fff,0 0 12px rgba(150,190,240,.8)", "price": 0, "ach": "miss_5"},
    "glass": {"name": "깨지지 않는 유리", "rarity": "업적", "bg": "linear-gradient(135deg,rgba(255,255,255,.75),rgba(180,210,255,.35))", "ring": "0 0 0 2px #ffffff,0 0 16px rgba(200,225,255,.9)", "price": 0, "ach": "miss_8"},
    "lp_gold": {"name": "골드 티어", "rarity": "업적", "bg": "linear-gradient(135deg,#ffe9a0,#e0a400)", "ring": "0 0 0 2px #fff0b0,0 0 14px rgba(240,180,0,.8)", "price": 0, "ach": "lp_100"},
    "lp_emerald": {"name": "에메랄드 티어", "rarity": "업적", "bg": "linear-gradient(135deg,#8ff5c4,#14b07a 60%,#0a5a45)", "ring": "0 0 0 2px #d2ffe9,0 0 16px rgba(40,220,150,.85)", "price": 0, "ach": "lp_250"},
    "lp_master": {"name": "마스터 레드", "rarity": "업적", "bg": "linear-gradient(135deg,#ff5d6d,#7b0f2b 70%)", "ring": "0 0 0 3px #ffc0c8,0 0 20px rgba(255,60,90,.9)", "price": 0, "ach": "lp_450"},
}

# ---------------------------------------------------------------
# 칭호 : id → 이름, 글자색, 가격, 업적
# ---------------------------------------------------------------
TITLES = {
    "none": {"name": "칭호 없음", "color": None, "price": 0, "ach": None},
    "newbie": {"name": "신입 투자자", "color": "#9aa4b5", "price": 200_000, "ach": None},
    "scout": {"name": "눈치 빠른 척후병", "color": "#6ee7b7", "price": 300_000, "ach": None},
    "holder": {"name": "존버의 달인", "color": "#fcd34d", "price": 500_000, "ach": None},
    "sniper": {"name": "종가 스나이퍼", "color": "#f87171", "price": 800_000, "ach": None},
    "whale": {"name": "큰손", "color": "#60a5fa", "price": 1_500_000, "ach": None},
    "rich": {"name": "천만원 클럽", "color": "#86efac", "price": 0, "ach": "bal_1100"},
    "bigmoney": {"name": "억대 도전자", "color": "#fde047", "price": 0, "ach": "bal_2000"},
    "streak5": {"name": "5연승 사나이", "color": "#fb923c", "price": 0, "ach": "hit_5"},
    "streak12": {"name": "전설의 12연승", "color": "#facc15", "price": 0, "ach": "hit_12"},
    "phoenix": {"name": "불사조", "color": "#fda4af", "price": 0, "ach": "miss_5"},
    "perfect": {"name": "만점러", "color": "#c4b5fd", "price": 0, "ach": "perfect_3"},
    "master": {"name": "마스터", "color": "#f472b6", "price": 0, "ach": "lp_450"},
}

RARITY_COLOR = {"기본": "#9aa4b5", "일반": "#9fd8ff", "고급": "#b7a6ff", "희귀": "#ff9ed1", "전설": "#ffd24d", "업적": "#6ee7b7"}

_EQUIP = {}   # 닉네임 → {"skin": id, "title": id}  (화면에 그릴 때 참고)


# ---------------------------------------------------------------
# 업적 계산 · 보유 확인
# ---------------------------------------------------------------

def metrics(data, key, lp_now=0, stored_lp=0):
    hit, miss = wallet.hit_miss_streaks(data, key)

    return {
        "peak": wallet.trading_peak(data, key), "hit": hit, "miss": miss,
        "lp": max(int(lp_now or 0), int(stored_lp or 0)), "perfect": wallet.perfect_days(data, key),
    }


def achieved(values):
    """지표 → 달성한 업적 id 집합."""

    return {aid for aid, (_, _, metric, goal) in ACHIEVEMENTS.items() if values.get(metric, 0) >= goal}


def entry(data, key):
    return (data.get("shop") or {}).get(key) or {}


def owned(data, key):
    """가진 스킨·칭호 id 집합: 기본 + 업적으로 해방(earned) + 구매(bought)."""

    shop = entry(data, key)
    earned = set(shop.get("earned") or [])
    bought = set(shop.get("bought") or [])
    items = {"basic", "none"} | bought

    for catalog in (SKINS, TITLES):
        for item_id, item in catalog.items():
            if item["ach"] and item["ach"] in earned:
                items.add(item_id)

    return items


def equipped(data, key):
    shop = entry(data, key)
    have = owned(data, key)
    skin = shop.get("skin") if shop.get("skin") in have and shop.get("skin") in SKINS else "basic"
    title = shop.get("title") if shop.get("title") in have and shop.get("title") in TITLES else "none"

    return skin, title


def set_equipped(data):
    """모든 참가자가 장착한 스킨·칭호를 화면용으로 기억해 둡니다."""

    _EQUIP.clear()

    for key, user in (data.get("users") or {}).items():
        if not user.get("nick") or not (data.get("shop") or {}).get(key):
            continue

        skin, title = equipped(data, key)

        if skin != "basic" or title != "none":
            _EQUIP[user["nick"]] = {"skin": skin, "title": title}


# ---------------------------------------------------------------
# 그리기
# ---------------------------------------------------------------

def skin_style(nick):
    """프로필 동그라미에 덧붙일 CSS (배경, 테두리·빛). 스킨이 없으면 ('', '')."""

    skin = SKINS.get((_EQUIP.get(nick) or {}).get("skin", "basic")) or SKINS["basic"]

    return skin["bg"], skin["ring"]


def title_badge(nick, small=False):
    title = TITLES.get((_EQUIP.get(nick) or {}).get("title", "none")) or TITLES["none"]

    if not title["color"]:
        return ""

    size = "10.5px" if small else "11.5px"

    return (
        f'<span class="ar-ttl" style="color:{title["color"]};border-color:{title["color"]}66;font-size:{size}">'
        f'{html.escape(title["name"])}</span>'
    )


def preview_avatar(face, hue, skin_id, size=56):
    skin = SKINS.get(skin_id) or SKINS["basic"]
    bg = skin["bg"] or f"linear-gradient(135deg,hsl({hue},62%,52%),hsl({(hue + 40) % 360},62%,30%))"
    ring = f";box-shadow:{skin['ring']}" if skin["ring"] else ""

    return (
        f'<span class="ar-av" style="width:{size}px;height:{size}px;font-size:{int(size * 0.56)}px;background:{bg}{ring}">{face}</span>'
    )


def reward_names(aid):
    """업적을 달성하면 받는 것 (스킨·칭호 이름 목록)."""

    names = [f"스킨 {s['name']}" for s in SKINS.values() if s["ach"] == aid]
    names += [f"칭호 {t['name']}" for t in TITLES.values() if t["ach"] == aid]

    return names


def condition_text(item):
    if item["ach"]:
        return "업적: " + ACHIEVEMENTS[item["ach"]][1]

    return f"{wallet.short_won(item['price'])}"


CSS = """
.ar-ttl{display:inline-block;margin-left:6px;padding:1px 7px;border:1px solid;border-radius:999px;font-weight:800;line-height:1.5;white-space:nowrap;vertical-align:middle}
.ar-shopcard{border:1px solid #2f2f36;border-radius:16px;background:#141417;padding:12px 12px 8px;margin-bottom:8px}
.ar-shopcard .top{display:flex;align-items:center;gap:12px}
.ar-shopcard .nm{font-size:15px;font-weight:800;color:#fff}
.ar-shopcard .rr{font-size:11.5px;font-weight:800}
.ar-shopcard .cd{font-size:12px;color:#a3a3ab;margin-top:2px}
.ar-shopcard.on{border-color:#4ade80}
.ar-ach{border:1px solid #2f2f36;border-radius:14px;background:#141417;padding:10px 12px;margin-bottom:8px}
.ar-ach.done{border-color:#4ade80;background:#0f2218}
.ar-ach .h{display:flex;justify-content:space-between;gap:8px;font-weight:800;color:#fff;font-size:14px}
.ar-ach .h span{font-size:12px;color:#8d8d95;font-weight:700}
.ar-ach .d{font-size:12.5px;color:#b5b5bd;margin-top:2px}
.ar-ach .r{font-size:12px;color:#ffd166;margin-top:3px}
.ar-ach .pb{height:6px;border-radius:99px;background:#2a2a30;margin-top:7px;overflow:hidden}
.ar-ach .pb i{display:block;height:100%;background:#4ade80}
.ar-wal{display:flex;flex-direction:column;gap:2px;border:1px solid #3a2415;border-radius:20px;background:linear-gradient(160deg,#2a150b,#140d09);padding:14px 16px;margin:6px 0 10px}
.ar-wal .k{font-size:12.5px;color:#b9a79b}
.ar-wal .v{font-size:30px;font-weight:900;color:#fff;font-variant-numeric:tabular-nums}
.ar-wal .s{font-size:12.5px;color:#a89a90}
.ar-up{color:#ff6b6b!important}.ar-dn{color:#6ea8ff!important}
@media (max-width:560px){.ar-tr .who .ar-ttl{display:none}.ar-wal .v{font-size:26px}}
"""
