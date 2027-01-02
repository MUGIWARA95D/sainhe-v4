"""Pipeline SAINHE — orchestrateur (Fetch → Compute → Render).

Usage (depuis sainhe_backend/) :
    python pipeline.py AAPL MSFT KO JPM XOM
    python pipeline.py --portfolio          # tickers de config.PORTFOLIO_TICKERS

Prérequis :
    pip install pandas numpy scipy requests yfinance
    Mettre son email dans config.py → EDGAR_USER_AGENT

JSON de sortie → output/data/stock/{TICKER}_report.json  (lu par le front)
                 output/data/stock/valuation_map.json
"""
from __future__ import annotations
import sys, os, json, logging, dataclasses, datetime

sys.path.insert(0, os.path.dirname(__file__))

import config
from edgar.edgar_client import EdgarClient
from edgar import instance, ttm
from compute import market_inputs
from secondary import yahoo_statements
from edgar.xbrl_parser import parse_companyfacts, DataPoint, _derive_shares_and_liabilities
from edgar.metadata_flags import metadata_flags
from output import missing, report_builder

logging.basicConfig(level=logging.INFO, format="%(name)s %(levelname)s %(message)s")
log = logging.getLogger("sainhe.pipeline")

OUT_DIR = config.OUTPUT_DIR
_YF_SESSION = None


def _yf_session():
    """Session navigateur (curl_cffi), comme scripts/fetch_prices.py : sans elle Yahoo
    répond souvent 'Too Many Requests' et prix/consensus tombent en N/D."""
    global _YF_SESSION
    if _YF_SESSION is None:
        try:
            from curl_cffi import requests as cffi
            _YF_SESSION = cffi.Session(impersonate="chrome")
        except ImportError:
            _YF_SESSION = False
    return _YF_SESSION or None


def session_close(info: dict | None, bar_days: list, tz=None) -> dict | None:
    """Séance en cours (marketState REGULAR) : le cours Yahoo est un cours EN DIRECT, daté du jour comme une
    clôture. La valorisation prend alors la clôture de la dernière séance TERMINÉE, avec sa date.
    Pourquoi : GitHub lance l'exécution planifiée de 22:45 UTC avec 4 à 12 h de retard, souvent pendant les
    séances européennes ; le 10 déc. 2026 la porte de cohérence a bloqué le site (RHM.DE 780,5 en direct
    le 9 déc. contre 789,6 de clôture le même jour dans la watchlist). Hors séance (avant l'ouverture, après
    la clôture, week-end) le cours Yahoo EST la dernière clôture : rien n'est changé.
    bar_days : dates (heure de la place) des barres journalières ; retourne {price, info} ou None."""
    if str((info or {}).get("marketState", "")).upper() != "REGULAR":
        return None
    prev, rmt = info.get("regularMarketPreviousClose"), info.get("regularMarketTime")
    if not isinstance(prev, (int, float)) or not isinstance(rmt, (int, float)) or prev <= 0:
        return None
    today = datetime.datetime.fromtimestamp(rmt, tz or datetime.timezone.utc).date()
    earlier = [d for d in bar_days if d < today]
    if not earlier:
        return None
    d = earlier[-1]
    noon = int(datetime.datetime(d.year, d.month, d.day, 12, tzinfo=datetime.timezone.utc).timestamp())
    live = info.get("currentPrice") or info.get("regularMarketPrice")
    return {"price": float(prev),
            "info": {"currentPrice": float(prev), "regularMarketPrice": float(prev), "regularMarketTime": noon,
                     "_intraday_price": live, "_price_basis": f"close of {d.isoformat()} (market in session at run time)"}}


def _yf_data(ticker: str):
    """Prix de la dernière séance terminée + info + prix historiques annuels (pour le $1 test) + splits."""
    try:
        import yfinance as yf
        t = yf.Ticker(ticker, session=_yf_session())
        info = t.info or {}
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        hist = t.history(period="10y")["Close"]
        sc = session_close(info, [d.date() for d in hist.index], getattr(hist.index, "tz", None))
        if sc:
            log.info("%s : séance en cours → %s (cours en direct %s non utilisé)", ticker, sc["info"]["_price_basis"],
                     sc["info"]["_intraday_price"])
            info, price = {**info, **sc["info"]}, sc["price"]
        price_history = {}
        if len(hist):
            yearly = hist.groupby(hist.index.year).last()
            price_history = {int(y): float(p) for y, p in yearly.items()}
        splits = {str(d.date()): float(r) for d, r in t.splits.items() if r}
        return price, info, price_history, splits
    except Exception as e:  # réseau absent, ticker inconnu, etc.
        log.warning("yfinance indisponible pour %s (%s) — prix/consensus = N/D", ticker, e)
        return None, None, None, {}


