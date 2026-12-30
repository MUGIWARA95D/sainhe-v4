/* The accounts (edge/auth.js, edge/accounts.js) against a local database and real signatures: nobody reads or changes the profile of
 * another, nothing is stored before the yes, the limits hold under ten requests at once, deleting leaves nothing.
 *   node tests_front/test_accounts.mjs            No network, no Cloudflare. Node 22.13+. */
import { d1, door, good, thief, TEAM, AUD, NOW, SITE, u64, token } from "./local_accounts.mjs";
import { handleMe, LIMITS, NOTICE } from "../edge/accounts.js";
import { onRequest } from "../functions/api/me/[[path]].js";

let fails = 0; const ok = (c, n, w = "") => { fails += !c; console.log(c ? "✓" : "✗", n, c ? "" : "→ " + JSON.stringify(w)); };
const { fetcher } = door; let env = { ACCOUNTS_DB: d1(), ACCESS_TEAM_DOMAIN: TEAM, ACCESS_AUD: AUD, REGISTRATION_MODE: "invite" };
const call = async (verb, path, { t, body, headers = {}, e = env, now = NOW } = {}) => {
  const r = await handleMe(new Request(SITE + path, { method: verb, headers: { ...(t ? { "cf-access-jwt-assertion": t } : {}), ...(verb === "GET" ? {} : { origin: SITE, "x-sainhe": "1", "content-type": "application/json" }), ...headers }, ...(body === undefined ? {} : { body: typeof body === "string" ? body : JSON.stringify(body) }) }), e, { fetcher, now });
  const text = await r.text(); let b; try { b = JSON.parse(text); } catch { b = text; } return { s: r.status, b, h: r.headers }; };
const A = await token("alice"), B = await token("bob"), rows = (q) => env.ACCOUNTS_DB.raw.prepare(q).all();
const ROUTES = [["GET", "/api/me"], ["POST", "/api/me", { accept: NOTICE }], ["DELETE", "/api/me", { confirm: "delete my account" }], ["GET", "/api/me/export"], ["POST", "/api/me/tickers", { ticker: "KO" }], ["DELETE", "/api/me/tickers/KO"], ["POST", "/api/me/settings", { picks: ["KO"] }]];

// closed until everything is set
for (const [n, e] of [["nothing set (as on the site today)", {}], ["no database", { ...env, ACCOUNTS_DB: undefined }], ["no door", { ...env, ACCESS_AUD: "" }], ["mode not chosen", { ...env, REGISTRATION_MODE: undefined }]])
  ok((await Promise.all(ROUTES.map(([v, p, body]) => call(v, p, { t: A, body, e })))).every((r) => r.s === 503), `closed: ${n}`);
{ const r = await onRequest({ request: new Request(SITE + "/api/me"), env: {} }); ok(r.status === 503 && !r.headers.get("access-control-allow-origin"), "the address itself answers « closed », and is not open to other sites"); }

// the door
const bad = { "no token": undefined, "nonsense": "a.b.c", "signed by someone else": await token("alice", { k: thief }), "expired": await token("alice", { exp: NOW / 1000 - 1 }), "not valid yet": await token("alice", { nbf: NOW / 1000 + 600 }),
  "another application": await token("alice", { aud: ["b".repeat(64)] }), "another team": await token("alice", { iss: "https://evil.cloudflareaccess.com" }), "no expiry": await token("alice", { exp: undefined }), "a machine": await token("", { email: undefined }),
  "« alg: none »": (() => { const [, p] = A.split("."); return `${u64('{"alg":"none","kid":"k1"}')}.${p}.`; })(), "shared-secret signature": await token("alice", { head: { alg: "HS256" } }), "content changed after signing": (() => { const [h, , s] = A.split("."); return `${h}.${B.split(".")[1]}.${s}`; })() };
