/* The profile page in a real browser, with the real account code, a local database and a local sign-in door:
 * create, follow, remove, export, delete; closed and signed-out states; phone and desktop; keyboard; night theme.
 *   node tests_front/test_profile.mjs [output folder]        No network. Node 22.13+ and Chrome. */
import http from "node:http"; import { readFileSync, writeFileSync, existsSync } from "node:fs"; import { join, extname } from "node:path";
import { openChrome } from "./content_contract.mjs"; import { d1, door, token, TEAM, AUD } from "./local_accounts.mjs"; import { handleMe } from "../edge/accounts.js";

const OUT = process.argv[2] || "output"; let fails = 0; const ok = (c, n, w = "") => { fails += !c; console.log(c ? "✓" : "✗", n, c ? "" : "→ " + JSON.stringify(w)); };
if (!existsSync(join(OUT, "profile.html"))) { console.log("✗ no profile.html: build with GITHUB_REF_NAME=night"); process.exit(1); }
const TYPE = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".png": "image/png", ".svg": "image/svg+xml" }, sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function site() {                                     // Cloudflare in small: the files, and /api/me behind the door
  const S = { env: { ACCOUNTS_DB: d1(), ACCESS_TEAM_DOMAIN: TEAM, ACCESS_AUD: AUD, REGISTRATION_MODE: "invite" }, who: "alice" };
  const srv = http.createServer(async (q, a) => { const url = `http://${q.headers.host}${q.url}`, p = new URL(url).pathname;
    if (p.startsWith("/api/me")) { const b = []; for await (const c of q) b.push(c); const h = new Headers(q.headers); if (S.who) h.set("cf-access-jwt-assertion", await token(S.who, { exp: 9e9 }));
      const r = await handleMe(new Request(url, { method: q.method, headers: h, ...(b.length ? { body: Buffer.concat(b) } : {}) }), S.env, { fetcher: door.fetcher }); a.writeHead(r.status, Object.fromEntries(r.headers)); return a.end(await r.text()); }
    let f = join(OUT, p === "/" ? "index.html" : p); if (!existsSync(f)) f += ".html"; if (!existsSync(f)) { a.writeHead(404); return a.end(); }
    a.writeHead(200, { "content-type": TYPE[extname(f)] || "application/octet-stream" }); a.end(readFileSync(f)); });
  await new Promise((r) => srv.listen(0, "127.0.0.1", r)); S.url = `http://127.0.0.1:${srv.address().port}`; S.close = () => srv.close(); return S;
}
async function run(name, w, h, touch) {
  const S = await site(), C = await openChrome(), errs = [], say = (c, n, x) => ok(c, `${name}: ${n}`, x);
  try {
    const { targetId } = await C.send("Target.createTarget", { url: "about:blank" }), { sessionId: X } = await C.send("Target.attachToTarget", { targetId, flatten: true }), s = (m, p) => C.send(m, p, X);
    C.on((m) => { if (m.sessionId === X && m.method === "Runtime.exceptionThrown") errs.push(m.params.exceptionDetails.exception?.description?.slice(0, 200)); });
    await s("Runtime.enable"); await s("Page.enable"); await s("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: touch }); await s("Page.addScriptToEvaluateOnNewDocument", { source: "try{localStorage.sainhe_onboarded='1'}catch(e){}" });
    const js = async (e) => { const r = await s("Runtime.evaluate", { expression: `(async()=>{const $=i=>document.getElementById(i),vis=i=>$(i).checkVisibility();${e}})()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
    const until = async (e) => { for (let i = 0; i < 60; i++) { if (await js(`return !!(${e})`).catch(() => false)) return true; await sleep(100); } return false; };
    const open = async () => { await s("Page.navigate", { url: S.url + "/profile" }); await until(`$("pf-state")&&!/^Looking/.test($("pf-state").textContent)`); };
    const type = async (id, t) => { await js(`$("${id}").focus();$("${id}").value=""`); await s("Input.insertText", { text: t }); }, enter = async () => { for (const t of ["keyDown", "keyUp"]) await s("Input.dispatchKeyEvent", { type: t, key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, ...(t === "keyDown" ? { text: "\r" } : {}) }); };
    const listed = () => js(`return [...document.querySelectorAll("#pf-list b")].map(e=>e.textContent)`);

    const env = S.env; S.env = {}; await open(); say(await js(`return /not open yet/.test($("pf-state").textContent)&&!vis("pf-new")&&!vis("pf-ticks")&&!vis("pf-data")`), "accounts closed: the page says so and shows no form"); S.env = env;
    S.who = ""; await open(); say(await js(`return /not signed in/.test($("pf-state").textContent)&&!vis("pf-ticks")`), "signed out: the page says what to do"); S.who = "alice";
    await open(); say(await js(`return vis("pf-new")&&$("pf-make").disabled&&$("pf-mail").textContent==="alice@example.test"`), "first visit: nothing kept, the button waits for the notice to be read");
    await js(`$("pf-ok").click();$("pf-make").click()`); say(await until(`vis("pf-ticks")&&vis("pf-data")&&!vis("pf-new")`), "the account is created"); say(await js(`return vis("pf-none")&&document.activeElement.id==="pf-in"`), "an empty list says so, the cursor waits in the field");
    await type("pf-in", "ko"); await enter(); say(await until(`document.querySelectorAll("#pf-list li").length===1`) && (await js(`return /Waiting for tonight/.test($("pf-list").textContent)`)), "Enter adds the ticker, waiting for the night", await listed());
    await type("pf-in", "<b>x"); await enter(); say(await until(`/1 to 15 characters/.test($("pf-say").textContent)`) && (await listed()).length === 1, "a wrong ticker: the reason is written, nothing is added");
    env.ACCOUNTS_DB.raw.prepare("UPDATE tickers SET state='ready', updated_at='2026-12-24', result=? WHERE ticker='KO'").run(JSON.stringify({ lines: [{ label: "Close", text: "<img src=x onerror=window.bad=1> USD 70" }, { label: "Accounts read at", text: "https://www.sec.gov/Archives/edgar/data/21344/000162828026010047/" }] }));
    env.ACCOUNTS_DB.raw.prepare("INSERT INTO tickers VALUES ('ZZZZ','na','unknown to Yahoo Finance','','2026-12-24',NULL,NULL)").run(); env.ACCOUNTS_DB.raw.prepare("INSERT INTO follows SELECT id,'ZZZZ','2030' FROM users").run();
    await open(); say(await js(`return /Ready/.test($("pf-list").textContent)&&/No figures: unknown to Yahoo Finance/.test($("pf-list").textContent)&&!window.bad&&!$("pf-list").querySelector("img")`), "ready and « no figures » with the reason; text from the server stays text");
    say(await js(`return document.documentElement.scrollWidth<=${w}&&[...document.querySelectorAll("#pf button,#pf .pf-link,#pf input[type=text]")].filter(e=>e.checkVisibility()).every(e=>e.getBoundingClientRect().height>=43.5)`), "nothing overflows, every control is 44 px high");
    if (process.env.SHOT) writeFileSync(`${process.env.SHOT}/profile_${name}.png`, Buffer.from((await s("Page.captureScreenshot", { format: "png" })).data, "base64"));
    for (const t of ["light", "dark"]) say(await js(`document.documentElement.dataset.theme="${t}";await new Promise(r=>setTimeout(r,350));const P=c=>c.match(/[\\d.]+/g).map(Number),L=c=>{const f=P(c).slice(0,3).map(v=>(v/=255)<=.03928?v/12.92:((v+.055)/1.055)**2.4);return .2126*f[0]+.7152*f[1]+.0722*f[2]};
      return [...document.querySelectorAll("#pf :is(p,h1,h2,b,small,label,button,a)")].filter(e=>e.checkVisibility()&&e.textContent.trim()).filter(e=>{let b=e;while(b&&!(P(getComputedStyle(b).backgroundColor)[3]??1))b=b.parentElement;const x=L(getComputedStyle(e).color),y=L(getComputedStyle(b||document.body).backgroundColor);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)<4.5}).map(e=>e.textContent.slice(0,30))`).then((x) => !x.length), `${t} theme: every text reads`);
    await js(`[...document.querySelectorAll("#pf-list button")].find(b=>/KO/.test(b.getAttribute("aria-label"))).click()`); say(await until(`document.querySelectorAll("#pf-list li").length===1`) && (await listed())[0] === "ZZZZ", "Remove takes the right ticker out");
    say(await js(`const r=await fetch($("pf-data").querySelector("a").href),t=await r.text();return r.ok&&/ZZZZ/.test(t)&&/attachment/.test(r.headers.get("content-disposition"))`), "the export link gives the file");
    say(await js(`return $("pf-gone").disabled`), "the delete button waits for the sentence"); await type("pf-del", "delete my account"); await js(`$("pf-gone").click()`);
    say(await until(`/are erased/.test($("pf-state").textContent)`) && !env.ACCOUNTS_DB.raw.prepare("SELECT * FROM users").all().length && (await js(`return !vis("pf-ticks")`)), "the account is erased, the page says so");
    say(!errs.length, "no script error", errs);
  } finally { S.close(); await C.close?.(); }
}
await Promise.all([run("desktop", 1440, 900, false), run("phone", 390, 844, true)]);
console.log(`profile: ${fails ? fails + " to fix" : "all good"}`); process.exit(fails ? 1 : 0);
