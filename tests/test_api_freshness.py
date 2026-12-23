"""A dataset is as old as its data, not as its last build.   python tests/test_api_freshness.py

22 Dec 2026: sectors, watchlist and market carried the hour of the build as as_of, so /api/freshness and the MCP answered
"stale: false" for as long as builds went on, even with a dead fetch (prices stood still from 10 to 14 Dec).
23 Dec 2026: a partial failure was still silent. Each set now says how many of its lines are older than its limit, and which: late
ones, those whose market is shut (a holiday is not a fault), and the one frozen on purpose."""
import contextlib
import io
import json
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ai_layer
import decks
import facts
from boxes import box_01_macro, box_02_indices, box_04_sectors, box_06_portfolio
from config import FX_SOURCES, INDICES, SECTOR_TICKERS, WATCHLIST
from render_html import _build_macro_dataset, _envelope
from scripts import db_init, fetch_macro_liquidity

NOW = datetime(2026, 12, 22, 17, 56, tzinfo=timezone.utc)
BUILD, BUILD_TXT = NOW.strftime("%Y-%m-%dT%H:%M:%SZ"), NOW.strftime("%Y-%m-%d %H:%M UTC")
ETF = SECTOR_TICKERS["Tech & Semis"]["USA"]
day = lambda n: (NOW - timedelta(days=n)).strftime("%Y-%m-%d")
fails = n = 0


def check(name, got, want):
    global fails, n
    ok = got == want; fails += not ok; n += 1
    print("✓" if ok else "✗", name, "" if ok else f"got {got}, want {want}")


def stale(d):
    """edge/core.js: a plain date counts to the end of that day, an unknown date is stale."""
    if not d["as_of"]:
        return True
    t = datetime.fromisoformat((d["as_of"] + "T23:59:59Z" if len(d["as_of"]) == 10 else d["as_of"]).replace("Z", "+00:00"))
    return (NOW - t).total_seconds() / 3600 > d["stale_after_hours"]


def built(close, read, gazp="2026-11-20", pe=22.19):
    """A build of today, on closes of the day `close` and sources read at `read`, through the site's own code."""
    con = sqlite3.connect(":memory:"); con.executescript(db_init.DDL)
    try: con.execute("ALTER TABLE fx_rates ADD COLUMN source TEXT")
    except sqlite3.OperationalError: pass
    for t, kind, d in ((ETF, "etf_sector", close), ("KO", "watchlist", close), ("GAZP", "watchlist", gazp), ("^GSPC", "index", close), ("^VIX", "index", close)):
        con.execute("INSERT INTO ticker_info (ticker, nom, type, region, secteur, devise) VALUES (?,?,?,'USA','Energy','USD')", (t, t, kind))
        con.execute("INSERT INTO prices (ticker, date, close) VALUES (?,?,100)", (t, d))
        con.execute("INSERT INTO snapshot (ticker, close, ret_3m, ts_update) VALUES (?,100,0.1,?)", (t, BUILD))
    con.execute("INSERT INTO macro_bandeau (ts, vix, us10y, sp500_pe) VALUES (?,17,5.01,?)", (BUILD, pe))
    con.execute("INSERT INTO macro_liquidity (date, ts, pe_eu) VALUES (?,?,15.7)", (read[:10], read))
    con.execute("INSERT INTO app_state VALUES ('sp500_pe', '22.19', ?)", (read,))
    with tempfile.TemporaryDirectory() as d:
        data = Path(d) / "data"; data.mkdir()
        put = lambda f, o: (data / f"{f}.json").write_text(json.dumps(o), encoding="utf-8")
        put("macro", _build_macro_dataset(box_01_macro.render(con)["data"], BUILD))
        for f, box in (("indices", box_02_indices), ("sectors", box_04_sectors), ("portfolio", box_06_portfolio)):
            put(f, _envelope(f, box.render(con)["data"], {}, BUILD_TXT))
        facts.build(Path(d), BUILD_TXT, False, [("USD_EUR", 0.87, read, "ECB"), ("USD_SAR", 3.75, BUILD, None)])
        decks.build(Path(d))
        load = lambda f: json.loads((data / f).read_text(encoding="utf-8"))
        files = {k: load(f"facts/{k}.json") for k in ("market", "sectors", "watchlist")}
        return load("facts/manifest.json")["datasets"], files, load("decks.json")