for (const [n, t] of Object.entries(bad)) ok((await Promise.all(ROUTES.map(([v, p, body]) => call(v, p, { t, body })))).every((r) => r.s === 401), `refused on every address: ${n}`);
ok((await call("GET", "/api/me", { headers: { "cf-access-authenticated-user-email": "alice@example.test" } })).s === 401, "refused: a plain e-mail header without signature");
ok((await call("GET", "/api/me", { t: A, e: { ...env, ACCESS_TEAM_DOMAIN: "evil.com/x.cloudflareaccess.com" } })).s === 401, "refused: a door that is not Cloudflare's");
{ const n = door.asked; for (let i = 0; i < 20; i++) await call("GET", "/api/me", { t: await token("x", { head: { kid: "zz" + i } }) }); ok(door.asked === n, "twenty unknown keys do not make twenty calls to Cloudflare", door.asked - n); }

// nothing before the yes
{ const r = await call("GET", "/api/me", { t: A }); ok(r.s === 200 && r.b.account === null && !rows("SELECT * FROM users").length, "looking creates nothing", r.b);
  ok((await call("POST", "/api/me", { t: A, body: {} })).s === 400 && !rows("SELECT * FROM users").length, "no account without accepting the notice");
  const c = await call("POST", "/api/me", { t: A, body: { accept: NOTICE } }); ok(c.s === 201 && c.b.account.email === "alice@example.test", "accepting creates the account", c.b);
  ok(!JSON.stringify(rows("SELECT * FROM users")).includes("alice") && !JSON.stringify(rows("SELECT * FROM identities")).includes("@"), "the e-mail address is not in the database: the door gives it at each visit");
  ok((await call("POST", "/api/me", { t: A, body: { accept: NOTICE } })).s === 200 && rows("SELECT * FROM users").length === 1, "a second yes makes no second account");
  await call("POST", "/api/me", { t: B, body: { accept: NOTICE } }); }

// orders from another site
for (const [n, headers] of [["another origin", { origin: "https://evil.example" }], ["no origin", { origin: "" }], ["origin « null »", { origin: "null" }], ["no header of ours (a plain form)", { "x-sainhe": "" }]])
  ok((await Promise.all(ROUTES.filter((r) => r[0] !== "GET").map(([v, p, body]) => call(v, p, { t: A, body, headers })))).every((r) => r.s === 403), `an order from another site is refused: ${n}`);
ok((await call("POST", "/api/me/tickers", { t: A, body: { ticker: "KO" }, headers: { "content-type": "text/plain" } })).s === 400, "a body that is not JSON is refused");

// tickers
{ const r = await call("POST", "/api/me/tickers", { t: A, body: { ticker: " ko " } }); ok(r.s === 201 && r.b.tickers[0].ticker === "KO" && r.b.tickers[0].state === "pending", "a ticker enters the queue, pending", r.b);
  ok((await call("POST", "/api/me/tickers", { t: A, body: { ticker: "KO" } })).s === 200 && rows("SELECT n FROM adds")[0].n === 1, "the same one again changes nothing");
  const wrong = ["", "A".repeat(16), "KO'; DROP TABLE users;--", "<img src=x onerror=alert(1)>", "KO PE", "../me", "é", "KO\u0000", "%27", { $ne: 1 }, ["KO", "PEP"], null, 5e9 + "x".repeat(9)];
  const s = await Promise.all(wrong.map((ticker) => call("POST", "/api/me/tickers", { t: A, body: { ticker } }))); ok(s.every((x) => x.s === 400) && rows("SELECT * FROM tickers").length === 1, `${wrong.length} trapped tickers refused, the database intact`, s.map((x) => x.s));
  ok((await call("POST", "/api/me/tickers", { t: A, body: "{" + "x".repeat(2000) })).s === 400, "a body too long or broken is refused");
  const good2 = ["NESN.SW", "BTC-USD", "^GSPC", "EURUSD=X"]; for (const ticker of good2) await call("POST", "/api/me/tickers", { t: A, body: { ticker } });
  ok((await call("GET", "/api/me", { t: A })).b.tickers.length === 5, "the shapes Yahoo uses pass: " + good2.join(", ")); }

