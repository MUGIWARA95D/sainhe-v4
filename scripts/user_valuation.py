"""The valuation of the tickers followed by the accounts (23 Dec 2026): the engine of Stock Analysis on companies nobody reviewed.

Level « filing »: annual report at the SEC (10-K, 20-F, 40-F). « secondary »: accounts of Yahoo Finance only, for want of a report there.
« none »: funds, crypto-assets, indices, currencies, banks and insurers, accounts older than 18 months: N/D with the reason.
A company of the site shows the figures of the site. No formula and no threshold is written here: they are those of sainhe_backend.

Nobody reads these figures before they are shown, so a figure is given only when its inputs hold: accounts of one currency, dated at the
year end of the last report, each line the last one filed; how many shares the line quoted stands for, read on the cover of the report; a
debt confirmed by a second source; free cash flow, profit, capital and cost of capital within 3 % of the same sums made from that source;
a market value within 10 %; a beta measured on a price that moves; a result inside the bounds of scripts/measure_site.py. Otherwise the
figure is empty and says why.

  user_tickers.py uses Engine (one ticker after another, in a process of its own) and lines().
  py scripts/user_valuation.py --serve    that process: one ticker as JSON on each line in, one result out, nothing else, nothing on disk
The process is apart because the engine's « config » is not the one of the site. Nothing here writes or says the name of a company.
"""
import contextlib
import dataclasses
import datetime
import html
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABEL, OURS, TOMORROW = "automatic, not reviewed", "figures of the Stock Analysis page of SAINHE", "the source did not answer, asked again tomorrow"
BOUNDS = {"wacc": (.025, .20), "implied_growth": (-.15, .30), "sgr": (-.5, .6), "epv_vs_price_pct": (-1, 3)}      # those of measure_site.py: its test compares them
OLD_DAYS, KEEP_DAYS, TIMEOUT_S = 548, 30, 150                # 18 months; how long a valuation is kept when the sources are silent
SHARES_TOL, IDLE_MAX = .10, .10                              # market value against the second source (as COHERENCE_TOL for the balance sheet); weeks without a move, above which a beta means nothing
ANNUAL = ("10-K", "20-F", "40-F")
NAMES = {"implied_growth": "Growth the price implies", "roic": "Return on invested capital", "wacc": "Cost of capital (WACC)", "sgr": "Growth it finances itself", "epv_vs_price_pct": "No-growth value against the price"}


class Again(Exception):
    """A source did not answer: tomorrow, not « no such figure ». Its text is fixed, it never holds a ticker."""
class NoAccounts(Exception):
    """The report cannot be read by a machine: Yahoo's accounts are used, and this text says why."""


# ------------------------------------------------------------------ for the night job
class Engine:
    """engine(ticker, valuation of last time or None) → valuation. The process is started again if a ticker hangs or crashes."""
    def __init__(self, cmd=None, timeout=TIMEOUT_S): self.cmd, self.timeout, self.p, self.count = cmd or [sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "--serve"], timeout, None, {}
    def __enter__(self): return self
    def __exit__(self, *_):
        if self.p is None: return
        self.p.kill(); self.p.wait()
        for f in (self.p.stdin, self.p.stdout):
            with contextlib.suppress(OSError): f.close()
        self.p = None; shutil.rmtree(self.tmp, ignore_errors=True)      # what the process wrote may name the tickers: it is killed, its folder is deleted here

    def ask(self, ticker):
        if self.p is None:
            self.tmp = tempfile.mkdtemp(prefix="sainhe-"); env = {k: v for k, v in os.environ.items() if k not in ("CLOUDFLARE_D1_TOKEN", "ACCOUNTS_D1")} | dict.fromkeys(("SAINHE_TMP", "TMP", "TEMP", "TMPDIR"), self.tmp)
            self.p = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=env)
        cut = threading.Timer(self.timeout, self.p.kill); cut.start()
        try: self.p.stdin.write(json.dumps(ticker) + "\n"); self.p.stdin.flush(); return json.loads(self.p.stdout.readline())
        except (OSError, ValueError): self.__exit__(); return {"error": "stopped"}      # too long, or dead: a new process for the next one
        finally: cut.cancel()

    def __call__(self, ticker, before=None):
        v = self.ask(ticker); k = f"error ({v['error']})" if "error" in v else "asked again" if "again" in v else {"filing": "from filings", "secondary": "from Yahoo's accounts"}.get(v["level"], "N/D")
        self.count[k] = self.count.get(k, 0) + 1
        half = v.pop("silent", None)                          # a source of the price, of the rates or of the exchange was silent: true, but poorer than last time
        if "level" in v and not (half and before and before.get("level") != "none"): return v
        fresh = before and before.get("as_of") and (datetime.date.today() - datetime.date.fromisoformat(before["as_of"])).days <= KEEP_DAYS
        return before if fresh else v if "level" in v else nothing(TOMORROW)

    def said(self): return "valuations: " + (", ".join(f"{n} {k}" for k, n in self.count.items()) or "none")


def nothing(reason): return {"level": "none", "label": LABEL, "as_of": datetime.date.today().isoformat(), "reason": reason, "figures": {}, "accounts": {}}


def lines(v):
    """What the profile page writes, already worded: label and text."""
    if v["level"] == "none": return [{"label": "Valuation", "text": f"{LABEL}. N/D: {v['reason']}"}]
    pct = lambda x: ("−" if round(x, 4) < 0 else "") + f"{abs(x) * 100:.1f}%"; sign = lambda x: ("+" if round(x, 3) > 0 else "") + pct(x)
    f, p, y = v["figures"], v["price"], f"fiscal {v['fiscal_year']}"; at = f"at {p['listing_currency']} {p['value']:,.2f}" + (f" on {p['date']}" if p["date"] else ", the last close") + (f" ({p['line']})" if p.get("line") else "") if p["value"] is not None else ""
    text = {"implied_growth": lambda x: f"{sign(x)} a year, without end, {at}", "roic": lambda x: f"{pct(x)}, {y}", "wacc": lambda x: f"{pct(x)} a year, {at}", "sgr": lambda x: f"{sign(x)} a year, {y}", "epv_vs_price_pct": lambda x: f"{sign(x)}, {at}"}
    src = f"Accounts from a secondary source, Yahoo Finance ({v['why_secondary']})" if v["level"] == "secondary" else v["source"]
    return [{"label": "Valuation", "text": f"{v['label'][0].upper() + v['label'][1:] if v['label'] != LABEL else LABEL}. {src}, fiscal year ended {v['fiscal_year_end']}, accounts in {v['currency']}"}] \
        + [{"label": NAMES[k], "text": text[k](x["value"]) if x["value"] is not None else f"N/D: {x['reason']}"} for k, x in f.items()] \
        + [{"label": "Note", "text": n} for n in v["notes"]] + [{"label": "Accounts read at", "text": v["filing"]["url"]}]


# ------------------------------------------------------------------ the engine, in this process only
C = P = R = yf = None
MEMO = {}


