/* The lists of an invited guest, laid over the pages of SAINHE (26 Dec 2026; server: edge/accounts.js, data: build.py, test: tests_front/test_guest.mjs).
 * A reader without an account never asks for this file (_head.html). It runs before the pages draw: what it knows is the copy kept in this browser;
 * then it asks /api/me, and reloads the page if the account says otherwise.
 * null = follows SAINHE's list; a list = the guest's own, which SAINHE's later changes never touch: they are told once (seen). */
(function () {
  "use strict";
  var D = window.SAINHE_GUEST, KEY = "sainhe_guest_space", KEYS = ["picks", "indices", "desk", "currencies", "seen"];
  if (!D) return;
  var S = read() || { set: {}, follows: [] }, set = S.set, FX = D.fx, FUND = {}, ALL = [], IDX = [], real = window.fetch.bind(window);
  D.funds.forEach(function (f) { FUND[f.ticker] = f; });
  var CUR0 = (window.SAINHE_CURRENCIES || ["USD"]).slice(), LOCK = ["USD", "EUR"], MOST = 6, SITE = Object.keys(D.picks), IND = Object.keys(D.indices), START = ["m:vix", "m:erp", "m:hy_oas_us"];
  var has = function (l, x) { return l.indexOf(x) >= 0; }, diff = function (a, b) { return a.filter(function (t) { return !has(b, t); }); }, same = function (a, b) { return !diff(a, b).length && !diff(b, a).length; };
  var el = function (t, x, c) { var e = document.createElement(t); if (x) e.textContent = x; if (c) e.className = c; return e; }, wait = function (f, ms) { setTimeout(f, ms); };

  /* ---------- what is kept: a copy here, the truth in the account ---------- */
  function read() { try { var o = JSON.parse(localStorage.getItem(KEY)); return o && o.set && Array.isArray(o.follows) ? o : null; } catch (e) { return null; } }
  function keep() { try { localStorage.setItem(KEY, JSON.stringify({ set: set, follows: S.follows })); return true; } catch (e) { return false; } }
  function forget() { try { localStorage.removeItem(KEY); localStorage.removeItem("sainhe_guest"); } catch (e) { /* nothing was kept */ } }
  function call(verb, path, body, last) {
    var o = { method: verb, credentials: "same-origin", cache: "no-store", redirect: "manual", keepalive: !!last };
    if (verb !== "GET") { o.headers = { "content-type": "application/json", "x-sainhe": "1" }; o.body = JSON.stringify(body || {}); }
    return real("/api/me" + path, o).then(function (r) { return r.type === "opaqueredirect" ? { s: 401, b: {} } : r.json().then(function (b) { return { s: r.status, b: b }; }, function () { return { s: r.status, b: {} }; }); }, function () { return { s: 0, b: {} }; });
  }
  function known(b) {                                                     // the answer of the account, as this page keeps it
    var s = {}; KEYS.forEach(function (k) { s[k] = b.settings && b.settings[k] || null; });
    return { set: s, follows: b.tickers.map(function (t) { return { ticker: t.ticker, state: t.state, reason: t.reason, row: t.result && t.result.row || null }; }) };
  }
  function take(b) { S = known(b); set = S.set; return keep(); }
  function whole(patch) { var s = {}; KEYS.forEach(function (k) { s[k] = patch && k in patch ? patch[k] : set[k] || null; }); return s; }
  function again() { try { var y = spot(); sessionStorage.setItem("sg-again", JSON.stringify({ at: Date.now(), y: y })); } catch (e) { /* from the top, then */ } location.reload(); }
  function refresh() {
    call("GET", "").then(function (r) {
      if (r.s === 401 || r.s === 503 || (r.s === 200 && !r.b.account)) { forget(); return BACK.at ? 0 : again(); }     // signed out elsewhere: SAINHE's own pages
      if (r.s !== 200 || busy) return;                                    // no answer: the copy stays
      var was = JSON.stringify({ set: whole(), follows: S.follows }), now = known(r.b);
      if (!now.set.seen) { now.set.seen = today(); call("POST", "/settings", now.set); }      // the first visit: what SAINHE's lists are today
      var lost = own(now.set).filter(function (t) { return !now.follows.some(function (f) { return f.ticker === t; }); }), theirs = lost.filter(function (t) { return has(now.set.seen.picks.concat(now.set.seen.indices), t); }), gone = diff(lost, theirs);
      theirs.reduce(function (p, t) { return p.then(function () { return call("POST", "/tickers", { ticker: t }); }); }, Promise.resolve());      // SAINHE took it out, the guest keeps it: from now on the night fetches it for them
      if (gone.length) { ["picks", "indices"].forEach(function (k) { if (now.set[k]) now.set[k] = diff(now.set[k], gone); }); if (now.set.picks && !now.set.picks.length) now.set.picks = null; call("POST", "/settings", now.set); }      // removed on the profile page
      S = now; set = S.set; if (keep() && JSON.stringify(now) !== was && !BACK.at) again();
    });
  }
  /* the page was just reloaded by this file: no second time, no opening book, same place under the eyes */
  var BACK = {}; try { BACK = JSON.parse(sessionStorage.getItem("sg-again")) || {}; sessionStorage.removeItem("sg-again"); if (Date.now() - BACK.at > 15000) BACK = {}; } catch (e) { BACK = {}; }
  if (BACK.at) document.head.insertAdjacentHTML("beforeend", "<style>#intro-ov{display:none!important}</style>");
  function spot() { var b = null; document.querySelectorAll("main section[id], main [id^='box-'], #sg").forEach(function (e) { var r = e.getBoundingClientRect(); if (r.height && r.top < 120 && (!b || r.top > b[1])) b = [e.id, r.top]; }); return b; }
  var moved = false; ["wheel", "touchstart", "keydown"].forEach(function (k) { addEventListener(k, function () { moved = true; }, { passive: true }); });
  function back() { var e = !moved && BACK.y && document.getElementById(BACK.y[0]); if (e) scrollBy({ top: e.getBoundingClientRect().top - BACK.y[1], behavior: "instant" }); }

  /* ---------- the lists ---------- */
  function today() { return { picks: SITE.slice(), indices: IND.slice() }; }
  function picks() { return set.picks || SITE; }
  function indices() { return set.indices || IND; }
  function curs() { return set.currencies || CUR0; }
  function onSite(t) { return !!(D.picks[t] || D.indices[t] || FUND[t]); }
  function own(s) { return (s.picks || []).concat(s.indices || []).filter(function (t, i, l) { return !onSite(t) && l.indexOf(t) === i; }); }      // what the night must fetch for this guest
  function followed(t) { return S.follows.filter(function (f) { return f.ticker === t; })[0]; }
  function name(t) { var f = followed(t); return D.picks[t] || D.indices[t] || (FUND[t] && FUND[t].name) || (f && f.row && f.row.name) || D.suggested[t] || t; }
  /* a company SAINHE follows without a line in the portfolio table (Kazatomprom) is not the guest's to lose: it stays */
  function mine(t) { return has(picks(), t) || !D.picks[t]; }
  function line(t, index) {                                                // the line of something SAINHE's own table does not have
    var f = followed(t), r = FUND[t] || (f && f.row), x = {}, k; if (r) for (k in r) x[k] = r[k];
    x.ticker = t; var why = r ? "" : f && f.state === "na" ? "No figures: " + f.reason : "Waiting for tonight’s fetch"; x.nom = name(t) === t && why ? why : name(t) + (why ? " (" + why.charAt(0).toLowerCase() + why.slice(1) + ")" : "");
    x.secteur = set.seen && has(set.seen.picks, t) && !D.picks[t] ? "No longer in SAINHE’s selection" : "Added by you"; x.native_devise = x.native_devise || "USD"; x.convertible = !index || !/^\^/.test(t); x.mine = !index;
    ["close", "chg_pct", "ret_1m", "ret_3m", "ret_1y", "rvol", "mfi", "signal", "above_dma200", "sparkline", "price_date"].forEach(function (c) { if (x[c] === undefined) x[c] = null; }); x.change_days = x.change_days || ""; return x;
  }
  function fill(list, now) { list.length = 0; now.forEach(function (x) { list.push(x); }); }
  function port(list) { ALL = list.slice(); table = list; fill(list, picks().map(function (t) { return ALL.filter(function (x) { return x.ticker === t; })[0] || line(t); })); }
  function regions(R, order) {                                             // SAINHE's order, the guest's own first
    if (!set.indices) return; Object.keys(R).forEach(function (k) { R[k] = R[k].filter(function (x) { return has(set.indices, x.ticker); }); });
    var added = set.indices.filter(function (t) { return !D.indices[t]; }).map(function (t) { return line(t, true); }); if (added.length) { R["Added by you"] = added; order.unshift("Added by you"); }
  }

  /* ---------- the pages ---------- */
  var short = function (t) { return t.split(".")[0]; }, none = false, off = [], table = [];
  function owner(d) {
    var l = picks().map(short), site = SITE.map(short), kept = d.companies.filter(function (c) { return has(l, c.ticker) || !has(site, c.ticker); }), there = d.companies.map(function (c) { return c.ticker; });
    if (!set.picks) return; var missing = picks().filter(function (t) { return !has(there, short(t)) && !/^(GLD|BTC-USD)$/.test(t); }), foot = document.getElementById("ow-foot");
    var say = !kept.length ? "None of your companies is on this map: SAINHE’s own map is shown." : missing.length ? "N/D for " + missing.map(name).join(", ") + ": SAINHE reads stakes by hand in official filings, for its own selection only." : "";
    if (foot && say && !document.getElementById("sg-ow")) { var p = el("p", say, "sg-note"); p.id = "sg-ow"; foot.before(p); } if (kept.length) d.companies = kept;
  }
  function counts() {                                                      // the first screen: its two figures that depend on the companies, counted as first_screen.py does
    if (!set.picks || !document.getElementById("today") || !table.length) return;
    var put = function (id, c, v) { var e = document.querySelector('#today a[href="#nav-' + id + '"] .' + c); if (e) e.textContent = v; };
    var M = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], say = function (d) { return +d.slice(8, 10) + " " + M[d.slice(5, 7) - 1]; };
    var days = table.filter(function (x) { return x.price_date && !x.price_stale; }).map(function (x) { return x.price_date.slice(0, 10); }).sort(), a = days[0], b = days[days.length - 1];
    var read = table.some(function (x) { return x.above_dma200 !== null && x.above_dma200 !== undefined; }), up = table.filter(function (x) { return x.above_dma200 === 1; }).length;
    put("portfolio", "td-v", read ? up + " of " + table.length : "N/D"); put("portfolio", "td-s", read ? "above their 200-day average" : "no 200-day average read");
    put("portfolio", "td-d", !a || !read ? "" : a === b ? say(b) : a.slice(0, 7) === b.slice(0, 7) ? +a.slice(8) + "–" + say(b) : say(a) + " – " + say(b));
    var l = picks().map(short), site = SITE.map(short), n = D.owners.filter(function (t) { return has(l, t) || !has(site, t); }).length; if (n) put("ownership", "td-v", n + (n > 1 ? " companies" : " company"));
  }
  function vmap(v) {                                                    // the map, the table, the comparison and the files of Stock Analysis read this one list
    none = false; off = []; if (!set.picks || !v.rows) return; var l = picks(), rows = v.rows.filter(function (r) { return mine(r.ticker); }), oos = v.out_of_scope || {}; if (!rows.length) { none = true; return; }
    v.rows = rows; v.out_of_scope = {}; l.forEach(function (t) { if (oos[t]) v.out_of_scope[t] = oos[t]; });
    off = l.filter(function (t) { return !oos[t] && !rows.some(function (r) { return r.ticker === t; }); });
  }
  function lab(d) {                                                        // the companies are the guest's, the presets do not move; a period without rates is left out, and the Lab says so
    if (set.picks && !none) { var h = d.holdings.filter(function (x) { return mine(x.t); }); if (h.length) d.holdings = h; d.excluded = (d.excluded || []).filter(function (x) { return has(picks(), x.t); }); }
    d.currencies_display = window.SAINHE_CURRENCIES.slice();
    return Promise.all(d.currencies_display.filter(function (c) { return c !== "USD" && !d.main.fx_usd[c]; }).map(function (c) {
      return real("/guest/fx/" + c + ".json").then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (x) {
        if (x.main) d.main.fx_usd[c] = x.main; Object.keys(d.crises).forEach(function (k) { if (x[k]) d.crises[k].fx_usd[c] = x[k]; }); d.fx_provenance[c] = { source: x.source };
      }).catch(function () { d.currencies_display = d.currencies_display.filter(function (z) { return z !== c; }); });
    })).then(function () { return d; });
  }
  function decks(d) {                                                      // the favourites first in every deck; the companies are the guest's
    var fav = SainheCards.read() || START;
    d.decks.forEach(function (k) { if (k[0] === "company") k[2] = k[2].filter(function (i) { return mine(i.slice(2)); }); k[2] = k[2].filter(function (i) { return has(fav, i); }).concat(k[2].filter(function (i) { return !has(fav, i); })); });
    d.decks = d.decks.filter(function (k) { return k[2].length; }); return d;
  }
  var timer = 0;
  function flush(last) { if (!timer) return; clearTimeout(timer); timer = 0; call("POST", "/settings", whole(), last); }
  addEventListener("pagehide", function () { flush(true); });
  function cards() {                                                       // My desk follows the guest from one device to another; before the first star, the desk of this browser
    var C = window.SainheCards, here = C.read, get = C.load;
    C.read = function () { return set.desk || here(); }; C.load = function () { return get().then(decks); };
    C.write = function (l) { set.desk = same(l, START) ? null : l.slice(); if (!set.desk) try { localStorage.removeItem("sainhe_desk"); } catch (e) { /* none */ } clearTimeout(timer); timer = setTimeout(flush, 700); strip(); return keep(); };
  }

  /* ---------- the currencies of the menu ---------- */
  function currencies() {
    Object.keys(FX).forEach(function (c) { if (!SAINHE_FX[c]) { SAINHE_FX[c] = FX[c].rate; SAINHE_FX_INFO[c] = { date: FX[c].date, source: "ECB reference rate of " + FX[c].date }; } });      // also for the price of what they added
    if (!set.currencies) return; window.SAINHE_CURRENCIES = set.currencies.filter(function (c) { return SAINHE_FX[c]; });
    var c = null; try { c = localStorage.getItem("sainhe_currency"); } catch (e) { /* the dollar, then */ } window.SAINHE_CUR = has(SAINHE_CURRENCIES, c) ? c : "USD";
  }
  function menu() {
    var seg = document.getElementById("dd-cur"); if (!seg || document.getElementById("sg-cur")) return; var p = document.querySelector(".np-sets .np-sh p"); if (p) p.textContent = "Kept in this browser; your list of currencies, in your account.";
    if (set.currencies) { seg.textContent = ""; SAINHE_CURRENCIES.forEach(function (c) { var b = el("button", c); b.type = "button"; b.dataset.cur = c; b.setAttribute("aria-pressed", c === SAINHE_CUR); seg.append(b); }); }
    var ch = el("button", "Change my currencies", "np-tour"); ch.type = "button"; ch.id = "sg-cur"; ch.addEventListener("click", function () { window._sainheMenu(false); window._sainheAfter(function () { panel(2); }); }); seg.closest(".np-set").after(ch);
  }

  /* ---------- the strip: what is mine, two ways back, what SAINHE changed ---------- */
  function button(t, c, f) { var b = el("button", t, "sg-b " + (c || "")); b.type = "button"; if (f) b.addEventListener("click", f); return b; }
  function twice(b, warn, f) { var t = b.textContent, on = false; b.addEventListener("click", function () { if (!warn || on) return f(); on = true; b.textContent = warn; wait(function () { on = false; b.textContent = t; }, 5000); }); return b; }
  function moves(l, site) { return l ? diff(l, site).length + diff(site, l).length : 0; }
  function names(l, sign) { return l.map(function (t) { return sign + " " + name(t); }); }
  function strip(said) {
    var old = document.getElementById("sg"), first = document.querySelector("#dk, #nav-route"), stock = !!document.getElementById("sa-vmap"); if (!first && !old) return;
    var s = el("section", "", "sg"), l = [], box = el("div", "", "sg-acts"), n = { p: moves(set.picks, SITE), i: moves(set.indices, IND), c: moves(set.currencies, CUR0) }, many = function (k, w) { if (k) l.push(k + " change" + (k > 1 ? "s" : "") + " to " + w); };
    s.id = "sg"; s.setAttribute("aria-label", "Your version of SAINHE"); many(n.p, "the stock picks"); many(n.i, "the indices"); many(n.c, "the currencies"); if (set.desk) l.push("your own desk");
    var t = el("div"); t.append(el("h2", l.length ? "Your version" : "SAINHE’s selection"), el("p", l.length ? l.join(" · ") + "." : "Nothing changed yet. You start from the same list as everyone.")); s.append(t);
    var p = button("Reset stock picks"), r = button("Reset the rest"), lose = function (list) { var k = own({ picks: list }).length; return k ? "Erase the " + k + " you added too?" : ""; };
    p.disabled = !set.picks; r.disabled = !set.indices && !set.desk && !set.currencies;
    twice(p, lose(set.picks), function () { save({ picks: null }, p); }); twice(r, lose(set.indices), function () { try { localStorage.removeItem("sainhe_desk"); } catch (e) { /* none */ } save({ indices: null, desk: null, currencies: null }, r); });
    box.append(button("Edit my lists", "main", function () { panel(0); }), p, r); s.append(box);
    if (stock && (none || off.length)) s.append(el("p", none ? "None of your picks has accounts read by SAINHE: this page shows SAINHE’s own list." : "Not on this page: " + off.map(name).join(", ") + ". SAINHE’s files and the daily prices of the Lab cover its own selection. What was read about them is in your profile.", "sg-wide"));
    var late = own(set).filter(function (x) { var f = followed(x); return !f || f.state === "pending"; }); if (late.length) s.append(el("p", "With tonight’s fetch: " + late.map(name).join(", ") + ".", "sg-wide"));
    var W = ["picks", "indices"].map(function (k) { var was = set.seen ? set.seen[k] : today()[k], now = today()[k]; return { k: k, add: diff(now, was), out: diff(was, now) }; }).filter(function (w) { return w.add.length || w.out.length; });
    if (W.length) {
      var kept = W.filter(function (w) { return set[w.k]; }), d = el("div", "", "sg-news"), q = W.map(function (w) { return "SAINHE changed its " + (w.k === "picks" ? "stock picks" : "indices") + ": " + names(w.add, "+").concat(names(w.out, "−")).join(", ") + "."; }).join(" ");
      d.append(el("p", q + (kept.length ? " Your list has not moved." : " You had changed nothing there, so your page follows.")));
      if (kept.length) { var b1 = button("Take these changes", "main"), b2 = button("Keep my list");
        b1.addEventListener("click", function () { var x = { seen: today() }; kept.forEach(function (w) { x[w.k] = diff(set[w.k], w.out).concat(diff(w.add, set[w.k])); if (same(x[w.k], today()[w.k]) || !x[w.k].length) x[w.k] = null; }); save(x, b1); });
        b2.addEventListener("click", function () { save({ seen: today() }, b2); }); d.append(b1, b2);
      } else { var b3 = button("Understood"); b3.addEventListener("click", function () { save({ seen: today() }, b3); }); d.append(b3); }
      s.append(d);
    }
    var a = el("p", said || "", "sg-wide"); a.id = "sg-said"; a.setAttribute("role", "alert"); a.hidden = !said; s.append(a);
    if (old) old.replaceWith(s); else first.before(s);
  }

  /* ---------- saving: what must be fetched first, then the lists, then what nobody needs any more; the page is drawn again ---------- */
  var busy = false, WHY = { 0: "No answer: check your connection and try again.", 401: "You are signed out: sign in again from the menu." };
  function save(patch, b, tell) {
    if (busy) return Promise.resolve(); busy = true; clearTimeout(timer); timer = 0; if (b) b.disabled = true;
    var next = whole(patch), was = own(set), want = own(next), end = function (why, bad) { busy = false; if (b) b.disabled = false; tell ? tell(why, bad || []) : strip(why); }, bad = [], why = "";
    next.seen = next.seen || today();
    return want.filter(function (t) { return !followed(t); }).reduce(function (p, t) {
      return p.then(function () { return why && !bad.length ? 0 : call("POST", "/tickers", { ticker: t }).then(function (r) { if (r.s === 200 || r.s === 201) S.follows = known(r.b).follows; else { why = WHY[r.s] || r.b.message || "That did not work."; if (r.s >= 400 && r.s !== 401) bad.push(t); } }); });
    }, Promise.resolve()).then(function () {
      if (why) return end((bad.length ? bad.join(", ") + " not added. " : "") + why, bad);
      return call("POST", "/settings", next).then(function (r) {
        if (r.s !== 200) return end(WHY[r.s] || r.b.message || "That did not work. Your lists have not moved.");
        take(r.b); return diff(was, want).filter(followed).reduce(function (p, t) { return p.then(function () { return call("DELETE", "/tickers/" + encodeURIComponent(t)).then(function (x) { if (x.s === 200) take(x.b); }); }); }, Promise.resolve()).then(again);
      });
    });
  }

  /* ---------- the panel: three lists, ticked or not ---------- */
  function panel(tab) {
    if (document.querySelector(".sg-dlg")) return;
    var d = el("dialog", "", "sg-dlg"), list = [picks().slice(), indices().slice(), curs().slice()], extra = [[], []], NAMES = ["Stock picks", "Indices, ETFs", "Currencies"], CODES = Object.keys(FX).length ? Object.keys(FX) : CUR0, cur = function (c) { return FX[c] ? FX[c].n : c; };
    d.setAttribute("aria-label", "Edit my lists"); document.getElementById("main").append(d);
    var top = el("div", "", "sg-top"), x = button("", "sg-x", function () { d.close(); }); x.setAttribute("aria-label", "Close without changing anything"); top.append(el("h2", "Edit my lists"), x);
    var tabs = el("div", "", "sg-tabs"), three = NAMES.map(function (t, i) { return button(t, "", function () { tab = i; draw(); }); }); three.forEach(function (b) { tabs.append(b); });
    var f = el("form", "", "sg-add"), q = el("input"), sug = el("ul", "", "sg-sug"), note = el("p", "", "sg-say"), ul = el("ul", "", "sg-list"), foot = el("div", "", "sg-foot"), go = button("Show my page", "main"), add0 = el("button", "Add", "sg-b main");
    q.autocomplete = "off"; q.spellcheck = false; q.maxLength = 60; f.append(q, add0); note.setAttribute("role", "alert");
    go.addEventListener("click", function () {
      if (q.value.trim() && !add(q.value)) return;                         // a word still in the field is not lost in silence
      save({ picks: same(list[0], SITE) ? null : list[0], indices: same(list[1], IND) ? null : list[1], currencies: same(list[2], CUR0) ? null : list[2] }, go, function (why, bad) { list[0] = diff(list[0], bad); list[1] = diff(list[1], bad); draw(); note.textContent = why; }); });
    foot.append(go, button("Cancel", "", function () { d.close(); })); d.append(top, tabs, f, sug, note, ul, foot);
    function put(t, on) { if (on && !has(list[tab], t)) list[tab].push(t); if (!on) list[tab] = diff(list[tab], [t]); }
    function money(t, on) { if (on && !has(list[2], t) && list[2].length >= MOST) { note.textContent = MOST + " currencies at most: untick one first."; return false; } note.textContent = ""; q.value = ""; sug.textContent = ""; put(t, on); head(); return true; }
    function add(t) {
      t = t.trim().toUpperCase();
      if (tab === 2) {
        if (!has(CODES, t)) note.textContent = "The European Central Bank publishes no rate for " + (t || "this") + ". Write a code: GBP, SEK, JPY."; else if (has(list[2], t)) note.textContent = cur(t) + " is already in your menu."; else if (money(t, true)) { draw(); note.textContent = cur(t) + " added."; return true; } return false;
      }
      if (!/^[A-Z0-9^][A-Z0-9.^=\-]{0,14}$/.test(t)) { note.textContent = "Write a ticker as Yahoo Finance writes it: KO, NESN.SW, QQQ."; return false; }
      if (has(list[tab], t)) { note.textContent = name(t) + " is already in your list."; return false; }
      put(t, true); if (!has(extra[tab], t)) extra[tab].unshift(t); draw(); note.textContent = name(t) + (onSite(t) || followed(t) ? " added." : " added: its figures arrive with tonight’s fetch."); return true;
    }
    function item(t, sub) {
      var li = el("li"), l = el("label"), c = el("input"), n = el("span"); c.type = "checkbox"; c.checked = has(list[tab], t); if (tab === 2 && has(LOCK, t)) c.disabled = true;
      c.addEventListener("change", function () { if (tab !== 2) { put(t, c.checked); return head(); } if (!money(t, c.checked)) c.checked = false; });
      n.append(el("b", tab === 2 ? cur(t) : name(t)), el("small", t + (sub ? " · " + sub : ""))); l.append(c, n); li.append(l); return li;
    }
    function group(title, l, sub) { if (!l.length) return; ul.append(el("li", title, "sg-g")); l.forEach(function (t) { ul.append(item(t, sub && sub(t))); }); }
    function head() { three.forEach(function (b, i) { b.setAttribute("aria-pressed", i === tab); b.textContent = NAMES[i] + " (" + list[i].length + ")"; }); go.disabled = !list[0].length; }
    function draw() {
      head(); note.textContent = ""; sug.textContent = ""; ul.textContent = ""; q.value = ""; q.placeholder = ["Company or ticker", "Index, ETF or ticker", "Currency or code"][tab]; q.setAttribute("aria-label", q.placeholder);
      if (tab === 2) { group("In your menu", LOCK.concat(diff(list[2], LOCK)), function (t) { return has(LOCK, t) ? "always there" : ""; }); group("SAINHE’s selection", diff(CUR0, list[2])); group("Published by the European Central Bank", diff(CODES, CUR0.concat(list[2]))); return; }
      var B = tab ? IND : SITE, W = tab ? Object.keys(D.suggested) : [], O = diff(diff(list[tab], B).concat(diff(extra[tab], list[tab])), W);
      group("Added by you", O, function (t) { var g = followed(t); return FUND[t] ? "fund already on SAINHE" : g && g.state === "na" ? "no figures: " + g.reason : g && g.row ? "" : "with tonight’s fetch"; });
      group("Suggested by SAINHE", W, function (t) { var g = followed(t); return (/^\^/.test(t) ? "index" : "ETF") + (g && g.row ? "" : ", with tonight’s fetch"); }); group(tab ? "On the page" : "SAINHE’s selection", B);
    }
    q.addEventListener("input", function () {
      var w = q.value.trim().toLowerCase(), pool = tab === 2 ? CODES.map(function (c) { return [c, cur(c)]; }) : (tab ? IND.concat(Object.keys(D.suggested)) : SITE).concat(Object.keys(FUND), S.follows.map(function (g) { return g.ticker; })).map(function (t) { return [t, name(t)]; }); note.textContent = ""; sug.textContent = "";
      if (w.length > 1) pool.filter(function (r, i, l) { return !has(list[tab], r[0]) && (r[0].toLowerCase().indexOf(w) === 0 || r[1].toLowerCase().indexOf(w) >= 0) && l.findIndex(function (z) { return z[0] === r[0]; }) === i; }).slice(0, 5).forEach(function (r) { var li = el("li"); li.append(button(r[1] + " · " + r[0], "", function () { add(r[0]); })); sug.append(li); });
    });
    f.addEventListener("submit", function (e) { e.preventDefault(); add(q.value); }); d.addEventListener("close", function () { d.remove(); }); d.addEventListener("click", function (e) { if (e.target === d) d.close(); });
    draw(); d.showModal();
  }
  function edits() {                                                       // the same panel, from the section it changes
    [["box-indices", 1, set.indices], ["box-portfolio", 0, set.picks]].forEach(function (a) { var h = document.querySelector("#" + a[0] + " .card-h .card-t"); if (!h || h.parentNode.querySelector(".sg-ed")) return;
      if (a[2]) h.append(el("span", "Your version", "sg-tag")); h.after(button("Edit", "sg-ed", function () { panel(a[1]); })); });
    var b = document.querySelector("#box-indices .badge"), p = document.getElementById("pt-cur-badge"); if (b && set.indices) b.textContent = set.indices.length + " lines"; if (p && set.picks && p.firstChild.nodeType === 3) p.firstChild.nodeValue = set.picks.length + " tickers · ";
  }
  function page() {
    if (!document.getElementById("sg")) strip(); edits(); menu(); counts();
    var p = document.querySelector("#nav-desk .dk-top p"); if (p) p.textContent = p.textContent.replace("on this device", "on every device you sign in from");
  }

  currencies();
  var names0 = window._sainheNames; window._sainheNames = function () { names0(); page(); };      // called at the end of each change of page (_swipe_nav.html)
  document.addEventListener("DOMContentLoaded", function () { page(); if (BACK.y) [150, 700, 1200].forEach(function (ms) { wait(back, ms); }); if (location.hash === "#my-lists") panel(0); refresh(); });
  window.SainheGuest = { port: port, regions: regions, owner: owner, vmap: vmap, lab: lab, cards: cards };
})();
