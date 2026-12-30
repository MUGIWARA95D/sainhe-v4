"""
schema.py — Single source of truth for the /data/*.json layer.

Defines, per dataset:
  - which fields are exposed (the API contract)
  - their unit
  - their interpretation thresholds (regime boundaries)
  - their extraction path inside the box render() dict

Consumed by render_html.write_data_layer(). Keeping units + thresholds here
(not duplicated in box JS) means a threshold change happens in ONE place and
flows into both the rendered page logic and the agent-facing JSON.

Unit tokens (stable vocabulary for agents):
  index | pct | pct_points | bps | ratio | fx_per_usd | category
  trillion_usd | trillion_eur | billion_usd
"""
import json
from pathlib import Path

from config import NEWS_SOURCES_LABEL

# High-yield spreads: no threshold (no agreed level found; owner, 27 Dec 2026), only where each one stood in the last three years.
HY = json.loads((Path(__file__).parent / "data" / "high_yield.json").read_text(encoding="utf-8"))     # scripts/high_yield_past.py

# ── MACRO — scalar economic indicators (rich per-field) ──────────────────────
# Each entry: key, path (tuple) into box_01_macro data dict, unit, thresholds|None
MACRO_METRICS = [
    # US signal cards
    {"key": "vix",                "path": ("vix", "valeur"),          "unit": "index",
     "thresholds": {"complacency": 15, "normal": 20, "panic": 30}},
    {"key": "erp",                "path": ("erp", "valeur"), "read_path": ("erp", "pe_read_at"), "unit": "ratio",
     "thresholds": {"lower_mark": 0.01, "upper_mark": 0.02}},
    {"key": "yield_curve_10y_3m", "path": ("yield_curve", "valeur"),  "unit": "pct_points",
     "thresholds": {"full_inversion": -0.5, "flat": 0.0, "steep": 1.0}},
    {"key": "us_10y",             "path": ("yield_curve", "us10y"),   "unit": "pct",  "thresholds": None},
    {"key": "us_3m",              "path": ("yield_curve", "us3m"),    "unit": "pct",  "thresholds": None},
    {"key": "dxy",                "path": ("dxy", "valeur"),          "unit": "index",
     "thresholds": {"weak": 95, "average": 98, "strong": 108}},
    {"key": "sp500_pe",           "path": ("erp", "sp500_pe"), "read_path": ("erp", "pe_read_at"), "unit": "ratio", "thresholds": None},

    # Central bank liquidity
    {"key": "fed_balance_sheet",      "path": ("liq", "fed_walcl_t"), "date_path": ("liq", "fed_walcl_date"),       "unit": "trillion_usd", "thresholds": None},
    {"key": "fed_balance_sheet_wow",  "path": ("liq", "fed_walcl_wk_pct"), "date_path": ("liq", "fed_walcl_date"),  "unit": "pct",          "thresholds": None},
    {"key": "ecb_balance_sheet",      "path": ("liq", "ecb_assets_t"), "date_path": ("liq", "ecb_assets_date"),      "unit": "trillion_eur", "thresholds": None},
    {"key": "ecb_balance_sheet_wow",  "path": ("liq", "ecb_assets_wk_pct"), "date_path": ("liq", "ecb_assets_date"), "unit": "pct",          "thresholds": None},
    {"key": "reverse_repo",           "path": ("liq", "rrp_b"), "date_path": ("liq", "rrp_date"),             "unit": "billion_usd",  "thresholds": None},
    {"key": "treasury_general_acct",  "path": ("liq", "tga_b"), "date_path": ("liq", "tga_date"),             "unit": "billion_usd",  "thresholds": None},
    {"key": "global_cb_trend",        "path": ("liq", "global_cb_trend"),   "unit": "category",     "thresholds": None},

    # Money supply
    {"key": "us_m2_yoy",     "path": ("liq", "us_m2_yoy"), "date_path": ("liq", "us_m2_date"),    "unit": "pct", "thresholds": {"subdued": 3, "elevated": 8}},
    {"key": "eu_m3_yoy",     "path": ("liq", "eu_m3_yoy"), "date_path": ("liq", "eu_m3_date"),    "unit": "pct", "thresholds": {"subdued": 3, "elevated": 7}},
    {"key": "china_m2_yoy",  "path": ("liq", "china_m2_yoy"), "date_path": ("liq", "china_m2_date"), "unit": "pct", "thresholds": None},
    {"key": "japan_m2_yoy",  "path": ("liq", "japan_m2_yoy"), "date_path": ("liq", "japan_m2_date"), "unit": "pct", "thresholds": None},

    # Credit spreads
    {"key": "hy_oas_us", "path": ("liq", "hy_oas_us"), "date_path": ("liq", "hy_oas_us_date"), "unit": "bps",
     "thresholds": None, "past": HY["series"]["hy_oas_us"]},
    {"key": "hy_oas_eu", "path": ("liq", "hy_oas_eu"), "date_path": ("liq", "hy_oas_eu_date"), "unit": "bps",
     "thresholds": None, "past": HY["series"]["hy_oas_eu"]},
    {"key": "hy_oas_em", "path": ("liq", "hy_oas_em"), "date_path": ("liq", "hy_oas_em_date"), "unit": "bps",
     "thresholds": None, "past": HY["series"]["hy_oas_em"]},

    # Sovereign yields & curves
    {"key": "bund_10y", "path": ("liq", "bund_10y"), "date_path": ("liq", "bund_date"), "unit": "pct", "thresholds": None},
    {"key": "bund_2y",  "path": ("liq", "bund_2y"), "date_path": ("liq", "bund_date"),  "unit": "pct", "thresholds": None},
    {"key": "jgb_10y",  "path": ("liq", "jgb_10y"), "date_path": ("liq", "jgb_10y_date"),  "unit": "pct", "thresholds": None},
    {"key": "jgb_2y",   "path": ("liq", "jgb_2y"), "date_path": ("liq", "jgb_10y_date"), "unit": "pct", "thresholds": None},
    {"key": "cgb_10y",  "path": ("liq", "cgb_10y"), "date_path": ("liq", "cgb_date"),  "unit": "pct", "thresholds": None},
    {"key": "uk_10y",   "path": ("liq", "uk_10y"), "date_path": ("liq", "uk_10y_date"),   "unit": "pct", "thresholds": None},

    # Real rates & inflation
    {"key": "us_tips_10y",     "path": ("liq", "us_tips_10y"), "date_path": ("liq", "us_tips_date"),     "unit": "pct",
     "thresholds": {"repression": 0.0, "neutral": 0.5, "restrictive": 2.5}},
    {"key": "us_breakeven_10y", "path": ("liq", "us_breakeven_10y"), "date_path": ("liq", "us_breakeven_date"), "unit": "pct", "thresholds": None},

    # Valuation
    {"key": "cape_us", "path": ("liq", "cape_us"), "date_path": ("liq", "cape_date"), "unit": "ratio",
     "thresholds": {"mean": 17, "elevated": 25, "extreme": 34}},
    {"key": "pe_eu", "path": ("liq", "pe_eu"), "unit": "ratio", "thresholds": None},
    {"key": "pe_jp", "path": ("liq", "pe_jp"), "unit": "ratio", "thresholds": None},
    {"key": "pe_em", "path": ("liq", "pe_em"), "date_path": ("liq", "pe_em_date"), "unit": "ratio", "thresholds": None},
    {"key": "pe_cn", "path": ("liq", "pe_cn"), "unit": "ratio", "thresholds": None},

    # Real economy & cross-asset
    {"key": "copper_gold_ratio", "path": ("liq", "copper_gold_ratio"), "unit": "ratio",
     "thresholds": {"stress": 0.18, "risk_off": 0.25, "expansion": 0.35}},
    {"key": "jpy_usd",     "path": ("liq", "jpy_usd"), "unit": "fx_per_usd",
     "thresholds": {"strong": 115, "intervention": 145, "extreme": 155}},
    {"key": "cnh_usd",     "path": ("liq", "cnh_usd"), "unit": "fx_per_usd",
     "thresholds": {"strong": 6.5, "psychological": 7.3}},
    {"key": "gold_stocks", "path": ("liq", "gold_stocks"), "unit": "ratio", "thresholds": None},
]

