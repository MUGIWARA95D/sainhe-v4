/* A local database and a local sign-in door for the tests of the accounts (test_accounts.mjs, test_profile.mjs, test_guest.mjs). No network. */
import { DatabaseSync } from "node:sqlite";
import { readFileSync, existsSync } from "node:fs"; import http from "node:http"; import { join, extname } from "node:path";
import { handleMe } from "../edge/accounts.js";

// Cloudflare D1's interface over node:sqlite
export function d1() {
  const db = new DatabaseSync(":memory:"); db.exec("PRAGMA foreign_keys = ON"); db.exec(readFileSync(new URL("../edge/accounts.sql", import.meta.url), "utf8"));
  const prepare = (sql) => { let v = []; const nums = /\?\d/.test(sql), q = nums ? sql.replace(/\?(\d+)/g, ":p$1") : sql;
    const args = () => nums ? [Object.fromEntries(v.map((x, i) => ["p" + (i + 1), x]).filter(([k]) => new RegExp(`:${k}\\b`).test(q)))] : v;
    const st = { bind: (...x) => { v = x; return st; }, all: async () => ({ results: db.prepare(q).all(...args()).map((r) => ({ ...r })) }), _run: () => ({ meta: { changes: Number(db.prepare(q).run(...args()).changes) } }),
      first: async (c) => { const r = db.prepare(q).get(...args()); return r ? (c ? r[c] : { ...r }) : null; }, run: async () => st._run() };
    return st; };
  return { raw: db, prepare, batch: async (l) => { db.exec("BEGIN"); try { const r = l.map((s) => s._run()); db.exec("COMMIT"); return r; } catch (e) { db.exec("ROLLBACK"); throw e; } } };
}
export const TEAM = "sainhe-test.cloudflareaccess.com", AUD = "a".repeat(64), NOW = Date.parse("2026-12-23T12:00:00Z"), SITE = "https://night.sainhe.workers.dev";
const pair = () => crypto.subtle.generateKey({ name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" }, true, ["sign", "verify"]);
export const good = await pair(), thief = await pair(), jwk = { ...(await crypto.subtle.exportKey("jwk", good.publicKey)), kid: "k1" };
export const door = { asked: 0 }; door.fetcher = async (u) => { door.asked++; return new Response(JSON.stringify(u === `https://${TEAM}/cdn-cgi/access/certs` ? { keys: [jwk] } : {}), { status: u.startsWith(`https://${TEAM}/`) ? 200 : 500 }); };
export const u64 = (b) => Buffer.from(b).toString("base64url");
export async function token(sub, { k = good, head = {}, ...more } = {}) {
  const h = u64(JSON.stringify({ alg: "RS256", kid: "k1", ...head })), p = u64(JSON.stringify({ iss: `https://${TEAM}`, aud: [AUD], exp: NOW / 1000 + 600, nbf: NOW / 1000, type: "app", sub, email: `${sub}@example.test`, ...more }));
  return `${h}.${p}.${u64(await crypto.subtle.sign("RSASSA-PKCS1-v1_5", k.privateKey, new TextEncoder().encode(`${h}.${p}`)))}`;
}
/* Cloudflare in small: the files of a build with the site's own script policy, and /api/me behind the door. S.who: who is signed in, "" for nobody */
const TYPE = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".png": "image/png", ".svg": "image/svg+xml" };
export async function site(out) {
  const S = { env: { ACCOUNTS_DB: d1(), ACCESS_TEAM_DOMAIN: TEAM, ACCESS_AUD: AUD, REGISTRATION_MODE: "invite" }, who: "alice", asked: [], files: {} };
  const csp = (/Content-Security-Policy: (.*)/.exec(readFileSync(join(out, "_headers"), "utf8")) || [])[1];
  const srv = http.createServer(async (q, a) => { const url = `http://${q.headers.host}${q.url}`, p = decodeURIComponent(new URL(url).pathname); S.asked.push(q.method + " " + p);
    if (p.startsWith("/api/me")) { const b = []; for await (const c of q) b.push(c); const h = new Headers(q.headers); if (S.who) h.set("cf-access-jwt-assertion", await token(S.who, { exp: 9e9 }));
      const r = await handleMe(new Request(url, { method: q.method, headers: h, ...(b.length ? { body: Buffer.concat(b) } : {}) }), S.env, { fetcher: door.fetcher, now: S.now }); a.writeHead(r.status, Object.fromEntries(r.headers)); return a.end(await r.text()); }
    let f = join(out, p === "/" ? "index.html" : p); if (!existsSync(f)) f += ".html"; if (!existsSync(f)) { a.writeHead(404); return a.end(); }
    const change = S.files[p]; a.writeHead(200, { "content-type": TYPE[extname(f)] || "application/octet-stream", "content-security-policy": csp }); a.end(change ? change(readFileSync(f, "utf8")) : readFileSync(f)); });
  await new Promise((r) => srv.listen(0, "127.0.0.1", r)); S.url = `http://127.0.0.1:${srv.address().port}`; S.close = () => srv.close(); return S;
}
