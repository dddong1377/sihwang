"""시장 레이더 · 가격 알림 · 분할 보기 · 실시간 채팅 화면 (arena_invest_ui 에서 불러 써요)."""

import datetime
import time
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

import arena_chat as chat
import arena_index as ix
import arena_invest as inv
import arena_invest_ui as iv
import arena_radar as rd
import arena_reports as rep
import arena_store as store
import arena_ui as ui
import arena_wallet as wallet

KST = iv.KST
md = iv.md

CSS = """
.rd-sec{margin:10px 0 4px;font-family:"JetBrains Mono",Consolas,monospace;font-size:11px;letter-spacing:.16em;color:#79917f;font-weight:700}
.rd-sec b{color:#2ee6a0}
.rd-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:6px;margin:4px 0 8px}
.rd-c{background:#06090c;border:1px solid #16301f;border-radius:8px;padding:8px 10px;font-family:"JetBrains Mono",Consolas,monospace}
.rd-c .n{font-size:11.5px;color:#b7cabd;font-weight:700}.rd-c .v{font-size:15px;font-weight:800;color:#e4efe8;font-variant-numeric:tabular-nums}.rd-c .p{font-size:12px;font-weight:800}
.rd-c .p.ar-up{color:#ff5d73}.rd-c .p.ar-dn{color:#5aa2ff}
.rd-feed{display:flex;flex-wrap:wrap;gap:5px;margin:4px 0 8px}
.rd-chip{font-family:"JetBrains Mono",Consolas,monospace;font-size:12px;font-weight:800;padding:4px 8px;border-radius:6px;background:#0b1410;border:1px solid #1b3326;color:#cfe0d5}
.rd-chip.up{border-color:#ff5d73;color:#ff5d73;box-shadow:0 0 10px -4px #ff5d73}.rd-chip.dn{border-color:#5aa2ff;color:#5aa2ff;box-shadow:0 0 10px -4px #5aa2ff}
.rd-fg{display:flex;align-items:center;gap:12px;padding:10px 14px;border:1px solid #16301f;border-radius:12px;background:#06090c;margin:6px 0 8px}
.rd-fg .big{font-size:34px;font-weight:800;font-family:"JetBrains Mono",Consolas,monospace;line-height:1}
.rd-fg .bar{flex:1;height:10px;border-radius:5px;background:linear-gradient(90deg,#5aa2ff,#9aa5b1 50%,#ff5d73);position:relative}
.rd-fg .bar i{position:absolute;top:-4px;width:3px;height:18px;background:#fff;box-shadow:0 0 6px #fff}
.rd-split{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.ch-box{max-height:420px;overflow-y:auto;border:1px solid #16301f;border-radius:12px;background:#06090c;padding:8px 10px;font-size:13.5px;line-height:1.45}
.ch-m{padding:3px 0;color:#d6e6dc;word-break:break-word}.ch-m b{color:#2ee6a0;margin-right:6px}.ch-m small{color:#6b7f73;margin-left:6px;font-size:10.5px}
.ch-pos{margin:4px 0 6px;padding:8px 10px;border:1px solid #2a3b33;border-left:3px solid #ffb454;border-radius:8px;background:#0b1410}
.ch-pos .h{font-size:11px;color:#ffb454;font-weight:800;letter-spacing:.08em}.ch-pos .l{font-size:12.5px;margin-top:2px}
.ch-pos .up{color:#ff5d73;font-weight:800}.ch-pos .dn{color:#5aa2ff;font-weight:800}
@media (max-width:560px){.rd-split{grid-template-columns:1fr 1fr}}
"""


@st.cache_data(ttl=3600, show_spinner=False)
def _markets():
    return rd.krw_markets()


@st.cache_data(ttl=4, show_spinner=False)
def _tickers():
    names = _markets()

    return rd.tickers(list(names)) if names else []


@st.cache_data(ttl=30, show_spinner=False)
def _spikes(top_markets):
    return rd.volume_spikes(list(top_markets))


@st.cache_data(ttl=120, show_spinner=False)
def _funding():
    return rd.funding()


@st.cache_data(ttl=60, show_spinner=False)
def _macro():
    return rd.macro()


@st.cache_data(ttl=600, show_spinner=False)
def _fear():
    return rd.fear_greed()


@st.cache_data(ttl=600, show_spinner=False)
def _calendar():
    return rd.calendar()


def _name(m):
    return _markets().get(m, m.replace("KRW-", ""))


