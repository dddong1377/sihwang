"""모의 계좌 화면(증권사 HTS 스타일). 값은 모두 html.escape 후 HTML로 그립니다. 한국 증시 관례: 상승·매수=빨강, 하락·매도=파랑."""

import html

import numpy as np

CSS = """
<style>
.qx{--bg:#10141b;--panel:#171c25;--line:#262d3a;--tx:#e8ebf1;--sub:#9aa4b5;--mut:#6b7688;--up:#ff5a5f;--dn:#4f8cff;
 font-family:'Pretendard','Noto Sans KR',system-ui,sans-serif;color:var(--tx);font-variant-numeric:tabular-nums}
.qx *{box-sizing:border-box}
.qx .up{color:var(--up)}.qx .dn{color:var(--dn)}.qx .fl{color:var(--sub)}
.qx-head{background:var(--bg);border:1px solid var(--line);border-radius:12px;padding:16px 20px 8px;margin:4px 0 12px}
.qx-top{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}
.qx-acct{font-size:13px;color:var(--sub)}
.qx-acct b{color:var(--tx);font-size:15px;font-weight:600;margin-right:8px}
.qx-tag{display:inline-block;border:1px solid var(--line);border-radius:4px;padding:1px 7px;font-size:11px;color:var(--sub);margin-left:4px}
.qx-asof{font-size:12px;color:var(--mut)}
.qx-total{display:flex;align-items:baseline;gap:14px;flex-wrap:wrap;margin:10px 0 14px}
.qx-total .lbl{font-size:12px;color:var(--sub)}
.qx-total .big{font-size:34px;font-weight:600;letter-spacing:-.01em;line-height:1.1}
.qx-total .chg{font-size:15px;font-weight:500}
.qx-kpi{display:grid;grid-template-columns:repeat(6,1fr);border-top:1px solid var(--line)}
.qx-kpi div{padding:10px 12px 10px 0;min-width:0}
.qx-kpi span{display:block;font-size:11px;color:var(--mut);margin-bottom:3px}
.qx-kpi b{font-size:15px;font-weight:500;white-space:nowrap}
.qx-wrap{background:var(--bg);border:1px solid var(--line);border-radius:12px;overflow:auto;max-height:520px}
.qx-tbl{width:100%;border-collapse:collapse;font-size:13px;min-width:640px}
.qx-tbl th{position:sticky;top:0;background:var(--panel);color:var(--sub);font-weight:500;font-size:12px;text-align:right;padding:9px 12px;border-bottom:1px solid var(--line);white-space:nowrap}
.qx-tbl td{color:var(--tx);text-align:right;padding:9px 12px;border-bottom:1px solid #1c222d;white-space:nowrap}
.qx-tbl th:first-child,.qx-tbl td:first-child{text-align:left}
.qx-tbl tr:hover td{background:#1a212c}
.qx-tbl tr.me td{background:#1b2535}
.qx-tbl tfoot td{background:var(--panel);font-weight:600;border-top:1px solid var(--line);border-bottom:0}
.qx-sym small{display:block;color:var(--mut);font-size:11px;margin-top:1px}
.qx-side{display:inline-block;min-width:34px;text-align:center;border-radius:4px;padding:1px 6px;font-size:12px;font-weight:600}
.qx-side.buy{background:rgba(255,90,95,.14);color:var(--up)}.qx-side.sell{background:rgba(79,140,255,.14);color:var(--dn)}
.qx-bar{display:inline-block;width:56px;height:4px;background:#232a37;border-radius:2px;vertical-align:middle;margin-left:8px;overflow:hidden}
.qx-bar i{display:block;height:100%;border-radius:2px}
.qx-rank{display:inline-block;width:22px;text-align:center;color:var(--sub);font-weight:600}
.qx-rank.t{color:#e8c25a}
.qx-empty{padding:28px 16px;text-align:center;color:var(--mut);font-size:13px}
.qx-note{font-size:12px;color:var(--mut);margin:8px 2px 0}
@media(max-width:720px){.qx-kpi{grid-template-columns:repeat(3,1fr)}.qx-total .big{font-size:28px}}
</style>
"""


def e(x):
    return html.escape(str(x))