def _corporate_action(cd, splits: dict[str, float]) -> dict | None:
    """Opérations sur titres POSTÉRIEURES au dernier exercice publié.
    Ratio ≈ entier (split 2:1, 10:1) → actions/BPA de l'exercice ramenés à la base actuelle.
    Ratio non entier (spin-off, ex. CTVA 2026-10-01 ×6,665) → comptes d'une autre entreprise
    que celle cotée aujourd'hui → valorisation N/D + flag."""
    last = cd.latest("revenue") or cd.latest("net_income")
    if not last or not splits:
        return None
    after = {d: r for d, r in splits.items() if d > last.end}
    if not after:
        return None
    ratio = 1.0
    for r in after.values():
        ratio *= r
    integer = abs(ratio - round(ratio)) < config.SPLIT_INTEGER_TOLERANCE * ratio
    return {"ratio": ratio, "dates": sorted(after), "integer": integer, "fy_end": last.end}


def _apply_split(cd, ratio: float) -> None:
    for name, op in (("shares_diluted", "mul"), ("shares_outstanding", "mul"), ("eps_diluted", "div")):
        s = cd.series.get(name)
        if not s:
            continue
        for y, dp in s.items():
            v = dp.value * ratio if op == "mul" else dp.value / ratio
            s[y] = dataclasses.replace(dp, value=v, tag=f"{dp.tag}×split{ratio:g}")


def _with_newer_instance(client: EdgarClient, ticker: str, cik: int, facts: dict, subs: dict, forms):
    """companyfacts en retard sur le dernier dépôt annuel XBRL (TSMC : 20-F du 2026-04-16 absent)
    → faits lus dans l'instance XBRL du dépôt et ajoutés (edgar/instance.py)."""
    cd = parse_companyfacts(ticker, cik, facts, forms=forms)
    newer = instance.newer_annual_filing(subs, forms, (cd.years("revenue") or [None])[-1])
    if not newer:
        return cd, facts
    try:
        nodash = newer["accn"].replace("-", "")
        idx = client._get_json(f"https://www.sec.gov/Archives/edgar/data/{cik}/{nodash}/index.json",
                               f"index:{newer['accn']}", max_age_days=30)
        url = instance.instance_url(idx, cik, newer["accn"])
        if not url:
            return cd, facts
        extra = instance.parse_instance(client.get_text(url, f"instance:{newer['accn']}"), newer["accn"], newer["form"])
        facts = instance.merge_facts(facts, extra)
        cd2 = parse_companyfacts(ticker, cik, facts, forms=forms)
        log.warning("%s : companyfacts sans le %s du %s → instance XBRL lue (%s), exercices %s",
                    ticker, newer["form"], newer["report_date"], url.rsplit("/", 1)[-1], cd2.years("revenue")[-3:])
        return cd2, facts
    except Exception as e:  # instance illisible : on garde companyfacts, signalé
        log.warning("%s : instance XBRL du dépôt %s illisible (%s)", ticker, newer["accn"], e)
        return cd, facts


def _add_custom_tags(client: EdgarClient, ticker: str, cik: int, cd, subs: dict, forms) -> None:
    """Complète les séries avec les éléments XBRL propres à la société (config.CUSTOM_XBRL_TAGS),
    lus dans les instances des derniers rapports annuels. Une valeur us-gaap publiée prime toujours."""
    spec = config.CUSTOM_XBRL_TAGS.get(ticker)
    if not spec:
        return
    names = {n for tags in spec.values() for n in tags}
    n = config.CUSTOM_XBRL_FILINGS_BY_TICKER.get(ticker, config.CUSTOM_XBRL_FILINGS)
    filings = instance.annual_filings(subs, forms, n)
    # « recent » ne garde que ~1 000 dépôts : chez un émetteur très actif (Forms 4), les anciens
    # rapports annuels sont dans les pages archivées de l'index des dépôts
    for page in ((subs or {}).get("filings", {}).get("files") or [])[:3]:
        if len(filings) >= n:
            break
        try:
            older = client._get_json(f"https://data.sec.gov/submissions/{page['name']}",
                                     f"submissions:{page['name']}", max_age_days=30)
        except Exception as e:
            log.warning("%s : page d'index %s illisible (%s)", ticker, page.get("name"), e)
            break
        seen = {f["accn"] for f in filings}
        filings += [f for f in instance.annual_filings({"filings": {"recent": older}}, forms, n - len(filings))
                    if f["accn"] not in seen]
    for f in filings:
        try:
            nodash = f["accn"].replace("-", "")
            idx = client._get_json(f"https://www.sec.gov/Archives/edgar/data/{cik}/{nodash}/index.json",
                                   f"index:{f['accn']}", max_age_days=365)
            url = instance.instance_url(idx, cik, f["accn"])
            if not url:
                continue
            found = instance.custom_facts(client.get_text(url, f"instance:{f['accn']}", max_age_days=365), names)
        except Exception as e:
            log.warning("%s : instance %s illisible (%s)", ticker, f["accn"], e)
            continue
        for internal, tags in spec.items():
            series = cd.series.setdefault(internal, {})
            for tag in tags:
                for end, (val, unit) in found.get(tag, {}).items():
                    y = int(end[:4])
                    if y not in series:          # le tag standard publié prime
                        series[y] = DataPoint(value=val, fy=y, end=end, accn=f["accn"], form=f["form"],
                                              tag=f"{ticker.lower()}:{tag}", unit=unit or "USD")
    log.info("%s : éléments propres lus (%s) → %s %s", ticker, ", ".join(sorted(names)),
             ", ".join(spec), {k: sorted(cd.series.get(k, {}))[-4:] for k in spec})


