"""The tickers followed by the accounts, once a night (23 Dec 2026; accounts: edge/accounts.js, tables: edge/accounts.sql).

Reads the list of tickers WITHOUT knowing who follows them, fetches five years of closes, computes, writes the result back to the
private database. Nothing goes to git, to /data or to the log: the repository and its logs are public, so a line of the log
says « 3 of 12: ready », never which ticker.

  py scripts/user_tickers.py              needs ACCOUNTS_D1 (account/database) and CLOUDFLARE_D1_TOKEN; without them: nothing to do
  py scripts/user_tickers.py --local F    the same on a local SQLite file (tests)

States: ready · na with the reason (unknown to Yahoo, no recent price) · pending again when the source did not answer.
Formulas: those of the Portfolio Lab (templates/partials/stock/_sa_calc.html), in the currency of the listing.
The valuation (user_valuation.py) needs EDGAR_CONTACT_EMAIL, the contact address the SEC asks for; without it: N/D, asked again.
"""
import json
import logging
import math
import os
import re
import sqlite3
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import ecb_rates
import user_valuation

LIMIT_S = 90 * 60                                           # the whole night; those left out come first the next one
MAX_TICKERS, ORPHAN_DAYS, YEARS, LAB_MIN, TD, STALE_DAYS = 150, 30, 5, 400, 252, 10
WAIT = "not worked out yet, its turn comes one of the next nights"
SHAPE = re.compile(r"[A-Z0-9^][A-Z0-9.^=-]{0,14}")
SPAN = (("1 day", 1, None), ("1 month", None, 30), ("1 year", None, 365))
RATE = {"USD": ("us_3m", "3-month US Treasury"), "EUR": ("bund_2y", "2-year German Bund")}       # the short rates SAINHE follows


class Remote:
    """Cloudflare D1 over its HTTP interface. An error never repeats the parameters: they hold tickers."""
    def __init__(self, where, token):
        a, d = where.split("/"); self.url, self.h = f"https://api.cloudflare.com/client/v4/accounts/{a}/d1/database/{d}/query", {"Authorization": f"Bearer {token}"}

    def q(self, sql, *v):
        import requests
        r = requests.post(self.url, headers=self.h, json={"sql": sql, "params": list(v)}, timeout=30)
        if not r.ok: raise RuntimeError(f"the database answered {r.status_code}")
        return r.json()["result"][0].get("results") or []


class Local:
    def __init__(self, f): self.c = sqlite3.connect(f, isolation_level=None); self.c.row_factory = sqlite3.Row; self.c.execute("PRAGMA foreign_keys = ON")
    def q(self, sql, *v): return [dict(r) for r in self.c.execute(sql, v).fetchall()]


def yahoo(ticker):
    """(« unknown » | « silent » | None, [(day, close, adjusted close)], currency, {name, bars: (day, open, high, low, close, adjusted close, volume)})"""
    from curl_cffi import requests as cr
    from fetch_prices import fetch_one
    try:
        a = cr.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}", params={"range": "5d", "interval": "1d"}, impersonate="chrome", timeout=20)
    except Exception: return "silent", [], None
    if a.status_code == 404: return "unknown", [], None
    if a.status_code != 200: return "silent", [], None
    try: meta = a.json()["chart"]["result"][0]["meta"]; name = " ".join(str(meta.get("longName") or meta.get("shortName") or "").split())[:80]
    except (ValueError, KeyError, IndexError, TypeError): name = ""
    now = int(time.time()); rows, cur, _ = fetch_one(ticker, now - int((YEARS * 365.25 + 10) * 86400), now)
    return ("silent", [], None) if rows is None else (None, sorted((r[1], r[5], r[6]) for r in rows if r[5]), cur, {"name": name, "bars": sorted(tuple(r[1:]) for r in rows if r[5])})


def signed(x, n=2): t = f"{abs(x) * 100:.{n}f}%"; return t if float(t[:-1]) == 0 else ("+" if x > 0 else "−") + t