def _sec(text):
    md(f'<div class="rd-sec"><b>▍</b>{ui.esc(text)}</div>')


def _chips(rows, kind):
    if not rows:
        return '<div class="rd-chip">없음</div>'

    return "".join(f'<span class="rd-chip {kind}">{ui.esc(_name(m))} {pct:+.2f}%</span>' for m, pct in rows[:8])


def _radar_body():
    """코인 급등락·상대강도·거래량·펀딩비·매크로·캘린더 (켜 두면 몇 초마다 다시 그려져요)."""

    state = st.session_state
    ticks = _tickers()

    if not ticks:
        st.warning("코인 시세를 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.")

    hist = state.setdefault("rd_hist", [])

    if ticks:
        hist.append((time.time(), {t["market"]: t["price"] for t in ticks}))
        del hist[:-30]

    btc = next((t for t in ticks if t["market"] == "KRW-BTC"), None)
    up_n, dn_n = sum(1 for t in ticks if t["rate"] > 0), sum(1 for t in ticks if t["rate"] < 0)
    fg = _fear()

    if fg:
        md(
            f'<div class="rd-fg"><div><div class="rd-sec" style="margin:0">공포·탐욕</div><div class="big">{fg["value"]}</div></div>'
            f'<div style="flex:1"><div class="bar"><i style="left:{fg["value"]}%"></i></div>'
            f'<div style="font-size:11px;color:#79917f;margin-top:6px;display:flex;justify-content:space-between"><span>극단 공포</span><span>{ui.esc(fg["label"])}</span><span>극단 탐욕</span></div></div></div>'
        )

    md(ui.frag(ui.stat_cards([
        {"k": "상승 / 하락 코인", "v": f"{up_n} / {dn_n}", "s": f"원화 마켓 {len(ticks)}개 (24시간 기준)"},
        {"k": "비트코인", "v": f"{btc['price']:,.0f}" if btc else "-", "s": f"{btc['rate']:+.2f}% (24시간)" if btc else ""},
    ])))

    _sec("급등락 피드 · 최근 10초 ±0.25%")
    up, down = rd.surges(hist)
    c1, c2 = st.columns(2)
    c1.markdown("**🔥 급등**")
    c1.markdown(f'<div class="rd-feed">{_chips(up, "up")}</div>', unsafe_allow_html=True)
    c2.markdown("**🧊 급락**")
    c2.markdown(f'<div class="rd-feed">{_chips(down, "dn")}</div>', unsafe_allow_html=True)

    if not state.get("rd_live"):
        st.caption("급등락은 '실시간 레이더'를 켜 둔 동안 쌓은 시세로 계산해요. (지금은 꺼져 있어요)")

    top = sorted(ticks, key=lambda t: t["value"], reverse=True)[:15]

    if btc and top:
        _sec("상대강도 · 비트코인 대비 (거래대금 상위, 24시간)")
        rows = sorted(top, key=lambda t: t["rate"] - btc["rate"], reverse=True)
        md(ui.frag(ui.data_table(
            ["코인", "현재가", "등락", "BTC 대비"],
            [[_name(t["market"]), f"{t['price']:,.4g}" if t["price"] < 100 else f"{t['price']:,.0f}", f"{t['rate']:+.2f}%", f"{t['rate'] - btc['rate']:+.2f}%p"] for t in rows[:10]],
            "minmax(0,1.2fr) minmax(0,1fr) minmax(0,.8fr) minmax(0,.9fr)",
        )))

    _sec("거래량 급증 · 방금 1분 vs 직전 20분 평균")
    spikes = _spikes(tuple(t["market"] for t in top)) if top else []
    hot = [s for s in spikes if s["ratio"] >= 1.5][:8] or spikes[:5]
    md(ui.frag(ui.data_table(
        ["코인", "거래량 배수", "1분 등락"], [[_name(s["market"]), f"{s['ratio']:.1f}배", f"{s['rate1m']:+.2f}%"] for s in hot] or [["-", "-", "-"]],
        "minmax(0,1.3fr) minmax(0,1fr) minmax(0,1fr)",
    )) if hot else '<div class="ar-empty">거래량 정보를 불러오지 못했어요.</div>')

    _sec("펀딩비 극단 · 미결제약정")
    fund = _funding()

    if not fund["rows"]:
        st.caption("펀딩비를 가져오지 못했어요. (해외 거래소 접속이 막힌 서버일 수 있어요)")
    else:
        rows = fund["rows"]
        longs = sorted(rows, key=lambda r: r["rate"], reverse=True)[:6]
        shorts = sorted(rows, key=lambda r: r["rate"])[:6]
        c1, c2 = st.columns(2)

        def fmt(r):
            oi = f" · OI ${r['oi'] / 1e6:,.0f}M" if r["oi"] else ""

            return [r["symbol"], f"{r['rate']:+.4f}%{oi}"]

        c1.markdown("**롱 과열 (펀딩비 +)**")
        c1.markdown(ui.frag(ui.data_table(["종목", "펀딩비"], [fmt(r) for r in longs], "minmax(0,.8fr) minmax(0,1.4fr)")), unsafe_allow_html=True)
        c2.markdown("**숏 과열 (펀딩비 −)**")
        c2.markdown(ui.frag(ui.data_table(["종목", "펀딩비"], [fmt(r) for r in shorts], "minmax(0,.8fr) minmax(0,1.4fr)")), unsafe_allow_html=True)
        st.caption(f"출처 {fund['source']} · 2분 캐시")

    _sec("매크로 지표 (야후)")
    cards = []

    for name, price, pct in _macro():
        if price is None:
            cards.append(f'<div class="rd-c"><div class="n">{ui.esc(name)}</div><div class="v">-</div></div>')
        else:
            cards.append(f'<div class="rd-c"><div class="n">{ui.esc(name)}</div><div class="v">{price:,.2f}</div><div class="p {iv._tone(pct)}">{pct:+.2f}%</div></div>')

    md('<div class="rd-grid">' + "".join(cards) + "</div>")

    _sec("경제 캘린더 · 이번 주 중요 일정 (한국 시간)")
    events = _calendar()

    if events:
        md(ui.frag(ui.data_table(
            ["시각", "국가", "지표", "예상 / 이전"],
            [[e["when"], e["country"], ("★ " if e["impact"] == "High" else "") + e["title"], f"{e['forecast'] or '-'} / {e['previous'] or '-'}"] for e in events],
            "minmax(0,.9fr) minmax(0,.5fr) minmax(0,2fr) minmax(0,1.1fr)",
        )))
        st.caption("★ 중요도 높음 · 일정은 변경될 수 있어요")
    else:
        st.caption("일정을 불러오지 못했어요.")


