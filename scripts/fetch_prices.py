"""
fetch_prices.py — Télécharge OHLCV via curl_cffi (Chrome impersonation).
Remplace yfinance.download() — résistant au rate-limit Yahoo.
Ticker par ticker avec pause aléatoire entre chaque.

Stocke dans :
  - prices      : OHLCV journalier (INSERT OR REPLACE — corrige les rows stale)

⚠  Garde anti-intraday : l'API Yahoo v8 renvoie la journée COURANTE en cours
   (partial intraday) pendant les heures de trading. On la détecte et on la
   drop avant insertion via 2 critères :
     - volume < 30% de la médiane des 20 dernières → partial
     - pas de volume (indices ^VIX, ^TNX…) et date == aujourd'hui UTC → partial

Tickers fetchés : ALL_SECTOR_ETFS + ALL_INDEX_TICKERS + WATCHLIST

Lancement :
    python scripts/fetch_prices.py                           # update 7 jours (tous)
    python scripts/fetch_prices.py --mode full               # 2 ans complets (tous)
    python scripts/fetch_prices.py --mode full --half 0      # première moitié
    python scripts/fetch_prices.py --mode full --half 1      # deuxième moitié
    python scripts/fetch_prices.py --mode full --tickers LDO.MI CAT KAP.L
    python scripts/fetch_prices.py --mode backfill           # +30 jours en arrière/ticker → cible 7 ans
    python scripts/fetch_prices.py --mode backfill --tickers NVDA AAPL

Stratégie backfill :
    Chaque nuit, backfill étend l'historique de 30 jours en arrière par ticker.
    Après ~85 nuits (≈ 3 mois), la profondeur cible de 7 ans est atteinte.
    Les tickers sans données (GAZP, SPACEX, nouveaux) sont silencieusement skippés.
"""

import random
import sqlite3
import statistics
import sys
import time
import logging
import argparse
import os
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

from curl_cffi import requests as cffi

import db
from config import (
    ALL_SECTOR_ETFS,
    ALL_INDEX_TICKERS,
    WATCHLIST,
    PRICE_SOURCES,
    CLOSED_DAYS,
)

# ============================================================
#  CONFIG
# ============================================================

SLEEP_MIN      = 10.0   # pause min entre tickers (aléatoire)
SLEEP_MAX      = 30.0   # pause max entre tickers
SLEEP_429      = 90.0   # attente sur rate-limit
MAX_RETRIES    = 2

NEW_TICKER_MIN_ROWS = 30  # en mode update, un ticker avec moins de lignes en base est "neuf"
                          # → fetch 2 ans d'un coup (sinon il n'aurait que 7 jours et
                          #   tous ses indicateurs resteraient N/D)

UPDATE_WINDOW_DAYS = 400  # mode update : fenêtre re-téléchargée (INSERT OR REPLACE).
                          # Même nombre de requêtes qu'avant, seulement plus de lignes.
REBASE_MIN_GAP     = 0.02 # écart DB/Yahoo au-delà duquel on considère l'historique réajusté
REBASE_MAX_SPREAD  = 0.01 # dispersion max des ratios sur les dates témoins (sinon : glitch)
REBASE_PROBE_DATES = 5    # nb de dates communes les plus anciennes utilisées comme témoins

BACKFILL_DAYS  = 30     # jours étendus en arrière par ticker et par run (backfill)
TARGET_YEARS   = 7      # profondeur cible en années pour le mode backfill

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [fetch_prices] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


# ============================================================
#  HELPERS
# ============================================================

def _all_tickers() -> list[str]:
    seen, result = set(), []
    for t in ALL_SECTOR_ETFS + ALL_INDEX_TICKERS + list(WATCHLIST.keys()):
        if t not in seen:
            seen.add(t)
            result.append(t)
    return result


def _periods_for_mode(mode: str) -> tuple[int, int]:
    """Retourne (period1, period2) en timestamps Unix pour update et full."""
    now = int(datetime.now(timezone.utc).timestamp())
    if mode == "update":
        # Fenêtre longue (et non 7 j) : elle chevauche l'historique en base, ce qui
        # permet à _rebase_if_needed() de détecter un split/spin-off réajusté par Yahoo.
        start = int((datetime.now(timezone.utc) - timedelta(days=UPDATE_WINDOW_DAYS)).timestamp())
    else:
        start = int((datetime.now(timezone.utc) - timedelta(days=730)).timestamp())  # 2 ans
    return start, now


