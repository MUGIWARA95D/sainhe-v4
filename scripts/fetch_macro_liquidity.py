"""
fetch_macro_liquidity.py — Global macro liquidity & valuation data.

Sources (zero paid APIs):
  FRED API (free key)   : Fed/RRP/TGA, US M2, HY OAS, JGB/UK yields
  PBoC (no key)         : China M2, yearly change as written in the monthly Financial Statistics Report
  Vanguard (no key)     : emerging markets P/E, the fund manager's own month-end ratio (VWO)
  ECB SDW (no key)      : ECB balance sheet, EU M3, Bund 10Y/2Y
  yfinance              : P/E proxies (VGK/EWJ/MCHI), GC=F/^GSPC ratio, USD/CNH
  shillerdata.com (author's workbook) : Shiller CAPE US

Run: python scripts/fetch_macro_liquidity.py
Requires: FRED_API_KEY in environment (free at fred.stlouisfed.org/docs/api/api_key.html)
"""

import html
import json
import os
import re
import sys
import time
import datetime as dt
import sqlite3
from pathlib import Path
from urllib.parse import urljoin

import requests
import yfinance as yf
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import DB_PATH, PE_PLAUSIBLE_RANGE


# ── Load .env (no python-dotenv needed) ───────────────────────────────────────

def _load_dotenv():
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())

_load_dotenv()


# ── Constants ─────────────────────────────────────────────────────────────────

FRED_KEY  = os.environ.get("FRED_API_KEY", "")
FRED_BASE = "https://api.stlouisfed.org/fred/series/observations"

# ECB Data Portal. L'ancien hôte sdw-wsrest.ecb.europa.eu a été supprimé (DNS mort,
# vérifié 2026-11-20) : le garder ne faisait qu'ajouter une erreur à chaque run.
ECB_ENDPOINTS = [
    "https://data-api.ecb.europa.eu/service/data",
]
# Bilan Eurosystème hebdomadaire (millions EUR). L'ancienne clé
# W.U2.C.A.U20.EUR.E.1.Z5.0000.Z01.E renvoie HTTP 400 depuis 2026.
ECB_TOTAL_ASSETS_KEY = "W.U2.C.T000000.Z5.Z01"

# Bank of Japan Time-Series API (sans clé) — M2 encours moyens, 100 millions JPY, mensuel
BOJ_API = "https://www.stat-search.boj.or.jp/api/v1/getDataCode"
BOJ_M2_DB, BOJ_M2_CODE = "MD02", "MAM1NAM2M2MO"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}
TIMEOUT = 20

# FRED series IDs → (column_name, description)
FRED_SERIES = {
    "WALCL"          : "Fed Total Assets (B USD, weekly)",
    "RRPONTSYD"      : "Overnight Reverse Repo (B USD, daily)",
    "WTREGEN"        : "Treasury General Account (B USD, weekly)",
    "M2SL"           : "US M2 Money Stock (B USD, monthly)",
    "ECBASSETSW"     : "ECB/Eurosystem Total Assets (M EUR, weekly) — fallback ECB",
    # MYAGM2CNM189N (China M2) : série arrêtée en 2019-08 → retirée.
    "BAMLH0A0HYM2"    : "US HY OAS — ICE BofA (%, daily)",
    "BAMLHE00EHYIOAS" : "EU HY OAS — ICE BofA Euro (%, daily)",     # BAMLHE00EHY2EY discontinued
    "IRLTLT01JPM156N": "JGB 10Y Yield (%, monthly)",
    "IRLTLT01GBM156N": "UK Gilt 10Y Yield (%, monthly)",
}

# ECB SDW series → description
ECB_SERIES = {
    # ILM dataset — Internal Liquidity Management (weekly balance sheet)
    ("ILM", ECB_TOTAL_ASSETS_KEY): "Eurosystem Total Assets (M EUR, weekly)",
    # YC dataset — yield curve (daily)
    ("YC",  "B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y")  : "Euro AAA 10Y Yield (daily)",
    ("YC",  "B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y")   : "Euro AAA 2Y Yield (daily)",
    # BSI dataset — balance sheet items (monthly M3)
    ("BSI", "M.U2.Y.V.M30.X.I.U2.2300.Z01.E")    : "EU M3 Money Supply (monthly)",
}


# ── FRED ──────────────────────────────────────────────────────────────────────

def _redact(msg) -> str:
    """Masque la clé FRED dans un message d'erreur (les exceptions requests contiennent l'URL complète)."""
    s = re.sub(r"(api_key=)[^&\s'\"]+", r"\1***", str(msg))
    return s.replace(FRED_KEY, "***") if FRED_KEY else s


def _fred_obs(series_id: str, n: int = 14, lookback_years: int = 4) -> list[dict]:
    """
    Returns last n observations [{date, value}] sorted newest first.
    Uses observation_start — works on all FRED series (no sort_order issues).
    lookback_years: increase for monthly series with long publication lags (e.g. China M2).
    Retries with backoff on 429 (FRED rate-limits per IP, and GitHub Actions runners share IPs).
    """
    if not FRED_KEY:
        print(f"[fred] No FRED_API_KEY — skipping {series_id}")
        return []
    obs_start = (dt.date.today() - dt.timedelta(days=lookback_years * 365)).isoformat()
    params = {
        "series_id"        : series_id,
        "api_key"          : FRED_KEY,
        "file_type"        : "json",
        "observation_start": obs_start,
    }
    backoffs = [5, 15, 30]   # seconds; 3 retries on 429 AND on transient errors
    last_err = None
    for attempt, wait in enumerate([0] + backoffs):
        if wait: time.sleep(wait)
        try:
            r = requests.get(FRED_BASE, params=params, headers=HEADERS, timeout=TIMEOUT)
            if r.status_code == 429 and attempt < len(backoffs):
                print(f"[fred] {series_id} 429 rate-limited, retry in {backoffs[attempt]}s ({attempt+1}/{len(backoffs)})")
                continue
            if 400 <= r.status_code < 500 and r.status_code != 429:
                # Erreur client (série inconnue, clé invalide) : inutile de réessayer
                print(f"[fred] {series_id} HTTP {r.status_code} — {_redact(r.text[:160])}")
                return []
            r.raise_for_status()
            raw = r.json().get("observations", [])
            clean = [
                {"date": o["date"], "value": float(o["value"])}
                for o in raw
                if o.get("value") not in (".", None, "")
            ]
            return sorted(clean, key=lambda x: x["date"], reverse=True)[:n]
        except Exception as e:
            # Avant : le `return []` était DANS la boucle → toute erreur passagère
            # (timeout, 5xx) abandonnait au 1er essai, sans log. Maintenant : retry + log.
            last_err = e
            if attempt < len(backoffs):
                print(f"[fred] {series_id} {type(e).__name__}: {_redact(e)} — retry in {backoffs[attempt]}s")
    print(f"[fred] {series_id} error after retries: {type(last_err).__name__}: {_redact(last_err)}")
    return []


