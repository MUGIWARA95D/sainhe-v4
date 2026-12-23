"""
audit_values.py — random audit of the numbers the Dashboard publishes (QA of 14-15 Dec 2026, kept as a tool).

Draws N values from the published facts (/data/facts/market, sectors, watchlist), looks each one up at its
original source (Yahoo, FRED, ECB, Bundesbank) with code that is NOT the pipeline's, and recomputes returns the
way calc.py documents them: in US dollars, by date. Read-only, no key needed.

  python scripts/audit_values.py [--site https://sainhe.com] [--n 100] [--seed 20261219] [--out audit.json]

Verdicts: OK · STALE (right for an earlier close) · DIFF (does not match) · FROZEN (kept frozen on purpose) ·
ND (the site says N/D) · NOSRC (no free source reachable here, or a session that Yahoo
lists without a close). Exit 1 if any DIFF, or more than 15 % STALE.
"""
import json, random, io, csv, time
from datetime import datetime, timezone
import argparse
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from curl_cffi import requests as cr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from yahoo_closes import day, finished, plant
ap = argparse.ArgumentParser()
ap.add_argument("--site", default="https://sainhe.com")
ap.add_argument("--n", type=int, default=100)
ap.add_argument("--seed", type=int, default=int(date.today().strftime("%Y%m%d")))
ap.add_argument("--out")
ap.add_argument("--plant", type=int, default=0, help="self-test: falsify N closes and returns, exit 0 only if every one is caught")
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
        pop.append({"kind": "sector_close", "id": f"sector.{s['sector']}.{reg}.close", "ticker": d["etf"], "session": d.get("close_date"), "value": d.get("close"), "src": sectors["source"], "as_of": sectors["as_of"]})
        for k, v in (d.get("returns") or {}).items():
            pop.append({"kind": "sector_return", "id": f"sector.{s['sector']}.{reg}.{k}", "ticker": d["etf"], "session": d.get("close_date"), "win": k, "value": v, "src": sectors["source"], "as_of": sectors["as_of"]})
for r in watch["rows"]:
    c = r["close"]
    if r["ticker"] == "GAZP": c = dict(c, source=c["source"] + " (MOEX, frozen since 2026-11-20)")
    pop.append({"kind": "watch_close", "id": c["id"], "ticker": r["ticker"], "value": c["value"], "src": c["source"], "as_of": c["as_of"]})
    for k, v in (r.get("returns") or {}).items():
        pop.append({"kind": "watch_return", "id": f"watchlist.{r['ticker']}.{k}", "ticker": r["ticker"], "win": k, "value": v, "src": c["source"], "as_of": c["as_of"]})

sample = random.Random(ARGS.seed).sample(pop, min(ARGS.n, len(pop)))
if ARGS.plant: sample = [x for x in sample if x.get("ticker") not in (None, "GAZP") and x["value"] is not None]

# ── sources ──────────────────────────────────────────────────────────────────
_yc, _m5, _mz, _other, _empty = {}, {}, {}, {}, {}
def chart(t, q):
    for pause in (0, 3, 10):
        time.sleep(pause)
        r = cr.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?{q}", impersonate="chrome", timeout=40)
        if r.status_code == 200: return r.json()["chart"]["result"][0]
    raise RuntimeError(f"Yahoo answers {r.status_code}")
def minutes(t):
    """[(moment, price)] every five minutes, five days."""
    if t not in _m5:
        j = chart(t, "range=5d&interval=5m")
        _m5[t] = [(ts, c) for ts, c in zip(j.get("timestamp") or [], j["indicators"]["quote"][0].get("close") or []) if c is not None]
        _mz[t] = j.get("meta") or {}
    return _m5[t]
def yahoo(t):
    if t not in _yc:
        prev = chart(t, "range=1d&interval=1d")["meta"].get("chartPreviousClose")
        last = lambda d: next((c for ts, c in reversed(minutes(t)) if day(ts, _mz.get(t)) == d), None)
        j = chart(t, "range=2y&interval=1d"); m = j["meta"]; same = lambda x: bool(x) and abs(prev / x - 1) < 1e-5
        listed = [(day(ts, m), c) for ts, c in zip(j.get("timestamp") or [], j["indicators"]["quote"][0]["close"])]
        before = max((d for d, _ in listed if d < day(m.get("regularMarketTime") or 0, m)), default="")
        if prev and any(d < before and same(c) for d, c in listed[-7:]) and not same(last(before)):
            prev = None                                        # still an older session's close (six indices on 23 Dec 2026): it says nothing of this one
        _yc[t] = finished(j, prev, time.time(), last, _other.setdefault(t, {}))
        # sessions listed without a close: they did take place. Not the Sunday bar of the dollar index, empty every week.
        have, open_on = {r[0] for r in _yc[t]}, {date.fromisoformat(d).weekday() for d, c in listed if c is not None}
        _empty[t] = [d for d, c in listed if c is None and d not in have and date.fromisoformat(d).weekday() in open_on]
    return _yc[t]
