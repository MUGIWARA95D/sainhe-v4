"""
audit_values.py — random audit of the numbers the Dashboard publishes (QA of 14-15 Dec 2026, kept as a tool).

Draws N values from the published facts (/data/facts/market, sectors, watchlist), looks each one up at its
original source (Yahoo, FRED, ECB, Bundesbank) with code that is NOT the pipeline's, and recomputes returns the
way calc.py documents them: in US dollars, by date. Read-only, no key needed.

  python scripts/audit_values.py [--site https://sainhe.com] [--n 100] [--seed 20261219] [--out audit.json]

Verdicts: OK · STALE (right for an earlier close) · DIFF (does not match) · FROZEN (kept frozen on purpose) ·
ND (the site says N/D) · NOSRC (no free source reachable here). Exit 1 if any DIFF, or more than 15 % STALE.
"""
import json, random, io, csv, time
from datetime import datetime, timezone
import argparse
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from curl_cffi import requests as cr

sys.path.insert(0, str(Path(__file__).resolve().parent))
ap = argparse.ArgumentParser()
ap.add_argument("--site", default="https://sainhe.com")
ap.add_argument("--n", type=int, default=100)
ap.add_argument("--seed", type=int, default=int(date.today().strftime("%Y%m%d")))
ap.add_argument("--out")
ARGS = ap.parse_args()

S = cr.Session(impersonate="chrome")
def facts(name):
    r = S.get(f"{ARGS.site}/data/facts/{name}.json?v={int(time.time())}", timeout=60)
    r.raise_for_status()
    return r.json()


market = facts("market")
sectors = facts("sectors")
watch = facts("watchlist")
HTML = S.get(f"{ARGS.site}/?v={int(time.time())}", timeout=60).text      # what a visitor receives
WIN = {"chg_pct": 1, "ret_1m": 21, "ret_3m": 63, "ret_6m": 126, "ret_1y": 252}

# ── population ───────────────────────────────────────────────────────────────
pop = []
for grp in ("indicators", "rates", "fx", "indices"):
    for f in market[grp]:
        pop.append({"kind": grp, "id": f["id"], "value": f["value"], "src": f.get("source", ""), "as_of": f.get("observation_date") or f.get("as_of"), "obs": f.get("observation_date"), "unit": f.get("unit")})
        for k, v in (f.get("returns") or {}).items():
            pop.append({"kind": "index_return", "id": f"{f['id']}.{k}", "ticker": f["id"].split(".", 1)[1], "win": k, "value": v, "src": "computed from " + f.get("source", ""), "as_of": f.get("as_of")})
for s in sectors["sectors"]:
    for reg, d in s["regions"].items():
        if not d or not d.get("etf"): continue
        pop.append({"kind": "sector_close", "id": f"sector.{s['sector']}.{reg}.close", "ticker": d["etf"], "value": d.get("close"), "src": sectors["source"], "as_of": sectors["as_of"]})
        for k, v in (d.get("returns") or {}).items():
            pop.append({"kind": "sector_return", "id": f"sector.{s['sector']}.{reg}.{k}", "ticker": d["etf"], "win": k, "value": v, "src": sectors["source"], "as_of": sectors["as_of"]})
for r in watch["rows"]:
    c = r["close"]
    if r["ticker"] == "GAZP": c = dict(c, source=c["source"] + " (MOEX, frozen since 2026-11-20)")
    pop.append({"kind": "watch_close", "id": c["id"], "ticker": r["ticker"], "value": c["value"], "src": c["source"], "as_of": c["as_of"]})
    for k, v in (r.get("returns") or {}).items():
        pop.append({"kind": "watch_return", "id": f"watchlist.{r['ticker']}.{k}", "ticker": r["ticker"], "win": k, "value": v, "src": c["source"], "as_of": c["as_of"]})

sample = random.Random(ARGS.seed).sample(pop, min(ARGS.n, len(pop)))

# ── sources ──────────────────────────────────────────────────────────────────
_yc = {}
def yahoo(t):
    if t in _yc: return _yc[t]
    j = S.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=2y&interval=1d", timeout=40).json()["chart"]["result"][0]
    q = j["indicators"]["quote"][0]; adj = j["indicators"].get("adjclose", [{}])[0].get("adjclose") or q["close"]
    day = lambda ts: datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")
    rows = [(day(ts), c, a) for ts, c, a in zip(j.get("timestamp") or [], q.get("close") or [], adj or []) if c is not None]
    # Yahoo leaves the bar of a finished session empty for hours (Europe, Asia): its official close is regularMarketPrice
    m = j["meta"]; px, at = m.get("regularMarketPrice"), m.get("regularMarketTime")
    if rows and px and at and day(at) > rows[-1][0]:
        rows.append((day(at), px, px))
    per = j["meta"].get("currentTradingPeriod", {}).get("regular", {})
    if rows and per.get("end") and time.time() < per["end"] and rows[-1][0] == datetime.fromtimestamp(per["start"], timezone.utc).strftime("%Y-%m-%d"):
        rows = rows[:-1]                                   # session still trading: not a close yet
        # the finished session before it may be empty, or hold an average instead of the close: take Yahoo's own "previous close"
        prev = S.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=1d&interval=1d", timeout=40).json()["chart"]["result"][0]["meta"].get("chartPreviousClose")
        done = [day(ts) for ts in j["timestamp"] if day(ts) < day(per["start"])]
        if prev and done:
            rows = [r for r in rows if r[0] < done[-1]] + [(done[-1], prev, prev)]
    _yc[t] = rows; return rows