# Regime labels already computed by the box (compact, high-value classification)
MACRO_REGIME_PATHS = {
    "vix":                ("vix", "regime"),
    "erp":                ("erp", "regime"),
    "yield_curve_10y_3m": ("yield_curve", "regime"),
}

# ── COLLECTIONS — field→unit maps (records stay flat to save tokens) ─────────
# Returns and day changes in the collections are decimal fractions (0.016 = 1.6 %) — "fraction", not
# "pct" (macro.json's "pct" values are already in percent). Mislabelled until 29 Nov 2026.
INDICES_UNITS = {
    "close": "native_ccy", "chg_pct": "fraction", "ret_1m": "fraction", "ret_1y": "fraction",
    "rvol": "ratio",
}
SECTORS_UNITS = {
    "close": "native_ccy", "chg_pct": "fraction", "score": "composite",
    "ret_1m": "fraction", "ret_3m": "fraction", "ret_6m": "fraction", "ret_1y": "fraction",
    "rperf_1m": "fraction", "rperf_3m": "fraction", "rperf_6m": "fraction", "rperf_1y": "fraction",
}
# Rotation: cells inside data.grid[region][sector] carry these per-field units.
# The composite 'score' and 'label' have been retired — see boxes/box_05.
ROTATION_UNITS = {
    # Per-cell fields inside data.grid[region][sector]
    "alpha_1m": "fraction", "alpha_3m": "fraction", "alpha_6m": "fraction", "alpha_1y": "fraction",
    "ret_1m": "fraction", "ret_3m": "fraction", "ret_6m": "fraction", "ret_1y": "fraction",
    "mfi_value": "index_0_100", "mfi_50d": "index_0_100",
    "vol_cur": "shares", "vol_90d": "shares",
    "dma_signal": "category", "mfi_signal": "category", "obv_signal": "category",
    "close": "native_ccy", "chg_pct": "fraction",
    "dma_50": "native_ccy", "dma_200": "native_ccy",
    "rvol": "ratio", "rvol_dir": "category",
    # Top-level overlays: data.breadth.pct → "pct", data.regime.label → "category"
}
PORTFOLIO_UNITS = {
    "close": "native_ccy", "chg_pct": "fraction",
    "ret_1m": "fraction", "ret_3m": "fraction", "ret_6m": "fraction", "ret_1y": "fraction",
    "rvol": "ratio", "rvol_dir": "category",
    "mfi": "index_0_100",
    "dma_50": "native_ccy", "dma_200": "native_ccy", "above_dma200": "category",
    "obv_dir": "category",
    "signal": "category",
}

# ── Per-dataset provenance (shown in JSON envelope) ──────────────────────────
SOURCES = {
    "macro":     "FRED, ECB SDW, Bundesbank, MoF Japan, ChinaBond CCDC, shillerdata.com, yfinance",
    "indices":   "Yahoo Finance (curl_cffi)",
    "news":      NEWS_SOURCES_LABEL,
    "sectors":   "Yahoo Finance (curl_cffi)",
    "rotation":  "Rotation — 16 sectors × 4 regions, alpha vs World benchmark + DMA/MFI/OBV independent signals",
    "portfolio": "Yahoo Finance (curl_cffi)",
}
