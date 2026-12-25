/* A measure that sees nothing is worse than none. This page holds one known fault for each measure: every one must be seen.
 *   node tests_front/test_measures.mjs */
import { createServer } from "node:http";
import { execFile } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const here = (f) => fileURLToPath(new URL(f, import.meta.url)), html = readFileSync(here("bad_page/index.html"));
const srv = createServer((q, r) => { if (q.url.startsWith("/js/")) { r.writeHead(200, { "content-type": "text/javascript" }); return r.end('function later(){localStorage.setItem("key_in_a_file","1")}'); } const ok = q.url === "/" || q.url.startsWith("/?"); r.writeHead(ok ? 200 : 404, { "content-type": "text/html" }); r.end(ok ? html : "absent"); }); await new Promise((r) => srv.listen(0, "127.0.0.1", r));
const url = `http://127.0.0.1:${srv.address().port}`, run = (f) => new Promise((ok, ko) => execFile(process.execPath, [here(f), url, "/"], { timeout: 120000, maxBuffer: 1e7 }, (e, o) => (e && !o ? ko(e) : ok(JSON.parse(o)))));
const [a, b] = await Promise.all([run("measure_pages.mjs"), run("measure_reader.mjs")]); srv.close();
const MUST = { a: ["contrast_light", "contrast_dark", "tiny_text", "small_targets", "overflow", "cut_text", "bad_words", "empty_charts", "js_errors", "bad_requests", "no_name", "no_label", "headings", "double_ids"],
  b: ["long_sentences", "unexplained_terms", "french_left", "double_words", "charts_no_source", "no_focus_ring", "keyboard_traps", "reflow_320", "tablet_overflow", "landscape_covered", "endless_motion", "words_without_script", "broken_without_data", "cookies", "undeclared_storage", "inline_script_kb"] };
let bad = 0; for (const [s, r] of [["a", a], ["b", b]]) for (const k of MUST[s]) if (!(r[k]?.value > 0)) { bad++; console.log(`✗ set ${s.toUpperCase()}, ${k}: the known fault is not seen`); }
// the exception for the dots of the ownership map is no wider than that map
if (!a.small_targets.where.join(" | ").includes("small-dot")) { bad++; console.log("✗ small_targets: a small round button outside #ow-svg is not seen"); }
// a ring may be drawn on a layer of the button (a whole card): seen there, but only if it comes with the focus
const blind = b.no_focus_ring.where.join(" | ");
if (!blind.includes("painted")) { bad++; console.log("✗ no_focus_ring: an outline that is always there is taken for a ring"); }
if (blind.includes("stretched")) { bad++; console.log("✗ no_focus_ring: a ring drawn on ::after is not seen (false alarm)"); }
if (!b.undeclared_storage.where.includes("key_in_a_file")) { bad++; console.log("✗ undeclared_storage: a key kept by a script file is not seen"); }
// a sentence ends after a figure, an acronym, a closing quote or at the end of a line too, and may begin with a name in camelCase; a long one stays long whatever it holds
const long = b.long_sentences.where.join(" | ");
if (!long.includes("Truly long") || b.long_sentences.value !== 2) { bad++; console.log("✗ long_sentences: two are truly too long,", b.long_sentences.value, "seen —", long); }
if (long.includes("Short ones")) { bad++; console.log("✗ long_sentences: short sentences are counted as one (false alarm) —", long); }
if (b.landscape_covered.value < 40) { bad++; console.log("✗ landscape_covered:", b.landscape_covered.value); }
console.log(`measures: ${MUST.a.length + MUST.b.length - bad}/${MUST.a.length + MUST.b.length} known faults seen`); process.exit(bad ? 1 : 0);
