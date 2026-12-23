"""scripts/user_valuation.py on small false filings and a false Yahoo: each trap that once gave a wrong figure is a case. No network."""
import copy, datetime, json, os, re, shutil, subprocess, sys, tempfile, types
from pathlib import Path
import pandas as pd
import requests
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT / "scripts")]
os.environ["EDGAR_CONTACT_EMAIL"] = ""                    # a fixture that is missing must fail, never go to the network
# the engine's own cache may already be there: what counts is that this test leaves both folders as it found them
on_disk = lambda: {f.relative_to(ROOT).as_posix(): (f.stat().st_size, f.stat().st_mtime_ns) for d in ("data", "sainhe_backend/cache", "sainhe_backend/data") for f in (ROOT / d).rglob("*") if f.is_file() and "__pycache__" not in f.parts}
START = on_disk()
import user_valuation as V
bad = 0
def ok(c, n, why=""):
    global bad; bad += not c; print("✓" if c else "✗", n, "" if c else f"→ {str(why)[:900]}")
TODAY = datetime.date(2026, 12, 23); YEARS = (2023, 2024, 2025)

# ---- one company, worked out by hand for the last year: debt 200, net debt 100, capital 900, free cash flow 220 − 60 − 10 = 150, price 20 × 100 shares
#      cost of equity 4 % + 1 × 5 % = 9 %; WACC 0.09 × 2000/2200 + 0.05 × 0.8 × 200/2200; growth (WACC × 2100 − 150) / 2250
W = .09 * 2000 / 2200 + .05 * .8 * 200 / 2200
HAND = {"wacc": W, "implied_growth": (W * 2100 - 150) / 2250, "roic": 160 / 900, "sgr": 160 / 900 * (60 - 50 + 10) / 160, "epv_vs_price_pct": (160 / W - 100) / 100 / 20 - 1}
LINES = {  # name: (tag of the filing, IFRS tag, flow?, statement of Yahoo, row of Yahoo, values of 2023, 2024, 2025)
    "revenue": ("Revenues", "Revenue", 1, "income_stmt", "Total Revenue", (900, 950, 1000)), "ebit": ("OperatingIncomeLoss", "ProfitLossFromOperatingActivities", 1, "income_stmt", "Total Operating Income As Reported", (180, 190, 200)),
    "interest": ("InterestExpense", "FinanceCosts", 1, "income_stmt", "Interest Expense", (10, 10, 10)), "pretax": ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", "ProfitLossBeforeTax", 1, "income_stmt", "Pretax Income", (170, 180, 190)),
    "tax": ("IncomeTaxExpenseBenefit", "IncomeTaxExpenseContinuingOperations", 1, "income_stmt", "Tax Provision", (34, 36, 38)), "ni": ("NetIncomeLoss", "ProfitLoss", 1, "income_stmt", "Net Income Common Stockholders", (136, 144, 152)),
    "eps": ("EarningsPerShareDiluted", "DilutedEarningsLossPerShare", 1, "income_stmt", "Diluted EPS", (1.36, 1.44, 1.52)), "shares": ("WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageDilutedNumberOfOrdinarySharesOutstanding", 1, "income_stmt", "Diluted Average Shares", (100, 100, 100)),
    "ocf": ("NetCashProvidedByUsedInOperatingActivities", "CashFlowsFromUsedInOperatingActivities", 1, "cashflow", "Operating Cash Flow", (200, 210, 220)), "capex": ("PaymentsToAcquirePropertyPlantAndEquipment", "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", 1, "cashflow", "Purchase Of PPE", (55, 58, 60)),
    "sbc": ("ShareBasedCompensation", "AdjustmentsForSharebasedPayments", 1, "cashflow", "Stock Based Compensation", (10, 10, 10)), "da": ("DepreciationDepletionAndAmortization", "DepreciationAndAmortisationExpense", 1, "cashflow", "Depreciation And Amortization", (45, 48, 50)),
    "cash": ("CashAndCashEquivalentsAtCarryingValue", "CashAndCashEquivalents", 0, "balance_sheet", "Cash And Cash Equivalents", (80, 90, 100)), "liquid": (None, None, 0, "balance_sheet", "Cash Cash Equivalents And Short Term Investments", (80, 90, 100)),
    "ar": ("AccountsReceivableNetCurrent", "TradeAndOtherCurrentReceivables", 0, "balance_sheet", "Accounts Receivable", (90, 95, 100)), "inventory": ("InventoryNet", "Inventories", 0, "balance_sheet", "Inventory", (70, 75, 80)), "ap": ("AccountsPayableCurrent", "TradeAndOtherCurrentPayables", 0, "balance_sheet", "Accounts Payable", (60, 60, 60)),
    "ltd": ("LongTermDebtNoncurrent", "NoncurrentPortionOfNoncurrentBorrowings", 0, "balance_sheet", "Long Term Debt", (150, 150, 150)), "std": ("DebtCurrent", "CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings", 0, "balance_sheet", "Current Debt", (50, 50, 50)),
    "debt": (None, None, 0, "balance_sheet", "Total Debt", (200, 200, 200)), "equity": ("StockholdersEquity", "Equity", 0, "balance_sheet", "Stockholders Equity", (700, 750, 800)), "liab": ("Liabilities", "Liabilities", 0, "balance_sheet", "Total Liabilities Net Minority Interest", (500, 500, 500)),
    "assets": ("Assets", "Assets", 0, "balance_sheet", "Total Assets", (1200, 1250, 1300)), "current": ("AssetsCurrent", "CurrentAssets", 0, "balance_sheet", "Current Assets", (300, 310, 320))}
PER = {"eps": "/shares", "shares": None}
YAHOO, SEC = {}, {"ticker_map": {}}


def fact(d, tax, tag, unit, y, v, accn, flow, form, filed=None, end=None):
    end = end or f"{y}-12-31"; start = str(datetime.date.fromisoformat(end) - datetime.timedelta(days=364))
    d["facts"].setdefault(tax, {}).setdefault(tag, {"units": {}})["units"].setdefault(unit, []).append({"val": v, "end": end, "accn": accn, "form": form, "filed": filed or f"{int(accn[11:13]) + 2000}-02-20", **({"start": start} if flow else {})})


def filing(cik, form="10-K", cur="USD", k=1, n=1, ifrs=False, drop=(), change=None, years=YEARS, titles=(("Common Stock, $0.01 par value", None),), sic="3711", number="001-1", ticker="T", all_shares=None, tickers=None):
    """a false company at the SEC: k multiplies the money, n the shares; one report a year, each with the three years it compares"""
    d = {"facts": {}}; tax = "ifrs-full" if ifrs else "us-gaap"
    for name, (gaap, ifr, flow, _, _, vals) in LINES.items():
        tag = ifr if ifrs else gaap
        if not tag or name in drop: continue
        vals = (change or {}).get(name, vals)
        for i, y in enumerate(years):
            if vals[i] is None: continue
            unit = "shares" if name == "shares" else cur + PER.get(name, "")
            fact(d, tax, tag, unit, y, vals[i] * (n if name == "shares" else k / n if name == "eps" else k), f"0000000001-{y + 1 - 2000}-{cik:06}", flow, form)
    last = years[-1]; accn = f"0000000001-{last + 1 - 2000}-{cik:06}"
    SEC["ticker_map"][str(len(SEC["ticker_map"]))] = {"cik_str": cik, "ticker": ticker, "title": "FALSE CO"}
    SEC[f"companyfacts:{cik}"] = d
    SEC[f"submissions:{cik}"] = {"sic": sic, "entityType": "operating", "tickers": tickers or [ticker], "filings": {"files": [], "recent": {
        "form": ["8-K", form], "accessionNumber": ["0000000001-26-999999", accn], "filingDate": [f"{last + 1}-03-01", f"{last + 1}-02-20"], "reportDate": ["", f"{last}-12-31"], "isXBRL": [0, 1], "primaryDocument": ["x.htm", "annual.htm"], "fileNumber": ["001-1", number]}}}
    rows = [("Document Type", form), ("Entity Common Stock, Shares Outstanding", f"{all_shares or 100 * n:,}")] + [r for t, s in titles for r in (("Title of 12(b) Security", t), ("Trading Symbol", s or ticker) if s != "" else ("No Trading Symbol Flag", "true"))]
    SEC[f"report:{accn}"] = "<p>Annual report</p>"
    SEC[f"cover:{accn}"] = "<table>" + "".join(f'<tr><td class="pl"><a>{a}</a></td><td class="text">{b}<span></span></td><td></td></tr>' for a, b in rows) + "</table>"
    return d