def _yoy(series: list[dict]) -> float | None:
    """YoY % change from a list of monthly obs sorted newest first."""
    if len(series) < 13:
        return None
    v_now  = series[0]["value"]
    v_prev = series[12]["value"]
    if not v_prev:
        return None
    return round((v_now - v_prev) / abs(v_prev) * 100, 2)


def _wkchg(series: list[dict]) -> float | None:
    """Week-over-week % change."""
    if len(series) < 2:
        return None
    v_now  = series[0]["value"]
    v_prev = series[1]["value"]
    if not v_prev:
        return None
    return round((v_now - v_prev) / abs(v_prev) * 100, 3)


# ── ECB SDW ───────────────────────────────────────────────────────────────────

def _ecb_obs(dataset: str, series_key: str, n: int = 14) -> list[dict]:
    """
    Returns last n observations from ECB REST API.
    Tries new endpoint (data-api.ecb.europa.eu) first, then legacy SDW.
    Each one is asked twice: the ECB's first call often hangs, the next one answers at once (22 Dec 2026).
    """
    for base in [e for e in ECB_ENDPOINTS for _ in range(2)]:
        try:
            url = f"{base}/{dataset}/{series_key}"
            r = requests.get(
                url,
                params={"format": "jsondata", "lastNObservations": n},
                headers={**HEADERS, "Accept": "application/json"},
                timeout=TIMEOUT,
            )
            r.raise_for_status()
            data = r.json()

            series_data  = data["dataSets"][0]["series"]
            first_key    = next(iter(series_data))
            observations = series_data[first_key]["observations"]
            time_periods = data["structure"]["dimensions"]["observation"][0]["values"]

            result = []
            for idx, period in enumerate(time_periods):
                obs = observations.get(str(idx))
                if obs and obs[0] is not None:
                    result.append({"date": period["id"], "value": float(obs[0])})
            return sorted(result, key=lambda x: x["date"], reverse=True)[:n]

        except Exception as e:
            print(f"[ecb] {base}/{dataset}/{series_key} error: {e}")
            continue  # ask again, then next endpoint

    return []  # all endpoints failed


def _iso_week_to_date(period: str) -> str:
    """'2026-W46' (format ECB hebdo) → '2026-11-13' (vendredi de la semaine). Sinon inchangé."""
    try:
        y, w = period.split("-W")
        return dt.date.fromisocalendar(int(y), int(w), 5).isoformat()
    except (ValueError, AttributeError):
        return period


# ── Bank of Japan ─────────────────────────────────────────────────────────────

def _boj_obs(db: str, code: str, n: int = 14) -> list[dict]:
    """
    Dernières n observations mensuelles d'une série BoJ, triées plus récente d'abord.
    Format date "YYYY-MM". [] si erreur (loggée).
    """
    start = (dt.date.today() - dt.timedelta(days=(n + 3) * 31)).strftime("%Y%m")
    try:
        r = requests.get(
            BOJ_API,
            params={"format": "json", "lang": "en", "db": db, "code": code, "startDate": start},
            headers=HEADERS, timeout=TIMEOUT,
        )
        r.raise_for_status()
        res = r.json()["RESULTSET"][0]["VALUES"]
        pairs = [
            {"date": f"{str(d)[:4]}-{str(d)[4:6]}", "value": float(v)}
            for d, v in zip(res["SURVEY_DATES"], res["VALUES"])
            if v is not None
        ]
        return sorted(pairs, key=lambda x: x["date"], reverse=True)[:n]
    except Exception as e:
        print(f"[boj] {db}/{code} error: {e}")
        return []


# ── Yield Curve Signal ────────────────────────────────────────────────────────

def _yc_signal(spread: float | None) -> str | None:
    """Classifies 10Y−2Y spread into 4 regimes (same logic as box_01_macro)."""
    if spread is None:
        return None
    if spread >= 1.00:  return "steep"
    if spread >= 0.00:  return "flat"
    if spread >= -0.50: return "partial_inversion"
    return "full_inversion"


# ── MoF Japan — daily JGB yields (CSV, no key) ───────────────────────────────

def _mof_jgb_yields(maturities=(2, 10)) -> dict:
    """
    Fetch daily JGB yields from Ministry of Finance Japan.
    URL: https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv
    CSV header: Date, 1Y, 2Y, 3Y, 4Y, 5Y, 6Y, 7Y, 8Y, 9Y, 10Y, 15Y, 20Y, 25Y, 30Y, 40Y
    Date format: YYYY/M/D; values in % (already decimal, e.g. 0.684)
    Returns {mat_int: {"date": "YYYY-MM-DD", "value": float}, ...}
    """
    url = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv"
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        lines = [l.strip() for l in r.text.strip().split("\n") if l.strip()]

        # Find header line (contains maturity labels)
        header      = None
        header_idx  = 0
        for i, line in enumerate(lines):
            cols = [c.strip().strip('"') for c in line.split(",")]
            if any(c in ("2Y", "10Y", "5Y") for c in cols):
                header      = cols
                header_idx  = i
                break
        if header is None:
            print("[mof] JGB CSV: header not found")
            return {}

        result = {}
        for line in reversed(lines[header_idx + 1:]):
            parts = [c.strip().strip('"') for c in line.split(",")]
            if len(parts) < 2 or not parts[0]:
                continue
            # Parse date: YYYY/M/D or YYYY-MM-DD
            date_str = parts[0]
            try:
                if "/" in date_str:
                    y, m, d = date_str.split("/")
                    date_iso = f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
                else:
                    date_iso = date_str
            except Exception:
                continue

            for mat in maturities:
                if mat in result:
                    continue
                col_name = f"{mat}Y"
                if col_name in header:
                    idx = header.index(col_name)
                    if idx < len(parts) and parts[idx] not in ("", "-", "N/A", "—"):
                        try:
                            val = float(parts[idx])
                            result[mat] = {"date": date_iso, "value": val}
                        except ValueError:
                            pass
            if len(result) == len(maturities):
                break

        return result
    except Exception as e:
        print(f"[mof] JGB CSV error: {e}")
        return {}