D, F, deck = built(day(10), day(10) + "T21:04:00Z")
for k in ("sectors", "watchlist", "market"):
    check(f"{k}: closes and readings 10 days old, build of today → stale", stale(D[k]), True)
    check(f"{k}: the file and the manifest give the same date", F[k]["as_of"], D[k]["as_of"])
D, F, deck = built(day(1), day(1) + "T21:04:00Z")
for k in ("sectors", "watchlist", "market"):
    check(f"{k}: yesterday's closes → not stale", stale(D[k]), False)
check("sectors, watchlist: dated by their closes", [D[k]["as_of"] for k in ("sectors", "watchlist")], [day(1)] * 2)
check("market: dated by its slowest fetch", D["market"]["as_of"], day(1) + "T21:04:00Z")
check("the sector cards of the pages show the day of their closes, not of the build", deck["sectors_as_of"], day(1))
D, F, deck = built(day(10), BUILD)
check("market: exchange rates read today do not hide closes 10 days old", (D["market"]["as_of"], stale(D["market"])), (day(10), True))
D, F, deck = built(day(1), day(10) + "T21:04:00Z")
check("market: fresh closes do not hide readings 10 days old", stale(D["market"]), True)
check("one coin, or one fresh market in three, does not hide the others", (facts._reached([day(0)] + [day(10)] * 27), facts._reached([day(1)] * 5 + [day(10)] * 10)), (day(10), day(10)))
check("a holiday in one region does not make the set old", facts._reached([day(1)] * 6 + [day(4)] * 9), day(1))
check("no date at all: unknown", facts._reached([None]), None)
D, F, deck = built(day(10), day(10) + "T21:04:00Z", gazp=day(0))
check("GAZP, another source, never makes the watchlist fresh", (D["watchlist"]["as_of"], stale(D["watchlist"])), (day(10), True))

# ── a partial failure: every line of the site, with a year of closes on the calendar of its own market ──
days_of = lambda txt: {f"{m[:7]}-{int(d):02d}" for m in txt.split() for d in m[8:].split(",")}
SHUT = {k: days_of(v) for k, v in {      # the days each market was shut, December 2025 to January 2027
    "US": "2025-12-25 2026-01-1,19 2026-02-16 2026-04-3 2026-05-25 2026-06-19 2026-07-3 2026-09-7 2026-11-26 2026-12-25 2027-01-1",
    "DE": "2025-12-24,25,26,31 2026-01-1 2026-04-3,6 2026-05-1 2026-12-24,25,31 2027-01-1",
    "PA": "2025-12-25,26 2026-01-1 2026-04-3,6 2026-05-1 2026-12-25 2027-01-1",
    "L": "2025-12-25,26 2026-01-1 2026-04-3,6 2026-05-4,25 2026-08-31 2026-12-25,28 2027-01-1",
    "SW": "2025-12-24,25,26,31 2026-01-1,2 2026-04-3,6 2026-05-1,14,25 2026-12-24,25,31 2027-01-1",
    "T": "2025-12-31 2026-01-1,2,12 2026-02-11,23 2026-03-20 2026-04-29 2026-05-4,5,6 2026-07-20 2026-08-11 2026-09-21,22,23 2026-10-12 2026-11-3,23 2026-12-31 2027-01-1",
    "SS": "2025-10-1,2,3,6,7,8 2026-01-1,2 2026-02-16,17,18,19,20,23 2026-04-6 2026-05-1,4,5 2026-06-19 2026-09-25 2026-10-1,2,5,6,7 2027-01-1",
    "HK": "2025-12-25,26 2026-01-1 2026-02-17,18,19 2026-04-3,6,7 2026-05-1,25 2026-06-19 2026-07-1 2026-10-1,19 2026-12-25 2027-01-1",
    "SR": "2026-03-17,18,19,22,23,24 2026-05-24,25,26,27,28,31 2026-09-23", "": ""}.items()}
