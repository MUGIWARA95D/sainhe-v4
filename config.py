# ============================================================
#  SAINHE — config.py
#  Source unique de vérité.
#  Aucun calcul ici. Aucun secret ici.
#  BASE_DIR : répertoire du projet (résolu depuis ce fichier)
# ============================================================

import os
from pathlib import Path

# ============================================================
#  1. CHEMINS
# ============================================================
BASE_DIR     = Path(__file__).resolve().parent
DB_PATH      = Path(os.environ.get("DB_PATH", str(BASE_DIR / "db" / "sainhe.db")))
CACHE_DIR    = BASE_DIR / "cache"
CACHE_NEWS   = BASE_DIR / "cache"  / "news"
OUTPUT_DIR   = BASE_DIR / "output"
TEMPLATE_DIR = BASE_DIR / "templates"

# ============================================================
#  2. TICKERS — ETFs sectoriels (4 régions × 16 secteurs)
#  Source : Table_Tickers_SAINHE_v6.xlsx
#  Clé    : secteur SAINHE → {MONDE, USA, EU, ASIE}
# ============================================================
SECTOR_TICKERS = {
    "Tech & Semis"         : {"MONDE": "IXN",     "USA": "XLK",   "EU": "EXV3.DE", "ASIE": "3191.HK"},
    # 2026-11-20 : IRBO (fermé) → BOTZ ; DFND (fermé) → SHLD ; MOOS.DE (retiré) → ISAG.L ;
    # CHIX/CHIM/CHIS/CHII (Global X China, liquidés) et 3063.HK (retiré) → None.
    # 2026-11-26 — revue des 64 cases (positions vérifiées sur Yahoo, relue par Gemini) :
    #   faux retirés : SXR2.DE (= MSCI Canada en « EV Europe »), RXI/XLY (Amazon, Tesla en « Luxury »),
    #   FTXG (Coca-Cola, Pepsi en « Agriculture USA »), 2809.HK (énergie PROPRE chinoise en « Energy »),
    #   doublons PPA/UFO/MOO/IBIT (le même chiffre affiché comme une autre région) ;
    #   cases remplies : ASIE = ETF sectoriels chinois (Shanghai/Shenzhen, CSI/SSE) sauf Industrials
    #   (1624.T, machines Japon : aucun ETF industriel chinois large) ; EU Industrials = EXH4.DE ;
    #   GLUX.DE (luxe mondial, avec hôtellerie/croisières/Tesla) passe en MONDE : aucun ETF de luxe
    #   purement européen (EXH7.DE = moitié Unilever/BAT) ni américain → EU et USA vides.
    #   Vides assumés : pas d'instrument propre (mieux vaut « — » qu'un faux comparable).
    "Robotics & MedTech"   : {"MONDE": "BOTZ",    "USA": "ROBT",  "EU": "2B76.DE", "ASIE": "2807.HK"},
    "Healthcare & Pharma"  : {"MONDE": "IXJ",     "USA": "XLV",   "EU": "EXV4.DE", "ASIE": "2820.HK"},
    "Finance & Transac."   : {"MONDE": "IXG",     "USA": "XLF",   "EU": "EXV1.DE", "ASIE": "510230.SS"},  # SSE 180 Financials
    "Strategic Materials"  : {"MONDE": "MXI",     "USA": "IYM",   "EU": "EXV6.DE", "ASIE": "512400.SS"},  # CSI SWS Nonferrous
    "Energy"               : {"MONDE": "IXC",     "USA": "XLE",   "EU": "EXH1.DE", "ASIE": "159930.SZ"},  # CSI Energy
    "Defense & Aerospace"  : {"MONDE": "SHLD",    "USA": "PPA",   "EU": "EDFS.DE", "ASIE": "512660.SS"},  # CSI National Defense
    "EV & Clean Energy"    : {"MONDE": "ICLN",    "USA": "CNRG",  "EU": None,      "ASIE": "2845.HK"},
    "Space"                : {"MONDE": "UFO",     "USA": "ROKT",  "EU": "JEDI.DE", "ASIE": None},
    "Luxury"               : {"MONDE": "GLUX.DE", "USA": None,    "EU": None,      "ASIE": "2806.HK"},    # Amundi Global Luxury
    "Agriculture"          : {"MONDE": "VEGI",    "USA": None,    "EU": "ISAG.L",  "ASIE": "159825.SZ"},  # CSI Agriculture
    "Infra & Water"        : {"MONDE": "IGF",     "USA": "PHO",   "EU": "EXV8.DE", "ASIE": "516950.SS"},  # CSI Infrastructure (no water)
    "Consumer Staples"     : {"MONDE": "KXI",     "USA": "XLP",   "EU": "EXH3.DE", "ASIE": "159928.SZ"},  # CSI Consumer Staples
    "Digital Assets"       : {"MONDE": "IBIT",    "USA": None,    "EU": None,      "ASIE": None},         # bitcoin: no region
    "Industrials"          : {"MONDE": "EXI",     "USA": "XLI",   "EU": "EXH4.DE", "ASIE": "1624.T"},     # 1624.T: Japan machinery
    "Chemicals"            : {"MONDE": None,      "USA": "XLB",   "EU": "EXV7.DE", "ASIE": "516020.SS"},  # CSI Chemicals
}