_radar_live = iv._live_fragment(_radar_body, 3)


def _alerts_tab(data, nick, today):
    key = store.nick_key(nick)
    st.caption("가격 알림은 앱이 열려 있을 때 확인해서, 조건에 닿으면 알려 줘요. (주문은 나가지 않아요)")
    items = [(c, n) for c, n, _, _ in ix.ITEMS]
    kind = st.radio("대상", ["지수·코인·원자재", "주식 (6자리 코드 / 티커)"], horizontal=True, key="rd_al_kind")

    if kind.startswith("지수"):
        code = st.selectbox("상품", [c for c, _ in items], format_func=lambda c: ix.NAMES[c], key="rd_al_code")
        name = ix.NAMES[code]
    else:
        code = st.text_input("종목 코드", key="rd_al_stock", placeholder="005930 또는 NVDA").strip().upper()
        name = code

    q = iv.cached_quote(code) if code else None

    if q:
        st.caption(f"{name} 현재가 {q['price']:,.2f}")

    trig = st.radio("조건", ["이 가격 이상이 되면", "이 가격 이하가 되면"], horizontal=True, key="rd_al_trig")
    price = st.number_input("기준 가격", min_value=0.0, value=float(q["price"]) if q else 0.0, step=1.0, key=f"rd_al_price_{code}")

    if st.button("🔔 알림 추가", key="rd_al_add", type="primary", disabled=not q or price <= 0):
        now_text = datetime.datetime.now(KST).isoformat(timespec="seconds")
        problem = store.update(lambda d: inv.add_alert(d, key, code, q.get("name") or name, "ge" if "이상" in trig else "le", price, now_text))

        if problem:
            st.error(problem)
        else:
            st.toast("알림을 추가했어요.")
            st.rerun()

    mine = inv.alerts_of(data, key)

    if mine:
        for a in mine:
            c1, c2 = st.columns([4, 1])
            c1.write(f"🔔 {a['name']} {a['price']:,.2f} {'이상' if a['trigger'] == 'ge' else '이하'}")

            if c2.button("삭제", key=f"rd_al_del_{a['id']}"):
                store.update(lambda d, aid=a["id"]: inv.remove_alert(d, key, aid))
                st.rerun()
    else:
        st.caption("걸어 둔 알림이 없어요.")