def cls(x):
    return "fl" if x is None or x == 0 or (isinstance(x, float) and np.isnan(x)) else ("up" if x > 0 else "dn")


def num(x):
    return f"{x:,.0f}"


def signed(x):
    return f"{x:+,.0f}"


def pct(x, d=2):
    return "-" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x * 100:+.{d}f}%"


def tri(x):
    return "" if not x else ("▲ " if x > 0 else "▼ ")


def header(name, strategy_label, created, last_date, total, cash0, cash, stock, mdd, demo=False):
    pnl = total - cash0
    ret = total / cash0 - 1
    weight = stock / total if total else 0
    c = cls(pnl)
    tag = '<span class="qx-tag">가상 데이터</span>' if demo else ""
    return (
        f'<div class="qx"><div class="qx-head"><div class="qx-top">'
        f'<div class="qx-acct"><b>{e(name)}</b>{e(strategy_label)}{tag}</div>'
        f'<div class="qx-asof">개설 {e(created)} · 기준일 {e(last_date)} 종가</div></div>'
        f'<div class="qx-total"><span class="lbl">총 평가금액</span><span class="big">{num(total)}<small style="font-size:16px;color:var(--sub)"> 원</small></span>'
        f'<span class="chg {c}">{tri(pnl)}{num(abs(pnl))} ({pct(ret)})</span></div>'
        f'<div class="qx-kpi">'
        f'<div><span>시작 자금</span><b>{num(cash0)}</b></div>'
        f'<div><span>예수금(현금)</span><b>{num(cash)}</b></div>'
        f'<div><span>주식 평가</span><b>{num(stock)}</b></div>'
        f'<div><span>평가손익</span><b class="{c}">{signed(pnl)}</b></div>'
        f'<div><span>투자 비중</span><b>{weight * 100:.1f}%</b></div>'
        f'<div><span>최대낙폭(MDD)</span><b class="{cls(mdd)}">{pct(mdd, 1)}</b></div>'
        f'</div></div></div>'
    )


def holdings_table(rows, cash, total):
    """rows: dict(name, code, qty, avg, price, prev, value)"""

    if not rows:
        return f'<div class="qx"><div class="qx-wrap"><div class="qx-empty">보유 종목이 없습니다 · 예수금 {num(cash)}원</div></div></div>'

    body = []
    sum_pnl = sum_cost = 0.0

    for r in sorted(rows, key=lambda r: -r["value"]):
        cost = r["avg"] * r["qty"]
        pnl = r["value"] - cost
        sum_pnl += pnl
        sum_cost += cost
        day = (r["price"] / r["prev"] - 1) if r.get("prev") else None
        w = r["value"] / total if total else 0
        color = "var(--up)" if pnl >= 0 else "var(--dn)"
        body.append(
            f'<tr><td class="qx-sym">{e(r["name"])}<small>{e(r["code"])}</small></td>'
            f'<td>{num(r["qty"])}</td><td>{num(r["avg"])}</td>'
            f'<td class="{cls(day)}">{num(r["price"])}</td>'
            f'<td class="{cls(day)}">{tri(day)}{pct(day) if day is not None else "-"}</td>'
            f'<td>{num(r["value"])}</td>'
            f'<td class="{cls(pnl)}">{signed(pnl)}</td>'
            f'<td class="{cls(pnl)}">{pct(pnl / cost if cost else None)}</td>'
            f'<td>{w * 100:.1f}%<span class="qx-bar"><i style="width:{min(w * 100, 100):.0f}%;background:{color}"></i></span></td></tr>'
        )

    foot = (
        f'<tfoot><tr><td>합계</td><td></td><td></td><td></td><td></td><td>{num(sum(r["value"] for r in rows))}</td>'
        f'<td class="{cls(sum_pnl)}">{signed(sum_pnl)}</td><td class="{cls(sum_pnl)}">{pct(sum_pnl / sum_cost if sum_cost else None)}</td>'
        f'<td>예수금 {num(cash)}</td></tr></tfoot>'
    )

    return (
        '<div class="qx"><div class="qx-wrap"><table class="qx-tbl"><thead><tr><th>종목</th><th>보유수량</th><th>평균단가</th><th>현재가</th>'
        '<th>전일대비</th><th>평가금액</th><th>평가손익</th><th>수익률</th><th>비중</th></tr></thead><tbody>'
        + "".join(body) + "</tbody>" + foot + "</table></div></div>"
    )