# Benchmark mondial par secteur — utilisé pour R-Perf
BENCHMARK_MONDE = {s: v["MONDE"] for s, v in SECTOR_TICKERS.items() if v["MONDE"]}

# Tous les ETFs uniques à fetcher (dédupliqués)
ALL_SECTOR_ETFS = list({
    t
    for region_dict in SECTOR_TICKERS.values()
    for t in region_dict.values()
    if t
})

# ============================================================
#  3. INDICES GLOBAUX
#  Source : sheet "tickers globaux" — Table_Tickers_SAINHE_v6.xlsx
# ============================================================
INDICES = {
    "^GSPC"    : {"nom": "S&P 500",     "region": "USA",    "devise": "USD", "volume": True,  "heures_cet": "15:30-22:00"},
    "^FCHI"    : {"nom": "CAC 40",      "region": "EU",     "devise": "EUR", "volume": True,  "heures_cet": "09:00-17:30"},
    "^GDAXI"   : {"nom": "DAX",         "region": "EU",     "devise": "EUR", "volume": True,  "heures_cet": "09:00-17:30"},
    "^FTSE"    : {"nom": "FTSE 100",    "region": "EU",     "devise": "GBP", "volume": True,  "heures_cet": "09:00-17:30"},
    "^N225"    : {"nom": "Nikkei 225",  "region": "ASIE",   "devise": "JPY", "volume": True,  "heures_cet": "01:00-07:30"},
    "^HSI"     : {"nom": "Hang Seng",   "region": "ASIE",   "devise": "HKD", "volume": True,  "heures_cet": "03:30-10:00"},
    "000001.SS": {"nom": "Shanghai",    "region": "ASIE",   "devise": "CNY", "volume": True,  "heures_cet": "02:30-09:00"},
    "^NSEI"    : {"nom": "Nifty 50",    "region": "ASIE",   "devise": "INR", "volume": True,  "heures_cet": "04:45-11:00"},
    "^GSPTSE"  : {"nom": "TSX",         "region": "USA",    "devise": "CAD", "volume": True,  "heures_cet": "15:30-22:00"},
    "^AXJO"    : {"nom": "ASX 200",     "region": "ASIE",   "devise": "AUD", "volume": True,  "heures_cet": "01:00-07:00"},
    "^SSMI"    : {"nom": "SMI",         "region": "EU",     "devise": "CHF", "volume": True,  "heures_cet": "09:00-17:30"},
    "^VIX"     : {"nom": "VIX",         "region": "USA",    "devise": "USD", "volume": False, "heures_cet": "15:30-22:00"},
    "DX-Y.NYB" : {"nom": "DXY",         "region": "GLOBAL", "devise": "USD", "volume": False, "heures_cet": "24h/24"},
    "^TNX"     : {"nom": "US 10Y",      "region": "USA",    "devise": "USD", "volume": False, "heures_cet": "continu"},
    "^IRX"     : {"nom": "US 3M",       "region": "USA",    "devise": "USD", "volume": False, "heures_cet": "continu"},
}

ALL_INDEX_TICKERS = list(INDICES.keys())

