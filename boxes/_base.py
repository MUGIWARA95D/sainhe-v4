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
    """{ticker: (day of the close before, day of the last close)}: the two closes that chg_pct compares (calc.py)."""
    ph = ",".join("?" * len(tickers))
    rows = con.execute(f"""SELECT ticker, MIN(date), MAX(date), COUNT(*) FROM (
            SELECT ticker, date, ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY date DESC) AS rn FROM prices WHERE ticker IN ({ph}))
        WHERE rn <= 2 GROUP BY ticker ORDER BY ticker""", tickers).fetchall()
    return {t: (a if k == 2 else None, b) for t, a, b, k in rows}


def day_span(a: str | None, b: str | None) -> str | None:
    """« 17 → 21 Dec »: the two days of a day change. Always true: no calendar has to tell a holiday from a session Yahoo left empty."""
    if not b:
        return None
    day = lambda d, year: f"{int(d[8:10])} {_MONTHS[int(d[5:7]) - 1]}" + (f" {d[:4]}" if year else "")
    if not a:
        return day(b, False)
    return f"{int(a[8:10]) if a[:7] == b[:7] else day(a, a[:4] != b[:4])} → {day(b, a[:4] != b[:4])}"
