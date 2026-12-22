"""
calc.py — Calcule tous les indicateurs techniques depuis prices.
Écrit dans : metrics (historique), snapshot (dernière valeur par ticker), rperf.
Toutes les formules sont en pandas pur (pas de pandas-ta).

Lancement :
    python scripts/calc.py
"""

import json
import sqlite3
import sys
import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import RVOL_MAX_PLAUSIBLE
from config import (
    DB_PATH,
    SECTOR_TICKERS,
    BENCHMARK_MONDE,
    MOMENTUM_WINDOWS, MOMENTUM_MONTHS, MOMENTUM_MAX_GAP_DAYS,
    SCORE_WEIGHTS,
    DMA_SHORT,
    DMA_LONG,
    MFI_PERIOD,
    OBV_DIR_WINDOW,
    RVOL_WINDOW,
    SPARKLINE_DAYS,
    SENTIMENT_THRESHOLDS,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [calc] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)


# ============================================================
#  HELPERS
# ============================================================

def _f(x) -> float | None:
    """Convertit en float Python, None si NaN/Inf."""
    if x is None:
        return None
    try:
        v = float(x)
        return v if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


# ============================================================
#  LOAD PRICES FROM DB
# ============================================================

def load_fx_series(con: sqlite3.Connection, devise: str) -> pd.Series | None:
    """
    Charge les taux de change USD/devise depuis fx_daily sous forme de Series
    indexée par date (datetime). Retourne None si devise='USD' ou données absentes.
    Utilisé pour convertir les prix natifs en USD avant calcul des returns.
    """
    if not devise or devise == "USD":
        return None
    # Cotations en pence (GBp / GBX) : 1 USD = rate(USD_GBP) × 100 pence.
    pence = devise in ("GBp", "GBX")
    pair = "USD_GBP" if pence else f"USD_{devise}"
    rows = con.execute(
        "SELECT date, rate FROM fx_daily WHERE pair = ? ORDER BY date ASC",
        (pair,),
    ).fetchall()
    if not rows:
        return None
    s = pd.Series({r[0]: float(r[1]) * (100.0 if pence else 1.0) for r in rows})
    s.index = pd.to_datetime(s.index)
    return s


def usd_adjust(close: pd.Series, fx: pd.Series | None, devise: str = "USD") -> pd.Series:
    """
    Convertit une série de prix natifs en USD.
    fx = Series de taux USD_DEVISE (1 USD = fx[date] unités de devise).
    donc prix_USD = prix_natif / fx[date].
    Utilise ffill pour les jours sans cotation FX (week-ends, fériés).

    devise == "USD" → close inchangé.
    Devise étrangère sans taux FX (None ou tout NaN) → série NaN, donc returns/score
    en N/D. Avant : on renvoyait les prix en devise native comme s'ils étaient en USD,
    ce qui faussait en silence le classement inter-régions (règle : N/D, jamais
    d'interpolation). Les dates antérieures au premier taux FX restent NaN aussi.
    """
    if not devise or devise == "USD":
        return close
    if fx is None:
        log.warning("Pas de taux FX USD_%s → returns en N/D", devise)
        return close * np.nan
    fx_aligned = fx.reindex(close.index, method="ffill")
    if fx_aligned.isna().all():
        log.warning("Taux FX USD_%s sans recouvrement avec les prix → returns en N/D", devise)
        return close * np.nan
    return close / fx_aligned


def load_prices(con: sqlite3.Connection, ticker: str) -> pd.DataFrame:
    """
    Lit l'historique OHLCV pour un ticker depuis la table prices.
    Retourne un DataFrame indexé par date (plus ancien → plus récent).
    """
    df = pd.read_sql_query(
        """
        SELECT date,
               open,
               high,
               low,
               COALESCE(adj_close, close) AS close,   -- adjusted si dispo, sinon raw
               volume
        FROM prices
        WHERE ticker = ?
        ORDER BY date ASC
        """,
        con,
        params=(ticker,),
        parse_dates=["date"],
    )
    df = df.set_index("date")
    # Forcer les types numériques
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def load_all_tickers(con: sqlite3.Connection) -> list[str]:
    rows = con.execute(
        "SELECT ticker FROM ticker_info WHERE actif = 1"
    ).fetchall()
    return [r[0] for r in rows]