def market(ticker, cur="USD", fin="USD", k=1, n=1, price=20.0, cap=None, drop=(), change=None, years=YEARS, beta=1, **info):
    """the same company at Yahoo Finance"""
    st = {"income_stmt": {}, "balance_sheet": {}, "cashflow": {}}
    for name, (_, _, _, stmt, row, vals) in LINES.items():
        if name in drop: continue
        vals = (change or {}).get(name, vals); st[stmt][row] = {pd.Timestamp(f"{y}-12-31"): None if v is None else v * (n if name == "shares" else k / n if name == "eps" else k) for y, v in reversed(list(zip(years, vals)))}
    YAHOO[ticker] = {**{s: pd.DataFrame.from_dict(r, orient="index") for s, r in st.items()}, "beta": beta, "info": {
        "quoteType": "EQUITY", "currency": cur, "financialCurrency": fin, "currentPrice": price, "marketCap": 2000 if cap is None else cap, "industry": "Auto Parts", "sector": "Consumer Cyclical", "regularMarketTime": 1797973200, "marketState": "CLOSED", **info}}


DAYS = pd.bdate_range("2018-01-01", "2026-12-22")
def path(beta):
    p, out = 100.0, []
    for i in range(len(DAYS)): p *= 1 + beta * ((i * 37 % 11) - 5) / 1500; out.append(p)
    return pd.DataFrame({"Close": out}, index=DAYS)
PATHS = {}
class Ticker:
    def __init__(self, t, session=None):
        self.t = t; self.f = YAHOO.get(t) or {"info": {}, "beta": 1}
    info = property(lambda s: s.f["info"]); splits = property(lambda s: pd.Series(s.f.get("splits", {}), dtype=float))
    income_stmt = property(lambda s: s.f.get("income_stmt", pd.DataFrame())); balance_sheet = property(lambda s: s.f.get("balance_sheet", pd.DataFrame())); cashflow = property(lambda s: s.f.get("cashflow", pd.DataFrame()))
    def history(self, period=None, auto_adjust=True):
        if self.t in FX: return pd.DataFrame({"Close": [FX[self.t]] * len(DAYS)}, index=DAYS)
        if self.t.endswith("=X"): return pd.DataFrame({"Close": []}, index=DAYS[:0])
        if self.f.get("mute"): return pd.DataFrame({"Close": []}, index=DAYS[:0])
        b = self.f["beta"]; h = PATHS.setdefault(b, path(b))
        if self.f.get("idle"): h = h.copy(); h["Close"] = h["Close"].where(h.index.month % 2 == 1).ffill()       # one month in two without a trade
        for d in self.f.get("holes", ()): h = h.drop(pd.Timestamp(d))
        for d, x in ({} if auto_adjust else self.f.get("closes", {})).items(): h = h.copy(); h.loc[pd.Timestamp(d), "Close"] = x
        return h[-300:] if self.f.get("young") else h
FX = {"USDCNY=X": 7.0, "USDCAD=X": 1.25, "GBPUSD=X": 1.25}
sys.modules["yfinance"] = types.SimpleNamespace(Ticker=Ticker, set_tz_cache_location=lambda p: None)
V.start(); V.P._yf_session = lambda: None; V.yahoo_currency = lambda t: YAHOO[t].get("code", YAHOO[t]["info"].get("financialCurrency")); V.published = lambda t, name: name in YAHOO[t].get("hidden", ())      # hidden: Yahoo Finance has the statement, this time it did not come
from compute import market_inputs
from edgar.edgar_client import EdgarClient
rate = lambda c, r=.04, **k: {"rf": r, "source": "sainhe macro.json", "currency": c, "field": "x", "proxy": False, **k}
market_inputs._cache.update(macro={}, rf_USD=rate("USD"), rf_CNY=rate("CNY"), rf_CAD=rate("CAD"), rf_GBP=rate("GBP"), rf_BRL=rate("BRL", proxy=True, proxy_reason="no_source"), erp={"erp": .05, "date": "2026-12-01", "source": "Damodaran", "url": "u"})
client = EdgarClient(":memory:", offline_fixtures=SEC)
ALL = {}
def val(t, c=None): ALL[t] = v = V.value(t, c or client, TODAY); return v
num = lambda v, f: v["figures"][f]["value"]; why = lambda v, f: v["figures"][f]["reason"] or ""
near = lambda v, H=HAND, only=None: [f"{f}: {num(v, f)} against {x:.6f} ({why(v, f)})" for f, x in H.items() if f in (only or H) and (num(v, f) is None or abs(num(v, f) - x) > 2e-4)]
none = lambda v, *f: [f"{x} = {num(v, x)}" for x in f if num(v, x) is not None or not why(v, x)]
PRICED = ("implied_growth", "wacc", "epv_vs_price_pct")

# ---- the rule, on a company without a trap
filing(1, ticker="PLAIN"); market("PLAIN"); v = val("PLAIN")
ok(v["level"] == "filing" and not near(v), "a plain company: every figure is the one worked out by hand", near(v))
ok(all((f["fiscal_year"], f["currency"], f["filing"]) == (2025, "USD", "https://www.sec.gov/Archives/edgar/data/1/000000000126000001/annual.htm") for f in [*v["figures"].values(), *v["accounts"].values()]), "each figure carries its fiscal year, its currency and the address of its filing", v["figures"]["roic"])
ok(v["label"] == "automatic, not reviewed" and "automatic, not reviewed" in V.lines(v)[0]["text"] and "10-K" in V.lines(v)[0]["text"] and v["fiscal_year_end"] == "2025-12-31", "it says it is automatic and where it comes from", V.lines(v))
ok({k: x["value"] for k, x in v["accounts"].items()} == {"revenue": 1000, "net_income": 152, "total_debt": 200, "shares_diluted": 100}, "the accounts behind them are given", v["accounts"])
ok({"revenue", "total_debt", "fcf", "nopat", "capital"} <= set(v["checked"]), "and what was compared with a second source", v["checked"])

# ---- the price and the accounts are not in the same money, one receipt is not one share
adr = "American Depositary Shares, each representing eight Class A Ordinary Shares"
d = filing(2, "20-F", "CNY", 7, 8, ticker="ADR", titles=(("Class A Ordinary Shares, par value US$0.0001", ""), (adr, "ADR")))
for x in ("Assets", "Revenues", "NetIncomeLoss"): fact(d, "us-gaap", x, "USD", 2025, 1000, "0000000001-26-000002", x != "Assets", "20-F")
market("ADR", fin="CNY", k=7, n=8); v = val("ADR")
ok(not near(v) and v["currency"] == "CNY" and v["accounts"]["revenue"]["value"] == 7000, "accounts in yuan, price in dollars, 8 shares in a receipt, a translation in dollars beside: the same figures", near(v))
FX.pop("USDCNY=X"); v = val("ADR"); FX["USDCNY=X"] = 7.0
ok(not none(v, *PRICED) and "exchange rate" in why(v, "implied_growth") and num(v, "roic"), "no exchange rate today: nothing built on the price", v["figures"])
for i, (title, word) in enumerate((("American Depositary Shares", "how many"), ("American Depositary Shares, two of which represent one Ordinary Share", "how many"), ("Depositary Shares, each representing 1/1,000th of a share of 5% Series A Preferred Stock", "not an ordinary share"),
                                   ("Warrants, each exercisable for one share of Common Stock", "not an ordinary share"), ("Units, each consisting of one Class A ordinary share and one right", "not an ordinary share"), ("7.75% Senior Notes due 2029", "not an ordinary share"))):
    filing(10 + i, "20-F", ticker=f"LINE{i}", titles=((title, None),)); market(f"LINE{i}"); v = val(f"LINE{i}")
    ok(v["level"] == "none" and word in v["reason"] if "not an" in word else not none(v, *PRICED) and word in why(v, "wacc"), f"« {title[:60]} »: no figure for that line", v)
