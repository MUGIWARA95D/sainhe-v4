"""
_base.py — Utilitaires partagés entre toutes les boxes.
Import : from boxes._base import get_fx_rate, fmt_currency, fmt_pct
"""

import sqlite3


def get_fx_rate(con: sqlite3.Connection, pair: str) -> float:
    """
    Retourne le dernier taux de change pour une paire (ex: 'USD_EUR').
    Retourne 1.0 si non trouvé (affichage USD par défaut).
    """
    row = con.execute(
        "SELECT rate FROM fx_rates WHERE pair = ? ORDER BY ts DESC LIMIT 1",
        (pair,),
    ).fetchone()
    return row[0] if row else 1.0


def get_fx_rates(con: sqlite3.Connection) -> dict[str, float]:
    """Retourne tous les taux FX disponibles : {pair: rate}."""
    rows = con.execute(
        "SELECT pair, rate FROM fx_rates ORDER BY ts DESC"
    ).fetchall()
    seen = {}
    for pair, rate in rows:
        if pair not in seen:
            seen[pair] = rate
    return seen


def convert(amount: float | None, currency: str, fx: dict[str, float]) -> float | None:
    """
    Convertit un montant USD vers la devise cible.
    Tout est stocké en USD — conversion à l'affichage uniquement.
    """
    if amount is None:
        return None
    if currency == "USD":
        return amount
    rate = fx.get(f"USD_{currency}")      # toute devise d'affichage de config.CURRENCIES (dont CHF)
    return None if rate is None else amount * rate   # taux absent → N/D, pas de montant USD déguisé


def fmt_pct(value: float | None, decimals: int = 2) -> str | None:
    """Formate un float en pourcentage lisible (ex: +2.34%)."""
    if value is None:
        return None
    v = round(value * 100, decimals)
    return f"{v:+.{decimals}f}%" if v else f"{0:.{decimals}f}%"


def fmt_number(value: float | None, decimals: int = 2) -> str | None:
    if value is None:
        return None
    return f"{value:,.{decimals}f}"


_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def last_two_days(con: sqlite3.Connection, tickers: list[str]) -> dict[str, tuple[str | None, str]]:
    """{ticker: (day of the close before, day of the last close)}: the two closes that chg_pct compares (calc.py).
    The figures shown come from snapshot, the days from prices: the days are those of the newest pair of closes that gives both the
    close and the change of snapshot. A close fetched after the calculation is not theirs; a ticker whose history no longer holds the
    pair is left out (day unknown)."""
    ph = ",".join("?" * len(tickers))
    rows = con.execute(f"""SELECT s.ticker, CASE WHEN s.chg_pct IS NULL THEN NULL ELSE p.a END, MAX(p.b) FROM snapshot s JOIN (
            SELECT ticker, date AS b, COALESCE(adj_close, close) AS y, LAG(date) OVER w AS a, LAG(COALESCE(adj_close, close)) OVER w AS x
            FROM prices WHERE ticker IN ({ph}) WINDOW w AS (PARTITION BY ticker ORDER BY date)) p ON p.ticker = s.ticker
        WHERE ABS(p.y - s.close) <= 1e-6 * ABS(s.close) AND (s.chg_pct IS NULL OR ABS(p.y / p.x - 1 - s.chg_pct) <= 1e-6)
        GROUP BY s.ticker ORDER BY s.ticker""", tickers).fetchall()
    return {t: (a, b) for t, a, b in rows}


def longest_closure(con: sqlite3.Connection, tickers: list[str]) -> dict[str, int]:
    """{ticker: the most days between two closes in a row, over its last 400 days}: how long its market is ever shut, measured and not
    taken from a calendar. 400 days hold every yearly holiday, even one that moves; a history shorter than a year is left out."""
    ph = ",".join("?" * len(tickers))
    return dict(con.execute(f"""SELECT ticker, CAST(MAX(gap) AS INTEGER) FROM (
            SELECT ticker, julianday(date) AS d, julianday(date) - julianday(LAG(date) OVER w) AS gap,
                   MIN(julianday(date)) OVER (PARTITION BY ticker) AS first, MAX(julianday(date)) OVER (PARTITION BY ticker) AS last
            FROM prices WHERE ticker IN ({ph}) WINDOW w AS (PARTITION BY ticker ORDER BY date))
        WHERE gap IS NOT NULL AND last - d <= 400 AND last - first >= 365 GROUP BY ticker""", tickers).fetchall())


def day_span(a: str | None, b: str | None) -> str | None:
    """« 17 → 21 Dec »: the two days of a day change. Always true: no calendar has to tell a holiday from a session Yahoo left empty."""
    if not b:
        return None
    day = lambda d, year: f"{int(d[8:10])} {_MONTHS[int(d[5:7]) - 1]}" + (f" {d[:4]}" if year else "")
    if not a:
        return day(b, False)
    return f"{int(a[8:10]) if a[:7] == b[:7] else day(a, a[:4] != b[:4])} → {day(b, a[:4] != b[:4])}"