# ── ChinaBond CCDC — CGB yields (scraped, no key) ─────────────────────────────

def _chinabond_yield(maturity_years: int) -> dict | None:
    """
    Fetch CGB yield from ChinaBond CCDC (official Chinese bond clearing house).
    Returns {"date": "YYYY-MM-DD", "value": float} or None.
    Falls back to a simpler JSON endpoint if HTML scrape fails.
    """
    today = dt.date.today()
    start = (today - dt.timedelta(days=30)).strftime("%Y-%m-%d")
    end   = today.strftime("%Y-%m-%d")

    # Primary endpoint: CCDC history query
    url = "https://yield.chinabond.com.cn/cbweb-pbc-web/pbc/historyQuery"
    params = {
        "startDate": start,
        "endDate"  : end,
        "gjqx"     : str(maturity_years),
        "qxId"     : "hzsylqx",
        "locale"   : "en_US",
    }
    try:
        r = requests.get(url, params=params, headers={**HEADERS, "Referer": "https://yield.chinabond.com.cn/"}, timeout=TIMEOUT)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")

        # Format CCDC (constaté 2026-11-20) : une ligne par jour, plus récente d'abord :
        #   [nom de la courbe | date | 3M | 6M | 1Y | 3Y | 5Y | 7Y | 10Y | 30Y]
        # seule la colonne de la maturité demandée est remplie. L'ancien parseur lisait
        # cells[0] comme date et cells[1] comme taux → jamais de nombre → toujours None.
        for row in soup.find_all("tr"):
            texts = [c.get_text(strip=True) for c in row.find_all("td")]
            if not texts or "Government" not in texts[0]:
                continue
            date_idx = next((i for i, t in enumerate(texts)
                             if re.fullmatch(r"\d{4}[-/]\d{2}[-/]\d{2}", t)), None)
            if date_idx is None:
                continue
            for t in texts[date_idx + 1:]:
                try:
                    val = float(t)
                except ValueError:
                    continue
                if 0 < val < 20:                # sanity check: yield must be 0–20%
                    return {"date": texts[date_idx].replace("/", "-"), "value": val}
    except Exception as e:
        print(f"[chinabond] {maturity_years}Y CGB error: {e}")

    print(f"[chinabond] No data found for {maturity_years}Y CGB")
    return None


# ── Bundesbank — official Bund yields, no key ──────────────────────────────────────────

BUNDESBANK_URL = ("https://api.statistiken.bundesbank.de/rest/data/BBSIS/"
                  "D.I.ZAR.ZI.EUR.S1311.B.A604.{mat}.R.A.A._Z._Z.A?lastNObservations={n}&format=csv&lang=en")


