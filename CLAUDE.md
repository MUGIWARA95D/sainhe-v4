# SAINHE v3 — consignes pour Claude

Dashboard d'aide à la décision d'investissement (sainhe.com / sainhe.pages.dev).
Outil d'**analyse**, jamais de conseil : on mesure et on signale, on ne recommande pas.

## Règles non négociables

1. **Zéro LLM dans le pipeline.** Aucun appel d'API d'IA dans le code produit. Tout est déterministe.
2. **Zéro prédiction.** Pas de DCF prévisionnel, pas d'objectif de cours maison, pas de « buy/sell ».
   Seuls éléments tournés vers le futur autorisés : DCF inverse (croissance implicite), SGR,
   plage de confiance historique, consensus analystes (externe).
3. **Données gratuites uniquement** : SEC EDGAR direct, yfinance, FRED, ECB SDW, stooq, multpl, RSS.
   Pas d'API payante (pas de Financial Datasets MCP).
4. **Traçabilité** : chaque chiffre porte sa source (tag XBRL, date du filing, URL). Donnée absente →
   `"N/D"`, jamais d'interpolation ni d'imputation silencieuse.
5. **Aucune valeur magique** : tous les seuils (1.81, 2.99, −1.78, 15 %, 20 %, 50 %, 100 bps…) vivent dans `config.py`.
6. **EDGAR** : en-tête `User-Agent` obligatoire, 10 requêtes/s maximum. L'email de contact vient de
   `EDGAR_CONTACT_EMAIL` (`.env` local ou secret GitHub) — **jamais écrit dans le code** : le dépôt est public.
7. Disclaimer « Informational only, not investment advice » sur toute page d'analyse.

## Architecture

```
scripts/fetch_*.py ──► SQLite (sainhe.db, synchronisée sur Google Drive via scripts/gdrive_sync.py)
scripts/calc.py        indicateurs (DMA, MFI, OBV, momentum)
boxes/*.py             un module par bloc : render(con) -> {meta, data}
render_html.py         Jinja2 -> HTML statique + couche JSON (output/data/*.json)
schema.py              contrat de la couche JSON (unités + seuils)
templates/             HTML/CSS/JS (Chart.js) ; stock-analysis.html derrière le flag STOCK_ANALYSIS_LIVE
  partials/stock/      page Stock Analysis phase 1 (_sa_style, _sa_sections, _sa_js) — preview seulement
sainhe_backend/        Stock Analysis + Portfolio Sim (edgar/, esef/, compute/, portfolio/, output/, tests/)
  pipeline.py          --coverage : US 10-K + ADR 20-F (EDGAR) + Europe ESEF (filings.xbrl.org) → data/stock/
  portfolio_runner.py  Labo → data/stock/lab_data.json ; rapport USD → portfolio_report_USD.json
  quality_check.py     recoupement XBRL vs yfinance, régressions N/D, fraîcheur → data/stock/quality_report.json
data/stock/            JSON versionnés (git = historique des analyses) ; publiés UNIQUEMENT en preview
.github/workflows/sainhe.yml          pipeline -> Cloudflare Pages, un rendu et une publication par passage (26 déc. 2026)
.github/workflows/stock-analysis.yml  (sur main) prix chaque jour ouvré 22:45 UTC (cache EDGAR/ESEF relu, TTL 120 j) ;
                                     dépôts rafraîchis 5 mars, 15 mai/août/nov 05:30 UTC (TTL 1 j) ou dispatch « filings » ;
                                     tests → backend → qualité → commit dev → redéploiement → issue si anomalies
                                     ET issue « exécution en échec » si une étape échoue (fermée au run suivant réussi)
.github/workflows/keepalive.yml       garde-fou quotidien (sur main) : réactive les workflows, alerte si Dashboard > 48 h
                                     OU Stock Analysis (valuation_map.as_of) > 4 jours
```

