"""기관 포트폴리오(미국 SEC 13F). 분기 말 기준 보유 현황이 사후에 공개되는 자료라 실시간 매매 내역이 아니에요.
SEC 공개 주소(data.sec.gov / www.sec.gov)만 쓰고, 안 열리면 빈 값을 돌려줘요."""

import re
import xml.etree.ElementTree as ET

import requests

_HEAD = {"User-Agent": "MTNW-sihwang research tool (sihwang@users.noreply.github.com)", "Accept-Encoding": "gzip, deflate"}

INSTITUTIONS = {
    "BlackRock": 1364742, "Vanguard Group": 102909, "Berkshire Hathaway": 1067983, "Bridgewater Associates": 1350694,
    "ARK Investment Management": 1697748, "State Street": 93751, "Citadel Advisors": 1423053, "Renaissance Technologies": 1037389,
}


def _get(url, as_json=True, timeout=40):
    r = requests.get(url, headers=_HEAD, timeout=timeout)
    r.raise_for_status()

    return r.json() if as_json else r.content


def _latest_filings(cik, n=2):
    sub = _get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json")
    rec = sub["filings"]["recent"]
    out = []

    for i, form in enumerate(rec["form"]):
        if form == "13F-HR":
            out.append({"acc": rec["accessionNumber"][i], "filed": rec["filingDate"][i], "period": rec["reportDate"][i]})

        if len(out) >= n:
            break

    return out


def _holdings(cik, acc):
    """{cusip: {name, value(달러), shares}} 콜·풋 옵션은 빼요."""

    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}"
    items = _get(f"{base}/index.json")["directory"]["item"]
    names = [i["name"] for i in items if i["name"].lower().endswith(".xml") and "primary_doc" not in i["name"].lower()]

    if not names:
        return {}

    names.sort(key=lambda n: ("infotable" not in n.lower(), n))
    root = ET.fromstring(_get(f"{base}/{names[0]}", as_json=False))
    out = {}

    for node in root.iter():
        if not node.tag.lower().endswith("infotable"):
            continue

        f = {re.sub(r"^\{.*\}", "", c.tag).lower(): c for c in node.iter()}

        try:
            if "putcall" in f and (f["putcall"].text or "").strip():
                continue

            key = (f["cusip"].text or "").strip()
            d = out.setdefault(key, {"name": (f["nameofissuer"].text or "").strip(), "value": 0.0, "shares": 0.0})
            d["value"] += float(f["value"].text)
            d["shares"] += float(f["sshprnamt"].text)
        except Exception:
            continue

    return out


def portfolio(cik):
    """{period, filed, total, count, top10, rows:[{name, weight, value, shares, change}], prev_period} 못 받으면 None."""

    try:
        filings = _latest_filings(cik)

        if not filings:
            return None

        cur = _holdings(cik, filings[0]["acc"])
        prev = _holdings(cik, filings[1]["acc"]) if len(filings) > 1 else {}
    except Exception:
        return None

    if not cur:
        return None

    total = sum(h["value"] for h in cur.values()) or 1.0
    rows = sorted(cur.items(), key=lambda kv: kv[1]["value"], reverse=True)
    top = [
        {"name": h["name"], "weight": h["value"] / total * 100, "value": h["value"], "shares": h["shares"],
         "change": (h["shares"] - prev[k]["shares"]) if k in prev else None}
        for k, h in rows[:15]
    ]

    return {
        "period": filings[0]["period"], "filed": filings[0]["filed"], "total": total, "count": len(cur),
        "top10": sum(h["value"] for _, h in rows[:10]) / total * 100, "rows": top,
        "prev_period": filings[1]["period"] if len(filings) > 1 else "",
    }