for title, r in (("American Depositary Shares, each representing one-half of one ordinary share", .5), ("ADSs (each representing the right to receive 1/4 of a common share)", .25), ("American depositary shares (one American depositary share representing twenty (20) ordinary shares)", 20), ("American Depositary Shares, each representing 0.1 ordinary share", .1),
                 ("Common Stock, par value $.01, and Preferred Stock Purchase Rights", 1), ("American Depositary Receipts, each representing one B Share", 1), ("American Depositary Shares, each representing a B Share", 1), ("Common Units representing limited partner interests", 1), ("American Depositary Shares, every five of which represent two ordinary shares", None), ("American Depositary Shares, each representing approximately 3 shares", None)):
    ok(V.ratio(title)[0] == r, f"« {title[:70]} » is {r}", V.ratio(title))
filing(20, ticker="OTHER", titles=(("Class A Common Stock", "AAA"), ("Class B Common Stock", "BBB")), tickers=["AAA", "BBB", "OTHER"]); market("OTHER"); v = val("OTHER")
ok(not none(v, *PRICED) and "does not name" in why(v, "wacc"), "a ticker the report does not name: nothing built on the price", v)
filing(22, ticker="NOTITLE", titles=(("", None),)); market("NOTITLE"); v = val("NOTITLE")
ok(not near(v), "a 10-K whose only line has a symbol and no title: the common stock, the market value still has to agree", near(v))
filing(23, ticker="NOTITLE2", titles=(("", None), ("Class B Common Stock", "BBB"))); market("NOTITLE2"); v = val("NOTITLE2")
ok(not none(v, *PRICED) and "does not say what" in why(v, "wacc") and "no title" != why(v, "wacc"), "two lines, this one without a title: nothing built on the price, and a reason a reader understands", v["figures"]["wacc"])
filing(21, "40-F", "CAD", 1.25, ifrs=True, ticker="MAPLE", titles=(("Common Shares, no par value", None),)); market("MAPLE", fin="CAD", k=1.25); v = val("MAPLE")
ok(not near(v) and v["currency"] == "CAD", "a 40-F in IFRS, in Canadian dollars", near(v))

# ---- the shares
filing(30, ticker="CLASSES"); market("CLASSES", cap=5200, drop=("shares", "eps")); v = val("CLASSES")
ok(not none(v, *PRICED) and "2,000" in why(v, "wacc") and "5,200" in why(v, "wacc") and not near(v, only=("roic",)), "the shares of one class only: market value 2,000 against 5,200, the return on capital stays", v["figures"])
ok(v["accounts"]["shares_diluted"]["value"] == 100, "the cover of the report counts the same shares: the number of the accounts stays", v["accounts"])
filing(24, ticker="AVERAGE", change={"shares": (400, 400, 400)}, all_shares=100); market("AVERAGE", drop=("shares", "eps")); v = val("AVERAGE")
ok(v["accounts"]["shares_diluted"]["value"] is None and "400" in v["accounts"]["shares_diluted"]["reason"] and not none(v, *PRICED) and not near(v, only=("roic", "sgr")), "four times the shares of the cover and of the market: the number is not shown", v["accounts"]["shares_diluted"])
filing(31, ticker="SPLIT"); market("SPLIT", price=5.0); YAHOO["SPLIT"]["splits"] = {pd.Timestamp("2026-06-01"): 4.0}; v = val("SPLIT")
ok(not near(v), "a split after the report: the shares follow", near(v))

filing(25, ticker="NOSPLIT"); market("NOSPLIT", drop=("shares", "eps")); YAHOO["NOSPLIT"]["splits"] = {pd.Timestamp("2026-06-01"): 4.0}; v = val("NOSPLIT")
ok(v["accounts"]["shares_diluted"]["value"] is None and not none(v, *PRICED), "receipts exchanged, called a split by Yahoo Finance: the market still counts 100 shares, 400 is not shown", v["accounts"]["shares_diluted"])
filing(32, ticker="REVERSE", n=10); market("REVERSE", n=10); YAHOO["REVERSE"]["splits"] = {pd.Timestamp("2026-06-01"): .1}; v = val("REVERSE")
ok(not near(v), "ten old shares made one after the report: a split too, not a demerger", near(v))
filing(33, ticker="SPINOFF"); market("SPINOFF"); YAHOO["SPINOFF"]["splits"] = {pd.Timestamp("2026-06-01"): 1.345}; v = val("SPINOFF")
ok(not none(v, *PRICED) and "demerger" in why(v, "implied_growth"), "a demerger after the report: the accounts are those of another company", v["figures"])
filing(34, "20-F", ticker="INSIDE", titles=(("American depositary shares", None),), n=8); market("INSIDE", n=8)
SEC["report:0000000001-26-000034"] = "<html><ix:header>each representing 3 ordinary shares</ix:header><body><p>Title of each class</p><p>American depositary shares, each&nbsp;representing <b>eight</b> ordinary shares</p><p>Item 12</p></body></html>"; v = val("INSIDE")
ok(not near(v), "the number of shares in a receipt, given on the first page of the report only", near(v))
SEC["report:0000000001-26-000034"] += "<p>American depositary shares, each representing two ordinary shares</p>"; v = val("INSIDE")
ok(not none(v, *PRICED) and "how many" in why(v, "wacc"), "two different numbers in the report: none is taken", v["figures"])
TWO = (("Ordinary shares of 20 US cents each", None), ("American Depositary Shares, each representing ten ordinary shares", None))      # Vodafone, HSBC
def two(t, cik, page, cap=True, titles=TWO, n=10):
    filing(cik, "20-F", ticker=t, titles=titles, n=n); market(t, n=n); SEC[f"report:0000000001-26-{cik:06}"] = page
    if not cap: YAHOO[t]["info"].pop("marketCap")
    return val(t)
LINE_ONLY = "<p>Ordinary shares* American Depositary Shares</p><p>* Not for trading, but only in connection with the registration of American Depositary Shares</p>"
for t, cik, cap in (("BOTH", 110, True), ("BOTH2", 111, False)):
    v = two(t, cik, "<p>Annual report</p>", cap); ok(not none(v, *PRICED) and "to an ordinary share and to a receipt" in why(v, "wacc") and v["price"]["shares_per_unit"] is None, "one symbol for an ordinary share and for a receipt of ten: which one is quoted is not certain, nothing built on the price", (v["figures"]["wacc"], v["price"]))