`render_html.py` copie `data/stock` dans `output/data/stock` si `STOCK_ANALYSIS_LIVE=true` et **supprime**
ce dossier sinon (sans ce nettoyage, les JSON d'un rendu avec le flag partaient avec un rendu sans — fuite du 14 juin).
Le rendu « dev preview » de `sainhe.yml`, identique à la production depuis le 22 nov., n'existe plus (26 déc. 2026).

Branches : `main` = branche par défaut (les `schedule` GitHub ne tournent que depuis main, avec le
`sainhe.yml` de main, qui fait un checkout du code de `dev`) ; `dev` = branche de travail, un push déploie.
Dépôt GitHub : `MUGIWARA95D/sainhe-v4` (ex `SAINHE-v3`, l'ancienne URL redirige).
La vraie base `sainhe.db` est sur Google Drive (téléchargée par la CI) ; la copie locale peut être vide.

Un bloc = une seule fonction `render(con)` qui alimente à la fois le HTML et le JSON : ne jamais dupliquer un calcul.

**Registre de faits, API et MCP (29 nov. 2026).** `facts.py` (appelé par `render_html.render()` avant
`ai_layer.build`) écrit `output/data/facts/` : 1 fait = id, value, unit, display, as_of, source (+ method,
currency, listing, XBRL). Règle : un id = une valeur ; même concept à deux dates / deux cotations / deux
sources = deux ids (`rate.USD.10y.latest` vs `…at_valuation`, `company.ASML.price.watchlist` vs `…price.valuation`).
**Porte de cohérence** : même fait, même date, même source, deux valeurs → `FactConflict`, le rendu échoue,
rien n'est déployé (`FACTS_GATE=warn` pour publier quand même). Les écarts de date, de cotation et de source
sont journalisés et publiés dans `manifest.json` (`consistency`). Unités : `fraction` (0,061 = 6,1 %) vs
`percent` (4,94 = 4,94 %) ; dans `/data/*.json`, les rendements des collections sont des fractions
(`schema.py` les étiquetait « pct » à tort jusqu'au 29 nov.). Termes : `glossary.py` (formule du code ;
la changer si la méthode change). `ai_layer.fact_sheets` → `/stock/{TICKER}.md`, `/glossary.md`.
Edge : `functions/api/*`, `functions/mcp.js` → `edge/core.js` (Pages Functions, déployées par le même
`wrangler pages deploy output` lancé depuis la racine ; `_routes.json` limite les Functions à `/api*` et
`/mcp*`). Elles ne calculent rien : sélection + `stale` + disclaimer. Pas de séries de prix brutes. Tests :
`node tests_front/test_edge.mjs output` (CI, avant déploiement). Taux de change : Stock Analysis prend
désormais le taux de référence BCE (même source que le Dashboard), la parité officielle pour SAR
(`config.FX_FIXED_PEGS`), Yahoo pour le reste. Registre MCP : `server.json` (publication = connexion
GitHub de l'utilisateur, voir README).

## Commandes (Windows)

`python` n'est pas dans le PATH de cette machine (l'alias Microsoft Store intercepte la commande) :
utiliser le lanceur `py`, qui pointe sur Python 3.14. L'entrée 3.11 de `py` est cassée (exécutable supprimé).
La CI tourne en 3.11 : éviter la syntaxe propre à 3.12+.

```powershell
py -m pip install -r requirements.txt
py render_html.py      # build dans output/
py serve.py            # http://localhost:7723
```

Paquets Python (26 déc. 2026) : on modifie `requirements.in` (et `sainhe_backend/requirements.in`), jamais `requirements.txt`, qui fige
tous les paquets avec leur empreinte : `pip` refuse un fichier différent. Le refaire : la commande en tête de chaque `requirements.txt`.

Pour tout script qui affiche des caractères Unicode (✓, ≥, €) : `$env:PYTHONUTF8='1'`, sinon la console cp1252 plante.

## Chantier en cours : Stock Analysis + Portfolio Sim

- **Spécification (source de vérité)** : `G:\Mon Drive\PROJET SAINHE\sainhe reprise\SAINHE_stock_analysis_plan.txt`
  — en cas de conflit avec ce fichier ou un prompt, le plan gagne.
- **Backend dans `sainhe_backend/`**. Tests hermétiques (sans réseau, `SAINHE_RF_LIVE=0`) depuis `sainhe_backend/` :
  `py tests/test_pipeline.py` (133) et `py tests/test_full.py` (61, Portfolio Sim). `$env:PYTHONUTF8='1'` sous Windows.
  Lancer : `py pipeline.py --coverage`, `py portfolio_runner.py`, `py quality_check.py` (dans cet ordre).
  Dépendances : `sainhe_backend/requirements.txt` (scipy inclus). Email SEC : `EDGAR_CONTACT_EMAIL` (`.env` / secret).
- **Couverture (22 nov.) : 28 sociétés** (Coats retiré le 22 nov.). Primaire : 14 US (10-K) + ASML/TSM/RACE (20-F) + Hermès (ESEF).
  Secondaire Yahoo (`secondary/yahoo_statements.py`, `config.YAHOO_STATEMENTS_TICKERS`) : ROP/NESN/GEBN.SW
  (Suisse, pas d'ESEF), 6954.T (EDINET : clé API), 2222.SR, 600111.SS, KAP.IL, SAF.PA et RHM.DE (ESEF non indexé
  sur filings.xbrl.org) ; LDO.MI bascule automatiquement (ESEF incomplet : `pipeline.secondary_reason`).
  Secondaire = valeurs de l'agrégateur, gris sur la carte, pas de recoupement qualité. Hors périmètre (affichés avec la raison, `config.OUT_OF_SCOPE`) : GLD, BTC, ANT,
  SPCX (SpaceX, cotée Nasdaq le 2026-06-12, pas encore de 10-K), GAZP (Gazprom, comptes IFRS en PDF).
  Prix Gazprom : Bourse de Moscou (`moex.py`, `config.PRICE_SOURCES`), en roubles, sans dividendes.
  Depuis le 25 nov. 2026, iss.moex.com présente un certificat de la « Russian Trusted Root CA » (État russe),
  absente des magasins occidentaux → HTTPS refusé, GAZP figé (ERROR « MOEX indisponible » dans les logs, attendu).
  Décision de l'utilisateur (26 nov.) : laisser figé ; ni HTTP non chiffré, ni confiance ajoutée à ce certificat.
  companyfacts SEC en retard sur un dépôt (TSM 20-F 2025) → instance XBRL du dépôt lue (`edgar/instance.py`).
  Rf sans champ macro.json : FRED OCDE (CHF) ; devise ancrée au dollar (SAR) → US 10Y signalé.
  Impôt effectif hors [0 %, 60 %] → médiane des exercices normaux, sinon impôt payé en trésorerie / résultat
  avant impôt (même dépôt, GEV 2025), sinon N/D (`metrics.effective_tax`) ; jamais de taux légal.
  D&A non balisé dans le dépôt → repris de Yahoo seulement s'il concorde avec EBITDA − EBIT (`SECONDARY_FILL_FIELDS`,
  Hermès) ; EBIT non balisé les derniers exercices → proxy explicite par société (`EBIT_GAP_PROXY`, Deere : avant impôt).
  Éléments XBRL propres à une société (jamais dans companyfacts) : `config.CUSTOM_XBRL_TAGS`, lus dans les
  instances des 4 derniers rapports (Deere : dette LT). DCF inverse : FCF du dernier exercice ≤ 0 → médiane
  5 ans si positive (flag `fcf_basis_median`). Les tests n'écrivent plus dans un fichier suivi (tests/out/).
- **Devises (22 nov.)** : accountsCurrency (comptes, jamais convertis dans un calcul) = discountCurrency (Rf du WACC) ;
  displayCurrency (sélecteur) seulement pour les niveaux absolus, en second, avec taux/date/source (`valuation_map.fx`).
  Ratios et taux sans devise. Séries 10 ans jamais converties. ERP = Damodaran implicite mensuelle (`market_inputs.erp_info`).
  TTM des 10-Q (`edgar/ttm.py`) ; bêta hebdo 5 ans vs MSCI World (URTH). Front : calculs dans `_sa_calc.html`,
  testés par `node tests_front/test_calc.js` (CI). Contrôles de cohérence : `coherence.py`.
- **Devises** : prix ramené à la devise des COMPTES et à l'action ordinaire (`pipeline._pricing_context` :
  ASML/RACE EUR, TSM TWD + ADR ×5, COA.L pence→USD) ; devise dominante détectée par société (TSM : TWD
  prime sur la traduction de convenance USD). Parités fixes (SAR 3,75) plutôt que cotations Yahoo bruitées.