def trades_table(trades, name_of, limit=100):
    if not trades:
        return '<div class="qx"><div class="qx-wrap"><div class="qx-empty">아직 체결 내역이 없습니다</div></div></div>'

    body = []

    for t in reversed(trades[-limit:]):
        buy = t["side"] == "BUY"
        amount = t["qty"] * t["price"]
        pnl = "" if buy else f'<span class="{cls(t["pnl"])}">{signed(t["pnl"])}</span>'
        ret = "" if buy else f'<span class="{cls(t["ret"])}">{pct(t["ret"])}</span>'
        body.append(
            f'<tr><td>{e(t["date"])}</td><td class="qx-sym" style="text-align:left">{e(name_of(t["symbol"]))}</td>'
            f'<td><span class="qx-side {"buy" if buy else "sell"}">{"매수" if buy else "매도"}</span></td>'
            f'<td>{num(t["qty"])}</td><td>{num(t["price"])}</td><td>{num(amount)}</td><td>{num(t["cost"])}</td><td>{pnl}</td><td>{ret}</td></tr>'
        )

    return (
        '<div class="qx"><div class="qx-wrap"><table class="qx-tbl"><thead><tr><th>체결일</th><th style="text-align:left">종목</th><th>구분</th>'
        '<th>수량</th><th>체결가</th><th>체결금액</th><th>수수료+세금</th><th>실현손익</th><th>수익률</th></tr></thead><tbody>'
        + "".join(body) + "</tbody></table></div></div>"
    )


def orders_table(orders, name_of, note):
    """orders: list of (symbol, side, qty, ref_price)"""

    if not orders:
        return f'<div class="qx"><div class="qx-wrap"><div class="qx-empty">{e(note)}</div></div></div>'

    body = []

    for sym, side, qty, price in orders:
        buy = side == "BUY"
        body.append(
            f'<tr><td class="qx-sym">{e(name_of(sym))}<small>{e(sym)}</small></td>'
            f'<td><span class="qx-side {"buy" if buy else "sell"}">{"매수" if buy else "매도"}</span></td>'
            f'<td>{num(qty)}</td><td>{num(price)}</td><td>{num(qty * price)}</td></tr>'
        )

    return (
        '<div class="qx"><div class="qx-wrap"><table class="qx-tbl"><thead><tr><th>종목</th><th>구분</th><th>예정수량</th>'
        '<th>기준가(최근 종가)</th><th>예정금액</th></tr></thead><tbody>' + "".join(body) + "</tbody></table></div>"
        f'<div class="qx-note">{e(note)}</div></div>'
    )


def board_table(rows, selected):
    """rows: list of dict(rank,name,strategy,cash0,total,ret,mdd,trades) 이미 정렬됨"""

    top = max((abs(r["ret"]) for r in rows), default=0) or 1
    body = []

    for r in rows:
        w = abs(r["ret"]) / top * 100
        color = "var(--up)" if r["ret"] >= 0 else "var(--dn)"
        medal = " t" if r["rank"] <= 3 else ""
        me = ' class="me"' if r["name"] == selected else ""
        body.append(
            f'<tr{me}><td><span class="qx-rank{medal}">{r["rank"]}</span>{e(r["name"])}</td><td style="text-align:left;color:var(--sub)">{e(r["strategy"])}</td>'
            f'<td>{num(r["cash0"])}</td><td>{num(r["total"])}</td>'
            f'<td class="{cls(r["ret"])}">{pct(r["ret"])}<span class="qx-bar"><i style="width:{w:.0f}%;background:{color}"></i></span></td>'
            f'<td class="{cls(r["mdd"])}">{pct(r["mdd"], 1)}</td><td>{r["trades"]}</td></tr>'
        )

    return (
        '<div class="qx"><div class="qx-wrap"><table class="qx-tbl"><thead><tr><th>순위 · 참가자</th><th style="text-align:left">전략</th>'
        '<th>시작 자금</th><th>평가금액</th><th>수익률</th><th>MDD</th><th>체결</th></tr></thead><tbody>'
        + "".join(body) + "</tbody></table></div></div>"
    )