def start():
    """The modules of sainhe_backend, and what this use adds to them. Nothing of it reaches the companies of the site: another process."""
    global C, P, R, yf
    sys.path.insert(0, str(ROOT / "sainhe_backend"))
    import config as C_, pipeline as P_, rivals as R_, yfinance as yf_
    C, P, R, yf = C_, P_, R_, yf_
    C.SECONDARY_FILL_FIELDS = ()                             # one set of accounts comes from one source
    C.EDGAR_RATE_LIMIT_PER_SEC = min(C.EDGAR_RATE_LIMIT_PER_SEC, float(os.environ.get("SAINHE_SEC_RATE") or 4))
    R.LABEL.update(fcf="free cash flow after share-based pay", nopat="operating income after tax", capital="invested capital", reinvested="net reinvestment", net="net debt with minority interests")
    epv = ("epv_per_share", "epv_vs_price_pct")              # a gap empties a figure when it moves the sum it is built on by more than 3 %, not when one line differs
    R.BUILT_ON.update(cash=("accounts.cash",), total_debt=("accounts.total_debt",), total_assets=(), fcf=R.CASHFLOW, nopat=R.RETURNS + epv, capital=R.RETURNS, reinvested=("sgr", "implied_minus_sustainable_pts"), net=R.CASHFLOW + epv, shares_diluted=R.CASHFLOW + epv + ("wacc",))
    after = P._corporate_action
    def action(cd, splits):                                  # the engine knows splits, not the shares grouped by ten: it called them demergers
        ca = after(cd, splits); inv = 1 / ca["ratio"] if ca and ca["ratio"] else 0
        if ca and not ca["integer"] and inv > 1.5 and abs(inv - round(inv)) < C.SPLIT_INTEGER_TOLERANCE * inv: ca["integer"] = True
        return ca
    P._corporate_action = action
    beta = P._beta_vs_world
    def moving(ticker, cur):                                 # a line that seldom trades: its beta is near zero whatever the company
        w = yf.Ticker(ticker, session=P._yf_session()).history(period=f"{C.BETA_YEARS}y", auto_adjust=True)["Close"].dropna().resample("W-FRI").last().pct_change().dropna()
        MEMO["still"] = (int((w == 0).sum()), len(w)); MEMO["beta"] = b = beta(ticker, cur); return b
    P._beta_vs_world = moving
    make = yf.Ticker
    def once(t, session=None):                               # the engine asks for the same statements several times
        if t not in MEMO: MEMO[t] = make(t, session=session)
        return MEMO[t]
    yf.Ticker = once


num = lambda x: R.num(x)
gap = lambda a, b, scale=None: abs(a - b) / abs(scale or b) if (scale or b) else (0.0 if a == b else 1.0)
off = lambda a, b: abs((datetime.date.fromisoformat(str(a)[:10]) - datetime.date.fromisoformat(str(b)[:10])).days)


# ------------------------------------------------------------------ what is this ticker?
KIND = {"ETF": "a fund: it has no accounts of a company to value", "MUTUALFUND": "a fund: it has no accounts of a company to value", "MONEYMARKET": "a fund: it has no accounts of a company to value", "CRYPTOCURRENCY": "a crypto-asset: it has no accounts",
        "INDEX": "an index: it has no accounts", "CURRENCY": "a currency: it has no accounts", "FUTURE": "a futures contract: it has no accounts", "OPTION": "an option: it has no accounts"}
MONEY = "its debt is the money it works with, so a cost of capital, a return on capital and a free cash flow do not describe it"
FUND = "a fund: its accounts hold investments, not a business to value"


def business(info, subs=None, number=""):
    """Why a listed company is left out: what it does, from the register of the SEC first, then from Yahoo Finance."""
    subs = subs or {}; s = str(subs.get("sic") or ""); s = int(s) if s.isdigit() else 0; line = info.get("industry") or ""
    forms = set(((subs.get("filings") or {}).get("recent") or {}).get("form") or [])
    if number.startswith("814-") or subs.get("entityType") == "investment" or (forms & {"N-CSR", "NPORT-P", "N-CEN"} and not forms & set(ANNUAL)) or s in (6221, 6722, 6726): return FUND
    if s == 6770 or line == "Shell Companies": return "a blank-check company: it has no business yet, only money kept to find one"
    if 6010 <= s < 6100 or s == 6712 or line.startswith("Banks"): return f"a bank: {MONEY}"
    if 6300 <= s < 6400 or (line.startswith("Insurance") and line != "Insurance Brokers"): return f"an insurer: {MONEY}"
    if 6100 <= s < 6199 or line == "Mortgage Finance": return f"a lender: {MONEY}"
    if s in (6200, 6211): return f"a securities broker: {MONEY}"
    if s in (0, 6199):                                        # Yahoo alone (6199: « finance services », anything): it puts funds with fund managers, card networks with lenders
        if not line: return "Yahoo Finance gives no line of business for it: a fund and a company cannot be told apart"
        if line == "Asset Management": return "Yahoo Finance puts funds and fund managers under one name: a fund has no business to value"
        if line in ("Credit Services", "Capital Markets", "Financial Conglomerates"): return f"a financial company: {MONEY}"
    return None


# ------------------------------------------------------------------ the line that is quoted
OTHER_LINE = r"warrant|\bpref|\bnotes?\b|debenture|\bbonds?\b|\brights?\b|consisting|subscription|%"
UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())} | {"a": 1, "an": 1, "twenty-five": 25, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "eighty": 80, "hundred": 100, "one hundred": 100, "two hundred": 200}
PARTS = {"half": 2, "third": 3, "quarter": 4, "fourth": 4, "fifth": 5, "sixth": 6, "eighth": 8, "tenth": 10, "twentieth": 20, "fortieth": 40, "hundredth": 100}


def amount(t):
    """« eight », « 0.25 of an », « one-half of one », « two (2) » → number, or None when it is not sure."""
    t = re.sub(r"\([^)]*\)", " ", t).replace(",", ""); t = re.sub(r"\s+of\s+(?:one|an?|1)\s*$", "", re.sub(r"\s+", " ", t).strip()).strip()
    if t in UNITS: return float(UNITS[t])
    if re.fullmatch(r"\d*\.?\d+", t): return float(t)
    if m := re.fullmatch(r"(\d+)/(\d+)(?:st|nd|rd|th)?", t): return int(m[1]) / int(m[2]) if int(m[2]) else None
    if (m := re.fullmatch(r"(\w+)[- ](\w+?)s?", t)) and m[1] in UNITS and m[2] in PARTS: return UNITS[m[1]] / PARTS[m[2]]
    return None


def ratio(title):
    """(ordinary shares in one unit of the line quoted, None) or (None, why)."""
    t = re.sub(r"\s+", " ", html.unescape(title or "").lower()).replace("the right to receive ", ""); t = re.sub(r"(?:,|;|\band\b|\bwith\b)[^,;]*\b(?:purchase rights?|rights? to purchase)\b.*$", "", t)
    if re.search(OTHER_LINE, t): return None, "not an ordinary share"
    if not re.search(r"depositary|\bad[sr]s?\b", t): return (1.0, None) if t else (None, "no title")
    m = re.search(r"represent\w*\s+(?:an? (?:ownership )?interest in )?(.*?)\s*(?:fully|class|series|ordinary|common|registered|shares?\b|units?\b|[b-z] shares?\b)", t)
    before = t[:m.start()] if m else ""
    n = amount(m[1]) if m and re.search(r"\b(?:each|one|1)\b", before) and not re.search(r"of which|\bevery\b", before) else None
    return (n, None) if n else (None, "its report does not say in plain figures how many ordinary shares one depositary receipt stands for")


def first_pages(page):
    t = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<ix:header.*?</ix:header>|<head.*?</head>|<style.*?</style>", " ", page, flags=re.S | re.I))); return re.sub(r"\s+", " ", t)[:60000]


def printed_ratio(page):
    """The same, read on the first pages of the report when the title of the line does not give it: one number everywhere, or none."""
    t = first_pages(page)
    n = {ratio(m[0])[0] for m in re.finditer(r"(?:American )?depositary (?:shares?|receipts?)[^.;]{0,60}?\b(?:each|one)\b[^.;]{0,40}?\brepresent\w*[^.;]{0,60}?\bshares?\b", t, re.I)}
    return n.pop() if len(n) == 1 else None


def cover(page):
    """The cover of a report (R1.htm): lines quoted, with their symbols, and the number of shares, all classes together."""
    text = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x))).strip()
    L, now, shares, k = [], {}, 0.0, 1
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page or "", re.S):
        c = [text(x) for x in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)]
        if not c: continue
        if m := re.search(r"shares in (Thousands|Millions|Billions)", c[0]): k = {"Thousands": 1e3, "Millions": 1e6, "Billions": 1e9}[m[1]]
        if c[0].endswith("[Line Items]") and now: L.append(now); now = {}      # the next line quoted starts here, whatever comes first in it
        what = "title" if c[0].startswith(("Title of 12(", "Title of each class")) else "symbol" if c[0] in ("Trading Symbol", "No Trading Symbol Flag") else None
        if what:
            if what in now: L.append(now); now = {}
            now[what] = ""                                    # a title left out must not take the next one
            for i, x in enumerate(x for x in c[1:] if x and not re.fullmatch(r"\[\d+\]", x)):     # several classes side by side: one column each
                if i and i >= len(now.get("more", [])): now.setdefault("more", []).append({})
                (now if not i else now["more"][i - 1])[what] = "" if c[0].startswith("No ") else x
        elif c[0].startswith("Entity Common Stock, Shares Outstanding"): shares += sum(float(x.replace(",", "")) for x in c[1:] if re.fullmatch(r"[\d,]+(?:\.\d+)?", x)) * k
    L.append(now); out = [y for x in L for y in (x, *x.pop("more", []))]
    return {"lines": [{"title": x.get("title", ""), "symbol": x.get("symbol", "")} for x in out if x.get("title") or "symbol" in x], "shares": shares or None}