# ============================================================
#  4. WATCHLIST PERSONNELLE — Box 06 Portfolio Scanner
#  ⚠️ À COMPLÉTER PAR L'UTILISATEUR
#  Format : {"TICKER": {"nom": "...", "secteur": "..."}}
# ============================================================
WATCHLIST = {
    # ── Tech & Semis ──────────────────────────────────────────────────────
    "NVDA"      : {"nom": "NVIDIA",             "secteur": "Tech & Semis"},
    "AAPL"      : {"nom": "Apple",              "secteur": "Tech & Semis"},
    "MSFT"      : {"nom": "Microsoft",          "secteur": "Tech & Semis"},
    "GOOGL"     : {"nom": "Alphabet (Google)",  "secteur": "Tech & Semis"},           # added 23 Dec 2026, owner's request
    "ASML"      : {"nom": "ASML Holding",       "secteur": "Tech & Semis"},          # NASDAQ → USD
    "TSM"       : {"nom": "Taiwan Semi (TSMC)", "secteur": "Tech & Semis"},           # NYSE ADR → USD
    "ANT"       : {"nom": "Anthropic",          "secteur": "Tech & Semis"},           # Nasdaq, IPO 2026-11-19 → historique court

    # ── Robotics & MedTech ──────────────────────────────────────────────────────
    "6954.T"    : {"nom": "Fanuc",              "secteur": "Robotics & MedTech",  "devise": "JPY"},
    "ISRG"      : {"nom": "Intuitive Surgical", "secteur": "Robotics & MedTech"},

    # ── Healthcare & Pharma ──────────────────────────────────────────────────────
    "ROP.SW"    : {"nom": "Roche",              "secteur": "Healthcare & Pharma", "devise": "CHF"},  # ex ROG.SW (renommé par Yahoo)
    "ZTS"       : {"nom": "Zoetis",             "secteur": "Healthcare & Pharma"},

    # ── Energy ────────────────────────────────────────────────────────────────
    "2222.SR"   : {"nom": "Saudi Aramco",       "secteur": "Energy",              "devise": "SAR"},
    "XOM"       : {"nom": "ExxonMobil",         "secteur": "Energy"},

    # ── Defense & Aerospace ──────────────────────────────────────────────────────
    "LMT"       : {"nom": "Lockheed Martin",    "secteur": "Defense & Aerospace"},
    "SAF.PA"    : {"nom": "Safran",             "secteur": "Defense & Aerospace", "devise": "EUR"},
    "RHM.DE"    : {"nom": "Rheinmetall",        "secteur": "Defense & Aerospace", "devise": "EUR"},
    "LDO.MI"    : {"nom": "Leonardo",           "secteur": "Defense & Aerospace", "devise": "EUR"},
    # SpaceX — cotée au Nasdaq depuis le 12 juin 2026 (SPCX)
    "SPCX"      : {"nom": "SpaceX",             "secteur": "Defense & Aerospace"},

    # ── EV & Clean Energy ──────────────────────────────────────────────────────
    "TSLA"      : {"nom": "Tesla",              "secteur": "EV & Clean Energy"},
    "GEV"       : {"nom": "GE Vernova",         "secteur": "EV & Clean Energy"},

    # ── Space ─────────────────────────────────────────────────────────────────
    # (SpaceX déplacé sous Defense & Aerospace — voir ci-dessus)

    # ── Luxury ──────────────────────────────────────────────────────────────────
    "RACE"      : {"nom": "Ferrari",            "secteur": "Luxury"},
    "RMS.PA"    : {"nom": "Hermès",             "secteur": "Luxury",              "devise": "EUR"},

    # ── Agriculture ────────────────────────────────────────────────────────────────
    "DE"        : {"nom": "John Deere",         "secteur": "Agriculture"},
    "CTVA"      : {"nom": "Corteva",            "secteur": "Agriculture"},

    # ── Infra & Water ──────────────────────────────────────────────────────────────
    "GEBN.SW"   : {"nom": "Geberit",            "secteur": "Infra & Water",       "devise": "CHF"},
    "ECL"       : {"nom": "Ecolab",             "secteur": "Infra & Water"},

    # ── Consumer Staples ──────────────────────────────────────────────────────────────
    "NESN.SW"   : {"nom": "Nestlé",             "secteur": "Consumer Staples",    "devise": "CHF"},
    "KO"        : {"nom": "Coca-Cola",          "secteur": "Consumer Staples"},

    # ── Industrials ────────────────────────────────────────────────────────────────
    "CAT"       : {"nom": "Caterpillar",         "secteur": "Industrials"},

    # ── Strategic Materials ──────────────────────────────────────────────────────
    "600111.SS" : {"nom": "Northern Rare Earth", "secteur": "Strategic Materials", "devise": "CNY"},
    "GLD"       : {"nom": "SPDR Gold ETF",        "secteur": "Strategic Materials"},
    "KAP.IL"    : {"nom": "Kazatomprom",          "secteur": "Strategic Materials", "devise": "USD"},  # GDR LSE (IOB), coté USD — remplace KAP.L (2026-11-22)

    # ── Digital Assets ──────────────────────────────────────────────────────────────
    "BTC-USD"   : {"nom": "Bitcoin",             "secteur": "Digital Assets"},

    # ── Energy ────────────────────────────────────────────────────────────────
    # Gazprom — cotée à Moscou ; plus aucune cotation occidentale depuis 2022 → prix de la
    # Bourse de Moscou (moex.py, API ISS officielle), en roubles
    "GAZP"      : {"nom": "Gazprom",             "secteur": "Energy",              "devise": "RUB"},
}

# Un cours plus vieux que STALE_PRICE_DAYS jours calendaires par rapport au plus récent de la watchlist est
# affiché « as of <date> » et sans variation du jour (Gazprom figé depuis le 20 nov. 2026 : certificat MOEX).
STALE_PRICE_DAYS = 4
# Vraisemblance (12 déc. 2026) : une valeur hors bornes est une erreur de source, pas un signal → N/D.
# Shanghai affichait RVOL 196,99 (volume Yahoo d'unité incohérente) et un faux « Accumulation » ;
# l'ETF EEM un P/E de 4,2 (Yahoo ; même erreur sur IEMG — VWO donne 13,2).
RVOL_MAX_PLAUSIBLE = 10.0          # volume du jour > 10× la moyenne 20 j : donnée suspecte, pas une lecture
PE_PLAUSIBLE_RANGE = (5.0, 80.0)   # P/E d'un indice ou d'un ETF large hors de cette plage : N/D
# Source de prix autre que Yahoo, par ticker : "moex" = Bourse de Moscou (moex.py)
PRICE_SOURCES = {"GAZP": "moex"}

