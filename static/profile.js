/* /profile — the account of the person signed in (23 Dec 2026). Every text from the server is written as text, never as HTML. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); }, H = document.documentElement, TB = $("thm"), root = $("pf");
  function theme(t) { H.dataset.theme = t; try { localStorage.setItem("sainhe_theme", t); } catch (e) {}
    if (TB) { TB.querySelector(".tp-sun").style.opacity = t === "dark" ? "0.3" : "1"; TB.querySelector(".tp-moon").style.opacity = t === "dark" ? "1" : "0.3"; } }
  var kept = null; try { kept = localStorage.getItem("sainhe_theme"); } catch (e) {} theme(kept || "light");
  if (TB) TB.addEventListener("click", function () { theme(H.dataset.theme === "dark" ? "light" : "dark"); });

  var STATE = { pending: "Waiting for tonight's fetch", ready: "Ready", na: "No figures" };
  function el(tag, text, cls) { var e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; }
  function day(s) { var d = new Date(s); return isNaN(d) ? "" : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }); }
  function say(t) { $("pf-say").textContent = t || ""; }

  function call(verb, path, body) {
    var o = { method: verb, credentials: "same-origin", cache: "no-store", redirect: "manual", headers: {} };
    if (verb !== "GET") { o.headers = { "content-type": "application/json", "x-sainhe": "1" }; o.body = JSON.stringify(body || {}); }
    return fetch("/api/me" + path, o).then(function (r) {
      if (r.type === "opaqueredirect") return { s: 401, b: {} };               // the sign-in door sent us to its own page
      return r.json().then(function (b) { return { s: r.status, b: b }; }, function () { return { s: r.status, b: {} }; });
    }, function () { return { s: 0, b: {} }; });
  }
  function run(button, p, done) { button.disabled = true; say(""); p.then(function (r) { button.disabled = false; if (r.s >= 200 && r.s < 300) done(r.b); else say(r.b.message || (r.s === 0 ? "No answer: check your connection and try again." : "That did not work. Load the page again.")); }); }

  function show(b) {
    var acc = !!b.account; $("pf-new").hidden = acc; $("pf-ticks").hidden = $("pf-lists").hidden = $("pf-data").hidden = !acc;
    if (b.limits) root.querySelectorAll("[data-l]").forEach(function (e) { e.textContent = b.limits[e.dataset.l]; });
    if (!acc) { $("pf-state").textContent = "You have no account yet."; $("pf-mail").textContent = b.email || ""; return; }
    $("pf-state").textContent = "Signed in as " + b.account.email + ". Account created on " + day(b.account.created_at) + ".";
    var ul = $("pf-list"); ul.textContent = ""; $("pf-none").hidden = b.tickers.length > 0;
    b.tickers.forEach(function (t) {
      var li = el("li"), left = el("div"); left.append(el("b", t.ticker), el("small", (STATE[t.state] || t.state) + (t.reason ? ": " + t.reason : "") + (t.updated_at ? ", " + day(t.updated_at) : "")));
      if (t.result && t.result.lines) t.result.lines.forEach(function (l) { left.append(el("small", l.label + ": " + l.text)); });
      var x = el("button", "Remove"); x.type = "button"; x.setAttribute("aria-label", "Stop following " + t.ticker);
      x.addEventListener("click", function () { run(x, call("DELETE", "/tickers/" + encodeURIComponent(t.ticker)), function (r) { show(r); $("pf-in").focus(); }); });
      li.append(left, x); ul.append(li);
    });
  }
  $("pf-ok").addEventListener("change", function () { $("pf-make").disabled = !this.checked; });
  $("pf-make").addEventListener("click", function () { run(this, call("POST", "", { accept: root.dataset.notice }), function (r) { guest(true); show(r); $("pf-in").focus(); }); });
  $("pf-add").addEventListener("submit", function (e) { e.preventDefault(); var i = $("pf-in"); run(this.querySelector("button"), call("POST", "/tickers", { ticker: i.value }), function (r) { show(r); i.value = ""; i.focus(); }); });
  $("pf-del").addEventListener("input", function () { $("pf-gone").disabled = this.value.trim().toLowerCase() !== "delete my account"; });
  $("pf-gone").addEventListener("click", function () { run(this, call("DELETE", "", { confirm: "delete my account" }), function () { $("pf-ticks").hidden = $("pf-lists").hidden = $("pf-data").hidden = $("pf-new").hidden = true; $("pf-state").textContent = "Your account and everything kept about you are erased."; }); });

  function guest(on) { try { on ? localStorage.setItem("sainhe_guest", "1") : ["sainhe_guest", "sainhe_guest_space"].forEach(function (k) { localStorage.removeItem(k); }); } catch (e) { /* the menu says « Sign in » */ } }   // read by the menu

  call("GET", "").then(function (r) {
    if (r.s === 200 || r.s === 401 || r.s === 503) guest(r.s === 200 && !!r.b.account);
    if (r.s === 200) return show(r.b);
    $("pf-state").textContent = r.s === 503 ? "Accounts are not open yet. Once they are, an account lets you follow a few tickers of your own, computed once a night. The whole site stays free to read without one." : r.s === 401 ? "You are not signed in. Load this page again to receive a code by e-mail." : "The account service does not answer. Try again in a few minutes.";
  });
})();