v = two("BOTH3", 112, LINE_ONLY); ok(not near(v) and v["price"]["shares_per_unit"] == 10, "the report says that the ordinary share is not for trading: the quote is the receipt", near(v))
v = two("BOTH4", 113, LINE_ONLY, cap=False); ok(not none(v, *PRICED) and "market value" in why(v, "wacc"), "a receipt without a market value at Yahoo Finance: nothing confirms what one quote stands for", v["figures"]["wacc"])
v = two("BOTH5", 114, LINE_ONLY, titles=(("Ordinary shares", None), ("American Depositary Shares", None))); ok(not none(v, *PRICED) and "how many" in why(v, "wacc"), "a receipt whose number of shares is nowhere: nothing", v["figures"]["wacc"])
v = two("TENFOLD", 115, LINE_ONLY, titles=(("Ordinary shares", None),)); ok(not none(v, *PRICED) and "two sources disagree" in why(v, "wacc") and "changed" not in why(v, "wacc"), "a market value ten times apart: said as it is, without inventing a cause", v["figures"]["wacc"])
v = two("NOTES", 116, "<p>x</p>", titles=(("Ordinary Shares of 25c each", ""), ("4.875% Notes due 2028", "NOTES 28"), ("5.000% Notes due 2034", "NOTES 34")), n=1); ok(v["level"] == "filing" and "does not name" in why(v, "wacc"), "« XYZ 28 » is the symbol of a note, not of the share XYZ", v.get("reason") or v["figures"]["wacc"])
filing(117, ticker="NOCAP"); market("NOCAP"); YAHOO["NOCAP"]["info"].pop("marketCap"); v = val("NOCAP"); ok(not near(v), "no market value at Yahoo Finance, a common stock by its title, the same shares on the cover: confirmed", near(v))
filing(118, ticker="NOCAP4", all_shares=400); market("NOCAP4"); YAHOO["NOCAP4"]["info"].pop("marketCap"); v = val("NOCAP4"); ok(not none(v, *PRICED) and "cover" in why(v, "wacc") and "400" in why(v, "wacc") and v.get("silent"), "four times more shares on the cover: not confirmed", v["figures"]["wacc"])
filing(119, ticker="NOCAP5", titles=()); market("NOCAP5"); YAHOO["NOCAP5"]["info"].pop("marketCap"); v = val("NOCAP5"); ok(not none(v, *PRICED) and v.get("silent"), "no market value and no title on the cover: nothing built on the price", v["figures"]["wacc"])
filing(35, "20-F", ticker="UNNAMED", titles=(("Class A ordinary shares, par value CHF 0.10 per share", ""),)); market("UNNAMED"); v = val("UNNAMED")
ok(not near(v), "a single line on the cover, an ordinary share without its symbol: this one", near(v))
d = filing(36, ticker="LOSSTAG", drop=("shares", "eps", "revenue"))
for i, y in enumerate(YEARS): fact(d, "us-gaap", "WeightedAverageNumberOfShareOutstandingBasicAndDiluted", "shares", y, 100, f"0000000001-{y + 1 - 2000}-000036", 1, "10-K"); fact(d, "us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax", "USD", y, LINES["revenue"][5][i], f"0000000001-{y + 1 - 2000}-000036", 1, "10-K")
market("LOSSTAG"); v = val("LOSSTAG")
ok(not near(v) and v["accounts"]["revenue"]["value"] == 1000, "revenue and shares under the other standard names", near(v))

# ---- the day of the price, while the market is open: Yahoo Finance leaves yesterday out of its days for a few hours
live = dict(marketState="REGULAR", regularMarketPreviousClose=20.0, regularMarketTime=1797973200, currentPrice=21.0)      # 22 December 2026
for i, (t, holes, close, day) in enumerate((("HOLE", ("2026-12-21",), 20.01, "2026-12-21"), ("HOLES", ("2026-12-18", "2026-12-21"), 19.0, None), ("NOHOLE", (), 20.0, "2026-12-21"))):
    filing(26 + i, ticker=t); market(t, **live); YAHOO[t]["holes"] = holes; YAHOO[t]["closes"] = {("2026-12-21", "2026-12-18", "2026-12-17")[len(holes)]: close}; v = val(t)
    ok(v["price"]["value"] == 20 and v["price"]["date"] == day and "None" not in json.dumps(V.lines(v)) and not near(v), f"{len(holes)} day(s) missing: the price is dated {day or 'the last close, without a day'}, never from the day before", (v["price"], V.lines(v)[1]))

# ---- the debt
filing(38, ticker="LEASES", drop=("ltd",)); d = SEC["companyfacts:38"]; [fact(d, "us-gaap", "LongTermDebtAndCapitalLeaseObligations", "USD", y, 150, f"0000000001-{y + 1 - 2000}-000038", 0, "10-K") for y in YEARS]
market("LEASES", change={"debt": (260, 260, 260)}); YAHOO["LEASES"]["balance_sheet"].loc["Capital Lease Obligations"] = 60; YAHOO["LEASES"]["balance_sheet"].loc["Long Term Debt And Capital Lease Obligation"] = 210; v = val("LEASES")
ok(not near(v) and v["accounts"]["total_debt"]["value"] == 200, "a debt whose name says leases, equal to the debt without the rents: no false alarm", near(v))
filing(39, ticker="FINE"); market("FINE", change={"liquid": (80, 90, 110), "std": (50, 50, 53)}); v = val("FINE")
ok(num(v, "implied_growth") is not None and num(v, "roic") is not None and num(v, "wacc") is not None, "a gap that cannot move the figures by 3 % does not empty them", v["figures"])
filing(40, ticker="NOLINE", drop=("ltd", "std")); market("NOLINE", drop=("ltd", "std", "debt")); v = val("NOLINE")
ok(not none(v, *HAND) and "debt" in why(v, "roic"), "interest is paid and no debt is found: unknown, never zero", v["figures"])
filing(41, ticker="HIDDEN", drop=("std",)); market("HIDDEN"); v = val("HIDDEN")
ok(not none(v, *HAND), "a part of the debt that the filing does not tag and the second source shows: unknown", v["figures"])
filing(42, ticker="ONE", drop=("std",), change={"ltd": (200, 200, 200)}); market("ONE", drop=("std",), change={"ltd": (200, 200, 200)}); v = val("ONE")
ok(not near(v) and v["accounts"]["total_debt"]["value"] == 200, "no short-term debt in either source: zero is allowed", near(v))
zero = {"interest": (None,) * 3, "pretax": (180, 190, 200), "tax": (36, 38, 40), "ni": (144, 152, 160)}; free = dict(drop=("ltd", "std", "interest"), change=zero)
d = filing(43, ticker="FREE", **free); market("FREE", drop=("ltd", "std", "debt", "interest"), change=zero); v = val("FREE")
ok(num(v, "wacc") is not None and abs(num(v, "wacc") - .09) < 1e-6 and abs(num(v, "roic") - 160 / 700) < 1e-4, "no debt, no interest, in either source: a company without debt", v["figures"])
market("FREE", drop=("ltd", "std", "interest"), change={**zero, "debt": (300, 300, 300)}); v = val("FREE"); ok(not none(v, "implied_growth", "roic") and v["accounts"]["total_debt"]["value"] is None, "no debt in the filing, 300 elsewhere: unknown", v)
market("FREE", drop=("ltd", "std", "debt", "interest"), change=zero)
fact(d, "us-gaap", "NotesPayableRelatedPartiesClassifiedCurrent", "USD", 2025, 75, "0000000001-26-000043", 0, "10-K"); v = val("FREE")
ok(not none(v, *HAND) and "debt" in why(v, "roic"), "the same with a loan under a tag the engine does not know: unknown", v["figures"])
filing(44, ticker="ALONE"); market("ALONE", drop=("ltd", "std", "debt")); YAHOO["ALONE"]["balance_sheet"] = pd.DataFrame(); v = val("ALONE")
ok(not none(v, "implied_growth", "roic", "wacc") and "second source" in why(v, "roic") and v["accounts"]["revenue"]["value"] == 1000, "a debt that nothing confirms: held back", v["figures"])
d = filing(45, ticker="MIDYEAR", drop=("ltd",)); fact(d, "us-gaap", "LongTermDebtNoncurrent", "USD", 2025, 150, "0000000001-26-000045", 0, "10-K", end="2025-05-14"); market("MIDYEAR"); v = val("MIDYEAR")
ok(not none(v, "roic", "implied_growth"), "the amount of a loan on the day it was signed is not the debt at the end of the year", v["figures"])
filing(46, ticker="USURY", change={"interest": (10, 10, 90), "pretax": (170, 180, 110), "tax": (34, 36, 22), "ni": (136, 144, 88), "eps": (1.36, 1.44, .88)}); market("USURY", change={"interest": (10, 10, 90), "pretax": (170, 180, 110), "tax": (34, 36, 22), "ni": (136, 144, 88), "eps": (1.36, 1.44, .88)}); v = val("USURY")
ok(not none(v, *PRICED) and "45.0%" in why(v, "wacc"), "interest of 45 % of the debt left at the end of the year: no cost of capital", v["figures"])