# ============================================================
#  INDICATEURS TECHNIQUES
# ============================================================

def calc_dma(df: pd.DataFrame) -> tuple:
    """Retourne (dma_50, dma_200, above_dma200) pour la dernière date."""
    close = df["close"]
    dma50  = close.rolling(DMA_SHORT).mean().iloc[-1]
    dma200 = close.rolling(DMA_LONG).mean().iloc[-1]
    above  = int(close.iloc[-1] > dma200) if not np.isnan(dma200) else None
    return _f(dma50), _f(dma200), above


def calc_momentum(df: pd.DataFrame) -> dict:
    """Returns for each window (1M, 3M, 6M, 1Y, 2Y), by DATE: last close vs the last close on or before the same
    day N months earlier (14 Dec 2026; counting rows moved the window when a history had gaps or duplicates).
    No close within MOMENTUM_MAX_GAP_DAYS before that day → None (N/D). Non-dated input: row count, as before."""
    close = df["close"].dropna()
    result = {}
    if not isinstance(close.index, pd.DatetimeIndex):
        n = len(close)
        for label, window in MOMENTUM_WINDOWS.items():
            result[label] = _f(close.iloc[-1] / close.iloc[-(window + 1)] - 1) if n > window else None
        return result
    close = close[~close.index.duplicated(keep="last")].sort_index()
    if close.empty:
        return {label: None for label in MOMENTUM_WINDOWS}
    last_day = close.index[-1]
    for label in MOMENTUM_WINDOWS:
        target = last_day - pd.DateOffset(months=MOMENTUM_MONTHS[label])
        prior = close[close.index <= target]
        if prior.empty or (target - prior.index[-1]).days > MOMENTUM_MAX_GAP_DAYS:
            result[label] = None
        else:
            result[label] = _f(close.iloc[-1] / prior.iloc[-1] - 1)
    return result


def calc_score(momentum: dict) -> float | None:
    """Score composite pondéré sur 1M/3M/6M/1Y."""
    total, weight_sum = 0.0, 0.0
    for label, w in SCORE_WEIGHTS.items():
        val = momentum.get(label)
        if val is not None:
            total      += val * w
            weight_sum += w
    return _f(total / weight_sum) if weight_sum > 0 else None


def calc_rvol(df: pd.DataFrame) -> tuple:
    """
    RVOL = volume J / moyenne volume 20j
    RVOL directionnel = signe(close - close[J-1]) × RVOL × 100
    """
    vol   = df["volume"].fillna(0)
    close = df["close"]
    if vol.iloc[-1] == 0 or len(vol) < RVOL_WINDOW + 1:
        return None, None

    avg_vol = vol.iloc[-(RVOL_WINDOW + 1):-1].mean()
    if avg_vol == 0:
        return None, None

    rvol = vol.iloc[-1] / avg_vol
    if rvol > RVOL_MAX_PLAUSIBLE:   # volume d'unité incohérente chez la source : N/D, jamais un faux signal
        log.warning("RVOL %.1f > %.0f : donnée de volume suspecte → N/D", rvol, RVOL_MAX_PLAUSIBLE)
        return None, None
    sign = np.sign(close.iloc[-1] - close.iloc[-2])
    rvol_dir = _f(sign * rvol * 100)
    return _f(rvol), rvol_dir