def _bundesbank_yield(maturity: str, n: int = 3) -> list[dict]:
    """
    Daily yield of German Federal securities from the Bundesbank (official, free, no key).
    maturity: 'R10XX' = 10 years, 'R02XX' = 2 years. Returns [{date, value}] newest first.
    stooq.com (the former source) now answers automated requests with an HTML page: it failed
    silently, and the euro-area AAA curve of the ECB was shown under the « Bund » label.
    """
    try:
        r = requests.get(BUNDESBANK_URL.format(mat=maturity, n=n), headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        result = []
        for line in r.text.lstrip("\ufeff").splitlines():
            parts = line.split(",")
            if len(parts) >= 2 and re.match(r"^\d{4}-\d{2}-\d{2}$", parts[0]) and parts[1] not in ("", "."):
                try:
                    result.append({"date": parts[0], "value": float(parts[1])})
                except ValueError:
                    pass
        if not result:
            print(f"[bundesbank] {maturity}: no observation in the answer")
        return sorted(result, key=lambda x: x["date"], reverse=True)[:n]
    except Exception as e:
        print(f"[bundesbank] {maturity} error: {e}")
        return []


# ── yfinance ──────────────────────────────────────────────────────────────────

def _yf_info(ticker: str) -> dict:
    """Fetch yfinance .info with retry on rate limit (3 attempts, backoff)."""
    for attempt in range(3):
        try:
            time.sleep(3 + attempt * 5)   # 3s, 8s, 13s
            return yf.Ticker(ticker).info
        except Exception as e:
            msg = str(e).lower()
            if "rate" in msg or "too many" in msg or "429" in msg:
                wait = 15 * (attempt + 1)
                print(f"[yf] {ticker} rate limited (attempt {attempt+1}), waiting {wait}s...")
                time.sleep(wait)
            else:
                print(f"[yf] {ticker} error: {e}")
                return {}
    return {}


def _pe_proxies() -> dict:
    """P/E ratios from ETF proxies via yfinance .info."""
    # Émergents : plus chez Yahoo, qui donne 4,2 à 4,4 pour EEM, IEMG et VWO (22 déc. 2026) → _vanguard_pe().
    proxies = {"pe_eu": "VGK", "pe_jp": "EWJ", "pe_cn": "MCHI"}
    result  = {}
    lo, hi = PE_PLAUSIBLE_RANGE
    for col, ticker in proxies.items():
        info = _yf_info(ticker)
        pe   = info.get("trailingPE")          # publié « trailing P/E » : jamais le P/E prévu (forwardPE) à sa place (23 déc. 2026)
        result[col] = round(float(pe), 1) if pe else None
        if result[col] is not None and not lo <= result[col] <= hi:
            print(f"[yf] {ticker} P/E = {result[col]} hors de [{lo:g}, {hi:g}] → N/D")
            result[col] = None
        if result[col]:
            print(f"[yf] {ticker} P/E = {result[col]}")
    return result


def _fast_price(ticker: str) -> float | None:
    """Get last price via fast_info with retry."""
    for attempt in range(3):
        try:
            time.sleep(2 + attempt * 3)
            return yf.Ticker(ticker).fast_info.last_price
        except Exception as e:
            msg = str(e).lower()
            if "rate" in msg or "too many" in msg or "429" in msg:
                wait = 10 * (attempt + 1)
                print(f"[yf] {ticker} rate limited, waiting {wait}s...")
                time.sleep(wait)
            else:
                print(f"[yf] {ticker} fast_info error: {e}")
                return None
    return None


def _daily_closes(ticker: str) -> dict[str, float]:
    """{day: close} of the last sessions; empty when Yahoo does not answer."""
    for attempt in range(3):
        try:
            time.sleep(2 + attempt * 3)
            closes = yf.Ticker(ticker).history(period="5d")["Close"].dropna()
            return {d.strftime("%Y-%m-%d"): float(c) for d, c in closes.items() if c > 0}
        except Exception as e:
            print(f"[yf] {ticker} history error ({attempt + 1}/3): {e}")
    return {}


def _copper_gold() -> tuple:
    """
    Returns (copper_price_lbr, gold_oz, copper_gold_ratio).
    HG=F is USD/lb (US Copper front month), GC=F is USD/oz (Gold futures front month).
    Cu/Au ratio = (copper × 100) / gold — proxy for industrial vs safe-haven demand balance.
    >0.35: industrial expansion; 0.25–0.35: mid-cycle; 0.18–0.25: risk-off; <0.18: cycle stress.
    """
    copper = _fast_price("HG=F")
    gold   = _fast_price("GC=F")
    if copper and gold and gold > 0:
        ratio = round((copper * 100) / gold, 4)
        return round(copper, 4), round(gold, 2), ratio
    return None, None, None


def _gold_stocks_ratio() -> float | None:
    """Price of an ounce of gold (GC=F, front-month future) / S&P 500, on the last day both have: gold trades at night, the index
    does not. Until 24 Dec 2026 ten GLD shares stood for an ounce; the fund's fees have eaten 8 % of it since 2004."""
    gold, sp = _daily_closes("GC=F"), _daily_closes("^GSPC")
    day = max(gold.keys() & sp.keys(), default=None)
    return round(gold[day] / sp[day], 4) if day else None


def _cnh_usd() -> float | None:
    """USD/CNH exchange rate as yuan stress indicator."""
    v = _fast_price("CNH=X")
    return round(v, 4) if v else None



# ── Published by the source itself: China M2, emerging markets P/E ────────────

PBOC_REPORTS = "https://www.pbc.gov.cn/en/3688247/3688978/3709137/index.html"
VANGUARD_VWO = "https://investor.vanguard.com/vmf/api/VWO/characteristic"
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
_UP, _DOWN = {"rising", "increasing", "growing", "up"}, {"falling", "decreasing", "declining", "down"}


def _pboc_latest(page: str) -> tuple[str, int] | None:
    """(address, year) of the newest Financial Statistics Report, the first of the PBoC list."""
    for a, label in re.findall(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S):
        m = re.search(r"Financial Statistics Report \([^)]*(\d{4})\)", html.unescape(re.sub(r"<[^>]+>", "", label)).replace("\xa0", " "))
        if m:
            return urljoin(PBOC_REPORTS, a), int(m[1])
    return None


def _pboc_m2(page: str, year: int) -> tuple[float, str] | None:
    """(yearly change of M2 in percent, month) as the PBoC writes it. A sentence it has never used gives nothing."""
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))
    m = re.search(r"At end-(\w+), broad money supply \(M2\) stood at RMB[\d.,]+ trillion, (\w+) by ([\d.]+) percent year on year", t)
    if not m or m[1] not in _MONTHS or m[2] not in _UP | _DOWN:
        return None
    return float(m[3]) * (-1 if m[2] in _DOWN else 1), f"{year}-{_MONTHS.index(m[1]) + 1:02d}"


def _china_m2() -> tuple[float, str] | None:
    try:
        r = requests.get(PBOC_REPORTS, headers=HEADERS, timeout=TIMEOUT); r.raise_for_status(); r.encoding = "utf-8"
        last = _pboc_latest(r.text)
        if not last:
            print("[pboc] no Financial Statistics Report in the list"); return None
        r = requests.get(last[0], headers=HEADERS, timeout=TIMEOUT); r.raise_for_status(); r.encoding = "utf-8"
        got = _pboc_m2(r.text, last[1])
        print(f"[pboc] China M2 YoY = {got[0]}% (as of {got[1]})" if got else f"[pboc] M2 sentence not found in {last[0]}")
        return got
    except Exception as e:
        print(f"[pboc] error: {e}")
        return None


def _vanguard_pe(j: dict) -> tuple[float, str] | None:
    """(P/E, month-end) published by Vanguard for its own fund; None if unreadable, undated or outside PE_PLAUSIBLE_RANGE."""
    f = ((j or {}).get("equityCharacteristic") or {}).get("fund") or {}
    m, day = re.fullmatch(r"([\d.]+)x", str(f.get("priceEarningsRatio") or "")), str(f.get("priceEarningsRatioDate") or "")[:10]
    if not m or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or not PE_PLAUSIBLE_RANGE[0] <= float(m[1]) <= PE_PLAUSIBLE_RANGE[1]:
        return None
    return float(m[1]), day


def _em_pe() -> tuple[float, str] | None:
    try:
        r = requests.get(VANGUARD_VWO, headers=HEADERS, timeout=TIMEOUT); r.raise_for_status()
        got = _vanguard_pe(r.json())
        print(f"[vanguard] VWO P/E = {got[0]} (as of {got[1]})" if got else "[vanguard] VWO: no usable P/E → N/D")
        return got
    except Exception as e:
        print(f"[vanguard] error: {e}")
        return None


def _recent(day: str, today: dt.date | None = None, limit: int = 120) -> bool:
    """A page that stopped moving still answers: its figure is not published for ever. Same limit as a kept figure (CARRY)."""
    d = dt.date.fromisoformat(day if len(day) == 10 else day + "-01"); ok = 0 <= ((today or dt.date.today()) - d).days <= limit
    if not ok: print(f"[age] a figure of {day} is not published as the latest")
    return ok


# ── Shiller CAPE ─────────────────────────────────────────────────────────────

SHILLER_PAGE = "https://shillerdata.com/"      # Professor Shiller's own page: the file's address changes with each edition
CAPE_MIN, CAPE_MAX = 5.0, 60.0                 # the series has gone from 4.8 (1920) to 44.2 (1999)