filing(47, ticker="UNTAGGED", drop=("interest",)); market("UNTAGGED"); v = val("UNTAGGED")
ok(not none(v, *PRICED) and "interest" in why(v, "wacc") and "0 in the filing" not in why(v, "implied_growth") and not near(v, only=("roic",)), "interest absent from the filing: said absent, not zero", v["figures"])
filing(48, ticker="DEARER"); market("DEARER", change={"interest": (10, 10, 40)}); v = val("DEARER")
ok(not none(v, *PRICED) and "Yahoo" in why(v, "wacc"), "the interest of the second source moves the cost of capital by more than 3 %: held back", v["figures"])

# ---- the year
filing(50, ticker="LATE", years=(2022, 2023, 2024)); market("LATE", years=(2022, 2023, 2024)); v = val("LATE")
ok(v["level"] == "none" and "2024-12-31" in v["reason"] and "18 months" in v["reason"], "accounts older than 18 months: nothing", v)
filing(51, ticker="LOST", change={"revenue": (900, None, None)}); market("LOST"); v = val("LOST")
ok(v["fiscal_year"] == 2025 and v["accounts"]["revenue"]["value"] is None and "revenue" in v["accounts"]["revenue"]["reason"], "a revenue line lost since 2023 never brings back the year 2023", v)
d = filing(52, ticker="FRESH", years=(2023, 2024)); accn = "0000000001-26-000077"; r = SEC["submissions:52"]["filings"]["recent"]
for k, x in dict(form="10-K", accessionNumber=accn, filingDate="2026-02-20", reportDate="2025-12-31", isXBRL=1, primaryDocument="annual.htm", fileNumber="001-1").items(): r[k].insert(0, x)
SEC[f"cover:{accn}"] = SEC["cover:0000000001-25-000052"]; SEC[f"index:{accn}"] = {"directory": {"item": [{"name": "t_htm.xml"}]}}
ctx = "".join(f'<context id="f{y}"><entity><identifier scheme="s">1</identifier></entity><period><startDate>{y}-01-01</startDate><endDate>{y}-12-31</endDate></period></context><context id="i{y}"><entity><identifier scheme="s">1</identifier></entity><period><instant>{y}-12-31</instant></period></context>' for y in YEARS)
SEC[f"instance:{accn}"] = ('<xbrl xmlns="http://www.xbrl.org/2003/instance" xmlns:g="http://fasb.org/us-gaap/2025" xmlns:iso4217="http://www.xbrl.org/2003/iso4217" xmlns:xbrli="http://www.xbrl.org/2003/instance">' + ctx + '<unit id="USD"><measure>iso4217:USD</measure></unit><unit id="shares"><measure>xbrli:shares</measure></unit>'
    + "".join(f'<g:{g} contextRef="{"f" if fl else "i"}{y}" unitRef="{"shares" if n == "shares" else "USD"}">{v_[i]}</g:{g}>' for n, (g, _, fl, _, _, v_) in LINES.items() if g and n != "eps" for i, y in enumerate(YEARS)) + "</xbrl>")
market("FRESH"); v = val("FRESH")
ok(v["fiscal_year"] == 2025 and not near(v) and v["filing"]["url"].endswith("/000000000126000077/annual.htm"), "a report the SEC has not put in its tables yet: read in the report itself", near(v) if v["figures"] else v)
d = filing(53, ticker="AMENDED", change={"ocf": (200, 210, 400)}); fact(d, "us-gaap", "NetCashProvidedByUsedInOperatingActivities", "USD", 2025, 220, "0000000001-26-000099", 1, "10-K/A", filed="2026-06-01"); market("AMENDED"); v = val("AMENDED")
ok(not near(v), "a figure corrected in an amended report: the corrected one", near(v))
d = filing(54, ticker="AGENT", change={"ocf": (200, 210, 220)}); fact(d, "us-gaap", "StockholdersEquity", "USD", 2024, 999, "0009999999-24-000001", 0, "10-K", filed="2025-02-20"); market("AGENT"); v = val("AGENT")
ok(not near(v), "the last filed wins, whatever the number of the agent who filed it", near(v))

# ---- the cash
burn = {"ocf": (-20, -30, -40)}; filing(60, ticker="BURN", change=burn); market("BURN", change=burn); v = val("BURN")
ok(not none(v, "implied_growth") and "zero or negative" in why(v, "implied_growth") and not near(v, only=("roic", "wacc", "sgr", "epv_vs_price_pct")), "cash going out every year: no growth can be read, the rest stays", v["figures"])
filing(61, ticker="STOCKPAY", drop=("sbc",)); market("STOCKPAY"); v = val("STOCKPAY")
ok(not none(v, "implied_growth") and "160" in why(v, "implied_growth") and "150" in why(v, "implied_growth"), "share-based pay absent from the filing and present elsewhere: not taken as zero", v["figures"])
filing(62, ticker="TREASURY"); market("TREASURY", change={"liquid": (80, 90, 400)}); v = val("TREASURY")
ok(not none(v, "implied_growth", "roic"), "short-term investments the engine does not see: held back", v["figures"])

# ---- the tags, the second source
d = filing(70, ticker="UNKNOWN", drop=tuple(LINES)); fact(d, "us-gaap", "SalesOfItsOwnKind", "USD", 2025, 1000, "0000000001-26-000070", 1, "10-K"); market("UNKNOWN"); v = val("UNKNOWN")
ok(v["level"] == "secondary" and not near(v) and "secondary source" in V.lines(v)[0]["text"] and "Yahoo" in v["source"] and v["why_secondary"], "a report whose lines are not known: Yahoo's accounts, said to be a secondary source", v)
filing(71, ticker="WRONG", change={"ocf": (200, 210, 330)}); market("WRONG"); v = val("WRONG")
ok(not none(v, "implied_growth") and "260" in why(v, "implied_growth") and "150" in why(v, "implied_growth") and not near(v, only=("roic", "wacc")), "two sources disagree: held back with both numbers, what does not depend on it stays", v["figures"])
filing(73, ticker="PREFERRED"); market("PREFERRED", change={"ni": (100, 110, 120)}); YAHOO["PREFERRED"]["income_stmt"].loc["Net Income"] = pd.Series({pd.Timestamp("2025-12-31"): 152.0}); v = val("PREFERRED")
ok(v["accounts"]["net_income"]["value"] == 152, "net income before the dividends of the preferred shares, in both sources: no false alarm", v["accounts"])
filing(74, ticker="NOSALES", drop=("revenue",)); market("NOSALES", drop=("revenue",)); v = val("NOSALES")
ok(not none(v, "roic") and "revenue" in why(v, "roic"), "a company without revenue: the return is not measured, and it says so", v["figures"])
filing(72, ticker="NOEBIT", drop=("ebit",)); market("NOEBIT", drop=("ebit",)); YAHOO["NOEBIT"]["income_stmt"].loc["EBIT"] = pd.Series(dict(zip(YAHOO["NOEBIT"]["income_stmt"].columns, (200, 190, 180)))); v = val("NOEBIT")
ok(not near(v) and any("pre-tax" in n for n in v["notes"]), "no operating income line: pre-tax income plus interest, and it is said", v)