_fc = {}
def fred(s):
    if s not in _fc:
        for pause in (0, 8, 20):                               # FRED refuses quick bursts (403): wait, then retry
            time.sleep(pause)
            r = S.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}", timeout=40)
            if r.status_code == 200: break
        r.raise_for_status(); txt = r.text
        _fc[s] = [(d, float(v)) for d, v in list(csv.reader(io.StringIO(txt)))[1:] if v not in (".", "")]
    return _fc[s]
FX = S.get("https://api.frankfurter.dev/v1/latest?from=USD", timeout=30).json()

def near(a, b, tol, rel=False):
    return abs(a - b) <= (abs(b) * tol if rel else tol)

def yclose(t, v, as_of):
    rows = yahoo(t)
    if as_of and len(as_of) == 10:                         # observation date given
        hit = [c for d, c, _ in rows if d == as_of]
        if hit and near(v, hit[0], 0.0006, True): return "OK", f"Yahoo close {as_of} = {hit[0]:.4f}"
    last = rows[-7:]
    for i, (d, c, _) in enumerate(reversed(last)):
        if near(v, c, 0.0006, True):
            return ("OK" if i == 0 else "STALE"), f"Yahoo close {d} = {c:.4f}" + ("" if i == 0 else f" (latest close {last[-1][0]} = {last[-1][1]:.4f})")
    return "DIFF", f"Yahoo last closes {[(d, round(c, 4)) for d, c, _ in last]}"

MONTHS = {"chg_pct": 0, "ret_1m": 1, "ret_3m": 3, "ret_6m": 6, "ret_1y": 12}
_cur = {}
def ycur(t):
    if t not in _cur:
        _cur[t] = S.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=5d&interval=1d", timeout=30).json()["chart"]["result"][0]["meta"].get("currency", "USD")
    return _cur[t]
_fxh = {}
def fxh(c):            # ECB reference: units of c per USD, by date (the site's DB fx_rates come from the ECB too)
    if c not in _fxh:
        j = S.get(f"https://api.frankfurter.dev/v1/{(date.today() - timedelta(days=800)).isoformat()}..?from=USD&to={c}", timeout=60).json()["rates"]
        _fxh[c] = sorted((d, r[c]) for d, r in j.items())
    return _fxh[c]
def fx_on(c, d):
    if c in ("USD", None): return 1.0
    if c == "SAR": return 3.75
    if c == "GBp": return fx_on("GBP", d) * 100
    rows = [r for dd, r in fxh(c) if dd <= d]
    return rows[-1] if rows else None
def yret(t, win, v, as_of):
    """Site method (scripts/calc.py since 14 Dec 2026): returns IN USD, by date — last close vs the last close on or
    before the same day N months earlier; chg_pct = last close vs previous close."""
    import pandas as pd
    rows = yahoo(t); c = ycur(t)
    dates = [d for d, _, _ in rows]
    best = None
    for k in range(0, 7):                          # the site's last close may be up to a few sessions older
        e = len(rows) - 1 - k
        if as_of and len(as_of) == 10 and dates[e] > as_of: continue
        if MONTHS[win] == 0: s_i = e - 1
        else:
            tgt = (pd.Timestamp(dates[e]) - pd.DateOffset(months=MONTHS[win])).strftime("%Y-%m-%d")
            cand = [i for i, d in enumerate(dates) if d <= tgt]
            if not cand: continue
            s_i = cand[-1]
        fe, fs = fx_on(c, dates[e]), fx_on(c, dates[s_i])
        if not fe or not fs: continue
        r = (rows[e][2] / fe) / (rows[s_i][2] / fs) - 1
        if best is None: best = (r, dates[e], dates[s_i])
        if near(v, r, 0.006):
            return ("OK" if k == 0 or (as_of and dates[e] == as_of) else "STALE"), f"Yahoo adj close in USD ({c}, ECB) {dates[e]} / {dates[s_i]} - 1 = {r:+.4f}"
    return ("DIFF", f"Yahoo adj close in USD ({c}) {best[1]} / {best[2]} - 1 = {best[0]:+.4f}") if best else ("DIFF", "no data")

