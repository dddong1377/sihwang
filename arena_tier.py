"""티어(급수) 표시: 티어 점수(LP)에 따른 엠블럼(내 통계)과 날개 테두리(프로필 사진)를 만듭니다.

- 이미지는 같은 폴더의 tier_images/ 에 있습니다 (wing_*.webp, emblem_*.webp).
- 날개 그림은 모두 같은 크기·같은 링 위치로 잘라 두었기 때문에 계산식 하나로 전부 맞습니다.
- 스트림릿 없이 동작하는 순수 파이썬입니다. 참가자의 티어는 set_tiers 로 한 번 채워 둡니다.

티어 점수의 규칙과 구간은 arena_lp.py 에서 고칠 수 있습니다.
"""

import base64
import html
from functools import lru_cache
from pathlib import Path

import arena_lp as lp

DIR = Path(__file__).resolve().parent / "tier_images"

# (영문 이름, 한글 이름) — 아래에서 위로 올라가는 순서. 시작 점수는 arena_lp.TIER_STARTS
TIERS = [
    ("Iron", "아이언"), ("Bronze", "브론즈"), ("Silver", "실버"), ("Gold", "골드"), ("Platinum", "플래티넘"),
    ("Emerald", "에메랄드"), ("Diamond", "다이아몬드"), ("Master", "마스터"), ("Grandmaster", "그랜드마스터"),
    ("Challenger", "챌린저"),
]

DEFAULT_MIN_GAMES = 10

# 날개 그림(448x504) 안에서 링 안쪽 구멍의 중심과 지름
IMG_W, IMG_H = 448, 504
HOLE_CX, HOLE_CY, HOLE_D = 224.1, 282.6, 172.8

# 구멍 지름을 1로 봤을 때 날개가 구멍 밖으로 나가는 길이 (위, 아래, 옆)
EXTENT = {
    "Iron": (0.07, 0.59, 0.32),
    "Bronze": (0.07, 0.70, 0.43),
    "Silver": (0.07, 0.74, 0.46),
    "Gold": (0.24, 0.65, 0.51),
    "Platinum": (0.16, 0.74, 0.52),
    "Emerald": (0.40, 0.73, 0.66),
    "Diamond": (0.45, 0.74, 0.71),
    "Master": (0.66, 0.77, 0.61),
    "Grandmaster": (0.95, 0.77, 0.74),
    "Challenger": (1.11, 0.74, 0.75),
}

# 프로필 사진은 링 구멍보다 이만큼 크게 그려서, 가장자리가 링 밑에 가려지게 합니다.
FIT = 1.06

_TIER = {}  # 닉네임 -> 티어 번호 (0=Iron ... 9=Challenger)
_STATS = {}  # 닉네임 -> {"hits","total","lp","last_delta","last_day","last_role"} (배치 중인 사람도 포함)
_MIN = [DEFAULT_MIN_GAMES]


def tier_index(lp_value, total, min_games=DEFAULT_MIN_GAMES):
    """점수로 티어 번호를 구합니다. 판정된 대결이 min_games 개 미만이면 None(배치 중)."""

    if not total or total < min_games:
        return None

    return lp.tier_index(lp_value)


def set_tiers(rows, min_games=DEFAULT_MIN_GAMES):
    """rows: [(닉네임, 적중, 전체, 점수정보 dict 또는 None)]. 화면을 그리기 전에 한 번 호출합니다."""

    _TIER.clear()
    _STATS.clear()
    _MIN[0] = min_games

    for nick, hits, total, info in rows or []:
        info = info or {}
        _STATS[nick] = {
            "hits": hits, "total": total, "lp": info.get("lp", 0),
            "last_delta": info.get("last_delta", 0), "last_day": info.get("last_day"), "last_role": info.get("last_role"),
        }
        index = tier_index(info.get("lp", 0), total, min_games)

        if index is not None:
            _TIER[nick] = index


def lp_of(nick):
    return (_STATS.get(nick) or {}).get("lp", 0)


def label_of(nick):
    """'Gold II' 같은 표기. 배치 중이면 '배치 중'."""

    index = _TIER.get(nick)

    if index is None:
        return "배치 중"

    _, div, _, _ = lp.division(lp_of(nick))

    return f"{TIERS[index][0]} {div}".strip()