BOTH = "its annual report gives this symbol to an ordinary share and to a receipt: which one is quoted is not certain"


def quoted(ticker, cov, tickers, form):
    """(ordinary shares in one unit, None) or (None, why): the line of the report that this ticker is."""
    norm = lambda s: re.sub(r"[^A-Z0-9]", "", s.upper()); own = lambda s: {norm(s), *(norm(x) for x in re.split(r"[:;,\s]+", s) if not re.search(r"\s\d", s))}      # « XYZ 28 » is a note
    L = [x for x in cov["lines"] if x["symbol"]]; M = [x for x in L if norm(ticker) in own(x["symbol"]) | {re.sub(r"PR(?=[A-Z]$)", "P", y) for y in own(x["symbol"])}]; mine = M[0] if M else None
    if len({"depositary" in x["title"].lower() for x in M if x["title"]}) == 2: return None, BOTH
    if mine and not mine["title"] and (form != "10-K" or len(cov["lines"]) > 1): return None, "its annual report does not say what kind of line this ticker is"
    if mine: return (*ratio(mine["title"]), form == "10-K" and "depositary" not in mine["title"].lower()) if mine["title"] else (1.0, None)      # the only line of an American report, its title left out: the market value still has to agree
    if L:
        shares = [x for x in L if ratio(x["title"])[1] != "not an ordinary share"]
        if len(set(tickers)) == 1 and len(shares) == 1: return ratio(shares[0]["title"])      # one line, renamed since
        if not (form != "10-K" and re.fullmatch(r"[A-Z]{4}F", ticker)): return None, "its annual report does not name this ticker among its lines quoted: it may be another line than the ordinary share"
    if len(cov["lines"]) == 1 and ratio(cov["lines"][0]["title"])[0] == 1.0: return 1.0, None      # one line, an ordinary share, its symbol left out
    if form != "10-K" and not re.fullmatch(r"[A-Z]{4}F", ticker): return None, "its annual report does not say what this ticker stands for, one share or several"
    return 1.0, None                                          # quoted over the counter: the market value still has to agree


# ------------------------------------------------------------------ the report at the SEC
def last_report(subs):
    r = subs["filings"]["recent"]; K = ("form", "accessionNumber", "filingDate", "reportDate", "isXBRL", "primaryDocument", "fileNumber")
    rows = [dict(zip(K, x)) for x in zip(*(r.get(k) or [""] * len(r["form"]) for k in K))]
    return max((x for x in rows if x["form"] in ANNUAL and x["reportDate"]), key=lambda x: (x["reportDate"], x["filingDate"]), default=None), {x["accessionNumber"]: x for x in rows}


