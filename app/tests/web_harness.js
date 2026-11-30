// Runs app/web/index.html's own <script> in Node against a tiny fake DOM + fetch, then prints the card's state as JSON.
// Used by app/tests/test_web.py (skipped when node is absent). No network: fetch reads files from the fixtures dir.
//
//   node web_harness.js <index.html> <fixtures dir> [query] [ACTION ARG] ...
// Actions run in order after the first load settles; a snapshot is taken after each click and each wait.
//   --click N / --click-filter N   press picker / filter button N, then let the card settle
//   --click-nowait N               press picker button N without waiting (to race a second click)
//   --click-in ID:N                press the Nth button (depth-first) anywhere inside element #ID, then settle
//   --fail URL                     every later fetch of URL answers HTTP 500 (broke while the tab was open)
//   --delay URL:MS                 every later fetch of URL answers after MS milliseconds (a slow load)
//   --stall URL                    every later fetch of URL never settles (a load that hangs forever)
//   --wait MS                      sleep, then snapshot
//
// innerHTML is stored as the raw string the card built; the Python test parses it, so an escaping bug shows up as a
// real tag. esc() goes through textContent -> innerHTML, serialized like the HTML spec does for a text node.
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm");
const [indexPath, fixturesDir, ...rest] = process.argv.slice(2);
const query = rest[0] && !rest[0].startsWith("--") ? rest.shift() : "";
const actions = [];
for (let i = 0; i < rest.length; i++) actions.push([rest[i], rest[++i]]);
const failing = new Set(), stalled = new Set(), delays = {};

const escText = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/ /g, "&nbsp;");

class El {
  constructor(tag, id) { this.tagName = tag; this.id = id || ""; this.children = []; this._text = null; this._html = null;
    this.className = ""; this.attrs = {}; this.style = {}; this.hidden = false; this.disabled = false; this.title = "";
    this.listeners = {}; this.onclick = null; this.type = ""; }
  set textContent(t) { this._text = String(t); this._html = null; this.children = []; }
  get textContent() { return this._text !== null ? this._text : this.children.map(c => typeof c === "string" ? c : c.textContent).join(""); }
  set innerHTML(h) { this._html = String(h); this._text = null; this.children = []; }
  get innerHTML() { return this._html !== null ? this._html : escText(this.textContent); }
  append(...xs) { this._text = null; this._html = null; this.children.push(...xs); }
  appendChild(x) { this.append(x); return x; }
  replaceChildren(...xs) { this._text = null; this._html = null; this.children = [...xs]; }
  get firstChild() { return this.children[0] || null; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  addEventListener(k, f) { this.listeners[k] = f; }
  dump() { return { tag: this.tagName, id: this.id, className: this.className, text: this.textContent, html: this._html,
    attrs: { ...this.attrs }, title: this.title, disabled: this.disabled, hidden: this.hidden,
    children: this.children.map(c => typeof c === "string" ? { text: c } : c.dump()) }; }
}

const html = fs.readFileSync(indexPath, "utf8");
const ids = [...html.matchAll(/\sid="([^"]+)"/g)].map(m => m[1]);
const byId = Object.fromEntries(ids.map(id => [id, new El("x", id)]));
const document = { getElementById: id => byId[id] || null, createElement: tag => new El(tag) };
const fetchLog = [];
async function fetch(url, opts) {
  fetchLog.push({ url, cache: opts && opts.cache });
  if (stalled.has(url)) return new Promise(() => {});      // no timer: node still exits once the actions are done
  if (delays[url]) await new Promise(r => setTimeout(r, delays[url]));
  if (failing.has(url)) return { ok: false, status: 500, json: async () => { throw new Error("500"); } };
  const rel = String(url).replace(/^fixtures\//, "");
  const file = path.join(fixturesDir, rel);
  if (!/^fixtures\//.test(url) || rel.includes("/") || !fs.existsSync(file))
    return { ok: false, status: 404, json: async () => { throw new Error("404"); } };
  const body = fs.readFileSync(file, "utf8");
  return { ok: true, status: 200, json: async () => JSON.parse(body) };
}
const script = (html.match(/<script>([\s\S]*?)<\/script>/) || [])[1];
const ctx = { document, window: {}, location: { search: query }, fetch, console, setTimeout, Promise, String, Number,
  Object, Array, JSON, Error, Set, encodeURIComponent, decodeURIComponent };
vm.createContext(ctx);
vm.runInContext(script, ctx, { filename: "index.html<script>" });

const settle = () => new Promise(r => setTimeout(r, 30));
(async () => {
  await settle();
  const snaps = [];
  const snap = () => ({ fetches: fetchLog.splice(0), els: Object.fromEntries(Object.entries(byId).map(([k, v]) => [k, v.dump()])) });
  snaps.push(snap());
  for (const [kind, arg] of actions) {
    if (kind === "--fail") { failing.add(arg); continue; }
    if (kind === "--stall") { stalled.add(arg); continue; }
    if (kind === "--delay") { const i = arg.lastIndexOf(":"); delays[arg.slice(0, i)] = Number(arg.slice(i + 1)); continue; }
    if (kind === "--wait") { await new Promise(r => setTimeout(r, Number(arg))); snaps.push(snap()); continue; }
    if (kind === "--click-in") {
      const i = arg.lastIndexOf(":"), root = byId[arg.slice(0, i)], found = [];
      const walk = el => { for (const c of el.children) if (typeof c !== "string") { if (c.tagName === "button") found.push(c); walk(c); } };
      if (!root) throw new Error("no element " + arg);
      walk(root);
      const b = found[Number(arg.slice(i + 1))];
      if (!b) throw new Error("no button " + arg);
      b.onclick(); await settle(); snaps.push(snap()); continue;
    }
    const parent = kind === "--click" || kind === "--click-nowait" ? byId.picker : kind === "--click-filter" ? byId.filters : null;
    if (!parent) throw new Error("unknown action " + kind);
    const b = parent.children.filter(c => typeof c !== "string" && c.tagName === "button")[Number(arg)];
    if (!b) throw new Error("no button " + arg + " for " + kind);
    b.onclick();
    if (kind !== "--click-nowait") { await settle(); snaps.push(snap()); }
  }
  process.stdout.write(JSON.stringify(snaps));
})().catch(e => { console.error(e && e.stack || e); process.exit(1); });