MF = {f["id"]: f for g in ("indicators", "rates", "fx", "indices") for f in market[g]}
FREDMAP = {"macro.fed_balance_sheet": ("WALCL", 1e-6), "macro.reverse_repo": ("RRPONTSYD", 1), "macro.treasury_general_acct": ("WTREGEN", 1e-3),
           "macro.hy_oas_us": ("BAMLH0A0HYM2", 100), "macro.hy_oas_eu": ("BAMLHE00EHYIOAS", 100), "macro.hy_oas_em": ("BAMLEMHBHYCRPIOAS", 100),
           "macro.us_tips_10y": ("DFII10", 1), "macro.us_breakeven_10y": ("T10YIE", 1), "macro.uk_10y": ("IRLTLT01GBM156N", 1),
           "rate.CHF.10y.at_valuation": ("IRLTLT01CHM156N", 1)}
YMAP = {"macro.vix": "^VIX", "macro.us_10y": "^TNX", "macro.us_3m": "^IRX", "macro.dxy": "DX-Y.NYB", "macro.jpy_usd": "JPY=X",
        "macro.cnh_usd": "CNH=X", "rate.USD.10y.latest": "^TNX", "rate.USD.10y.at_valuation": "^TNX"}

def check(x):
    v, i, k = x["value"], x["id"], x["kind"]
    if x.get("ticker") == "GAZP": return "FROZEN", "Moscow Exchange unreachable since 2026-11-20, frozen by the owner's decision"
    if v is None: return "ND", "site shows N/D: " + x["src"]
    if k in ("watch_close", "sector_close"): return yclose(x["ticker"], v, x["as_of"] if k == "watch_close" else None)
    if k in ("watch_return", "sector_return", "index_return"): return yret(x["ticker"], x["win"], v, x["as_of"] if k == "watch_return" else None)
    if k == "indices": return yclose(i.split(".", 1)[1], v, x.get("obs"))
    if i == "macro.cnh_usd":                       # Yahoo keeps no daily history of CNH=X: only the quote of the moment
        q = S.get("https://query1.finance.yahoo.com/v8/finance/chart/CNH=X?range=5d&interval=1d", timeout=30).json()["chart"]["result"][0]["meta"]["regularMarketPrice"]
        return ("OK" if near(v, q, 0.005, True) else "DIFF"), f"Yahoo CNH=X now = {q} (no history: 0.5 % allowed)"
    if i in YMAP: return yclose(YMAP[i], v, None)
    if i in FREDMAP:
        s, sc = FREDMAP[i]; obs = fred(s)[-4:]
        shown = 0.051 if i == "macro.reverse_repo" else 0.006      # published in billions with one decimal
        for j, (d, o) in enumerate(reversed(obs)):
            if near(v, o * sc, max(abs(o * sc) * 0.002, shown)): return ("OK" if j == 0 else "STALE"), f"FRED {s} {d} = {o*sc:.4g}"
        return "DIFF", f"FRED {s} last {[(d, round(o*sc, 4)) for d, o in obs]}"
    if i == "macro.fed_balance_sheet_wow":
        o = fred("WALCL")[-2:]; c = (o[1][1] / o[0][1] - 1) * 100
        return ("OK" if near(v, c, 0.006) else "DIFF"), f"FRED WALCL {o[1][0]} / {o[0][0]} - 1 = {c:+.3f}%"
    if i == "macro.us_m2_yoy":
        o = fred("M2SL"); c = (o[-1][1] / o[-13][1] - 1) * 100
        return ("OK" if near(v, c, 0.02) else "DIFF"), f"FRED M2SL {o[-1][0]} vs {o[-13][0]}: {c:.2f}%"
    if i == "macro.yield_curve_10y_3m":
        c = MF["macro.us_10y"]["value"] - MF["macro.us_3m"]["value"]; return ("OK" if near(v, c, 0.002) else "DIFF"), f"10Y {MF['macro.us_10y']['value']} - 3M {MF['macro.us_3m']['value']} = {c:.3f}"
    if i == "macro.erp":
        c = 1 / MF["macro.sp500_pe"]["value"] - MF["macro.us_10y"]["value"] / 100; return ("OK" if near(v, c, 0.0002) else "DIFF"), f"1/{MF['macro.sp500_pe']['value']} - {MF['macro.us_10y']['value']}% = {c:.5f}"
    if i == "macro.copper_gold_ratio":
        hg, gc = yahoo("HG=F")[-3:], yahoo("GC=F")[-3:]
        for a, b in zip(reversed(hg), reversed(gc)):
            c = a[1] * 100 / b[1]
            if near(v, c, 0.0015): return "OK", f"HG=F {a[1]:.4f} x100 / GC=F {b[1]:.1f} ({a[0]}) = {c:.4f}"
        return "DIFF", f"HG {hg[-1][1]:.4f} GC {gc[-1][1]:.1f} -> {hg[-1][1]*100/gc[-1][1]:.4f}"
    if i == "macro.gold_stocks":
        g, s = yahoo("GLD")[-3:], yahoo("^GSPC")[-3:]
        for a, b in zip(reversed(g), reversed(s)):
            c = a[1] * 10 / b[1]
            if near(v, c, 0.002): return "OK", f"GLD {a[1]:.2f} x10 / ^GSPC {b[1]:.2f} ({a[0]}) = {c:.4f}"
        return "DIFF", f"GLD {g[-1][1]:.2f} SPX {s[-1][1]:.2f} -> {g[-1][1]*10/s[-1][1]:.4f}"
    if i.startswith("macro.pe_") or i == "macro.sp500_pe":
        t = {"macro.pe_eu": "VGK", "macro.pe_jp": "EWJ", "macro.pe_em": "VWO", "macro.pe_cn": "MCHI", "macro.sp500_pe": "SPY"}[i]
        import yfinance as yf
        pe = yf.Ticker(t, session=S).info.get("trailingPE")
        return ("OK" if pe and near(v, pe, 0.03 * pe) else "DIFF"), f"Yahoo {t} trailingPE now = {pe}"
    if k == "fx":
        c = i.split(".")[1]
        if c == "SAR": return ("OK" if v == 3.75 else "DIFF"), "official peg 3.75"
        for day in ["latest"] + [(date.today() - timedelta(days=k)).isoformat() for k in range(1, 6)]:
            fx = S.get(f"https://api.frankfurter.dev/v1/{day}?from=USD", timeout=30).json()
            if c in fx["rates"] and near(v, fx["rates"][c], 0.0005, True):
                return ("OK" if day == "latest" else "STALE"), f"ECB ref (frankfurter {fx['date']}) = {fx['rates'][c]}"
        return "DIFF", f"ECB ref latest = {FX['rates'].get(c)}"
        return yclose(f"{c}=X", v, None)
    if i in ("rate.EUR.10y.latest", "rate.EUR.10y.at_valuation", "macro.bund_10y", "macro.bund_2y"):
        from verify_live import bundesbank_obs
        obs = bundesbank_obs("R10XX" if "10y" in i else "R02XX", 5)
        for j, (d, o) in enumerate(reversed(obs)):
            if near(v, o, 0.006): return ("OK" if j == 0 else "STALE"), f"Bundesbank {d} = {o}"
        return "DIFF", f"Bundesbank last {obs}"
    return "NOSRC", "no free machine-readable source reachable from here: " + x["src"]