LIKE = {"MI": "DE", "SZ": "SS", "IL": "L", "NYB": "US", "^FCHI": "PA", "^GDAXI": "DE", "^FTSE": "L", "^N225": "T", "^HSI": "HK", "^NSEI": "", "^GSPTSE": "L", "^AXJO": "L", "^SSMI": "SW"}
ETFS = {t for r in SECTOR_TICKERS.values() for t in r.values() if t}
KIND = {**{t: "etf_sector" for t in ETFS}, **{t: "index" for t in INDICES}, **{t: "watchlist" for t in WATCHLIST}}
place = lambda t: LIKE.get(t) or (LIKE.get(t.rsplit(".", 1)[-1], t.rsplit(".", 1)[-1]) if "." in t else "" if t in LIKE else "US")
US = [t for t in WATCHLIST if place(t) == "US" and t not in ("BTC-USD", "GAZP", "GOOGL")][:20]


def sessions(t, last):
    """The days with a close, up to `last`: 430 days of them."""
    out = []
    for i in range(430, -1, -1):
        d = last - timedelta(days=i); k = d.strftime("%Y-%m-%d")
        if t == "BTC-USD" or (d.weekday() not in ((4, 5) if place(t) == "SR" else (5, 6)) and k not in SHUT[place(t)]):
            out.append(k)
    return out


def scene(now, frozen=(), since=10, fx=None, read=None, pe_read=None, liq={"pe_eu": 15.7, "us_m2_yoy": 4.1, "us_m2_date": "2026-11-01"}):
    """A build at `now` whose last full fetch was the night before: what the manifest says of each set."""
    iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
    read, night = read or iso(now - timedelta(hours=2)), now - timedelta(days=1 if now.hour >= 2 else 2)      # the night's fetch ends about 01:40 UTC
    con = sqlite3.connect(":memory:"); con.executescript(db_init.DDL)
    for t, kind in KIND.items():
        c = sessions(t, now - timedelta(days=since) if t in frozen else night)
        if t == "GAZP": c = [d for d in c if d <= "2026-02-20"]           # its source stopped
        con.execute("INSERT INTO ticker_info (ticker, nom, type, region, secteur, devise) VALUES (?,?,?,'USA','Energy','USD')", (t, t, kind))
        if t == "GOOGL": continue                                         # added to the list, not fetched yet
        con.executemany("INSERT INTO prices (ticker, date, close) VALUES (?,?,?)", [(t, d, 100 + i % 7) for i, d in enumerate(c)])
        y, x = 100 + (len(c) - 1) % 7, 100 + (len(c) - 2) % 7
        con.execute("INSERT INTO snapshot (ticker, close, chg_pct, ret_3m, ts_update) VALUES (?,?,?,0.1,?)", (t, y, y / x - 1, iso(now)))
    con.execute("INSERT INTO macro_bandeau (ts, vix, us10y, us3m, dxy, sp500_pe) VALUES (?,17,5.01,4.3,106,22.19)", (iso(now),))
    con.execute(f"INSERT INTO macro_liquidity (date, ts{''.join(', ' + k for k in liq)}) VALUES (?,?{',?' * len(liq)})", (read[:10], read, *liq.values()))
    con.execute("INSERT INTO app_state VALUES ('sp500_pe', '22.19', ?)", (pe_read or read,))
    with tempfile.TemporaryDirectory() as d:
        data = Path(d) / "data"; data.mkdir()
        put = lambda f, o: (data / f"{f}.json").write_text(json.dumps(o), encoding="utf-8")
        put("macro", _build_macro_dataset(box_01_macro.render(con)["data"], iso(now)))
        for f, box in (("indices", box_02_indices), ("sectors", box_04_sectors), ("portfolio", box_06_portfolio)):
            put(f, _envelope(f, box.render(con)["data"], {}, now.strftime("%Y-%m-%d %H:%M UTC")))
        facts.build(Path(d), now.strftime("%Y-%m-%d %H:%M UTC"), False, [(p, 1.1, (fx or {}).get(p, read), None) for p in FX_SOURCES if (fx or {}).get(p, 1)])
        return json.loads((data / "facts/manifest.json").read_text(encoding="utf-8"))["datasets"]


