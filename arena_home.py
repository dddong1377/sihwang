"""홈 탭: 오늘 요약 · 이번 주 순위(7일/30일) · 최근 활동 + 가이드 · 개인정보 처리방침 보기."""

import datetime
from zoneinfo import ZoneInfo

import streamlit as st

import arena_guide as guide
import arena_logic as logic
import arena_ui as ui

KST = ZoneInfo("Asia/Seoul")
KIND = {"daily": "일일", "weekly": "주간"}


def _md(html):
    st.markdown(html, unsafe_allow_html=True)


def _hit_rate(data, day):
    rec = (data.get("rounds") or {}).get(day) or {}
    hits = total = 0

    for key, pick in ((data.get("picks") or {}).get(day) or {}).items():
        for i, choice in enumerate(pick.get("choices") or []):
            if choice not in ("a", "b") or i >= len(rec.get("results") or []):
                continue

            win = rec["results"][i].get("winner")

            if win in ("a", "b"):
                total += 1
                hits += int(choice == win)

    return (hits / total * 100) if total else None


def _delta(now_v, prev_v, unit=""):
    if now_v is None or prev_v is None:
        return ""

    diff = now_v - prev_v

    if abs(diff) < 0.05:
        return "직전과 같음"

    return f"직전 대비 {diff:+.1f}{unit}" if isinstance(diff, float) else f"직전 대비 {diff:+d}{unit}"


def _ago(iso, now):
    try:
        at = datetime.datetime.fromisoformat(iso)

        if at.tzinfo is None:
            at = at.replace(tzinfo=KST)

        sec = max(0, int((now - at).total_seconds()))
    except Exception:
        return ""

    if sec < 60:
        return "방금"

    if sec < 3600:
        return f"{sec // 60}분 전"

    if sec < 86400:
        return f"{sec // 3600}시간 전"

    return f"{sec // 86400}일 전"


def _stats_html(data, now):
    today = now.date().isoformat()
    rounds = data.get("rounds") or {}
    picks = data.get("picks") or {}
    users = data.get("users") or {}

    days = sorted(d for d, r in rounds.items() if r.get("state") == "judged")
    last = days[-1] if days else None
    before = days[-2] if len(days) > 1 else None

    rate_last = _hit_rate(data, last) if last else None
    rate_before = _hit_rate(data, before) if before else None

    part_last = len(picks.get(last) or {}) if last else None
    part_before = len(picks.get(before) or {}) if before else None
    today_part = len(picks.get(today) or {})

    box = data.get("lotto") or {}
    ents = box.get("entries") or {}
    lotto_open = sum(len(v) for k, v in ents.items() if k not in (box.get("draws") or {}))

    week_ago = (now - datetime.timedelta(days=7)).isoformat()
    new_users = sum(1 for u in users.values() if str(u.get("created") or "") >= week_ago)

    return ui.stat_cards([
        {"k": "오늘 참여", "v": f"{today_part}", "unit": "명", "s": f"전체 가입자 {len(users)}명"},
        {"k": "최근 판정 참여", "v": "-" if part_last is None else f"{part_last}", "unit": "" if part_last is None else "명",
         "s": _delta(part_last, part_before, "명") or (last or "아직 없음")},
        {"k": "최근 판정 적중률", "v": "-" if rate_last is None else f"{rate_last:.1f}", "unit": "" if rate_last is None else "%",
         "s": _delta(rate_last, rate_before, "%p") or (last or "아직 없음")},
        {"k": "추첨 대기 로또", "v": f"{lotto_open}", "unit": "장", "s": f"최근 7일 신규 가입 {new_users}명"},
    ])


def _rank_html(data, nick, days):
    now = datetime.datetime.now(KST)
    since = (now.date() - datetime.timedelta(days=days)).isoformat()
    minimum = logic.MIN_RANKED["week" if days <= 7 else "month"]
    stats = logic.user_stats(data, since=since)
    ranked, waiting = logic.ranking(stats, minimum)

    rows = [
        {"nick": r["nick"], "cells": [f'{r["hits"]}/{r["total"]}', f'{r["rate"] * 100:.0f}%', f'{r["score"] * 100:.1f}']}
        for r in ranked[:10]
    ]
    sub = f"최근 {days}일 · 판정 {minimum}개 이상"

    if not rows and waiting:
        sub += f" · 집계 중 {len(waiting)}명"

    return ui.top_table("이번 주 순위" if days <= 7 else "최근 30일 순위", sub, ["순위", "닉네임", "적중", "적중률", "점수"], rows, mine=nick)


