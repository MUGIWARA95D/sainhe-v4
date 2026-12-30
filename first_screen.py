"""The first screen of the Dashboard (26 Dec 2026, chosen by the owner): its seven sections, one published figure each.
Nothing is computed twice: every figure is taken from the data of the section it leads to, with the days it covers.
A section without a figure says N/D and why. Shown by templates/partials/_today.html; test: tests/test_first_screen.py."""
from datetime import datetime
from zoneinfo import ZoneInfo

from config import ERP_THRESHOLDS, NEWS_DAY_ZONE


def _day(iso):
    d = datetime.strptime(iso[:10], "%Y-%m-%d")
    return f"{d.day} {d:%b}"


def _span(days):
    """« 24 Dec », « 23–25 Dec » or « 30 Dec – 2 Jan »"""
    days = sorted({d[:10] for d in days if d})
    if not days:
        return ""
    a, b = _day(days[0]), _day(days[-1])
    return b if a == b else f"{a.split()[0]}–{b}" if days[0][:7] == days[-1][:7] else f"{a} – {b}"


def _pct(x, sign=True):
    v = round(x * 100, 2)
    return f"{'−' if v < 0 else '+' if sign and v > 0 else ''}{abs(v):.2f}%"


def _macro(d):
    e = d.get("erp") or {}
    v, lo, hi = e.get("valeur"), ERP_THRESHOLDS["expensive"], ERP_THRESHOLDS["attractive"]
    if v is None:
        return None, "yield gap: a source gave no figure", ""
    where = f"under the {lo:.0%} mark" if v < lo else f"above the {hi:.0%} mark" if v >= hi else f"between {lo:.0%} and {hi:.0%}"
    read = _span([e.get("pe_read_at"), d.get("ts")])     # it joins the P/E and the 10-year bond: the days they were read, as on its card
    return _pct(v, sign=False), f"yield gap, {where}", f"read {read}" if read else ""


def _indices(d):
    x = next((i for i in (d.get("par_region") or {}).get("USA", []) if i["ticker"] == "^GSPC"), {})
    if x.get("chg_pct") is None:
        return None, "S&P 500: no daily change read", ""
    return f"S&P 500 {_pct(x['chg_pct'])}", "last close, against the one before", x.get("change_days") or ""


def _news(d):
    n, first = d.get("total") or 0, next(iter((d.get("map") or {}).get("headlines") or []), None)
    if not n or not first:
        return "No headline yet", "the day starts at midnight in Paris", ""
    paris = datetime.fromisoformat(first["ts_pub"].replace("Z", "+00:00")).astimezone(ZoneInfo(NEWS_DAY_ZONE)).isoformat()     # « today » would be wrong on a page read after midnight
    return first["titre"], f"{first['source']} · {n} on {_day(paris)}", ""


def _valuation(d):
    got = [(s["nom"], r) for s in d.get("secteurs") or [] for r in [(s.get("regions") or {}).get("MONDE")] if r and r.get("chg_pct") is not None]
    if not got:
        return None, "no daily change read for the sectors", ""
    name, r = max(got, key=lambda x: abs(x[1]["chg_pct"]))
    up = sum(round(x["chg_pct"] * 100, 2) > 0 for _, x in got)
    return f"{name} {_pct(r['chg_pct'])}", f"widest move, {up} of {len(got)} up", (d.get("change_days") or {}).get(r["ticker"]) or ""


def _rotation(d, dates):
    b = d.get("breadth") or {}
    if not b.get("count_total"):
        return None, "no 200-day average read", ""
    return f"{b['count_above']} of {b['count_total']}", "funds above their 200-day average", _span((dates or {}).values())


def _portfolio(d):
    t = d.get("tickers") or []
    if not any(x.get("above_dma200") is not None for x in t):
        return None, "no 200-day average read", ""
    return f"{sum(x.get('above_dma200') == 1 for x in t)} of {len(t)}", "above their 200-day average", _span(x.get("price_date") for x in t if not x.get("price_stale"))


def _ownership(m):
    c = m.get("companies") or []
    return (f"{len(c)} companies", "and what each one owns", f"read {_span([max(x['read_on'] for x in c)])}") if c else (None, "the map could not be read", "")


def rows(data, ownership, nav):
    """data: box id → its data · ownership: data/ownership_map.json · nav: the sections of the Dashboard, as in the menu"""
    sectors = data("box_04_sectors")
    got = {"#nav-macro": _macro(data("box_01_macro")), "#nav-indices": _indices(data("box_02_indices")), "#nav-news": _news(data("box_03_news")),
           "#nav-sectors": _valuation(sectors), "#nav-rotation": _rotation(data("box_05_rotation"), sectors.get("price_dates")),
           "#nav-portfolio": _portfolio(data("box_06_portfolio")), "#nav-ownership": _ownership(ownership)}
    return [{"href": n["href"], "name": n["label"], "figure": f or "N/D", "says": s, "days": d, "words": n["href"] == "#nav-news"} for n in nav if n["href"] in got for f, s, d in [got[n["href"]]]]