def _read_before(ticker: str, internal: str, tags: list, filings: list[str]):
    """{fiscal year: figure} of our last report for this line, when its last figure was read in one of these very filings under the same tag:
    a filing never changes, only the reading failed today. The earlier years come with it: the filing that is silent also restates them."""
    path = os.path.join(config.RIVAL_DIR if ticker in config.RIVAL_TICKERS else OUT_DIR, f"{ticker}_report.json")
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)["drill_down"]
        p = d["source_map_per_tag"][internal]
        names = {"+".join(t) if isinstance(t, tuple) else t for t in tags}
        if p["filing_form"] == "ESEF" and p["accession"] in filings and p["xbrl_tag"] in names:
            last = DataPoint(value=p["value"], fy=p["fiscal_year"], end=p["end_date"], accn=p["accession"], form="ESEF", tag=p["xbrl_tag"], unit=p["unit"])
            before = {int(y): v for y, v in d["three_statement_10y"][internal].items() if int(y) < last.fy and isinstance(v, (int, float))}
            # the report published names the filing of the last year only: none is written for the others
            return {**{y: dataclasses.replace(last, value=v, fy=y, end=f"{y}{last.end[4:]}", accn="") for y, v in before.items()}, last.fy: last}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {}


def _add_esef_custom(esef, ticker: str, lei: str, cd) -> None:
    """Complète les séries avec les éléments ESEF propres à la société (config.ESEF_CUSTOM_CONCEPTS),
    lus dans les rapports eux-mêmes. Une valeur ifrs-full publiée prime toujours."""
    spec = getattr(config, "ESEF_CUSTOM_CONCEPTS", {}).get(ticker)
    if not spec:
        return
    try:
        found = esef.custom_facts(lei, [t for tags in spec.values() for x in tags for t in (x if isinstance(x, tuple) else (x,))])
        reports = [f"ESEF|{a.get('date_added', '')}|{a.get('viewer_url', '')}" for a in esef.filings(lei)]
        silent = [a for a in reports if a in esef.unreachable]
    except Exception as e:
        log.warning("%s : éléments ESEF propres illisibles (%s)", ticker, e)
        found, reports, silent = {}, [], ["the list of the reports"]
    last, lost = max(cd.series.get("revenue") or {0: None}), []
    for internal, tags in spec.items():
        series = cd.series.setdefault(internal, {})
        for tag in tags:
            parts = tag if isinstance(tag, tuple) else (tag,)      # a tuple = lines of the report added up, every one published
            for end, (_, unit, accn) in found.get(parts[0], {}).items():
                y, vals = int(end[:4]), [found.get(p, {}).get(end) for p in parts]
                if y not in series and all(vals):
                    series[y] = DataPoint(value=sum(v[0] for v in vals), fy=y, end=end, accn=accn, form="ESEF", tag="+".join(parts),
                                          unit=unit or "EUR")
        if not silent:
            continue
        # a silent report also restated the years before its own: those keep the figure published, unless a report filed since, or the newest, gives another
        newest, mine = reports[-1:], {"+".join(t) if isinstance(t, tuple) else t for t in tags}
        read = newest and newest[0] not in silent       # only the newest can hold the last fiscal year: read without the line, the line is truly absent
        old = _read_before(ticker, internal, tags, reports)
        since = newest + (reports[reports.index(old[max(old)].accn) + 1:] if old else [])
        kept = {y: p for y, p in old.items() if not (read and y == last)
                and (y not in series or (series[y].tag in mine and series[y].accn not in since and series[y].value != p.value))}
        series.update(kept)
        if kept:
            log.info("%s : %s kept from the last report published for %s", ticker, internal, sorted(kept))
        if not read and last not in series:
            lost.append(internal)
    if lost:                                    # said as it is by output/missing.py: the report was not read, the line may well be in it
        cd.esef_unreachable = {"on": datetime.date.today().isoformat(), "lines": lost}
    if "eps_diluted" in spec:
        _derive_shares_and_liabilities(cd)      # diluted shares = net income / diluted earnings per share, as for the others
    log.info("%s : éléments ESEF propres → %s", ticker, {k: sorted(cd.series.get(k, {})) for k in spec})


def _unread_debt(cd, ticker: str) -> tuple:
    """Direct rivals: a debt line found in no report read is unknown (N/D), not zero, unless the report itself was checked by
    hand (config.RIVAL_NO_DEBT_LINE). Rolls-Royce files its borrowings under a tag of its own: read as zero, its debt vanished."""
    if ticker not in config.RIVAL_TICKERS:
        return ()
    return tuple(n for n in ("lt_debt", "st_debt") if not cd.series.get(n) and n not in config.RIVAL_NO_DEBT_LINE.get(ticker, ()))


