"""가이드 · 개인정보 처리방침 화면. 글만 담은 화면이라 데이터 조회가 없습니다."""

import streamlit as st

import arena_ui as ui

EFFECTIVE = "2026-12-14"

CSS = """
<style>
.gh-steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:8px 0 14px}
.gh-step{border:1px solid #2d1c12;border-radius:18px;background:#120d0a;padding:14px 14px 12px}
.gh-step .n{width:26px;height:26px;border-radius:50%;background:#ff8a3d;color:#1a0f08;font-weight:800;font-size:13px;display:flex;align-items:center;justify-content:center}
.gh-step b{display:block;margin:10px 0 4px;color:#fff;font-size:15px}
.gh-step p{margin:0;color:#a89a90;font-size:13px;line-height:1.55}
.gh-cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:8px 0 14px}
.gh-card{border:1px solid #2d1c12;border-radius:18px;background:#120d0a;padding:14px}
.gh-card .t{display:flex;align-items:center;gap:8px;color:#fff;font-weight:800;font-size:15px}
.gh-card p{margin:6px 0 0;color:#a89a90;font-size:13px;line-height:1.55}
.gh-card .tag{margin-top:8px;display:inline-block;font-size:11.5px;color:#ffb27a;border:1px solid #4a2e1c;border-radius:999px;padding:2px 9px}
.gh-qa{border:1px solid #2d1c12;border-radius:14px;background:#0f0b09;padding:12px 14px;margin:6px 0}
.gh-qa b{color:#fff;font-size:14px}.gh-qa p{margin:4px 0 0;color:#a89a90;font-size:13px;line-height:1.55}
.gh-doc{border:1px solid #2d1c12;border-radius:22px;background:#120d0a;padding:20px 20px 12px}
.gh-doc h4{margin:20px 0 6px;color:#fff;font-size:16px}
.gh-doc h4:first-child{margin-top:0}
.gh-doc p,.gh-doc li{color:#c9bdb4;font-size:13.5px;line-height:1.7}
.gh-doc ul{margin:4px 0 4px 18px;padding:0}
.gh-doc .meta{color:#8d8077;font-size:12.5px}
@media (max-width:720px){.gh-steps,.gh-cards{grid-template-columns:1fr}}
</style>
"""


def guide_html():
    steps = [
        ("닉네임으로 가입", "처음이에요 탭에서 닉네임과 숫자 4자리 PIN만 정하면 끝입니다. 이름·연락처는 받지 않습니다."),
        ("오늘의 대결 고르기", "매일 아침 8시에 열리는 종목 대결에서 더 많이 오를 쪽을 고릅니다. 9시에 마감됩니다."),
        ("결과 확인하고 쌓기", "장 마감 뒤 결과가 판정되고, 적중률·순위·계좌 잔고가 갱신됩니다."),
    ]
    cards = [
        ("🎯", "오늘의 대결", "5개 대결에서 종목 간 당일 등락률 승자를 맞힙니다. 선택 이유도 남길 수 있어요.", "매일 08:00 열림 · 09:00 마감"),
        ("🏆", "랭킹", "시즌(월간), 최근 30일, 티어, 수익률 순위를 따로 봅니다. 표본이 적으면 보정 점수로 계산합니다.", "순위 진입 최소 표본 있음"),
        ("📈", "모의 투자", "계좌 잔고로 현물·롱숏·드래그 트레이딩을 해 봅니다. 가상 자금이며 실제 거래가 아닙니다.", "시작 잔고 10,000,000원"),
        ("🎟", "로또", "MTNW 일일·주간 로또는 평일 16:30에 추첨하고, 동행복권 6/45·연금복권 720+도 앱 안에서만 구매합니다.", "1게임 1,000원 · 당첨금은 계좌로"),
        ("🎮", "연습실", "과거 실제 구간에서 가상 매매를 연습하고, 가상 칩 포커와 스캘핑 터미널을 즐겨요.", "홈 → 연습실 · 계좌와 무관"),
        ("🛒", "상점·업적", "업적을 달성하면 스킨과 칭호가 열리고, 상점에서 계좌 잔고로 구매합니다.", "내 통계에서 진행도 확인"),
        ("📋", "결과·내 기록", "지난 대결의 판정, 내 선택, 적중 내역을 날짜별로 돌아봅니다.", "판정 후 바로 반영"),
    ]
    qa = [
        ("PIN을 잊었어요", "PIN은 암호화되어 저장되어 운영자도 알 수 없습니다. 운영자에게 초기화를 요청해 주세요."),
        ("실제 돈이 오가나요", "아니요. 모든 잔고·상금·투자는 앱 안의 가상 수치입니다. 동행복권 구매도 실제 구매가 아닙니다."),
        ("결과가 늦게 나와요", "판정은 장 마감 데이터가 확보된 뒤에 이뤄집니다. 데이터 제공처 사정으로 늦어질 수 있습니다."),
        ("투자 조언인가요", "아닙니다. 선택·순위·계좌 수치는 게임 결과일 뿐 투자 권유나 매수·매도 신호가 아닙니다."),
    ]

    step_html = "".join(f'<div class="gh-step"><div class="n">{i}</div><b>{ui.esc(t)}</b><p>{ui.esc(p)}</p></div>' for i, (t, p) in enumerate(steps, 1))
    card_html = "".join(
        f'<div class="gh-card"><div class="t"><span>{ic}</span>{ui.esc(t)}</div><p>{ui.esc(p)}</p><span class="tag">{ui.esc(tag)}</span></div>'
        for ic, t, p, tag in cards
    )
    qa_html = "".join(f'<div class="gh-qa"><b>{ui.esc(q)}</b><p>{ui.esc(a)}</p></div>' for q, a in qa)

    return (
        ui.section("3단계로 시작하기", "🚀") + f'<div class="gh-steps">{step_html}</div>'
        + ui.section("기능 둘러보기", "🧭") + f'<div class="gh-cards">{card_html}</div>'
        + ui.section("자주 묻는 질문", "💬") + qa_html
    )