def cape_from_workbook(content: bytes) -> tuple[float, str] | None:
    """(CAPE, last day of its month) of the last month built on published figures only. The file ends with one or two months whose
    consumer prices are estimated by its author, and says so in its last line (« Nov/Dec CPI estimated »): those are left out."""
    import calendar
    import xlrd
    sheet = xlrd.open_workbook(file_contents=content).sheet_by_name("Data")
    head = next(r for r in range(20) if str(sheet.cell_value(r, 0)).strip() == "Date")
    col = [str(v).strip() for v in sheet.row_values(head)].index("CAPE")
    names = {m: i for i, m in enumerate(calendar.month_abbr) if m}
    rows, guessed = [], set()
    for r in range(head + 1, sheet.nrows):
        line = sheet.row_values(r)
        if isinstance(line[0], float) and isinstance(line[col], float):
            year = int(line[0]); rows.append((year, round((line[0] - year) * 100), line[col]))      # 2026.1 is October
        for cell in line:
            m = re.match(r"((?:[A-Z][a-z]{2}/?)+) CPI estimated", str(cell).strip())
            if m:
                guessed |= {names[x] for x in m.group(1).split("/") if x in names}
    if guessed:
        year = rows[-1][0] if rows else 0
        while rows and rows[-1][1] in guessed and rows[-1][0] >= year - 1 and len(guessed) < 12:
            rows.pop()
    if not rows or not CAPE_MIN < rows[-1][2] < CAPE_MAX or not 1 <= rows[-1][1] <= 12:
        return None
    y, m, v = rows[-1]
    return round(v, 2), f"{y}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}"


def _cape_shiller() -> tuple[float, str] | None:
    """multpl.com, read until December 2026, refuses the connection: the figure now comes from its author."""
    try:
        page = requests.get(SHILLER_PAGE, headers=HEADERS, timeout=TIMEOUT); page.raise_for_status()
        link = re.search(r'(?:https:)?//[^"\s]+/ie_data\.xls[^"\s]*', page.text)
        if not link:
            print("[cape] shillerdata.com: no workbook on the page"); return None
        url = link.group(0) if link.group(0).startswith("http") else "https:" + link.group(0)
        book = requests.get(url, headers=HEADERS, timeout=60); book.raise_for_status()
        got = cape_from_workbook(book.content)
        print(f"[cape] CAPE US = {got} (shillerdata.com)")
        return got
    except Exception as e:
        print(f"[cape] shillerdata.com: {type(e).__name__}")
        return None


# ── Silent source: last known value, with its own date ────────────────────────

# (values kept together, their date, age in days past which they are left empty). The first value decides.
# Daily figures 10 days, weekly 21, monthly 120: a month's figure is dated by its first day and stays the latest
# one until about three months later. Undated figures (P/E read at Yahoo, copper, currencies) are not kept: the site could not
# say how old they are.
CARRY = [
    (("fed_walcl_t", "fed_walcl_wk_pct"), "fed_walcl_date", 21),
    (("ecb_assets_t", "ecb_assets_wk_pct"), "ecb_assets_date", 21),
    (("tga_b",), "tga_date", 21),
    (("rrp_b",), "rrp_date", 10),
    (("us_m2_yoy",), "us_m2_date", 120),
    (("eu_m3_yoy",), "eu_m3_date", 120),
    (("japan_m2_yoy",), "japan_m2_date", 120),
    (("china_m2_yoy",), "china_m2_date", 120),
    (("cape_us",), "cape_date", 120),
    (("pe_em",), "pe_em_date", 120),
    (("hy_oas_us",), "hy_oas_us_date", 10),
    (("hy_oas_eu",), "hy_oas_eu_date", 10),
    (("hy_oas_em",), "hy_oas_em_date", 10),
    (("us_tips_10y",), "us_tips_date", 10),
    (("us_breakeven_10y",), "us_breakeven_date", 10),
    (("bund_10y", "bund_2y", "bund_spread", "bund_signal"), "bund_date", 10),
    (("jgb_10y", "jgb_2y", "jgb_spread", "jgb_signal"), "jgb_10y_date", 10),
    (("cgb_10y", "cgb_2y", "cgb_spread", "cgb_signal"), "cgb_date", 10),
    (("uk_10y",), "uk_10y_date", 120),
]


def _age_days(date: str | None, today: dt.date) -> int | None:
    """Age of '2026-12-18', '2026-10' or '202610' (a month counts from its first day). None if unreadable."""
    digits = str(date or "").replace("-", "")
    try:
        return (today - dt.datetime.strptime(digits + "01" if len(digits) == 6 else digits, "%Y%m%d").date()).days
    except ValueError:
        return None


def _carry_last_known(con: sqlite3.Connection, row: dict, today: dt.date) -> None:
    """A source that did not answer must not empty the site: its last published figure is kept, never re-dated."""
    for values, date_col, max_days in CARRY:
        if row.get(values[0]) is not None:
            continue
        cols = (*values, date_col)
        try:
            old = con.execute(f"SELECT {', '.join(cols)} FROM macro_liquidity WHERE {values[0]} IS NOT NULL "
                              "ORDER BY date DESC LIMIT 1").fetchone()
        except sqlite3.Error as e:
            print(f"[carry] {values[0]}: {e}")
            continue
        age = _age_days(old[-1], today) if old else None
        if age is None or age > max_days:
            print(f"[carry] {values[0]}: source silent, no recent value to keep → N/D")
            continue
        row.update(zip(cols, old))
        print(f"[carry] {values[0]}: source silent → last known {old[0]} (as of {old[-1]})")


def _read_hours(con: sqlite3.Connection, kept: set) -> dict:
    """{column: hour of its last real reading} for the figures kept: the hour the row they come from gives, or that row's own."""
    out = {}
    for c in sorted(kept):
        ts, before = con.execute(f"SELECT ts, kept_read_at FROM macro_liquidity WHERE {c} IS NOT NULL ORDER BY date DESC LIMIT 1").fetchone()
        out[c] = json.loads(before or "{}").get(c) or ts
    return out


# ── Main ──────────────────────────────────────────────────────────────────────