def secondary_reason(cd) -> str | None:
    """Raison de passer une société ESEF sur la source secondaire, ou None."""
    fy = (cd.years("revenue") or [None])[-1]
    missing = [f for f in config.SECONDARY_CRITICAL_FIELDS if cd.value(f, fy) is None]
    if missing:
        return f"ESEF {fy} incomplete ({', '.join(missing)} not tagged)"
    last = cd.latest("revenue")
    try:
        end = datetime.date.fromisoformat(last.end)
        today = datetime.date.today()
        if (today.year - end.year) * 12 + today.month - end.month > config.STALE_FINANCIALS_MONTHS:
            return f"ESEF stale (latest indexed year {fy})"
    except (AttributeError, ValueError):
        pass
    return None


def _parse_with_fallback(client: EdgarClient, ticker: str, cik: int, forms):
    """CIK de la table SEC sans historique (nouvelle holding) → CIK historique en complément."""
    facts = client.companyfacts(cik)
    subs = client.submissions(cik)
    cd, facts = _with_newer_instance(client, ticker, cik, facts, subs, forms)
    _add_custom_tags(client, ticker, cik, cd, subs, forms)
    fb = config.CIK_FALLBACK.get(ticker)
    if fb and fb != cik:   # toujours réuni : le premier 10-K de la nouvelle entité ne porte que trois exercices
        log.info("%s : CIK %s, exercices antérieurs lus sous le CIK historique %s", ticker, cik, fb)
        legacy = parse_companyfacts(ticker, fb, client.companyfacts(fb), forms=forms)
        for name, s in legacy.series.items():           # la nouvelle entité prime à année égale
            cd.series[name] = {**s, **cd.series.get(name, {})}
        if not cd.series.get("revenue"):
            subs = client.submissions(fb)
            cd.cik = fb
    if forms == ("10-K",):
        try:   # 4 derniers trimestres à partir des 10-Q (edgar/ttm.py), après l'historique : il porte le dernier exercice
            cd.ttm = ttm.compute(facts, cd)
        except Exception as e:
            log.warning("%s : TTM 10-Q indisponible (%s)", ticker, e)
    return cd, subs


def _fx_history(src: str, dst: str):
    """Série journalière 'unités dst pour 1 src' (yfinance), ou None."""
    if src == dst:
        return None
    try:
        import yfinance as yf
        for pair, inv in ((f"{src}{dst}=X", False), (f"{dst}{src}=X", True)):
            h = yf.Ticker(pair, session=_yf_session()).history(period="11y")["Close"].dropna()
            if len(h):
                return (1 / h) if inv else h
    except Exception as e:
        log.warning("FX %s→%s indisponible (%s)", src, dst, e)
    return None


_ECB = {}


def _ecb_usd_rates() -> tuple[dict, str | None]:
    """Taux de référence BCE (api.frankfurter.app), unités par 1 USD, et leur date — la MÊME source
    que le sélecteur de devise du Dashboard (scripts/fetch_fx.py), pour qu'un agent ne lise pas deux
    EUR/USD sur le site (écart Yahoo/BCE ≈ 0,15 % mesuré le 29 nov. 2026). {} si indisponible."""
    if "r" not in _ECB:
        try:
            import requests
            j = requests.get("https://api.frankfurter.app/latest?from=USD", timeout=15).json()
            _ECB["r"] = ({k: float(v) for k, v in (j.get("rates") or {}).items() if v}, j.get("date"))
        except Exception as e:
            log.warning("BCE (frankfurter) indisponible (%s) → Yahoo pour toutes les devises", e)
            _ECB["r"] = ({}, None)
    return _ECB["r"]


def _fx_snapshot(reports: list[dict]) -> dict:
    """Dernier cours de chaque devise utile (comptes, cotation, affichage) en USD, avec date et
    source — la page convertit les niveaux absolus avec ces taux et les cite. Absent → N/D.
    Taux de référence BCE d'abord (même source que le Dashboard), clôture Yahoo pour les devises
    que la BCE ne publie pas (TWD, SAR, KZT…) ou si la BCE est indisponible ; la source est écrite."""
    curs = set(config.DISPLAY_CURRENCIES)
    for r in reports:
        m = r.get("meta", {}) or {}
        for k in ("reporting_currency", "listing_currency"):
            if m.get(k):
                curs.add("GBP" if m[k] in ("GBp", "GBX") else m[k])
    out = {"USD": {"usd_per_unit": 1.0, "date": None, "source": "identity"}}
    ecb, ecb_date = _ecb_usd_rates()
    for c in sorted(curs - {"USD"}):
        if c in config.FX_FIXED_PEGS:
            # une parité officielle n'a pas de cotation datée : date du relevé (la page cite toujours une date)
            out[c] = {"usd_per_unit": 1.0 / config.FX_FIXED_PEGS[c], "date": datetime.date.today().isoformat(),
                      "source": f"official peg: {config.FX_FIXED_PEGS[c]:g} {c} per US dollar", "peg": config.RF_USD_PEGS.get(c)}
            continue
        if ecb.get(c):
            out[c] = {"usd_per_unit": 1.0 / ecb[c], "date": ecb_date,
                      "source": "ECB reference rate (api.frankfurter.app)", "peg": config.RF_USD_PEGS.get(c)}
            continue
        s = _fx_history(c, "USD")
        if s is None or not len(s):
            out[c] = {"usd_per_unit": None, "date": None, "source": "N/D"}
            continue
        out[c] = {"usd_per_unit": float(s.iloc[-1]), "date": str(s.index[-1])[:10],
                  "source": f"Yahoo Finance daily close {c}USD=X", "peg": config.RF_USD_PEGS.get(c)}
    return out