def measure(rows, cur, rates):
    """The figures of one ticker, from its closes only. A figure that cannot be computed carries its reason."""
    days, close, adj = [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows]; last = date.fromisoformat(days[-1])
    out = {"as_of": days[-1], "currency": cur, "close": close[-1], "returns": {}, "lab": None, "lab_reason": None}
    for name, n, back in SPAN:
        i = len(rows) - 1 - n if n else max((k for k, d in enumerate(days) if d <= (last - timedelta(days=back)).isoformat()), default=-1)
        # a start more than ten days before the date wanted is another period: no figure
        if i >= 0 and (n or date.fromisoformat(days[i]) >= last - timedelta(days=back + 10)) and adj[i]: out["returns"][name] = {"value": adj[-1] / adj[i] - 1, "from": days[i]}
    start = (last - timedelta(days=round(YEARS * 365.25))).isoformat(); w = [a for d, a in zip(days, adj) if d >= start]
    r = [b / a - 1 for a, b in zip(w, w[1:]) if a]
    if len(r) < LAB_MIN: out["lab_reason"] = f"{len(r)} daily returns, {LAB_MIN} needed"; return out
    # the sessions a year really present in the history. About 252: the site's own convention. Far from it (crypto 365; Tel Aviv 206 at Yahoo, which leaves
    # one day a week empty): that number, or the volatility would be 10 to 20 % off (23 Dec 2026)
    seen = len(r) / ((last - date.fromisoformat(next(d for d in days if d >= start))).days / 365.25); td = TD if abs(seen - TD) <= 20 else round(seen)
    m = sum(r) / len(r); sd = math.sqrt(sum((x - m) ** 2 for x in r) / len(r)); top = eq = 1.0; worst = 0.0
    for x in r: eq *= 1 + x; top = max(top, eq); worst = min(worst, eq / top - 1)
    k, label = RATE.get(cur, (None, None)); rf = rates.get(k) if k else None; rf, day = rf if isinstance(rf, tuple) else (rf, None)
    out["lab"] = {"days": len(r), "from": next(d for d in days if d >= start), "sessions_a_year": td, "volatility": sd * math.sqrt(td), "worst_fall": worst,
                  "sharpe": (m * td - rf / 100) / (sd * math.sqrt(td)) if rf is not None and sd > 0 else None,
                  "sharpe_rate": f"{label} at {rf:.2f}%{f' on {day}' if day else ''}" if rf is not None else None, "sharpe_reason": None if rf is not None and sd > 0 else "the price never moved" if sd == 0 else f"no short rate followed for {cur}" if not k else "the short rate did not answer"}
    return out


def site_row(bars, cur, name, fx):
    """The same columns as SAINHE's own lines, by the same functions (calc.py, box_06): a guest compares them in one table. The returns are in US
    dollars, as there; without a rate of the ECB for this currency they stay empty. fx: {day: units of the currency for one dollar}."""
    import calc
    import pandas as pd
    from boxes._base import day_span
    from boxes.box_06_portfolio import _compute_signal
    df = pd.DataFrame([(b[0], b[1], b[2], b[3], b[5] if b[5] is not None else b[4], b[6]) for b in bars], columns=["date", "open", "high", "low", "close", "volume"])
    df["date"] = pd.to_datetime(df["date"]); df = df.drop_duplicates("date", keep="last").set_index("date")
    if len(df) < 2: return None
    rate = pd.Series(fx or {}, dtype=float); rate.index = pd.to_datetime(rate.index); usd = df.copy(); usd["close"] = calc.usd_adjust(df["close"], rate if len(rate) else None, cur or "?")
    back, (_, _, above), (rvol, _), (_, obv) = calc.calc_momentum(usd), calc.calc_dma(df), calc.calc_rvol(df), calc.calc_obv(df); before, last = bars[-2][0], bars[-1][0]
    row = {"name": name, "close": calc._f(df["close"].iloc[-1]), "chg_pct": calc._f(df["close"].iloc[-1] / df["close"].iloc[-2] - 1), "ret_1m": back["1M"], "ret_3m": back["3M"], "ret_1y": back["1Y"], "above_dma200": above, "rvol": rvol,
           "mfi": calc.calc_mfi(df), "obv_dir": obv, "sparkline": calc.calc_sparkline(df), "native_devise": cur, "price_date": last, "previous_price_date": before, "change_days": day_span(before, last)}
    return {**row, "signal": _compute_signal(row)}


def lines(f):
    """What the profile page writes, already worded: label and text."""
    p = f["close"]; L = [{"label": f"Close of {f['as_of']}", "text": f"{f['currency'] or ''} {p:,.2f}".strip() if p >= 1 else f"{f['currency'] or ''} {p:.4g}".strip()}]
    L += [{"label": n if (f["currency"] or "USD") == "USD" else f"{n}, in {f['currency']}", "text": f"{signed(v['value'])}, from the close of {v['from']}"} for n, v in f["returns"].items()]
    lab = f["lab"]; source = [{"label": "Source", "text": "closes from Yahoo Finance, figures computed by SAINHE"}]
    if not lab: return L + [{"label": "Volatility and Sharpe", "text": f"N/D: {f['lab_reason']}"}] + source
    return L + [{"label": f"Volatility since {lab['from']}", "text": f"{lab['volatility'] * 100:.1f}% a year" + ("" if lab["sessions_a_year"] == TD else f", {lab['sessions_a_year']} sessions a year in its history")}, {"label": f"Worst fall since {lab['from']}", "text": signed(lab["worst_fall"], 1)},
                {"label": f"Sharpe ratio since {lab['from']}", "text": f"{lab['sharpe']:.2f}".replace("-", "−") + f", against the {lab['sharpe_rate']}" if lab["sharpe"] is not None else f"N/D: {lab['sharpe_reason']}"}] + source