# ---- the cost of capital
filing(80, ticker="WILD"); market("WILD", beta=6); v = val("WILD")
ok(not none(v, *PRICED) and "20%" in why(v, "wacc") and "plausible" in why(v, "wacc") and not near(v, only=("roic", "sgr")), "a cost of capital outside the bounds: empty, never brought back to the bound", v["figures"])
filing(81, ticker="YOUNG"); market("YOUNG"); YAHOO["YOUNG"]["young"] = True; v = val("YOUNG")
ok(not none(v, *PRICED) and "beta" in why(v, "wacc"), "a price too young for a beta: no beta of 1 put in its place", v["figures"])
filing(84, ticker="IDLE"); market("IDLE"); YAHOO["IDLE"]["idle"] = True; v = val("IDLE")
ok(not none(v, *PRICED) and "did not move" in why(v, "wacc") and not near(v, only=("roic", "sgr")), "a price that stands still for weeks: no beta can be measured on it", v["figures"])
filing(82, "20-F", "BRL", ticker="BRASIL"); market("BRASIL", cur="BRL", fin="BRL"); v = val("BRASIL")
ok(not none(v, *PRICED) and "BRL" in why(v, "wacc"), "no 10-year rate followed for that currency: no dollar rate in its place", v["figures"])
filing(83, ticker="FALLBACK"); market("FALLBACK"); keep = market_inputs._cache["erp"]; market_inputs._cache["erp"] = {"erp": .05, "date": None, "url": None, "source": "convention 5% (Damodaran file unavailable)"}; v = val("FALLBACK"); market_inputs._cache["erp"] = keep
ok(not none(v, *PRICED) and "premium" in why(v, "wacc"), "the risk premium did not answer: no convention in its place", v["figures"])
src = (ROOT / "scripts/measure_site.py").read_text(encoding="utf-8"); B = eval(re.search(r'\bB = (\{"wacc".*?\})\n', src)[1]); c = V.cover('<tr><td>Title of 12(b) Security</td><td>[1]</td><td></td></tr><tr><td>Title of 12(b) Security</td><td>Common Stock</td><td>Warrants</td></tr><tr><td>Trading Symbol</td><td>AB</td><td>ABW</td></tr>'); ok([(x["title"], x["symbol"]) for x in c["lines"]] == [("Common Stock", "AB"), ("Warrants", "ABW")], "two lines side by side on a cover, a footnote is not a line", c)
row = lambda *r: "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in r); item = ("Document Information [Line Items]", "&#160;")
c = V.cover(row(("Trading Symbol", "AB"), ("Title of 12(b) Security", "Common Stock"), ("Security Exchange Name", "NYSE"))); ok(c["lines"] == [{"title": "Common Stock", "symbol": "AB"}], "the symbol before the title: one line, not two", c)
c = V.cover(row(item, ("Trading Symbol", "AB"), ("Title of 12(b) Security", "American Depositary Shares"), item, ("Title of 12(b) Security", "Common Stock"), ("No Trading Symbol Flag", "true"))); ok([(x["title"], x["symbol"]) for x in c["lines"]] == [("American Depositary Shares", "AB"), ("Common Stock", "")], "two lines, the first one with its symbol first", c)
c = V.cover(row(("Title&#160;of&#160;each&#160;class", "Common Stock"), ("Trading Symbol", "AB"))); ok(c["lines"] == [{"title": "Common Stock", "symbol": "AB"}], "« Title of each class » is the title", c)
c = V.cover(row(item, ("Title of 12(b) Security", ""), ("Trading Symbol", "AB"), item, ("Title of 12(b) Security", "Class B Common Stock"), ("Trading Symbol", "ABB"))); ok([(x["title"], x["symbol"]) for x in c["lines"]] == [("", "AB"), ("Class B Common Stock", "ABB")], "a title left out does not take the next one", c)
ok(V.BOUNDS == B, "the bounds are those of the audit of the site", (V.BOUNDS, B))

# ---- nothing to value
for t, i, word in (("ETF", {"quoteType": "ETF"}, "fund"), ("BTC-USD", {"quoteType": "CRYPTOCURRENCY"}, "crypto"), ("^IDX", {"quoteType": "INDEX"}, "index"), ("EURUSD=X", {"quoteType": "CURRENCY"}, "currency"), ("BANK.PA", {"industry": "Banks - Regional"}, "bank"), ("ASSUR.PA", {"industry": "Insurance - Life"}, "insurer"),
                   ("TRUST.L", {"industry": "Asset Management"}, "fund"), ("VAGUE.L", {"industry": None}, "business")):
    market(t, **i); FX.pop(t, None); v = val(t); ok(v["level"] == "none" and word in v["reason"] and not v["figures"] and "N/D" in V.lines(v)[0]["text"] and "automatic, not reviewed" in V.lines(v)[0]["text"], f"{t}: N/D, with the reason", v)
for i, (t, k, word) in enumerate((("BANK", {"sic": "6022"}, "bank"), ("INSURER", {"sic": "6331"}, "insurer"), ("LENDER", {"sic": "6141"}, "lender"), ("BROKER", {"sic": "6211"}, "broker"), ("BDC", {"sic": "", "number": "814-00663"}, "fund"), ("BLANK", {"sic": "6770"}, "blank-check"), ("MINER", {"sic": "6199"}, None))):
    filing(90 + i, ticker=t, **k); market(t); v = val(t); ok(v["level"] == "none" and word in v["reason"] if word else v["level"] == "filing", f"{t} in the register of the SEC: " + ("N/D, with the reason" if word else "« finance services » is no lender by itself"), v)
filing(99, ticker="CEF"); SEC["submissions:99"]["filings"]["recent"]["form"] = ["N-CSR", "NPORT-P"]; market("CEF"); v = val("CEF"); ok(v["level"] == "none" and "fund" in v["reason"], "a closed-end fund, a share for Yahoo: N/D", v)

# ---- Yahoo's accounts alone
market("SUR.PA", cur="CNY", fin="CNY"); v = val("SUR.PA")
ok(v["level"] == "secondary" and not near(v) and v["filing"]["url"].startswith("https://finance.yahoo.com/") and "secondary source" in V.lines(v)[0]["text"], "a company outside the SEC: the same figures, marked secondary source", near(v))
def no_total(t): YAHOO[t]["income_stmt"] = YAHOO[t]["income_stmt"].rename(index={"Total Revenue": "Operating Revenue"}); return YAHOO[t]["income_stmt"]      # what Yahoo Finance gives since December 2026
market("WHOLE.PA", cur="CNY", fin="CNY"); d = no_total("WHOLE.PA"); d.loc["Cost Of Revenue"] = 300; d.loc["Gross Profit"] = 400; v = val("WHOLE.PA")
ok(v["accounts"]["revenue"]["value"] == 700 and not near(v), "no total revenue at Yahoo Finance: its gross profit plus its cost of revenue, not the operating revenue, which is another number", v["accounts"])
def rents(t, total, leases, **rows):
    market(t, cur="CNY", fin="CNY", drop=("ltd",), change={"debt": (total,) * 3}); b = YAHOO[t]["balance_sheet"]; b.loc["Long Term Debt And Capital Lease Obligation"] = 210
    if leases: b.loc["Capital Lease Obligations"] = leases
    return val(t)
v = rents("RENTS.PA", 280, 80); ok(v["accounts"]["total_debt"]["value"] == 200 and not near(v), "long rents in the debt of Yahoo Finance and short ones out of it: all of them out", v["accounts"]["total_debt"])
v = rents("RENTS2.PA", 260, None); ok(v["accounts"]["total_debt"]["value"] == 260, "rents never told apart: the whole debt, as Yahoo Finance gives it", v["accounts"]["total_debt"])
v = rents("RENTS3.PA", 300, None); ok(v["accounts"]["total_debt"]["value"] is None and not none(v, *HAND), "the parts do not make the whole: the debt is unknown", v["accounts"]["total_debt"])
market("PART.PA", cur="CNY", fin="CNY"); no_total("PART.PA"); v = val("PART.PA")
ok(v["accounts"]["revenue"]["value"] is None and "operating revenue" in v["accounts"]["revenue"]["reason"] and not near(v), "the operating revenue alone: not shown as the revenue, the figures do not use it", v["accounts"])
market("TWO.PA", cur="CNY", fin="CNY"); YAHOO["TWO.PA"]["code"] = "USD"; v = val("TWO.PA"); ok(v["level"] == "none" and "CNY" in v["reason"] and "USD" in v["reason"], "two currencies given for the same accounts: nothing", v)
market("ADR8.PA", cap=16000); v = val("ADR8.PA"); ok(not none(v, *PRICED), "a receipt of several shares outside the SEC: nothing built on the price", v["figures"])
market("PENCE.L", cur="GBp", fin="GBP", price=2000.0); v = val("PENCE.L"); ok(not near(v), "a price in pence, accounts in pounds", near(v))
market("LOAN.PA", cur="CNY", fin="CNY", drop=("ltd", "std", "debt")); v = val("LOAN.PA"); ok(not none(v, *HAND), "interest paid and no debt at Yahoo: unknown", v["figures"])
market("OLD.PA", years=(2022, 2023, 2024)); v = val("OLD.PA"); ok(v["level"] == "none" and "18 months" in v["reason"], "Yahoo's accounts older than 18 months: nothing", v)