- **WACC par devise (21 nov.)** : Rf = 10 ans souverain de la devise des COMPTES (`config.RF_FIELD_BY_CURRENCY`,
  champs de macro.json) ; TWD sans source gratuite → US 10Y + flag `rf_currency_proxy`.
- **Dette nette** : dette + leases financiers − cash − placements CT (`metrics.net_debt_detail`) ; placements
  CT non publiés cette année → non déduits et signalés (asymétrie volontaire, sens prudent).
- **Valeurs n/m** : SGR/ROIC non significatifs (réinvestissement < 0 ou > 1, capital investi < 10 % de l'actif)
  → statut `n/m` + raison + flag ; seuils dans `sainhe_backend/config.py`, publiés dans `valuation_map.thresholds`.
- **Règles N/D du moteur** : composante de dette publiée d'autres années mais pas cette année → N/D (pas 0) ;
  Kd N/D → WACC all-equity ; impôt N/D → EPV N/D ; croissance perpétuelle ≤ min(Rf, ke − 2 pts) ;
  opération sur titres non entière après le dernier exercice (spin-off) → valorisation N/D + flag.
- **Fraîcheur** : `meta.stale_financials` si comptes > 15 mois (pas de TTM 10-Q à ce stade).
- **Portfolio Sim** : portefeuille actuel rejoué sans reconstitution (titres non encore cotés exclus, poids
  renormalisés, couverture publiée) ; stress tests 2008→2022 sur l'historique depuis 2007. Poids : équipondéré,
  ou `data/portfolio_weights.json` {"TICKER": poids} s'il existe.
- **Page publique (phase 1, 20 nov.)** : `templates/stock-analysis.html` inclut `partials/stock/_sa_*.html`
  UNIQUEMENT si `STOCK_ANALYSIS_LIVE=true` et valuation map présente (sinon « Coming soon »). 5 modules :
  carte Qualité × Prix (croissance implicite × années ROIC > WACC), simulateur « ce qu'il faut croire »
  (DCF inverse sur les curseurs de l'utilisateur, jamais une estimation SAINHE), tiroir des sources (formule,
  entrées, tag XBRL, lien du dépôt), Portfolio Lab (poids, ⇄ concurrent, objectif de devise synchronisé avec
  l'en-tête via l'événement `sainhe:currency` — le sélecteur local du Labo surcharge sans jamais changer
  la devise du site —, lien partageable `#lab=`), rejeu de 4 crises. Tout est
  calculé dans le navigateur depuis `data/stock/*_report.json` et `lab_data.json` (écrit par
  `portfolio_runner.export_lab_data` : rendements journaliers en 1e-5, change « USD pour 1 unité »).
- **Labo / Monte Carlo / crises (22 nov.)** : `lab_data.json` porte `LAB_CRISES` (pic→creux du S&P 500 :
  dot-com 2000-03-24→2002-10-09, GFC 2007-10-09→2009-03-09, Covid, 2022 ; `stress.SCENARIOS` reste pour le
  backend), `listed` et `bench` par crise (SPY tant qu'ACWI ne cote pas), `fx_provenance`, et `long_ref`
  (SPY depuis 1993, forme de la queue EVT). Change : Yahoo d'abord, FRED H.10 (DEXUSEU, DEXSZUS…) avant
  2004 et les jours manquants, jamais de bfill. Monte Carlo = bootstrap stationnaire (Politis-Romano,
  blocs moyens 21 j, graine 20261122) brut + « tail-adjusted » (GPD par PWM, Hosking-Wallis, sur les 5 %
  pires jours SPY standardisés, remis à la volatilité du portefeuille). Jamais « 0 % » : « none in 2,000
  paths ». Optimiseurs : fenêtre de calage ≠ fenêtre affichée (look-ahead) → ligne grise avant calage,
  stats de tête sur la fenêtre de calage. Turbulence Kritzman-Li par crise. Section 02 : ancrages du
  curseur (rf, croissance FCF 5 ans, prix, cible analystes inversée, SGR), « your view » en session et
  dans l'URL `#file=T&view=g=…`.
  Parité vérifiée avec le backend (vol 5 ans, max drawdown). Palette des graphiques validée (dataviz).
  Le site est en anglais : les libellés `COMPETITORS` (config.py racine) le sont aussi.
  L'ancienne interface du 14 juin (46a4550, b355862) n'a PAS été reprise.
- **Reste à faire** : parsing XML des Forms 4, univers de pairs SIC, TTM via 10-Q, matrice de sensibilité
  `bloc_H` dégénérée (axe g écrasé par le plafond de croissance terminale), statut FINMA avant mise en ligne.
  Reportés par l'utilisateur : avis juridique / FINMA / licence Yahoo ; prime de risque pays (CRP) ; audit
  des autres sections ; mise en ligne seulement après revue complète de la page.
- **Learn ↔ (i)** : chaque (i) pointe vers `/learn#lrn-{onglet}` (surligne le sujet) ou
  `#open-lrn-{onglet}--{ligne}` (ouvre l'onglet, surligne `#lrn-row-{ligne}`). Onglets Stock Analysis :
  `sa-overview`, `sa-map`, `sa-file`, `sa-lab`, `sa-mc`, `sa-crisis`, `sa-method`, `sa-data`. Le lien
  profond attend la fin de l'intro (qui remet le scroll à 0) et réessaie. Page Stock Analysis : notes et
  méthodes repliées dans `.sa-fold` (filet + chevron seul) ; légendes et mises en garde restent visibles.
- **Navigation par balayage** bloquée pendant la visite guidée et la feuille d'audit plein écran.
- **Moteur de balayage** (`_swipe_nav.html`) : ne réexécute que le code (les blocs JSON gardent type et id) ;
  les scripts d'une page DOIVENT être dans `<main>` (Stock Analysis : `_sa_calc` + `_sa_js` inclus dans main) ;
  `_sa_js` numérote ses visites (`window._saGen`) : les écouteurs d'une visite précédente se taisent.
- **Mise en ligne** : `STOCK_ANALYSIS_LIVE` du rendu production dans `sainhe.yml` sur dev ET main (les jobs
  planifiés lisent le fichier de main et redéploient sainhe.com plusieurs fois par jour).
- **Relecture avant mise en ligne** : tout push sur `dev` part sur sainhe.com. Pour faire relire l'utilisateur,
  pousser sur la branche `night` → https://night.sainhe.workers.dev (job deploy, étapes production sautées),
  puis, après son accord, `git merge night` dans dev et push. Les (i) « Read more » de Stock Analysis
  pointent vers `/learn#open-lrn-sa-…` (sujet ouvert directement).
- **Audit du 22 nov. 2026** (`G:\Mon Drive\PROJET SAINHE\AUDIT_SAINHE_2026-11-22.md`, hors dépôt) : 0 valeur inventée.
  Corrigé : Bund = Bundesbank (stooq renvoie une page HTML aux robots ; repli BCE AAA puis FRED, journalisés) ;
  prix de valorisation sur la cotation principale (`sainhe_backend/config.HOME_LISTING` : ASML.AS, RACE.MI,
  2330.TW ; ADR en repli) ; indices du Dashboard en points natifs (jamais convertis) ; « Earnings yield gap »
  au Dashboard ≠ ERP implicite Damodaran de Stock Analysis ; portefeuille limité à `config.WATCHLIST` ;
  brèves TV/radio filtrées (`news_filter.py`, motifs dans `config.NEWS_EXCLUDE_PATTERNS`).
  **Contrôle hebdomadaire** : `scripts/verify_live.py` (valeurs publiées vs FRED, BCE, Bundesbank, Damodaran,
  SEC, Yahoo) lancé par `verify-live.yml` sur main le lundi 07:30 UTC → issue en cas d'écart ou de source muette.
- **ETF sectoriels du Dashboard (26 nov.)** : `config.SECTOR_TICKERS` revu case par case (positions vérifiées sur Yahoo,
  relu par Gemini) — aucun doublon (un même ETF dans deux cases affichait le même chiffre comme deux régions),
  « — » plutôt qu'un faux comparable ; colonne ASIE = ETF sectoriels chinois (CSI/SSE, .SS/.SZ) + 1624.T (machines
  Japon) pour Industrials ; Luxury MONDE = GLUX.DE (luxe mondial, avec hôtels/croisières/Tesla, dit dans Learn).
  Devise d'un ETF = celle de sa place (`db_init._etf_devise`, suffixe .SS/.SZ/.T/.DE…), jamais celle de sa colonne ;
  place ambiguë (.L) → la devise détectée par `fetch_prices` (Yahoo) n'est plus écrasée (ISAG.L était converti en EUR).
- **Fenêtre du gros fetch (29 nov.)** : Nasdaq/NYSE Arca cotent 23 h/24 à partir du 6 déc. 2026 ; seule pause 20:00-21:00
  New York (01:00-02:00 UTC l'hiver, 00:00-01:00 l'été). `sainhe.yml` : job « Wait for the US market pause » (hors verrou,
  attend 20:00 NY, s'arrête si un autre run attend ou a déjà fait la pause), lancé par 3 créneaux (20:13, 22:13, 00:13 UTC)
  car GitHub démarre les schedules avec 1-7 h de retard ; `fetch_prices.py` reçoit FETCH_DEADLINE et raccourcit ses
  pauses pour finir avant 20:57 NY. Verrou base `sainhe-db` au niveau des jobs (jamais pendant l'attente).
- **Biais de devise et hygiène des données (30 nov. 2026)** : le WACC reste bâti sur le Rf de la devise des comptes
  (vue par défaut), mais en coupe transversale un taux bas (CHF 0,5 %) gonflait l'EPV (multiple 1/WACC : Nestlé +75 %).
  `report_builder.build_valuation_map` publie `common_rate` par ligne (Rf remplacé par le US 10Y, référence de l'ERP, dans ke ET kd ;
  β, dette, impôt inchangés) et le flag `currency_rate_gap` (|Rf − Rf commun| ≥ `config.CURRENCY_RATE_GAP`, ajouté aux rapports
  par `apply_universe_flags`). Front : bascule « Discount rate » = UN état partagé carte/table/comparaison/fiche (`applyRateView`
  échange les champs des lignes). KZT/TWD (sans taux publié, non ancrés) : US 10Y × (1+π local)/(1+π US), inflation RÉALISÉE FMI
  (`market_inputs.fisher_rf`). Schéma `valuation_map` 2.0 : `price`, `epv_vs_price_pct` (alias `prix`/`ecart_pct` pendant 2.x),
  bloc `units`, `changelog` ; `score` composite SUPPRIMÉ (règle : mesurer, jamais noter). Watchlist : Buy/Watch/Avoid →
  UPTREND/MIXED/DOWNTREND (états mesurés, jamais des actions). Pas de prime de risque pays (dit dans Method & limits).
- **Fiabilité (9 déc. 2026)** : un test du Labo (`tail graft: worst fall at least as deep`) affirmait sur les prix
  du jour une propriété que la méthode ne garantit pas (la queue greffée REMPLACE un jour extrême, parfois par
  un tirage plus doux) ; il a échoué dès que les prix ont bougé et bloqué Stock Analysis du 3 au 9 déc., sans
  alerte (l'étape d'alerte sortait en 0 quand la qualité n'avait pas tourné ; le garde-fou ne lisait que le
  Dashboard). Règle : un test n'affirme sur les données du jour que des INVARIANTS ; les propriétés
  statistiques se testent sur entrées synthétiques déterministes. Désormais : (1) toute exécution en échec
  ouvre une issue (job `alert` de sainhe.yml, étape d'alerte de stock-analysis.yml) ; (2) une boîte qui lève
  une exception arrête le rendu (`BOX_ERRORS=warn` pour publier quand même) au lieu de partir en ligne en
  encart d'erreur ; (3) `gdrive_sync.py upload` refuse une base dont `PRAGMA integrity_check` échoue, et
  `snapshot` (après le déploiement du job pipeline) conserve pour toujours une version Drive par semaine.
  Écartés après vérification du code (critiques d'un diagramme gitdiagram, généré par IA) : « aucun test »
  (faux : 130 + 61 + 223 + 43), nommage des boîtes (05/06 existent ; l'ordre vient de `BOX_REGISTRY`, pas du
  nom), orchestrateur absent (les workflows), couche d'accès aux données (le vrai risque — une boîte cassée
  publiée en silence — est couvert par (2)), noyau pur pour un backtest non planifié. Alertes testées sur
  de vrais échecs GitHub (branche jetable) : ouverture, commentaire sans doublon, fermeture au run réussi.
- **Yahoo a retiré ses lignes « Total Revenue » et « EBITDA » (début déc. 2026)** : (a) recoupement qualité du CA
  = « Total Revenue » sinon Gross Profit + Cost Of Revenue, JAMAIS « Operating Revenue » (Ferrari : 6 825 M€ contre
  7 146 au 20-F, faux écart) ; (b) les 10 sociétés « Yahoo » prennent « Operating Revenue » (= total pour elles au
  9 déc.), l'identité marge brute = CA − coût des ventes de `coherence.py` détecterait l'écart ; (c) D&A Hermès lu
  dans le rapport ESEF (élément propre, `config.ESEF_CUSTOM_CONCEPTS`, exercices 2022+, définition changée en 2023)
  au lieu de Yahoo, dont le contrôle « EBITDA − EBIT » était circulaire ; un champ refusé chez Yahoo est journalisé.
- **Dépôt nettoyé (9 déc. 2026)** : retirés `watch.py` (aperçu local périmé, port 8000 ; `serve.py` le remplace) et la
  dépendance `watchdog`, `pyproject.toml` + `sainhe.egg-info/` (métadonnées de paquet obsolètes, jamais utilisées :
  la CI installe `requirements.txt` avec `PYTHONPATH=.`), `sainhe_backend/tests/TESTCO_report_sample.json` (artefact
  de juin, les tests écrivent dans `tests/out/`). Arborescence à jour : README § Repository layout.
- **Base et code propres (25 déc. 2026)** : `tests/test_base_clean.py` interdit le retour du mort : réglage de `config.py` que personne ne lit, table
  sans lecteur, index qui répète un UNIQUE ou une PRIMARY KEY. « Mort » = aucun lecteur prouvé dans le code, les workflows et les boucles. Retirer une table
  ou des lignes demande aussi `gdrive_sync.REMOVED` ou `PURGED`, sinon la garde refuse l'envoi. `metrics` (résultats passés, tous recalculables depuis `prices`) n'existe
  plus : le MFI « 50d ago » est recalculé par `calc.calc_mfi_before`. `config.py` décide du nom, du type, de la région et de l'activité d'un ticker : `db_init.py` les
  remet à chaque passage (Kazatomprom, resté « Elbit Systems » et éteint, manquait au site depuis le 22 nov.). Les prix des titres retirés sont gardés : ils ne se retrouvent plus.
- NVIDIA : capex des exercices ≤ 2021 sous `nvda:PurchasesOfPropertyAndEquipmentAndIntangibleAssets`
  (lu dans 8 rapports annuels, pages d'index EDGAR archivées comprises).
- `ANT` (Anthropic, IPO 2026-11-19) : historique de prix très court → exclu de Portfolio Sim (< 400 jours) ;
  pas de 10-K avant 2027 → hors couverture Stock Analysis.

- **Contrat de contenu (19 déc. 2026)** : la refonte v4 ne doit perdre aucun contenu. `node tests_front/content_contract.mjs
  check [url|dossier]` ouvre les 4 pages dans Chrome et compare 3 122 éléments (textes, boutons, infobulles, liens, ancres,
  phrases des scripts) à `content_baseline.json` ; à lancer avant tout push du front. Retrait voulu : l'ajouter à
  `content_exceptions.json` (page, kind, item, raison, date de l'accord). `selftest output` abîme le site exprès (8 dégâts).
  Le Dashboard se contrôle sur la préversion : la base locale est vide. Nouvelle référence : `baseline https://sainhe.com`
  suivi d'anciens déploiements Cloudflare (même code, autres jours), qui révèlent ce qui n'est que donnée du jour.
- **Calendrier (24 déc. 2026)** : `sainhe_backend/official.py` écrit `data/calendar.json` (Fed, BEA, BLS sur leurs propres pages ; une source
  sans date à venir est nommée dans `not_read_today`) et `data/stock/results.json` (prochains résultats : agenda des sociétés lu chaque jour,
  `config.RESULTS_FEEDS`, sinon dates recopiées avec source et jour de lecture, `config.RESULTS_DATES` ; sans date → `RESULTS_NOT_YET`, jamais
  d'estimation). `calendar_feed.py` en fait `/calendar/{all,companies,institutions}.ics`, l'abonnement Apple (`webcal://`) et Google (`?cid=`).
  `RESULTS_DATES` est à relire à la main en janvier, avril, juillet et octobre.
- **High yield et comparaison (27 déc. 2026, choisis par l'utilisateur)** : aucun seuil ni couleur ni mot « stress » pour le high yield (« trop arbitraire ») ;
  la carte et Learn montrent le plus bas, la moyenne et le plus haut des trois dernières années (`data/high_yield.json`, écrit par `scripts/high_yield_past.py`,
  à relancer à la main avec `RESULTS_DATES` ; FRED ne publie plus que trois ans, la moyenne longue est N/D). La pastille Regime (`box_05`) n'utilise plus le high yield (28 déc.) : VIX et courbe seulement, N/D si l'un manque.
  Comparaison : tableau complet pour une société et son concurrent direct (`isPair`, paires de `COMPETITORS`) ; sinon deux mesures, croissance implicite et
  ROIC moins WACC, avec un avertissement (`acrossRows`).
- **Deux croissances implicites (24 déc. 2026)** : `last_quarters.py` ajoute à chaque ligne publiée de `valuation_map.json` la croissance implicite
  sur le flux des quatre derniers trimestres (`ttm.fcf_adj` du rapport ; même EV, même WACC). Calculée à la publication, jamais écrite dans
  `data/stock/`. Flux ≤ 0 ou pas de comptes trimestriels lus → N/D avec la raison. Taux sans risque : si `macro.json` est illisible, le backend
  s'arrête (les chiffres de la veille restent, une issue s'ouvre) ; `DEFAULT_RISK_FREE` ne sert plus qu'aux tests sans réseau.
- **Actualités et dates à venir (24 déc. 2026)** : une seule carte : la carte du monde du jour (`_news_map.html`, points de `news_region.PLACES`, données `box_news.map`) et ses
  titres, puis « Coming up » (`calendar_feed.agenda`), qui s'agrandit au clic en un mois de calendrier ; essayé avec 20 publications le même jour (`test_calendar.mjs`). `fetch_news.py` relit
  les dates avec les actualités (`official.py --dates`) et les garde dans `app_state` (clés `dates:…`) ; `calendar_feed.newest` prend le plus récent du fichier du
  dépôt ou de la base. Une source muette ne vide jamais la liste.
- **Région d'une nouvelle (24 déc. 2026)** : `news_region.py` la lit dans les lieux cités (titre, sinon résumé, sinon région du journal s'il porte `home` dans `RSS_SOURCES`,
  sinon World), jamais dans le journal : sur 69 titres du 24 déc., 27 étaient hors de leur région. Liste de mots fixe, à compléter quand un titre est mal rangé, avec
  un cas dans `tests/test_news_region.py`. Lue au rendu (`box_03_news.py`) : `news.region` en base n'est plus que la région du journal. Rythme : `news_due` dans `sainhe.yml`, 4 h.
- **Journaux (25 déc. 2026)** : au moins 5 par région, page économie du journal quand elle existe (`RSS_SOURCES`, avec `city`). Un journal donne au plus un titre
  sur trois d'une région (`NEWS_ONE_IN`, `box_03_news._balanced`) : ses plus récents restent, sans juger aucun mot (l'utilisateur refuse un filtre par mots). Ce qui est laissé de côté est compté
  dans `news.json` (`papers`). **Un jour seulement** : à chaque lecture, tout titre d'avant minuit (Paris, `NEWS_DAY_ZONE`) est effacé de la base (avec `VACUUM`), et le rendu
  ne montre que le jour (`news_filter.today_from`). Ajouter un journal : vérifier que son flux répond, qu'il est daté et en anglais ; `tests/test_news_share.py`.
- **Premier écran (26 déc. 2026, choisi par l'utilisateur : « Sept sections, un chiffre chacune »)** : `first_screen.py` ne calcule rien, il choisit un chiffre déjà affiché par chaque
  section, avec ses jours (`partials/_today.html`, N/D avec la raison). En-tête court : la présentation est dans « What is SAINHE? » (`_hero.html`). Sur téléphone, un paquet de cartes à la
  fois (boutons `#dk-tabs`) et My desk glisse de côté. Tests : `tests/test_first_screen.py`, `tests_front/test_home.mjs` (`pick(paquet)` avant tout clic dans un paquet).
- **Intérêts minoritaires (2 janv. 2027, demandé par l'utilisateur)** : la part des autres actionnaires dans les filiales contrôlées (`metrics.minority_detail`, valeur comptable du bilan de l'exercice) est retirée de
  l'EPV et ajoutée à l'EV du DCF inverse, pour toutes les sociétés et les concurrents : EBIT et flux sont ceux du groupe entier. Pas de ligne cette année → actif − passif − capitaux propres ; publiée il y a deux ans au plus
  et bilan incalculable → N/D. Le ROIC (capital = capitaux propres part du groupe + dette nette) ne les compte toujours pas. `valuation_map` 2.1 : champ `minority` dans `rdcf` et `epv_inputs`.
- **Labo, part écrite au clavier (26 déc. 2026)** : chaque société a une case (`.sa-pc`). Un nombre posé à la main (case ou curseur, `lab.held`) ne bouge plus ;
  les autres se partagent le reste selon les proportions du dernier départ (`lab.ref`, `shareRest`) : le total reste à 100 %. Au-dessus de 100 %, rien n'est changé en silence.
  Case vidée = retour au partage ; 0 = exclue. Le lien `#lab=` porte une 4e partie (nombres posés à la main) ; les anciens liens s'ouvrent. `tests_front/test_lab_percent.mjs`.
- **Listes des invités (26 déc. 2026)** : un invité connecté part des listes de SAINHE et en fait les siennes (entreprises, indices et ETF, devises,
  bureau) ; les chiffres « Portfolio » et « Ownership » du premier écran suivent (`counts`, même compte que `first_screen.py`). Tout est dans `guest/` : `build.py` écrit `output/guest/` au rendu (seulement si `ACCOUNTS`, sinon le dossier est supprimé), `layer.js` se pose sur
  les pages. Un visiteur sans compte ne demande aucun de ces fichiers. Dans les gabarits : les
  seules lignes marquées « guest ». Serveur : `POST /api/me/settings`, table `settings` (null = suit SAINHE ; une liste = la sienne, figée ; `seen` = ce que
  SAINHE proposait à sa dernière visite, d'où l'avis). Une société ajoutée passe par `user_tickers.py`, dont `site_row` calcule la ligne avec les fonctions
  de `calc.py` : rendements en dollars, comme le tableau. Devises : fichier de la BCE (`scripts/ecb_rates.py`), un appel par rendu. Manque encore : l'exécution
  planifiée de `user_tickers.py` (il lui faut une clé D1 dans les secrets GitHub). Ouverture : `scripts/open_accounts.py`
  (lecture seule sans option ; `--open` crée la base en juridiction « eu » et la porte Access ; `--close` retire la porte), lancé à la main, jamais par un workflow. **Ouvert sur night le 26 déc. 2026** pour deux adresses de
  l'utilisateur, avec un code par e-mail ; la liaison est dans `wrangler.night.jsonc`. **Ouvert sur sainhe.com le 2 janv. 2027** (« Pousse sur .com »), mêmes
  deux adresses, avec sa propre base et sa propre porte (`sainhe-accounts-public`, `open_accounts.py sainhe.com`) : rien de ce qui est essayé sur night n'y arrive. La liaison est dans `wrangler.toml`, qui tient
  désormais les réglages du projet Pages à la place du tableau de bord Cloudflare. Fermer : `open_accounts.py sainhe.com --close` (tout de suite) ou `SAINHE_ACCOUNTS=closed` au rendu. Tests : `tests/test_guest_build.py`, `tests_front/test_guest.mjs`.
- **Ne pas dire deux fois (26 déc. 2026, demandé par l'utilisateur)** : pas de texte pour ce que le titre, le libellé ou le chiffre à côté disent déjà (« News » suivi de « Live Market
  Intelligence »). On garde ce qui n'est pas instinctif : lecture de la carte Quality × Price, définitions, limites (biais de sélection, sociétés absentes et pourquoi), gestes cachés, sources,
  dates, N/D, mentions légales. Une règle utile dans un seul cas s'affiche dans ce cas (parts du Labo : au-dessus des curseurs quand le total n'est pas à 100 %), sinon dans le (i) ou Learn.
- **Cours et moyenne 200 jours (2 janv. 2027, demandé par l'utilisateur)** : une ligne ouverte de Portfolio montre à droite un an de clôtures et leur DMA200. `dma_chart.py` écrit un petit
  fichier par société au rendu (`output/data/dma200/<TICKER>.json`, lu au clic ; ni dans `portfolio.json`, ni dans l'API), avec `calc.dma_long`, la formule du tableau : mêmes prix
  ajustés, devise de cotation, arrêt au jour du prix affiché. Moins de 200 clôtures → N/D et le compte, jamais une moyenne sur moins de jours. `tests/test_dma_chart.py`, `tests_front/test_dma_chart.mjs`.
  Même graphe sous une ligne cliquée d'**Indices** (2 janv. 2027) : un seul code, `partials/_dma_chart.html` (`SAINHE_DMA`). Niveaux en points ; US 10Y et US 3M en pour cent, écart à la moyenne en
  points (`dma_chart.RATES`). Adresse sans « ^ » (`GSPC.json`). Ligne ajoutée par un invité : pas de fichier, N/D avec la raison.

## Tickers

Vérifier leur santé avant toute modification de `config.py` : un ticker sans cotation depuis 7 jours est mort.
Yahoo limite les requêtes : passer par `curl_cffi` (`Session(impersonate="chrome")`), comme `fetch_prices.py`.
Un ticker retiré de `config.py` reste dans `ticker_info`, désactivé par `db_init.py` ; `RETIRED_TICKERS` garde la raison.

## Skills utiles pour ce projet

| Module | Skill |
|---|---|
| Monte Carlo, VaR/CVaR, stress tests | `forward-risk` |
| Volatilité réalisée, drawdown, VaR historique | `historical-risk` |
| EPV, RE, DCF inverse, WACC | `quantitative-valuation` |
| Décomposition du risque local vs FX (USD/EUR/CHF/HKD) | `currencies-and-fx` |
| Sharpe, Sortino, Calmar, alpha de Jensen, IR | `performance-metrics` |
| Attribution par titre / secteur / géographie | `performance-attribution` |
| Graphiques du dashboard | `dataviz` |
| Requêtes sur `sainhe.db` | `duckdb-skills` |

Ces skills donnent les définitions de référence ; en cas d'écart avec le plan SAINHE, **le plan gagne**.

## Conventions

- Commits au format Conventional Commits, portée entre parenthèses : `fix(portfolio,rotation): …`, `feat(boxes): …`.
- Ne jamais committer `.env` ni `sainhe.db`.
- Le dépôt est sur Google Drive : éviter les opérations git pendant une synchronisation Drive en cours.
