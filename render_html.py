"""
render_html.py — Single EN build (static site) + agent-facing JSON data layer.

Generates:
  - 4 HTML pages (EN): index, stock-analysis, learn, contact
  - output/data/*.json   : machine-readable data layer for AI agents
  - output/data/index.json : discovery manifest
  - output/llms.txt      : agent entry point (ai_layer.py, with sitemap, robots and Markdown mirrors)

Run:
    python render_html.py
"""

import json
import os
import re
import shutil
import sqlite3
import importlib
import logging
from datetime import date, datetime, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

import calendar_feed
import db
import first_screen
import last_quarters
from config import (
    SITE_URL,
    OUTPUT_DIR,
    TEMPLATE_DIR,
    BOX_REGISTRY,
    PAGES,
    CURRENCIES,
    DEFAULT_CURRENCY,
    SITE_NAME,
    SITE_SLOGAN,
    COLORS,
    WATCHLIST,
)
import schema
from config import RSS_SOURCES
from facts import macro_missing

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [render] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

MONTH_ABBR = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]


# ============================================================
#  BOX AUTO-DÉCOUVERTE
# ============================================================

def load_boxes(con: sqlite3.Connection, currency: str) -> list[dict]:
    boxes_out = []
    registry  = sorted([b for b in BOX_REGISTRY if b["actif"]], key=lambda b: b["ordre"])
    for box_cfg in registry:
        box_id = box_cfg["id"]
        try:
            module = importlib.import_module(f"boxes.{box_id}")
            result = module.render(con, lang="EN", currency=currency)
            result["largeur"] = box_cfg["largeur"]
            boxes_out.append(result)
            log.info("Box %s OK", box_id)
        except Exception as e:
            log.error("Box %s ERREUR : %s", box_id, e)
            boxes_out.append({
                "meta"   : {"id": box_id, "titre": box_id, "icone": "⚠️", "failed": True},
                "data"   : {"error": str(e)},
                "largeur": box_cfg["largeur"],
            })
    return boxes_out


# ============================================================
#  HELPERS
# ============================================================

def _get_fx_rates(con: sqlite3.Connection) -> tuple[dict, dict]:
    """
    ({CUR: units per US dollar}, {CUR: {date, source}}), the newest row of each pair in fx_rates.
    The page converts with this one table, everywhere (22 Dec 2026). A currency without a rate is absent:
    the page then shows the amount in its own currency. No default rate is ever invented.
    """
    from facts import FX_PEGS
    try:
        rows = con.execute("SELECT pair, rate, ts, source FROM fx_rates ORDER BY ts DESC").fetchall()
    except sqlite3.OperationalError:                      # database older than the source column
        rows = [r + (None,) for r in con.execute("SELECT pair, rate, ts FROM fx_rates ORDER BY ts DESC").fetchall()]
    rates, info = {"USD": 1.0}, {}
    for pair, rate, ts, source in rows:
        cur = pair.split("_", 1)[1] if pair.startswith("USD_") else None
        if not cur or cur in rates or not rate or rate <= 0:
            continue
        rates[cur] = round(rate, 6)
        info[cur] = {"date": str(ts)[:10],
                     "source": f"official peg: {FX_PEGS[cur]:g} {cur} per US dollar" if cur in FX_PEGS
                               else source or "ECB reference rate or Yahoo Finance"}
    return rates, info


