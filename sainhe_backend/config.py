"""SAINHE backend — configuration centrale.
Chaque seuil référence la section du plan (SAINHE_stock_analysis_plan.txt).
AUCUNE valeur magique ailleurs dans le code.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 CE QUE TU DOIS CONFIGURER AVANT D'UTILISER LES VRAIES DONNÉES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 1. EDGAR_CONTACT_EMAIL : ton email de contact (obligatoire — la SEC bloque sans ça).
    NE PAS l'écrire ici (dépôt public). Le mettre dans le fichier .env à la racine
    du dépôt (gitignoré) :  EDGAR_CONTACT_EMAIL=ton@email
    ou, pour la CI, dans le secret GitHub du même nom.

 2. Installer les dépendances :
    pip install pandas numpy scipy requests yfinance

 3. Lancer le backend (depuis le dossier sainhe_backend/) :
    python pipeline.py AAPL MSFT KO JPM XOM

 4. Pour générer les données de démo SANS internet :
    python run_demo.py

 Les JSON de sortie vont dans ../output/data/stock/
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

import os
from pathlib import Path


def _load_dotenv() -> None:
    """Charge le .env de la racine du dépôt (même mécanisme que scripts/fetch_macro_liquidity.py)."""
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()

# ---------------------------------------------------------------- EDGAR (.txt Couche 1)
# ⚠️  OBLIGATOIRE : la SEC exige un User-Agent avec email valide.
# L'adresse vient de l'environnement (.env local ou secret GitHub), jamais du code :
# le dépôt est public. Vide → edgar_client refuse tout appel réseau avec un message clair
# (les tests sur fixtures n'en ont pas besoin).
EDGAR_CONTACT_EMAIL = os.environ.get("EDGAR_CONTACT_EMAIL", "").strip()
EDGAR_USER_AGENT = f"SAINHE research {EDGAR_CONTACT_EMAIL}" if EDGAR_CONTACT_EMAIL else ""
EDGAR_RATE_LIMIT_PER_SEC = 10
EDGAR_BASE_SUBMISSIONS   = "https://data.sec.gov/submissions/CIK{cik:0>10}.json"
EDGAR_BASE_COMPANYFACTS  = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:0>10}.json"
EDGAR_TICKER_MAP_URL     = "https://www.sec.gov/files/company_tickers.json"

# Chemins — relatifs au dossier sainhe_backend/
CACHE_DB_PATH = os.path.join(os.path.dirname(__file__), "cache", "edgar_cache.sqlite")
# Source de vérité VERSIONNÉE (git = historique des analyses, plan §6 « versioning ») :
# data/stock/ à la racine du dépôt. render_html.py la copie dans output/data/stock/
# UNIQUEMENT pour la preview (STOCK_ANALYSIS_LIVE=true). Surcharge : SAINHE_STOCK_OUT.
OUTPUT_DIR    = os.environ.get("SAINHE_STOCK_OUT") or os.path.join(
    os.path.dirname(__file__), "..", "data", "stock")

# TTL du cache EDGAR (jours). Les fondamentaux ne bougent qu'au dépôt d'un 10-K (annuel)
# ou 10-Q (trimestriel) → inutile de re-fetcher la SEC plus de ~4×/an. 90 j couvre le
# cycle trimestriel tout en évitant le matraquage de data.sec.gov.
# En CI le cache est conservé d'une semaine à l'autre (actions/cache) : SAINHE_EDGAR_CACHE_DAYS
# (ex. 6) force un rafraîchissement hebdomadaire pour capter chaque nouveau 10-K/10-Q.
_EDGAR_TTL = os.environ.get("SAINHE_EDGAR_CACHE_DAYS")
EDGAR_CACHE_DAYS_COMPANYFACTS = float(_EDGAR_TTL) if _EDGAR_TTL else 90
EDGAR_CACHE_DAYS_SUBMISSIONS  = float(_EDGAR_TTL) if _EDGAR_TTL else 90
EDGAR_CACHE_DAYS_TICKER_MAP   = 30

# ESEF (XBRL européen, filings.xbrl.org) : la LISTE des rapports est relue chaque semaine
# (nouveau rapport annuel publié ?) ; chaque rapport, immuable, est caché sans expiration.
ESEF_CACHE_DAYS_FILINGS = float(os.environ.get("SAINHE_ESEF_CACHE_DAYS") or 6)   # CI : 120 j les jours « prix », 1 j aux trimestres
# Ticker SAINHE → LEI (GLEIF). Vérifié le 2026-11-20 sur filings.xbrl.org :
#   RMS.PA Hermès 2020-2025 ✓ · LDO.MI Leonardo 2021-2024 ✓ (tagging partiel)
# Non couverts : SAF.PA (aucun rapport indexé), RHM.DE (entité sans rapport : l'Allemagne
# publie via le Bundesanzeiger), ROP/NESN/GEBN (la Suisse n'impose pas l'ESEF).
ESEF_ENTITIES = {
    "RMS.PA": "969500Y4IJGHJE2MTJ13",
    "LDO.MI": "529900X4EEX1U9LN3U39",
}

# Ratio ADR : 1 titre coté = N actions ordinaires (les comptes XBRL sont par action ordinaire).
# TSM : 1 ADR = 5 actions TSMC. ASML (NY registry shares) et RACE : 1 pour 1.
ADR_RATIO = {"TSM": 5.0, "SHEL": 2.0}   # SHEL : 1 ADS = 2 actions ordinaires (rivals below)
# Objectifs d'analystes : médiane / cours hors de cette bande → pas dans la devise de la cotation.
# Kazatomprom : le GDR cote en USD (55,30) mais Yahoo donne les objectifs en KZT (24 622, l'action
# locale) ; convertis une 2e fois (×457) ils affichaient +44 425 %. Dans la devise des comptes →
# gardés tels quels ; ni l'un ni l'autre → consensus N/D (jamais une valeur devinée).
CONSENSUS_PRICE_RATIO = (0.2, 5.0)
# Cotation principale utilisée pour le PRIX de valorisation (les comptes restent ceux du 20-F).
# L'ADR converti s'écartait de la cotation d'origine : décalage horaire (ASML −1,2 % le 20/11/2026,
# jour de forte baisse) et prime de l'ADR (TSMC). Repli sur l'ADR si la cotation est indisponible.
HOME_LISTING = {"ASML": "ASML.AS", "RACE": "RACE.MI", "TSM": "2330.TW", "SHEL": "SHEL.L"}

# ════════════════════════════════════════════════════════════════
#  PORTFOLIO SAINHE — 35 tickers exacts du dashboard (box_06_portfolio)
# ════════════════════════════════════════════════════════════════
# EDGAR (SEC) ne couvre QUE les déposants US (10-K). Les ADR étrangers
# déposent en 20-F (parsing différent), les valeurs purement étrangères /
# ETF / crypto n'ont AUCUN companyfacts EDGAR → le pipeline les saute
# proprement (log ECHEC) et continue.
#
#   ✓ EDGAR_OK      : US filers, données complètes
#   ~ ADR (20-F)    : déposent à la SEC mais format 20-F (couverture partielle)
#   ✗ NO_EDGAR      : étranger pur / ETF / crypto → pas de fondamentaux SEC

PORTFOLIO_TICKERS = [
    # ✓ US filers (10-K) — Stock Analysis complet
    "NVDA", "AAPL", "MSFT", "GOOGL", "AMZN", "ISRG", "ZTS", "XOM", "LMT", "TSLA",
    "GEV", "DE", "CTVA", "ECL", "KO", "CAT",
    # US filer récent : IPO 2026-11-19, seulement un S-1 (pas encore de 10-K) →
    # hors EDGAR_TICKERS tant que le premier 10-K n'est pas déposé
    "ANT",
    # ~ ADR déposant 20-F à la SEC (couverture partielle)
    "ASML", "TSM", "RACE",
    # ✗ Pas de données EDGAR (étranger pur / ETF / crypto) — sautés par le pipeline
    "6954.T", "ROP.SW", "2222.SR", "SAF.PA", "RHM.DE", "LDO.MI",
    "RMS.PA", "GEBN.SW", "NESN.SW", "600111.SS",
    "GLD", "KAP.IL", "BTC-USD",
    # pas de comptes exploitables par machine : SpaceX (cotée 2026-06-12, pas encore de 10-K),
    # Gazprom (comptes IFRS en PDF seulement)
    "SPCX", "GAZP",
]

# Sous-ensemble exploitable par EDGAR (US 10-K) — sert de défaut sûr au pipeline
EDGAR_TICKERS = [
    "NVDA", "AAPL", "MSFT", "GOOGL", "AMZN", "ISRG", "ZTS", "XOM", "LMT", "TSLA",
    "GEV", "DE", "CTVA", "ECL", "KO", "CAT",
]

# Déposants 20-F (IFRS) — couverture partielle via ifrs-full XBRL
ADR_TICKERS = ["ASML", "TSM", "RACE"]

# Source SECONDAIRE (secondary/yahoo_statements.py) : sociétés sans XBRL accessible gratuitement.
# Ticker → raison (affichée sur la page). Valeurs Yahoo (agrégateur), badge « secondary source ».
YAHOO_STATEMENTS_TICKERS = {
    "ROP.SW":    "Switzerland: no ESEF, no SEC filing",
    "NESN.SW":   "Switzerland: no ESEF, no SEC filing",
    "GEBN.SW":   "Switzerland: no ESEF, no SEC filing",
    "6954.T":    "Japan: EDINET requires an API key",
    "2222.SR":   "Saudi Arabia: no public XBRL feed",
    "600111.SS": "China: no public XBRL feed",
    "KAP.IL":    "Kazakhstan: no public XBRL feed",
    "SAF.PA":    "ESEF report not indexed on filings.xbrl.org",
    "RHM.DE":    "ESEF report not indexed on filings.xbrl.org",
}
# Champs indispensables à la valorisation : s'ils manquent à l'ESEF pour le dernier exercice (ou si
# l'ESEF est périmé), la société passe sur la source secondaire (pipeline.secondary_reason).
# Éléments XBRL PROPRES à une société (hors us-gaap) : l'API companyfacts de la SEC ne les
# expose jamais ; on les lit dans l'instance XBRL des derniers rapports annuels (edgar/instance.py).
# Deere : dette LT publiée sous de:LongTermDebtAndFinanceLeasesNoncurrent depuis l'exercice 2022.
# Même principe pour l'ESEF : éléments propres à la société, lus dans les rapports eux-mêmes (rapport le plus
# récent prioritaire, un élément ifrs-full publié prime). Hermès ne balise pas D&A en ifrs-full : jusqu'au
# 9 déc. 2026 le chiffre venait de Yahoo (« contrôlé » contre EBITDA − EBIT, contrôle circulaire : l'EBITDA de
# Yahoo EST l'EBIT plus ce D&A) et a disparu le jour où Yahoo a retiré sa ligne EBITDA. Le rapport publie
# hermes:DepreciationOfFixedAssetsRightOfUseAssetsAndImpairmentLosses (exercices 2022-2025, mêmes valeurs
# que Yahoo). Avant le rapport 2023, deux éléments séparés SANS les dépréciations (2022 : 607 M€ contre 730) :
# définition différente, non raccordée → exercices ≤ 2021 en N/D plutôt qu'une série à deux définitions.
ESEF_CUSTOM_CONCEPTS = {"RMS.PA": {"dep_amort": ["hermes:DepreciationOfFixedAssetsRightOfUseAssetsAndImpairmentLosses"]}}
CUSTOM_XBRL_TAGS = {"DE": {"lt_debt": ["LongTermDebtAndFinanceLeasesNoncurrent"]},
                    # NVIDIA, exercice 2026 : placements CT passés sur un élément propre (51,95 Md USD ;
                    # contrôle : même ligne que MarketableSecuritiesCurrent 2025, 34,62 Md USD)
                    "NVDA": {"st_investments": ["MarketableSecuritiesAndEquitySecuritiesFVNI"],
                             # exercices ≤ 2021 : capex publié sous un élément propre (« Purchases
                             # related to property and equipment and intangible assets ») ; us-gaap
                             # PaymentsToAcquireProductiveAssets seulement depuis l'exercice 2022
                             "capex": ["PurchasesOfPropertyAndEquipmentAndIntangibleAssets",
                                       "PurchasesRelatedToPropertyAndEquipmentAndIntangibleAssets"]}}
# Dette LT publiée sur plusieurs lignes du bilan (IFRS), additionnées ; la première est la principale : sans elle, l'année est N/D.
# TSMC, 20-F 2025 (0001628280-26-025362, bilan R3) : « Bonds payable » 856 227,5 M TWD à côté de « Long-term bank loans » 39 834,5 M ;
# la part à moins d'un an des deux (136 925,7 M) est déjà dans st_debt. Avant le 29 déc. 2026, seuls les emprunts bancaires étaient lus.
LT_DEBT_LINES = {"TSM": ("NoncurrentPortionOfNoncurrentBondsIssued", "LongtermBorrowings")}
# Total liabilities not tagged, and no minority interest anywhere in the accounts: total assets − shareholders' equity, two filed figures.
# Amazon, 10-K 2025 (0001018724-26-000004): 818,042 − 411,065 = 406,977 M$, the sum of its four lines (218,005 + 87,339 + 65,648 + 35,985).
LIABILITIES_FROM_EQUITY = ("AMZN",)
# The « depreciation and amortization » line of the cash flow also counts the amortisation of operating leases and of films and series, whose cost is a
# running expense and not capital expenditure: net reinvestment came out too low. Amazon 2025: 65,756 M$ on that line, of which 41,860 on property and
# equipment (note 1) and 817 on intangibles; with 42,677 the company reinvests more than its after-tax operating profit. Those two lines are added up instead.
DA_FROM_PARTS = ("AMZN",)
# Audit hebdomadaire des tags de dette nette (coherence.net_debt_tag_audit) : une composante publiée
# il y a au plus NET_DEBT_TAG_GAP_YEARS exercices mais pas le dernier = migration de tag probable
# (alerte) ; plus ancienne = la société a cessé d'en publier (pas d'alerte).
NET_DEBT_TAG_GAP_YEARS = 2
CUSTOM_XBRL_FILINGS = 4          # nombre de rapports annuels lus (historique ROIC)
CUSTOM_XBRL_FILINGS_BY_TICKER = {"NVDA": 8}   # dix exercices de FCF (chaque 10-K porte trois exercices)
# DCF inverse : FCF du dernier exercice ≤ 0 → médiane des FCF_YEARS derniers exercices si elle est
# positive (base signalée « median_5y »), sinon N/D. Évite qu'une année d'investissement massif ou
# de BFR rende la croissance implicite N/D pour une société durablement génératrice de cash.
REVERSE_DCF_MEDIAN_FCF_YEARS = 5

SECONDARY_CRITICAL_FIELDS = ("revenue", "ebit", "ocf", "capex", "pretax_income", "equity", "cash")
# Hors périmètre (pas de comptes de société) — affiché tel quel sur la page
OUT_OF_SCOPE = {"GLD": "gold ETF: no company accounts", "BTC-USD": "crypto-asset: no company accounts",
                "ANT": "listed on 19 Nov 2026: no annual report filed yet",
                "SPCX": "SpaceX, listed on Nasdaq on 12 Jun 2026: first annual report (10-K) due in early 2027",
                "GAZP": "Gazprom, listed in Moscow: IFRS accounts published as PDF only, no XBRL feed"}

# Couverture complète du job CI hebdomadaire : US 10-K + 20-F + ESEF + source secondaire
COVERAGE_TICKERS = EDGAR_TICKERS + ADR_TICKERS + list(ESEF_ENTITIES) + list(YAHOO_STATEMENTS_TICKERS)

# ---------------------------------------------------------------- Direct rivals (sainhe_backend/rivals.py)
# The listed rivals of ../config.py COMPETITORS that are not among the companies above (agreed by the owner, 23 Dec 2026).
# Same engine, formulas and thresholds; separate lists and separate files (data/stock/rivals/): the coverage, its map,
# its counts and its audits never change. Route of each one = where a machine can read the filing.
RIVAL_SEC = {"AMD": "10-K", "AMAT": "10-K", "MDT": "10-K", "ELAN": "10-K", "CVX": "10-K", "RTX": "10-K",
             "CNH": "10-K", "PEP": "10-K", "MP": "10-K", "NOVN.SW": "20-F", "CCJ": "40-F"}
RIVAL_SEC_TICKER = {"NOVN.SW": "NVS"}       # name of the same company in the SEC's own ticker table
# LEI checked on 23 Dec 2026 against GLEIF (legal name) and filings.xbrl.org. Reports indexed that day: 2021 to 2025
# for RR.L, BA.L, SHEL and HO.PA (no 2023); up to 2024 only for MC.PA, VIE.PA and BN.PA, which therefore read Yahoo until 2025 is there.
RIVAL_ESEF = {"RR.L": "213800EC7997ZBLZJH69", "BA.L": "8SVCSVKSGDWMW2QHOH83", "SHEL": "21380068P1DRHMJ8KU70",
              "HO.PA": "529900FNDVTQJOVVPZ19", "MC.PA": "IOG4E947OATN0KJYSD45", "VIE.PA": "969500LENY69X51OOT31",
              "BN.PA": "969500KMUQ2B6CBAF162"}
RIVAL_LINES = {"AMD": {"dep_amort": ("OtherDepreciationAndAmortization", "AdjustmentForAmortization")},   # lines of the filing added up
               "NOVN.SW": {"revenue": ("RevenueFromSaleOfGoods", "OtherRevenue"), "ar": ("CurrentTradeReceivables",),
                           # Novartis 2025: « Borrowings » = 28,729 with the part due within a year (794); its own net debt, 21,947 M$, confirms the total
                           "lt_debt": ("Borrowings", "-CurrentPortionOfLongtermBorrowings"), "st_debt": ("OtherCurrentFinancialLiabilities",)}}
# Lines that a rival files under a tag of its own, or under a standard tag the engine does not know (checked in the 2025 report).
# A tuple = published lines added up. Rolls-Royce files borrowings and leases as one line: the leases are in, the tag says so.
ESEF_CUSTOM_CONCEPTS.update({
    "RR.L": {"st_debt": ["rollsroyceholdings:CurrentBorrowingsAndLeaseLiabilities"],
             "lt_debt": ["rollsroyceholdings:NoncurrentBorrowingsAndLeaseLiabilities"],
             "dep_amort": [("rollsroyceholdings:AdjustmentsForDepreciationAndImpairmentOfPropertyPlantAndEquipment",
                            "rollsroyceholdings:AdjustmentsForDepreciationAndImpairmentOfRightOfUseAssets",
                            "rollsroyceholdings:AdjustmentsForAmortisationAndImpairmentOfIntangibleAssets")]},
    "BA.L": {"capex": ["baesystemsplc:PurchaseOfPropertyPlantAndEquipmentAndInvestmentPropertyClassifiedAsInvestingActivities"],
             "dep_amort": ["ifrs-full:AdjustmentsForDepreciationAndAmortisationExpenseAndImpairmentLossReversalOfImpairmentLoss"
                           "RecognisedInProfitOrLoss"]},
    # Shell: the line « Capital expenditure » of the cash flow (18,947 M$ in 2025), without the purchases of shares in other companies
    "SHEL": {"capex": ["ifrs-full:PurchaseOfOtherLongtermAssetsClassifiedAsInvestingActivities"],
             "eps_diluted": ["ifrs-full:DilutedEarningsLossPerShareFromContinuingOperations"]},
    # Thales tags no line « income before tax »: net income of continuing operations plus its income tax, both filed
    "HO.PA": {"pretax_income": [("ifrs-full:ProfitLossFromContinuingOperations", "ifrs-full:IncomeTaxExpenseContinuingOperations")],
              "interest_expense": ["tha:InteretsFinanciersRelatifsALaDetteBrute"], "ar": ["tha:ClientsEtAutresCreancesCourantes"],
              "inventory": ["tha:StocksEnCoursEtCoutsDExecutionDesContrats"], "ap": ["tha:FournisseursEtAutresDettesCourantes"]},
    # LVMH, Veolia, Danone (checked in the 2024 report): ready for their 2025 report, and to compare the debt of Yahoo with the filing
    "MC.PA": {"ebit": ["LVM:ProfitLossFromOperatingActivitiesAfterShareOfProfitLossOfAssociatesAndJointVentures"],
              "pretax_income": [("ifrs-full:ProfitLoss", "ifrs-full:IncomeTaxExpenseContinuingOperations")],
              "capex": ["LVM:OperatingInvestmentsClassifiedAsInvestingActivities"]},
    "VIE.PA": {"capex": ["veolia:InvestissementsIndustrielsNetsDeSubvention"], "lt_debt": ["veolia:DettesFinancieresNonCourantes"],
               "st_debt": ["veolia:DettesFinancieresCourantes"]},
    "BN.PA": {"pretax_income": ["dan:ProfitLossBeforeTaxBeforeShareOfProfitLossOfAssociatesAccountedForUsingEquityMethod"],
              "lt_debt": ["dan:LongTermBorrowingsAndNonCurrentLeaseLiabilities"],
              "st_debt": ["dan:CurrentBorrowingsAndCurrentPortionOfNonCurrentBorrowingsAndCurrentLeaseLiabilities"],
              "dep_amort": ["ifrs-full:AdjustmentsForDepreciationAndAmortisationExpenseAndImpairmentLossReversalOfImpairmentLoss"
                            "RecognisedInProfitOrLoss"]}})
RIVAL_YAHOO = {"005930.KS": "Korea: the DART register requires an API key",
               "6506.T": "Japan: EDINET requires an API key", "5938.T": "Japan: EDINET requires an API key",
               "6301.T": "Japan: EDINET requires an API key", "1211.HK": "Hong Kong: reports published as PDF, no public XBRL feed",
               "ENR.DE": "Germany: ESEF report not indexed on filings.xbrl.org", "P911.DE": "Germany: ESEF report not indexed on filings.xbrl.org",
               "BAYN.DE": "Germany: ESEF report not indexed on filings.xbrl.org"}
# Rows of Yahoo to read for one company instead of the usual ones. BYD, 2025 report, note 32: 4,184,334 of long-term borrowings and
# 31,663 of bonds due within one year (thousand yuan) are missing from Yahoo's « Current Debt » (short-term borrowings only), 3.9 % of
# the debt. They are in the row that also counts 2,095,967 of leases: taken, its name says the leases are in.
# Operating income of the rivals: the line of the company's own report. Yahoo's « Operating Income » is rebuilt before special charges
# (Bayer 2025: +6,139 M€ against a loss before tax of 3,129; Siemens Energy 2026: 5,106 against 5,211 in its report). No such line → N/D.
YAHOO_ROWS = {t: {"ebit": ["Total Operating Income As Reported"]} for t in (*RIVAL_YAHOO, *RIVAL_ESEF)}
YAHOO_ROWS["1211.HK"]["st_debt"] = ["Current Debt And Capital Lease Obligation"]
# Holes checked by hand in the report itself: {ticker: {series: cause}}. Written on the page in place of the general sentence.
RIVAL_GAPS = {
    "P911.DE": {"capex": "Yahoo Finance, the only source a program can read for Porsche AG, gives no capital expenditure for the last fiscal year"},
    "BAYN.DE": {"ebit": "Yahoo Finance, the only source a program can read for Bayer, gives no operating income as reported, only one of its "
                        "own before special charges"}}
# Reports whose debt lines count the leases without saying so in the name of the tag (read from the filing only). Shell 2025, note 21: 75,643 M$ of debt, of which
# 28,933 of leases; Thales: the same total as Yahoo with leases. The part without leases is only in a table of text, not in a tag.
RIVAL_LEASES_IN_DEBT = ("SHEL", "HO.PA", "VIE.PA")
# Gaps with the second source that were looked at in the report: {ticker: {field: cause}}. Any other gap above CROSS_CHECK_TOL holds
# back the figures built on that field: an empty value rather than a doubtful one.
RIVAL_GAPS_EXPLAINED = {
    "RR.L": {"cash": "annual report 2025, note 18: 6,244 M£ on the balance sheet, of which 210 not available for general use, which Yahoo leaves out"}}
# Debt lines that the report itself shows to be absent, checked by hand: {ticker: ("st_debt",)}. Anything else not found is N/D.
RIVAL_NO_DEBT_LINE = {}
RIVAL_TICKERS = list(RIVAL_SEC) + list(RIVAL_YAHOO) + list(RIVAL_ESEF)   # the slowest source last
RIVAL_DIR = os.path.join(OUTPUT_DIR, "rivals")
RIVAL_MAP_SCHEMA_VERSION = "1.0"
RIVAL_TIME_BUDGET_S = 900        # no new rival is started after this; the whole step is cut at 1.5 times this
# One look-up for the engine, whoever the company is
ALL_ESEF_ENTITIES = {**ESEF_ENTITIES, **RIVAL_ESEF}
ALL_YAHOO_STATEMENTS = {**YAHOO_STATEMENTS_TICKERS, **RIVAL_YAHOO}

# Garde-fous du plan §7 (publié dans chaque JSON et sur la page)
DISCLAIMER = ("Informational only, not investment advice. SAINHE publishes measurements and flags "
              "computed from public filings; it does not recommend buying or selling any security.")
# Comptes annuels plus vieux que ça → stale_financials = true (10-K/ESEF uniquement, pas de TTM)
STALE_FINANCIALS_MONTHS = 15

# Tickers de validation Phase 1 (.txt §8 / prompt)
TEST_TICKERS = ["AAPL", "MSFT", "KO", "JPM", "XOM"]

# ---------------------------------------------------------------- Seuils flags (.txt Couche 2/3)
GOODWILL_RED_FLAG_PCT_ASSETS = 0.30
GOODWILL_COMPOSITE_PCT_ASSETS = 0.50
ROIC_DECLINE_YEARS = 3
SBC_FCF_FLAG = 0.15
LEASE_HEAVY_PCT_LIABILITIES = 0.20
ADJUSTED_NI_GAP_FLAG = 0.10
REVERSE_DCF_IMPLIED_G_FLAG = 0.15
ANALYST_MIN_OPINIONS = 5
DISPERSION_HIGH_RATIO = 1.5
DISPERSION_LOW_RATIO = 0.8

# Altman Z
ALTMAN_DISTRESS = 1.81
ALTMAN_SAFE = 2.99
# Beneish M
BENEISH_MANIPULATION = -1.78
# Hypercroissance : le modèle (calibré sur des entreprises matures) sur-réagit à SGI
# (croissance des ventes). Au-delà, le flag "manipulation" est NON CONCLUANT (ex. NVDA).
BENEISH_HYPERGROWTH_SGI = 1.5

# Buffett
LT_DEBT_PAYBACK_MAX_YEARS = 4
ROE_AVG_MIN = 0.20
ROE_FLOOR_MIN = 0.15
RETAINED_EARNINGS_TEST_WINDOW = 5
RETAINED_EARNINGS_TEST_MIN = 1.0

# ---------------------------------------------------------------- Valorisation
WACC_SENSITIVITY_BPS = 0.01
RE_HORIZON_YEARS = 5
TERMINAL_G_KE_GAP = 0.02     # croissance perpétuelle ≤ min(Rf, ke − 2 pts) (voir valuation.terminal_g_cap)
SENSITIVITY_NOPAT_PCTL = (10, 25, 50, 75, 90)
SENSITIVITY_G_FACTORS = (0.5, 0.75, 1.0, 1.25, 1.5)
SENSITIVITY_G_SHARES_OF_CAP = (0.0, 0.25, 0.5, 0.75, 1.0)   # axe g de bloc_H : fractions du plafond terminal

# Macro : Rf live = taux souverain 10 ans DE LA DEVISE DES COMPTES, publié par le module Macro
# SAINHE (compute/market_inputs.py). Avant le 21 nov. 2026 : US 10Y pour toutes les sociétés
# → WACC des sociétés en EUR / TWD gonflé (flux en EUR actualisés à un taux en USD).
# Devise sans taux publié (TWD : aucune source gratuite de rendement de marché, l'OpenAPI TPEx
# ne donne que les coupons d'émission) → substitut US 10Y SIGNALÉ (flag rf_currency_proxy).
# DEFAULT_RISK_FREE = tests sans réseau seulement ; tableau de bord illisible → arrêt (24 déc. 2026), les chiffres de la veille restent.
MACRO_JSON_URL = "https://sainhe.pages.dev/data/macro.json"
RF_FIELD_BY_CURRENCY = {"USD": "us_10y", "EUR": "bund_10y", "GBP": "uk_10y",
                        "JPY": "jgb_10y", "CNY": "cgb_10y"}
# Devises sans champ dans macro.json : taux longs OCDE publiés par FRED (CSV public, sans clé,
# mensuel, ~1 mois de décalage). CHF : la BNS ne publie plus son cube rendoblim depuis juil. 2025.
RF_FRED_SERIES_BY_CURRENCY = {"CHF": "IRLTLT01CHM156N", "KRW": "IRLTLT01KRM156N", "SEK": "IRLTLT01SEM156N",
                              "NOK": "IRLTLT01NOM156N", "DKK": "IRLTLT01DKM156N", "AUD": "IRLTLT01AUM156N",
                              "CAD": "IRLTLT01CAM156N"}
FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
FRED_RETRY_PAUSES = (0, 10, 30, 60)    # seconds before each try: FRED refuses bursts; macro.json too
# Devises ancrées au dollar : le US 10Y est un substitut défendable (signalé comme tel)
RF_USD_PEGS = {"SAR": "riyal pegged to the dollar at 3.75", "HKD": "Hong Kong dollar pegged to the dollar",
               "AED": "dirham pegged to the dollar"}
# Parités officielles : le Dashboard (scripts/fetch_fx.py FX_PEGS) et Stock Analysis affichent le même
# taux. Yahoo SARUSD=X cotait 3,632 riyals par dollar le 29 nov. 2026, 3 % à côté de la parité 3,75.
FX_FIXED_PEGS = {"SAR": 3.75}   # unités par 1 USD
# Devise sans taux publié ET non ancrée (KZT, TWD) : le US 10Y seul actualiserait des tenges au taux du
# dollar (KAP.IL : +35 % d'EPV par simple décalage de devise). Parité de Fisher, convention Damodaran :
# rf_local = (1 + rf_USD) × (1 + inflation_locale) / (1 + inflation_US) − 1, inflation RÉALISÉE (FMI WEO,
# moyenne des RF_INFLATION_YEARS derniers exercices clos, pas les projections). Signalé (rf_currency_proxy).
IMF_INFLATION_URL = "https://www.imf.org/external/datamapper/api/v1/PCPIPCH"
IMF_COUNTRY_BY_CURRENCY = {"USD": "USA", "KZT": "KAZ", "TWD": "TWN"}
RF_INFLATION_YEARS = 3
DEFAULT_RISK_FREE = 0.042
DISPLAY_CURRENCIES = ("USD", "EUR", "CHF", "HKD")   # sélecteur de l'en-tête du site

# Valeurs NON SIGNIFICATIVES (« n/m ») — SGR = ROIC × taux de réinvestissement net, avec
# réinvestissement = (CapEx − D&A + ΔBFR) / NOPAT. La formule cesse de mesurer une croissance :
#  - réinvestissement < SGR_NM_RR_MIN (0) : CapEx sous les amortissements et/ou BFR libéré
#    → la croissance n'est pas financée par le réinvestissement (AAPL, ASML, RACE) ;
#  - réinvestissement > SGR_NM_RR_MAX (1) : on réinvestit plus que le résultat d'exploitation
#    après impôt → croissance financée de l'extérieur, pas « soutenable » par définition ;
#  - capital investi (fonds propres + dette nette) < IC_NM_MIN_SHARE_OF_ASSETS (10 %) de l'actif
#    total, ou ≤ 0 : le dénominateur du ROIC est quasi nul (trésorerie nette, avances clients)
#    → ROIC et SGR sont des artefacts (GEV : 4 % de l'actif, ROIC 90 %, SGR 146 %).
# La valeur calculée reste publiée (traçabilité) ; c'est son statut qui passe à « n/m ».
# Taux d'impôt effectif = impôt / résultat avant impôt. Hors de [0 %, 60 %] (crédit d'impôt,
# reprise de provisions, perte avant impôt) il ne mesure plus la fiscalité courante : on prend la
# MÉDIANE des exercices « normaux » parmi les TAX_RATE_MEDIAN_YEARS précédents (au moins
# TAX_RATE_MIN_YEARS), tirée des mêmes dépôts — sinon N/D. GEV 2025 : −72,5 % brut.
TAX_RATE_VALID_RANGE = (0.0, 0.6)   # borne haute 60 % : fiscalité pétrolière saoudienne ≈ 50 % (Aramco)
TAX_RATE_MEDIAN_YEARS = 5
TAX_RATE_MIN_YEARS = 2
# Dernier recours, toujours tiré du MÊME dépôt : impôt payé en trésorerie / résultat avant impôt
# de l'exercice (IncomeTaxesPaidNet). GEV 2025 : 830 M$ / 2 828 M$ = 29,3 % (le taux comptable de
# −72,5 % vient d'une reprise de provision sur impôts différés). Jamais de taux légal.
TAX_RATE_CASH_FALLBACK = True
# EBIT non publié pour les derniers exercices d'une société qui le publiait (proxy tracé, signalé).
# Deere : OperatingIncomeLoss absent du 10-K 2025 ; résultat avant impôt = proxy prudent
# (historique 2008-2024 : OperatingIncomeLoss / résultat avant impôt entre 0,98 et 1,20).
EBIT_GAP_PROXY = {"DE": "pretax_income"}
# Champ manquant dans le dépôt primaire pour TOUS les exercices → repris de Yahoo seulement si la
# valeur concorde avec EBITDA − EBIT de Yahoo (± SECONDARY_FILL_TOL). Hermès : D&A non balisé en ESEF.
SECONDARY_FILL_FIELDS = ("dep_amort",)
SECONDARY_FILL_TOL = 0.05

SGR_NM_RR_MIN = 0.0
SGR_NM_RR_MAX = 1.0
IC_NM_MIN_SHARE_OF_ASSETS = 0.10

# Contrôle qualité : écart toléré entre le chiffre XBRL et la seconde source (arrondis,
# reclassements mineurs) — quality_check.py
CROSS_CHECK_TOL = 0.03
# Contrôles de cohérence (coherence.py) : identités comptables sur les COHERENCE_YEARS derniers exercices.
# balance_sheet 10 % : intérêts minoritaires et éléments « mezzanine » hors passif/capitaux propres.
COHERENCE_YEARS = 3
COHERENCE_TOL = {"balance_sheet": 0.10, "gross_profit": 0.02, "eps": 0.05}
DEFAULT_ERP = 0.050          # repli seulement : convention 5 % si la source ci-dessous est injoignable
# Prime de risque actions : ERP implicite mensuelle de Damodaran (NYU Stern), colonne « ERP (T12m) »
# — flux de trésorerie aux actionnaires des 12 derniers mois du S&P 500, début de mois. Une seule
# prime « marché mature » pour toutes les devises (pas encore de prime de risque pays).
ERP_SOURCE_URL = "https://pages.stern.nyu.edu/~adamodar/pc/implprem/ERPbymonth.xlsx"
ERP_SOURCE_NAME = "Damodaran implied ERP (trailing 12-month cash yield, S&P 500)"
DEFAULT_BETA = 1.0
# Bêta mesuré par SAINHE (22 nov. 2026) : rendements HEBDOMADAIRES en USD sur BETA_YEARS ans contre
# l'ETF MSCI World (URTH). Avant : bêta Yahoo, mesuré contre le S&P 500 — incohérent pour Roche,
# Fanuc ou Aramco. Moins de BETA_MIN_WEEKS semaines communes → bêta Yahoo (signalé), sinon défaut.
BETA_BENCHMARK = "URTH"
BETA_BENCHMARK_NAME = "MSCI World (iShares URTH ETF)"
BETA_YEARS = 5
BETA_MIN_WEEKS = 104
BLUME_WEIGHT = 0.67          # beta ajusté = 0,67·β_brut + 0,33

# Opérations sur titres postérieures au dernier 10-K (splits / spin-offs, yfinance) :
# ratio ≈ entier → actions ajustées ; sinon (spin-off) → valorisation N/D + flag.
SPLIT_INTEGER_TOLERANCE = 0.01

# CIK de repli quand la table SEC pointe vers une nouvelle entité sans historique 10-K
# (ex. XOM → "ExxonMobil Holdings Corp" CIK 2115436, historique sous Exxon Mobil Corp 34088).
CIK_FALLBACK = {"XOM": 34088}
# Filings listed, accounts not analysed yet: SpaceX files 10-Qs since August 2026, no 10-K before 2027.
FILINGS_ONLY = ["SPCX"]
# Stakes named in a filing: read by hand, one line each, checked against the document (23 Dec 2026).
_ANT = {"in_company": "Anthropic", "by": "Anthropic, prospectus 424B4", "as_of": "2026-11-19",
        "url": "https://www.sec.gov/Archives/edgar/data/2130357/000162828026074944/anthropicpbc-424b4.htm"}
NAMED_STAKES = [
    {"holder": "Amazon", "ticker": "AMZN", "says": "14.6% of the outstanding capital stock right after the listing (1,936,452,353 shares)", **_ANT},
    {"holder": "Alphabet (Google LLC)", "ticker": "GOOGL", "says": "13.4% of the outstanding capital stock right after the listing (1,774,959,745 shares)", **_ANT},
    {"holder": "NVIDIA", "ticker": "NVDA", "says": "agreed to buy 120,481,927 shares, about USD 10.0 billion", **_ANT},
    {"holder": "AMD", "ticker": "AMD", "says": "agreed to buy 30,120,481 shares, about USD 2.5 billion", **_ANT},
    {"holder": "Microsoft", "ticker": "MSFT", "says": "agreed to buy 12,048,192 shares, about USD 1.0 billion", **_ANT},
    {"holder": "TSMC (TSMC Partners, Ltd.)", "ticker": "TSM", "says": "agreed to buy 6,024,096 shares, about USD 500 million", **_ANT},
    {"holder": "Amazon", "ticker": "AMZN", "in_company": "OpenAI", "says": "USD 50.0 billion of Series C preferred stock, percentage not published", "by": "Amazon, quarterly report 10-Q", "as_of": "2026-09-30",
     "url": "https://www.sec.gov/Archives/edgar/data/1018724/000101872426000040/amzn-20260930.htm"},
    {"holder": "Microsoft", "ticker": "MSFT", "in_company": "OpenAI", "says": "approximately 24% on an as-converted basis", "by": "Microsoft, quarterly report 10-Q", "as_of": "2026-09-30",
     "url": "https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm"},
]

# ---------------------------------------------------------------- Biais de devise (30 nov. 2026)
# Le WACC est bâti sur le taux sans risque de la devise des COMPTES (cohérent pour chaque société).
# En coupe transversale, un taux bas (CHF 0,5 %) gonfle mécaniquement l'EPV (multiple 1/WACC) : la vue
# « taux commun » remplace ce taux par celui de la devise de référence de la prime de risque (l'ERP de
# Damodaran est mesurée sur le S&P 500 contre le 10 ans américain), relu à chaque exécution.
COMMON_RF_CURRENCY = "USD"
# Flag currency_rate_gap : taux sans risque de la devise des comptes à au moins 1 pt du taux commun.
# 1 pt d'écart déplace la valeur sans croissance d'environ 15 % pour un WACC de 7 % (1/0,07 vs 1/0,08).
CURRENCY_RATE_GAP = 0.01
# Contrat publié de valuation_map.json (version + journal des changements de champs)
VALUATION_MAP_SCHEMA_VERSION = "2.0"

# Peers
PEER_MARKET_CAP_BUCKETS = [(0, 2e9), (2e9, 10e9), (10e9, 200e9), (200e9, float("inf"))]

# ── Next results of the companies (data/stock/results.json) ──────────────────
# Company sites whose events list is read every day. The date appears here the day the company publishes it.
RESULTS_FEEDS = {"AAPL": "investor.apple.com", "GOOGL": "abc.xyz", "AMZN": "ir.aboutamazon.com", "NVDA": "investor.nvidia.com", "CAT": "investors.caterpillar.com", "ZTS": "investor.zoetis.com",
                 "DE": "investor.deere.com", "ECL": "investor.ecolab.com"}
# Dates copied by hand from the company's own page or filing, with the day they were read. A company that moves a date must be read again.
def _dates(ticker, by, url, *rows, read_on="2026-12-24"):
    return [{"ticker": ticker, "date": d, "what": w, "by": by, "url": url, "read_on": read_on} for d, w in rows]


RESULTS_DATES = [
    *_dates("TSM", "TSMC, financial calendar", "https://investor.tsmc.com/english/financial-calendar", ("2027-01-14", "Q4 2026 results")),
    *_dates("GEBN.SW", "Geberit, annual report 2025", "https://reports.geberit.com/annual-report/2025/business-report/geberit-share-information.html",
            ("2027-01-14", "First information on 2026"), ("2027-03-10", "Full-year 2026 results"), ("2027-05-11", "Q1 2027 report"), ("2027-08-19", "Half-year 2027 report"), ("2027-11-04", "Q3 2027 report")),
    *_dates("GEV", "GE Vernova, investor events", "https://www.gevernova.com/investors/events", ("2027-01-27", "Q4 2026 results")),
    *_dates("ASML", "ASML, interim report filed at the SEC", "https://www.sec.gov/Archives/edgar/data/937966/000162828026048235/statutoryinterimreport20.htm",
            ("2027-01-27", "Q4 and full-year 2026 results"), ("2027-04-28", "Q1 2027 results")),
    *_dates("ROP.SW", "Roche, investor events", "https://www.roche.com/investors",
            ("2027-01-28", "Full-year 2026 results"), ("2027-04-22", "Q1 2027 sales"), ("2027-07-22", "Half-year 2027 results"), ("2027-10-21", "Q3 2027 sales")),
    *_dates("SAF.PA", "Safran, press release filed at the AMF", "https://echanges.dila.gouv.fr/OPENDATA/AMF/ECO/2026/10/FCECO083540_20261023.pdf",
            ("2027-02-09", "Full-year 2026 results"), ("2027-04-23", "Q1 2027 revenue"), ("2027-07-28", "Half-year 2027 results"), ("2027-10-21", "Q3 2027 revenue")),
    *_dates("RMS.PA", "Hermès, investors' calendar", "https://finance.hermes.com/en/calendar/", ("2027-02-12", "Full-year 2026 results"), ("2027-04-22", "Q1 2027 revenue")),
    *_dates("DE", "Deere, presentation filed at the SEC", "https://www.sec.gov/Archives/edgar/data/315189/000110465926131741/de-ex99d2.htm", ("2027-02-18", "Q1 2027 results (November to January)")),
    # nestle.com refuses automatic readers: its pages were read through a search engine, two searches gave the same four dates
    *_dates("NESN.SW", "Nestlé, investor events", "https://www.nestle.com/investors/events",
            ("2027-02-18", "Full-year 2026 results"), ("2027-04-22", "Q1 2027 sales"), ("2027-07-28", "Half-year 2027 results"), ("2027-10-21", "Nine-month 2027 sales")),
    *_dates("LDO.MI", "Leonardo, financial calendar", "https://www.leonardo.com/en/investors/financial-calendar",
            ("2027-03-03", "Full-year 2026 results"), ("2027-05-04", "Q1 2027 results"), ("2027-07-28", "Half-year 2027 results"), ("2027-11-02", "Nine-month 2027 results")),
    *_dates("RHM.DE", "Rheinmetall, financial calendar", "https://www.rheinmetall.com/en/investor-relations/calendar-and-events/financial-calendar",
            ("2027-03-11", "Full-year 2026 report"), ("2027-05-05", "Q1 2027 results"), ("2027-08-05", "Q2 2027 results"), ("2027-11-04", "Q3 2027 results")),
]
# Why there is no date (read on 24 Dec 2026)
_NOT_OUT, _NO_SITE = "its page lists no date yet", "no date in its SEC filings since October; its site does not answer our reader"
RESULTS_NOT_YET = {
    "MSFT": (_NOT_OUT, "https://www.microsoft.com/en-us/investor/events/default"), "KO": (_NOT_OUT, "https://investors.coca-colacompany.com/news-events/events"),
    "XOM": (_NOT_OUT, "https://investor.exxonmobil.com/news-events/ir-calendar"), "RACE": ("its 2027 calendar is not out", "https://www.ferrari.com/en-EN/corporate/financial-corporate-calendar"),
    "TSLA": (_NO_SITE, "https://ir.tesla.com/"), "LMT": (_NO_SITE, "https://investors.lockheedmartin.com/"), "ISRG": (_NO_SITE, "https://isrg.intuitive.com/"), "CTVA": (_NO_SITE, "https://investors.corteva.com/"),
    "ANT": ("no date in its SEC filings", "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=2130357"), "SPCX": ("no date in its SEC filings", "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=1181412"),
    "KAP.IL": ("its last update gives no date", "https://www.kazatomprom.kz/en/investors"), "6954.T": ("no date found on its site", "https://www.fanuc.co.jp/en/ir/announce/"),
    "2222.SR": ("its calendar page shows no date", "https://www.aramco.com/en/investors/shareholder-information/financial-calendar"),
    "600111.SS": ("not looked up: no official calendar read", "https://english.sse.com.cn/"), "GAZP": ("not looked up: no official calendar read", "https://www.gazprom.com/investors/"),
}