def run():
    today = dt.date.today().isoformat()
    now   = dt.datetime.now(dt.timezone.utc).isoformat()
    row   = {}

    # ── 1. FRED ───────────────────────────────────────────────────────────────
    print("[macro_liq] Fetching FRED...")

    walcl_obs = _fred_obs("WALCL", n=5)
    if walcl_obs:
        row["fed_walcl_t"]      = round(walcl_obs[0]["value"] / 1_000_000, 3)  # millions → trillions
        row["fed_walcl_wk_pct"] = _wkchg(walcl_obs)
        row["fed_walcl_date"]   = walcl_obs[0]["date"]

    rrp_obs = _fred_obs("RRPONTSYD", n=2)
    if rrp_obs:
        row["rrp_b"]    = round(rrp_obs[0]["value"], 1)
        row["rrp_date"] = rrp_obs[0]["date"]

    tga_obs = _fred_obs("WTREGEN", n=5)
    if tga_obs:
        row["tga_b"]    = round(tga_obs[0]["value"] / 1_000, 1)  # millions → billions
        row["tga_date"] = tga_obs[0]["date"]

    m2_obs = _fred_obs("M2SL", n=14)
    if len(m2_obs) >= 13:
        row["us_m2_yoy"]  = _yoy(m2_obs)
        row["us_m2_date"] = m2_obs[0]["date"]

    # China M2: FRED MYAGM2CNM189N stopped in August 2019; the PBoC has no API but writes the figure in its monthly report.
    cn_m2 = _china_m2()
    if cn_m2 and _recent(cn_m2[1]):
        row["china_m2_yoy"], row["china_m2_date"] = cn_m2

    # Japan M2 — Bank of Japan API (FRED MYAGM2JPM189N arrêtée en 2017-02)
    jp_m2_obs = _boj_obs(BOJ_M2_DB, BOJ_M2_CODE, n=14)
    if len(jp_m2_obs) >= 13:
        row["japan_m2_yoy"]  = _yoy(jp_m2_obs)
        row["japan_m2_date"] = jp_m2_obs[0]["date"]
        print(f"[boj] Japan M2 YoY = {row['japan_m2_yoy']}% (as of {row['japan_m2_date']})")

    # HY OAS: FRED returns decimal (3.12 = 312 bps) — multiply by 100
    hy_us_obs = _fred_obs("BAMLH0A0HYM2", n=2)
    if hy_us_obs:
        row["hy_oas_us"]      = round(hy_us_obs[0]["value"] * 100, 0)
        row["hy_oas_us_date"] = hy_us_obs[0]["date"]

    # EU HY OAS — ICE BofA Euro High Yield Index OAS (BAMLHE00EHYIOAS)
    # Note: old series BAMLHE00EHY2EY was discontinued — replaced by BAMLHE00EHYIOAS
    hy_eu_obs = _fred_obs("BAMLHE00EHYIOAS", n=2)
    if hy_eu_obs:
        row["hy_oas_eu"]      = round(hy_eu_obs[0]["value"] * 100, 0)
        row["hy_oas_eu_date"] = hy_eu_obs[0]["date"]
        print(f"[fred] EU HY OAS = {row['hy_oas_eu']}bp (BAMLHE00EHYIOAS)")

    # EM HY OAS — ICE BofA EM Corporate Plus HY Index OAS (BAMLEMHBHYCRPIOAS)
    hy_em_obs = _fred_obs("BAMLEMHBHYCRPIOAS", n=2)
    if hy_em_obs:
        row["hy_oas_em"]      = round(hy_em_obs[0]["value"] * 100, 0)
        row["hy_oas_em_date"] = hy_em_obs[0]["date"]
        print(f"[fred] EM HY OAS = {row['hy_oas_em']}bp (BAMLEMHBHYCRPIOAS)")

    # JGB 10Y — FRED monthly (IRLTLT01JPM156N), ~1-month lag
    # Note: MoF Japan daily CSV is primary source (see below); FRED is the fallback
    jgb_obs = _fred_obs("IRLTLT01JPM156N", n=2)
    if jgb_obs:
        row["jgb_10y"]      = round(jgb_obs[0]["value"], 3)
        row["jgb_10y_date"] = jgb_obs[0]["date"]

    # UK Gilt 10Y — FRED monthly (IRLTLT01GBM156N), ~1-month lag
    uk_obs = _fred_obs("IRLTLT01GBM156N", n=2)
    if uk_obs:
        row["uk_10y"]      = round(uk_obs[0]["value"], 3)
        row["uk_10y_date"] = uk_obs[0]["date"]

    # TIPS 10Y real yield + 10Y inflation breakeven (daily, lag ~1 day)
    tips_obs = _fred_obs("DFII10", n=2)
    if tips_obs:
        row["us_tips_10y"]       = round(tips_obs[0]["value"], 3)
        row["us_tips_date"]      = tips_obs[0]["date"]
        print(f"[fred] TIPS 10Y real = {row['us_tips_10y']}% (as of {row['us_tips_date']})")

    bkeven_obs = _fred_obs("T10YIE", n=2)
    if bkeven_obs:
        row["us_breakeven_10y"]  = round(bkeven_obs[0]["value"], 3)
        row["us_breakeven_date"] = bkeven_obs[0]["date"]
        print(f"[fred] 10Y Breakeven = {row['us_breakeven_10y']}% (as of {row['us_breakeven_date']})")

    # ── 2. Bund yields — Bundesbank primary (official daily series, no key) ──
    print("[macro_liq] Fetching Bund yields (Bundesbank)...")

    bund10_bbk = _bundesbank_yield("R10XX", n=3)
    if bund10_bbk:
        row["bund_10y"]  = round(bund10_bbk[0]["value"], 3)
        row["bund_date"] = bund10_bbk[0]["date"]
        print(f"[bundesbank] Bund 10Y = {row['bund_10y']}% (as of {row['bund_date']})")

    bund2_bbk = _bundesbank_yield("R02XX", n=3)
    if bund2_bbk:
        row["bund_2y"] = round(bund2_bbk[0]["value"], 3)
        print(f"[bundesbank] Bund 2Y  = {row['bund_2y']}%")

    # ── 3. ECB SDW — balance sheet + EU M3 (fails on restricted networks) ────
    print("[macro_liq] Fetching ECB SDW...")

    ecb_assets_obs = _ecb_obs("ILM", ECB_TOTAL_ASSETS_KEY, n=5)
    if ecb_assets_obs:
        # ECB ILM returns values in millions EUR — divide by 1,000,000 for trillions
        row["ecb_assets_t"]      = round(ecb_assets_obs[0]["value"] / 1_000_000, 3)
        row["ecb_assets_wk_pct"] = _wkchg(ecb_assets_obs)
        row["ecb_assets_date"]   = _iso_week_to_date(ecb_assets_obs[0]["date"])
        print(f"[ecb] Eurosystem assets = {row['ecb_assets_t']}T EUR (as of {row['ecb_assets_date']})")
    # FRED fallback — ECBASSETSW (hebdo, MILLIONS EUR). Avant : ECBASSETS, mensuelle,
    # arrêtée en 2020, et divisée par 1 000 comme si c'était des milliards (×1000 d'erreur).
    if row.get("ecb_assets_t") is None:
        ecb_fred = _fred_obs("ECBASSETSW", n=5)
        if ecb_fred:
            row["ecb_assets_t"]      = round(ecb_fred[0]["value"] / 1_000_000, 3)  # millions → trillions
            row["ecb_assets_wk_pct"] = _wkchg(ecb_fred)
            row["ecb_assets_date"]   = ecb_fred[0]["date"]
            print(f"[fred] ECB assets fallback = {row['ecb_assets_t']}T (as of {row['ecb_assets_date']})")

    # ECB euro-area AAA curve if the Bundesbank failed (not the Bund itself: logged)
    if row.get("bund_10y") is None:
        bund10_ecb = _ecb_obs("YC", "B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y", n=5)
        if bund10_ecb:
            row["bund_10y"]  = round(bund10_ecb[0]["value"], 3)
            row["bund_date"] = bund10_ecb[0]["date"]
            print(f"[ecb] Bundesbank unavailable → euro-area AAA 10Y {row['bund_10y']}% used for the Bund")
    if row.get("bund_2y") is None:
        bund2_ecb = _ecb_obs("YC", "B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y", n=5)
        if bund2_ecb:
            row["bund_2y"] = round(bund2_ecb[0]["value"], 3)

    eu_m3_obs = _ecb_obs("BSI", "M.U2.Y.V.M30.X.I.U2.2300.Z01.E", n=14)
    if len(eu_m3_obs) >= 13:
        row["eu_m3_yoy"]  = _yoy(eu_m3_obs)
        row["eu_m3_date"] = eu_m3_obs[0]["date"]

    # FRED last-resort fallback for Bund 10Y if both the Bundesbank and the ECB fail (monthly)
    if row.get("bund_10y") is None:
        bund10_fred = _fred_obs("IRLTLT01DEM156N", n=2)
        if bund10_fred:
            row["bund_10y"]  = round(bund10_fred[0]["value"], 3)
            row["bund_date"] = bund10_fred[0]["date"]
            print(f"[fred] Bund 10Y fallback: {row['bund_10y']}% (as of {row['bund_date']})")

    if row.get("bund_10y") is not None and row.get("bund_2y") is not None:
        spread = round(row["bund_10y"] - row["bund_2y"], 3)
        row["bund_spread"] = spread
        row["bund_signal"] = _yc_signal(spread)

    # ── 3b. JGB daily — MoF Japan (free CSV, daily, no key) ─────────────────
    print("[macro_liq] Fetching JGB yields (MoF Japan daily CSV)...")

    jgb_data = _mof_jgb_yields(maturities=(2, 10))
    if jgb_data.get(10):
        row["jgb_10y"]      = round(jgb_data[10]["value"], 3)   # override FRED monthly
        row["jgb_10y_date"] = jgb_data[10]["date"]
        print(f"[mof] JGB 10Y = {row['jgb_10y']}% (as of {row['jgb_10y_date']})")
    if jgb_data.get(2):
        row["jgb_2y"] = round(jgb_data[2]["value"], 3)
        print(f"[mof] JGB 2Y  = {row['jgb_2y']}%")
    if row.get("jgb_10y") is not None and row.get("jgb_2y") is not None:
        jgb_spr          = round(row["jgb_10y"] - row["jgb_2y"], 3)
        row["jgb_spread"] = jgb_spr
        row["jgb_signal"] = _yc_signal(jgb_spr)
        print(f"[mof] JGB spread 10Y-2Y = {jgb_spr:+.3f}% -> {row['jgb_signal']}")

    # ── 3c. ChinaBond CCDC — CGB yields (scraped, no key) ─────────────────────
    # Primary: ChinaBond CCDC (geo-blocked on GitHub Actions — fails silently)
    # Fallback: FRED IRLTLT01CNM156N (OECD China 10Y, monthly, ~1-month lag)
    print("[macro_liq] Fetching CGB yields (ChinaBond CCDC → FRED fallback)...")

    cgb10 = _chinabond_yield(10)
    # 2Y : CCDC ne publie plus cette maturité dans l'historique (3M/6M/1Y/3Y/5Y/7Y/10Y/30Y,
    # constaté 2026-11-20). On ne la remplace PAS par 1Y/3Y : le spread est libellé 10Y−2Y.
    cgb2  = _chinabond_yield(2)
    if not cgb2:
        print("[chinabond] 2Y non publié par CCDC → spread 10Y−2Y = N/D")
    if cgb10:
        row["cgb_10y"]  = round(cgb10["value"], 3)
        row["cgb_date"] = cgb10["date"]
        print(f"[chinabond] CGB 10Y = {row['cgb_10y']}% (as of {row['cgb_date']})")
    if cgb2:
        row["cgb_2y"] = round(cgb2["value"], 3)
        print(f"[chinabond] CGB 2Y  = {row['cgb_2y']}%")

    if row.get("cgb_10y") is not None and row.get("cgb_2y") is not None:
        cgb_spr           = round(row["cgb_10y"] - row["cgb_2y"], 3)
        row["cgb_spread"] = cgb_spr
        row["cgb_signal"] = _yc_signal(cgb_spr)
        print(f"[cgb] spread 10Y-2Y = {cgb_spr:+.3f}% -> {row['cgb_signal']}")

    # Emerging markets P/E: Vanguard's own ratio for VWO, with its month-end
    em = _em_pe()
    if em and _recent(em[1]):
        row["pe_em"], row["pe_em_date"] = em

    # ── 3d. Sources that did not answer: last known value, before anything is derived from it ──
    con = sqlite3.connect(DB_PATH, timeout=30)
    answered = {k for k, v in row.items() if v is not None}
    _carry_last_known(con, row, dt.date.today())
    kept = {k for k, v in row.items() if v is not None} - answered
    con.close()

    # ── 4. Global CB Trend ────────────────────────────────────────────────────
    cb_signals = []
    if row.get("fed_walcl_wk_pct") is not None:
        cb_signals.append(1 if row["fed_walcl_wk_pct"] > 0 else -1)
    if row.get("ecb_assets_wk_pct") is not None:
        cb_signals.append(1 if row["ecb_assets_wk_pct"] > 0 else -1)
    if cb_signals:
        s = sum(cb_signals)
        row["global_cb_trend"] = "EXPANSION" if s > 0 else ("CONTRACTION" if s < 0 else "MIXED")

    # ── 5. yfinance ───────────────────────────────────────────────────────────
    print("[macro_liq] Fetching yfinance (P/E proxies + Gold/Stocks + CNH + Copper + JPY)...")
    row.update(_pe_proxies())
    row["gold_stocks"] = _gold_stocks_ratio()
    row["cnh_usd"]     = _cnh_usd()

    # Copper (HG=F) + Cu/Au ratio (cycle health signal)
    copper_price, _gold_oz, cu_au_ratio = _copper_gold()
    if copper_price:
        row["copper_price"]      = copper_price
        row["copper_gold_ratio"] = cu_au_ratio
        print(f"[yf] Copper = ${copper_price:.4f}/lb  Cu/Au = {cu_au_ratio}")

    # USD/JPY — yen carry trade risk indicator
    jpy = _fast_price("JPY=X")
    if jpy:
        row["jpy_usd"] = round(jpy, 2)
        print(f"[yf] USD/JPY = {row['jpy_usd']}")

    # ── 6. CAPE ───────────────────────────────────────────────────────────────
    print("[macro_liq] Fetching CAPE (shillerdata.com)...")
    cape = _cape_shiller()
    if cape:
        row["cape_us"], row["cape_date"] = cape
        kept -= {"cape_us", "cape_date"}          # read again just now: no longer a figure kept from before

    # ── 7. Write to DB ────────────────────────────────────────────────────────
    con = sqlite3.connect(DB_PATH, timeout=30)

    # ts is the hour the figures were read at their sources (read_at on the site): when none answered, the hour of the last answer stays
    if not any(v is not None for k, v in row.items() if k not in kept and k != "global_cb_trend"):       # the trend is derived, maybe from kept figures
        now = con.execute("SELECT MAX(ts) FROM macro_liquidity").fetchone()[0]
        print(f"[macro_liq] No source answered: the figures kept stay read at {now}")

    # a figure kept from a silent source keeps the hour it was really read, run after run
    row["kept_read_at"] = json.dumps(_read_hours(con, kept)) if kept else None

    # Build INSERT with only the columns we have data for
    fixed_cols  = ["date", "ts"]
    fixed_vals  = [today, now]
    data_cols   = list(row.keys())
    data_vals   = [row[c] for c in data_cols]

    all_cols    = fixed_cols + data_cols
    all_vals    = fixed_vals + data_vals
    placeholders = ", ".join(["?"] * len(all_cols))
    col_sql     = ", ".join(all_cols)

    con.execute(
        f"INSERT OR REPLACE INTO macro_liquidity ({col_sql}) VALUES ({placeholders})",
        all_vals,
    )
    con.commit()
    con.close()

    filled = sum(1 for v in row.values() if v is not None)
    print(f"[macro_liq] Done — {filled}/{len(row)} fields populated for {today}")
    _print_summary(row)