// nobody reads or changes another profile
{ const b = await call("GET", "/api/me", { t: B }); ok(b.b.tickers.length === 0 && !JSON.stringify(b.b).includes("alice"), "Bob sees his empty profile, not Alice's");
  for (const p of ["/api/me?user=alice", "/api/me?id=" + rows("SELECT id FROM users")[0].id, "/api/me/export?subject=alice"]) { const r = await call("GET", p, { t: B, headers: { "x-user": "alice" } }); ok(!/alice|KO/.test(JSON.stringify(r.b)), "asking for Alice's by the address gives Bob's: " + p.split("=")[0]); }
  await call("DELETE", "/api/me/tickers/KO", { t: B }); ok((await call("GET", "/api/me", { t: A })).b.tickers.length === 5, "Bob cannot remove Alice's ticker");
  for (const p of ["/api/me/alice", "/api/me/tickers/KO/x", "/api/me/%E0%A4%A", "/api/me/../me/x"]) ok([404].includes((await call("GET", p, { t: B })).s), "no such address: " + p); 
  const h = (await call("GET", "/api/me", { t: A })).h; ok(/private/.test(h.get("cache-control")) && /no-store/.test(h.get("cache-control")) && !h.get("access-control-allow-origin"), "never kept in a cache, never readable by another site"); }

// the lists a guest makes of SAINHE (26 Dec 2026)
{ const post = (body, t = A) => call("POST", "/api/me/settings", { t, body }), none = { picks: null, indices: null, desk: null, currencies: null, seen: null };
  ok((await call("GET", "/api/me", { t: A })).b.settings === null, "a new guest follows SAINHE's lists: nothing is kept");
  const mine = { ...none, picks: ["NVDA", "NOVO-B.CO"], desk: ["m:vix", "s:Tech & Semis", "c:NVDA"], currencies: ["USD", "EUR", "GBP"], seen: { picks: ["NVDA", "ZTS"], indices: ["^GSPC"] } }, r = await post(mine);
  ok(r.s === 200 && JSON.stringify(r.b.settings) === JSON.stringify(mine), "the lists are kept as sent", r.b.settings);
  ok(JSON.stringify((await call("GET", "/api/me", { t: A })).b.settings) === JSON.stringify(mine) && (await call("GET", "/api/me", { t: B })).b.settings === null, "Alice finds them again, Bob does not see them");
  ok(JSON.stringify((await call("GET", "/api/me/export", { t: A })).b.settings) === JSON.stringify(mine), "the export holds them");
  const wrong = { "an unknown field": { theme: "dark" }, "no company left": { picks: [] }, "81 companies": { picks: Array.from({ length: 81 }, (_, i) => "T" + i) }, "the same one twice": { picks: ["KO", "KO"] }, "a trapped ticker": { picks: ["<b>KO</b>"] }, "a text for a list": { indices: "^GSPC" },
    "a number in a list": { indices: [1] }, "without the euro": { currencies: ["USD", "GBP"] }, "seven currencies": { currencies: ["USD", "EUR", "CHF", "HKD", "GBP", "SEK", "JPY"] }, "a card that is none": { desk: ["x:1"] }, "half of what was seen": { seen: { picks: ["KO"] } }, "a list for the whole": ["KO"] };
  for (const [n, b] of Object.entries(wrong)) ok((await post(b)).s === 400, "refused, nothing changes: " + n);
  ok((await post(JSON.stringify({ picks: ["KO"], x: "y".repeat(13000) }))).s === 400 && JSON.stringify((await call("GET", "/api/me", { t: A })).b.settings) === JSON.stringify(mine), "a body too long is refused, the lists have not moved");
  const eighty = Array.from({ length: 80 }, (_, i) => "ABCDEFGHIJK." + (10 + i)); ok((await post({ picks: eighty, indices: eighty, desk: eighty.map((x) => "c:" + x), seen: { picks: eighty, indices: eighty } })).s === 200, "the longest lists allowed fit");
  ok((await post(none)).b.settings === null && !rows("SELECT * FROM settings").length, "back to SAINHE's lists: the line is erased"); await post(mine); }

