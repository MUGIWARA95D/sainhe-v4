/* /api/me — the account of the person signed in, and nothing else (23 Dec 2026; database: accounts.sql, who is signed in: auth.js).
 *   GET    /api/me                   the profile, or { account: null } before it exists
 *   POST   /api/me                   { accept: NOTICE } creates it: nothing is stored before that yes
 *   DELETE /api/me                   { confirm: "delete my account" } erases it at once
 *   GET    /api/me/export            everything kept about the person, as a file
 *   POST   /api/me/tickers           { ticker } puts it in the night's queue: no call to Yahoo ever starts from here
 *   DELETE /api/me/tickers/TICKER
 * No route takes a user id. Closed as long as the database and the door are not both set. */
import { whoIs } from "./auth.js";

export const LIMITS = { users: 50, tickers_per_user: 10, tickers_in_all: 150, adds_per_day: 5 };
export const NOTICE = "2026-12-23";                         // date of the privacy notice accepted
const TICKER = /^[A-Z0-9^][A-Z0-9.^=-]{0,14}$/;
const out = (status, body, more = {}) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "private, no-store",
  "x-content-type-options": "nosniff", "vary": "Cookie, Cf-Access-Jwt-Assertion", ...more } });
/* the queue counts the tickers somebody follows. One nobody follows any more keeps its figures 30 days; one never computed leaves at once,
 * so that adding and removing, or making and erasing an account, never fills the queue for the others (23 Dec 2026) */
const IN_QUEUE = "(SELECT COUNT(*) FROM tickers WHERE orphan_since IS NULL)", NEVER_COMPUTED = "DELETE FROM tickers WHERE orphan_since IS NOT NULL AND result IS NULL AND ticker NOT IN (SELECT ticker FROM follows)";
const no = (status, error, message) => out(status, { error, message });

async function body(request) {
  if (!/^application\/json\b/i.test(request.headers.get("content-type") || "")) return null;
  const t = await request.text(); if (t.length > 1000) return null;
  try { const o = JSON.parse(t); return o && typeof o === "object" && !Array.isArray(o) ? o : null; } catch { return null; }
}

async function profile(db, user, email) {
  const { results } = await db.prepare("SELECT f.ticker, f.added_at, t.state, t.reason, t.updated_at, t.result FROM follows f JOIN tickers t ON t.ticker = f.ticker WHERE f.user_id = ? ORDER BY f.added_at, f.ticker").bind(user.id).all();
  return { account: { email, created_at: user.created_at, notice: user.notice }, limits: LIMITS,
    tickers: results.map((r) => ({ ...r, result: r.result ? JSON.parse(r.result) : null })) };
}