def calc_obv(df: pd.DataFrame) -> tuple:
    """
    OBV classique + direction sur OBV_DIR_WINDOW jours.
    direction : +1 hausse | -1 baisse | 0 flat
    """
    close = df["close"]
    vol   = df["volume"].fillna(0)

    delta    = close.diff()
    sign_vec = np.where(delta > 0, 1, np.where(delta < 0, -1, 0))
    obv_series = (sign_vec * vol).cumsum()

    obv_now = obv_series.iloc[-1]
    if len(obv_series) > OBV_DIR_WINDOW:
        obv_past = obv_series.iloc[-(OBV_DIR_WINDOW + 1)]
        diff     = obv_now - obv_past
        obv_dir  = 1 if diff > 0 else (-1 if diff < 0 else 0)
    else:
        obv_dir = 0

    return _f(obv_now), obv_dir


def calc_mfi(df: pd.DataFrame, period: int = MFI_PERIOD) -> float | None:
    """
    Money Flow Index (MFI) sur `period` jours.
    MFI = 100 - 100 / (1 + MF_ratio)
    """
    if len(df) < period + 1:
        return None

    high  = df["high"].fillna(df["close"])
    low   = df["low"].fillna(df["close"])
    close = df["close"]
    vol   = df["volume"].fillna(0)

    tp  = (high + low + close) / 3.0
    mf  = tp * vol

    pos = pd.Series(np.where(tp > tp.shift(1), mf, 0.0), index=df.index)
    neg = pd.Series(np.where(tp < tp.shift(1), mf, 0.0), index=df.index)

    pos_sum = pos.rolling(period).sum().iloc[-1]
    neg_sum = neg.rolling(period).sum().iloc[-1]

    if neg_sum == 0:
        return 100.0
    mfi_val = 100.0 - (100.0 / (1.0 + pos_sum / neg_sum))
    return _f(mfi_val)


def calc_sentiment(
    mfi: float | None,
    obv_dir: int | None,
    above_dma200: int | None,
) -> tuple[float | None, str | None]:
    """
    Sentiment Score composite : -1.0 à +1.0
    Composantes :
      - MFI normalisé : (MFI - 50) / 50  → [-1, +1]
      - OBV direction : +1 / 0 / -1
      - above_dma200  : +1 / 0 / -1
    Pondération : MFI 40%, OBV 30%, DMA200 30%
    """
    scores = []
    weights = []

    if mfi is not None:
        scores.append((mfi - 50.0) / 50.0)
        weights.append(0.40)

    if obv_dir is not None:
        scores.append(float(obv_dir))
        weights.append(0.30)

    if above_dma200 is not None:
        # 1 → +1, 0 → -1
        scores.append(1.0 if above_dma200 else -1.0)
        weights.append(0.30)

    if not scores:
        return None, None

    total  = sum(s * w for s, w in zip(scores, weights))
    w_sum  = sum(weights)
    score  = _f(total / w_sum)

    t = SENTIMENT_THRESHOLDS
    if score >= t["euphoric"]:
        label = "Euphoric"
    elif score >= t["accum"]:
        label = "Accumulation"
    elif score >= t["neutral"]:
        label = "Neutral"
    elif score >= t["caution"]:
        label = "Caution"
    elif score >= t["bearish"]:
        label = "Bearish"
    else:
        label = "Extreme Fear"

    return score, label


def calc_sparkline(df: pd.DataFrame, days: int = SPARKLINE_DAYS) -> str:
    """Retourne les N dernières closes sous forme de JSON array."""
    closes = df["close"].iloc[-days:].round(4).tolist()
    return json.dumps(closes)


# ============================================================
#  R-PERF (performance relative régionale vs MONDE)
# ============================================================

def calc_rperf_for_sector(
    con: sqlite3.Connection,
    secteur: str,
    benchmark_ticker: str,
) -> list[tuple]:
    """
    Pour un secteur, calcule R-Perf = ret_Nj(region) - ret_Nj(monde)
    pour chaque région disponible.
    Retourne une liste de tuples (secteur, region, date, rp_1m, rp_3m, rp_6m, rp_1y).
    """
    results = []
    ts_today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # Benchmark MONDE
    df_monde = load_prices(con, benchmark_ticker)
    if len(df_monde) < 22:
        return results
    mom_monde = calc_momentum(df_monde)

    for region, ticker in SECTOR_TICKERS[secteur].items():
        if region == "MONDE" or not ticker or ticker == benchmark_ticker:
            continue

        df = load_prices(con, ticker)
        if len(df) < 22:
            continue

        mom = calc_momentum(df)

        def diff(label):
            a = mom.get(label)
            b = mom_monde.get(label)
            return _f(a - b) if (a is not None and b is not None) else None

        results.append((
            secteur, region, ts_today,
            diff("1M"), diff("3M"), diff("6M"), diff("1Y"),
        ))

    return results