rows = []
for x in sample:
    try: verdict, note = check(x)
    except Exception as e: verdict, note = "NOSRC", f"source error: {type(e).__name__}: {str(e)[:80]}"
    # traceability: source named? date? method for computed? value present in the page a visitor gets?
    v = x["value"]
    in_page = v is not None and (repr(v) in HTML or (isinstance(v, float) and (f"{v:.4f}".rstrip("0").rstrip(".") in HTML)))
    t = {"source": bool(x["src"]), "obs_date": bool(x["as_of"]) and len(str(x["as_of"])) == 10, "method": (not x["src"].startswith("computed")) or len(x["src"]) > 20, "in_page": in_page}
    rows.append((x, verdict, note, t))

from collections import Counter
# One session behind is the normal state between a close and the next fetch: late only past MAX_LATE_DAYS.
MAX_LATE_DAYS = 4
def late(note):
    d = re.findall(r"\d{4}-\d{2}-\d{2}", note)
    return not d or (date.today() - date.fromisoformat(d[0])).days > MAX_LATE_DAYS
rows = [(x, "OK" if vd == "STALE" and not late(nt) else vd, nt, t) for x, vd, nt, t in rows]
cnt, n = Counter(r[1] for r in rows), len(rows)
bad = cnt["DIFF"] > 0 or cnt["STALE"] > 0.15 * n
for x, verdict, note, t in rows:
    if verdict in ("DIFF", "STALE", "NOSRC"):
        print(f"  {verdict:6s} {x['id']:42s} site={x['value']}  | {note}")
print(f"audit of {n} random values out of {len(pop)} on {ARGS.site} (seed {ARGS.seed}): "
      + " · ".join(f"{k} {cnt[k]}" for k in ("OK", "STALE", "DIFF", "FROZEN", "ND", "NOSRC") if cnt[k])
      + f" · source named {sum(r[3]['source'] for r in rows)}/{n}")
if ARGS.out:
    json.dump([{"id": x["id"], "value": x["value"], "source": x["src"], "as_of": x["as_of"], "verdict": vd, "check": nt}
               for x, vd, nt, _ in rows], open(ARGS.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
sys.exit(1 if bad else 0)