export async function handleMe(request, env, deps = {}) {
  const url = new URL(request.url), db = env.ACCOUNTS_DB, mode = env.REGISTRATION_MODE || "closed", verb = request.method, now = new Date(deps.now ?? Date.now()).toISOString();
  if (!db || !env.ACCESS_TEAM_DOMAIN || !env.ACCESS_AUD || !["invite", "public"].includes(mode)) return no(503, "closed", "Accounts are not open.");
  const who = await whoIs(request, env, deps); if (!who) return no(401, "signed_out", "Sign in first.");
  if (verb !== "GET") {                                     // an order must come from a page of this site: another site can neither set this header nor hide its origin
    if (request.headers.get("origin") !== url.origin || request.headers.get("x-sainhe") !== "1") return no(403, "other_site", "This request did not come from SAINHE.");
  }
  let path; try { path = url.pathname.replace(/^\/api\/me\/?/, "").split("/").filter(Boolean).map(decodeURIComponent); } catch { return no(404, "not_found", "No such address."); }
  const user = await db.prepare("SELECT u.id, u.created_at, u.notice FROM identities i JOIN users u ON u.id = i.user_id WHERE i.provider = ? AND i.subject = ?").bind(who.provider, who.subject).first();

  if (!path.length && verb === "GET") return out(200, user ? await profile(db, user, who.email) : { account: null, email: who.email, notice: NOTICE, limits: LIMITS });
  if (!path.length && verb === "POST") {
    if (user) return out(200, await profile(db, user, who.email));
    if ((await body(request))?.accept !== NOTICE) return no(400, "notice", "Read and accept the privacy notice first.");
    const id = crypto.randomUUID();                         // both lines or none; two clicks at once: the second finds the sign-in taken and changes nothing
    try {
      const [made] = await db.batch([
        db.prepare("INSERT INTO users (id, created_at, notice) SELECT ?, ?, ? WHERE (SELECT COUNT(*) FROM users) < ?").bind(id, now, NOTICE, LIMITS.users),
        db.prepare("INSERT INTO identities (provider, subject, user_id) SELECT ?, ?, id FROM users WHERE id = ?").bind(who.provider, who.subject, id)]);
      if (!made.meta.changes) return no(403, "full", `All ${LIMITS.users} places are taken.`);
    } catch { return no(409, "again", "The account was being created: load the page again."); }
    return out(201, await profile(db, { id, created_at: now, notice: NOTICE }, who.email));
  }
  if (!user) return no(404, "no_account", "There is no account yet.");

  if (!path.length && verb === "DELETE") {
    if ((await body(request))?.confirm !== "delete my account") return no(400, "confirm", "Write « delete my account » to confirm.");
    await db.batch([
      db.prepare("DELETE FROM follows WHERE user_id = ?").bind(user.id), db.prepare("DELETE FROM adds WHERE user_id = ?").bind(user.id),
      db.prepare("DELETE FROM identities WHERE user_id = ?").bind(user.id), db.prepare("DELETE FROM users WHERE id = ?").bind(user.id),
      db.prepare("UPDATE tickers SET orphan_since = ? WHERE orphan_since IS NULL AND ticker NOT IN (SELECT ticker FROM follows)").bind(now), db.prepare(NEVER_COMPUTED)]);
    return out(200, { deleted: true });
  }
  if (path.length === 1 && path[0] === "export" && verb === "GET") {
    const { results } = await db.prepare("SELECT day, n FROM adds WHERE user_id = ?").bind(user.id).all();
    return out(200, { exported_at: now, ...(await profile(db, user, who.email)), sign_in: { provider: who.provider, subject: who.subject }, internal_id: user.id, additions_counted: results },
      { "content-disposition": 'attachment; filename="sainhe-my-data.json"' });
  }
  if (path[0] === "tickers" && path.length === 1 && verb === "POST") {
    const t = String((await body(request))?.ticker ?? "").trim().toUpperCase(), day = now.slice(0, 10);
    if (!TICKER.test(t)) return no(400, "format", "A ticker has 1 to 15 characters: letters, digits, and . - = ^");
    const one = (q, ...v) => db.prepare(q).bind(...v).first("n");
    if (await one("SELECT COUNT(*) n FROM follows WHERE user_id = ? AND ticker = ?", user.id, t)) return out(200, await profile(db, user, who.email));
    // the limits sit inside the writes themselves: ten requests at once cannot pass where one would not
    const [, , added] = await db.batch([
      db.prepare("DELETE FROM adds WHERE user_id = ? AND day <> ?").bind(user.id, day),
      db.prepare("INSERT INTO tickers (ticker, asked_at) SELECT ?1, ?2 WHERE " + IN_QUEUE + " < ?3 AND (SELECT COUNT(*) FROM follows WHERE user_id = ?4) < ?5 AND COALESCE((SELECT n FROM adds WHERE user_id = ?4 AND day = ?6), 0) < ?7 ON CONFLICT (ticker) DO NOTHING")
        .bind(t, now, LIMITS.tickers_in_all, user.id, LIMITS.tickers_per_user, day, LIMITS.adds_per_day),
      db.prepare("INSERT INTO follows (user_id, ticker, added_at) SELECT ?1, ticker, ?2 FROM tickers WHERE ticker = ?3 AND (SELECT COUNT(*) FROM follows WHERE user_id = ?1) < ?4 AND COALESCE((SELECT n FROM adds WHERE user_id = ?1 AND day = ?5), 0) < ?6 AND (orphan_since IS NULL OR " + IN_QUEUE + " < ?7) ON CONFLICT DO NOTHING")
        .bind(user.id, now, t, LIMITS.tickers_per_user, day, LIMITS.adds_per_day, LIMITS.tickers_in_all),
      db.prepare("INSERT INTO adds (user_id, day, n) SELECT ?1, ?2, 1 WHERE EXISTS (SELECT 1 FROM follows WHERE user_id = ?1 AND ticker = ?3 AND added_at = ?4) ON CONFLICT (user_id, day) DO UPDATE SET n = n + 1").bind(user.id, day, t, now),
      db.prepare("UPDATE tickers SET orphan_since = NULL WHERE ticker = ? AND ticker IN (SELECT ticker FROM follows)").bind(t)]);
    if (added.meta.changes) return out(201, await profile(db, user, who.email));
    if (await one("SELECT COUNT(*) n FROM follows WHERE user_id = ?", user.id) >= LIMITS.tickers_per_user) return no(409, "limit_user", `You follow ${LIMITS.tickers_per_user} tickers, the most allowed: remove one first.`);
    if (((await one("SELECT n FROM adds WHERE user_id = ? AND day = ?", user.id, day)) || 0) >= LIMITS.adds_per_day) return no(429, "limit_day", `${LIMITS.adds_per_day} additions a day at most: come back tomorrow.`);
    return no(409, "limit_all", "The night queue is full for now.");
  }
  if (path[0] === "tickers" && path.length === 2 && verb === "DELETE") {
    await db.batch([db.prepare("DELETE FROM follows WHERE user_id = ? AND ticker = ?").bind(user.id, path[1]),
      db.prepare("UPDATE tickers SET orphan_since = ? WHERE ticker = ? AND orphan_since IS NULL AND ticker NOT IN (SELECT ticker FROM follows)").bind(now, path[1]), db.prepare(NEVER_COMPUTED)]);
    return out(200, await profile(db, user, who.email));
  }
  return no(["GET", "POST", "DELETE"].includes(verb) ? 404 : 405, "not_found", "No such address.");
}
