"""관리자가 켜고 끄는 기능 목록.

data["flags"] = {기능id: False}  — 꺼 둔 것만 적어요. 적혀 있지 않으면 켜진 기능이에요.
서버 쪽(주문·진입 처리)에서도 같이 막아서, 화면이 열려 있어도 꺼진 기능은 실행되지 않아요.
"""

FEATURES = [
    ("invest", "📈 주식 투자 (상점 안 전체)", "끄면 상점의 주식 투자 탭이 사라져요"),
    ("overseas", "🌎 해외주식 (검색·매수)", "끄면 해외 종목은 찾아볼 수도, 새로 살 수도 없어요 (이미 가진 건 팔 수 있어요)"),
    ("margin", "📊 롱·숏 (레버리지)", "끄면 주식·지수·코인 모두 새 롱·숏 진입이 막혀요 (열린 포지션 청산은 가능)"),
    ("index", "⚡ 지수·코인 선물 탭", "끄면 탭이 사라지고 지수·코인 진입도 막혀요"),
    ("drag", "🖱 드래그 트레이딩", "끄면 실시간 차트가 사라져요"),
    ("pending", "⏰ 예약 주문", "끄면 새 예약을 걸 수 없어요 (이미 건 예약은 그대로 확인돼요)"),
    ("radar", "📡 시장 레이더 (급등락·펀딩비·매크로·캘린더·알림)", "끄면 시장 레이더 탭이 사라져요"),
    ("chat", "💬 실시간 채팅", "끄면 채팅 탭이 사라지고 글도 보낼 수 없어요"),
    ("terminal", "📟 터미널 탭 (스켈핑·뉴스)", "끄면 터미널 탭이 사라져요"),
    ("reports", "🐞 오류 제보함", "끄면 상단의 오류 제보 상자가 사라져요"),
    ("lotto", "🎟 로또 (상점 안)", "끄면 상점의 로또 탭이 사라지고 새 참여·추첨도 멈춰요"),
    ("skins", "🎨 스킨 상점", "끄면 상점의 스킨 탭이 사라져요"),
    ("titles", "🏷 칭호 상점", "끄면 상점의 칭호 탭이 사라져요"),
]

IDS = [f[0] for f in FEATURES]


def on(data, fid):
    flags = (data or {}).get("flags") or {}

    return flags.get(fid, True) is not False


def off_text(fid):
    label = next((f[1] for f in FEATURES if f[0] == fid), fid)

    return f"관리자가 '{label}' 기능을 꺼 두었어요."


def set_flags(data, values):
    """values: {id: 켜짐 여부}. 꺼진 것만 저장해요."""

    data["flags"] = {fid: False for fid in IDS if not values.get(fid, True)}