def _lotto_html(data, days, now):
    since = (now.date() - datetime.timedelta(days=days)).isoformat()
    won = {}

    for ek, draw in ((data.get("lotto") or {}).get("draws") or {}).items():
        if ek.split(":", 1)[-1] < since:
            continue

        for w in draw.get("winners") or []:
            row = won.setdefault(w["key"], {"nick": w.get("nick", ""), "n": 0, "prize": 0})
            row["n"] += 1
            row["prize"] += int(w.get("prize") or 0)

    top = sorted(won.values(), key=lambda r: (-r["prize"], r["nick"]))[:5]
    rows = [{"nick": r["nick"], "cells": [f'{r["n"]}회', f'{r["prize"]:,}원']} for r in top]

    return ui.top_table("로또 당첨 순위", f"MTNW 로또 · 최근 {days}일", ["순위", "닉네임", "당첨", "상금"], rows)


def _feed_html(data, now):
    items = []
    box = data.get("lotto") or {}

    for ek, draw in (box.get("draws") or {}).items():
        kind, rid = ek.split(":", 1)
        ws = draw.get("winners") or []
        names = ", ".join(w.get("nick", "") for w in ws[:3])
        text = f'{KIND.get(kind, kind)} 로또 {rid[5:].replace("-", "/")} 추첨 · ' + (f"당첨 {len(ws)}명 ({names}{' 외' if len(ws) > 3 else ''})" if ws else "당첨자 없음")
        items.append((draw.get("at") or "", "🎟", text))

    for u in (data.get("users") or {}).values():
        items.append((u.get("created") or "", "👋", f'{u.get("nick", "")} 님이 합류했어요'))

    for key, entry in (data.get("shop") or {}).items():
        nick = ((data.get("users") or {}).get(key) or {}).get("nick", "")

        for adj in (entry.get("adjust") or [])[-5:]:
            note = str(adj.get("note") or "")

            if nick and int(adj.get("amount") or 0) >= 1_000_000 and "로또" in note:
                items.append((adj.get("at") or "", "💰", f'{nick} 님 {note} +{int(adj["amount"]):,}원'))

    items = [i for i in items if i[0]]
    items.sort(key=lambda i: i[0], reverse=True)
    rows = "".join(
        f'<div class="gh-qa" style="display:flex;gap:10px;align-items:center"><span>{ic}</span><span style="flex:1;color:#e8ddd4;font-size:13.5px">{ui.esc(t)}</span><span style="color:#8d8077;font-size:12px;white-space:nowrap">{_ago(at, now)}</span></div>'
        for at, ic, t in items[:8]
    ) or '<div class="ar-empty">아직 올라온 활동이 없습니다.</div>'

    return ui.section("방금 올라온 활동", "⚡") + rows


def render(data, nick):
    try:
        import arena_a11y

        st.markdown(arena_a11y.CSS, unsafe_allow_html=True)
    except Exception:
        pass

    view = st.radio("홈 화면", ["🏠 대시보드", "📰 지면", "📚 용어 사전", "🧮 계산기", "🃏 포커", "📖 가이드", "🔒 개인정보 처리방침"], horizontal=True, key="home_view", label_visibility="collapsed")

    if view.startswith("📰"):
        import arena_paper

        arena_paper.render(data, nick)
        return

    if view.startswith(("📚", "🧮")):
        import arena_tools

        arena_tools.render_glossary() if view.startswith("📚") else arena_tools.render_calc()
        return

    if view.startswith("🃏"):
        import arena_play

        arena_play.render(data, nick)
        return

    if view != "🏠 대시보드":
        guide.render("privacy" if "개인정보" in view else "guide")
        return

    st.markdown(guide.CSS, unsafe_allow_html=True)
    now = datetime.datetime.now(KST)
    _md(ui.frag(ui.section(f"오늘 · {now.month}월 {now.day}일", "📊") + _stats_html(data, now)))

    days = 7 if st.radio("순위 기간", ["7일", "30일"], horizontal=True, key="home_days", label_visibility="collapsed") == "7일" else 30
    _md(ui.frag(_rank_html(data, nick, days) + _lotto_html(data, days, now)))
    _md(ui.frag(_feed_html(data, now)))