_BENCH = {}


def _beta_vs_world(ticker: str, listing_currency: str | None) -> dict | None:
    """β brut = cov(r_titre, r_MSCI World) / var(r_MSCI World), rendements hebdomadaires en USD
    sur config.BETA_YEARS ans (le titre est converti en USD au cours du jour). None si moins de
    config.BETA_MIN_WEEKS semaines communes ou données indisponibles."""
    try:
        import yfinance as yf
        import pandas as pd
        s = _yf_session()

        def closes(t):
            h = yf.Ticker(t, session=s).history(period=f"{config.BETA_YEARS}y", auto_adjust=True)["Close"].dropna()
            h.index = h.index.tz_localize(None).normalize()
            return h
        if "bench" not in _BENCH:
            _BENCH["bench"] = closes(config.BETA_BENCHMARK)
        px = closes(ticker)
        cur = "GBP" if listing_currency in ("GBp", "GBX") else (listing_currency or "USD")
        if cur != "USD":
            fx = _fx_history(cur, "USD")               # USD pour 1 unité de la devise de cotation
            if fx is None:
                return None
            fx.index = fx.index.tz_localize(None).normalize()
            px = px * fx.reindex(px.index).ffill()
        w = pd.concat([px, _BENCH["bench"]], axis=1, join="inner").dropna()
        w = w.resample("W-FRI").last().pct_change().dropna()
        if len(w) < config.BETA_MIN_WEEKS:
            return None
        var = w.iloc[:, 1].var()
        if not var:
            return None
        return {"beta": float(w.cov().iloc[0, 1] / var), "n_weeks": int(len(w)),
                "source": f"weekly returns in USD vs {config.BETA_BENCHMARK_NAME}, {len(w)} weeks"}
    except Exception as e:
        log.warning("%s : bêta MSCI World indisponible (%s)", ticker, e)
        return None


_TARGET_KEYS = ("targetMeanPrice", "targetMedianPrice", "targetHighPrice", "targetLowPrice")


def _target_scale(info: dict, price: float | None, f: float) -> float | None:
    """Facteur à appliquer aux objectifs d'analystes : f (même devise que la cotation), 1.0 (déjà dans
    la devise des comptes) ou None (incohérent → consensus N/D). Cf. config.CONSENSUS_PRICE_RATIO."""
    med, (lo, hi) = info.get("targetMedianPrice"), config.CONSENSUS_PRICE_RATIO
    if not isinstance(med, (int, float)) or not price:
        return f
    if lo <= med / price <= hi:
        return f
    if f and f != 1.0 and lo <= med / (price * f) <= hi:
        return 1.0
    return None


def _pricing_context(ticker: str, cd, info: dict | None, adr_ratio: float | None = None) -> dict:
    """Facteur prix de cotation → prix par action ORDINAIRE dans la devise des COMPTES.

    Avant : le prix (USD pour ASML/TSM/RACE, pence pour les cotations londoniennes) était comparé tel quel à des
    valeurs par action en EUR/TWD → marges de sécurité fausses, et TSM ignorait 1 ADR = 5 actions.
    factor_now s'applique au prix et aux objectifs analystes ; factors_by_year au prix
    historique annuel (test du dollar retenu), au taux de change de chaque fin d'année.
    """
    listing = (info or {}).get("currency") or "USD"
    reporting = cd.reporting_currency() or listing
    ratio = config.ADR_RATIO.get(ticker, 1.0) if adr_ratio is None else adr_ratio
    unit_scale = 0.01 if listing in ("GBp", "GBX") else 1.0       # pence → livres
    base = "GBP" if listing in ("GBp", "GBX") else listing
    ctx = {"listing_currency": listing, "reporting_currency": reporting, "adr_ratio": ratio,
           "factor_now": unit_scale / ratio, "factors_by_year": {}, "fx_now": 1.0}
    if base != reporting:
        fx = _fx_history(base, reporting)
        if fx is None:
            ctx["factor_now"] = None          # pas de taux → valorisation N/D (pas de devinette)
            return ctx
        ctx["fx_now"] = float(fx.iloc[-1])
        ctx["factor_now"] = unit_scale * ctx["fx_now"] / ratio
        yearly = fx.groupby(fx.index.year).last()
        ctx["factors_by_year"] = {int(y): unit_scale * float(v) / ratio for y, v in yearly.items()}
    return ctx