def _box_timestamps(con: sqlite3.Connection) -> dict:
    cur = con.cursor()

    def q(sql):
        try:
            row = cur.execute(sql).fetchone()
            raw = row[0] if row else None
            if not raw:
                return "—"
            from datetime import datetime as _dt
            try:
                d = _dt.strptime(raw[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
                return f"{MONTH_ABBR[d.month-1]} {d.day:02d}; {d:%H:%M} UTC"   # horodatages DB = UTC
            except Exception:
                try:
                    d = _dt.strptime(raw[:10], "%Y-%m-%d")
                    return f"{MONTH_ABBR[d.month-1]} {d.day:02d}"
                except Exception:
                    return raw[:10]
        except Exception:
            return "—"

    return {
        "box_01_macro"     : q("SELECT MAX(ts)        FROM macro_bandeau"),
        "box_02_indices"   : q("SELECT MAX(ts_update) FROM snapshot"),
        "box_03_news"      : q("SELECT MAX(ts_fetch)  FROM news"),
        "box_04_sectors"   : q("SELECT MAX(ts_update) FROM snapshot"),
        "box_05_rotation" : q("SELECT MAX(ts_update) FROM snapshot"),
        "box_06_portfolio" : q("SELECT MAX(ts_update) FROM snapshot"),
    }


def _page_title(page: dict) -> str:
    """Full HTML title for a page entry from PAGES."""
    if page["title"] is None:
        return f"{SITE_NAME} — {SITE_SLOGAN}"
    if page["id"] == "contact":
        return f"Contact {SITE_NAME} — feedback, corrections, partnerships"
    return f"{page['title']} — {SITE_NAME}"


def _page_description(page: dict) -> str:
    if page["description"]:
        return page["description"]
    return f"Contact {SITE_NAME} — feedback, data corrections, and partnership inquiries."


# ============================================================
#  DATA LAYER — agent-facing JSON (/data/*.json)
# ============================================================

def _dig(d: dict, path: tuple):
    """Safely walk a nested dict by a tuple path; return None if any hop missing."""
    cur = d
    for k in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def _round_floats(obj):
    """Recursively round floats to kill float32 storage noise (99.01999664 -> 99.02).
    Magnitude-aware: 4 decimals for |x|>=1 (rates, indices, P/E), 6 for |x|<1
    (small ratios like ERP). bool is left untouched (it's an int subclass)."""
    if isinstance(obj, float):
        return round(obj, 4 if abs(obj) >= 1 else 6)
    if isinstance(obj, dict):
        return {k: _round_floats(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_round_floats(v) for v in obj]
    return obj


def _add_liquidity_dates(con, macro_data: dict) -> None:
    """What the macro box does not carry: the month-end of the emerging markets P/E, and why a figure of its table is empty."""
    liq = macro_data.get("liq")
    if not liq:
        return
    try:
        row = con.execute("SELECT pe_em_date FROM macro_liquidity ORDER BY date DESC LIMIT 1").fetchone()
        liq["pe_em_date"] = row[0] if row else None
    except Exception as e:                      # base read before db_init.py added the column
        log.warning("pe_em_date: %s", e)
    liq["missing"] = {m["key"]: macro_missing(m["key"]) for m in schema.MACRO_METRICS if m["path"][0] == "liq" and liq.get(m["path"][1]) is None}


def _build_macro_dataset(macro_data: dict, ts_render: str) -> dict:
    """Rich per-field macro dataset: each metric carries value, unit, thresholds, regime."""
    fields = {}
    for m in schema.MACRO_METRICS:
        obj = {"value": _dig(macro_data, m["path"]), "unit": m["unit"]}
        if m.get("date_path") and _dig(macro_data, m["date_path"]):
            obj["obs_date"] = str(_dig(macro_data, m["date_path"]))[:10]   # date of the observation, not of the fetch
        read_path = m.get("read_path") or (("liq", "ts") if m["path"][0] == "liq" else None)
        if read_path and _dig(macro_data, read_path):
            kept = (macro_data.get("liq") or {}).get("kept_read_at") if m["path"][0] == "liq" else None
            obj["read_at"] = (json.loads(kept) if kept else {}).get(m["path"][1]) or _dig(macro_data, read_path)   # hour it was read at its source, which can be days before the build
        if m.get("thresholds"):
            obj["thresholds"] = m["thresholds"]
        if m.get("past"):
            obj["past"] = m["past"]                               # where it stood over the last years, no judgement
        regime_path = schema.MACRO_REGIME_PATHS.get(m["key"])
        if regime_path:
            reg = _dig(macro_data, regime_path)
            if reg is not None:
                obj["regime"] = reg
        if obj["value"] is None:
            obj["reason"] = macro_missing(m["key"])
        fields[m["key"]] = obj
    return {
        "dataset": "macro",
        "as_of":   macro_data.get("ts") or ts_render,
        "source":  schema.SOURCES["macro"],
        "data":    fields,
    }


def _envelope(name: str, box_data: dict, units: dict, ts_render: str) -> dict:
    """Collection dataset: flat records + a field→unit map (token-efficient)."""
    return {
        "dataset": name,
        "as_of":   ts_render,
        "source":  schema.SOURCES.get(name, ""),
        "units":   units,
        "data":    box_data,
    }


def write_data_layer(boxes_by_id: dict, ts_render: str) -> list[dict]:
    """
    Writes output/data/*.json + index.json manifest.
    Returns the manifest entries (for llms.txt / logging).
    """
    data_dir = OUTPUT_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    def _data(bid): return boxes_by_id.get(bid, {}).get("data", {})

    datasets = {
        "macro":     _build_macro_dataset(_data("box_01_macro"), ts_render),
        "indices":   _envelope("indices",   _data("box_02_indices"),   schema.INDICES_UNITS,   ts_render),
        "news":      _envelope("news",       _data("box_03_news"),      {},                     ts_render),
        "sectors":   _envelope("sectors",    _data("box_04_sectors"),   schema.SECTORS_UNITS,   ts_render),
        "rotation":  _envelope("rotation",  _data("box_05_rotation"), schema.ROTATION_UNITS, ts_render),
        "portfolio": _envelope("portfolio",  _data("box_06_portfolio"), schema.PORTFOLIO_UNITS, ts_render),
    }

    manifest_entries = []
    for name, payload in datasets.items():
        payload = _round_floats(payload)
        out = data_dir / f"{name}.json"
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest_entries.append({
            "dataset": name,
            "url":     f"/data/{name}.json",
            "as_of":   payload.get("as_of"),
            "source":  payload.get("source"),
        })
        log.info("Data → %s (%d octets)", out, out.stat().st_size)

    # Discovery manifest
    manifest = {
        "site":      SITE_NAME,
        "generated": ts_render,
        "datasets":  manifest_entries,
        "units_legend": {
            "index": "index level", "pct": "percent (4.94 = 4.94 %), macro.json only",
            "fraction": "decimal share (0.061 = 6.1 %): returns and changes in the collections",
            "pct_points": "percentage points",
            "bps": "basis points", "ratio": "dimensionless ratio", "fx_per_usd": "units per 1 USD",
            "trillion_usd": "trillions USD", "trillion_eur": "trillions EUR",
            "billion_usd": "billions USD", "category": "categorical label",
            "native_ccy": "value in the instrument's native currency",
            "score_-1_to_1": "score from -1 to +1", "index_0_100": "index 0-100",
            "composite": "composite momentum score", "direction": "-1/0/+1",
            "shares": "number of shares (avg daily volume)",
        },
    }
    (data_dir / "index.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("Data → %s/index.json (manifest, %d datasets)", data_dir, len(manifest_entries))

    # llms.txt, robots.txt, sitemap.xml and the Markdown mirrors: ai_layer.build() at the end of render()

    return manifest_entries


# ============================================================
#  STOCK ANALYSIS / PORTFOLIO SIM DATA (sainhe_backend → output)
# ============================================================
# Source de vérité versionnée : data/stock/*.json, régénérés chaque semaine par
# .github/workflows/stock-analysis.yml (sainhe_backend/pipeline.py + portfolio_runner.py).
# Publiés UNIQUEMENT en preview (STOCK_ANALYSIS_LIVE=true). En production, le dossier
# output/data/stock est SUPPRIMÉ avant le rendu : les jobs CI rendent la preview puis la
# prod dans le même output/ — sans ce nettoyage, les JSON de la preview partaient sur
# sainhe.com (cause probable de la fuite du 14 juin, annulée le 15).
STOCK_DATA_SRC = Path(__file__).parent / "data" / "stock"


def _stock_report(ticker: str) -> dict:
    try:
        return json.loads((STOCK_DATA_SRC / f"{ticker}_report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def load_stock_valuation_map() -> dict | None:
    """data/stock/valuation_map.json enrichi (nom, secteur, beta/rf/erp), ou None."""
    vmap_path = STOCK_DATA_SRC / "valuation_map.json"
    if not vmap_path.exists():
        log.info("Stock: valuation_map.json absent (%s) — page Stock en placeholder", vmap_path)
        return None
    try:
        vmap = json.loads(vmap_path.read_text(encoding="utf-8"))
    except Exception as e:  # JSON corrompu : on le dit, la page reste en placeholder
        log.warning("Stock: lecture valuation_map.json échouée (%s)", e)
        return None
    last_quarters.add(vmap, _stock_report)
    try:   # largest listed rival (config.COMPETITORS), only those whose prices the Lab holds: {t, name, market, cur}
        rivals = json.loads((STOCK_DATA_SRC / "lab_data.json").read_text(encoding="utf-8")).get("competitors", {})
    except Exception as e:
        log.warning("Stock: rivals unavailable (%s) — no « Compare with » control", e)
        rivals = {}
    for row in vmap.get("rows", []):
        tk = row.get("ticker")
        if not tk:
            continue
        meta = WATCHLIST.get(tk, {})
        row["rival"] = rivals.get(tk)
        row.setdefault("name", meta.get("nom", tk))
        row.setdefault("sector", meta.get("secteur", "—"))
        rp = STOCK_DATA_SRC / f"{tk}_report.json"
        if rp.exists():
            try:
                wd = json.loads(rp.read_text(encoding="utf-8")).get("drill_down", {}).get("wacc_detail", {})
            except Exception:
                continue
            for k in ("beta", "rf", "erp"):
                v = wd.get(k)
                row[k] = v if isinstance(v, (int, float)) else None
    return vmap


def _manifest_add_valuation_map() -> None:
    """Déclare valuation_map.json dans /data/index.json avec sa version de schéma et son journal de champs :
    un agent qui revient après un renommage le voit sans relire tout le fichier."""
    path, vm_path = OUTPUT_DIR / "data" / "index.json", OUTPUT_DIR / "data" / "stock" / "valuation_map.json"
    try:
        man, vm = json.loads(path.read_text(encoding="utf-8")), json.loads(vm_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        log.warning("Manifest : valuation_map non déclarée (%s)", e)
        return
    man["datasets"] = [d for d in man.get("datasets", []) if d.get("dataset") != "stock/valuation_map"]
    man["datasets"].append({"dataset": "stock/valuation_map", "url": "/data/stock/valuation_map.json", "as_of": vm.get("as_of"),
                            "schema_version": vm.get("schema_version", "1.0"), "changelog": vm.get("changelog", []),
                            "units": "field units, definitions and signs in the file's own units block"})
    path.write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")


def newer_accounts(company: dict, filings: list[dict], today: date) -> dict | None:
    """What the reader must know before trusting an entry of the ownership map: the accounts filed at the SEC since it was read,
    or, for the companies that file elsewhere, a last figure older than any annual report allows. The figures themselves never change here."""
    since = [f for f in filings if f["ticker"] == company["ticker"] and f["form"].split("/")[0] in ("10-K", "10-Q", "20-F") and f["date"] > company["read_on"]]
    if since:
        last = max(since, key=lambda f: f["date"])
        return {"form": last["form"], "date": last["date"], "url": last["url"]}
    days = [datetime.strptime(d, "%d %b %Y").date() for s in [company["total_date"] or "", *(x["date"] or "" for x in company["stakes"])] for d in re.findall(r"\d{1,2} [A-Z][a-z]{2} \d{4}", s)]
    return {"last_figure": max(days).isoformat()} if days and (today - max(days)).days > 400 else None


def publish_ownership_map(today: date | None = None) -> int:
    """data/ownership_map.json (read by hand in the filings) → output/data, with, for each company, what was published since."""
    m = json.loads((STOCK_DATA_SRC.parent / "ownership_map.json").read_text(encoding="utf-8"))
    try:
        filings = json.loads((STOCK_DATA_SRC / "filings.json").read_text(encoding="utf-8"))["filings"]
    except (OSError, ValueError, KeyError) as e:
        log.warning("Ownership map: filings.json not read (%s)", e); filings = []
    for c in m["companies"]:
        c["newer"] = newer_accounts(c, filings, today or datetime.now(timezone.utc).date())
    (OUTPUT_DIR / "data" / "ownership_map.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    return sum(bool(c["newer"]) for c in m["companies"])


def publish_stock_data(live: bool) -> int:
    """live → copie data/stock/*.json dans output/data/stock ; sinon supprime ce dossier."""
    dest = OUTPUT_DIR / "data" / "stock"
    if not live:
        if dest.exists():
            shutil.rmtree(dest)
            log.info("Stock: output/data/stock supprimé (production, STOCK_ANALYSIS_LIVE=false)")
        return 0
    if not STOCK_DATA_SRC.exists():
        return 0
    dest.mkdir(parents=True, exist_ok=True)
    n = 0
    for src in STOCK_DATA_SRC.glob("*.json"):
        shutil.copyfile(src, dest / src.name)
        n += 1
    if (dest / "valuation_map.json").exists():               # the published map also says the implied growth on the last four quarters
        vm = last_quarters.add(json.loads((dest / "valuation_map.json").read_text(encoding="utf-8")), _stock_report)
        (dest / "valuation_map.json").write_text(json.dumps(vm, ensure_ascii=False, indent=2), encoding="utf-8")
    rivals = STOCK_DATA_SRC / "rivals" / "rivals_map.json"   # the map only: a figure held back by the engine is still inside its report
    if rivals.exists():
        (dest / "rivals").mkdir(exist_ok=True)
        shutil.copyfile(rivals, dest / "rivals" / rivals.name)
        n += 1
    log.info("Stock: %d fichiers JSON publiés → %s (preview)", n, dest)
    return n


# ============================================================
#  RENDER
# ============================================================

# Accounts are written and tested, not open (23 Dec 2026): the profile page and the privacy text that goes with it are built
# on the night branch only. Opening them on sainhe.com = SAINHE_ACCOUNTS=open in the workflow, once the owner has set the
# sign-in door, the database, and had the text read by a lawyer.
ACCOUNTS = os.environ.get("SAINHE_ACCOUNTS") or ("draft" if os.environ.get("GITHUB_REF_NAME") == "night" else "")


def _render_page(env: Environment, template_name: str, out_path: Path, ctx: dict):
    template = env.get_template(template_name)
    html     = template.render(**ctx)
    out_path.write_text(html, encoding="utf-8")
    log.info("HTML généré : %s (%d octets)", out_path, len(html))


def render(currency: str = DEFAULT_CURRENCY):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # ── Write _headers (Cloudflare Pages cache policy) ───────
    # Protections (22 Dec 2026): https only for a year, no other site may show SAINHE inside its own page, and nothing on
    # it may ask for the camera, the microphone, the location or a payment. Scripts (23 Dec 2026): only the files of the
    # site run, never one written in a page (front_files.py moves them), nor a text turned into code. Styles are not limited.
    headers_content = (
        "/*\n"
        "  Strict-Transport-Security: max-age=31536000\n"
        "  Content-Security-Policy: script-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'\n"
        "  X-Frame-Options: DENY\n"
        "  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()\n\n"
        "/*.html\n"
        "  Cache-Control: no-cache, must-revalidate\n\n"
        "/js/*\n"
        "  Cache-Control: public, max-age=31536000, immutable\n\n"
        "/data/*.json\n"
        "  Cache-Control: no-cache, must-revalidate\n\n"
        "/*.md\n"
        "  Content-Type: text/markdown; charset=utf-8\n"
        "  Cache-Control: no-cache, must-revalidate\n\n"
        "/llms*.txt\n"
        "  Content-Type: text/plain; charset=utf-8\n"
        "  Cache-Control: no-cache, must-revalidate\n\n"
        "/data/*\n"
        "  Access-Control-Allow-Origin: *\n\n"
        "/manifest.webmanifest\n"
        "  Content-Type: application/manifest+json; charset=utf-8\n"
    )
    (OUTPUT_DIR / "_headers").write_text(headers_content, encoding="utf-8")
    # The home page is the Dashboard: its old name leads to the top of it (Hugo, 23 Dec 2026).
    (OUTPUT_DIR / "_redirects").write_text("/dashboard / 301\n/dashboard/ / 301\n/dashboard.html / 301\n", encoding="utf-8")
    # Site icons + web app manifest (static/, 13 Dec 2026): favicon, home-screen icon on phones.
    static_dir = Path(__file__).resolve().parent / "static"
    for src in (static_dir.glob("*") if static_dir.exists() else []):
        if src.is_file():
            shutil.copyfile(src, OUTPUT_DIR / src.name)
    # Edge functions (functions/api, functions/mcp) run only on these paths: every other request stays
    # a static file and never counts against the Functions quota.
    (OUTPUT_DIR / "_routes.json").write_text(json.dumps(
        {"version": 1, "include": ["/api", "/api/*", "/mcp", "/mcp/*"], "exclude": []}), encoding="utf-8")
    log.info("_headers written")

    con       = db.connect()
    boxes     = load_boxes(con, currency)
    # Une boîte qui lève une exception est un bug (requête, colonne, code), pas une donnée absente :
    # les données manquantes sortent en N/D sans exception. Avant le 9 déc. 2026 la boîte partait en
    # ligne sous forme d'encart d'erreur et le build passait ; désormais rien n'est publié, sainhe.com
    # garde la version précédente et le job « alert » de sainhe.yml ouvre une issue.
    broken = [b["meta"]["id"] for b in boxes if b.get("meta", {}).get("failed")]
    if broken and os.environ.get("BOX_ERRORS", "fail") != "warn":
        raise SystemExit(f"Boîte(s) en erreur : {', '.join(broken)} — rendu arrêté, rien n'est publié "
                         "(BOX_ERRORS=warn pour publier quand même)")
    fx_rates, fx_info = _get_fx_rates(con)
    ts_map    = _box_timestamps(con)
    ts_render = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=True)

    boxes_by_id = {b["meta"]["id"]: b for b in boxes}
    def _data(bid): return boxes_by_id.get(bid, {}).get("data", {})

    _add_liquidity_dates(con, _data("box_01_macro"))

    # ── Agent-facing JSON data layer (/data/*.json + llms.txt) ──
    write_data_layer(boxes_by_id, ts_render)
    import dma_chart                            # here and not above: scripts/calc.py, which it reads, sets the name written in the log
    log.info("Price and 200-day average → %d files", dma_chart.write(
        OUTPUT_DIR, con, _data("box_06_portfolio").get("tickers", []) + dma_chart.indices(_data("box_02_indices").get("par_region", {}))))

    # Feature flags
    stock_analysis_live = os.getenv("STOCK_ANALYSIS_LIVE", "false").strip().lower() == "true"
    log.info("STOCK_ANALYSIS_LIVE = %s", stock_analysis_live)
    log.info("Ownership map: %d companies have published since they were read", publish_ownership_map())
    if publish_stock_data(stock_analysis_live):
        _manifest_add_valuation_map()
    stock_vmap = load_stock_valuation_map() if stock_analysis_live else None
    # Currencies only the valued companies use (Kazakh tenge, Taiwan dollar): the rate of the valuation map completes the table.
    for cur, x in ((stock_vmap or {}).get("fx") or {}).items():
        if cur not in fx_rates and (x.get("usd_per_unit") or 0) > 0:
            fx_rates[cur] = round(1 / x["usd_per_unit"], 6)
            fx_info[cur] = {"date": x.get("date"), "source": x.get("source")}

    import guest.build as guest_lists          # guest: output/guest, where accounts exist only
    guest_mark = guest_lists.build(OUTPUT_DIR, con, {k: v.get("data", {}) for k, v in boxes_by_id.items()}, STOCK_DATA_SRC / "lab_data.json") if ACCOUNTS else guest_lists.remove(OUTPUT_DIR)

    # Shared base context (EN-only build)
    base_ctx = {
        "site_name"          : SITE_NAME,
        "site_slogan"        : SITE_SLOGAN,
        "colors"             : COLORS,
        "lang"               : "en",
        "currency"           : currency,
        "currencies"         : CURRENCIES,
        "ts_render"          : ts_render,
        "fx_rates_js"        : fx_rates,
        "fx_info_js"         : fx_info,
        "stock_analysis_live": stock_analysis_live,
        "stock_vmap"         : stock_vmap,
        "site_url"           : SITE_URL,
        "accounts"           : ACCOUNTS,
        "hy"                 : schema.HY,      # high-yield spreads: their own past (Learn)
        "guest_mark"         : guest_mark,     # guest: the lists of the invited guests (guest/)
        "site_pages"         : PAGES,          # menu panel: every page with its sections
        "build_date"         : ts_render[:10],
        "news_papers"        : {name: [f"{s['name']} ({s['city']})" for s in RSS_SOURCES.values() if s["region"] == r]
                                for r, name in (("GLOBAL", "World"), ("USA", "USA"), ("EU", "Europe"), ("ASIE", "Asia"))},   # Learn: who is read, and from where
    }

    # The next official dates, also written as calendars that a visitor adds to a phone (calendar_feed.py)
    names, next_results, next_dates = {t: v["nom"] for t, v in WATCHLIST.items()}, calendar_feed.newest(con, "stock/results.json"), calendar_feed.newest(con, "calendar.json")
    log.info("Calendar: %d dates", calendar_feed.write(OUTPUT_DIR, next_results, next_dates, names))
    if (OUTPUT_DIR / "data/stock/results.json").exists():
        (OUTPUT_DIR / "data/stock/results.json").write_text(json.dumps(next_results, ensure_ascii=False, indent=1), encoding="utf-8")

    # ── Dashboard (index 0) — special: needs box data ────────
    dash = PAGES[0]
    _render_page(env, dash["template"], OUTPUT_DIR / dash["output"], {
        **base_ctx,
        "current_page"    : dash["id"],
        "page_index"      : 0,
        "page_path"       : dash["path"],
        "page_title"      : _page_title(dash),
        "page_description": _page_description(dash),
        "page_nav"        : dash["nav"],
        "today"           : first_screen.rows(_data, json.loads((STOCK_DATA_SRC.parent / "ownership_map.json").read_text(encoding="utf-8")), dash["nav"]),   # first screen: one figure per section
        "box_macro"       : _data("box_01_macro"),
        "agenda"          : calendar_feed.agenda(next_dates, next_results, names),
        "box_indices"     : _data("box_02_indices"),
        "box_news"        : _data("box_03_news"),
        "box_sectors"     : _data("box_04_sectors"),
        "box_rotation"   : _data("box_05_rotation"),
        "box_portfolio"   : _data("box_06_portfolio"),
        "ts_macro"        : ts_map["box_01_macro"],
        "ts_indices"      : ts_map["box_02_indices"],
        "ts_news"         : ts_map["box_03_news"],
        "ts_sectors"      : ts_map["box_04_sectors"],
        "ts_rotation"    : ts_map.get("box_05_rotation", "—"),
        "ts_portfolio"    : ts_map["box_06_portfolio"],
    })

    # ── All other pages — generic loop (add to PAGES in config.py) ──
    for i, page in enumerate(PAGES[1:], start=1):
        _render_page(env, page["template"], OUTPUT_DIR / page["output"], {
            **base_ctx,
            "current_page"    : page["id"],
            "page_index"      : i,
            "page_path"       : page["path"],
            "page_title"      : _page_title(page),
            "page_description": _page_description(page),
            "page_nav"        : page["nav"],
        })

    # ── 404 (22 Dec 2026): Cloudflare Pages answers any unknown address with this page and the status 404 ──
    _render_page(env, "404.html", OUTPUT_DIR / "404.html", {
        **base_ctx,
        "current_page"    : "404",
        "page_index"      : 0,
        "page_path"       : "/404",
        "page_title"      : f"Page not found — {SITE_NAME}",
        "page_description": "This address does not exist on SAINHE.",
        "page_nav"        : [],
        "page_robots"     : "noindex",
    })

    # ── Profile (23 Dec 2026): on the night address only, until accounts open (ACCOUNTS above) ──
    if ACCOUNTS:
        _render_page(env, "profile.html", OUTPUT_DIR / "profile.html", {
            **base_ctx,
            "current_page"    : "profile",
            "page_index"      : 0,
            "page_path"       : "/profile",
            "page_title"      : f"Your profile — {SITE_NAME}",
            "page_description": "Your own tickers, computed once a night.",
            "page_nav"        : [],
            "page_robots"     : "noindex",
            "notice"          : re.search(r'NOTICE = "([\d-]+)"', (Path(__file__).resolve().parent / "edge" / "accounts.js").read_text(encoding="utf-8"))[1],
        })

    # ── Facts registry (one record per number, consistency gate) → read by ai_layer and the edge API / MCP ──
    import facts
    try:   # source column since 15 Dec 2026 (SQLite returns the max-ts row's other columns)
        fx_rows = con.execute("SELECT pair, rate, MAX(ts), source FROM fx_rates GROUP BY pair").fetchall()
    except sqlite3.OperationalError:
        fx_rows = [r + (None,) for r in con.execute("SELECT pair, rate, MAX(ts) FROM fx_rates GROUP BY pair").fetchall()]
    log.info("Facts : %s", facts.build(OUTPUT_DIR, ts_render, stock_analysis_live and stock_vmap is not None, fx_rows))

    import decks
    log.info("Decks : %s", decks.build(OUTPUT_DIR))

    # ── AI / crawler layer: static text version of the figures, Markdown mirrors, llms.txt, sitemap ──
    import ai_layer
    info = ai_layer.build(OUTPUT_DIR, ts_render, stock_analysis_live and stock_vmap is not None)
    log.info("AI layer : %s", info)

    # ── The names a reader can look for in the menu, read in the finished pages ──
    import search_index
    log.info("Search index : %s", search_index.build(OUTPUT_DIR))

    # ── Last, once nothing writes in the pages any more: their scripts become files ──
    import front_files
    log.info("Scripts : %s", front_files.move_scripts(OUTPUT_DIR))

    con.close()
    log.info("Render complet — %d pages (EN) + data layer (%d datasets + manifest)",
             len(PAGES), len(BOX_REGISTRY))


# ============================================================
#  MAIN
# ============================================================

if __name__ == "__main__":
    render()