def live(v, tol, f, *tickers):
    """A price read while markets trade has no close to be compared with: it must be one of the prices of the last 48 hours."""
    m = [dict(minutes(t)) for t in tickers]; since = time.time() - 48 * 3600
    seen = [(abs(f(*(x[ts] for x in m)) / v - 1), ts, f(*(x[ts] for x in m))) for ts in m[0] if all(ts in x for x in m)]
    seen = [x for x in seen if x[1] >= max(s[1] for s in seen) - 48 * 3600 or x[1] >= since]
    gap, ts, c = min(seen)
    return ("OK" if gap <= tol else "DIFF"), f"Yahoo {' / '.join(tickers)} {datetime.fromtimestamp(ts, timezone.utc):%Y-%m-%d %H:%M} UTC = {c:.5g} (closest of the last 48 h)"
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

CLOSES = {x["ticker"]: x["value"] for x in pop if x["kind"] == "sector_close"}
CHANGE = {x["ticker"]: x["value"] for x in pop if x["kind"] == "sector_return" and x["win"] == "chg_pct"}
def session_of(t, as_of):
    """Position of the session a published value belongs to. Never "whichever session fits": seven tries let 13 planted
    errors out of 120 pass (21 Dec 2026). A sector fund published without its date (before 22 Dec 2026): its close says which one."""
    rows = yahoo(t)
    if as_of and len(as_of) == 10:
        return next((i for i, r in enumerate(rows) if r[0] == as_of), None)
    c = CLOSES.get(t)
    fit = [i for i in range(len(rows) - 1, max(0, len(rows) - 8), -1)
           if c is not None and (near(c, rows[i][1], 0.0006, True) or near(c, _other[t].get(rows[i][0], rows[i][1]), 0.0006, True))]
    if len(fit) > 1 and CHANGE.get(t) is not None:                        # same close two days running: the day's change tells them apart
        fit.sort(key=lambda i: abs(rows[i][1] / rows[i - 1][1] - 1 - CHANGE[t]))
    return fit[0] if fit else None

def yclose(t, v, as_of):
    rows = yahoo(t); i = session_of(t, as_of)
    if i is None and t not in CLOSES and not as_of:                       # rates and VIX read without their date
        i = next((j for j in range(len(rows) - 1, len(rows) - 4, -1) if near(v, rows[j][1], 0.0006, True)), None)
    if i is None and as_of in _empty[t]: return "NOSRC", f"not verifiable: Yahoo lists {as_of} without a close"
    if i is None: return "DIFF", f"no such close in Yahoo's last sessions {[(d, round(c, 4)) for d, c, _ in rows[-5:]]}" + (f", dated {as_of}" if as_of else "")
    d, c, _ = rows[i]
    ok = near(v, c, 0.0006, True) or near(v, _other[t].get(d, c), 0.0006, True)
    return ("DIFF" if not ok else "OK" if i == len(rows) - 1 else "STALE"), f"Yahoo close {d} = {c:.4f}" + ("" if i == len(rows) - 1 else f" (latest close {rows[-1][0]} = {rows[-1][1]:.4f})")

TOL = 0.0015                                       # 0.15 point: ECB fixing against the site's own hour (measured on 601 values, 21 Dec 2026)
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
    before the same day N months earlier; chg_pct = last close vs previous close, in the listing's own currency."""
    import pandas as pd
    rows = yahoo(t); c = ycur(t) if MONTHS[win] else "USD"          # the day's change is in the listing's own currency
    dates = [d for d, _, _ in rows]; e = session_of(t, as_of)
    if e is None and as_of in _empty[t]: return "NOSRC", f"not verifiable: Yahoo lists {as_of} without a close"
    if e is None: return "DIFF", "its close matches no session of Yahoo: see the close itself"
    if MONTHS[win] == 0: s_i, gap = e - 1, [d for d in _empty[t] if dates[e - 1] < d < dates[e]]
    else:
        tgt = (pd.Timestamp(dates[e]) - pd.DateOffset(months=MONTHS[win])).strftime("%Y-%m-%d")
        s_i = max((i for i, d in enumerate(dates) if d <= tgt), default=None)
        if s_i is None: return "NOSRC", "Yahoo has no price that old"
        gap = [d for d in _empty[t] if dates[s_i] < d <= tgt]
    # the session it starts from has no close at Yahoo: a figure over one session more would look right (EXV1.DE +2.29 % for +1.02 %)
    if gap: return "NOSRC", f"not verifiable: Yahoo lists {', '.join(gap)} without a close, between {dates[s_i]} and {dates[e]}"
    fe, fs = fx_on(c, dates[e]), fx_on(c, dates[s_i])
    if not fe or not fs: return "NOSRC", f"no ECB rate for {c}"
    r = (rows[e][2] / fe) / (rows[s_i][2] / fs) - 1
    two = _other[t].get(dates[e])                                  # Yahoo's second reading of the same close
    if two and near(v, (r + 1) * two / rows[e][1] - 1, TOL): r = (r + 1) * two / rows[e][1] - 1
    return ("DIFF" if not near(v, r, TOL) else "OK" if e == len(rows) - 1 else "STALE"), f"Yahoo adj close in {'USD' if MONTHS[win] else 'its currency'} {dates[e]} / {dates[s_i]} - 1 = {r:+.4f}"