at = lambda *a: datetime(*a, tzinfo=timezone.utc)
L = lambda D, k: D[k].get("lines") or {}
ids = lambda D, k, what: sorted(x["id"] for x in L(D, k).get(what) or [])
none_late = lambda D: {k: ids(D, k, "late") for k in D if L(D, k).get("late") != []}

D = scene(NOW)
check("a normal day: no line is late", none_late(D), {})
check("each set counts its lines", {k: L(D, k).get("total") for k in ("sectors", "watchlist")}, {"sectors": len(ETFS), "watchlist": len(WATCHLIST) - 1})
check("GAZP is named as frozen on purpose, with its date", (L(D, "watchlist").get("frozen_on_purpose"), L(D, "watchlist").get("older_than_limit")), ([{"id": "GAZP", "as_of": "2026-02-20"}], 1))
check("a line without any figure is named apart, not late", L(D, "watchlist").get("without_value"), ["GOOGL"])
D = scene(NOW, frozen=US)
check("partial: the 20 US lines of the watchlist stand still for 10 days, the others live: 20 late, by name", (len(US), ids(D, "watchlist", "late"), ids(D, "sectors", "late"), ids(D, "market", "late")), (20, sorted(US), [], []))
check("partial: each late line carries the date of its last close", {x["as_of"] for x in L(D, "watchlist").get("late") or []}, {"2026-12-11"})
check("partial: the count of old lines holds GAZP too", L(D, "watchlist").get("older_than_limit"), 21)
D = scene(NOW, frozen=[t for t in KIND if place(t) == "US" and t != "BTC-USD"])
check("partial: the whole US market stands still for 10 days, longer than it is ever shut: late, not a holiday", (set(US) <= set(ids(D, "watchlist", "late")), "XLK" in ids(D, "sectors", "late"), "index.^GSPC" in ids(D, "market", "late")), (True, True, True))
check("partial: one fund of Frankfurt, one index", (lambda D: (ids(D, "sectors", "late"), ids(D, "market", "late")))(scene(NOW, frozen=["EXV1.DE", "^N225"], since=7)), (["EXV1.DE"], ["index.^N225"]))
check("Bitcoin has no holiday", ids(scene(NOW, frozen=["BTC-USD"], since=6), "watchlist", "late"), ["BTC-USD"])
for name, now, shut in (("Christmas, Monday evening", at(2026, 12, 28, 23), {"index.^GDAXI", "index.^SSMI"}), ("Christmas, Tuesday", at(2026, 12, 29, 10), {"index.^FTSE"}),
                        ("New Year", at(2027, 1, 4, 23), {"index.^GDAXI", "index.^N225"}), ("Easter", at(2026, 4, 7, 10), {"index.^GDAXI", "index.^FCHI", "index.^FTSE", "index.^HSI"}),
                        ("Easter in Hong Kong, a day longer than the year before", at(2026, 4, 9, 0), {"index.^HSI"}),
                        ("Golden Week in Tokyo", at(2026, 5, 7, 10), {"index.^N225"}), ("Golden Week in Shanghai", at(2026, 10, 8, 10), {"index.000001.SS"}), ("Spring Festival", at(2026, 2, 23, 23), {"index.000001.SS"})):
    D = scene(now)
    check(f"{name}: no false alarm, the shut markets are named as such", (none_late(D), shut - set(ids(D, "market", "market_quiet"))), ({}, set()))