def _print_summary(row: dict):
    print("\n--- Liquidity ---")
    print(f"  Fed: {row.get('fed_walcl_t','N/A')}T USD  WoW: {row.get('fed_walcl_wk_pct','N/A')}%  (as of {row.get('fed_walcl_date','?')})")
    print(f"  ECB: {row.get('ecb_assets_t','N/A')}T EUR  WoW: {row.get('ecb_assets_wk_pct','N/A')}%  (as of {row.get('ecb_assets_date','?')})")
    print(f"  RRP: {row.get('rrp_b','N/A')}B   TGA: {row.get('tga_b','N/A')}B")
    print(f"  US M2 YoY: {row.get('us_m2_yoy','N/A')}%  |  China M2 YoY: {row.get('china_m2_yoy','N/A')}%")
    print(f"  CB Trend: {row.get('global_cb_trend','N/A')}")
    print("\n--- Real Rates & Inflation ---")
    print(f"  TIPS 10Y real: {row.get('us_tips_10y','N/A')}%  (as of {row.get('us_tips_date','?')})")
    print(f"  10Y Breakeven: {row.get('us_breakeven_10y','N/A')}%  (as of {row.get('us_breakeven_date','?')})")
    print("\n--- Yield Curves ---")
    print(f"  Bund:  10Y {row.get('bund_10y','N/A')}%  2Y {row.get('bund_2y','N/A')}%  Spread {row.get('bund_spread','N/A')}%  -> {row.get('bund_signal','N/A')}")
    print(f"  JGB:   10Y {row.get('jgb_10y','N/A')}%  2Y {row.get('jgb_2y','N/A')}%  Spread {row.get('jgb_spread','N/A')}%  -> {row.get('jgb_signal','N/A')}")
    print(f"  CGB:   10Y {row.get('cgb_10y','N/A')}%  2Y {row.get('cgb_2y','N/A')}%  Spread {row.get('cgb_spread','N/A')}%  -> {row.get('cgb_signal','N/A')}")
    print(f"  UK 10Y: {row.get('uk_10y','N/A')}%  (as of {row.get('uk_10y_date','?')})")
    print("\n--- Real Economy ---")
    print(f"  Copper: ${row.get('copper_price','N/A')}/lb  Cu/Au ratio: {row.get('copper_gold_ratio','N/A')}")
    print(f"  USD/JPY: {row.get('jpy_usd','N/A')}")
    print("\n--- Valuation & Credit ---")
    print(f"  CAPE US: {row.get('cape_us','N/A')}  P/E EU: {row.get('pe_eu','N/A')}  P/E JP: {row.get('pe_jp','N/A')}  P/E EM: {row.get('pe_em','N/A')}")
    print(f"  HY OAS US: {row.get('hy_oas_us','N/A')}bp  HY OAS EU: {row.get('hy_oas_eu','N/A')}bp  HY OAS EM: {row.get('hy_oas_em','N/A')}bp")
    print(f"  Gold/Stocks: {row.get('gold_stocks','N/A')}  USD/CNH: {row.get('cnh_usd','N/A')}")


if __name__ == "__main__":
    run()