def _load_company(client: EdgarClient, esef, ticker: str):
    """(CompanyData, submissions EDGAR ou {}, source) selon le régime de publication."""
    if ticker in config.ALL_YAHOO_STATEMENTS:
        cd, _ = yahoo_statements.fetch(ticker, _yf_session())
        return cd, {}, f"{yahoo_statements.SOURCE} — {config.ALL_YAHOO_STATEMENTS[ticker]}"
    if ticker in config.ALL_ESEF_ENTITIES:
        lei = config.ALL_ESEF_ENTITIES[ticker]
        cd = parse_companyfacts(ticker, lei, esef.companyfacts(lei, ticker), forms=("ESEF",))
        _add_esef_custom(esef, ticker, lei, cd)
        if not cd.series.get("revenue"):
            raise ValueError(f"aucun chiffre d'affaires ESEF exploitable pour {ticker} (LEI {lei})")
        reason = secondary_reason(cd)
        if reason:
            try:
                ycd, _ = yahoo_statements.fetch(ticker, _yf_session())
                if (ycd.years("revenue") or [0])[-1] >= (cd.years("revenue") or [0])[-1]:
                    if ticker in config.RIVAL_ESEF and ycd.years("revenue")[-1] > cd.years("revenue")[-1]:   # the first cause, said first
                        reason = f"ESEF report of fiscal {ycd.years('revenue')[-1]} not indexed on filings.xbrl.org"
                    log.warning("%s : %s → source secondaire Yahoo", ticker, reason)
                    # chiffres ESEF des mêmes exercices conservés : recoupement Yahoo ↔ ESEF (coherence.py)
                    ycd.esef_overlap = {f: {y: dp.value for y, dp in cd.series.get(f, {}).items()}
                                        for f in ("revenue", "net_income", "total_assets", "cash")}
                    if ticker in config.RIVAL_ESEF:      # the debt too: Yahoo's was a third short for Veolia
                        ycd.esef_debt = {y: {"value": dp.value + cd.value("st_debt", y), "tags": f"{dp.tag} + {cd.series['st_debt'][y].tag}"}
                                         for y, dp in cd.series.get("lt_debt", {}).items() if cd.value("st_debt", y) is not None}
                    return ycd, {}, f"{yahoo_statements.SOURCE} — {reason}"
            except Exception as e:
                log.warning("%s : source secondaire indisponible (%s) — ESEF conservé", ticker, e)
        return cd, {}, "ESEF (filings.xbrl.org)"
    cik = client.ticker_to_cik(config.RIVAL_SEC_TICKER.get(ticker, ticker))
    forms = ("20-F",) if ticker in config.ADR_TICKERS else (config.RIVAL_SEC.get(ticker, "10-K"),)
    cd, subs = _parse_with_fallback(client, ticker, cik, forms)
    return cd, subs, f"SEC EDGAR {forms[0]}"


def _fill_secondary_fields(cd, ticker: str) -> None:
    """Champs (config.SECONDARY_FILL_FIELDS) absents du dépôt primaire pour tous les exercices :
    repris de Yahoo s'ils passent le contrôle de cohérence ; tracés (tag) et signalés (flag)."""
    if ticker in config.ALL_YAHOO_STATEMENTS:
        return
    for f in getattr(config, "SECONDARY_FILL_FIELDS", ()):
        if cd.series.get(f):
            continue
        try:
            rev = cd.series.get("revenue") or {}
            got = yahoo_statements.checked_field(config.HOME_LISTING.get(ticker, ticker), f, _yf_session(),
                                                 config.SECONDARY_FILL_TOL,
                                                 next(iter(rev.values())).unit if rev else "")
        except Exception as e:
            log.warning("%s : %s Yahoo indisponible (%s)", ticker, f, e)
            continue
        if got:
            cd.series[f] = got
            cd.secondary_fields = {**(getattr(cd, "secondary_fields", None) or {}), f: {"years": sorted(got)}}
            log.info("%s : %s repris de Yahoo (contrôlé), exercices %s", ticker, f, sorted(got))
        else:   # jamais en silence : sans ce champ, SGR et dette nette / EBITDA passent en N/D
            log.warning("%s : %s absent du dépôt et refusé chez Yahoo (lignes manquantes ou contrôle "
                        "EBITDA − EBIT non passé) → N/D", ticker, f)


