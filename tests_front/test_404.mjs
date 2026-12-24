/* A wrong address must say so (22 Dec 2026): status 404 and a SAINHE page that leads back to the four pages.
 * Before: every wrong address answered 200 with the Dashboard (Cloudflare Pages without a 404.html).
 *   node tests_front/test_404.mjs [url]          No dependency: Node 18+. */
const BASE = (process.argv[2] || "https://night.sainhe.workers.dev").replace(/\/$/, "");
let fails = 0;
const ok = (cond, name, why = "") => { fails += !cond; console.log(cond ? "✓" : "✗", name, cond ? "" : why); };

for (const p of ["/no-such-page", "/learn/no-such-page", "/stock/NOPE.md", "/data/none.json", "/stock-analysis/zzz"]) {
  const r = await fetch(BASE + p, { redirect: "manual" }), t = await r.text();
  ok(r.status === 404, `${p} answers 404`, `got ${r.status}`);
  if (p.endsWith(".json") || p.endsWith(".md")) continue;
  ok(t.includes("Error 404") && !/id="nav-macro"/.test(t), `${p}: the 404 page, not the Dashboard`);
  ok(/<meta name="robots" content="noindex">/.test(t), `${p}: kept out of search engines`);
  ok(!/rel="canonical"/.test(t), `${p}: no canonical address (it is not a page of its own)`);
  const links = [...t.matchAll(/<li><a href="(\/[a-z-]*)">/g)].map((m) => m[1]);
  ok(["/", "/stock-analysis", "/learn", "/contact"].every((l) => links.includes(l)), `${p}: leads to the four pages`, JSON.stringify(links));
}
for (const p of ["/", "/stock-analysis", "/learn", "/contact", "/data/facts/manifest.json", "/llms.txt", "/sitemap.xml", "/robots.txt"]) {
  const r = await fetch(BASE + p);
  ok(r.status === 200, `${p} still answers 200`, `got ${r.status}`);
}
for (const p of ["/dashboard", "/dashboard.html"]) {       // the old name of the home page (23 Dec 2026)
  const r = await fetch(BASE + p, { redirect: "manual" }), to = r.headers.get("location") || "";
  ok(r.status === 301 && new URL(to, BASE).pathname === "/", `${p} leads to the top of the home page`, `${r.status} ${to}`);
}
const home = await (await fetch(BASE + "/")).text();
ok(!/<meta name="robots"/.test(home), "the real pages are not marked noindex");
ok(/rel="canonical" href="https:\/\/sainhe\.com\/"/.test(home), "the real pages keep their canonical address");
console.log(`404: ${fails ? fails + " to fix" : "all good"}`);
process.exit(fails ? 1 : 0);
