/* A local database and a local sign-in door for the tests of the accounts (test_accounts.mjs, test_profile.mjs). No network. */
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";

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
