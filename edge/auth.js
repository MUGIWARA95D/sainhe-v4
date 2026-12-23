/* Who is signed in: the ONLY file that knows (23 Dec 2026). Today the door is Cloudflare Access (a code by e-mail, on invitation).
 * Another door later (passkeys, Google) returns the same { provider, subject, email } and no profile changes.
 * The identity comes from a signed token checked here, never from a parameter, a body or an unsigned header. */
const b64 = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(s.length / 4) * 4, "=")), (c) => c.charCodeAt(0));
const json = (s) => JSON.parse(new TextDecoder().decode(b64(s)));
const KEYS = new Map();                                     // team → { at, keys }: Cloudflare renews its keys every six weeks

async function key(team, kid, fetcher, now) {
  let k = KEYS.get(team);
  if (!k || now - k.at > 3600e3 || (!k.keys[kid] && now - k.at > 60e3)) {        // an unknown key asks again, once a minute at most
    const r = await fetcher(`https://${team}/cdn-cgi/access/certs`); if (!r.ok) throw new Error("keys");
    k = { at: now, keys: Object.fromEntries((await r.json()).keys.map((x) => [x.kid, x])) }; KEYS.set(team, k);
  }
  return k.keys[kid] && crypto.subtle.importKey("jwk", k.keys[kid], { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
}

/** { provider, subject, email } of the person signed in, or null. Any doubt is null. */
export async function whoIs(request, env, { fetcher = fetch, now = Date.now() } = {}) {
  const team = env.ACCESS_TEAM_DOMAIN, aud = env.ACCESS_AUD, token = request.headers.get("cf-access-jwt-assertion");
  if (!team || !aud || !token || token.length > 8192 || !/^[a-z0-9-]+\.cloudflareaccess\.com$/.test(team)) return null;
  try {
    const [h, p, s, more] = token.split("."); if (!s || more !== undefined) return null;
    const head = json(h), t = json(p), sec = now / 1000;
    if (head.alg !== "RS256" || typeof head.kid !== "string") return null;       // « none » and shared-secret signatures are refused
    const k = await key(team, head.kid, fetcher, now);
    if (!k || !(await crypto.subtle.verify("RSASSA-PKCS1-v1_5", k, b64(s), new TextEncoder().encode(`${h}.${p}`)))) return null;
    if (t.iss !== `https://${team}` || ![].concat(t.aud).includes(aud)) return null;
    if (!(typeof t.exp === "number" && t.exp > sec) || (typeof t.nbf === "number" && t.nbf > sec + 60)) return null;
    if (t.type !== "app" || typeof t.sub !== "string" || !t.sub || typeof t.email !== "string" || !t.email) return null;   // a machine's token has no person behind it
    return { provider: "access", subject: t.sub, email: t.email };
  } catch { return null; }
}