# ============================================================
#  4b. TICKERS RETIRÉS — désactivés en base (ticker_info.actif = 0) par db_init.py
#  db_init fait INSERT OR IGNORE : sans cette liste, un ticker retiré de config.py
#  reste actif et s'affiche avec ses dernières données (périmées).
#  Liste explicite (pas "tout ce qui n'est plus dans config").
#  Pour réactiver un ticker : le retirer d'ici ET le remettre dans config.
# ============================================================
RETIRED_TICKERS = {
    # 2026-11-20 — plus aucune cotation yfinance depuis ≥ 1 mois
    "ROG.SW"  : "Roche renommé par Yahoo → ROP.SW",
    "KAP.L"   : "historique Yahoo de 89 jours seulement → KAP.IL (GDR, 2018→)",
    "IRBO"    : "ETF fermé → BOTZ",
    "DFND"    : "ETF fermé → SHLD",
    "MOOS.DE" : "ETF retiré de Xetra → ISAG.L",
    "3063.HK" : "ETF retiré",
    "CHIX"    : "Global X China Financials, liquidé",
    "CHIM"    : "Global X China Materials, liquidé",
    "CHIS"    : "Global X China Consumer Staples, liquidé",
    "CHII"    : "Global X China Industrials, liquidé",
    # 2026-11-26 — revue des ETF sectoriels : ne représentaient pas leur case
    "SXR2.DE" : "iShares MSCI Canada, affiché en « EV & Clean Energy Europe »",
    "RXI"     : "consommation discrétionnaire (Amazon, Tesla), pas du luxe → GLUX.DE",
    "XLY"     : "consommation discrétionnaire (Amazon, Tesla), pas du luxe",
    "FTXG"    : "agroalimentaire (Coca-Cola, Pepsi), pas de l'agriculture ; 0,03 Md$",
    "2809.HK" : "énergie propre chinoise, affichée en « Energy Asie » → 159930.SZ",
    # 2026-11-22
    "COA.L"   : "Coats Group retiré de la watchlist",
    "SPACEX"  : "ancien ticker d'attente → SPCX (cotation Nasdaq depuis le 2026-06-12)",
}

# ============================================================
#  4c. CONCURRENT DIRECT — bouton ⇄ du Portfolio Lab (page Stock Analysis)
#  Table ÉDITORIALE (rédigée une fois, hors pipeline : règle « zéro LLM » respectée),
#  À VALIDER par le propriétaire. Critère : plus grand concurrent COTÉ sur le même
#  marché principal. None = pas de concurrent coté pertinent.
#  Format : ticker → (ticker concurrent yfinance, nom, marché commun — en anglais :
#  affiché tel quel sur le site, qui est en anglais)
# ============================================================
COMPETITORS = {
    "NVDA"     : ("AMD",       "AMD",                 "GPUs and AI accelerators"),
    "AAPL"     : ("005930.KS", "Samsung Electronics", "smartphones"),
    "MSFT"     : ("GOOGL",     "Alphabet",            "cloud and productivity software"),
    "GOOGL"    : ("MSFT",      "Microsoft",           "cloud, web search and AI models"),
    "ASML"     : ("AMAT",      "Applied Materials",   "chip-making equipment (no listed rival in EUV lithography)"),
    "TSM"      : ("005930.KS", "Samsung Electronics", "advanced chip foundry"),
    "6954.T"   : ("6506.T",    "Yaskawa Electric",    "industrial robots and CNC controls"),
    "ISRG"     : ("MDT",       "Medtronic",           "surgical robotics"),
    "ROP.SW"   : ("NOVN.SW",   "Novartis",            "pharmaceuticals (oncology, immunology)"),
    "ZTS"      : ("ELAN",      "Elanco",              "animal health"),
    "2222.SR"  : ("SHEL",      "Shell",               "integrated oil and gas"),
    "XOM"      : ("CVX",       "Chevron",             "US integrated oil major"),
    "LMT"      : ("RTX",       "RTX",                 "defence: aircraft, missiles"),
    "SAF.PA"   : ("RR.L",      "Rolls-Royce",         "aircraft engines"),
    "RHM.DE"   : ("BA.L",      "BAE Systems",         "land defence and munitions"),
    "LDO.MI"   : ("HO.PA",     "Thales",              "defence electronics"),
    "TSLA"     : ("1211.HK",   "BYD",                 "electric vehicles"),
    "GEV"      : ("ENR.DE",    "Siemens Energy",      "gas turbines and power grids"),
    "RACE"     : ("P911.DE",   "Porsche AG",          "luxury sports cars"),
    "RMS.PA"   : ("MC.PA",     "LVMH",                "luxury leather goods"),
    "DE"       : ("CNH",       "CNH Industrial",      "farm machinery"),
    "CTVA"     : ("BAYN.DE",   "Bayer",               "seeds and crop protection"),
    "GEBN.SW"  : ("5938.T",    "Lixil (Grohe)",       "bathroom and sanitary fittings"),
    "ECL"      : ("VIE.PA",    "Veolia",              "water treatment (partial overlap)"),
    "NESN.SW"  : ("BN.PA",     "Danone",              "nutrition, dairy, bottled water"),
    "KO"       : ("PEP",       "PepsiCo",             "soft drinks"),
    "CAT"      : ("6301.T",    "Komatsu",             "construction and mining machinery"),
    "600111.SS": ("MP",        "MP Materials",        "rare earths"),
    "GLD"      : ("IAU",       "iShares Gold Trust",  "same gold exposure, lower fees"),
    "KAP.IL"   : ("CCJ",       "Cameco",              "uranium mining"),
    "BTC-USD"  : ("ETH-USD",   "Ethereum",            "second-largest crypto asset"),
}