// limits
{ ok((await call("POST", "/api/me/tickers", { t: A, body: { ticker: "PEP" } })).s === 429, "a sixth addition in a day is refused");
  env.ACCOUNTS_DB.raw.prepare("INSERT INTO tickers (ticker, asked_at) VALUES ('QUEUED', '')").run();                            // already in the queue: only the last of the three statements guards it
  ok((await call("POST", "/api/me/tickers", { t: A, body: { ticker: "QUEUED" } })).s === 429, "a sixth addition is refused for a ticker already in the queue too");
  const out = await call("DELETE", "/api/me/tickers/BTC-USD", { t: A }); ok(out.b.tickers.length === 4 && (await call("POST", "/api/me/tickers", { t: A, body: { ticker: "PEP" } })).s === 429, "removing one does not give the addition back");
  const many = await Promise.all([..."ABCDEFGHIJ"].map((x) => call("POST", "/api/me/tickers", { t: B, body: { ticker: "T" + x } }))); ok(many.filter((r) => r.s === 201).length === LIMITS.adds_per_day, "ten requests at once: five pass", many.map((r) => r.s));
  const D2 = NOW + 864e5, t2 = await token("bob", { exp: D2 / 1000 + 600 }); for (const x of "KLMNO") await call("POST", "/api/me/tickers", { t: t2, now: D2, body: { ticker: "T" + x } });
  const D3 = D2 + 864e5, t3 = await token("bob", { exp: D3 / 1000 + 600 }), r = await call("POST", "/api/me/tickers", { t: t3, now: D3, body: { ticker: "TZ" } }); ok(r.s === 409 && r.b.error === "limit_user", "an eleventh ticker is refused, with the reason", r.b);
  const q = await call("POST", "/api/me/tickers", { t: t3, now: D3, body: { ticker: "QUEUED" } }); ok(q.s === 409 && q.b.error === "limit_user", "an eleventh one already in the queue is refused too", q.b);
  ok(!rows("SELECT * FROM tickers WHERE ticker = 'TZ'").length && !rows("SELECT * FROM tickers WHERE ticker = 'PEP'").length, "a refused ticker leaves nothing in the queue");
  const free = LIMITS.tickers_in_all - rows("SELECT COUNT(*) n FROM tickers")[0].n; for (let i = 0; i < free; i++) env.ACCOUNTS_DB.raw.prepare("INSERT INTO tickers (ticker, asked_at) VALUES (?, '')").run("Z" + i);
  const D = await token("dora"); await call("POST", "/api/me", { t: D, body: { accept: NOTICE } }); const f = await call("POST", "/api/me/tickers", { t: D, body: { ticker: "NEW" } }); ok(f.s === 409 && f.b.error === "limit_all", `the ${LIMITS.tickers_in_all + 1}st ticker of the site is refused`, f.b);
  ok((await call("POST", "/api/me/tickers", { t: D, body: { ticker: "KO" } })).s === 201, "one already followed by someone still passes");
  // one person cannot fill the queue for the others (security review of 23 Dec 2026)
  const db = env.ACCOUNTS_DB.raw, count = () => rows("SELECT COUNT(*) n FROM tickers")[0].n; db.prepare("DELETE FROM tickers WHERE (ticker LIKE 'Z%' OR ticker = 'QUEUED') AND ticker NOT IN (SELECT ticker FROM follows)").run();
  const E = await token("erin"), start = count(); let k = 0; for (let i = 0; i < 40; i++) { await call("POST", "/api/me", { t: E, body: { accept: NOTICE } }); for (let j = 0; j < 5; j++) await call("POST", "/api/me/tickers", { t: E, body: { ticker: "Q" + k++ } }); await call("DELETE", "/api/me", { t: E, body: { confirm: "delete my account" } }); }
  ok(count() === start, "forty accounts made and erased in a day with 200 invented tickers leave nothing in the queue", [start, count()]);
  await call("POST", "/api/me", { t: E, body: { accept: NOTICE } }); await call("POST", "/api/me/tickers", { t: E, body: { ticker: "QA" } }); await call("DELETE", "/api/me/tickers/QA", { t: E }); ok(!rows("SELECT * FROM tickers WHERE ticker = 'QA'").length, "a ticker removed before its first night leaves the queue at once");
  for (let i = 0; i < 150; i++) db.prepare("INSERT INTO tickers (ticker, asked_at, state, result, orphan_since) VALUES (?, '', 'ready', '{}', '2026-12-20T00:00:00Z')").run("O" + i);
  ok((await call("POST", "/api/me/tickers", { t: E, body: { ticker: "QB" } })).s === 201, "tickers nobody follows any more do not count in the limit of the site");
  ok((await call("POST", "/api/me/tickers", { t: E, body: { ticker: "O1" } })).s === 201 && !rows("SELECT orphan_since o FROM tickers WHERE ticker = 'O1'")[0].o, "one of them followed again comes back");
  const left = LIMITS.tickers_in_all - rows("SELECT COUNT(*) n FROM tickers WHERE orphan_since IS NULL")[0].n; for (let i = 0; i < left; i++) db.prepare("INSERT INTO tickers (ticker, asked_at) VALUES (?, '')").run("Y" + i);
  const g = await call("POST", "/api/me/tickers", { t: E, body: { ticker: "O2" } }); ok(g.s === 409 && g.b.error === "limit_all" && rows("SELECT COUNT(*) n FROM tickers WHERE orphan_since IS NULL")[0].n === LIMITS.tickers_in_all, "coming back does not pass the limit of the site", g.b);
  db.prepare("DELETE FROM tickers WHERE (ticker LIKE 'O%' OR ticker LIKE 'Y%') AND ticker NOT IN (SELECT ticker FROM follows)").run(); await call("DELETE", "/api/me", { t: E, body: { confirm: "delete my account" } }); }

