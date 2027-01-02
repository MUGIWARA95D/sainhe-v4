"""
glossary.py — the terms an agent needs to read SAINHE's numbers, in one place.

Published as /data/facts/glossary.json (API, MCP `explain_term`) and /glossary.md.
Each definition states what SAINHE computes, with the formula the code uses — not a textbook
variant. Change a method in the code → change its entry here (the facts registry links each
fact to its term through `term`).
"""

GLOSSARY = [
    # ── valuation ──────────────────────────────────────────────────────────
    {"term": "implied_growth", "name": "Implied growth (reverse DCF)",
     "aliases": ["reverse dcf", "reverse discounted cash flow", "market implied growth", "implied g"],
     "definition": "The perpetual growth rate of free cash flow that the current share price already assumes. SAINHE "
                   "solves it from the enterprise value: EV = FCF × (1 + g) / (WACC − g), so g = (EV × WACC − FCF) / (EV + FCF).",
     "inputs": "EV = market capitalisation + net debt + minority interests − shares of unlisted companies, when filed; FCF = adjusted free cash flow of the last fiscal year (operating cash "
               "flow − capex − stock-based pay), or the median of recent years when last year is negative; WACC below.",
     "reading": "Compare it with sustainable growth: a price that needs more growth than the company can fund on its own is "
                "a high bar, not a forecast that it will fail."},
    {"term": "sgr", "name": "Sustainable growth rate (SGR)",
     "aliases": ["sustainable growth", "roic x reinvestment", "self-funded growth"],
     "definition": "Growth the company can fund from its own profits: SGR = ROIC × net reinvestment rate, where the net "
                   "reinvestment rate = (capex − depreciation + change in working capital) / after-tax operating profit.",
     "reading": "n/m when net reinvestment is negative, when it exceeds after-tax operating profit, or when invested capital "
                "is below 10% of total assets (ROIC is then an artefact)."},
    {"term": "roic", "name": "Return on invested capital (ROIC)",
     "aliases": ["return on invested capital", "roic vs wacc", "years roic above wacc"],
     "definition": "After-tax operating profit (EBIT × (1 − tax rate), one-off items adjusted out) divided by invested capital "
                   "(operating assets − operating liabilities, from the balance sheet).",
     "reading": "'Years ROIC > WACC' counts the fiscal years, out of the last ten available, in which ROIC beat the cost of capital."},
    {"term": "wacc", "name": "Weighted average cost of capital (WACC)",
     "aliases": ["cost of capital", "discount rate"],
     "definition": "WACC = E/(D+E) × ke + D/(D+E) × kd × (1 − tax rate). E = market capitalisation, D = financial debt, "
                   "kd = interest expense / debt, ke = cost of equity.",
     "inputs": "ke = risk-free rate + beta × equity risk premium (CAPM)."},
    {"term": "cost_of_equity", "name": "Cost of equity (ke)",
     "aliases": ["ke", "capm", "required return"],
     "definition": "ke = risk-free rate (10-year government yield in the currency of the accounts) + beta × equity risk premium."},
    {"term": "beta", "name": "Beta",
     "aliases": ["adjusted beta", "blume beta", "raw beta"],
     "definition": "Raw beta = covariance of the company's weekly returns with the MSCI World (iShares URTH ETF), both in USD, "
                   "over 260 weeks, divided by the variance of the index. SAINHE uses the Blume-adjusted beta: 0.67 × raw + 0.33."},
    {"term": "erp", "name": "Equity risk premium (ERP)",
     "aliases": ["equity risk premium", "implied erp", "damodaran erp"],
     "definition": "Aswath Damodaran's monthly implied equity risk premium for the S&P 500 (trailing 12-month cash yield). "
                   "Used in every cost of equity.",
     "reading": "Not the same thing as the Dashboard's 'earnings yield gap'."},
    {"term": "earnings_yield_gap", "name": "Earnings yield gap (Dashboard)",
     "aliases": ["fed model", "dashboard erp", "earnings yield minus 10y"],
     "definition": "S&P 500 earnings yield (1 / trailing P/E of SPY) minus the US 10-year Treasury yield. A quick valuation "
                   "gauge shown on the Dashboard under the key `erp`; it is not the implied ERP used in Stock Analysis."},
    {"term": "risk_free_rate", "name": "Risk-free rate",
     "aliases": ["rf", "10-year yield", "government bond yield"],
     "definition": "The 10-year government yield in the currency of the company's accounts: US Treasury 10Y for USD, Bund 10Y "
                   "(Bundesbank) for EUR, OECD long-term yields from FRED for other currencies. For currencies pegged to the dollar "
                   "or without a free 10-year series, the US 10Y is used and the company carries the flag rf_currency_proxy.",
     "reading": "Stock Analysis uses the rate on the valuation date; the Dashboard shows the latest rate. Both are published "
                "with their own date (facts rate.*.latest and rate.*.at_valuation)."},
    {"term": "epv", "name": "Earnings power value (EPV)",
     "aliases": ["earnings power value", "no-growth value", "epv per share"],
     "definition": "Value of today's profits with zero growth: EPV of the firm = EBIT_adj × (1 − tax rate) / WACC; equity "
                   "EPV = firm EPV − net debt − minority interests + holdings in other companies, when filed; per share = equity EPV / diluted shares.",
     "reading": "'EPV vs price' = EPV per share / price − 1. A large negative gap means most of the price rests on growth."},
    {"term": "residual_earnings", "name": "Residual earnings value",
     "aliases": ["residual income", "re value", "re per share"],
     "definition": "Book equity plus the present value of earnings above the cost of equity. RE = adjusted net income − ke × B0, "
                   "held constant: V0 = B0 + Σ(t=1..5) RE / (1 + ke)^t + [RE × (1 + g) / (ke − g)] / (1 + ke)^5, with g = sustainable "
                   "growth capped at min(risk-free rate, ke − 2 points) and floored at 0."},
    {"term": "consensus", "name": "Analyst consensus target",
     "aliases": ["price target", "analyst target"],
     "definition": "Median 12-month price target of the analysts covering the stock, as published by Yahoo Finance, with the "
                   "number of analysts and the dispersion ((highest − lowest target) / mean target). External opinion, not a SAINHE estimate."},
    {"term": "net_debt", "name": "Net debt",
     "aliases": ["net cash"],
     "definition": "Long-term debt + short-term debt + finance leases − cash (short-term investments deducted only when the "
                   "filing tags them). Negative = net cash."},
    {"term": "minority_interests", "name": "Minority interests",
     "aliases": ["minority interest", "non-controlling interests", "noncontrolling interests"],
     "definition": "Share of the other owners in the subsidiaries a company controls without owning them whole, at the book value of "
                   "the balance sheet. Operating income and free cash flow include their share, so it is taken off the no-growth value and "
                   "added to the enterprise value.",
     "reading": "Book value is not market value: where those subsidiaries earn a high return on it, the amount taken off is too small; "
                "where they earn little, it is too large."},
    {"term": "fcf_adj", "name": "Adjusted free cash flow",
     "aliases": ["free cash flow", "fcf"],
     "definition": "Operating cash flow − capital expenditure − stock-based compensation, from the cash-flow statement."},
    {"term": "dupont", "name": "DuPont decomposition (RNOA, FLEV, spread)",
     "aliases": ["rnoa", "return on net operating assets", "financial leverage"],
     "definition": "ROE = RNOA + FLEV × (RNOA − NBC): return on net operating assets plus the effect of financial leverage "
                   "(FLEV = net financial obligations / equity, NBC = net borrowing cost)."},
    {"term": "flags", "name": "Flags",
     "aliases": ["warning", "red flag", "alert"],
     "definition": "Mechanical checks on the filings (Altman Z, Beneish M, goodwill > 30% of assets, stock pay > 15% of FCF, "
                   "late filings, restatements, abnormal tax rate, figures from a second source, risk-free proxy…). A flag says "
                   "where a number needs care; it is not a verdict on the company."},
    {"term": "n_d", "name": "N/D",
     "aliases": ["not available", "nd", "missing"],
     "definition": "Not available in the filings or the source. SAINHE never estimates, interpolates or imputes a missing figure."},
    {"term": "n_m", "name": "n/m",
     "aliases": ["not meaningful", "nm"],
     "definition": "Not meaningful by construction (for example sustainable growth when net reinvestment is negative)."},
    {"term": "home_listing", "name": "Home listing vs US listing (ADR)",
     "aliases": ["adr", "listing", "american depositary receipt", "price currency"],
     "definition": "Stock Analysis values a company at the price of its home listing, in the currency of its accounts (ASML in "
                   "EUR on Euronext Amsterdam, TSMC in TWD in Taipei). The Dashboard watchlist may show the US listing in USD "
                   "(ASML, RACE, TSM). Both prices are true; they are different securities. The registry publishes them as two "
                   "facts: price.valuation and price.watchlist, each with its listing and currency.",
     "reading": "One ADR can represent several shares (TSM: 1 ADR = 5 shares): never compare the two prices without the ratio and the FX rate."},
    {"term": "stale_financials", "name": "Stale financials",
     "aliases": ["old accounts", "fiscal year end"],
     "definition": "The last fiscal year closed more than 15 months ago: the accounts may no longer describe the company."},
    # ── dashboard ─────────────────────────────────────────────────────────
    {"term": "dma200", "name": "200-day moving average",
     "aliases": ["200 dma", "above 200-day average", "moving average"],
     "definition": "Average closing price of the last 200 trading days. 'Above' means the last close is above it."},
    {"term": "mfi", "name": "Money flow index (MFI)",
     "aliases": ["money flow"],
     "definition": "50-day index from 0 to 100 combining price and volume (money flowing in on up days vs out on down days)."},
    {"term": "obv", "name": "On-balance volume (OBV)",
     "aliases": ["on balance volume", "accumulation", "distribution"],
     "definition": "Running total of volume, added on up days and subtracted on down days; its direction over 90 days is read "
                   "as accumulation (rising) or distribution (falling)."},
    {"term": "momentum_label", "name": "Momentum label (watchlist)",
     "aliases": ["signal", "uptrend", "downtrend", "mixed", "buy", "avoid", "watch"],
     "definition": "A mechanical reading of trend and volume, not a recommendation. " + 'Uptrend = 3-month return above +5%, price above its 200-day average and on-balance volume not distributing; Downtrend = 3-month return below −5%, or price below the 200-day average with on-balance volume distributing; Mixed = every other case.' +
                   " Until 30 Nov 2026 the labels were Buy / Avoid / Watch."},
    {"term": "breadth", "name": "Breadth",
     "aliases": ["market breadth", "sectors above 200-day"],
     "definition": "Share of the sector ETFs (16 sectors × up to 4 regions) whose price is above its 200-day average."},
    {"term": "alpha", "name": "Alpha (rotation)",
     "aliases": ["relative performance", "rotation"],
     "definition": "Return of a sector ETF minus the return of its region's benchmark over the same window (1, 3, 6, 12 months)."},
    {"term": "yield_curve", "name": "Yield curve 10Y − 3M",
     "aliases": ["curve", "inversion", "term spread"],
     "definition": "US 10-year Treasury yield minus the 3-month bill yield, in percentage points. Below zero = inverted."},
    {"term": "hy_oas", "name": "High-yield spread (OAS)",
     "aliases": ["credit spread", "junk spread", "oas"],
     "definition": "Option-adjusted spread of ICE BofA high-yield bond indices over government bonds, in basis points (FRED)."},
    {"term": "cape", "name": "Shiller CAPE",
     "aliases": ["cyclically adjusted pe", "shiller pe"],
     "definition": "S&P 500 price divided by the 10-year average of inflation-adjusted earnings (shillerdata.com)."},
    {"term": "vix", "name": "VIX",
     "aliases": ["volatility index", "fear index", "implied volatility"],
     "definition": "30-day implied volatility of S&P 500 options (Cboe), in index points."},
    {"term": "dxy", "name": "US dollar index (DXY)",
     "aliases": ["dollar index"],
     "definition": "Value of the dollar against a basket of six currencies (euro-weighted), ICE futures index DX-Y.NYB."},
    # ── lab ───────────────────────────────────────────────────────────────
    {"term": "hrp", "name": "Hierarchical risk parity (HRP)",
     "aliases": ["risk clusters"],
     "definition": "Allocation preset of the Allocation Lab: holdings are clustered by correlation and risk is split between "
                   "and within clusters (López de Prado, 2016)."},
    {"term": "block_bootstrap", "name": "Stationary block bootstrap",
     "aliases": ["monte carlo", "range of outcomes"],
     "definition": "5,000 paths built by resampling blocks of the allocation's own daily returns (mean block 21 days, fixed seed; "
                   "Politis & Romano 1994), raw and with a generalised Pareto tail fitted on S&P 500 days since 1993."},
    {"term": "turbulence", "name": "Turbulence (Kritzman–Li)",
     "aliases": ["mahalanobis", "financial turbulence"],
     "definition": "Mahalanobis distance of today's returns from their historical mean and covariance: how unusual the day is."},
    # ── Allocation Lab (formulas of templates/partials/stock/_sa_calc.html, function stats) and common words, 23 Dec 2026 ──
    {"term": "volatility", "name": "Volatility",
     "aliases": ["standard deviation", "annual volatility", "vol", "realised volatility"],
     "definition": "Standard deviation of the daily returns × √252, over the period chosen in the Allocation Lab. The volatility "
                   "expected by the options market is another figure: the VIX."},
    {"term": "sharpe_ratio", "name": "Sharpe ratio",
     "aliases": ["sharpe", "risk-adjusted return"],
     "definition": "(Average daily return × 252 − risk-free rate) / volatility. The risk-free rate is that of the currency in which "
                   "the portfolio is measured.",
     "reading": "It describes the past period chosen, not the next one."},
    {"term": "sortino_ratio", "name": "Sortino ratio",
     "aliases": ["sortino", "downside deviation"],
     "definition": "(Average daily return × 252 − risk-free rate) / downside deviation. The downside deviation counts only the days "
                   "below the daily risk-free rate: √(average of min(0, return − rate)²) × √252."},
    {"term": "max_drawdown", "name": "Maximum drawdown",
     "aliases": ["drawdown", "worst fall", "peak to trough"],
     "definition": "The largest fall from a previous peak over the period: the minimum of (value / highest value so far − 1)."},
    {"term": "correlation", "name": "Correlation",
     "aliases": ["correlations", "correlated"],
     "definition": "How far two series of returns move together, from −1 (opposite) to +1 (together); 0 = no linear link. The risk "
                   "clusters preset (HRP) of the Allocation Lab groups the holdings by it."},
    {"term": "market_cap", "name": "Market capitalisation",
     "aliases": ["market cap", "market value", "equity value"],
     "definition": "Share price × number of shares. SAINHE adds net debt and minority interests to it to get the enterprise value used by the reverse DCF."},
    {"term": "inflation", "name": "Inflation (expected by the market)",
     "aliases": ["breakeven", "breakeven inflation", "cpi"],
     "definition": "SAINHE publishes no consumer price index. It shows the 10-year breakeven: the yield of the US 10-year Treasury "
                   "minus the yield of the inflation-protected bond (TIPS) of the same length (macro.us_breakeven_10y)."},
    {"term": "etf", "name": "Exchange-traded fund (ETF)",
     "aliases": ["etfs", "index fund", "tracker"],
     "definition": "A fund that trades like a share and usually follows an index. The sector figures of SAINHE are those of ETFs, one "
                   "per sector and region, named with each figure."},
    {"term": "golden_cross", "name": "Golden cross",
     "aliases": ["death cross", "50-day average"],
     "definition": "The day the 50-day average of a price rises above its 200-day average (a death cross is the opposite). SAINHE does "
                   "not publish it: it compares the price itself with its 200-day average."},
    # ── data ──────────────────────────────────────────────────────────────
    {"term": "as_of", "name": "as_of and stale",
     "aliases": ["freshness", "date", "stale"],
     "definition": "as_of is when the source value was observed or fetched; every fact carries one. The API and the MCP server "
                   "add stale = true when the dataset is older than its stale_after_hours (prices: 100 h, which covers a weekend)."},
    {"term": "fraction", "name": "Units: fraction vs percent",
     "aliases": ["unit", "percent", "pct"],
     "definition": "In the facts registry, unit 'fraction' means a decimal share (0.061 = 6.1%); unit 'percent' means the value is "
                   "already in percent (4.94 = 4.94%). Every fact also carries a ready-to-quote 'display' string."},
]
