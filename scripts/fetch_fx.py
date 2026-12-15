"""
fetch_fx.py — Récupère les taux de change USD/XXX pour toutes les paires de FX_SOURCES.
Source principale : api.frankfurter.app (BCE, gratuit, zéro API key, zéro rate limit).
Fallback         : yfinance (USDXXX=X).
Stocke dans :
  - fx_rates  : historique 7 jours (2 fetches/jour), pour SAINHE_FX côté client
  - fx_daily  : 1 taux par paire par jour, conservé 2 ans, pour ajuster les returns

Paires couvertes : USD/EUR, USD/HKD (affichage) + USD/JPY, USD/CHF, USD/GBP,
                   USD/CNY, USD/ILS, USD/SAR (conversion prix portefeuille).

Lancement :
    python scripts/fetch_fx.py                    # fetch + insert du jour
    python scripts/fetch_fx.py --backfill         # remplit fx_daily sur 2 ans (Frankfurter)
    python scripts/fetch_fx.py --backfill --years 1   # backfill sur 1 an
"""

import argparse
import sqlite3
import sys
import time
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests
import yfinance as yf
from curl_cffi import requests as cffi

# Session navigateur (même approche que fetch_prices.py) : sans elle, Yahoo renvoie
# souvent "Too Many Requests" (YFRateLimitError) — constaté 2026-11-20.
_YF_SESSION = cffi.Session(impersonate="chrome")

# Devises à parité fixe officielle : on stocke la parité, pas la cotation Yahoo.
# USDSAR=X sur Yahoo oscille entre 3,61 et 3,79 (137 jours à > 0,02 du peg sur 2 ans,
# constaté 2026-11-20) → fausse volatilité FX injectée dans les returns USD de 2222.SR.
# SAR : parité SAMA 3,75 depuis 1986 (valeur réglementaire, pas une interpolation).
FX_PEGS = {"USD_SAR": 3.75}

import db
from config import FX_SOURCES

# ============================================================
#  CONFIG
# ============================================================

# Currencies to fetch — derived from FX_SOURCES keys ("USD_EUR" → "EUR")
_FX_TARGETS      = [k.split("_")[1] for k in FX_SOURCES]
# api.frankfurter.app answers 301 → api.frankfurter.dev/v1 (Dec 2026): call the new address directly
FRANKFURTER_BASE = "https://api.frankfurter.dev/v1"
FRANKFURTER_URL  = f"{FRANKFURTER_BASE}/latest?from=USD&to={','.join(_FX_TARGETS)}"
TIMEOUT          = 30      # 10 s timed out on 15 Dec 2026 00:00 UTC: all 11 rates fell back to Yahoo
SOURCES: dict[str, str] = {}   # pair → source actually used this run (stored in fx_rates.source, published per fact)
MAX_RETRIES      = 3
SLEEP_RETRY      = 10.0

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [fetch_fx] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


# ============================================================
#  SOURCE 1 — Frankfurter (BCE)
# ============================================================