# ============================================================
#  5. CONSTANTES DE CALCUL
#  Source : sheet "colonnes à fetch.calculer" — v6.xlsx
# ============================================================
RVOL_WINDOW          = 20     # jours — standard Bloomberg
DMA_SHORT            = 50     # 50-DMA
DMA_LONG             = 200    # 200-DMA
MFI_PERIOD           = 50     # Money Flow Index — long-term window (was 14)
OBV_DIR_WINDOW       = 90     # jours pour direction OBV — long-term (was 20)
MOMENTUM_WINDOWS     = {      # (jours trading → label)
    "1M" : 21,
    "3M" : 63,
    "6M" : 126,
    "1Y" : 252,
    "2Y" : 504,
}
# Same windows in calendar months: returns are measured from the last close on or before that date (14 Dec 2026).
# Counting rows moved the window whenever a ticker's history had a gap or a duplicate day.
MOMENTUM_MONTHS      = {"1M": 1, "3M": 3, "6M": 6, "1Y": 12, "2Y": 24}
MOMENTUM_MAX_GAP_DAYS = 10   # no close within 10 days before the start date → N/D, never a farther one
SCORE_WEIGHTS        = {      # Pondération score composite
    "1M": 0.20,
    "3M": 0.30,
    "6M": 0.30,
    "1Y": 0.20,
}
SPARKLINE_DAYS       = 7      # jours calendaires pour mini-graphique
YFINANCE_HISTORY     = "2y"   # historique fetch (2 ans = assez pour tous les calculs)
# Fenêtre maximale nécessaire pour tous les indicateurs :
#   ret_2Y = 504 jours de trading ≈ 730 j calendaires + marge hors-trading = 780
PRICES_LOOKBACK_DAYS = 780    # borne la lecture DB dans load_prices (perf)

# Seuils RVOL directionnel
RVOL_DIR_THRESHOLDS = {
    "strong_buy"  :  120,
    "mild_buy"    :   20,
    "neutral_low" :  -20,
    "mild_sell"   : -120,
}

# Seuils macro
VIX_THRESHOLDS = {"complacency": 15, "panic": 30}
ERP_THRESHOLDS = {"attractive": 0.02, "expensive": 0.01}

# ────────────────────────────────────────────────────────────────────────────
# SECTOR P/E — 10-year medians (Damodaran, NYU Stern, US sectors, 2014-2024)
# Used by box_05 Rotation for the valuation flag (cheap / expensive vs history).
# Update manually once a year from http://pages.stern.nyu.edu/~adamodar/
# Empty entry means we don't have a reliable median for this sector yet.
# ────────────────────────────────────────────────────────────────────────────
SECTOR_PE_MEDIAN_10Y = {
    "Tech & Semis"        : 27.5,
    "Robotics & MedTech"  : 32.0,
    "Healthcare & Pharma" : 21.0,
    "Finance & Transac."  : 13.5,
    "Strategic Materials" : 18.0,
    "Energy"              : 12.5,
    "Defense & Aerospace" : 22.0,
    "EV & Clean Energy"   : 28.0,
    "Space"               : 35.0,   # high uncertainty, small universe
    "Luxury"              : 24.0,
    "Agriculture"         : 16.0,
    "Infra & Water"       : 22.0,
    "Consumer Staples"    : 21.0,
    "Digital Assets"      : None,   # no meaningful 10Y P/E (BTC ETF too recent)
    "Industrials"         : 19.0,
    "Chemicals"           : 15.5,
}
# Tolerance band before flagging cheap / expensive — ±25% of the median
SECTOR_PE_BAND = 0.25