def _backfill_window(con: sqlite3.Connection, ticker: str) -> tuple[int, int] | None:
    """
    Calcule la fenêtre backfill pour un ticker :
    - Trouve la date la plus ancienne dans prices
    - Remonte de BACKFILL_DAYS jours avant cette date
    - Retourne None si : pas de données existantes (besoin --mode full d'abord)
                         ou cible 7 ans déjà atteinte
    """
    row = con.execute("SELECT MIN(date) FROM prices WHERE ticker=?", (ticker,)).fetchone()
    if not row or not row[0]:
        return None  # pas de données — skip (besoin --mode full d'abord)

    oldest_dt = datetime.strptime(row[0], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    target_dt = datetime.now(timezone.utc) - timedelta(days=TARGET_YEARS * 365)

    if oldest_dt <= target_dt + timedelta(days=1):
        return None  # cible 7 ans déjà atteinte pour ce ticker

    period2 = int((oldest_dt - timedelta(days=1)).timestamp())
    start_dt = max(oldest_dt - timedelta(days=BACKFILL_DAYS + 1), target_dt)
    period1  = int(start_dt.timestamp())
    return period1, period2


SETTLE_AFTER = 45 * 60   # seconds after the session before its close counts (closing auction + Yahoo's delay)


def _session_day(ts: int, meta: dict) -> str:
    """Day of a daily bar where the place trades it. Yahoo stamps a session at its opening: ASX opens at 10:00 in
    Sydney, 23:00 UTC the day before, so a UTC date put Friday 18 Dec 2026 under the 17th (22 Dec 2026).
    The place's time zone, else Yahoo's offset of the place, else UTC."""
    meta = meta or {}
    try:
        tz = ZoneInfo(meta["exchangeTimezoneName"])
    except Exception:
        tz = timezone(timedelta(seconds=int(meta.get("gmtoffset") or 0)))
    return datetime.fromtimestamp(ts, tz=tz).strftime("%Y-%m-%d")


def _settle_last_bar(ticker: str, ts: list, q: dict, adj: list, meta: dict, now: float) -> tuple[list, dict, list]:
    """
    One session = one bar, and a close only once the session is over (19 Dec 2026). Yahoo's daily series ends with:
      - the session in progress, whose « close » is a live price;
      - or a bar with close = null for hours after the session, while meta.regularMarketPrice has the official close;
      - sometimes an extra LIVE bar stamped with the time of the last trade (^AXJO, DX-Y.NYB): the same session then
        sat on two dates (ASX 18 Dec: +0.33 % published, +0.73 % real).
    Rule: a live bar joins the bar of its session (or takes the session's opening date). The last session counts
    when its trading period has ended AND the last price is from the period's end or later (closing auction
    included) and Yahoo has had 45 minutes to publish it, or two hours have passed. Not finished → dropped. Finished but still null → official last price.
    Pure function: returns trimmed copies.
    """
    ts, adj = list(ts), list(adj); q = {k: list(q.get(k) or [None] * len(ts)) for k in ("open", "high", "low", "close", "volume")}
    per = ((meta or {}).get("currentTradingPeriod") or {}).get("regular") or {}
    start, end = per.get("start"), per.get("end")
    rmt, rmp = (meta or {}).get("regularMarketTime"), (meta or {}).get("regularMarketPrice")
    if not ts or not start or not end:
        return ts, q, adj

    def drop_last():
        for a in (ts, adj, *q.values()):
            a.pop()

    if rmt and abs(ts[-1] - rmt) <= 120 and len(ts) > 1:                     # extra live bar
        same = ts[-1] - ts[-2] < 86400 and (ts[-2] >= start or q["close"][-2] is None)
        if same:
            for k, a in q.items():
                if a[-1] is not None and (a[-2] is None or k == "close"):
                    a[-2] = a[-1]
            adj[-2] = None if adj[-2] is None else adj[-2]
            drop_last()
        elif start <= rmt:
            ts[-1] = start                                         # its only bar: date of the session, not of the trade
    if ts[-1] >= start - 60:                                       # the last bar is the current trading period's
        if not (now >= end + SETTLE_AFTER and ((rmt or 0) >= end or now >= end + 7200)):
            log.info("%s — %s left out: session not settled yet (ends %s UTC)", ticker,
                     _session_day(ts[-1], meta),
                     datetime.fromtimestamp(end, tz=timezone.utc).strftime("%H:%M"))
            drop_last()
            return ts, q, adj
    # the last price belongs to this bar only if both are of the same day: with today's session not listed yet, today's live
    # price was written as yesterday's close (23 Dec 2026)
    if q["close"][-1] is None and isinstance(rmp, (int, float)) and rmp > 0 and rmt and rmt >= ts[-1] and _session_day(rmt, meta) == _session_day(ts[-1], meta):
        log.info("%s — close of %s from Yahoo's official last price %.4f (daily bar not yet filled)", ticker,
                 _session_day(ts[-1], meta), rmp)
        for k in ("open", "high", "low", "close"):
            q[k][-1] = float(rmp) if k == "close" else (q[k][-1] or float(rmp))
    return ts, q, adj


PREV_MAX_GAP = 0.005     # previous close against the last five-minute price of the same session (closing auction), as in the audit


def _weekday(d: str) -> int:
    return datetime.strptime(d, "%Y-%m-%d").weekday()


def _is_session(d: str, days: list[str], close: list) -> bool:
    """False for the weekend bar of a market that never closes one: Yahoo lists an empty Sunday for the dollar index, whose
    evening trades belong to Monday. Bitcoin and Riyadh do have weekend closes."""
    return _weekday(d) < 5 or any(c is not None and _weekday(x) == _weekday(d) for x, c in zip(days, close))


def _fill_previous(ticker: str, ts: list, q: dict, adj: list, meta: dict, ask) -> None:
    """
    Yahoo can leave the bar of a finished session empty for days (22 Dec 2026: Asia, 18 and 21 Dec), or for ever (24 Oct 2025).
    Asia trades while we fetch, so its last price is already the next session's: the official close is then only in the
    « previous close » of the range=1d answer. It belongs to the last session that traded before the last trade's, and to no other:
    the five-minute prices say which one, because Yahoo's daily list may omit it (it is then put back in its place).
    An older hole stays empty. Nothing in the chart API gives its close (tried 23 Dec 2026 on 46 holes): the previous close asked
    from a later day is the NEWEST close, the last intraday price misses the closing auction, weekly bars skip the hole.
    Left out when a dividend is taken off that day (Yahoo lowers the previous close by it), when the last five-minute price of
    the session does not confirm it, or when it is still an older session's close (six indices on 23 Dec 2026: 18 Dec's): late is
    better than wrong. Works in place. ask(range, interval) → Yahoo's result.
    """
    rmt = (meta or {}).get("regularMarketTime")
    if not ts or not rmt or rmt - ts[-1] > 14 * 86400:                   # an old window (backfill): nothing recent in it
        return
    last = _session_day(rmt, meta); days = [_session_day(t, meta) for t in ts]
    def before() -> int | None:                                         # the listed session just before the last trade's
        return max((k for k, d in enumerate(days) if d < last and _is_session(d, days, q["close"])), default=None)
    def unlisted(a: str, b: str) -> bool:                               # a possible session between two listed ones: holiday, or omitted?
        a, b = (datetime.strptime(x, "%Y-%m-%d") for x in (a, b))
        return any(_is_session((a + timedelta(days=n)).strftime("%Y-%m-%d"), days, q["close"]) for n in range(1, (b - a).days))
    i = before(); near = [d for d in days if d < last and _is_session(d, days, q["close"])][-4:] + [last]
    if not (i is not None and q["close"][i] is None) and not any(unlisted(a, b) for a, b in zip(near, near[1:])):
        return
    five = ask("5d", "5m"); seen = {}                                   # day → (time, last price)
    for t, c in zip(five.get("timestamp") or [], five["indicators"]["quote"][0].get("close") or []):
        if c is not None:
            seen[_session_day(t, meta)] = (t, c)
    for d in sorted(seen):
        if days[0] < d < last and d not in days and _is_session(d, days, q["close"]):
            log.warning("%s — %s traded but is not in Yahoo's daily list: put back, empty", ticker, d)
            k = sum(x < d for x in days)
            days.insert(k, d); ts.insert(k, seen[d][0])
            for a in (adj, *q.values()):
                a.insert(k, None)
    i = before()
    if i is None or q["close"][i] is not None:
        return
    d = days[i]; one = ask("1d", "1d"); m = one.get("meta") or {}; prev = m.get("chartPreviousClose")
    if not prev or _session_day(m.get("regularMarketTime") or 0, meta) != last:         # a new session opened between two answers
        return
    if (one.get("events") or {}).get("dividends"):
        log.warning("%s — %s: dividend day, Yahoo's previous close is not a close", ticker, d)
        return
    if d not in seen or abs(prev / seen[d][1] - 1) > PREV_MAX_GAP:
        log.warning("%s — %s: previous close %.4f not confirmed by the last trade %s", ticker, d, prev, seen.get(d, (0, None))[1])
        return
    same = lambda x: x is not None and abs(prev / x - 1) < 1e-5
    older = [x for x, c in zip(days, q["close"]) if min(seen) <= x < d and same(c)]      # of the last five sessions
    if older and not same(seen[d][1]):
        log.warning("%s — %s: Yahoo's previous close %.4f is still that of %s", ticker, d, prev, older[-1])
        return
    log.info("%s — close of %s from Yahoo's previous close %.4f (daily bar still empty)", ticker, d, prev)
    q["close"][i] = float(prev)
    for k in ("open", "high", "low"):
        q[k][i] = q[k][i] or float(prev)


AUCTION_MAX_GAP = 0.02    # an auction price further from the daily bar than this is not taken (2807.HK, 24 Dec 2026: 0.55 %)


def _auction_closes(ticker: str) -> dict[str, float]:
    """
    Hong Kong closes at noon on three eves a year, and Yahoo's daily bar can then keep the last trade before the closing auction (29 Dec 2026:
    2807.HK, 24 Dec, 47.66 for 47.40 at Tencent, at Sina and in Yahoo's own last price; one year of five funds compared with Tencent: the full
    days agree). Yahoo's five-minute prices give the trading hours of each day of the last month and a price stamped at the end: the auction's.
    → {day: close} for the shortened sessions whose auction had a trade. No trade in it (3191.HK the same day): the daily bar is right, nothing here.
    """
    if not ticker.endswith(".HK"):
        return {}
    r = cffi.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}", params={"range": "1mo", "interval": "5m"}, impersonate="chrome110", timeout=15)
    if r.status_code != 200:
        log.warning("%s — closing auctions not read: HTTP %s", ticker, r.status_code)
        return {}
    res = r.json()["chart"]["result"][0]; meta = res.get("meta") or {}
    hours = [p[0] for p in meta.get("tradingPeriods") or [] if p]
    usual = max((p["end"] - p["start"] for p in hours), default=0)
    ends = {_session_day(p["start"], meta): p["end"] for p in hours if p["end"] - p["start"] < usual}
    out = {}
    for t, c in zip(res.get("timestamp") or [], res["indicators"]["quote"][0].get("close") or []):
        d = _session_day(t, meta)
        if c is not None and d in ends and t >= ends[d]:
            out[d] = float(c)
    return out