def _fetch_frankfurter() -> dict[str, float]:
    """
    Appelle api.frankfurter.app → {"base":"USD","rates":{"EUR":0.867,"HKD":7.83,...}}
    Retourne {"USD_EUR": 0.867, "USD_HKD": 7.83, ...} pour toutes les paires disponibles.
    Note : Frankfurter (BCE) ne couvre pas toutes les devises (ex: SAR, ILS) — yfinance
           prend le relais pour les paires manquantes.
    """
    try:
        r = requests.get(FRANKFURTER_URL, timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json()
        rates = data.get("rates", {})
        result = {}
        for pair in FX_SOURCES:
            target = pair.split("_")[1]   # "USD_EUR" → "EUR"
            if target in rates:
                result[pair] = float(rates[target])
                SOURCES[pair] = f"ECB reference rate of {data.get('date', '?')} (Frankfurter)"
                log.info("  %s = %.6f  [frankfurter]", pair, result[pair])
        return result
    except Exception as e:
        log.warning("Frankfurter échec : %s", e)
        return {}


# ============================================================
#  SOURCE 2 — yfinance (fallback)
# ============================================================

def _fetch_yfinance() -> dict[str, float]:
    """
    Fallback : lit les taux FX depuis yfinance (USDXXX=X).
    Retourne {"USD_XXX": rate, ...} ou {} sur échec.
    Note : avec group_by='ticker', l'accès est raw[yf_ticker]['Close'],
           indépendamment du nombre de tickers.
    """
    tickers = list(FX_SOURCES.values())

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            raw = yf.download(
                tickers=" ".join(tickers),
                period="2d",
                interval="1d",
                auto_adjust=True,
                progress=False,
                group_by="ticker",
                session=_YF_SESSION,
            )
            if raw.empty:
                time.sleep(SLEEP_RETRY)
                continue

            result = {}
            for pair, yf_ticker in FX_SOURCES.items():
                try:
                    series = raw[yf_ticker]["Close"]
                    s = series.dropna()
                    rate = s.iloc[-1]
                    result[pair] = float(rate)
                    SOURCES.setdefault("_yf_" + pair, f"Yahoo Finance {yf_ticker} close of {s.index[-1]:%Y-%m-%d}")
                except Exception as e:
                    log.warning("Impossible d'extraire %s : %s", pair, e)

            if result:
                return result

        except Exception as exc:
            msg = str(exc).lower()
            wait = SLEEP_RETRY if ("429" in msg or "rate" in msg) else 3.0
            log.warning("yfinance tentative %d/%d : %s", attempt, MAX_RETRIES, exc)
            if attempt < MAX_RETRIES:
                time.sleep(wait)

    return {}


# ============================================================
#  FETCH (primaire + fallback)
# ============================================================

def fetch_rates() -> dict[str, float]:
    log.info("Tentative Frankfurter (BCE)… (%d paires demandées)", len(FX_SOURCES))
    rates = _fetch_frankfurter()

    if len(rates) == len(FX_SOURCES):
        return rates

    missing = [p for p in FX_SOURCES if p not in rates]
    log.warning("Frankfurter incomplet (%d/%d) — fallback yfinance pour : %s",
                len(rates), len(FX_SOURCES), ", ".join(missing))
    yf_rates = _fetch_yfinance()
    # Merge : yfinance complète les paires manquantes
    for pair, rate in yf_rates.items():
        if pair not in rates:
            rates[pair] = rate
            SOURCES[pair] = SOURCES.get("_yf_" + pair, "Yahoo Finance close")
            log.info("  %s = %.6f  [yfinance]", pair, rate)

    return rates


# ============================================================
#  INSERT — fx_rates (7 jours) + fx_daily (2 ans)
# ============================================================

def insert_rates(con: sqlite3.Connection, rates: dict[str, float], ts: str):
    """Insère dans fx_rates (horodaté) et fx_daily (1 par jour)."""
    today = ts[:10]   # "YYYY-MM-DD"
    try:   # the source actually used, per pair (column added 15 Dec 2026; idempotent)
        con.execute("ALTER TABLE fx_rates ADD COLUMN source TEXT")
    except sqlite3.OperationalError:
        pass

    for pair, rate in rates.items():
        # fx_rates — historique court (SAINHE_FX côté client)
        con.execute(
            "INSERT OR IGNORE INTO fx_rates (pair, ts, rate, source) VALUES (?, ?, ?, ?)",
            (pair, ts, rate, SOURCES.get(pair)),
        )
        # fx_daily — historique long (ajustement returns calc.py).
        # OR REPLACE so the noon refetch can correct a stale morning value
        # (Frankfurter sometimes returns yesterday's value on a holiday).
        con.execute(
            "INSERT OR REPLACE INTO fx_daily (pair, date, rate) VALUES (?, ?, ?)",
            (pair, today, rate),
        )

    # Purge fx_rates : garde 7 jours glissants seulement
    con.execute("DELETE FROM fx_rates WHERE ts < datetime('now', '-7 days')")
    con.commit()


# ============================================================
#  BACKFILL — historique Frankfurter (2 ans)
# ============================================================

def backfill_fx_daily(con: sqlite3.Connection, years: int = 2):
    """
    Remplit fx_daily avec les taux historiques Frankfurter sur `years` ans.
    Utilise l'API range : api.frankfurter.app/START..END?from=USD&to=XXX,YYY
    Cibles : toutes les devises de FX_SOURCES supportées par Frankfurter (pas SAR).
    INSERT OR IGNORE — safe à relancer, ne réécrit pas l'existant.
    """
    end   = datetime.now(timezone.utc).date()
    start = end - timedelta(days=years * 365)

    # Frankfurter ne supporte pas toutes les devises — exclure SAR
    # On teste sur les targets de FX_SOURCES
    targets = [k.split("_")[1] for k in FX_SOURCES]
    url = (
        f"{FRANKFURTER_BASE}/{start}..{end}"
        f"?from=USD&to={','.join(targets)}"
    )
    log.info("Backfill fx_daily %s → %s (%d cibles)…", start, end, len(targets))

    try:
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        log.error("Backfill Frankfurter échec : %s", e)
        return

    daily_rates = data.get("rates", {})   # {"2024-05-08": {"EUR": 0.915, "JPY": 154.2, ...}, ...}
    inserted = 0

    for date_str, rate_map in daily_rates.items():
        for pair in FX_SOURCES:
            target = pair.split("_")[1]
            if target in rate_map:
                con.execute(
                    "INSERT OR IGNORE INTO fx_daily (pair, date, rate) VALUES (?, ?, ?)",
                    (pair, date_str, float(rate_map[target])),
                )
                inserted += 1

    # Parités fixes : une ligne par jour ouvré Frankfurter, REPLACE pour écraser les
    # anciens snapshots Yahoo bruités. Sans ça, USD_SAR n'avait que les snapshots
    # quotidiens → 2222.SR sans return 1Y.
    for pair, peg in FX_PEGS.items():
        for date_str in daily_rates:
            con.execute(
                "INSERT OR REPLACE INTO fx_daily (pair, date, rate) VALUES (?, ?, ?)",
                (pair, date_str, peg),
            )
        con.execute("UPDATE fx_daily SET rate = ? WHERE pair = ?", (peg, pair))
        inserted += len(daily_rates)
        log.info("Parité fixe %s = %s sur %d jours", pair, peg, len(daily_rates))

    # Autres devises que Frankfurter ne couvre pas → historique yfinance.
    returned = {t for rm in daily_rates.values() for t in rm}
    for pair, yf_ticker in FX_SOURCES.items():
        if pair.split("_")[1] in returned or pair in FX_PEGS:
            continue
        try:
            hist = yf.Ticker(yf_ticker, session=_YF_SESSION).history(
                period=f"{years}y", interval="1d")["Close"].dropna()
        except Exception as e:
            log.warning("Backfill yfinance %s (%s) échec : %s", pair, yf_ticker, e)
            continue
        for ts_idx, rate in hist.items():
            con.execute(
                "INSERT OR IGNORE INTO fx_daily (pair, date, rate) VALUES (?, ?, ?)",
                (pair, ts_idx.strftime("%Y-%m-%d"), float(rate)),
            )
        inserted += len(hist)
        log.info("Backfill yfinance %s : %d jours", pair, len(hist))

    con.commit()
    log.info("Backfill terminé — %d lignes insérées dans fx_daily.", inserted)


FX_MIN_DAILY_ROWS = 400   # ≈ 1,5 an de jours ouvrés : en dessous, return 1Y en USD impossible


def _pairs_needing_backfill(con: sqlite3.Connection) -> list[str]:
    counts = dict(con.execute("SELECT pair, COUNT(*) FROM fx_daily GROUP BY pair").fetchall())
    return [p for p in FX_SOURCES if counts.get(p, 0) < FX_MIN_DAILY_ROWS]


# ============================================================
#  MAIN
# ============================================================

def main(backfill: bool = False, backfill_years: int = 2):
    con = db.connect()

    if backfill:
        backfill_fx_daily(con, years=backfill_years)
        con.close()
        return

    # Auto-backfill : une paire ajoutée (ou jamais backfillée) récupère son historique
    # sans intervention manuelle. INSERT OR IGNORE → sans effet sur les paires complètes.
    short = _pairs_needing_backfill(con)
    if short:
        log.info("Historique FX court (< %d jours) : %s → backfill", FX_MIN_DAILY_ROWS, ", ".join(short))
        backfill_fx_daily(con, years=backfill_years)

    rates = fetch_rates()
    if rates:
        rates.update(FX_PEGS)   # parité officielle prioritaire sur la cotation du jour
        for pair, peg in FX_PEGS.items():
            SOURCES[pair] = f"official peg: {peg:g} {pair.split('_')[1]} per US dollar"

    if not rates:
        log.error("Aucun taux récupéré.")
        con.close()
        sys.exit(1)

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    insert_rates(con, rates, ts)
    con.close()

    log.info("Terminé — %d/%d paires insérées (ts=%s)", len(rates), len(FX_SOURCES), ts)

    missing = [p for p in FX_SOURCES if p not in rates]
    if missing:
        log.warning("Paires manquantes (affichage badge natif): %s", ", ".join(missing))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch FX rates (Frankfurter / yfinance)")
    parser.add_argument("--backfill", action="store_true",
                        help="Remplit fx_daily avec 2 ans d'historique Frankfurter")
    parser.add_argument("--years", type=int, default=2,
                        help="Nombre d'années à backfiller (défaut: 2)")
    args = parser.parse_args()
    main(backfill=args.backfill, backfill_years=args.years)