# ============================================================
#  6. SOURCES RSS — fetch_news.py (« region » = the paper's own; the tab of a headline: news_region.py)
#  Reuters #1 toujours inclus
# ============================================================
# 2026-12-25 (the owner: five papers per region, local ones, no filter by words): the off-topic headlines are avoided by reading
# the BUSINESS section of each paper. Each address was read that day with the site's own client. « home »: written for its own region,
# a headline that names no place is about it. Refused or empty that day: Caixin, China Daily, Jakarta Post, Swissinfo, Kathimerini,
# Politico Europe, Chicago Tribune, Boston Globe, Houston Chronicle, Arab News, Mexico News Daily. No date in the feed: Nikkei Asia, NL Times.
# The Seattle Times answers here, but gives GitHub's machines a web page instead of its feed.
RSS_SOURCES = {
    1: {"name": "Bloomberg", "url": "https://feeds.bloomberg.com/markets/news.rss",           "region": "GLOBAL", "lang": "EN", "city": "New York"},
    20: {"name": "The National", "url": "https://www.thenationalnews.com/arc/outboundfeeds/rss/category/business/?outputType=xml", "region": "GLOBAL", "lang": "EN", "city": "Abu Dhabi"},
    21: {"name": "Globe and Mail", "url": "https://www.theglobeandmail.com/arc/outboundfeeds/rss/category/business/", "region": "GLOBAL", "lang": "EN", "city": "Toronto"},
    22: {"name": "Buenos Aires Times", "url": "https://www.batimes.com.ar/feed",         "region": "GLOBAL", "lang": "EN", "city": "Buenos Aires"},
    23: {"name": "Moneyweb", "url": "https://www.moneyweb.co.za/feed/",                 "region": "GLOBAL", "lang": "EN", "city": "Johannesburg"},
    24: {"name": "ABC Australia", "url": "https://www.abc.net.au/news/feed/51892/rss.xml", "region": "GLOBAL", "lang": "EN", "city": "Sydney"},
    # 2026-11-20 : AP News (apnews.com/hub/financial-markets?format=rss) répond 403 → CNBC Markets
    2: {"name": "CNBC", "url": "https://www.cnbc.com/id/10000664/device/rss/rss.html",  "region": "USA",    "lang": "EN", "city": "Englewood Cliffs", "home": True},
    3: {"name": "MarketWatch", "url": "https://feeds.marketwatch.com/marketwatch/topstories",   "region": "USA",    "lang": "EN", "city": "New York", "home": True},
    30: {"name": "NYT", "url": "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml", "region": "USA",  "lang": "EN", "city": "New York", "home": True},
    31: {"name": "LA Times", "url": "https://www.latimes.com/business/rss2.0.xml",      "region": "USA",    "lang": "EN", "city": "Los Angeles", "home": True},
    33: {"name": "Star Tribune", "url": "https://www.startribune.com/business/index.rss2", "region": "USA", "lang": "EN", "city": "Minneapolis", "home": True},
    34: {"name": "Philadelphia Inquirer", "url": "https://www.inquirer.com/arc/outboundfeeds/rss/category/business/?outputType=xml", "region": "USA", "lang": "EN", "city": "Philadelphia", "home": True},
    6: {"name": "FT", "url": "https://www.ft.com/rss/home/international",              "region": "EU",     "lang": "EN", "city": "London"},
    # 2026-12-24: once sorted by the places they name, 1 headline of the FT out of 9 was about Europe
    7: {"name": "BBC", "url": "https://feeds.bbci.co.uk/news/business/rss.xml",         "region": "EU",     "lang": "EN", "city": "London", "home": True},
    40: {"name": "Le Monde", "url": "https://www.lemonde.fr/en/economy/rss_full.xml",   "region": "EU",     "lang": "EN", "city": "Paris", "home": True},
    41: {"name": "RTÉ", "url": "https://www.rte.ie/feeds/rss/?index=/news/business/",   "region": "EU",     "lang": "EN", "city": "Dublin", "home": True},
    42: {"name": "Euronews", "url": "https://www.euronews.com/rss?level=vertical&name=business", "region": "EU", "lang": "EN", "city": "Brussels", "home": True},
    43: {"name": "finews", "url": "https://www.finews.com/news/english-news?format=feed&type=rss", "region": "EU", "lang": "EN", "city": "Zurich", "home": True},
    44: {"name": "Budapest Business Journal", "url": "https://bbj.hu/rss",              "region": "EU",     "lang": "EN", "city": "Budapest", "home": True},
    45: {"name": "DW", "url": "https://rss.dw.com/rdf/rss-en-bus",                      "region": "EU",     "lang": "EN", "city": "Bonn", "home": True},
    # 2026-12-24: the Business feed (92) instead of the general one (91: accidents, crime, street fairs)
    4: {"name": "SCMP", "url": "https://www.scmp.com/rss/92/feed",                       "region": "ASIE",   "lang": "EN", "city": "Hong Kong"},
    50: {"name": "Japan Today", "url": "https://japantoday.com/category/business/feed", "region": "ASIE",   "lang": "EN", "city": "Tokyo", "home": True},
    51: {"name": "Korea Herald", "url": "https://www.koreaherald.com/rss/kh_Business",  "region": "ASIE",   "lang": "EN", "city": "Seoul", "home": True},
    52: {"name": "DigiTimes", "url": "https://www.digitimes.com/rss/daily.xml",         "region": "ASIE",   "lang": "EN", "city": "Taipei", "home": True},
    # CNA: mostly world wires, so a headline that names no place goes to World
    53: {"name": "CNA", "url": "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=6936", "region": "ASIE", "lang": "EN", "city": "Singapore"},
    54: {"name": "The Hindu", "url": "https://www.thehindu.com/business/feeder/default.rss", "region": "ASIE", "lang": "EN", "city": "Chennai", "home": True},
    55: {"name": "TechNode", "url": "https://technode.com/feed/",                       "region": "ASIE",   "lang": "EN", "city": "Shanghai", "home": True},
}
NEWS_SOURCES_LABEL = "RSS: " + ", ".join(s["name"] for s in RSS_SOURCES.values())
NEWS_ONE_IN = 3     # a paper gives at most one headline in three of a region (the owner, 25 Dec 2026: the SCMP gave 34 of the 43 of Asia)