def check_alerts(nick, data):
    """조건에 닿은 알림을 알려 주고 지워요. 한 번이라도 지웠으면 True."""

    key = store.nick_key(nick)
    done = []

    for a in inv.alerts_of(data, key):
        q = iv.cached_quote(a["code"])

        if q and ((a["trigger"] == "ge" and q["price"] >= a["price"]) or (a["trigger"] == "le" and q["price"] <= a["price"])):
            st.toast(f"🔔 {a['name']} {q['price']:,.2f} — 설정한 {a['price']:,.2f} {'이상' if a['trigger'] == 'ge' else '이하'}에 닿았어요")
            done.append(a["id"])

    if done:
        store.update(lambda d: [inv.remove_alert(d, key, aid) for aid in done])

    return bool(done)


def _split_tab():
    st.caption("최대 4개 상품의 1분 흐름을 한 번에 봐요. (30초마다 갱신)")
    codes = st.multiselect("상품 고르기 (최대 4개)", [c for c, *_ in ix.ITEMS], default=["IX:KRW-BTC", "IX:KRW-ETH"], max_selections=4, format_func=lambda c: ix.NAMES[c], key="rd_split")

    if not codes:
        return

    with ThreadPoolExecutor(max_workers=4) as pool:
        quotes = list(pool.map(iv.cached_quote, codes))
        candles = list(pool.map(iv.cached_candles, codes))

    cards = []

    for code, q, cs in zip(codes, quotes, candles):
        rows = [("", c[4]) for c in cs]
        head = f'{q["price"]:,.2f}' if q else "-"
        pct = q["pct"] if q else 0.0
        cards.append(
            f'<div class="rd-c"><div class="n">{ui.esc(ix.NAMES[code])}</div><div class="v">{head} <span class="p {iv._tone(pct)}">{pct:+.2f}%</span></div>{iv._spark(rows, 260, 90) or "<div class=n>데이터 없음</div>"}</div>'
        )

    md('<div class="rd-split">' + "".join(cards) + "</div>")


def render_radar(data, nick, today):
    md(f"<style>{CSS}</style>")
    tab_r, tab_s, tab_a = st.tabs(["📡 레이더", "📺 분할 보기", "🔔 가격 알림"])

    with tab_r:
        live = st.toggle("실시간 레이더 켜기 (3초마다 갱신)", key="rd_live")

        if live:
            _radar_live()
        else:
            _radar_body()

    with tab_s:
        _split_tab()

    with tab_a:
        if nick:
            _alerts_tab(data, nick, today)
        else:
            st.info("로그인하면 가격 알림을 쓸 수 있어요.")


# ---------------------------------------------------------------- 채팅 (어느 화면에서나 위쪽에 뜨는 채팅방 상자)