def one(ticker, source, rates, today, ecb=None):
    if not SHAPE.fullmatch(ticker): return "na", "not a ticker", None
    why, rows, cur, *more = source(ticker); more = more[0] if more else {}
    if why == "unknown": return "na", "unknown to Yahoo Finance", None
    if why == "silent": return "pending", "the source did not answer, asked again tomorrow", None
    if len(rows) < 2: return "na", "Yahoo Finance knows it but gives no price history", None
    if (today - date.fromisoformat(rows[-1][0])).days > STALE_DAYS: return "na", f"no price since {rows[-1][0]}", None
    f = measure(rows, cur, rates); return "ready", None, {**f, "lines": lines(f), "row": site_row(more["bars"], cur, more["name"], ecb_rates.one(ecb or {}, cur or "")) if more.get("bars") else None}


def run(db, source=yahoo, rates=None, now=None, say=print, value=None, limit=LIMIT_S, clock=time.monotonic, ecb=None):
    """The prices of everybody first, then the valuations: value(ticker, valuation of last time) → valuation (user_valuation.Engine)."""
    now = now or datetime.now(timezone.utc); stamp = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ"); start = clock(); room = lambda: clock() - start <= limit - user_valuation.TIMEOUT_S
    db.q("DELETE FROM tickers WHERE orphan_since IS NOT NULL AND orphan_since < ? AND ticker NOT IN (SELECT ticker FROM follows)", stamp(now - timedelta(days=ORPHAN_DAYS)))
    # the oldest first: if the night is cut short, tomorrow starts with those left out
    todo = [(r["ticker"], r["result"]) for r in db.q("SELECT ticker, result FROM tickers WHERE orphan_since IS NULL ORDER BY COALESCE(updated_at, ''), asked_at LIMIT ?", MAX_TICKERS)]
    count, ready, left = {"ready": 0, "na": 0, "pending": 0, "error": 0}, [], 0; write = lambda r: json.dumps(r, ensure_ascii=False, allow_nan=False)
    for i, (t, old) in enumerate(todo, 1):
        if not room(): left += 1; continue
        try:
            state, reason, result = one(t, source, rates or {}, now.date(), ecb)
            if value and result:                              # the valuation of last time stays under the new prices until its turn comes
                was = json.loads(old or "{}"); v = was.get("valuation"); prices = list(result["lines"]); result |= {"valuation": v, "valued_at": was.get("valued_at")}
                try: result["lines"] = prices + user_valuation.lines(v or user_valuation.nothing(WAIT))
                except (KeyError, TypeError): result["lines"] = prices + user_valuation.lines(user_valuation.nothing(WAIT))      # stored by an older version: it never costs the prices
                ready.append((t, prices, result))
            if state == "pending": db.q("UPDATE tickers SET reason = ? WHERE ticker = ? AND state <> 'ready'", reason, t)      # figures already there stay, with their own date
            else: db.q("UPDATE tickers SET state = ?, reason = ?, result = ?, updated_at = ? WHERE ticker = ?", state, reason, write(result) if result else None, stamp(now), t)
            count[state] += 1; say(f"{i} of {len(todo)}: {state}")
        except Exception as e:                              # its message may hold the ticker: only its kind is said
            count["error"] += 1; say(f"{i} of {len(todo)}: error ({type(e).__name__})")
    waiting = 0
    for t, prices, result in sorted(ready, key=lambda x: x[2]["valued_at"] or ""):      # the one tried longest ago first
        if not room(): waiting += 1; continue
        try:
            v = value(t, result["valuation"]); result |= {"valuation": v, "valued_at": stamp(now), "lines": prices + user_valuation.lines(v)}
            db.q("UPDATE tickers SET result = ? WHERE ticker = ?", write(result), t)
        except Exception as e: count["error"] += 1; say(f"a valuation: error ({type(e).__name__})")
    say("user tickers: " + ", ".join(f"{v} {k}" for k, v in count.items()) + (f", {left} without a price left for tomorrow" if left else "") + (f"; {value.said()}" if value else "") + (f", {waiting} left for tomorrow" if waiting else "")); return count


def site_rates():
    """The short rates SAINHE publishes, each with its day."""
    import requests
    try: facts = {x["id"]: x for x in requests.get("https://sainhe.com/data/facts/market.json", timeout=15).json()["indicators"]}
    except Exception: return {}
    return {k: (float(x["value"]), x.get("observation_date")) for k, _ in RATE.values() if isinstance((x := facts.get(f"macro.{k}") or {}).get("value"), (int, float))}


def dollars():
    """The rates of the ECB, for returns in US dollars. Silent: those returns stay empty until tomorrow, the rest is written."""
    try: return ecb_rates.read()
    except Exception: return {}


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)                       # the price reader names tickers in its own log
    if "--local" in sys.argv: base = Local(sys.argv[sys.argv.index("--local") + 1])
    elif os.environ.get("ACCOUNTS_D1") and os.environ.get("CLOUDFLARE_D1_TOKEN"): base = Remote(os.environ["ACCOUNTS_D1"], os.environ["CLOUDFLARE_D1_TOKEN"])
    else: sys.exit(print("user tickers: accounts are not open, nothing to do"))
    with user_valuation.Engine() as value: c = run(base, rates=site_rates(), value=value, ecb=dollars())
    sys.exit(1 if c["error"] and not c["ready"] else 0)