NEWS_DAY_ZONE = "Europe/Paris"     # a headline lives until midnight there: those of the day before are erased (the owner, 25 Dec 2026)
# Programme blurbs, not news: Bloomberg's feed carries the summaries of its TV and radio shows
# ("Join hosts…", "Bookmarked: …", "(Source: Bloomberg)"). Matched on title + summary, case-insensitive.
NEWS_EXCLUDE_PATTERNS = [
    r"\bjoin(?:ed)? (?:the )?hosts?\b", r"\(source: bloomberg\)",
    r"\bbloomberg (?:this weekend|surveillance|daybreak|the close|businessweek daily|radio|tv)\b",
    r"^bookmarked:", r"^by the way:", r"\bpodcast\b", r"\blive from new york\b",
]
LOG_RETENTION_DAYS   = 90    # logs fetch conservés N jours

# Rétention des tables historiques (purgées à chaque run de calc.py)
METRICS_RETENTION_DAYS          = 750   # ~3 ans de trading — DMA200 needs 200
RPERF_RETENTION_DAYS            = 750
MACRO_BANDEAU_RETENTION_DAYS    = 750
MACRO_LIQUIDITY_RETENTION_DAYS  = 750

# ============================================================
#  7. TAUX DE CHANGE — fetch_fx.py (Frankfurter/yfinance)
#  Clé  : "USD_XXX"  — taux de conversion USD → XXX
#  Val  : ticker yfinance (fallback)
#  Note : CURRENCIES = ["USD","EUR","CHF","HKD"] → devises d'affichage
#         Autres paires servent uniquement à convertir les prix natifs
#         des tickers du portefeuille (JPY, GBP, CNY, SAR…).
# ============================================================
FX_SOURCES = {
    # ── Devises d'affichage (USD/EUR/CHF/HKD) ────────────────────────────────────────
    "USD_EUR": "USDEUR=X",
    "USD_CHF": "USDCHF=X",   # affichage CHF + ^SSMI (SMI), ROP/GEBN/NESN.SW
    "USD_HKD": "USDHKD=X",
    # ── Indices globaux ──────────────────────────────────────────────────────────────
    "USD_JPY": "USDJPY=X",   # ^N225 (Nikkei), 6954.T (Fanuc)
    "USD_GBP": "USDGBP=X",   # ^FTSE (FTSE 100)
    "USD_CNY": "USDCNY=X",   # 000001.SS (Shanghai), 600111.SS
    "USD_INR": "USDINR=X",   # ^NSEI (Nifty 50)
    "USD_CAD": "USDCAD=X",   # ^GSPTSE (TSX)
    "USD_AUD": "USDAUD=X",   # ^AXJO (ASX 200)
    # ── Devises portefeuille exotiques ────────────────────────────────────────────────
    # USD_ILS supprimé (ancienne ligne Elbit Systems). NB : KAP.IL est Kazatomprom, pas Elbit.
    "USD_SAR": "USDSAR=X",   # 2222.SR (Saudi Aramco)
    "USD_RUB": "USDRUB=X",   # GAZP (Gazprom) — la BCE ne publie plus le rouble : repli Yahoo
}