DOCK_CSS = """
[data-stale="true"],[data-stale="true"] *{opacity:1!important;transition:none!important}
[data-testid="stStatusWidget"]{display:none!important}
[data-testid="stElementContainer"],[data-testid="stVerticalBlock"]{transition:none!important}
.st-key-ch_dock{position:fixed!important;top:10px;right:64px;z-index:1000002;width:auto!important}
.st-key-ch_dock button{background:#ffa31a!important;color:#111!important;border:0!important;border-radius:6px!important;font-weight:800!important;font-size:13px!important;padding:6px 12px!important;min-height:0!important;box-shadow:0 4px 14px -4px rgba(255,163,26,.7)}
.st-key-ch_dock button p{color:#111!important;font-weight:800!important}
[class*="st-key-ch_panel"]{position:fixed!important;right:14px;bottom:14px;width:min(390px,calc(100vw - 28px))!important;height:min(76vh,560px);z-index:1000001;background:#0a0d11;border:1px solid #ffa31a;border-radius:6px;box-shadow:0 18px 50px -10px #000;overflow:hidden;padding:0!important;gap:0!important}
[class*="st-key-ch_panel"] [data-testid="stVerticalBlock"]{gap:.35rem}
[class*="st-key-ch_panel"] .ch-hd{background:#ffa31a;color:#111;font-weight:800;padding:9px 12px;font-size:14px;display:flex;justify-content:space-between;align-items:center}
[class*="st-key-ch_panel"] .ch-hd small{font-weight:700;opacity:.8}
[class*="st-key-ch_panel"] .ch-sub{background:#10161b!important;padding:8px 12px;border-bottom:1px solid #2a3b33;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
[class*="st-key-ch_panel"] .ch-sub .ch-chip{background:#0a0d11!important;border:1px solid #2ee6a0;color:#2ee6a0!important;border-radius:999px;padding:3px 11px;font-size:13px;font-weight:800;line-height:1.3}
[class*="st-key-ch_panel"] .ch-sub .ch-chip.me{border-color:#ffb454;color:#ffd08a!important}
[class*="st-key-ch_panel"] .ch-sub .ch-chip *{color:inherit!important}
[class*="st-key-ch_panel"] .ch-hd,[class*="st-key-ch_panel"] .ch-hd *{color:#111!important}
[class*="st-key-ch_panel"] .ch-m,[class*="st-key-ch_panel"] .ch-m .ch-b{color:#e8f1ec!important}[class*="st-key-ch_panel"] .ch-m b{color:#2ee6a0!important}[class*="st-key-ch_panel"] .ch-m small{color:#8aa093!important}
[class*="st-key-ch_panel"] .ch-box{height:calc(min(76vh,560px) - 255px);display:flex;flex-direction:column-reverse;border:0;border-radius:0;background:#0a0d11}
.st-key-ch_close{position:absolute!important;right:6px;top:4px;z-index:3;width:auto!important}
.st-key-ch_close button{background:transparent!important;color:#111!important;border:0!important;font-weight:900!important;font-size:18px!important;padding:0 8px!important;min-height:0!important}
.st-key-ch_close button p{color:#111!important;font-size:20px!important}
[class*="st-key-ch_panel"] [data-testid="stForm"]{border:0;padding:6px 10px 8px}
[class*="st-key-ch_panel"] .ch-m .ch-b{display:inline-block;background:#161d23;border-radius:4px;padding:6px 9px;margin-top:2px}
[class*="st-key-ch_panel"] .ch-me{text-align:right}[class*="st-key-ch_panel"] .ch-me .ch-b{background:#2a2110;border:1px solid #6b4a10}
[class*="st-key-ch_panel"] .pc{margin:4px 0;padding:9px 10px 8px}[class*="st-key-ch_panel"] .pc-g{grid-template-columns:repeat(3,minmax(0,1fr));gap:4px 8px;margin-bottom:8px}[class*="st-key-ch_panel"] .pc-g b{font-size:12px}[class*="st-key-ch_panel"] .pc-g span{font-size:9px}
.st-key-bug_dock{position:fixed!important;top:10px;right:236px;z-index:1000002;width:auto!important}
.st-key-bug_dock button{background:#10161b!important;color:#ffb454!important;border:1px solid #ffa31a!important;border-radius:6px!important;font-weight:800!important;font-size:13px!important;padding:6px 10px!important;min-height:0!important}
.st-key-bug_dock button p{color:#ffb454!important;font-weight:800!important}
.st-key-bug_panel{position:fixed!important;right:14px;bottom:14px;width:min(390px,calc(100vw - 28px))!important;max-height:min(82vh,620px);overflow:auto;z-index:1000001;background:#0a0d11;border:1px solid #ffa31a;border-radius:6px;box-shadow:0 18px 50px -10px #000;padding:0 12px 12px}
.st-key-bug_panel .bug-hd{background:#ffa31a;color:#111!important;font-weight:800;padding:9px 12px;margin:0 -12px 8px;font-size:14px}
.st-key-bug_panel .bug-hd *{color:#111!important}
.st-key-bug_panel label p,.st-key-bug_panel [data-testid="stCaptionContainer"]{color:#e8f1ec!important}
.st-key-bug_panel .bug-row{background:#161d23;border-radius:4px;padding:6px 9px;margin:4px 0;font-size:12.5px;color:#e8f1ec!important}
.st-key-bug_panel .bug-row small{color:#8aa093!important}
.st-key-bug_close{position:absolute!important;right:6px;top:4px;z-index:3;width:auto!important}
.st-key-bug_close button{background:transparent!important;color:#111!important;border:0!important;font-size:20px!important;min-height:0!important;padding:0 8px!important}
.st-key-bug_close button p{color:#111!important;font-size:20px!important}
@media (max-width:700px){
.st-key-bug_dock{right:206px;top:8px}
.st-key-bug_panel{top:56px;bottom:74px;right:8px;left:8px;width:auto!important;max-height:none}
.st-key-ch_dock{right:56px;top:8px}
[class*="st-key-ch_panel"]{top:56px;bottom:74px;right:8px;left:8px;width:auto!important;height:auto}
[class*="st-key-ch_panel"] .ch-box{height:calc(100vh - 56px - 74px - 215px)}}

.st-key-ch_panel_x{height:min(90vh,660px)!important}
.st-key-ch_panel_x .ch-box{height:max(70px,calc(min(90vh,660px) - 520px))!important}
[class*="st-key-ch_panel"] [data-testid="stCheckbox"] label p{color:#e8f1ec!important;font-size:13.5px!important;font-weight:700!important}
.st-key-ch_panel_x [data-testid="stCheckbox"] label{padding:3px 0}
.st-key-ch_panel [data-testid="stForm"] input,.st-key-ch_panel_x [data-testid="stForm"] input{background:#161d23!important;color:#fff!important}
.ch-pk-t{color:#ffd08a!important;font-weight:800;font-size:14px;padding-top:4px}
.st-key-ch_pk_head{background:#2a1d08;border:1px solid #ffa31a;border-radius:6px;margin:6px 10px 4px;padding:4px 8px!important}
.st-key-ch_pk_head [data-testid="stHorizontalBlock"]{align-items:center;gap:6px}
.st-key-ch_pk_x button{background:#ffa31a!important;color:#111!important;border:0!important;font-weight:900!important;font-size:16px!important;min-height:30px!important;padding:0!important}
.st-key-ch_pk_x button p{color:#111!important;font-weight:900!important;font-size:16px!important}
[class*="st-key-ch_panel"] [data-testid^="stBaseButton-primary"]{background:#ffa31a!important;color:#111!important;border:0!important;font-weight:800!important;box-shadow:0 4px 14px -6px rgba(255,163,26,.7)}
[class*="st-key-ch_panel"] [data-testid^="stBaseButton-primary"] p{color:#111!important;font-weight:800!important}
[class*="st-key-ch_panel"] [data-testid^="stBaseButton-primary"]:disabled{background:#3a3226!important;box-shadow:none;opacity:1!important}
[class*="st-key-ch_panel"] [data-testid^="stBaseButton-primary"]:disabled p{color:#8a7a5c!important}
[class*="st-key-ch_panel"] [data-testid^="stBaseButton-secondary"]{background:#161d23!important;border:1px solid #ffa31a!important}
[class*="st-key-ch_panel"] [data-testid^="stBaseButton-secondary"] p{color:#ffd08a!important;font-weight:800!important}
[class*="st-key-ch_panel"] [data-testid="stVerticalBlockBorderWrapper"]{border-color:#3a3226!important;background:#0f1418}
[class*="st-key-ch_panel"] [data-testid="stCheckbox"] [data-baseweb="checkbox"] span:first-child{border-color:#ffa31a!important}
"""