def run_ticker(client: EdgarClient, ticker: str, esef=None, out_dir: str | None = None, load=None, save: bool = True) -> dict:
    """load: another way to read the accounts, same answer as _load_company; save=False: nothing on disk (scripts/user_valuation.py)."""
    cd, subs, source = (load or _load_company)(client, esef, ticker)
    _fill_secondary_fields(cd, ticker)
    cd.unread_debt = _unread_debt(cd, ticker)
    meta = metadata_flags(subs)
    meta["_submissions_raw"] = subs

    # prix sur la cotation principale (ASML.AS, RACE.MI, 2330.TW) : une action ordinaire, sans ADR
    quote = config.HOME_LISTING.get(ticker, ticker)
    price, info, price_history, splits = _yf_data(quote)
    if quote != ticker and price is None:
        log.warning("%s : cotation principale %s indisponible → ADR %s", ticker, quote, ticker)
        quote = ticker
        price, info, price_history, splits = _yf_data(ticker)
    pc = _pricing_context(ticker, cd, info, adr_ratio=1.0 if quote != ticker else None)
    if price is not None and pc["factor_now"] is not None:
        info = dict(info or {})
        ts = _target_scale(info, price, pc["factor_now"])
        if ts is None:
            for k in _TARGET_KEYS:
                info[k] = None
            info["_consensus_note"] = "analyst targets inconsistent with the share price (currency unclear): not shown"
            log.warning("%s : objectifs d'analystes incohérents avec le cours → consensus N/D", ticker)
        elif ts != pc["factor_now"]:
            info["_consensus_note"] = "analyst targets published in the currency of the accounts: not converted"
            log.warning("%s : objectifs d'analystes déjà dans la devise des comptes → non convertis", ticker)
            for k in _TARGET_KEYS:
                if isinstance(info.get(k), (int, float)):
                    info[k] = info[k] * ts
        elif ts != 1.0:
            for k in _TARGET_KEYS:
                if isinstance(info.get(k), (int, float)):
                    info[k] = info[k] * ts
    if price is not None and pc["factor_now"] is not None and pc["factor_now"] != 1.0:
        f = pc["factor_now"]
        for k in ("currentPrice", "regularMarketPrice"):
            if isinstance(info.get(k), (int, float)):
                info[k] = info[k] * f
        if price_history:
            price_history = {y: p * pc["factors_by_year"].get(y, f) for y, p in price_history.items()}
        log.info("%s : prix %s → comptes %s (×%.6f, ADR %g)", ticker, pc["listing_currency"],
                 pc["reporting_currency"], f, pc["adr_ratio"])
    listing_price = price
    # Bêta mesuré contre le MSCI World (cohérent pour une watchlist mondiale) ; Yahoo en repli signalé
    bw = _beta_vs_world(quote, pc["listing_currency"])
    info = dict(info or {})
    info["beta_yahoo_sp500"] = info.get("beta")
    if bw:
        info["beta"], info["_beta_source"] = bw["beta"], bw["source"]
    else:
        info["_beta_source"] = ("Yahoo Finance beta vs S&P 500 (own MSCI World measure unavailable)"
                                if info.get("beta") is not None else "N/D → default beta 1.0")
    price = None if (price is None or pc["factor_now"] is None) else price * pc["factor_now"]
    ca = _corporate_action(cd, splits)
    valuation_price = price
    if ca and ca["integer"]:
        _apply_split(cd, ca["ratio"])
        log.warning("%s : split ×%g après le %s → actions de l'exercice ajustées", ticker, ca["ratio"], ca["fy_end"])
    elif ca:
        valuation_price = None
        log.warning("%s : opération sur titres ×%.4f après le %s (spin-off) → valorisation N/D",
                    ticker, ca["ratio"], ca["fy_end"])
    report = report_builder.build_report(
        cd, price=valuation_price, yf_info=info, edgar_meta=meta,
        gics_sector=(info or {}).get("sector"),
        price_history=price_history,
        currency=pc["reporting_currency"],
    )
    if ca and not ca["integer"]:
        va = report["bloc_A_verdict"]
        note = missing.SPIN_OFF
        for k in ("EPV", "EPV_wacc_sensitivity", "RE_valuation", "reverse_dcf", "SGR"):
            va[k] = {"value": "N/D", "note": note}
        va["prix"] = price
        report["bloc_H_sensitivity"] = {"value": "N/D", "note": note}
        # Les flags qui qualifiaient ces valeurs disparaissent avec elles (CTVA affichait « SGR non
        # significatif » à côté d'un SGR N/D : deux états contradictoires pour une même case).
        voided = {"sgr_not_meaningful", "invested_capital_near_zero", "fcf_basis_median"}
        report["bloc_B_flags"] = [f for f in report["bloc_B_flags"] if f.get("id") not in voided]
        report["bloc_B_flags"].append({
            "id": "corporate_action_after_filing", "severity": "high",
            "message": (f"Opération sur titres ×{ca['ratio']:.4f} le {', '.join(ca['dates'])}, après le "
                        f"dernier exercice publié ({ca['fy_end']}) : les comptes décrivent l'entreprise "
                        "d'avant l'opération → valorisation N/D jusqu'au prochain 10-K"),
            "details": ca})

    # ---- Métadonnées : source, devises, fraîcheur des comptes, disclaimer
    last = cd.latest("revenue") or cd.latest("net_income")
    months = None
    if last:
        try:
            fy_end = datetime.date.fromisoformat(last.end)
            today = datetime.date.today()
            months = (today.year - fy_end.year) * 12 + today.month - fy_end.month
        except ValueError:
            pass
    report["meta"] = {
        "source": source,
        "listing_currency": pc["listing_currency"], "reporting_currency": pc["reporting_currency"],
        "price_listing": listing_price, "price_in_reporting_currency": price,
        # date de la cotation utilisée (Yahoo regularMarketTime) — pas la date d'exécution du pipeline
        "price_date": (datetime.datetime.fromtimestamp(info["regularMarketTime"], datetime.timezone.utc).date().isoformat()
                       if isinstance((info or {}).get("regularMarketTime"), (int, float)) else None),
        "fx_listing_to_reporting": pc["fx_now"], "adr_ratio": pc["adr_ratio"], "quote_ticker": quote,
        "fiscal_year_end": last.end if last else None,
        "months_since_fiscal_year_end": months,
        # Plan : 10-K/rapport annuel uniquement → jusqu'à ~15 mois de décalage ; au-delà, signalé.
        "stale_financials": bool(months is not None and months > config.STALE_FINANCIALS_MONTHS),
        "disclaimer": config.DISCLAIMER,
    }
    if getattr(cd, "esef_unreachable", None):
        report["meta"]["esef_unreachable"] = cd.esef_unreachable
    t4 = getattr(cd, "ttm", None)
    if t4:
        report["ttm"] = {"available": True, **t4}
    else:
        report["ttm"] = {"available": False, "reason": (
            "secondary source: quarterly statements not used" if source.startswith(yahoo_statements.SOURCE) else
            "European issuers publish half-year reports without tagged quarterly XBRL" if source.startswith("ESEF") else
            "foreign private issuers file no 10-Q" if "20-F" in source or "40-F" in source else
            "no 10-Q after the last annual report")}
    if getattr(cd, "esef_overlap", None):
        report["drill_down"]["esef_overlap"] = cd.esef_overlap
    if getattr(cd, "esef_debt", None):
        report["drill_down"]["esef_debt"] = cd.esef_debt
    if source.startswith(yahoo_statements.SOURCE):
        report["bloc_G_smart_money"] = {"value": "N/D", "note": "Insider filings (Forms 3, 4 and 5) exist only at the US regulator, where this company does not file its accounts."}
        report["drill_down"]["edgar_filings_index"] = yahoo_statements.page_url(ticker)
    if source.startswith("ESEF"):
        report["bloc_G_smart_money"] = {"value": "N/D",
                                        "note": "Insider filings (Forms 3, 4 and 5) exist only at the US regulator, where this company does not file its accounts."}
        report["drill_down"]["edgar_filings_index"] = (
            f"https://filings.xbrl.org/api/entities/{config.ALL_ESEF_ENTITIES[ticker]}/filings")
    if not save:
        return report
    out_dir = out_dir or OUT_DIR
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{ticker}_report.json")
    report_builder.save(missing.annotate(report), path)
    log.info("OK %s -> %s", ticker, path)
    return report