# ============================================================
#  8. DEVISES
# ============================================================
# CHF ajouté le 2026-11-20 (projet suisse : FINMA, UNIL). Une seule source de vérité : le
# menu, la liste blanche JS (_head.html) et le taux de repli (render_html) en dérivent.
CURRENCIES       = ["USD", "EUR", "CHF", "HKD"]
DEFAULT_CURRENCY = "USD"
# Règle : tout stocké en USD — conversion à l'affichage uniquement

# ============================================================
#  9. DESIGN
# ============================================================
SITE_NAME   = "SAINHE"
SITE_SLOGAN = "Fundamental Intelligence"
SITE_URL    = "https://sainhe.com"

COLORS = {
    "bg_light"  : "#FAF7F2",
    "bg_dark"   : "#1A1A1A",
    "gold"      : "#C9A84C",
    "text_light": "#2C2C2C",
    "text_dark" : "#F0EDE8",
    "positive"  : "#2E7D32",
    "negative"  : "#C62828",
    "neutral"   : "#9E9E9E",
    "warning"   : "#F57C00",
}

# ============================================================
#  10. BOX REGISTRY — render_html.py auto-découvre les boxes
#  actif=False → box ignorée au rendu
# ============================================================
BOX_REGISTRY = [
    {"id": "box_01_macro",     "ordre": 1, "largeur": "full",  "actif": True},
    {"id": "box_02_indices",   "ordre": 2, "largeur": "full",  "actif": True},
    {"id": "box_03_news",      "ordre": 3, "largeur": "full",  "actif": True},
    {"id": "box_04_sectors",   "ordre": 4, "largeur": "full",  "actif": True},
    {"id": "box_05_rotation", "ordre": 5, "largeur": "full",  "actif": True},
    {"id": "box_06_portfolio", "ordre": 6, "largeur": "full",  "actif": True},
]

# ============================================================
#  11. PAGES — single source of truth for the site's page structure.
#  Adding a new page = one entry here; render_html.py loops over this.
#  "dashboard" is always index 0 and renders boxes; others are generic.
# ============================================================
PAGES = [
    {
        "id"         : "dashboard",
        "template"   : "dashboard.html",
        "output"     : "index.html",
        "path"       : "/",
        "title"      : None,          # render_html fills: SITE_NAME + " — " + SITE_SLOGAN
        "description": (
            "Live macro signals, global indices, sector rotation and portfolio "
            "scan. VIX, ERP, yield curve, HY OAS, CAPE and more."
        ),
        "nav": [
            {"href": "#nav-macro",     "label": "Macro"},
            {"href": "#nav-indices",   "label": "Indices"},
            {"href": "#nav-news",      "label": "News"},
            {"href": "#nav-sectors",   "label": "Valuation"},
            {"href": "#nav-rotation",  "label": "Rotation"},
            {"href": "#nav-portfolio", "label": "Portfolio"},
            {"href": "#nav-ownership", "label": "Ownership"},
        ],
    },
    {
        "id"         : "stock-analysis",
        "template"   : "stock-analysis.html",
        "output"     : "stock-analysis.html",
        "path"       : "/stock-analysis",
        "title"      : "Stock Analysis",
        "description": "Deep-dive stock analysis: fundamentals, technicals, and valuation context.",
        "nav"        : [
            {"href": "#nav-route",     "label": "The route"},
            {"href": "#nav-sa-map",    "label": "Quality × Price"},
            {"href": "#nav-sa-file",   "label": "Company file"},
            {"href": "#nav-sa-lab",    "label": "Lab"},
            {"href": "#nav-sa-mc",     "label": "Outcomes"},
            {"href": "#nav-sa-crisis", "label": "Crises"},
            {"href": "#nav-sa-method", "label": "Method"},
        ],
    },
    {
        "id"         : "learn",
        "template"   : "learn.html",
        "output"     : "learn.html",
        "path"       : "/learn",
        "title"      : "Learn",
        "description": (
            "How to read the dashboard: signal thresholds, column definitions, and "
            "interpretation guides for all 6 data boxes."
        ),
        "nav": [
            {"href": "#learn-whyfinance",   "label": "Why Finance"},
            {"href": "#learn-guidelines",   "label": "Guidelines"},
            {"href": "#learn-mindmap",      "label": "Mindmap"},
            {"href": "#learn-dashboard",    "label": "Dashboard"},
            {"href": "#learn-stockanalysis","label": "Stock Analysis"},
        ],
    },
    {
        "id"         : "contact",
        "template"   : "contact.html",
        "output"     : "contact.html",
        "path"       : "/contact",
        "title"      : "Contact",
        "description": None,          # render_html fills: "Contact SITE_NAME — ..."
        "nav": [
            {"href": "#ct-about",   "label": "About"},
            {"href": "#ct-story",   "label": "Story"},
            {"href": "#ct-reach",   "label": "Reach"},
            {"href": "#ct-roadmap", "label": "Roadmap"},
            {"href": "#ct-legal",   "label": "Legal"},
        ],
    },
]