D = scene(at(2026, 12, 28, 23), frozen=["RHM.DE"], since=8)
check("Christmas: a line that missed the sessions before the holiday is late all the same", (ids(D, "watchlist", "late"), "EXV1.DE" in ids(D, "sectors", "market_quiet")), (["RHM.DE"], True))
D = scene(NOW, fx={p: "2026-12-17T01:38:39Z" for p in FX_SOURCES if p != "USD_EUR"})
check("one live currency does not hide the nine others", (stale(D["market"]), ids(D, "market", "late")), (True, sorted("fx." + p[4:] for p in FX_SOURCES if p not in ("USD_EUR", "USD_SAR"))))
check("a currency that left the table is named", "fx.GBP" in L(scene(NOW, fx={"USD_GBP": None}), "market").get("without_value", []), True)

# ── macro: a reading counts only when its source answered ──
D = scene(NOW, liq={}, pe_read="2026-12-11T21:04:00Z")
check("an empty row written two hours ago is not a reading", (D["market"]["as_of"], stale(D["market"])), ("2026-12-11T21:04:00Z", True))
check("the P/E read 11 days ago is late, by name", ids(D, "market", "late"), ["macro.sp500_pe"])
SILENT = {"_fred_obs": [], "_boj_obs": [], "_bundesbank_yield": [], "_ecb_obs": [], "_mof_jgb_yields": {}, "_chinabond_yield": None, "_china_m2": None, "_em_pe": None,
          "_pe_proxies": {}, "_gold_stocks_ratio": None, "_cnh_usd": None, "_copper_gold": (None, None, None), "_fast_price": None, "_cape_shiller": None}


KEPT, FIRST = {}, "2026-12-01T06:00:00+00:00"
def fetched(before=True, already=None, cape=False, **answers):
    """The row written by the real script when only `answers` spoke; the row before it was read six days ago."""
    real = datetime.now(timezone.utc); old = real - timedelta(days=6); keep = {k: getattr(fetch_macro_liquidity, k) for k in ("DB_PATH", *SILENT)}
    with tempfile.TemporaryDirectory() as d:
        db = Path(d) / "x.db"; con = sqlite3.connect(db); con.executescript(db_init.DDL); have = {r[1] for r in con.execute("PRAGMA table_info(macro_liquidity)")}
        for c in sorted({c for v, k, _ in fetch_macro_liquidity.CARRY for c in (*v, k)} | {"copper_price", "copper_gold_ratio", "jpy_usd", "pe_cn"}):
            if c not in have: con.execute(f"ALTER TABLE macro_liquidity ADD COLUMN {c}")
        if before: con.execute("INSERT INTO macro_liquidity (date, ts, hy_oas_us, hy_oas_us_date) VALUES (?,?,280,?)", (old.strftime("%Y-%m-%d"), old.isoformat(), old.strftime("%Y-%m-%d")))
        if cape: con.execute("UPDATE macro_liquidity SET cape_us = 39.8, cape_date = ?", (old.strftime("%Y-%m-%d"),))
        if already: con.execute("UPDATE macro_liquidity SET kept_read_at = ?", (json.dumps(already),))
        con.commit(); con.close()
        try:
            fetch_macro_liquidity.DB_PATH = str(db)
            for k, v in {**SILENT, **answers}.items(): setattr(fetch_macro_liquidity, k, lambda *a, _v=v, **kw: _v)
            with contextlib.redirect_stdout(io.StringIO()): fetch_macro_liquidity.run()
        finally:
            for k, v in keep.items(): setattr(fetch_macro_liquidity, k, v)
        con = sqlite3.connect(db); ts, hy, kept = con.execute("SELECT ts, hy_oas_us, kept_read_at FROM macro_liquidity ORDER BY date DESC LIMIT 1").fetchone(); con.close()
        KEPT.clear(); KEPT.update({k: "old" if v == old.isoformat() else "first" if v == FIRST else v for k, v in json.loads(kept or "{}").items() if not k.endswith("_date")})
    return "old" if ts == old.isoformat() else ts and ("now" if ts >= real.isoformat() else ts), hy