def _half_day_closes(con: sqlite3.Connection, ticker: str, rows: list[tuple]) -> list[tuple]:
    """The rows with the closes of _auction_closes. Each one is kept in app_state (« close:TICKER:DAY »): Yahoo gives the auction for a month only,
    while its daily bar is read again every evening for a year. A kept close far from the bar is not used (a split changed the scale)."""
    if not rows or not ticker.endswith(".HK"):
        return rows
    try:
        found = _auction_closes(ticker)
    except Exception as exc:                                             # a missing extra must not lose the ticker's prices
        log.warning("%s — closing auctions not read: %s", ticker, exc); found = {}
    con.execute("CREATE TABLE IF NOT EXISTS app_state (key TEXT PRIMARY KEY, value TEXT, ts TEXT)")
    head = f"close:{ticker}:"
    kept = {k[len(head):]: float(v) for k, v in con.execute("SELECT key, value FROM app_state WHERE substr(key, 1, ?) = ?", (len(head), head))}
    out = []
    for r in rows:
        want = found.get(r[1], kept.get(r[1]))
        if want is None or not r[5] or abs(want / r[5] - 1) < 1e-6:
            out.append(r); continue
        if abs(want / r[5] - 1) > AUCTION_MAX_GAP:
            log.warning("%s — %s: auction price %.4f too far from the daily bar %.4f, not used", ticker, r[1], want, r[5])
            out.append(r); continue
        if r[1] in found:
            log.info("%s — close of %s from the closing auction %.4f (daily bar %.4f)", ticker, r[1], want, r[5])
            con.execute("INSERT OR REPLACE INTO app_state (key, value, ts) VALUES (?, ?, ?)", (head + r[1], repr(want), datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
        out.append(r[:5] + (want, r[6] * want / r[5] if r[6] else r[6], r[7]))
    return out


def _delete_orphans(con: sqlite3.Connection, ticker: str, rows: list[tuple], listed: set[str] = frozenset()) -> int:
    """Rows of the last 30 days whose date Yahoo no longer lists: live bars once stored under a wrong date.
    `listed`: every finished session of Yahoo's answer, empty close included — an empty bar never erases a stored close
    (22 Dec 2026: 18 Dec lost for 19 funds, two sessions published as one day's change).
    Never more than 8, and only when Yahoo's own answer looks complete (15 sessions or more in those 30 days)."""
    if not rows:
        return 0
    floor = (datetime.strptime(rows[-1][1], "%Y-%m-%d") - timedelta(days=30)).strftime("%Y-%m-%d")
    dates = {r[1] for r in rows if r[1] >= floor}
    old = [d for (d,) in con.execute("SELECT date FROM prices WHERE ticker=? AND date>=?", (ticker, floor)) if d not in dates and d not in listed]
    if not old or len(old) > 8 or len(dates) < 15:
        return 0
    con.executemany("DELETE FROM prices WHERE ticker=? AND date=?", [(ticker, d) for d in old])
    log.info("%s — %d row(s) removed, dates Yahoo does not list: %s", ticker, len(old), ", ".join(sorted(old)))
    return len(old)


def _delete_closed_days(con: sqlite3.Connection, ticker: str, rows: list[tuple], listed: set[str] = frozenset()) -> int:
    """False prices of days on which the market was closed (`config.CLOSED_DAYS`), older than what `_delete_orphans` looks at.
    2 Jan 2027: five of them, 24 to 28 May 2026, put Saudi Aramco's 200-day average at 26.05 instead of 26.00.
    A day goes only if Yahoo's answer covers it (a session before, a session after) and does not list it."""
    if not rows:
        return 0
    have = {r[1] for r in rows} | set(listed); gone = []
    for suffix, spans in CLOSED_DAYS.items():
        for first, last, _ in spans if ticker.endswith(suffix) else []:
            if min(have) < first and max(have) > last:
                gone += [d for (d,) in con.execute("SELECT date FROM prices WHERE ticker=? AND date BETWEEN ? AND ?", (ticker, first, last)) if d not in have]
    if gone:
        con.executemany("DELETE FROM prices WHERE ticker=? AND date=?", [(ticker, d) for d in gone])
        log.info("%s — %d false price(s) removed, market closed: %s", ticker, len(gone), ", ".join(sorted(gone)))
    return len(gone)


def _misdated(con: sqlite3.Connection, ticker: str) -> int:
    """Rows dated on a Saturday or a Sunday in the last 400 days, for a market that never trades then: closes once stored one
    day early (Australia all year, currencies in summer; dates right since a08f851, 22 Dec 2026). Under five of them it is a real
    exception (Mumbai opened on Sunday 1 Feb 2026 for the budget), not a wrong calendar: 0 = nothing to repair."""
    if ticker.endswith("-USD") or ticker.endswith(".SR") or ticker in PRICE_SOURCES:      # trades at the weekend, or another source
        return 0
    n = con.execute("SELECT COUNT(*) FROM prices WHERE ticker=? AND date>=date('now','-400 days') AND strftime('%w',date) IN ('0','6')", (ticker,)).fetchone()[0]
    return n if n >= 5 else 0


def _replace_window(con: sqlite3.Connection, ticker: str, rows: list[tuple], listed: set[str] = frozenset()) -> int:
    """The wrong dates of `_misdated` go, the two years just read come in. Only when the answer covers what it replaces:
    as many sessions as in the base, less 5 %, and no weekend in it. Otherwise nothing is touched."""
    weekend = [r for r in rows if datetime.strptime(r[1], "%Y-%m-%d").weekday() >= 5]
    first, last = rows[0][1], rows[-1][1]
    old = [d for (d,) in con.execute("SELECT date FROM prices WHERE ticker=? AND date BETWEEN ? AND ?", (ticker, first, last))]
    if len(weekend) >= 5 or len(rows) < 0.95 * len(old):
        log.warning("%s — wrong dates kept: the answer has %d sessions for %d in the base, %d at a weekend", ticker, len(rows), len(old), len(weekend))
        return 0
    dates = {r[1] for r in rows} | set(listed)
    gone = [d for d in old if d not in dates]
    con.executemany("DELETE FROM prices WHERE ticker=? AND date=?", [(ticker, d) for d in gone])
    log.info("%s — %d wrong date(s) removed, %d sessions read again", ticker, len(gone), len(rows))
    return len(gone)


def _filter_partial_intraday(ticker: str, rows: list[tuple]) -> list[tuple]:
    """
    Drop la dernière row si elle ressemble à de l'intraday partiel.

    Critères (dans l'ordre) :
      1. Si volume disponible et > 0 : vol < 30% de la médiane des 20 précédentes
      2. Sinon (indices sans volume) : date == aujourd'hui UTC

    Ne drop qu'UNE seule row (la dernière). Retourne les rows conservées.
    """
    if len(rows) < 5:
        return rows

    last = rows[-1]
    last_date = last[1]
    last_vol  = last[7]

    # ── Règle 1 : volume heuristic ──────────────────────────────
    if last_vol and last_vol > 0:
        prior_vols = [r[7] for r in rows[-21:-1] if r[7] and r[7] > 0]
        if len(prior_vols) >= 5:
            median_vol = statistics.median(prior_vols)
            if last_vol < median_vol * 0.3:
                log.warning(
                    "%s — drop partial intraday %s (vol=%s vs median=%s = %.0f%%)",
                    ticker, last_date, f"{int(last_vol):,}", f"{int(median_vol):,}",
                    last_vol / median_vol * 100,
                )
                return rows[:-1]
        return rows

    # ── Règle 2 : no volume (indices) → date-based ─────────────────
    today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if last_date == today_utc:
        log.warning("%s — drop partial intraday %s (no volume, date=today)", ticker, last_date)
        return rows[:-1]

    return rows


# ============================================================
#  FETCH — curl_cffi Chrome impersonation
# ============================================================

def _maybe_update_devise(con: sqlite3.Connection, ticker: str, currency: str) -> None:
    """
    Met à jour ticker_info.devise si Yahoo Finance rapporte une devise différente
    de celle actuellement stockée. Garde une trace dans les logs.
    """
    row = con.execute(
        "SELECT devise FROM ticker_info WHERE ticker = ?", (ticker,)
    ).fetchone()
    if row and row[0] != currency:
        con.execute(
            "UPDATE ticker_info SET devise = ? WHERE ticker = ?", (currency, ticker)
        )
        con.commit()
        log.info("devise auto-update: %s  %s → %s  (source: Yahoo meta.currency)",
                 ticker, row[0], currency)


def _fetch_moex(ticker: str, period1: int, period2: int) -> tuple[list[tuple] | None, str | None, set[str]]:
    """Bourse de Moscou (moex.py) : pas de dividende ajusté dans l'ISS → adj_close = close."""
    import moex
    start = datetime.fromtimestamp(period1, tz=timezone.utc).strftime("%Y-%m-%d")
    end = datetime.fromtimestamp(period2, tz=timezone.utc).strftime("%Y-%m-%d")
    try:
        hist = moex.history(ticker, start, end)
    except Exception as exc:
        log.error("%s — MOEX indisponible : %s", ticker, exc)
        return None, None, set()
    rows = [(ticker, h["date"], h["open"], h["high"], h["low"], h["close"], h["close"], h["volume"]) for h in hist]
    return (rows or None), "RUB", {h["date"] for h in hist}


def fetch_one(ticker: str, period1: int, period2: int) -> tuple[list[tuple] | None, str | None, set[str]]:
    """
    Télécharge l'historique OHLCV pour un ticker via Yahoo Finance v8.
    Retourne (rows, detected_currency, listed) :
      - rows    : liste de tuples (ticker, date, open, high, low, close, adj_close, volume)
      - currency: devise native détectée dans meta.currency (ex: "JPY", "USD"…)
      - listed  : dates des séances finies que Yahoo liste, même quand leur close est vide
    Retourne (None, None, set()) sur échec.
    """
    if PRICE_SOURCES.get(ticker) == "moex":
        return _fetch_moex(ticker, period1, period2)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
    params = {
        "period1"  : period1,
        "period2"  : period2,
        "interval" : "1d",
        "events"   : "history",
    }

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = cffi.get(url, params=params, impersonate="chrome110", timeout=15)

            if resp.status_code == 429:
                log.warning("%s — 429 rate-limit, attente %.0fs (tentative %d/%d)",
                            ticker, SLEEP_429, attempt, MAX_RETRIES)
                time.sleep(SLEEP_429)
                continue

            if resp.status_code == 404:
                log.warning("%s — 404 introuvable, skip", ticker)
                return None, None, set()

            if resp.status_code != 200:
                log.warning("%s — HTTP %d (tentative %d/%d)",
                            ticker, resp.status_code, attempt, MAX_RETRIES)
                time.sleep(10)
                continue

            data   = resp.json()
            result = data.get("chart", {}).get("result")
            if not result:
                log.warning("%s — réponse vide", ticker)
                return None, None, set()

            res               = result[0]
            detected_currency = res.get("meta", {}).get("currency")   # ex: "JPY", "USD", "CHF"
            ts_list           = res.get("timestamp", [])
            quote             = res["indicators"]["quote"][0]
            adj_list          = res["indicators"].get("adjclose", [{}])[0].get("adjclose", [None] * len(ts_list))

            meta = res.get("meta") or {}
            ts_list, quote, adj_list = _settle_last_bar(ticker, ts_list, quote, adj_list, meta, time.time())
            def ask(rng, interval):
                r = cffi.get(url, params={"range": rng, "interval": interval, "events": "div"}, impersonate="chrome110", timeout=15)
                if r.status_code != 200:
                    raise RuntimeError(f"HTTP {r.status_code}")
                return r.json()["chart"]["result"][0]
            try:
                _fill_previous(ticker, ts_list, quote, adj_list, meta, ask)
            except Exception as exc:                                     # a missing extra must not lose the ticker's prices
                log.warning("%s — previous close not read: %s", ticker, exc)
            days = [_session_day(ts, meta) for ts in ts_list]; listed = set(days)
            empty = [d for d, c in list(zip(days, quote["close"]))[-CATCH_UP_DAYS:] if c is None and _is_session(d, days, quote["close"])]
            if empty:
                log.warning("%s — left empty, no official close found: %s (a close already stored stays)", ticker, ", ".join(empty))
            rows = []
            for j, ts in enumerate(ts_list):
                c = quote["close"][j]
                if c is None:
                    continue
                date = _session_day(ts, meta)
                rows.append((
                    ticker,
                    date,
                    quote["open"][j],
                    quote["high"][j],
                    quote["low"][j],
                    c,
                    adj_list[j] if adj_list[j] else c,
                    quote["volume"][j],
                ))

            # Volume/date heuristic only when Yahoo gives no trading hours: after the exact rule it dropped finished
            # closes (Nikkei closed at 06:30 UTC, a thin ETF day) — 17 Dec 2026.
            if not ((meta.get("currentTradingPeriod") or {}).get("regular") or {}).get("end"):
                rows = _filter_partial_intraday(ticker, rows)
            return rows, detected_currency, listed

        except Exception as exc:
            log.warning("%s — erreur tentative %d/%d : %s", ticker, attempt, MAX_RETRIES, exc)
            if attempt < MAX_RETRIES:
                time.sleep(SLEEP_429 if "429" in str(exc) else 10)

    log.error("%s — abandon après %d tentatives.", ticker, MAX_RETRIES)
    return None, None, set()


# ============================================================
#  INSERT
# ============================================================

def _rebase_if_needed(con: sqlite3.Connection, ticker: str, rows: list[tuple]) -> float | None:
    """
    Corrige les splits / spin-offs. Yahoo réajuste rétroactivement TOUT l'historique
    (close = ajusté des splits), mais la base ne réécrit que la fenêtre téléchargée :
    les lignes plus anciennes restaient à l'ancienne échelle. Cas réel : CTVA, spin-off
    2026-10-01 (facteur 6,665) → ret_1y affiché −89 % au lieu de −18 %.

    Méthode (sans dépendre des "events" Yahoo, incomplets pour les spin-offs) :
      k = close_DB / close_Yahoo sur les REBASE_PROBE_DATES dates communes les plus
      anciennes. Si tous les k concordent (dispersion < REBASE_MAX_SPREAD) et que
      |k − 1| > REBASE_MIN_GAP, les lignes en base ANTÉRIEURES à la fenêtre sont
      divisées par k (prix) et multipliées par k (volume). Celles de la fenêtre sont
      ensuite remplacées par insert_prices. Idempotent : une fois corrigé, k ≈ 1.

    Retourne k si une correction a été appliquée, sinon None.
    """
    if not rows:
        return None
    window_start = rows[0][1]
    yahoo_close = {r[1]: r[5] for r in rows if r[5]}
    db_rows = con.execute(
        "SELECT date, close FROM prices WHERE ticker = ? AND date >= ? ORDER BY date ASC",
        (ticker, window_start),
    ).fetchall()
    ratios = [
        c_db / yahoo_close[d]
        for d, c_db in db_rows
        if c_db and d in yahoo_close and yahoo_close[d]
    ][:REBASE_PROBE_DATES]
    if len(ratios) < 3:
        return None

    k = statistics.median(ratios)
    spread = (max(ratios) - min(ratios)) / k
    if abs(k - 1) <= REBASE_MIN_GAP:
        return None
    if spread > REBASE_MAX_SPREAD:
        log.warning("%s — écart DB/Yahoo incohérent (ratios %s) : pas de rebase, à vérifier",
                    ticker, [round(r, 4) for r in ratios])
        return None

    n = con.execute(
        """
        UPDATE prices
           SET open = open / ?, high = high / ?, low = low / ?,
               close = close / ?, adj_close = adj_close / ?, volume = volume * ?
         WHERE ticker = ? AND date < ?
        """,
        (k, k, k, k, k, k, ticker, window_start),
    ).rowcount
    con.commit()
    log.warning("REBASE %s — historique réajusté par Yahoo (split/spin-off), facteur %.4f "
                "appliqué à %d lignes antérieures au %s", ticker, k, n, window_start)
    return k


def insert_prices(con: sqlite3.Connection, rows: list[tuple], overwrite: bool = False) -> int:
    """
    INSERT OR REPLACE : écrase les rows stales avec les EOD finaux.
    Couplé à _filter_partial_intraday() en amont pour ne pas écrire de partial.
    A row without volume was filled from one official price (open = high = low = close): it never replaces a complete stored
    row, unless overwrite (split or wrong dates: what is stored is then on another scale, or another day's).
    """
    cur = con.cursor()
    if not overwrite:
        rows = [r for r in rows if r[7] is not None or not cur.execute(
            "SELECT 1 FROM prices WHERE ticker=? AND date=? AND open+high+low+close+volume IS NOT NULL", (r[0], r[1])).fetchone()]
    cur.executemany(
        """
        INSERT OR REPLACE INTO prices
            (ticker, date, open, high, low, close, adj_close, volume)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    con.commit()
    return cur.rowcount


# ============================================================
#  CATCH-UP — closes that Yahoo gave late (--missing)
# ============================================================
CATCH_UP_MAX     = 25     # tickers asked in one pass: it runs every two hours, and must leave the database quickly
CATCH_UP_DAYS    = 10     # how far back a missing close is looked for
CATCH_UP_HOUR    = 6      # before 06:00 UTC, last night's closes still belong to the full fetch
CATCH_UP_SECONDS = 150    # no new ticker after that
CATCH_UP_SHARED  = 0.5    # a day missing for more than this share of the tickers is a holiday or a failed full fetch: not ours


def missing_closes(con: sqlite3.Connection, tickers: list[str], now: datetime) -> dict[str, list[str]]:
    """
    {ticker: the recent days without a close}. A ticker's trading days are the weekdays of its own last two months: Bitcoin
    trades on Sunday, Riyadh is closed on Friday. Left out: prices frozen for a month, tickers too new (the full fetch's
    business), other sources (MOEX), and a day that most tickers miss (a holiday, or a full fetch that failed: filling a few
    tickers of it would compare returns that do not end on the same day). An asset that trades all seven days has no holiday:
    the closed shares say nothing of it (Bitcoin, 25 Dec 2026: the change of the 26th was computed against the 24th).
    """
    last = now.date() - timedelta(days=1 if now.hour >= CATCH_UP_HOUR else 2)
    first = last - timedelta(days=CATCH_UP_DAYS - 1)
    out, usual_on, missed_on, every_day = {}, {}, {}, set()
    for t in tickers:
        if t in PRICE_SOURCES:
            continue
        have = {d for (d,) in con.execute("SELECT date FROM prices WHERE ticker=? AND close IS NOT NULL AND date>=?",
                                          (t, (first - timedelta(days=60)).isoformat()))}
        if not have or max(have) < (last - timedelta(days=30)).isoformat():
            continue
        seen = [datetime.strptime(d, "%Y-%m-%d").weekday() for d in have if d < first.isoformat()]
        usual = {w for w in range(7) if seen.count(w) >= 4}
        if len(usual) == 7:
            every_day.add(t)
        for d in (first + timedelta(days=i) for i in range(CATCH_UP_DAYS)):
            if d.weekday() in usual:
                k = d.isoformat(); usual_on[k] = usual_on.get(k, 0) + 1
                if k not in have:
                    missed_on[k] = missed_on.get(k, 0) + 1
                    out.setdefault(t, []).append(k)
    shared = {k for k, n in missed_on.items() if usual_on[k] >= 10 and n > CATCH_UP_SHARED * usual_on[k]}
    return {t: days for t, ds in out.items() if (days := [d for d in ds if t in every_day or d not in shared])}


def _due(con: sqlite3.Connection, t: str, days: list[str], now: datetime) -> bool:
    """A day asked for in vain is asked again later and later (2, 4, 8, 16, 24 h); one that Yahoo does not list, every other day."""
    for d in days:
        r = con.execute("SELECT asks, last, listed FROM missing_asks WHERE ticker=? AND date=?", (t, d)).fetchone()
        wait = 0 if not r else 48 if not r[2] else min(24, 2 ** r[0])
        if not r or now - datetime.fromisoformat(r[1]) >= timedelta(hours=wait, minutes=-20):
            return True
    return False


def catch_up(con: sqlite3.Connection, tickers: list[str], now: datetime) -> int:
    """
    Asks Yahoo again, only for the tickers that miss a close. Writes the missing days, and the dividend-adjusted price of
    the days already stored (nothing else of them: their volume stays). Deletes nothing. Returns how many closes were found.
    """
    con.execute("CREATE TABLE IF NOT EXISTS missing_asks (ticker TEXT, date TEXT, asks INTEGER, last TEXT, listed INTEGER, PRIMARY KEY(ticker, date))")
    con.execute("DELETE FROM missing_asks WHERE date < ?", ((now - timedelta(days=30)).strftime("%Y-%m-%d"),))
    missing = missing_closes(con, tickers, now)
    due = [t for t in sorted(missing) if _due(con, t, missing[t], now)]
    todo = random.sample(due, min(CATCH_UP_MAX, len(due)))
    log.info("Catch-up: %d tickers miss a recent close, %d due, %d asked now", len(missing), len(due), len(todo))
    today, start, found, refused = now.strftime("%Y-%m-%d"), time.monotonic(), 0, 0
    for i, t in enumerate(todo):
        if time.monotonic() - start > CATCH_UP_SECONDS or refused == 2:
            log.warning("Catch-up: %s, %d tickers left for the next pass", "Yahoo refuses" if refused == 2 else "time is up", len(todo) - i)
            break
        if i:
            time.sleep(random.uniform(SLEEP_FLOOR, 2 * SLEEP_FLOOR))
        rows, _, listed = fetch_one(t, *_periods_for_mode("update"))
        refused = 0 if rows else refused + 1
        rows = _half_day_closes(con, t, rows)
        rows = [r for r in rows or [] if r[1] < today]                   # today's session may still move
        if not rows:
            continue
        if _rebase_if_needed(con, t, rows):                              # split: the whole window changes scale
            insert_prices(con, rows, overwrite=True)
        else:
            insert_prices(con, [r for r in rows if r[1] in missing[t]])
            con.executemany("UPDATE prices SET adj_close=? WHERE ticker=? AND date=? AND close IS NOT NULL",
                            [(r[6], t, r[1]) for r in rows if r[1] not in missing[t] and r[6] is not None and r[7] is not None])
        got = sorted(set(missing[t]) & {r[1] for r in rows}); found += len(got); left = sorted(set(missing[t]) - set(got))
        con.executemany("INSERT INTO missing_asks VALUES (?,?,1,?,?) ON CONFLICT(ticker, date) DO UPDATE SET asks=asks+1, last=excluded.last, listed=excluded.listed",
                        [(t, d, now.isoformat(), int(d in listed)) for d in left])
        con.commit()
        log.info("Catch-up %s: found %s, still missing %s", t, got or "nothing", left or "nothing")
    con.commit()
    log.info("Catch-up: %d missing closes found", found)
    return found


# ============================================================
#  MAIN
# ============================================================

# Fenêtre de marché (sainhe.yml, job « wait for the market pause ») : FETCH_DEADLINE (ISO UTC) = fin de la
# pause des marchés US (20:00-21:00 New York, 23 h de cotation/jour à partir du 6 déc. 2026). Les pauses
# entre tickers restent aléatoires (SLEEP_MIN-SLEEP_MAX) tant que le temps le permet, puis raccourcissent
# (jamais sous SLEEP_FLOOR) pour finir avant l'échéance. Sans FETCH_DEADLINE : comportement inchangé.
SLEEP_FLOOR        = 2.0    # pause minimale entre deux tickers (secondes)
EST_FETCH_SECONDS  = 3.0    # durée estimée d'un téléchargement Yahoo
DEADLINE_MARGIN    = 90.0   # marge avant l'échéance (secondes)
_DEADLINE = None
_deadline_warned = False


def _pause(left: int) -> float:
    """Pause avant le ticker suivant ; left = tickers restants après celui-ci."""
    global _deadline_warned
    p = random.uniform(SLEEP_MIN, SLEEP_MAX)
    if _DEADLINE is None or left <= 0:
        return p
    budget = (_DEADLINE - datetime.now(timezone.utc)).total_seconds() - DEADLINE_MARGIN - EST_FETCH_SECONDS * left
    per_gap = budget / left
    if per_gap < p and not _deadline_warned:
        _deadline_warned = True
        log.warning("Fenêtre de marché : pauses raccourcies à %.1fs (échéance %s UTC)",
                    max(SLEEP_FLOOR, per_gap), _DEADLINE.strftime("%H:%M"))
    return max(SLEEP_FLOOR, min(p, per_gap))


def main(mode: str = "update", half: int = -1, tickers_filter: list[str] | None = None):
    """
    mode           : "update" | "full" | "backfill"
    half           : -1 = tous | 0 = première moitié | 1 = deuxième moitié (ignoré si tickers_filter)
    tickers_filter : liste de tickers à restreindre (ex: ["LDO.MI","CAT","KAP.L"])
    """
    global _DEADLINE
    dl = os.environ.get("FETCH_DEADLINE")
    if dl:
        _DEADLINE = datetime.fromisoformat(dl.replace("Z", "+00:00"))
        log.info("Échéance du fetch : %s UTC (fin de la pause des marchés US)", _DEADLINE.strftime("%Y-%m-%d %H:%M"))
    started = datetime.now(timezone.utc)
    tickers = _all_tickers()

    if tickers_filter:
        wanted = set(tickers_filter)
        tickers = [t for t in tickers if t in wanted]
        missing = wanted - set(tickers)
        if missing:
            log.warning("--tickers non reconnus (absents de config) : %s", ", ".join(sorted(missing)))
        log.info("Mode=%s | tickers=%s (%d)", mode, ", ".join(tickers), len(tickers))
    elif half in (0, 1):
        mid     = len(tickers) // 2
        tickers = tickers[:mid] if half == 0 else tickers[mid:]
        label   = "A (1-50)" if half == 0 else "B (51-100)"
        log.info("Mode=%s | half=%s | %d tickers", mode, label, len(tickers))
    else:
        log.info("Mode=%s | %d tickers (tous)", mode, len(tickers))

    if mode != "backfill":
        global_period1, global_period2 = _periods_for_mode(mode)

    con            = db.connect()
    total_inserted = 0
    total_ok       = 0
    total_skip     = 0
    total_done     = 0

    for i, ticker in enumerate(tickers):
        if mode == "backfill":
            window = _backfill_window(con, ticker)
            if window is None:
                row = con.execute("SELECT MIN(date) FROM prices WHERE ticker=?", (ticker,)).fetchone()
                if not row or not row[0]:
                    log.info("SKIP_BF  %s — aucune donnée locale (lancer --mode full d'abord)", ticker)
                else:
                    log.info("DONE_BF  %s — cible %dy déjà atteinte (oldest: %s)", ticker, TARGET_YEARS, row[0])
                    total_done += 1
                total_skip += 1
                continue
            period1, period2 = window
        else:
            period1, period2 = global_period1, global_period2
            if mode == "update":
                n_local = con.execute(
                    "SELECT COUNT(*) FROM prices WHERE ticker=?", (ticker,)
                ).fetchone()[0]
                if n_local < NEW_TICKER_MIN_ROWS:
                    period1, period2 = _periods_for_mode("full")
                    log.info("NEW  %s — %d lignes en base (< %d) → fetch 2 ans",
                             ticker, n_local, NEW_TICKER_MIN_ROWS)

        repair = mode == "update" and _misdated(con, ticker)
        if repair:                                      # only these tickers, only once: no weekend date is left afterwards
            period1, period2 = _periods_for_mode("full")
        rows, detected_currency, listed = fetch_one(ticker, period1, period2)
        rows = _half_day_closes(con, ticker, rows)

        if rows is None:
            total_skip += 1
            log.info("SKIP %s", ticker)
        else:
            split = mode != "backfill" and _rebase_if_needed(con, ticker, rows)   # AVANT insert : compare à l'ancien état
            if repair:
                _replace_window(con, ticker, rows, listed)
            elif mode == "update" and ticker not in PRICE_SOURCES:
                _delete_orphans(con, ticker, rows, listed)
                _delete_closed_days(con, ticker, rows, listed)
            n = insert_prices(con, rows, overwrite=bool(split or repair))
            total_inserted += n
            total_ok       += 1
            log.info("OK   %s — %d rows (%d new)%s",
                     ticker, len(rows), n,
                     f"  [devise={detected_currency}]" if detected_currency else "")

        if detected_currency:
            _maybe_update_devise(con, ticker, detected_currency)

        if i < len(tickers) - 1:
            time.sleep(_pause(len(tickers) - 1 - i))

    con.close()
    summary = f"Terminé — {total_ok} OK, {total_skip} skip"
    if mode == "backfill":
        summary += f" ({total_done} déjà à cible)"
    summary += f", {total_inserted} nouvelles lignes insérées."
    ended = datetime.now(timezone.utc)
    summary += f" Début {started:%H:%M:%S} UTC, fin {ended:%H:%M:%S} UTC"
    if _DEADLINE is not None:
        summary += " — dans la fenêtre." if ended <= _DEADLINE else f" — APRÈS l'échéance ({_DEADLINE:%H:%M} UTC)."
    log.info(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch OHLCV via curl_cffi (Chrome)")
    parser.add_argument(
        "--mode", choices=["full", "update", "backfill"], default="update",
        help="full = 2 ans | update = 7 jours | backfill = +30j en arrière vers cible 7 ans",
    )
    parser.add_argument(
        "--half", type=int, choices=[-1, 0, 1], default=-1,
        help="-1 = tous | 0 = première moitié | 1 = deuxième moitié (ignoré si --tickers)",
    )
    parser.add_argument(
        "--tickers", nargs="+", default=None, metavar="TICKER",
        help="Restreindre à une liste de tickers (ex: --tickers LDO.MI CAT KAP.L)",
    )
    parser.add_argument("--missing", action="store_true",
                        help="only ask again for the tickers that miss a recent close (news job, every two hours)")
    args = parser.parse_args()
    if args.missing:
        con = db.connect(); catch_up(con, _all_tickers(), datetime.now(timezone.utc)); con.close(); sys.exit(0)
    main(mode=args.mode, half=args.half, tickers_filter=args.tickers)