MF = {f["id"]: f for g in ("indicators", "rates", "fx", "indices") for f in market[g]}
FREDMAP = {"macro.fed_balance_sheet": ("WALCL", 1e-6), "macro.reverse_repo": ("RRPONTSYD", 1), "macro.treasury_general_acct": ("WTREGEN", 1e-3),
           "macro.hy_oas_us": ("BAMLH0A0HYM2", 100), "macro.hy_oas_eu": ("BAMLHE00EHYIOAS", 100), "macro.hy_oas_em": ("BAMLEMHBHYCRPIOAS", 100),
           "macro.us_tips_10y": ("DFII10", 1), "macro.us_breakeven_10y": ("T10YIE", 1), "macro.uk_10y": ("IRLTLT01GBM156N", 1),
           "rate.CHF.10y.at_valuation": ("IRLTLT01CHM156N", 1)}
YMAP = {"macro.vix": "^VIX", "macro.us_10y": "^TNX", "macro.us_3m": "^IRX", "macro.dxy": "DX-Y.NYB",
        "rate.USD.10y.latest": "^TNX", "rate.USD.10y.at_valuation": "^TNX"}

def check(x):
    v, i, k = x["value"], x["id"], x["kind"]
    if x.get("ticker") == "GAZP": return "FROZEN", "Moscow Exchange unreachable since 2026-11-20, frozen by the owner's decision"
    if v is None: return "ND", "site shows N/D: " + x["src"]
    if k in ("watch_close", "sector_close"): return yclose(x["ticker"], v, x["as_of"] if k == "watch_close" else x["session"])
    if k in ("watch_return", "sector_return", "index_return"): return yret(x["ticker"], x["win"], v, x["as_of"] if k != "sector_return" else x["session"])
    if k == "indices": return yclose(i.split(".", 1)[1], v, x.get("obs"))
    if i == "macro.cnh_usd":                       # Yahoo keeps no daily history of CNH=X: only the quote of the moment
        q = S.get("https://query1.finance.yahoo.com/v8/finance/chart/CNH=X?range=5d&interval=1d", timeout=30).json()["chart"]["result"][0]["meta"]["regularMarketPrice"]
        return ("OK" if near(v, q, 0.005, True) else "DIFF"), f"Yahoo CNH=X now = {q} (no history: 0.5 % allowed)"
    if i in YMAP: return yclose(YMAP[i], v, x.get("obs"))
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
    if i == "macro.copper_gold_ratio": return live(v, 0.003, lambda hg, gc: hg * 100 / gc, "HG=F", "GC=F")
    if i == "macro.gold_stocks": return live(v, 0.002, lambda g, s: g * 10 / s, "GLD", "^GSPC")
    if i == "macro.jpy_usd": return live(v, 0.0006, lambda x: x, "JPY=X")
    if i in ("macro.pe_em", "macro.china_m2_yoy"):             # read again where the publisher writes it, with its date
        from fetch_macro_liquidity import _china_m2, _em_pe
        got = (_em_pe if i == "macro.pe_em" else _china_m2)()
        if not got: return "NOSRC", "its publisher (Vanguard, PBoC) gives nothing right now"
        return ("OK" if near(v, got[0], 0.006) else "DIFF"), f"published by its source: {got[0]} for {got[1]}"
    if i.startswith("macro.pe_") or i == "macro.sp500_pe":
        t = {"macro.pe_eu": "VGK", "macro.pe_jp": "EWJ", "macro.pe_cn": "MCHI", "macro.sp500_pe": "SPY"}[i]
        import yfinance as yf
        pe = yf.Ticker(t, session=S).info.get("trailingPE")
        return ("OK" if pe and near(v, pe, 0.03 * pe) else "DIFF"), f"Yahoo {t} trailingPE now = {pe}"
    if k == "fx":
        c = i.split(".")[1]
        if c == "RUB": return live(v, 0.002, lambda x: x, "USDRUB=X")          # the ECB stopped quoting it in 2022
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

def warm(t):
    try: yahoo(t)
    except Exception: pass                                 # said again, with its reason, by the check itself
with ThreadPoolExecutor(4) as ex: list(ex.map(warm, sorted({x["ticker"] for x in sample if x.get("ticker") and x["ticker"] != "GAZP"})))

ASIDE = []
if ARGS.plant:
    def judge(x):
        try: return check(x)[0]
        except Exception: return "NOSRC"
    sample, ASIDE = plant(sample, ARGS.plant, judge)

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
if ARGS.plant:
    missed = [x["id"] for x, vd, _, _ in rows if vd != "DIFF"]        # STALE is what a figure four days late says without any plant
    if ASIDE: print(f"set aside, not right before the plant (the audit without --plant counts them): {len(ASIDE)} · {ASIDE}")
    if n < ARGS.plant: print(f"only {n} figures right enough to plant on, {ARGS.plant} asked"); sys.exit(1)
    print(f"self-test: {n - len(missed)}/{n} planted errors caught" + (f" · missed {missed}" if missed else "")); sys.exit(1 if missed else 0)
sys.exit(1 if bad else 0)