def raw_facts(client, cik, rep):
    """The facts of every report; those of the last one are read in the report itself when the SEC has not put them in its tables yet."""
    try: d = client.companyfacts(cik)
    except Exception as e:
        if getattr(getattr(e, "response", None), "status_code", None) != 404: raise
        d = {"facts": {}}
    if any(x.get("accn") == rep["accessionNumber"] for tax in ("us-gaap", "ifrs-full") for node in (d["facts"].get(tax) or {}).values() for u in node["units"].values() for x in u): return d
    if not rep["isXBRL"]: raise NoAccounts("its last annual report at the SEC has no figures a machine can read")
    from edgar import instance
    accn = rep["accessionNumber"]; url = instance.instance_url(client._get_json(f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}/index.json", f"index:{accn}"), cik, accn)
    if not url: raise NoAccounts("its last annual report at the SEC has no figures a machine can read")
    new = instance.parse_instance(client.get_text(url, f"instance:{accn}"), accn, rep["form"])
    for tax in new.values():
        for node in tax.values():
            for u in node["units"].values():
                for x in u: x["filed"] = rep["filingDate"]
    return instance.merge_facts(d, new)


# the same line under the other name the taxonomy allows: taken for the years without the usual one
ALIAS = {"RevenueFromContractWithCustomerExcludingAssessedTax": "RevenueFromContractWithCustomerIncludingAssessedTax", "WeightedAverageNumberOfDilutedSharesOutstanding": "WeightedAverageNumberOfShareOutstandingBasicAndDiluted", "EarningsPerShareDiluted": "EarningsPerShareBasicAndDiluted"}
YEARLY = ("NetIncomeLoss", "ProfitLoss", "NetCashProvidedByUsedInOperatingActivities", "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "OperatingIncomeLoss", "Revenue", "ProfitLossAttributableToOwnersOfParent", "ProfitLossBeforeTax", "CashFlowsFromUsedInOperatingActivities")


def clean(d, form, end):
    """The same facts, kept only from annual reports, in the currency of the accounts, dated at a year end, each once: the last filed.
    Before: a loan on the day it was signed read as the debt of the year; dollars of a translation beside the yuan; the number of an
    agent taken for a date of filing."""
    ok, money = {form, form + "/A"}, re.compile(r"[A-Z]{3}")
    facts = {t: {c: {u: [x for x in v if x.get("form") in ok and x.get("val") is not None and x.get("end")] for u, v in n["units"].items()} for c, n in (d["facts"].get(t) or {}).items()} for t in ("us-gaap", "ifrs-full", "dei")}
    seen, ends = {}, set()
    for t in ("us-gaap", "ifrs-full"):
        for c, units in facts[t].items():
            for u, v in units.items():
                if money.fullmatch(u) and c in ("Assets", *YEARLY): seen.setdefault(u, set()).update((c, x["end"]) for x in v)
                if c in YEARLY and money.fullmatch(u): ends |= {x["end"] for x in v if x.get("start") and 330 <= off(x["end"], x["start"]) <= 400}
    here = [u for u, s in seen.items() if any(off(e, end) <= 7 for _, e in s)]
    if not here: raise NoAccounts("the lines of its last annual report are under names SAINHE does not read")
    cur = max(here, key=lambda u: len(seen[u]))
    last = max((e for e in ends if off(e, end) <= 7), default=None)
    if not last: raise NoAccounts("the lines of its last annual report are under names SAINHE does not read")
    chain = [last]                                            # year after year without a hole: after a change of year end the past is not comparable
    for e in sorted((e for e in ends if e < last), reverse=True):
        if 350 <= off(e, chain[-1]) <= 380: chain.append(e)
        elif off(e, chain[-1]) > 380: break
    out = {}
    for t, cs in facts.items():
        for c, units in cs.items():
            for u, v in units.items():
                if money.fullmatch(u.split("/")[0]) and u.split("/")[0] != cur: continue
                best = {}
                for x in v:
                    if x["end"] in chain and (k := (x.get("start"), x["end"])) and (k not in best or (x.get("filed") or "", x["accn"]) >= (best[k].get("filed") or "", best[k]["accn"])): best[k] = x
                if best: out.setdefault(t, {}).setdefault(c, {"units": {}})["units"][u] = [{**x, "form": form} for _, x in sorted(best.items(), key=lambda z: (z[0][1], z[0][0] or ""))]
    g = out.get("us-gaap") or {}
    for usual, other in ALIAS.items():
        for u, v in (g.get(other) or {"units": {}})["units"].items():
            have = g.setdefault(usual, {"units": {}})["units"].setdefault(u, []); years = {x["end"] for x in have if x.get("start") and off(x["end"], x["start"]) >= 330}
            if usual.startswith("Revenue"): years |= {x["end"] for x in (g.get("Revenues") or {"units": {}})["units"].get(u, []) if x.get("start") and off(x["end"], x["start"]) >= 330}
            have += [x for x in v if x["end"] not in years]
    return {"facts": out}, cur, last


LOAN = re.compile(r"^(?!.*(FairValue|Receivable|Securit|Maturit|Repayment|Proceeds|IssuanceCost|Discount|Premium|InterestRate|Unused|Available|Capacity|Guarantee|Gain|Loss|Expense|Interest|Weighted|Percent|Convertib\w*Price))"
                  r".*(NotesPayable|Borrowings|LongTermDebt|LineOfCredit|LoansPayable|LoanPayable|ConvertibleDebt|ConvertibleNotes|SecuredDebt|UnsecuredDebt|SeniorNotes|DebtCurrent|DebtNoncurrent|DebtInstrumentCarryingAmount|DebtLongtermAndShorttermCombinedAmount|OtherLoans|BankLoans|CommercialPaper|DueToRelatedParties|BorrowingsFrom)")


def sheet(ticker, name, end):
    """{row: value} of a statement of Yahoo Finance at that year end, or None."""
    df = getattr(yf.Ticker(ticker, session=P._yf_session()), name)
    if df is None or getattr(df, "empty", True):             # yfinance returns the same empty table when Yahoo is silent and when it has nothing
        if published(ticker, name): raise Again(TOMORROW)
        return None
    col = next((c for c in df.columns if off(c, end) <= 10), None)
    return None if col is None else {r: float(x) for r, x in df[col].items() if isinstance(x, (int, float)) and x == x}


def without_leases(b):
    """Borrowings of a balance sheet of Yahoo Finance, leases out; 0 when it shows none."""
    L, S, T = b.get("Long Term Debt"), b.get("Current Debt"), b.get("Total Debt")
    if L is not None or S is not None: return (L or 0) + (S or 0)
    return max(0.0, (T or 0) - (b.get("Capital Lease Obligations") or 0))


def settle_debt(cd, ticker, end, loans=0.0):
    """A line of debt that the accounts do not carry is zero only if the second source shows none either. Otherwise it stays unknown:
    interest is paid, a loan is filed under another name, or nobody can confirm."""
    from edgar.xbrl_parser import DataPoint
    fy = int(end[:4]); have = {n: cd.value(n, fy) for n in ("lt_debt", "st_debt")}; gone = [n for n, v in have.items() if v is None]
    b = sheet(ticker, "balance_sheet", end)
    if not gone or not b: return
    known, other = sum(v or 0 for v in have.values()), without_leases(b)
    fine = gap(known, other) <= C.CROSS_CHECK_TOL if known else not other and not loans and not cd.value("interest_expense", fy)
    ref = cd.latest("total_assets") or cd.latest("net_income")
    for n in gone if fine else ():
        cd.series.setdefault(n, {})[fy] = DataPoint(value=0.0, fy=fy, end=end, accn=ref.accn, form=ref.form, tag="no such line, none in the second source either", unit=ref.unit)


def filed(ticker, cik, facts, form, end):
    """The loader pipeline.run_ticker calls: accounts of the last report, cleaned."""
    def load(client, esef, t):
        from edgar.xbrl_parser import parse_companyfacts
        cd = parse_companyfacts(ticker, cik, facts, forms=(form,))
        for n in ("revenue", "net_income"):                   # a line lost since 2019 must not bring back the year 2019
            if cd.series.get(n) and cd.latest(n).end != end: cd.series.pop(n)
        if not cd.series.get("revenue") and not cd.series.get("net_income"): raise NoAccounts("the lines of its last annual report are under names SAINHE does not read")
        loans = sum(x["val"] for t in ("us-gaap", "ifrs-full") for c, n in (facts["facts"].get(t) or {}).items() if LOAN.match(c) for u in n["units"].values() for x in u if x["end"] == end and x["val"] > 0 and not x.get("start"))
        settle_debt(cd, ticker, end, loans)
        return cd, {}, f"SEC EDGAR {form}"
    return load


# ------------------------------------------------------------------ Yahoo's accounts
def points(ticker, kinds):
    """Figures of the accounts at Yahoo Finance, asked directly; Again when it does not answer."""
    if (ticker, kinds) not in MEMO:
        r = P._yf_session().get(f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{ticker}", params={"type": kinds, "period1": 1600000000, "period2": int(datetime.datetime.now().timestamp())}, timeout=20)
        if r.status_code != 200: raise Again(TOMORROW)
        MEMO[ticker, kinds] = [x for s in r.json()["timeseries"].get("result") or [] for k, v in s.items() if k.startswith("annual") for x in v or [] if x]
    return MEMO[ticker, kinds]


def yahoo_currency(ticker):
    """Currency Yahoo Finance writes beside each figure of the accounts (its summary page sometimes says another one)."""
    pts = points(ticker, "annualTotalAssets,annualNetIncome")
    return max(pts, key=lambda x: x["asOfDate"])["currencyCode"] if pts else None


def published(ticker, name):
    """Does Yahoo Finance have this statement? Asked only when it came empty."""
    return bool(points(ticker, {"income_stmt": "annualNetIncome", "balance_sheet": "annualTotalAssets", "cashflow": "annualOperatingCashFlow"}[name]))


def rents_out(cd, ticker):
    """Where Yahoo Finance gives a line of debt with the rents only, the engine added it to one without them: a number nobody publishes.
    The whole less the rents when it gives both, the lines as they are when they make the whole, unknown otherwise."""
    L, S = (cd.series.setdefault(n, {}) for n in ("lt_debt", "st_debt"))
    for y in {y for s in (L, S) for y, p in s.items() if "Capital Lease" in p.tag}:
        p = next(s[y] for s in (L, S) if y in s and "Capital Lease" in s[y].tag); b = sheet(ticker, "balance_sheet", p.end) or {}; whole, rents = b.get("Total Debt"), b.get("Capital Lease Obligations")
        pure = S[y].value if y in S and "Capital Lease" not in S[y].tag else 0.0; lines = sum(s[y].value for s in (L, S) if y in s)
        if None not in (whole, rents) and whole - rents - pure >= 0: L[y] = dataclasses.replace(p, value=whole - rents - pure, tag="yahoo:Total Debt less Capital Lease Obligations"); S[y] = dataclasses.replace(p, value=pure, tag="yahoo:Current Debt" if pure else L[y].tag)
        elif whole is None or gap(lines, whole) > C.CROSS_CHECK_TOL: L.pop(y, None); S.pop(y, None)
    for n in ("lt_debt", "st_debt"):
        if not cd.series[n]: cd.series.pop(n)


def yahoo_accounts(ticker, why):
    def load(client, esef, t):
        from secondary import yahoo_statements as Y
        C.YAHOO_ROWS[ticker] = {"ebit": ["Total Operating Income As Reported"]}      # as for the rivals: the line of the company's own report
        try: cd, _ = Y.fetch(ticker, P._yf_session())
        except ValueError:
            sheet(ticker, "income_stmt", "2000-01-01"); raise NoAccounts("Yahoo Finance gives no accounts for it")
        G, K, S = (cd.series.get(n) or {} for n in ("gross_profit", "cogs", "revenue"))      # since December 2026 Yahoo gives no total; the operating revenue is another number (Novo Nordisk 2025: 729 bn against 309 in the 20-F)
        for y in S:
            if S[y].tag == "yahoo:Operating Revenue" and y in G and y in K and K[y].tag == "yahoo:Cost Of Revenue": S[y] = dataclasses.replace(S[y], value=G[y].value + K[y].value, tag="yahoo:Gross Profit + Cost Of Revenue")
        end = cd.latest("revenue").end
        for n in [n for n, s in cd.series.items() if s[max(s)].end > end]: cd.series.pop(n)
        rents_out(cd, ticker); settle_debt(cd, ticker, end)
        return cd, {}, f"{Y.SOURCE} — {why}"
    return load


# ------------------------------------------------------------------ what a second source says
def compare(r, ticker):
    """(checks, cost of capital): the lines of rivals.checks, then the sums the figures are built on, each against the same sum made from
    Yahoo's statements, and the cost of capital with Yahoo's debt and interest. « of »: what the gap is a share of."""
    out = [c for c in R.checks(r, ticker, P._yf_session()) if c.get("field") != "total_debt"]
    if "Yahoo" in str(r["meta"]["source"]): return out, None
    end, fy, st, src = r["meta"]["fiscal_year_end"], r["fiscal_year"], r["drill_down"]["three_statement_10y"], r["drill_down"]["source_map_per_tag"]
    own = lambda n, y=fy: num((st.get(n) or {}).get(str(y)))
    I, B, F = (sheet(ticker, n, end) or {} for n in ("income_stmt", "balance_sheet", "cashflow"))
    def put(f, a, b, scale=None, of=None, when=end):
        if None in (a, b): return
        g = gap(a, b, scale); out.append({"field": f, "fiscal_end": when, "xbrl": a, "second_value": b, "gap_pct": round(g * 100, 2), "of": of, "tolerance_pct": C.CROSS_CHECK_TOL * 100, "status": "gap" if g > C.CROSS_CHECK_TOL else "ok"})
    for c in out:                                             # Yahoo's first row is net of the dividends of the preferred shares; the filing's line is the one before them
        if c.get("field") == "net_income" and c["status"] == "gap":
            near = I.get("Net Income Including Noncontrolling Interests" if (src.get("net_income") or {}).get("xbrl_tag") == "ProfitLoss" else "Net Income")
            if near is not None and gap(c["xbrl"], near) <= C.CROSS_CHECK_TOL: c.update(second_value=near, gap_pct=round(gap(c["xbrl"], near) * 100, 2), status="ok")
    def fcf(y, F):
        a, b, c = own("ocf", y), own("capex", y), own("sbc", y) or 0; o = F.get("Operating Cash Flow"); pay = F.get("Stock Based Compensation") or 0
        if None in (a, b) or o is None: return None, None
        cap = [abs(F[k]) for k in ("Purchase Of PPE", "Capital Expenditure") if k in F]
        return (a - b - c, min((o - x - pay for x in cap), key=lambda v: abs(v - (a - b - c)))) if cap else (None, None)
    rd = (r["bloc_A_verdict"].get("reverse_dcf") or {}).get("inputs") or {}
    for y in rd.get("fcf_years") or [fy]:
        when = end if y == fy else f"{y}{end[4:]}"; put("fcf", *fcf(y, F if y == fy else sheet(ticker, "cashflow", when) or {}), when=when)
    t, nd, eb, wd = r["drill_down"]["tax_detail"], r["drill_down"]["net_debt_detail"], own("ebit"), r["drill_down"]["wacc_detail"]
    derived = str((src.get("ebit") or {}).get("xbrl_tag")).startswith("derived:")
    tax = num(t.get("rate")); theirs = I.get("EBIT" if derived else "Total Operating Income As Reported"); nopat = eb * (1 - tax) if None not in (eb, tax) else None
    if t.get("source") == "year" and I.get("Pretax Income") and "Tax Provision" in I: tax = I["Tax Provision"] / I["Pretax Income"]
    put("nopat", nopat, theirs * (1 - tax) if None not in (theirs, tax) else None)

    # the debt: Yahoo counts all the leases or none, a filing may count the financial ones only
    lt, sd, fl = num(nd.get("lt_debt")), num(nd.get("st_debt")), num(nd.get("finance_leases")) or 0; debt = lt + sd if None not in (lt, sd) else None; E, ke, kd, w = (num(wd.get(k)) for k in ("E", "ke", "kd", "wacc"))
    other = min((without_leases(B), B.get("Total Debt", without_leases(B))), key=lambda x: abs(x - (debt or 0))) if B else None
    put("total_debt", debt, other)
    net, eq, cash = num(nd.get("net_debt")), B.get("Stockholders Equity", B.get("Common Stock Equity")), B.get("Cash Cash Equivalents And Short Term Investments", B.get("Cash And Cash Equivalents"))
    if None not in (net, other, cash):
        mine = num((r["drill_down"].get("minority_detail") or {}).get("value")) or 0      # with the share of the other owners: what stands between the business and the shares
        if E: put("net", net + mine, other + fl - cash + (B.get("Minority Interest") or 0), scale=E, of="the market value")
        if None not in (own("equity"), eq): put("capital", own("equity") + net, eq + other + fl - cash)
    put("shares_diluted", own("shares_diluted"), same_shares(own("shares_diluted"), I.get("Diluted Average Shares"), r))
    again, paid = None, I.get("Interest Expense", I.get("Interest Expense Non Operating"))
    if E and other is not None and w and None not in (ke, num(wd["tax_rate"])) and (paid is not None or kd is not None or not other): again = (ke * E + (abs(paid) if paid is not None else (kd or 0) * other) * (1 - num(wd["tax_rate"]))) / (E + other + fl)
    prev = str(max((int(y) for y in (st.get("total_assets") or {}) if int(y) < fy), default=0)); B0 = sheet(ticker, "balance_sheet", f"{prev}{end[4:]}") if prev != "0" else None
    nwc = lambda g: (g("ar") or 0) + (g("inventory") or 0) - (g("ap") or 0); row = {"ar": ("Accounts Receivable", "Receivables"), "inventory": ("Inventory",), "ap": ("Accounts Payable", "Payables")}
    if B and B0 and nopat and own("dep_amort") is not None and own("capex") is not None:
        of = lambda b: lambda n: next((b[k] for k in row[n] if k in b), None); da = next((F[k] for k in ("Depreciation And Amortization", "Depreciation Amortization Depletion", "Reconciled Depreciation") if k in F), None)
        capex = min((abs(F[k]) for k in ("Purchase Of PPE", "Capital Expenditure") if k in F), key=lambda v: abs(v - own("capex")), default=None)
        if None not in (da, capex): put("reinvested", own("capex") - own("dep_amort") + nwc(own) - nwc(lambda n: own(n, prev)), capex - da + nwc(of(B)) - nwc(of(B0)), scale=nopat, of="the operating income after tax")
    return out, again


def same_shares(own, theirs, r):
    """Yahoo counts the shares of a foreign company in shares or in receipts, those of a split before or after it: the same number."""
    if None in (own, theirs): return theirs
    split = re.search(r"×split([\d.]+)", str((r["drill_down"]["source_map_per_tag"].get("shares_diluted") or {}).get("xbrl_tag")))
    return min((theirs * x for x in (1, num(r["meta"].get("adr_ratio")) or 1, float(split[1]) if split else 1)), key=lambda x: abs(x - own))


# ------------------------------------------------------------------ the figures
def capital_cost(r, unit_why, again):
    """Why the cost of capital of the engine cannot be shown for a company nobody reviewed: it falls back on conventions in silence."""
    wd, m = r["drill_down"]["wacc_detail"], r["meta"]; E, D, kd, w, ke, t = (num(wd.get(k)) for k in ("E", "D", "kd", "wacc", "ke", "tax_rate")); cur = wd.get("rf_currency")
    if unit_why: return unit_why
    if num(m.get("price_listing")) is None: return "no share price from Yahoo Finance today"
    if num(m.get("price_in_reporting_currency")) is None: return "no exchange rate between the price and the accounts today"
    if not E: return "accounts older than a split or a demerger: the price is not comparable" if num(r["bloc_A_verdict"].get("prix")) is None or "corporate_action_after_filing" in str(r["bloc_B_flags"]) else "the number of shares is not in the tagged part of the report"
    if str(wd.get("rf_source")).startswith("config."): return "the 10-year rate did not answer today"
    if wd.get("rf_proxy") and wd.get("rf_proxy_reason") not in ("usd_peg", "inflation_differential"): return f"no 10-year rate is followed for accounts in {cur}"
    if wd.get("erp_date") in (None, "N/D"): return "the equity risk premium did not answer today"
    still, weeks = MEMO.get("still") or (0, 0)
    if weeks and still / weeks > IDLE_MAX: return f"its price did not move in {still} of the last {weeks} weeks: no beta can be measured on it"
    if "default beta" in str(wd.get("beta_source")) and (not weeks or weeks >= C.BETA_MIN_WEEKS): return "the prices its beta is measured on did not answer today"
    if "default beta" in str(wd.get("beta_source")): return f"no beta: fewer than {C.BETA_MIN_WEEKS} weeks of prices"
    nd = r["drill_down"]["net_debt_detail"]
    if None in (num(nd.get("lt_debt")), num(nd.get("st_debt"))): return R._net_debt_why(r, r["fiscal_year"], {}) + ": the debt is unknown"
    if D:
        least = ke * E / (E + D)                              # with a debt that costs nothing: how much does its cost weigh?
        if kd is None and gap(ke, least) > C.CROSS_CHECK_TOL: return f"the interest paid on a debt of {D:,.0f} is not in the tagged part of the report: the cost of the debt is unknown"
        if kd is not None and kd > BOUNDS["wacc"][1] and gap(w, least) > C.CROSS_CHECK_TOL: return f"the interest of the year is {kd:.1%} of the debt left at the year end: that debt is not the one the interest was paid on"
        if num(r["drill_down"]["tax_detail"].get("rate")) is None and kd and gap(least + kd * D / (E + D), least + kd * (1 - C.TAX_RATE_VALID_RANGE[1]) * D / (E + D)) > C.CROSS_CHECK_TOL: return "no usable tax rate for the cost of the debt: loss before tax, or tax outside the normal range, in every year read"
    if again is not None and gap(w, again) > C.CROSS_CHECK_TOL: return f"not shown, two sources disagree: the cost of capital is {w:.2%} with the debt and the interest of the filing, {again:.2%} with those of Yahoo Finance"
    return None


def price_day(ticker, m, info):
    """The day of the last close. While a market is open Yahoo Finance leaves yesterday out of its days for some hours: the engine then
    gave yesterday's close the day before. Another close on that day = the missing one, if only one weekday is missing."""
    day, price = m["price_date"], num(m["price_listing"])
    if not day or not price or str(info.get("marketState")).upper() != "REGULAR": return day
    h = {str(d)[:10]: float(x) for d, x in yf.Ticker(ticker, session=P._yf_session()).history(period="1mo", auto_adjust=False)["Close"].items() if x == x}
    if day not in h or gap(price, h[day]) <= 2e-5: return day      # the same close, not one a cent away
    d, end = datetime.date.fromisoformat(day), min((x for x in h if x > day), default=(TODAY or datetime.date.today()).isoformat())
    free = [x for i in range(1, 15) if (x := d + datetime.timedelta(days=i)).isoformat() < end and x.weekday() < 5]
    return free[0].isoformat() if len(free) == 1 else None


NEED = {"implied_growth": ("fcf", "net"), "roic": ("nopat", "capital"), "sgr": ("nopat", "capital", "reinvested"), "epv_vs_price_pct": ("nopat", "net"), "wacc": ("total_debt",)}      # what a second source must have shown


def figures(ticker, client, info, load, level, unit=(1.0, None), cov=None, page=None, why=None):
    """The report of the engine, the checks of the rivals and those of this file → the valuation that is stored."""
    C.RIVAL_TICKERS, C.RIVAL_NO_DEBT_LINE = [ticker], {}      # same reading as the rivals: a debt that is not found is unknown, one debt under two names counts once
    C.ADR_RATIO = {ticker: unit[0] or 1.0}
    r = json.loads(json.dumps(P.run_ticker(client, ticker, None, load=load, save=False), default=str))
    m, fy, wd = r["meta"], r["fiscal_year"], r["drill_down"]["wacc_detail"]; end = m["fiscal_year_end"]
    if (datetime.date.today() if TODAY is None else TODAY) - datetime.date.fromisoformat(end) > datetime.timedelta(days=OLD_DAYS): return nothing(f"its last accounts are those of the year ended {end}, more than 18 months ago")
    for name in ("income_stmt", "balance_sheet", "cashflow"): sheet(ticker, name, end)      # Again if one of them did not come
    r["rival_checks"], again = compare(r, ticker)
    from output import report_builder
    base = report_builder.build_valuation_map([r])["rows"][0]; row = R.full_row(base, r, {"name": "", "rival_of": []}); y = str(fy)
    for c in r["rival_checks"]:                               # « 5% apart » is a share of what the line weighs in, when it is not of the line itself
        if c.get("of"): row["reasons"] = json.loads(json.dumps(row["reasons"]).replace(json.dumps(f"({c['gap_pct']:g}% apart, ")[1:-1], json.dumps(f"(a gap of {c['gap_pct']:g}% of {c['of']}, ")[1:-1]))
    why_ = row["reasons"]
    F = {"implied_growth": [num(row["implied_growth"]), why_.get("implied_growth")], "roic": [num(row["roic_by_year"].get(y)), (why_.get("roic_by_year") or {}).get(y)], "wacc": [num(row["wacc"]), why_.get("wacc")],
         "sgr": [num(row["sgr"]) if row["sgr_status"] == "ok" else None, why_.get("sgr")], "epv_vs_price_pct": [num(row["epv_vs_price_pct"]), why_.get("epv_vs_price_pct")]}
    def drop(reason, *names):
        for n in names or F:
            if F[n][0] is not None or not F[n][1]: F[n] = [None, reason]
    if F["roic"][0] is None and not F["roic"][1]: F["roic"][1] = f"no revenue in the accounts of fiscal {fy}: the return on capital is measured on years with revenue" if "revenue" not in r["drill_down"]["three_statement_10y"] and not R._why(r, ("ebit",), fy, {}) else R.reasons(r, {**row, "roic_years_above_wacc": "N/D", "roic_by_year": {}}, {})["roic_years_above_wacc"]
    if y in row["roic_nm_years"]: drop(R.NM_REASON["invested_capital_near_zero"], "roic")

    # the debt and the capital: a figure needs a second source that shows the same
    seen = {c.get("field") for c in r["rival_checks"] if c.get("second_value") is not None and str(c.get("fiscal_end") or end)[:4] == end[:4]}
    if level == "filing":
        for f, need in NEED.items():
            for x in need:
                if x not in seen: drop(f"its {R.LABEL.get(x, x.replace('_', ' '))} could not be compared with a second source for that year: shown once it can", f)
        rd = (r["bloc_A_verdict"].get("reverse_dcf") or {}).get("inputs") or {}; years = {str(c.get("fiscal_end"))[:4] for c in r["rival_checks"] if c.get("field") == "fcf"}
        if len(set(rd.get("fcf_years") or [fy])) > len(years): drop("its free cash flow could not be compared with a second source for every year it is read on: shown once it can", "implied_growth")
    c = next((c for c in r["rival_checks"] if str(c.get("check", "")).startswith("assets =") and str(c.get("year")) == y and c["status"] == "gap"), None)
    if c: drop(f"its assets and the sum of its liabilities and shareholders' equity are {c['gap_pct']:g}% apart: another kind of capital stands between them", "implied_growth", "roic", "sgr", "epv_vs_price_pct")

    # the cost of capital and the number of shares
    PRICED = ("implied_growth", "epv_vs_price_pct")
    sure = len(unit) > 2 and unit[2]; bad = capital_cost(r, unit[1], again); E, fx, cap = num(wd.get("E")), num(m.get("fx_listing_to_reporting")), num(info.get("marketCap")); n = num((r["drill_down"]["three_statement_10y"].get("shares_diluted") or {}).get(y))
    if not bad:
        # the check never uses what it checks: Yahoo's market value knows nothing of the unit read in the report; without it, only a
        # share that the report itself names, counted on its cover, is certain
        if cap and fx:
            if gap(E, cap * fx) > SHARES_TOL: bad = f"not shown, two sources disagree: the price times the shares of the accounts makes {E:,.0f} {m['reporting_currency']}, Yahoo Finance gives a market value of {cap * fx:,.0f}"
        elif not (sure and cov and cov["shares"]): bad = "Yahoo Finance gives no market value today: what one quote stands for cannot be checked"
        elif gap(n, cov["shares"]) > SHARES_TOL: bad = f"not shown, two counts disagree: {n:,.0f} shares in the accounts, {cov['shares']:,.0f} on the cover of the report"
    if not bad and level == "secondary":
        e = next((c for c in r["rival_checks"] if str(c.get("check", "")).startswith("net income") and str(c.get("year")) == y), None)
        if e and abs(e["lhs"] - e["rhs"]) > .05 * abs(e["rhs"]) + .005 * (n or 0): bad = "its net income, its earnings per share and its number of shares do not agree: one of them is in another unit"
    silent = bool(bad) and ("today" in bad or not (cap or unit[1]))      # every reason of a silent source says « today »; without a market value the count could not be settled
    if bad: drop(bad, "wacc", *PRICED); F["wacc"] = [None, bad]
    elif F["wacc"][0] is None: drop(f"it needs the cost of capital: {F['wacc'][1]}", *PRICED)
    for k, (lo, hi) in BOUNDS.items():
        x = F[k][0]
        if x is None or lo <= x <= hi: continue
        F[k] = [None, f"the calculation gives {x:.1%}, outside the range SAINHE takes as plausible ({lo:.3g} to {hi:.3g})".replace(f"({lo:.3g} to {hi:.3g})", f"({lo * 100:g}% to {hi * 100:g}%)".replace("(-", "(−"))]
        if k == "wacc": drop("it needs the cost of capital, which is outside the plausible range", *PRICED)

    st, cur = r["drill_down"]["three_statement_10y"], m["reporting_currency"]; a = row["accounts"]
    A = {k: [num(a[k]), why_.get(f"accounts.{k}")] for k in ("revenue", "net_income", "total_debt")}; A["shares_diluted"] = [n, R._why(r, ("shares_diluted",), fy, {})]
    if (r["drill_down"]["source_map_per_tag"].get("revenue") or {}).get("xbrl_tag") == "yahoo:Operating Revenue": A["revenue"] = [None, "Yahoo Finance gives its operating revenue only, which is not always its whole revenue"]
    if (c := next((c for c in r["rival_checks"] if c.get("field") == "shares_diluted" and c["status"] == "gap"), None)): A["shares_diluted"] = [None, f"not shown, two sources disagree: {c['xbrl']:,.0f} in the filing and {c['second_value']:,.0f} at Yahoo Finance"]
    if level == "filing":
        for k in ("revenue", "net_income", "total_debt"):
            if A[k][0] is not None and k not in seen: A[k] = [None, "no second source shows it for that year yet"]
    cut = "×split" in str((r["drill_down"]["source_map_per_tag"].get("shares_diluted") or {}).get("xbrl_tag"))      # after a split only the market counts the new shares
    told = [(cov["shares"], "on the cover of the report")] if cov and cov["shares"] and not cut else []
    if cap and fx and E and unit[0]: told.append((n * cap * fx / E if n else 0, "in the market value"))
    if A["shares_diluted"][0] is not None and not any(x and gap(n, x) <= SHARES_TOL for x, _ in told): A["shares_diluted"] = [None, f"not shown: {n:,.0f} in the accounts, {told[0][0]:,.0f} {told[0][1]}" if told else "no second source gives the number of its shares"]
    full = lambda x: {"value": x[0], "reason": None if x[0] is not None else x[1] or "no line for it in the accounts read", "fiscal_year": fy, "currency": cur, "filing": page["url"]}
    notes = []
    if (r["bloc_A_verdict"].get("reverse_dcf") or {}).get("inputs", {}).get("fcf_basis") == "median_5y" and F["implied_growth"][0] is not None: notes.append("the free cash flow of the last year is negative: the growth is read on the middle one of the last years")
    if str((r["drill_down"]["source_map_per_tag"].get("ebit") or {}).get("xbrl_tag")).startswith("derived:"): notes.append("no operating income line in the accounts: pre-tax income plus interest is used")
    if F["wacc"][0] is not None and wd.get("rf_proxy"): notes.append(f"the 10-year rate is the US one, {'the currency being tied to the dollar' if wd.get('rf_proxy_reason') == 'usd_peg' else 'corrected for the gap in inflation'}")
    if F["wacc"][0] is not None and "S&P 500" in str(wd.get("beta_source")): notes.append("beta of Yahoo Finance, against the S&P 500")
    if F["wacc"][0] is not None and num(wd.get("kd")) is None and num(wd.get("D")): notes.append("the interest paid is not in the report: the debt is too small to move the cost of capital by 3%")
    return {"level": level, "label": LABEL, "as_of": datetime.date.today().isoformat(), "source": m["source"].split(" — ")[0], "why_secondary": why, "fiscal_year": fy, "fiscal_year_end": end, "currency": cur, "filing": page,
            "price": {"value": num(m["price_listing"]), "listing_currency": m["listing_currency"], "date": price_day(ticker, m, info), "shares_per_unit": unit[0]}, "figures": {k: full(x) for k, x in F.items()}, "accounts": {k: full(x) for k, x in A.items()},
            "checked": sorted({c["field"] for c in r["rival_checks"] if c.get("field") and "second_value" in c}), "gaps": [{k: c.get(k) for k in ("field", "fiscal_end", "xbrl", "second_value", "gap_pct")} for c in r["rival_checks"] if c.get("status") == "gap"],
            "inputs": {k: num(wd.get(k)) for k in ("rf", "erp", "beta", "ke", "kd", "tax_rate", "E", "D")} if F["wacc"][0] is not None else {}, "notes": notes} | ({"silent": 1} if silent else {})


NAMED = {}


def same_company(ticker, cik, name):
    """The company of the site this line belongs to (a second class, a receipt, another exchange), or None: same number at the SEC, or same
    full name at Yahoo Finance, asked only for those that share a word with it or are its initials."""
    words = lambda t: {w for w in re.findall(r"\w{3,}", (t or "").lower())}
    initials = lambda t: "".join(w[0] for w in re.findall(r"\w+", t.lower()))      # AMD: Advanced Micro Devices
    try: known = [(h["t"], h["name"]) for h in json.loads((ROOT / "data/stock/lab_data.json").read_text(encoding="utf-8"))["holdings"]] + [(x["ticker"], x["name"]) for x in json.loads((ROOT / "data/stock/rivals/rivals_map.json").read_text(encoding="utf-8"))["rows"]]
    except (OSError, ValueError, KeyError): return None
    for t, short in known:
        try: number = json.loads(next(f for d in ("", "rivals/") if (f := ROOT / f"data/stock/{d}{t}_report.json").exists()).read_text(encoding="utf-8")).get("cik")
        except (OSError, ValueError, StopIteration): continue
        if cik and number == cik: return t
        if name and (words(short) & words(name) or len(short) > 2 and initials(name).startswith(short.lower())):
            if t not in NAMED:
                i = yf.Ticker(t, session=P._yf_session()).info or {}
                if not i.get("quoteType"): raise Again(TOMORROW)      # silent: a second value for a company of the site is worse than waiting
                NAMED[t] = i.get("longName")
            if NAMED[t] and NAMED[t].lower() == name.lower(): return t
    return None


def sister(ticker, t):
    """The valuation of the company, as the site gives it: one company, one cost of capital. What is compared with a price stays with the line the site follows."""
    v = site(t)
    if v:
        v["price"]["line"] = t; e = v["figures"]["epv_vs_price_pct"]; e["value"], e["reason"] = None, f"SAINHE compares it with the price of {t}, not of this line"
        v["notes"].append(f"another line of a company SAINHE follows as {t}: the figures of the company, one value for all its lines")
    return v


def site(ticker):
    """A company of the site or one of its rivals: the figures published there, so that one figure has one value."""
    for folder, name in ((ROOT / "data/stock", "valuation_map.json"), (ROOT / "data/stock/rivals", "rivals_map.json")):
        try: row = next((x for x in json.loads((folder / name).read_text(encoding="utf-8"))["rows"] if x["ticker"] == ticker), None); r = json.loads((folder / f"{ticker}_report.json").read_text(encoding="utf-8")) if row else None
        except (OSError, ValueError): continue
        if not row or not r: continue
        why = {**(row.get("missing_reasons") or {}), **(row.get("reasons") or {})}; y = str(r["fiscal_year"]); m = r["meta"]; src = r["drill_down"]["source_map_per_tag"].get("revenue") or {}
        url = src.get("edgar_filing_url") or r["drill_down"].get("edgar_filings_index"); sec = m["source"].startswith("Yahoo")
        F = {"implied_growth": row["implied_growth"], "roic": None if y in row["roic_nm_years"] else row["roic_by_year"].get(y), "wacc": row["wacc"], "sgr": row["sgr"] if row["sgr_status"] == "ok" else None, "epv_vs_price_pct": row["epv_vs_price_pct"]}
        full = lambda x, w: {"value": num(x), "reason": None if num(x) is not None else w or "not shown on the site for that year", "fiscal_year": r["fiscal_year"], "currency": m["reporting_currency"], "filing": url}
        words = {"roic": R.NM_REASON["invested_capital_near_zero"] if y in row["roic_nm_years"] else why.get("roic_years_above_wacc"), "sgr": R.NM_REASON.get(row.get("sgr_nm_reason")) or why.get("sgr")}
        st = r["drill_down"]["three_statement_10y"]; at = lambda n: (st.get(n) or {}).get(y); nd = r["drill_down"]["net_debt_detail"]; D = [num(nd.get(k)) for k in ("lt_debt", "st_debt")]
        A = {"revenue": at("revenue"), "net_income": at("net_income"), "total_debt": sum(D) if None not in D else None, "shares_diluted": at("shares_diluted")}
        if "accounts" in row: A = {k: row["accounts"].get(k) for k in ("revenue", "net_income", "total_debt")} | {"shares_diluted": None}; why.setdefault("accounts.shares_diluted", "no second source gives the number of its shares")      # a rival: what the site withholds is withheld here
        return {"level": "secondary" if sec else "filing", "label": OURS if folder.name == "stock" else LABEL, "as_of": r["as_of"], "source": m["source"].split(" — ")[0], "why_secondary": m["source"].split(" — ")[-1] if sec else None, "fiscal_year": r["fiscal_year"], "fiscal_year_end": m["fiscal_year_end"], "currency": m["reporting_currency"],
                "filing": {"url": url}, "price": {"value": num(m["price_listing"]), "listing_currency": m["listing_currency"], "date": m["price_date"], "shares_per_unit": m["adr_ratio"]}, "figures": {k: full(x, words.get(k) or why.get(k)) for k, x in F.items()},
                "accounts": {k: full(x, why.get(f"accounts.{k}")) for k, x in A.items()}, "checked": [], "gaps": [], "inputs": {}, "notes": [] if folder.name == "stock" else ["read like the companies of the Stock Analysis page of SAINHE, as a direct rival"]}
    return None


TODAY = None


def value(ticker, client, today=None):
    """The valuation of one ticker. Raises Again when a source is silent."""
    global TODAY
    TODAY = today; MEMO.clear(); now = today or datetime.date.today()
    if (v := site(ticker)): return v
    try:
        info = yf.Ticker(ticker, session=P._yf_session()).info or {}
        if not info.get("quoteType"): raise Again(TOMORROW)
        if info["quoteType"] in KIND: return nothing(KIND[info["quoteType"]])
        if not info.get("currency"): raise Again(TOMORROW)
        try: cik = client.ticker_to_cik(ticker)
        except KeyError: cik = None
        if (t := same_company(ticker, cik, info.get("longName"))) and (v := sister(ticker, t)): return v
        why, subs, rep, number = "no report at the SEC under this ticker", None, None, ""
        if cik:
            subs = client.submissions(cik); rep, all_ = last_report(subs); number = (rep or {}).get("fileNumber") or ""; why = "no annual report at the SEC yet"
        if (no := business(info, subs, number)): return nothing(no)
        if rep:
            if (now - datetime.date.fromisoformat(rep["reportDate"])).days > OLD_DAYS: return nothing(f"its last annual report at the SEC is that of the year ended {rep['reportDate']}, more than 18 months ago")
            try:
                facts, _, end = clean(raw_facts(client, cik, rep), rep["form"], rep["reportDate"])
                accn = rep["accessionNumber"]; at = lambda x: f"https://www.sec.gov/Archives/edgar/data/{cik}/{x.replace('-', '')}/"
                try: cov = cover(client.get_text(at(accn) + "R1.htm", f"cover:{accn}"))
                except Exception as e:
                    if getattr(getattr(e, "response", None), "status_code", None) != 404: raise
                    cov = {"lines": [], "shares": None}
                unit = quoted(ticker, cov, subs.get("tickers") or [], rep["form"])
                if "receipt" in (unit[1] or "") and rep["primaryDocument"]:
                    text = client.get_text(at(accn) + rep["primaryDocument"], f"report:{accn}"); titles = {r for x in cov["lines"] if "depositary" in x["title"].lower() and (r := ratio(x["title"])[0])}
                    if unit[1] == BOTH and re.search(r"\bnot for trading\b", first_pages(text), re.I): unit = (titles.pop(), None) if len(titles) == 1 else (None, ratio("depositary")[1])      # the ordinary share is registered, the receipt is quoted
                    if unit[1] != BOTH and unit[0] is None and (n := printed_ratio(text)): unit = (n, None)
                if unit[1] == "not an ordinary share": return nothing("not an ordinary share of the company, but another line it has listed: these figures describe the ordinary share")
                page = {"form": rep["form"], "filed": rep["filingDate"], "url": at(accn) + (rep["primaryDocument"] or "")}
                return figures(ticker, client, info, filed(ticker, cik, facts, rep["form"], end), "filing", unit, cov, page)
            except NoAccounts as e: why = str(e)
        code, said = yahoo_currency(ticker), info.get("financialCurrency")
        if code and said and code != said: return nothing(f"Yahoo Finance gives its accounts in two currencies, {said} and {code}: no way to know which is right")
        if not (code or said): return nothing("Yahoo Finance gives no accounts for it")
        try: return figures(ticker, client, info, yahoo_accounts(ticker, why), "secondary", page={"form": "Yahoo Finance", "filed": None, "url": f"https://finance.yahoo.com/quote/{ticker}/financials"}, why=why)
        except NoAccounts as e: return nothing(f"{why}, and {str(e)[0].lower() + str(e)[1:] if not str(e).startswith('Yahoo') else str(e)}")
    except Exception as e:
        if type(e).__module__.split(".")[0] in ("requests", "curl_cffi", "yfinance", "urllib3") or isinstance(e, (ConnectionError, TimeoutError)) or "EDGAR_CONTACT_EMAIL" in str(e): raise Again(TOMORROW) from None
        raise


class Forgets:
    """In place of the bases where yfinance keeps the tickers it was asked: it keeps nothing."""
    def lookup(self, key): return None
    def store(self, key, value): pass


def no_names(yf, folder):
    """yfinance keeps the tickers it was asked in two small bases: replaced by objects that keep nothing; the rest (its cookie) goes to a folder that is deleted.
    A yfinance that no longer lets itself be replaced stops here: no valuation is better than a trace of what a reader holds."""
    yf.set_tz_cache_location(folder)
    from yfinance import cache as K
    K._TzCacheManager._tz_cache, K._ISINCacheManager._isin_cache = kept = Forgets(), Forgets()
    if (K.get_tz_cache(), K.get_isin_cache()) != kept: raise RuntimeError("yfinance changed: it would write tickers on the disk")


def serve():
    out = os.fdopen(os.dup(1), "w", encoding="utf-8"); sys.stdout = sys.stderr = open(os.devnull, "w"); logging.disable(logging.CRITICAL)      # the engine and yfinance name companies in what they print
    start(); from edgar.edgar_client import EdgarClient
    with contextlib.nullcontext(os.environ["SAINHE_TMP"]) if os.environ.get("SAINHE_TMP") else tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:      # the Engine owns and deletes its own
        no_names(yf, tmp)
        client = EdgarClient(":memory:")
        for line in sys.stdin:
            try: v = json.dumps(value(json.loads(line), client), ensure_ascii=False, allow_nan=False)
            except Again: v = '{"again": 1}'
            except Exception as e: v = json.dumps({"error": type(e).__name__})
            client._db.execute("DELETE FROM edgar_cache WHERE key <> 'ticker_map'")      # a company is 5 MB, and is read once
            print(v, file=out, flush=True)


if __name__ == "__main__" and "--serve" in sys.argv: serve()