# ============================================================
#  WRITE TO DB
# ============================================================

# ============================================================
#  SENTIMENT HISTORY — daily score per ETF (90j+ rolling window)
#  Required for box_05 Rotation: persistence, trend Δ30j, sparkline,
#  confidence interval σ. Built ONLY from prices already in DB —
#  zero API call, zero new fetcher.
# ============================================================

def _score_for_slice(close_series: pd.Series, vol_series: pd.Series,
                     high_series: pd.Series, low_series: pd.Series,
                     mfi_period: int = MFI_PERIOD,
                     obv_window: int = OBV_DIR_WINDOW,
                     dma_long:   int = DMA_LONG) -> tuple[float | None, str | None]:
    """
    Compute sentiment_score for a price slice (treating its last row as 'now').
    Same logic as the realtime path (calc_obv + calc_mfi + calc_dma + calc_sentiment)
    but operates on the already-sliced series so we can rewind history.
    """
    if len(close_series) < max(mfi_period, obv_window, dma_long) + 1:
        return None, None
    # above DMA200
    dma_long_val = close_series.rolling(dma_long).mean().iloc[-1]
    above_dma200 = int(close_series.iloc[-1] > dma_long_val) if not np.isnan(dma_long_val) else None
    # OBV direction over window
    delta    = close_series.diff()
    sign_vec = np.where(delta > 0, 1, np.where(delta < 0, -1, 0))
    obv_series = (sign_vec * vol_series.fillna(0)).cumsum()
    if len(obv_series) > obv_window:
        diff = obv_series.iloc[-1] - obv_series.iloc[-(obv_window + 1)]
        obv_dir = 1 if diff > 0 else (-1 if diff < 0 else 0)
    else:
        obv_dir = 0
    # MFI
    high = high_series.fillna(close_series)
    low  = low_series.fillna(close_series)
    tp   = (high + low + close_series) / 3.0
    mf   = tp * vol_series.fillna(0)
    pos  = pd.Series(np.where(tp > tp.shift(1), mf, 0.0), index=close_series.index)
    neg  = pd.Series(np.where(tp < tp.shift(1), mf, 0.0), index=close_series.index)
    pos_sum = pos.rolling(mfi_period).sum().iloc[-1]
    neg_sum = neg.rolling(mfi_period).sum().iloc[-1]
    if neg_sum == 0 or np.isnan(neg_sum):
        mfi_val = 100.0
    else:
        mfi_val = 100.0 - (100.0 / (1.0 + pos_sum / neg_sum))
    return calc_sentiment(_f(mfi_val), obv_dir, above_dma200)


def backfill_sentiment_history(con: sqlite3.Connection, days: int = 90) -> int:
    """
    Recompute the daily sentiment score for every active ETF, for the last
    `days` calendar days, and insert into sentiment_history. Idempotent
    (INSERT OR REPLACE). Zero API call.
    Returns the number of rows written.
    """
    tickers = load_all_tickers(con)
    total = 0
    cur = con.cursor()
    for ticker in tickers:
        df = load_prices(con, ticker)
        if len(df) < max(MFI_PERIOD, OBV_DIR_WINDOW, DMA_LONG) + 5:
            continue
        # Rolling forward: at each historical row i, score it as if 'today' was that row
        # We process the most recent `days` rows.
        start_idx = max(0, len(df) - days)
        rows = []
        close = df["close"]; vol = df["volume"]; high = df["high"]; low = df["low"]
        for i in range(start_idx, len(df)):
            cs = close.iloc[: i + 1]
            vs = vol.iloc[: i + 1]
            hs = high.iloc[: i + 1]
            ls = low.iloc[: i + 1]
            score, label = _score_for_slice(cs, vs, hs, ls)
            if score is None:
                continue
            date_str = df.index[i].strftime("%Y-%m-%d")
            rows.append((ticker, date_str, _f(score), label))
        if rows:
            cur.executemany(
                "INSERT OR REPLACE INTO sentiment_history (ticker, date, score, label) VALUES (?, ?, ?, ?)",
                rows,
            )
            total += len(rows)
    con.commit()
    return total


