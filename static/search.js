/* The field at the top of the menu (idee-i7, 23 Dec 2026): « Find a company, a term or a section ». Asked for by _menu.html at the
   first touch of the field, with its list of names, data/search.json (search_index.py). The comparison is made here, in the browser:
   what is typed is sent nowhere and kept nowhere. Test: tests_front/test_i7.mjs */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id), q = $("np-q"), list = $("np-rs"), say = $("np-say"), panel = $("nav-panel"), root = document.documentElement;
  const el = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt) e.textContent = txt; return e; };
  /* « Hermès » = « hermes » · « S&P 500 » = « sp500 » */
  const fold = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(), flat = (s) => fold(s).replace(/[^a-z0-9]+/g, "");
  const MAX = 8, NONE = "No company, market, figure, section or explained word has that name.";
  let IX, hits = [], on = -1;

  /* where a word of `t` starts with `w`, or -1 */
  const start = (t, w) => { for (let i = t.indexOf(w); i >= 0; i = t.indexOf(w, i + 1)) if (!i || !/[a-z0-9]/.test(t[i - 1])) return i; return -1; };

  /* 0 the ticker, or the whole name · 1 a whole word of the name (« pe » = « P/E ») · 2 the name begins so · 3 the start of a word of the name
     4 another name of it · 5 several words, each the start of one · 6 the middle of a word */
  function rank(x, w, f) {
    if (flat(x.name) === f || (!x.k && (flat(x.also[0]) === f || flat(x.also[0].split(".")[0]) === f))) return [0];
    if (f.length > 1 && x.name.split(/\s+/).some((s) => flat(s) === f)) return [1];
    if (flat(x.name).startsWith(f)) return [2];
    if (start(x.fold, w) >= 0) return [3];
    const a = x.also.find((s) => flat(s).startsWith(f)) || x.also.find((s) => start(fold(s), w) >= 0);
    if (a) return [4, a];
    const all = x.fold + " " + fold(x.also.join(" ")), ws = w.split(/\s+/);
    if (ws.length > 1 && ws.every((s) => start(all, s) >= 0)) return [5];
    return x.fold.includes(w) ? [6] : null;
  }

  function show(i) {                                    /* the active result: seen, and said by a screen reader */
    on = i; [...list.children].forEach((o, j) => o.setAttribute("aria-selected", j === i));
    if (i < 0) return q.removeAttribute("aria-activedescendant");
    q.setAttribute("aria-activedescendant", list.children[i].id); list.children[i].scrollIntoView({ block: "nearest" });
  }
  function open(yes) { list.hidden = !yes; q.setAttribute("aria-expanded", yes); if (!yes) show(-1); }

  function look() {
    const w = fold(q.value).trim(), f = flat(w);
    const all = !w ? [] : IX.items.map((x) => [f ? rank(x, w, f) : null, x]).filter((h) => h[0]).sort((a, b) => a[0][0] - b[0][0]), more = all.length - MAX;
    hits = all.slice(0, MAX); list.dataset.more = more > 0 ? more + " more: one more letter narrows the list" : "";
    list.replaceChildren(...hits.map(([r, x], i) => {
      const o = el("li"), n = el("span", "np-n"), at = r[0] === 6 ? x.fold.indexOf(w) : start(x.fold, w), kind = IX.kinds[x.k] + " · " + x.where;
      o.id = "np-r" + i; o.setAttribute("role", "option");
      if (at < 0 || r[1]) n.append(x.name); else n.append(x.name.slice(0, at), el("b", "", x.name.slice(at, at + w.length)), x.name.slice(at + w.length));
      if (r[1] && x.k) n.append(" ", el("i", "", r[1]));  /* found by another of its names: that name is shown */
      o.setAttribute("aria-label", n.textContent + ", " + kind.replace(" · ", ", ")); o.append(n, el("small", "", kind)); return o;
    }));
    open(hits.length > 0); if (hits.length) show(0);
    say.className = hits.length ? "np-sr" : ""; say.textContent = !w ? "" : !hits.length ? NONE : (more > 0 ? MAX + " of " + all.length : hits.length) + (all.length > 1 ? " results" : " result");
  }

  function go(x, byKey) {
    window._sainheMenu(false); $("mb").focus({ preventScroll: true });
    window._sainheAfter(() => { reach(x); if (byKey) arrive(x); });                                         /* the menu was a step of the history: it goes first */
  }
  function reach(x) {
    const [path] = IX.pages[x.p], url = path + (x.id && "#" + x.id), from = location.href;
    if (!window._sainheOpen) { location.href = url; return; }                    /* « page not found »: no swipe engine there */
    if (+root.dataset.pageIndex !== x.p) return window._sainheOpen(x.p, x.id);
    /* on the page already open: one more step for the back button, which knows the height left; then the page's own way to follow a link */
    history.replaceState({ ...history.state, page: x.p, y: scrollY }, "");
    history.pushState({ page: x.p }, "", url);
    const e = x.id && $(x.id);
    if (!x.id || /^(ind|row)-/.test(x.id) || (e && e.getClientRects().length)) window._sainheOpen(x.p, x.id);
    else dispatchEvent(new HashChangeEvent("hashchange", { oldURL: from, newURL: location.href }));
  }

  /* with the keyboard, the next Tab starts from the place reached, not from the menu button: the focus follows once the place is drawn */
  function arrive(x) {
    const m = /^open-lrn-(.+?)(?:--(.+))?$/.exec(x.id), id = m ? (m[2] ? "lrn-row-" + m[2] : "lrn-" + m[1]) : x.id.startsWith("file=") ? "sa-sec-file" : x.id || "main", t0 = Date.now();
    const iv = setInterval(() => {
      const e = $(id), at = document.activeElement;
      if (Date.now() - t0 > 6000 || (at && at !== document.body && at !== $("mb"))) return clearInterval(iv);      /* the reader has moved on */
      if (+root.dataset.pageIndex !== x.p || root.dataset.navScroll || !e || !e.getClientRects().length) return;
      clearInterval(iv); if (!e.matches("a,button,input,select,[tabindex]")) { e.tabIndex = -1; e.style.outline = "none"; } e.focus({ preventScroll: true });
    }, 150);
  }

  /* the browser gives up on its own return when the page is still moving. The height serves once: the reader may move after that */
  addEventListener("popstate", (e) => {
    const { y, ...s } = e.state || {}; if (!(y >= 0)) return;
    history.replaceState(s, ""); if (+root.dataset.pageIndex === s.page) requestAnimationFrame(() => scrollTo({ top: y, behavior: "instant" }));
  });

  function ready(d) {
    IX = d; IX.items = d.items.map(([k, p, name, id, also, where]) => ({ k, p, name, id, fold: fold(name), also: also ? also.split(";") : [], where: k ? where || d.pages[p][1] : also }));
    document.head.append(el("style", "", `
#np-rs{position:absolute;left:0;right:0;top:100%;margin-top:6px;padding:6px;list-style:none;background:var(--card);border:1px solid var(--border);border-radius:var(--r-l);box-shadow:0 18px 40px -12px rgba(46,22,8,.55)}
#np-rs[hidden]{display:none}
[data-theme="dark"] #np-rs{background:var(--card-alt)}
#np-rs li{display:flex;align-items:center;gap:14px;min-height:46px;padding:6px 12px;border-radius:var(--r);cursor:pointer}
#np-rs li:hover{background:var(--hover)}
#np-rs li[aria-selected="true"]{background:var(--gold-bg);box-shadow:inset 0 0 0 1.5px var(--gold)}
.np-n{flex:1;min-width:0;font:400 17px/1.3 var(--serif);color:var(--h);overflow-wrap:anywhere}
.np-n b{font-weight:400;text-decoration:underline 2px var(--gold);text-underline-offset:4px}
.np-n i{font-size:14px;color:var(--muted)}
#np-rs small{flex:none;font-size:13px;color:var(--muted)}
#np-rs li[aria-selected="true"] :is(small,i){color:var(--p)}
#np-rs[data-more]:not([data-more=""])::after{content:attr(data-more);display:block;padding:8px 12px 6px;font-size:13px;color:var(--muted)}
.np-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}`));
    q.addEventListener("input", look);
    q.addEventListener("focus", () => { if (q.value && list.hidden) look(); });
    q.addEventListener("keydown", (e) => {
      if (e.isComposing || !hits.length) return;
      const s = { ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (s) { e.preventDefault(); if (list.hidden) open(true); show((on + s + hits.length) % hits.length); }
      else if (e.key === "Enter" && on >= 0) { e.preventDefault(); const x = hits[on][1]; setTimeout(() => go(x, true)); }     /* once the key is over: a page stops following a link when a key is pressed */
    });
    list.addEventListener("mousedown", (e) => e.preventDefault());                /* the focus stays in the field */
    list.addEventListener("click", (e) => { const o = e.target.closest("li"); if (o) go(hits[[...list.children].indexOf(o)][1]); });
    /* Tab or a touch elsewhere in the menu: the list makes room */
    for (const t of ["focusin", "pointerdown"]) panel.addEventListener(t, (e) => { if (!list.hidden && !e.target.closest(".np-find")) open(false); });
    say.textContent = ""; look();
  }
  fetch("/data/search.json").then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then(ready, window._sainheNoList);
})();