// export, then leaving
{ const e = await call("GET", "/api/me/export", { t: A }); ok(e.s === 200 && e.b.account.email === "alice@example.test" && e.b.tickers.length === 4 && e.b.sign_in.subject === "alice" && /attachment/.test(e.h.get("content-disposition")), "the export holds everything kept, as a file");
  env.ACCOUNTS_DB.raw.prepare("UPDATE tickers SET state = 'ready', result = '{}' WHERE ticker = 'NESN.SW'").run();
  const id = e.b.internal_id; ok((await call("DELETE", "/api/me", { t: A, body: { confirm: "yes" } })).s === 400, "deleting asks for the sentence");
  ok((await call("DELETE", "/api/me", { t: A, body: { confirm: "delete my account" } })).b.deleted === true, "the account is deleted");
  const left = ["users", "identities", "follows", "adds", "tickers", "settings"].filter((t) => JSON.stringify(rows(`SELECT * FROM ${t}`)).match(new RegExp(`${id}|alice`))); ok(!left.length, "nothing of Alice is left in any table", left);
  ok(rows("SELECT orphan_since o FROM tickers WHERE ticker = 'NESN.SW'")[0].o && !rows("SELECT orphan_since o FROM tickers WHERE ticker = 'KO'")[0].o, "a ticker nobody follows any more is marked for removal, the others stay");
  ok((await call("GET", "/api/me", { t: A })).b.account === null, "coming back starts from nothing"); }

// 50 places
{ const n = rows("SELECT COUNT(*) n FROM users")[0].n; for (let i = n; i < LIMITS.users; i++) env.ACCOUNTS_DB.raw.prepare("INSERT INTO users VALUES (?, '', '')").run("u" + i);
  const r = await call("POST", "/api/me", { t: await token("late"), body: { accept: NOTICE } }); ok(r.s === 403 && r.b.error === "full" && !rows("SELECT * FROM identities WHERE subject = 'late'").length, "the 51st account is refused", r.b);
  const [x, y] = await Promise.all([0, 1].map(() => call("POST", "/api/me", { t: B, body: { accept: NOTICE } }))); ok(x.s === 200 && y.s === 200, "someone who has a place keeps it"); }
console.log(`accounts: ${fails ? fails + " to fix" : "all good"}`); process.exit(fails ? 1 : 0);