def main(tickers: list[str]) -> dict:
    """Retourne {ok: [...], failed: {ticker: erreur}} — écrit aussi pipeline_status.json."""
    market_inputs.risk_free_info("USD")   # no US rate: stop here, before any company (24 Dec 2026)
    client = EdgarClient()
    esef = None
    if any(t in config.ESEF_ENTITIES for t in tickers):
        from esef.esef_client import EsefClient
        esef = EsefClient()
    reports, failed = [], {}
    for t in tickers:
        try:
            reports.append(run_ticker(client, t, esef))
        except Exception as e:
            log.error("ECHEC %s : %s", t, e)
            failed[t] = f"{type(e).__name__}: {e}"
    if reports:
        vmap = report_builder.build_valuation_map(reports)
        report_builder.apply_universe_flags(reports, vmap)
        missing.annotate_map(vmap, [missing.annotate(r) for r in reports])
        for r in reports:   # le flag d'écart de taux dépend de l'univers : rapports réécrits
            report_builder.save(r, os.path.join(OUT_DIR, f"{r['ticker']}_report.json"))
        vmap["disclaimer"] = config.DISCLAIMER
        vmap["fx"] = _fx_snapshot(reports)
        vmap["erp"] = market_inputs.erp_info()
        report_builder.save(vmap, os.path.join(OUT_DIR, "valuation_map.json"))
        log.info("valuation_map.json : %d tickers", len(vmap["rows"]))
    status = {"as_of": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
              "requested": tickers, "ok": [r["ticker"] for r in reports], "failed": failed}
    report_builder.save(status, os.path.join(OUT_DIR, "pipeline_status.json"))
    return status


def run_rivals() -> int | None:
    """Direct rivals (rivals.py), once the files of the coverage are written: a process of its own, cut after a fixed time,
    so that nothing that happens there can stop, slow without limit or change the companies above."""
    import subprocess
    try:
        code = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "rivals.py")],
                              timeout=config.RIVAL_TIME_BUDGET_S * 1.5).returncode
    except Exception as e:
        log.error("rivals: stopped (%s), their last files are kept", type(e).__name__)
        return None
    if code:
        log.error("rivals: exit code %s, their last files are kept", code)
    return code


if __name__ == "__main__":
    args = sys.argv[1:]
    coverage = args == ["--coverage"]
    if args == ["--portfolio"]:
        # 14 tickers US du portfolio SAINHE exploitables par EDGAR (10-K)
        args = config.EDGAR_TICKERS
    elif args == ["--coverage"]:
        # Tout ce qui a des comptes XBRL : US 10-K + ADR 20-F + Europe ESEF (job CI hebdo)
        args = config.COVERAGE_TICKERS
    elif args == ["--portfolio-all"]:
        # Les 31 tickers — non couverts sautés (log ECHEC)
        args = config.PORTFOLIO_TICKERS
    elif not args:
        args = config.EDGAR_TICKERS
    main(args)
    if coverage:
        run_rivals()