# ---- a company of the site: the figures of the site
row = next(r for r in json.loads((ROOT / "data/stock/valuation_map.json").read_text(encoding="utf-8"))["rows"] if r["ticker"] == "KO"); v = val("KO")
ok(num(v, "wacc") == row["wacc"] and num(v, "implied_growth") == row["implied_growth"] and num(v, "roic") == row["roic_by_year"][str(row["rdcf"]["fiscal_year"])] and v["filing"]["url"].startswith("https://www.sec.gov/"), "a company of the site shows the figures of the site", v)
ok("not reviewed" not in json.dumps([v["label"], V.lines(v)]) and "Stock Analysis" in V.lines(v)[0]["text"], "and does not say « not reviewed » of a company that is", V.lines(v)[0]); RIV = json.loads((ROOT / "data/stock/rivals/rivals_map.json").read_text(encoding="utf-8"))["rows"]
diff = [(r["ticker"], k) for r in RIV for k in ("revenue", "net_income", "total_debt") if V.site(r["ticker"])["accounts"][k]["value"] != V.num(r["accounts"][k])]; ok(not diff, "an account the site withholds for a rival is not given here", diff)
ok("not reviewed" in V.lines(val("AMD"))[0]["text"], "a rival is read by the engine alone: it says so", V.lines(ALL["AMD"])[0])

# ---- a source that does not answer today is not a figure that does not exist
def again(t):
    try: val(t); return False
    except V.Again: ALL.pop(t, None); return True
for i, name in enumerate(("income_stmt", "balance_sheet", "cashflow")):
    filing(120 + i, ticker=f"MUTE{i}"); market(f"MUTE{i}"); YAHOO[f"MUTE{i}"][name] = pd.DataFrame(); YAHOO[f"MUTE{i}"]["hidden"] = (name,); ok(again(f"MUTE{i}"), f"{name} of Yahoo Finance empty tonight, not yesterday: asked again", ALL.get(f"MUTE{i}"))
    market(f"MUTE{i}.PA", cur="CNY", fin="CNY"); YAHOO[f"MUTE{i}.PA"][name] = pd.DataFrame(); YAHOO[f"MUTE{i}.PA"]["hidden"] = (name,); ok(again(f"MUTE{i}.PA"), f"the same, outside the SEC ({name})", ALL.get(f"MUTE{i}.PA"))
filing(123, ticker="NEVER"); market("NEVER"); [YAHOO["NEVER"].update({n: pd.DataFrame()}) for n in ("income_stmt", "balance_sheet", "cashflow")]; v = val("NEVER")
ok(v["level"] == "filing" and not none(v, *HAND) and not v.get("silent") and not [k for k, x in v["accounts"].items() if x["value"] is not None and k != "shares_diluted"], "a company Yahoo Finance publishes no accounts for: nothing is confirmed, nothing is stored", v)
filing(124, ticker="NOPRICES"); market("NOPRICES"); YAHOO["NOPRICES"]["mute"] = True; v = val("NOPRICES")
ok(v.get("silent") and not none(v, *PRICED) and "fewer than" not in why(v, "wacc"), "its prices did not come: not « too young for a beta »", v["figures"]["wacc"])
FX.pop("USDCNY=X"); v = val("ADR"); FX["USDCNY=X"] = 7.0; ok(v.get("silent") and num(v, "roic"), "no exchange rate today: the valuation of last time is better", v.get("silent")); v = val("ADR"); ok(not v.get("silent"), "and the day after, nothing is missing", v.get("silent"))

# ---- nothing is stored that no second source shows
filing(125, ticker="ALONE2"); market("ALONE2", years=(2022, 2023, 2024)); v = val("ALONE2")
ok(not [k for k, x in v["accounts"].items() if x["value"] is not None and k != "shares_diluted"] and all("second source" in v["accounts"][k]["reason"] for k in ("revenue", "net_income", "total_debt")) and not none(v, *HAND) and not v["inputs"], "the year is not at Yahoo Finance yet: no account, no figure, and why", (v["accounts"], v["figures"], v["inputs"]))
for t, cik, gone, F in (("NOFCF", 126, "ocf", ("implied_growth",)), ("NOEBIT2", 127, "ebit", ("roic", "sgr", "epv_vs_price_pct"))):
    filing(cik, ticker=t); market(t, drop=(gone,)); v = val(t); ok(not none(v, *F) and all("second source" in why(v, f) for f in F) and num(v, "wacc") is not None, f"no {gone} at Yahoo Finance: what is built on it is not shown", v["figures"])

# ---- another line of a company of the site: one company, one valuation
site_ = next(r for r in json.loads((ROOT / "data/stock/valuation_map.json").read_text(encoding="utf-8"))["rows"] if r["ticker"] == "KO")
SEC["ticker_map"]["ko"] = {"cik_str": 21344, "ticker": "KO", "title": "COCA COLA CO"}; SEC["ticker_map"]["kob"] = {"cik_str": 21344, "ticker": "KOB", "title": "COCA COLA CO"}; market("KOB"); market("KO", longName="The Coca-Cola Company"); market("KOC.F", cur="EUR", longName="The Coca-Cola Company"); market("COLA.F", longName="Coca-Cola HBC AG")
SEC["submissions:21344"] = SEC["submissions:1"]
for t, how in (("KOB", "by its number at the SEC"), ("KOC.F", "by its name at Yahoo Finance")):
    v = val(t); L = json.dumps(V.lines(v), ensure_ascii=False)
    ok(num(v, "wacc") == site_["wacc"] and num(v, "implied_growth") == site_["implied_growth"] and num(v, "epv_vs_price_pct") is None and "KO" in why(v, "epv_vs_price_pct") and "(KO)" in L and "not reviewed" not in L, f"a second line of a company of the site ({how}): its cost of capital and its growth, not a second value", V.lines(v))
market("AMD", longName="Advanced Micro Devices, Inc."); market("AMD.DE", cur="EUR", longName="Advanced Micro Devices, Inc."); market("AMDX.F", longName="Alpha Metal Drilling plc")
ok(V.same_company("AMD.DE", None, "Advanced Micro Devices, Inc.") == "AMD", "a name of the site made of initials: the same company on another exchange")
ok(V.same_company("AMDX.F", None, "Alpha Metal Drilling plc") is None, "the same initials, another name: another company")
v = val("COLA.F"); ok(v["level"] == "secondary", "a bottler that shares a word of its name is another company", v["level"])

# ---- the words
T = json.dumps([[V.lines(v), v.get("reason"), v.get("notes"), v.get("why_secondary"), [f["reason"] for f in v["figures"].values()]] for v in ALL.values()], ensure_ascii=False).lower()
ok(not (w := [w for w in ("buy", "sell", "attractive", "cheap", "expensive", "undervalued", "overvalued", "opportunity", "recommend", "should", "target") if re.search(rf"\b{w}", T)]), "facts only", w)
ok(not re.search(r"[éèàçùê]|\bnone\b(?! at)|nan\b|n/d: n/d|could not be computed", T), "English, and a cause everywhere", re.findall(r".{60}(?:[éèàçùê]|\bnone\b(?! at)|nan\b|could not be computed).{30}", T)[:3])
ok(not (e := [(t, k) for t, v in ALL.items() for k, f in v["figures"].items() if (f["value"] is None) != bool(f["reason"])]), "a value or a reason, never both, never neither", e)
ok("has changed" not in T, "no cause is guessed"); ok(all((v["label"] == "automatic, not reviewed") == (t not in ("KO", "KOB", "KOC.F")) and len(V.lines(v)) >= 1 and all(set(x) == {"label", "text"} for x in V.lines(v)) for t, v in ALL.items()), "every result carries « automatic, not reviewed »")

# ---- the sources that do not answer, the process of its own, the silence
class Mute:
    def __getattr__(self, n): return lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("no answer for PLAIN at https://data.sec.gov/PLAIN"))