def tier_of(nick):
    return _TIER.get(nick)


@lru_cache(maxsize=None)
def _data_uri(kind, name):
    path = DIR / f"{kind}_{name}.webp"

    if not path.is_file():
        return ""

    return "data:image/webp;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


# ---------------------------------------------------------------
# 날개 테두리
# ---------------------------------------------------------------

BASE_CSS = (
    ".ar-wa{position:relative;display:inline-block;vertical-align:top;flex:0 0 auto}"
    ".ar-wa>.ar-av{position:absolute;left:50%;top:50%;margin:0;transform:translate(-50%,-50%);border-radius:50%!important}"
    ".ar-wg{position:absolute;z-index:2;pointer-events:none;background-repeat:no-repeat;background-size:100% 100%}"
    ".ar-tr:has(.ar-wa){min-height:64px}"
    ".ar-tier{display:flex;align-items:center;gap:14px}"
    ".ar-emb{flex:0 0 auto;width:150px;height:112px;background-repeat:no-repeat;background-position:center;background-size:contain;"
    "filter:drop-shadow(0 6px 14px rgba(0,0,0,.55))}"
    ".ar-tier .tn{font-size:clamp(20px,3.4vw,28px);font-weight:900;color:#fff;line-height:1.1}"
    ".ar-tier .tn small{font-size:13px;font-weight:700;color:#a89a90;margin-left:6px}"
    ".ar-tier .ts{margin-top:4px;font-size:12.5px;color:#a3a3ab}"
    ".ar-tier .ts b{color:#ff9a5a}"
    ".ar-ladder{display:flex;gap:4px;margin-top:8px}"
    ".ar-ladder i{display:block;width:16px;height:6px;border-radius:3px;background:#2f2f36}"
    ".ar-ladder i.on{background:#ff6a1a}.ar-ladder i.cur{background:#ffd23f;box-shadow:0 0 8px rgba(255,210,63,.6)}"
)


def css(used=None):
    """날개 그림을 CSS 로 심습니다. 지금 참가자들이 가진 티어 것만 넣어서 가볍게 유지합니다."""

    names = used if used is not None else sorted({TIERS[i][0] for i in _TIER.values()}, key=lambda n: [t[0] for t in TIERS].index(n))
    rules = []

    for name in names:
        uri = _data_uri("wing", name)

        if uri:
            rules.append(f'.ar-wg.t-{name}{{background-image:url("{uri}")}}')

    return f"<style>{BASE_CSS}{''.join(rules)}</style>"


def _geometry(size):
    """크기 size 의 프로필 사진에 맞는 날개 그림의 크기·위치와 여백."""

    hole = size / FIT
    k = hole / HOLE_D
    gap = (size - hole) / 2

    return {
        "k": k,
        "w": IMG_W * k,
        "h": IMG_H * k,
        "left": size / 2 - HOLE_CX * k,
        "top": size / 2 - HOLE_CY * k,
        "hole": hole,
        "gap": gap,
    }


def decorate(inner_html, size, nick):
    """프로필 사진(inner_html, 지름 size)을 날개로 감쌉니다. 티어가 없으면 그대로 돌려줍니다."""

    index = tier_of(nick)

    if index is None:
        return inner_html

    name, korean = TIERS[index]
    g = _geometry(size)
    top_e, bottom_e, side_e = EXTENT[name]
    v_margin = max(0.0, bottom_e * g["hole"] - g["gap"])  # 아래로 나가는 만큼을 위아래 똑같이 비워 줌
    h_margin = max(0.0, side_e * g["hole"] - g["gap"])

    return (
        f'<span class="ar-wa" title="{html.escape(name)} · {html.escape(korean)}" '
        f'style="width:{size}px;height:{size}px;margin:{v_margin:.0f}px {h_margin:.0f}px">{inner_html}'
        f'<span class="ar-wg t-{name}" style="width:{g["w"]:.1f}px;height:{g["h"]:.1f}px;'
        f'left:{g["left"]:.1f}px;top:{g["top"]:.1f}px"></span></span>'
    )