def privacy_html():
    return f"""<div class="gh-doc">
<p class="meta">시행일 {EFFECTIVE} · 이 앱은 베타 테스트로 운영되는 개인 프로젝트입니다.</p>

<h4>1. 수집하는 정보</h4>
<ul>
<li>가입할 때 직접 정하는 <b>닉네임</b>과 <b>PIN</b> (PIN은 무작위 값(salt)과 함께 변환한 값만 저장하고 원문은 저장하지 않습니다)</li>
<li>서비스 이용 기록: 대결 선택과 선택 이유, 적중 결과, 계좌 잔고·상점 구매·업적, 모의 투자·로또 응모 및 당첨 내역, 신고 내역</li>
<li>가입 시각, 로그인 실패 횟수와 잠금 시각(무차별 대입 방지용)</li>
</ul>
<p>실명, 전화번호, 이메일, 위치, 결제 정보는 수집하지 않습니다.</p>

<h4>2. 이용 목적</h4>
<ul>
<li>대결 판정, 랭킹·통계 계산, 계좌·상금 정산, 업적 부여</li>
<li>부정 이용 방지와 오류 확인</li>
</ul>

<h4>3. 보관 위치와 기간</h4>
<p>기록은 운영자가 관리하는 GitHub 저장소(Gist)에 JSON으로 저장되고, 앱은 Streamlit Community Cloud에서 실행됩니다. 이용 기록은 랭킹·기록 보존을 위해 서비스 운영 기간 동안 보관하며, 삭제를 요청하시면 해당 닉네임의 기록을 삭제하거나 비식별 처리합니다. 로그인 상태는 브라우저 세션에만 유지되며 별도 쿠키나 추적 도구를 쓰지 않습니다.</p>

<h4>4. 공개되는 정보</h4>
<p>닉네임, 랭킹·적중률, 선택 비율(집계), 업적·칭호·스킨, 로또 당첨 결과가 다른 이용자에게 보일 수 있습니다. PIN과 개인 계좌 거래 내역은 공개되지 않습니다. 개인정보가 담긴 닉네임은 쓰지 마세요.</p>

<h4>5. 외부 서비스</h4>
<p>시세와 결과 확인을 위해 네이버 금융, 업비트, Yahoo Finance, 동행복권(및 미러 데이터)에서 공개 데이터를 불러옵니다. 이때 이용자의 개인정보는 전달하지 않습니다. 저장소는 GitHub, 호스팅은 Streamlit Community Cloud가 제공하며 각 서비스의 정책이 함께 적용됩니다.</p>

<h4>6. 제3자 제공·위탁</h4>
<p>법령에 따른 요청이 있는 경우를 제외하고 이용 기록을 제3자에게 판매하거나 제공하지 않습니다.</p>

<h4>7. 이용자의 권리</h4>
<p>열람·정정·삭제를 요청할 수 있습니다. 운영자에게 닉네임과 함께 요청해 주세요. 닉네임 변경은 앱의 계정 기능에서 가능합니다.</p>

<h4>8. 변경 안내</h4>
<p>내용이 바뀌면 이 화면에 시행일과 함께 게시합니다.</p>

<p class="meta">이 문서는 앱의 실제 저장 방식에 맞춰 작성한 안내문이며, 법률 검토를 거친 것은 아닙니다.</p>
</div>"""


def render(view):
    st.markdown(CSS, unsafe_allow_html=True)

    if view == "privacy":
        st.markdown(ui.frag(ui.section("개인정보 처리방침", "🔒") + privacy_html()), unsafe_allow_html=True)
    else:
        st.markdown(ui.frag(guide_html()), unsafe_allow_html=True)