def _pos_snapshot(summary, lev_ids=(), codes=(), with_ret=False):
    """고른 포지션만 서버가 직접 계산해서 만들어요 (화면에서 값을 보내지 않아요)."""

    lev = [{"name": str(v["name"])[:12], "dir": v["dir"], "lev": v["lev"], "entry": round(v["entry"], 4), "roe": round(v["roe"], 1), "pnl": round(v["pnl"]),
            "liq": round(v.get("liq") or 0, 4), "margin": round(v.get("margin") or 0), "price": round(v.get("price") or 0, 4)}
           for v in (summary.get("lev") or []) if v.get("id") in set(lev_ids)][:6]
    stk = [{"name": str(h["name"])[:12], "pct": round(h["pct"], 1), "pnl": round(h.get("pnl", 0))} for h in (summary.get("holdings") or []) if h.get("code") in set(codes)][:6]

    return {"lev": lev, "stock": stk, "ret": round(summary.get("ret", 0), 2) if with_ret else None} if (lev or stk) else None


def _msg_html(m, me=""):
    when = datetime.datetime.fromtimestamp(m["t"], KST).strftime("%H:%M")
    mine = " ch-me" if m["nick"] == me else ""
    head = f'<b>{ui.esc(m["nick"])}</b><small>{when}</small><br>'

    if m["kind"] != "pos":
        return f'<div class="ch-m{mine}">{head}<span class="ch-b">{ui.esc(m["text"])}</span></div>'

    pos = m["pos"] or {}
    cards = [iv.position_card(v["name"], v["dir"], v["lev"], v["entry"], v["roe"], v["pnl"], v.get("liq"), v.get("margin"), v.get("price")) for v in pos.get("lev", [])]
    cards += [iv.position_card(h["name"], "long", 1, 0, h["pct"], h.get("pnl"), spot=True) for h in pos.get("stock", [])]
    extra = f'<span class="ch-b">{ui.esc(m["text"])}</span>' if m.get("text") else ""
    ret = f' · 시즌 수익률 {pos["ret"]:+.2f}%' if pos.get("ret") is not None else ""
    note = f'<div style="font-size:10.5px;color:#ffb454;margin:2px 0">📤 내 포지션 공유{ret} (공유한 시점)</div>'

    return f'<div class="ch-m{mine}">{head}{note}{"".join(cards)}{extra}</div>'


