"""모의 계좌 · 업적 · 꾸미기 · 상점 화면 (arena.py 가 불러다 씁니다)."""

import datetime
from zoneinfo import ZoneInfo

import streamlit as st

import arena_flags as flags
import arena_invest as inv
import arena_invest_ui as iv
import arena_skins as skins
import arena_store as store
import arena_ui as ui
import arena_wallet as wallet

KST = ZoneInfo("Asia/Seoul")


def md(text):
    st.markdown(text, unsafe_allow_html=True)


def _tone(value):
    return "ar-up" if value > 0 else "ar-dn" if value < 0 else ""


def _signed(value):
    return wallet.won(value, sign=True)


# ---------------------------------------------------------------
# 업적 동기화 (달성하면 저장해서 영구 해방)
# ---------------------------------------------------------------

def live_peak(data, key):
    """지금 총 자산 = 시즌 잔고(대결 손익 + 상점 사용 + 로또 등 조정) + 투자 손익(현물·롱숏 실현 + 평가). 화면의 '총 자산'과 같은 값이에요."""

    import arena_margin as mg

    now = datetime.datetime.now(KST)
    month = inv.month_text(now.year, now.month)
    account = wallet.season_account(data, key, now.year, now.month)
    realized = inv.replay(inv.trades_of(data, key, month))[1]

    peak = int(round(account["balance"] + realized + mg.realized(data, key, month)))

    try:   # 보유 종목·열린 포지션 평가손익까지 포함한 총 자산 (시세는 캐시된 값 · 보유가 없으면 조회하지 않아요)
        peak = max(peak, int(round(iv.season_summary(data, key, now.year, now.month, now.date())["equity"])))
    except Exception:
        pass

    return peak


def sync(data, nick, lp_now=0):
    """업적 달성 여부를 계산해 처음 달성한 것은 저장합니다. 지표(dict)를 돌려줍니다.
    '계좌 도달' 업적은 대결 손익만이 아니라 투자·드래그·로또로 번 돈까지 합친 계좌 기준이에요."""

    key = store.nick_key(nick)
    shop = (data.get("shop") or {}).get(key) or {}
    values = skins.metrics(data, key, lp_now, shop.get("max_lp", 0))

    try:
        values["peak"] = max(values["peak"], int(shop.get("max_peak", 0) or 0), live_peak(data, key))
    except Exception:
        values["peak"] = max(values["peak"], int(shop.get("max_peak", 0) or 0))

    done = skins.achieved(values)
    known = set(shop.get("earned") or [])
    new = done - known

    if new or values["lp"] > int(shop.get("max_lp", 0) or 0):
        def mutate(d):
            entry = d["shop"].setdefault(key, {})
            entry["earned"] = sorted(set(entry.get("earned") or []) | done)
            entry["max_lp"] = max(int(entry.get("max_lp", 0) or 0), values["lp"])
            entry["max_peak"] = max(int(entry.get("max_peak", 0) or 0), int(values["peak"]))

        try:
            store.update(mutate)
            entry = data.setdefault("shop", {}).setdefault(key, {})
            entry["earned"] = sorted(known | done)
            entry["max_lp"] = max(int(entry.get("max_lp", 0) or 0), values["lp"])
            entry["max_peak"] = max(int(entry.get("max_peak", 0) or 0), int(values["peak"]))

            for aid in sorted(new):
                st.toast(f"🎖 업적 달성: {skins.ACHIEVEMENTS[aid][0]}")
        except Exception:
            pass

    return values


def _buy(nick, item_id, kind, today):
    key = store.nick_key(nick)
    catalog = skins.SKINS if kind == "skin" else skins.TITLES
    item = catalog[item_id]

    def mutate(d):
        if not d["users"].get(key):
            return "회원 정보를 찾지 못했습니다."

        entry = d["shop"].setdefault(key, {})
        have = set(entry.get("bought") or [])

        if item_id in have or (item["ach"] and item["ach"] in set(entry.get("earned") or [])):
            return "이미 가지고 있어요."

        if item["price"] <= 0:
            return "업적으로만 얻을 수 있어요."

        cash = inv.cash_of(d, key, today.year, today.month)

        if cash < item["price"]:
            return f"현금이 부족해요. (필요 {wallet.won(item['price'])} / 보유 현금 {wallet.won(cash)})"

        entry["bought"] = sorted(have | {item_id})
        entry.setdefault("log", []).append({
            "id": item_id, "cost": item["price"], "month": f"{today.year:04d}-{today.month:02d}",
            "at": datetime.datetime.now(KST).isoformat(timespec="seconds"),
        })

        return ""

    try:
        return store.update(mutate)
    except Exception as error:
        return f"저장 실패: {str(error)[:120]}"