def update_sentiment_history_today(con: sqlite3.Connection) -> int:
    """
    Append today's score to sentiment_history for every active ETF.
    Called after every calc.main() run. Cheap: 1 INSERT per ticker.
    Returns rows written.
    """
    tickers = load_all_tickers(con)
    rows = []
    for ticker in tickers:
        df = load_prices(con, ticker)
        if len(df) < max(MFI_PERIOD, OBV_DIR_WINDOW, DMA_LONG) + 1:
            continue
        score, label = _score_for_slice(df["close"], df["volume"], df["high"], df["low"])
        if score is None:
            continue
        date_str = df.index[-1].strftime("%Y-%m-%d")
        rows.append((ticker, date_str, _f(score), label))
    if rows:
        con.executemany(
            "INSERT OR REPLACE INTO sentiment_history (ticker, date, score, label) VALUES (?, ?, ?, ?)",
            rows,
        )
        con.commit()
    return len(rows)


def upsert_metrics(con: sqlite3.Connection, ticker: str, date: str, vals: dict):
    con.execute(
        """
        INSERT OR REPLACE INTO metrics (
            ticker, date,
            dma_50, dma_200, above_dma200,
            ret_1m, ret_3m, ret_6m, ret_1y, ret_2y,
            score,
            rvol, rvol_dir,
            obv, obv_dir, mfi,
            sentiment_score,
            rperf_1m, rperf_3m, rperf_6m, rperf_1y
        ) VALUES (
            :ticker, :date,
            :dma_50, :dma_200, :above_dma200,
            :ret_1m, :ret_3m, :ret_6m, :ret_1y, :ret_2y,
            :score,
            :rvol, :rvol_dir,
            :obv, :obv_dir, :mfi,
            :sentiment_score,
            :rperf_1m, :rperf_3m, :rperf_6m, :rperf_1y
        )
        """,
        {"ticker": ticker, "date": date, **vals},
    )


def upsert_snapshot(con: sqlite3.Connection, ticker: str, df: pd.DataFrame, vals: dict):
    close_now  = df["close"].iloc[-1]
    close_prev = df["close"].iloc[-2] if len(df) >= 2 else None
    chg_pct    = _f((close_now / close_prev - 1)) if close_prev else None

    con.execute(
        """
        INSERT OR REPLACE INTO snapshot (
            ticker, ts_update,
            close, close_prev, chg_pct,
            dma_50, dma_200, above_dma200,
            ret_1m, ret_3m, ret_6m, ret_1y, ret_2y,
            score,
            rvol, rvol_dir,
            obv_dir, mfi,
            sentiment_score, sentiment_label,
            rperf_1m, rperf_3m, rperf_6m, rperf_1y,
            sparkline_json
        ) VALUES (
            :ticker, :ts_update,
            :close, :close_prev, :chg_pct,
            :dma_50, :dma_200, :above_dma200,
            :ret_1m, :ret_3m, :ret_6m, :ret_1y, :ret_2y,
            :score,
            :rvol, :rvol_dir,
            :obv_dir, :mfi,
            :sentiment_score, :sentiment_label,
            :rperf_1m, :rperf_3m, :rperf_6m, :rperf_1y,
            :sparkline_json
        )
        """,
        {
            "ticker"         : ticker,
            "ts_update"      : datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "close"          : _f(close_now),
            "close_prev"     : _f(close_prev),
            "chg_pct"        : chg_pct,
            "sparkline_json" : calc_sparkline(df),
            **vals,
        },
    )