def profile_css(nick, size=88):
    """내 통계 맨 위의 프로필 버튼(st-key-ar_avpick)에 날개를 두르는 CSS. 티어가 없으면 빈 문자열."""

    index = tier_of(nick)

    if index is None:
        return ""

    name, _ = TIERS[index]
    uri = _data_uri("wing", name)

    if not uri:
        return ""

    g = _geometry(size)
    top_e, bottom_e, side_e = EXTENT[name]
    v_margin = max(0.0, max(top_e, bottom_e) * g["hole"] - g["gap"])
    h_margin = max(0.0, side_e * g["hole"] - g["gap"])
    cx = cy = size / 2  # 버튼은 컨테이너의 왼쪽 위에 붙어 있어서 버튼 중심 = (size/2, size/2)

    return (
        f'<style>[class*="st-key-ar_avpick"]{{margin:{v_margin:.0f}px {h_margin:.0f}px {v_margin:.0f}px {h_margin:.0f}px}}'
        f'[class*="st-key-ar_avpick"] button{{border-radius:50%!important}}'
        f'[class*="st-key-ar_avpick"]::before{{content:"";position:absolute;z-index:3;pointer-events:none;'
        f'background:url("{uri}") no-repeat;background-size:100% 100%;'
        f'width:{g["w"]:.1f}px;height:{g["h"]:.1f}px;left:{cx - HOLE_CX * g["k"]:.1f}px;top:{cy - HOLE_CY * g["k"]:.1f}px}}'
        f'[class*="st-key-ar_avpick"]::after{{z-index:4}}</style>'
    )


# ---------------------------------------------------------------
# 내 통계의 엠블럼 카드
# ---------------------------------------------------------------

ROLE_TEXT = {"first": "우승", "mid": "중간", "last": "꼴찌", "both": "전원 동률"}


def emblem_card(stat, min_games=DEFAULT_MIN_GAMES):
    """엠블럼 + 'Gold II · 120 LP' + 다음 단계까지 남은 점수 + 최근 변동. 배치 중이면 안내 문구."""

    stat = stat or {}
    total = stat.get("total", 0)
    points = stat.get("lp", 0)
    index = tier_index(points, total, min_games)

    if index is None:
        return (
            '<div class="ar-tier"><div>'
            '<div class="tn">배치 중</div>'
            f'<div class="ts">판정된 대결 <b>{total}</b> / {min_games}개 · {min_games}개부터 티어가 정해져요'
            f' (지금 <b>{points}</b> LP)</div>'
            "</div></div>"
        )

    name, korean = TIERS[index]
    uri = _data_uri("emblem", name)
    _, div, nxt, kind = lp.division(points)
    title = f'{html.escape(name)} {div}'.strip()

    if nxt is None:
        sub = f'<b>{points}</b> LP · 최고 티어예요'
    else:
        target = TIERS[index + 1][0] if kind == "tier" else f'{name} {lp.DIVISIONS[lp.DIVISIONS.index(div) + 1]}'
        sub = f'<b>{points}</b> LP · {html.escape(target)} 까지 <b>{max(nxt - points, 0)}</b> LP'

    delta = stat.get("last_delta") or 0
    role = ROLE_TEXT.get(stat.get("last_role"), "")

    if stat.get("last_day"):
        sign = f"+{delta}" if delta > 0 else str(delta)
        sub += f'<br>최근 {stat["last_day"][5:]} {role} <b>{sign}</b> LP'

    ladder = "".join(
        f'<i class="{"cur" if i == index else ("on" if i < index else "")}"></i>' for i in range(len(TIERS))
    )
    emb = f'<div class="ar-emb" style="background-image:url(\'{uri}\')"></div>' if uri else ""

    return (
        f'<div class="ar-tier">{emb}<div><div class="tn">{title}<small>{html.escape(korean)}</small></div>'
        f'<div class="ts">{sub}</div><div class="ar-ladder">{ladder}</div></div></div>'
    )


def emblem_for(nick):
    """닉네임의 엠블럼 카드 (set_tiers 로 채워 둔 기록을 씁니다)."""

    return emblem_card(_STATS.get(nick), _MIN[0])