try: V.value("PLAIN", Mute(), TODAY); ok(False, "a silent SEC is not « no filing »")
except V.Again as e: ok("PLAIN" not in str(e), "a silent SEC is not « no filing »: asked again", e)
YAHOO["GHOST"] = {"info": {}, "beta": 1}
try: V.value("GHOST", client, TODAY); ok(False, "a silent Yahoo")
except V.Again: ok(True, "a silent Yahoo: asked again")
CHILD = ("import sys, json, time, os, pathlib\nd = os.environ['SAINHE_TMP']; assert d == os.environ['TEMP'] == os.environ['TMPDIR']\nfor l in sys.stdin:\n t = json.loads(l); pathlib.Path(d, 'names.db').write_text(t); print(d, file=open(os.environ['SEEN'], 'a'))\n if t == 'SLOW': time.sleep(60)\n if t == 'CRASH': print('CRASH failed', file=sys.stderr); sys.exit(1)\n"
         " print(json.dumps({'again': 1} if t == 'MUTE' else  {'error': 'KeyError'} if t == 'ODD' else {'level': 'filing', 'silent': 1, 'figures': {}} if t.startswith('HALF') else {'level': 'none', 'label': 'x', 'reason': 'a fund', 'figures': {}}), flush=True)")
before = {"level": "filing", "label": "x", "as_of": datetime.date.today().isoformat(), "figures": {}}; old = {**before, "as_of": "2026-01-02"}
seen_f = Path(tempfile.gettempdir()) / f"uv-seen-{os.getpid()}"; os.environ["SEEN"] = str(seen_f)
with V.Engine([sys.executable, "-c", CHILD], timeout=3) as E:
    got = {t: E(t, b) for t, b in (("HALF", before), ("HALF2", None), ("FUND", before), ("MUTE", before), ("SLOW", None), ("CRASH", None), ("ODD", old), ("FUND2", None))}
ok(got["FUND"]["reason"] == got["FUND2"]["reason"] == "a fund", "a ticker that hangs or crashes does not stop the next ones", got)
ok(got["MUTE"] is before and "tomorrow" in got["SLOW"]["reason"] and "tomorrow" in got["CRASH"]["reason"] and "tomorrow" in got["ODD"]["reason"], "no answer tonight: the figures of last time with their date, for a month at most", got)
ok(got["HALF"] is before and "silent" not in got["HALF2"], "half an answer does not replace a whole one", got)
dirs = set(seen_f.read_text().split("\n")) - {""}; seen_f.unlink(); ok(len(dirs) >= 3 and not [d for d in dirs if Path(d).exists()], "the folder of the process holds the names of the tickers: gone after the end, a hang and a crash", dirs)
p = subprocess.run([sys.executable, "-X", "utf8", "-c", "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import user_valuation as V; import yfinance; V.no_names(yfinance, sys.argv[2])\nfrom yfinance import cache as c\nfor k in (c.get_tz_cache(), c.get_isin_cache()): k.store('SECRETX', 'SECRETX')\nprint([f.name for f in pathlib.Path(sys.argv[2]).rglob('*') if f.is_file() and b'SECRETX' in f.read_bytes()], c.get_tz_cache().lookup('SECRETX'))", str(ROOT / "scripts"), (tmp_ := tempfile.mkdtemp())], capture_output=True, text=True)
shutil.rmtree(tmp_, ignore_errors=True); ok(p.stdout.strip() == "[] None", "yfinance itself writes no ticker on disk", (p.stdout, p.stderr[-300:]))
ok(not re.search("FUND|MUTE|SLOW|CRASH|ODD|HALF", E.said()) and "KeyError" in E.said(), "what is said names no ticker", E.said())
p = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts/user_valuation.py"), "--serve"], input='"a b"\n', capture_output=True, text=True, encoding="utf-8", timeout=90, env={**os.environ, "HTTPS_PROXY": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9", "SAINHE_TMP": ""})
ok(p.stderr == "" and len(p.stdout.splitlines()) == 1 and "a b" not in p.stdout, "the real process answers one line and nothing else, even without network", (p.stdout, p.stderr))
now = on_disk(); ok(now == START, "nothing is written in data/ nor in the cache of the repository", sorted(set(now.items()) ^ set(START.items()))[:4])

# ---- the night job
import sqlite3
import user_tickers as U
rows = [(str(d.date()), 100 + i % 7, 100 + i % 7) for i, d in enumerate(DAYS)]
with tempfile.TemporaryDirectory() as tmp:
    db = U.Local(Path(tmp) / "a.db"); db.c.executescript((ROOT / "edge/accounts.sql").read_text(encoding="utf-8"))
    for t in ("PLAIN", "ETF"): db.q("INSERT INTO tickers (ticker, asked_at, result) VALUES (?, '', ?)", t, json.dumps({"valuation": {"as_of": "x", "of": t}}))
    seen, said = {}, []
    def fake(t, before): seen[t] = before; return ALL[t]
    fake.said = lambda: "valuations: 1 from filings, 1 N/D"
    U.run(db, lambda t: (None, rows, "USD"), {"us_3m": 4.0}, datetime.datetime(2026, 12, 23, 3, tzinfo=datetime.timezone.utc), said.append, value=fake)
    R = {r["ticker"]: json.loads(r["result"]) for r in db.q("SELECT * FROM tickers")}; db.c.close()
ok(R["PLAIN"]["valuation"]["figures"]["wacc"]["value"] and any("automatic, not reviewed" in x["text"] for x in R["PLAIN"]["lines"]) and any("N/D" in x["text"] and "fund" in x["text"] for x in R["ETF"]["lines"]), "the night job stores the valuation and writes its lines after the prices", R["PLAIN"]["lines"])
ok(seen["PLAIN"] == {"as_of": "x", "of": "PLAIN"} and "valuations: 1 from filings, 1 N/D" in said[-1] and not any("PLAIN" in s or "ETF" in s for s in said), "it hands over the last valuation, and names nobody", (seen, said))
with tempfile.TemporaryDirectory() as tmp:
    db = U.Local(Path(tmp) / "a.db"); db.c.executescript((ROOT / "edge/accounts.sql").read_text(encoding="utf-8")); T4 = ("AA", "BB", "CC", "DD"); clock, order, said = [0.0], [], []
    for t in T4: db.q("INSERT INTO tickers (ticker, asked_at) VALUES (?, '')", t)
    get = lambda: {r["ticker"]: json.loads(r["result"]) for r in db.q("SELECT * FROM tickers")}
    def slow(t, before):
        if not order: stored.update(get())
        order.append(t); clock[0] += 140; return {**ALL["PLAIN"], "as_of": f"night {night}"}
    slow.said = lambda: ""; stored = {}
    prices = lambda t: (clock.__setitem__(0, clock[0] + 10), (None, rows, "USD"))[1]
    for night in (1, 2):
        clock[0] = 0.0; order.clear(); left = U.run(db, prices, {}, datetime.datetime(2026, 12, 22 + night, 3, tzinfo=datetime.timezone.utc), said.append, value=slow, limit=600, clock=lambda: clock[0]); ran = list(order); R = get()
        if night == 1: first = ran; ok(len(stored) == 4 and all(x["close"] and any("Close" in y["label"] for y in x["lines"]) for x in stored.values()), "the prices of everybody are stored before the first valuation", stored); ok(ran == ["AA", "BB", "CC"] and clock[0] <= 600 and U.LIMIT_S == 90 * 60, "a time for the whole night, ninety minutes: the fourth is left for tomorrow", (ran, clock)); ok("not worked out yet" in json.dumps(R["DD"]["lines"]) , "and says that it is not worked out yet", R["DD"]["lines"]); ok("1 left for tomorrow" in said[-1] and not any(t in " ".join(said) for t in T4), "the log counts it, without its name", said[-1])
    ok(ran[0] == "DD" and ran[1:] == ["AA", "BB"], "the one left out comes first the next night", ran)
    ok(R["CC"]["valuation"]["as_of"] == "night 1" and any(x["label"] == "Return on invested capital" for x in R["CC"]["lines"]), "one left out keeps its last valuation and its lines", R["CC"]["lines"]); db.c.close()
print("user valuation:", f"{bad} to fix" if bad else "all good"); sys.exit(bool(bad))