def upsert_rperf(con: sqlite3.Connection, rows: list[tuple]):
    con.executemany(
        """
        INSERT OR REPLACE INTO rperf
            (secteur, region, date, rperf_1m, rperf_3m, rperf_6m, rperf_1y)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )


# ============================================================
#  MACRO BANDEAU
# ============================================================

def _latest_close(con: sqlite3.Connection, ticker: str) -> float | None:
    """Dernière valeur close connue pour un ticker."""
    row = con.execute(
        "SELECT close FROM prices WHERE ticker = ? ORDER BY date DESC LIMIT 1",
        (ticker,),
    ).fetchone()
    return row[0] if row else None


def _sp500_pe(con: sqlite3.Connection) -> float | None:
    """P/E S&P 500 : celui que fetch_fundamentals.py a lu chez Yahoo (app_state), sinon le dernier publié.
    Jusqu'au 22 déc. 2026 seul le dernier publié était repris : le P/E restait figé (25,98 contre 22,19 chez Yahoo)."""
    try:
        got = con.execute("SELECT value FROM app_state WHERE key='sp500_pe'").fetchone()
        pe = float(got[0]) if got else None
        if pe is not None and pe > 0:
            return pe
    except (sqlite3.Error, TypeError, ValueError):
        pass
    row = con.execute(
        "SELECT sp500_pe FROM macro_bandeau ORDER BY ts DESC LIMIT 1"
    ).fetchone()
    return row[0] if row else None


def update_macro_bandeau(con: sqlite3.Connection):
    """
    Calcule et insère une ligne dans macro_bandeau.
    Appelé en fin de main() après que fetch_prices.py a déjà peuplé prices
    pour ^VIX, ^TNX, ^IRX et DX-Y.NYB.
    """
    vix   = _latest_close(con, "^VIX")
    us10y = _latest_close(con, "^TNX")
    us3m  = _latest_close(con, "^IRX")
    dxy   = _latest_close(con, "DX-Y.NYB")

    yield_curve = None
    if us10y is not None and us3m is not None:
        yield_curve = round(us10y - us3m, 4)

    sp500_pe     = _sp500_pe(con)
    erp          = None
    earnings_yld = None
    if sp500_pe and us10y:
        earnings_yld = round(1.0 / sp500_pe, 6)
        erp          = round(earnings_yld - (us10y / 100), 6)

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    con.execute(
        """
        INSERT INTO macro_bandeau
            (ts, vix, us10y, us3m, dxy, erp, yield_curve, sp500_pe, sp500_earnings_yield)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (ts, vix, us10y, us3m, dxy, erp, yield_curve, sp500_pe, earnings_yld),
    )
    con.commit()
    log.info(
        "macro_bandeau — VIX=%.2f | US10Y=%.2f%% | US3M=%.2f%% | DXY=%.2f | curve=%s",
        vix or 0, us10y or 0, us3m or 0, dxy or 0,
        f"{yield_curve:+.4f}" if yield_curve is not None else "N/A",
    )


# ============================================================
#  MAIN
# ============================================================

def main():
    con     = sqlite3.connect(DB_PATH, timeout=30)
    tickers = load_all_tickers(con)
    ts_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # Charge toutes les devises en une requête (évite N requêtes dans la boucle)
    devise_map: dict[str, str] = {
        r[0]: r[1]
        for r in con.execute("SELECT ticker, devise FROM ticker_info WHERE actif=1").fetchall()
    }

    log.info("Calcul pour %d tickers (date=%s)", len(tickers), ts_date)
    ok = 0
    skipped = 0

    for ticker in tickers:
        df = load_prices(con, ticker)
        # NOTE : pas de cutoff temporel ici — fetch_prices.py a déjà filtré
        # l'intraday partiel via l'heuristique volume. Un cutoff "< today UTC"
        # casserait les tickers EU/Asia dont l'EOD finalisé est légitimement
        # daté aujourd'hui UTC (marché fermé avant le fetch matin).
        # Minimum 2 jours (cours + variation du jour). Chaque indicateur vérifie
        # sa propre fenêtre (DMA 50/200, momentum, RVOL 20j, MFI, OBV) et renvoie
        # None si l'historique est trop court → un titre récemment introduit
        # (ex. ANT, IPO 2026-11-19) affiche son cours, le reste en N/D.
        # Ancien seuil : 22 jours → titre invisible pendant 1 mois.
        if len(df) < 2:
            log.debug("%s — données insuffisantes (%d jours)", ticker, len(df))
            skipped += 1
            continue

        # ── Ajustement USD pour momentum/score ───────────
        # Les indicateurs techniques (DMA, MFI, OBV, RVOL) restent en devise
        # native — ce sont des indicateurs relatifs, currency-neutral.
        # Seuls les returns et le score composite sont normalisés en USD
        # pour permettre le ranking inter-régions.
        devise  = devise_map.get(ticker, "USD")
        fx      = load_fx_series(con, devise)
        df_usd  = df.copy()
        df_usd["close"] = usd_adjust(df["close"], fx, devise)

        # ── Calculs ──────────────────────────────────────
        dma50, dma200, above_dma200 = calc_dma(df)           # prix natifs
        momentum                    = calc_momentum(df_usd)   # prix USD-ajustés
        score                       = calc_score(momentum)    # score en USD
        rvol, rvol_dir              = calc_rvol(df)
        obv, obv_dir                = calc_obv(df)
        mfi                         = calc_mfi(df)
        sentiment, sent_label       = calc_sentiment(mfi, obv_dir, above_dma200)

        vals = {
            "dma_50"         : dma50,
            "dma_200"        : dma200,
            "above_dma200"   : above_dma200,
            "ret_1m"         : momentum.get("1M"),
            "ret_3m"         : momentum.get("3M"),
            "ret_6m"         : momentum.get("6M"),
            "ret_1y"         : momentum.get("1Y"),
            "ret_2y"         : momentum.get("2Y"),
            "score"          : score,
            "rvol"           : rvol,
            "rvol_dir"       : rvol_dir,
            "obv"            : obv,
            "obv_dir"        : obv_dir,
            "mfi"            : mfi,
            "sentiment_score": sentiment,
            "sentiment_label": sent_label,
            # R-Perf rempli plus bas pour les ETFs sectoriels
            "rperf_1m"       : None,
            "rperf_3m"       : None,
            "rperf_6m"       : None,
            "rperf_1y"       : None,
        }

        upsert_metrics(con, ticker, ts_date, vals)
        upsert_snapshot(con, ticker, df, vals)
        ok += 1

    # ── R-Perf par secteur ────────────────────────────────
    rperf_rows = []
    for secteur, benchmark in BENCHMARK_MONDE.items():
        rows = calc_rperf_for_sector(con, secteur, benchmark)
        rperf_rows.extend(rows)

    if rperf_rows:
        upsert_rperf(con, rperf_rows)

    con.commit()

    # ── Macro bandeau (lit les closes déjà en base depuis fetch_prices.py) ──
    update_macro_bandeau(con)

    # ── Sentiment history (rolling 90-day score per ETF) ──
    # First run after the schema is added: the table is empty and we backfill
    # 90 days from existing prices. Subsequent runs only append today.
    try:
        existing = con.execute("SELECT COUNT(*) FROM sentiment_history").fetchone()[0]
    except sqlite3.OperationalError:
        existing = 0
    if existing < 50:
        n = backfill_sentiment_history(con, days=90)
        log.info("sentiment_history — backfill %d rows (first run)", n)
    else:
        n = update_sentiment_history_today(con)
        log.info("sentiment_history — appended %d daily scores", n)

    con.close()

    log.info(
        "Terminé — %d tickers calculés, %d ignorés (données insuffisantes), %d rperf rows.",
        ok, skipped, len(rperf_rows),
    )


if __name__ == "__main__":
    main()