check("no source answered: the figures kept keep the hour of the last answer", fetched(), ("old", 280))
check("no source ever answered: no hour at all", fetched(before=False), (None, None))
check("one source answered: the hour of this run", (fetched(_cnh_usd=6.7), fetched(_cape_shiller=(40.1, datetime.now().strftime("%Y-%m-%d")))[0]), (("now", 280), "now"))

check("one source answered: the figure kept beside it says when it was really read", (fetched(_cnh_usd=6.7), dict(KEPT))[1], {"hy_oas_us": "old"})
check("kept a second time: still the hour of the only real reading", (fetched(already={"hy_oas_us": FIRST}, _cnh_usd=6.7), dict(KEPT))[1], {"hy_oas_us": "first"})
check("every source spoke for it: nothing is said to be kept", (fetched(_fred_obs=[{"value": 2.8, "date": datetime.now().strftime("%Y-%m-%d")}] * 60), dict(KEPT))[1], {})
check("the CAPE read again this time is no longer a figure kept from before", (fetched(cape=True, _cape_shiller=(40.1, datetime.now().strftime("%Y-%m-%d"))), dict(KEPT))[1], {"hy_oas_us": "old"})
con = sqlite3.connect(":memory:"); con.executescript(db_init.DDL); have = {r[1] for r in con.execute("PRAGMA table_info(macro_liquidity)")}      # the whole way: base → box → published file
if "kept_read_at" not in have: con.execute("ALTER TABLE macro_liquidity ADD COLUMN kept_read_at TEXT")
con.execute("INSERT INTO macro_liquidity (date, ts, hy_oas_us, hy_oas_us_date, kept_read_at) VALUES ('2026-12-23','2026-12-23T15:19:00Z',280,'2026-12-22',?)", (json.dumps({"hy_oas_us": "2026-12-23T11:40:00Z"}),))
B = _build_macro_dataset(box_01_macro.render(con)["data"], "x")["data"]; con.close()
check("a kept figure read in the base reaches the published file with its own hour", B["hy_oas_us"].get("read_at"), "2026-12-23T11:40:00Z")
liq = {"ts": "2026-12-23T06:00:00Z", "hy_oas_us": 280, "cnh_usd": 6.7, "kept_read_at": json.dumps({"hy_oas_us": "2026-12-17T06:00:00Z"})}
F = _build_macro_dataset({"liq": liq}, "x"); F = F.get("data") or F.get("fields") or F
check("the page's data carries that hour, figure by figure", (F["hy_oas_us"]["read_at"], F["cnh_usd"]["read_at"]), ("2026-12-17T06:00:00Z", "2026-12-23T06:00:00Z"))

# ── a figure that rounds to zero has no sign ──
check("text tables: no -0.00%, no -0 bp", [ai_layer.UNIT_FMT[u](v) for u, v in (("pct", -0.001), ("pct", -0.0), ("bps", -0.3), ("pct", -0.42), ("bps", -12.0), ("pct", 4.936), ("bps", 281.0))],
      ["0.00%", "0.00%", "0 bp", "-0.42%", "-12 bp", "4.94%", "281 bp"])
check("facts: no -0 bp, no -0.00×", [facts.display(v, u) for u, v in (("bps", -0.3), ("bps", -12), ("multiple", -0.001), ("multiple", -1.5), ("ratio", 0.001))], ["0 bp", "-12 bp", "0.00×", "-1.50×", "0.001"])
print(f"freshness of the API: {n - fails}/{n}"); sys.exit(1 if fails else 0)