def _equip(nick, item_id, kind):
    key = store.nick_key(nick)

    def mutate(d):
        entry = d["shop"].setdefault(key, {})
        catalog = skins.SKINS if kind == "skin" else skins.TITLES
        have = skins.owned(d, key)

        if item_id not in catalog or item_id not in have:
            return "아직 가지고 있지 않은 항목이에요."

        entry[kind] = item_id

        return ""

    try:
        return store.update(mutate)
    except Exception as error:
        return f"저장 실패: {str(error)[:120]}"


# ---------------------------------------------------------------
# 계좌 (내 통계 맨 위)
# ---------------------------------------------------------------

def _curve_svg(points, start):
    if len(points) < 2:
        return ""

    values = [v for _, v in points]
    low, high = min(values + [start]), max(values + [start])
    span = (high - low) or 1
    w, h, pad = 320, 90, 22
    xs = [pad + i * (w - 2 * pad) / (len(points) - 1) for i in range(len(points))]
    ys = [h - pad - (v - low) / span * (h - 2 * pad) for v in values]
    base = h - pad - (start - low) / span * (h - 2 * pad)
    color = "#ff6b6b" if values[-1] >= start else "#6ea8ff"
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="{color}"/>' for x, y in zip(xs, ys))
    labels = "".join(
        f'<text x="{x:.1f}" y="{h + 12}" font-size="8.5" fill="#8d8d95" text-anchor="middle">{points[i][0]}</text>'
        for i, x in enumerate(xs) if len(points) <= 8 or i % max(1, len(points) // 7) == 0
    )

    return (
        f'<svg viewBox="0 0 {w} {h + 16}" width="100%" style="display:block;margin:6px 0 2px">'
        f'<line x1="{pad}" x2="{w - pad}" y1="{base:.1f}" y2="{base:.1f}" stroke="#4a4a52" stroke-dasharray="3 3"/>'
        f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="2.2" stroke-linejoin="round"/>{dots}{labels}</svg>'
    )


def render_account(data, nick, today):
    key = store.nick_key(nick)
    account = wallet.current_account(data, key, today)
    last = account["days"][-1] if account["days"] else None
    mine = iv.season_summary(data, key, today.year, today.month, today)
    # 하나의 계좌: 총 자산 = 대결·상점·로또 잔고 + 투자 손익(현물 평가·실현 + 롱·숏 평가·실현). 아래 카드가 같은 식으로 나뉘어 보여요.
    spot_pnl = mine["unrealized"] + mine["realized"]
    lev_pnl = mine["lev_unrealized"] + mine["lev_realized"]
    invest_pnl = spot_pnl + lev_pnl
    equity = mine["equity"]
    ret = mine["ret"]

    sub = f"총 수익률 {ret:+.2f}% · 시작 {wallet.short_won(wallet.START)}"

    if account["spent"]:
        sub += f" · 상점 사용 {wallet.short_won(account['spent'])}"

    md(ui.frag(ui.section("내 계좌", "💰")))
    md(
        f'<div class="ar-wal"><div class="k">{today.month}월 시즌 총 자산 (잔고 + 투자 손익)</div>'
        f'<div class="v {_tone(equity - wallet.START)}">{wallet.won(equity)}</div>'
        f'<div class="s">{sub}</div>'
        f'<div class="s">잔고 {wallet.won(account["balance"])} + 투자 손익 {wallet.won(invest_pnl, sign=True)}</div>'
        f'{_curve_svg(account["curve"], wallet.START)}</div>'
    )
    st.caption("그래프는 대결·상점·로또로 바뀐 잔고의 흐름이에요. 주식·지수·코인 투자 손익은 총 자산에 더해져요.")

    md(ui.frag(ui.stat_cards([
        {"k": "시즌 손익", "v": _signed(account["pnl"]), "s": f"{len(account['days'])}일 · 대결당 {wallet.short_won(wallet.STAKE)} 투자"},
        {"k": "최근 하루 손익", "v": _signed(last["pnl"]) if last else "-", "s": f"{last['day'][5:].replace('-', '/')} 확정" if last else "판정되면 표시"},
    ])))

    days = account["days"]

    if len(days) >= 2:
        peak, worst_dd = wallet.START, 0.0

        for row in days:
            peak = max(peak, row["equity"])
            worst_dd = min(worst_dd, (row["equity"] / peak - 1) * 100)

        up_days = sum(1 for row in days if row["pnl"] > 0)
        best = max(days, key=lambda r: r["pnl"])
        worst = min(days, key=lambda r: r["pnl"])
        md(ui.frag(ui.stat_cards([
            {"k": "계좌 최대 낙폭", "v": f"{worst_dd:.1f}%", "s": "시즌 중 고점 대비 가장 크게 빠진 폭"},
            {"k": "수익 난 날", "v": f"{up_days}/{len(days)}일", "s": f"{up_days / len(days) * 100:.0f}%"},
            {"k": "최고의 날", "v": _signed(best["pnl"]), "s": best["day"][5:].replace("-", "/")},
            {"k": "최악의 날", "v": _signed(worst["pnl"]), "s": worst["day"][5:].replace("-", "/")},
        ])))

    if last:
        bets = wallet.day_bets(data, last["day"], key) or []
        rows = [
            [f"대결 {b['index'] + 1}", b["name"], f"{b['pct']:+.2f}%", _signed(b["pnl"])]
            for b in bets
        ]
        md(ui.frag(ui.section(f"{last['day'][5:].replace('-', '/')} 투자 내역", "🧾")))
        md(ui.frag(ui.data_table(["대결", "고른 종목", "등락률", "손익"], rows, "minmax(0,.8fr) minmax(0,1.6fr) minmax(0,1fr) minmax(0,1.3fr)")))
        st.caption("고른 종목의 그날 등락률만큼 손익이 나요. 고르지 않은 대결은 투자하지 않은 것으로 계산해요.")
    else:
        st.caption("대결이 판정되면 오늘의 투자 내역과 잔고 변화가 여기에 나타나요. (장마감 15:40 이후 확정)")

    md(ui.frag(ui.stat_cards([
        {"k": "잔고 (대결·상점·로또)", "v": wallet.short_won(account["balance"]), "s": "투자 손익은 제외한 값"},
        {"k": "투자 손익 (현물 + 롱·숏)", "v": wallet.short_won(invest_pnl, sign=True),
         "s": f"현물 {wallet.short_won(spot_pnl, sign=True)} · 롱·숏 {wallet.short_won(lev_pnl, sign=True)}"},
        {"k": "총 자산", "v": wallet.short_won(equity), "s": f"= 잔고 + 투자 손익 · 총 수익률 {ret:+.2f}%"},
    ])))

    seasons = wallet.past_seasons(data, key, today)
    past_months = {m for m in {t.get("month") for t in inv.trades_of(data, key)} if m and m < f"{today.year:04d}-{today.month:02d}"}
    seen = {(y, m) for y, m, _ in seasons}
    extra = [(int(t[:4]), int(t[5:7])) for t in past_months if (int(t[:4]), int(t[5:7])) not in seen]
    months = sorted(seen | set(extra), reverse=True)

    if months:
        rows = []

        for y, m in months:
            s = iv.season_summary(data, key, y, m, today)
            rows.append([f"{y}.{m:02d}", f"{s['ret']:+.2f}%", wallet.short_won(s["equity"])])

        md(ui.frag(ui.section("지난 시즌 수익률", "🗂")))
        md(ui.frag(ui.data_table(["시즌", "수익률", "최종 자산"], rows)))
        st.caption("주식을 들고 있던 달은 그 달 마지막 거래일 종가로 정산한 값이에요.")


# ---------------------------------------------------------------
# 업적 · 꾸미기 (내 통계)
# ---------------------------------------------------------------

def render_customize(data, nick, values):
    key = store.nick_key(nick)
    have = skins.owned(data, key)
    skin_now, title_now = skins.equipped(data, key)
    hue = ui.hue_of(nick)
    face = ui.face_of(nick)

    md(ui.frag(ui.section("꾸미기", "🎨")))
    md(
        f'<div class="ar-shopcard on"><div class="top">{skins.preview_avatar(face, hue, skin_now, 56)}'
        f'<div><div class="nm">{ui.esc(nick)}{skins.title_badge(nick)}</div>'
        f'<div class="cd">스킨 {skins.SKINS[skin_now]["name"]} · 칭호 {skins.TITLES[title_now]["name"]}</div></div></div></div>'
    )

    skin_options = [i for i in skins.SKINS if i in have]
    title_options = [i for i in skins.TITLES if i in have]

    pick_skin = st.selectbox("스킨", skin_options, index=skin_options.index(skin_now), format_func=lambda i: skins.SKINS[i]["name"], key="ar_pick_skin")
    pick_title = st.selectbox("칭호", title_options, index=title_options.index(title_now), format_func=lambda i: skins.TITLES[i]["name"], key="ar_pick_title")

    if st.button("꾸미기 적용", key="ar_apply_look", use_container_width=True, type="primary"):
        problem = _equip(nick, pick_skin, "skin") or _equip(nick, pick_title, "title")

        if problem:
            st.error(problem)
        else:
            st.rerun()

    st.caption("더 많은 스킨과 칭호는 '🛒 상점' 탭에서 살 수 있어요.")

    md(ui.frag(ui.section("업적", "🎖")))
    earned = skins.achieved(values)
    out = []

    for aid, (name, desc, metric, goal) in skins.ACHIEVEMENTS.items():
        now = values.get(metric, 0)
        ratio = min(1.0, now / goal)
        done = aid in earned or aid in set(skins.entry(data, key).get("earned") or [])
        rewards = " · ".join(skins.reward_names(aid))
        shown = f"{wallet.short_won(now)} / {wallet.short_won(goal)}" if metric == "peak" else f"{now} / {goal}"
        out.append(
            f'<div class="ar-ach{" done" if done else ""}"><div class="h"><b>{"✅ " if done else "🔒 "}{ui.esc(name)}</b>'
            f'<span>{"달성" if done else shown}</span></div><div class="d">{ui.esc(desc)}</div>'
            f'<div class="r">보상 · {ui.esc(rewards)}</div><div class="pb"><i style="width:{100 if done else ratio * 100:.0f}%"></i></div></div>'
        )

    md("".join(out))
    st.caption("업적은 한 번 달성하면 영구히 유지돼요. 점수(LP)와 계좌 최고액은 지금까지 도달한 최고 기록 기준이에요.")


# ---------------------------------------------------------------
# 상점
# ---------------------------------------------------------------

def _item_cards(data, nick, kind, today, account, cash):
    key = store.nick_key(nick)
    catalog = skins.SKINS if kind == "skin" else skins.TITLES
    have = skins.owned(data, key)
    skin_now, title_now = skins.equipped(data, key)
    current = skin_now if kind == "skin" else title_now
    hue, face = ui.hue_of(nick), ui.face_of(nick)

    for item_id, item in catalog.items():
        if item_id in ("basic", "none"):
            continue

        mine = item_id in have
        on = mine and current == item_id
        color = skins.RARITY_COLOR.get(item.get("rarity", "업적"), "#9aa4b5")

        if kind == "skin":
            thumb = skins.preview_avatar(face, hue, item_id, 52)
            tag = f'<div class="rr" style="color:{color}">{item["rarity"]}</div>'
        else:
            thumb = ""
            tag = ""

        label = item["name"] if kind == "skin" else (
            f'<span class="ar-ttl" style="color:{item["color"]};border-color:{item["color"]}66;font-size:13px;margin-left:0">{ui.esc(item["name"])}</span>'
        )

        md(
            f'<div class="ar-shopcard{" on" if on else ""}"><div class="top">{thumb}<div><div class="nm">{label}</div>{tag}'
            f'<div class="cd">{ui.esc(skins.condition_text(item))}</div></div></div></div>'
        )

        if mine:
            if on:
                st.button("장착 중", key=f"shop_{kind}_{item_id}", disabled=True, use_container_width=True)
            elif st.button("장착하기", key=f"shop_{kind}_{item_id}", use_container_width=True):
                problem = _equip(nick, item_id, kind)

                if problem:
                    st.error(problem)
                else:
                    st.rerun()
        elif item["price"] > 0:
            can = cash >= item["price"]

            if st.button(
                f"{wallet.short_won(item['price'])}에 구매", key=f"shop_{kind}_{item_id}", type="primary" if can else "secondary",
                disabled=not can, use_container_width=True,
            ):
                problem = _buy(nick, item_id, kind, today)

                if problem:
                    st.error(problem)
                else:
                    st.toast(f"{item['name']} 구매 완료!")
                    st.rerun()
        else:
            st.button("업적으로 해방", key=f"shop_{kind}_{item_id}", disabled=True, use_container_width=True)


def render_shop(data, nick, today):
    if not nick:
        st.info("로그인하면 상점을 이용할 수 있어요. (상단 로그인 · 닉네임 등록)")
        return

    key = store.nick_key(nick)
    account = wallet.current_account(data, key, today)
    cash = inv.cash_of(data, key, today.year, today.month)

    wanted = [(fid, label) for fid, label in (("invest", "📈 주식 투자"), ("lotto", "🎟 로또"), ("skins", "🎨 스킨"), ("titles", "🏷 칭호")) if flags.on(data, fid)]

    if not wanted:
        st.info("지금은 열려 있는 상점 기능이 없어요. (관리자가 잠시 닫아 두었어요)")

        return

    made = dict(zip([w[0] for w in wanted], st.tabs([w[1] for w in wanted])))
    tab_invest, tab_lotto, tab_skin, tab_title = made.get("invest"), made.get("lotto"), made.get("skins"), made.get("titles")

    if tab_invest is not None:
        with tab_invest:
            iv.render_invest(data, nick, today)

    if tab_lotto is not None:
        with tab_lotto:
            try:
                import arena_lotto

                arena_lotto.render(data, nick)
            except Exception as error:
                st.error(f"로또를 불러오지 못했어요: {str(error)[:120]}")

    def wallet_card():
        md(ui.frag(ui.section("상점", "🛒")))
        md(
            f'<div class="ar-wal"><div class="k">사용할 수 있는 현금</div>'
            f'<div class="v {_tone(cash - wallet.START)}">{wallet.won(cash)}</div>'
            f'<div class="s">구매하면 현금에서 빠지고, 이번 시즌 수익률에도 반영돼요. 사 둔 스킨·칭호는 다음 시즌에도 유지돼요.</div></div>'
        )

    if tab_skin is not None:
        with tab_skin:
            wallet_card()
            _item_cards(data, nick, "skin", today, account, cash)

    if tab_title is not None:
        with tab_title:
            wallet_card()
            _item_cards(data, nick, "title", today, account, cash)


# ---------------------------------------------------------------
# 수익률 순위 (랭킹 탭)
# ---------------------------------------------------------------

def render_money_board(data, nick, today):
    months = sorted({d[:7] for d, rec in data["rounds"].items() if rec.get("state") == "judged"} | {f"{today.year:04d}-{today.month:02d}"}, reverse=True)
    chosen = st.selectbox(
        "시즌", months, key="ar_money_month",
        format_func=lambda m: f"{m[:4]}년 {int(m[5:])}월" + (" (진행 중)" if m == f"{today.year:04d}-{today.month:02d}" else " (종료)"),
    )
    rows = iv.board_rows(data, int(chosen[:4]), int(chosen[5:]), today)

    if not rows:
        md(ui.frag(f'<div class="ar-empty">아직 {int(chosen[5:])}월에 판정된 투자 기록이 없어요.</div>'))
        return

    entries = [
        {"nick": r["nick"], "big": f"{r['ret']:+.1f}", "unit": "%", "label": "수익률", "small": wallet.short_won(r["balance"])}
        for r in rows[:3]
    ]
    md(ui.frag(ui.podium(entries)))

    table_rows = [
        {"nick": r["nick"], "cells": [f"{r['ret']:+.2f}%", wallet.short_won(r["pnl"], sign=True), wallet.short_won(r["balance"])],
         "tone": ["g" if r["ret"] > 0 else "x" if r["ret"] < 0 else None, None, None]}
        for r in rows
    ]
    md(ui.frag(ui.top_table(f"{int(chosen[5:])}월 시즌 수익률", "주식 평가·상점 사용 포함", ["순위", "닉네임", "수익률", "손익", "잔고"], table_rows, nick)))
    st.caption("대결 하나당 100만원을 내가 고른 종목에 넣은 것으로 계산해요. 시즌(월)이 끝나면 이 순위가 최종 수익률이에요.")