def _chat_list():
    """메시지 목록 (열려 있는 동안 3초마다 다시 그려요)."""

    me = st.session_state.get("arena_nick") or st.session_state.get("ch_me") or ""
    chat.touch(me) if me else None
    msgs = chat.recent(40)
    body = "".join(_msg_html(m, me) for m in reversed(msgs)) or '<div class="ch-m" style="color:#6b7f73">아직 대화가 없어요. 첫 글을 남겨 보세요!</div>'
    md(f'<div class="ch-sub"><span class="ch-chip">● 접속 {chat.online()}명</span><span class="ch-chip me">나: {ui.esc(me)}</span></div><div class="ch-box">{body}</div>')
    st.session_state["ch_seen_t"] = time.time()


_chat_live = iv._live_fragment(_chat_list, 3)


def _toggle_chat():
    st.session_state["ch_open"] = not st.session_state.get("ch_open")
    st.session_state["ch_seen_t"] = time.time()


def _summary_now(data, nick, today):
    key = store.nick_key(nick)
    codes = inv.codes_of(data, key, inv.month_text(today.year, today.month))

    return inv.summary(data, key, today.year, today.month, iv.live_prices(codes).get)


def _share_picker(data, nick, today):
    """공유할 포지션을 직접 골라요. 체크한 것만 올라가고, 하나도 안 고르면 전송 버튼이 꺼져 있어요."""

    summary = _summary_now(data, nick, today)
    lev, hold = summary.get("lev") or [], summary.get("holdings") or []
    picked_l, picked_s = [], []

    with st.container(key="ch_pk_head"):
        c0, cx = st.columns([6, 1])
        c0.markdown('<div class="ch-pk-t">📎 보낼 포지션을 체크하세요</div>', unsafe_allow_html=True)

        if cx.button("✕", key="ch_pk_x", help="포지션 고르기 닫고 채팅으로 돌아가기", use_container_width=True):
            _close_picker()
            st.rerun()

    with st.container(height=150, border=True):
        if not lev and not hold:
            st.caption("보낼 수 있는 포지션이 없어요. (열린 롱·숏이나 보유 주식이 있어야 해요)")

        for v in lev:
            if st.checkbox(f"{'📈 롱' if v['dir'] == 'long' else '📉 숏'} {v['lev']}x {v['name']}  ({v['roe']:+.1f}%)", key=f"ch_pk_l_{v['id']}"):
                picked_l.append(v["id"])

        for h in hold:
            if st.checkbox(f"📦 {h['name']}  ({h['pct']:+.1f}%)", key=f"ch_pk_s_{h['code']}"):
                picked_s.append(h["code"])

    n = len(picked_l) + len(picked_s)
    with_ret = st.checkbox("시즌 총 수익률도 같이 보내기", value=False, key="ch_ret")
    if st.button(f"📤 선택한 포지션 {n}개 전송" if n else "📤 포지션 전송 (위에서 먼저 체크하세요)", key="ch_do_share", type="primary", disabled=n == 0, use_container_width=True):
        problem = chat.post(nick, "", kind="pos", pos=_pos_snapshot(summary, picked_l, picked_s, with_ret))

        if problem:
            st.toast(problem)
        else:
            _close_picker()
            st.rerun()


def _close_picker():
    state = st.session_state
    state["ch_share"] = False

    for k in [k for k in state if str(k).startswith(("ch_pk_", "ch_ret"))]:
        state.pop(k, None)


def _toggle_bug():
    st.session_state["bug_open"] = not st.session_state.get("bug_open")


def _diag_now():
    """제보에 같이 붙는 진단 정보: 최근 드래그 결과와 마지막 시세 몇 개."""

    state, out = st.session_state, {"drag": {}, "ticks": {}}

    for k, v in list(state.items()):
        k = str(k)

        if k.startswith("iv_dr_res_") and isinstance(v, dict):
            out["drag"][k[10:]] = {x: v.get(x) for x in ("text", "exit", "pnl")}
        elif k.startswith("iv_tk_") and v:
            out["ticks"][k[6:]] = [[int(t), p] for t, p in v[-5:]]

    out["lev"], out["amount"] = state.get("iv_dr_lev"), state.get("iv_dr_amt")

    return out


def render_bug_box(data, nick):
    """상단 채팅방 옆 '오류 제보' 상자."""

    import arena_flags

    md(f"<style>{DOCK_CSS}</style>")   # 깜빡임 방지 CSS도 들어 있어서 제보함이 꺼져 있어도 항상 넣어요

    if not nick or not arena_flags.on(data, "reports"):
        return

    state = st.session_state

    with st.container(key="bug_dock"):
        st.button("🐞 오류 제보", key="bug_toggle", on_click=_toggle_bug)

    if not state.get("bug_open"):
        return

    with st.container(key="bug_panel"):
        md('<div class="bug-hd">🐞 오류 제보 <small>· 보낸 내용은 관리자만 봐요</small></div>')

        with st.container(key="bug_close"):
            st.button("✕", key="bug_close_btn", on_click=_toggle_bug)

        with st.form("bug_form", clear_on_submit=True):
            cat = st.selectbox("어디서 생겼나요?", rep.CATEGORIES, key="bug_cat")
            text = st.text_area("무슨 일이 있었나요?", max_chars=rep.MAX_TEXT, height=110, placeholder="예) BTC 드래그 롱 → 손을 뗐는데 닿지 않은 가격에 청산됐어요", key="bug_text")
            st.caption("지금 화면의 최근 드래그 결과·시세가 함께 첨부돼서 원인을 찾는 데 도움이 돼요.")
            send = st.form_submit_button("보내기", use_container_width=True, type="primary")

        if send:
            diag = _diag_now()
            problem = store.update(lambda d: rep.add(d, nick, cat, text, diag))

            if problem:
                st.warning(problem)
            else:
                st.success("제보가 접수됐어요. 고마워요!")

        mine = rep.mine(data, nick)

        if mine:
            md('<div style="color:#8aa093;font-size:12px;margin-top:6px">내 제보</div>' + "".join(
                f'<div class="bug-row"><b>{"✅ 처리됨" if r.get("state") == "done" else "⏳ 접수"}</b> · {ui.esc(r.get("cat", ""))} <small>{ui.esc(r.get("at", ""))}</small><br>{ui.esc(str(r.get("text", ""))[:80])}</div>'
                for r in mine
            ))


def render_dock(data, nick, today):
    """어느 탭에서나 위쪽에 '채팅방' 상자가 떠 있고, 누르면 채팅창이 열려요."""

    import arena_flags

    render_bug_box(data, nick)

    if not nick or not arena_flags.on(data, "chat"):
        return

    state = st.session_state
    state["ch_me"] = nick
    md(f"<style>{iv.CSS}{CSS}{DOCK_CSS}</style>")
    chat.touch(nick)
    opened = bool(state.get("ch_open"))
    new = 0 if opened else chat.unread(state.get("ch_seen_t", time.time()), nick)

    with st.container(key="ch_dock"):
        st.button(f"💬 채팅방 ● {chat.online()}명" + (f"  🔴{new}" if new else ""), key="ch_toggle", on_click=_toggle_chat)

    if not opened:
        return

    sharing = bool(state.get("ch_share"))

    with st.container(key="ch_panel_x" if sharing else "ch_panel"):
        md('<div class="ch-hd"><span>라이브 채팅 <small>● LIVE · 1시간 지나면 자동 삭제</small></span></div>')

        with st.container(key="ch_close"):
            st.button("—", key="ch_close_btn", on_click=_toggle_chat)

        _chat_live()

        if sharing:
            _share_picker(data, nick, today)

        with st.form("ch_form", clear_on_submit=True):
            c1, c2 = st.columns([4, 1])
            text = c1.text_input("메시지", max_chars=chat.MAX_TEXT, placeholder="메시지... (200자)", label_visibility="collapsed")
            send = c2.form_submit_button("전송", use_container_width=True, type="primary")

        if not sharing and st.button("📎 포지션 고르기", key="ch_open_share", use_container_width=True):
            state["ch_share"] = True
            st.rerun()

    if send:
        problem = chat.post(nick, text)
        st.toast(problem) if problem else st.rerun()
