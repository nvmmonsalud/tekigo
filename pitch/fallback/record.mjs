// TK-9 fallback recording (TK-5c: + How-it-works beat, + the recorded STALE card). Video context: clicks + waits only, NO screenshots. PNGs from a second context.
import { chromium } from "playwright";
import fs from "node:fs";
const [, , base, outDir] = process.argv;
const VP = { width: 1280, height: 800 };
const vidDir = fs.mkdtempSync("/tmp/tk9-vid-");
const browser = await chromium.launch({ headless: true });
const pick = async (page, label) => {
  await page.locator("#picker button", { hasText: new RegExp("^" + label + "$") }).click();
  await page.waitForFunction(l => [...document.querySelectorAll("#picker button")]
    .some(b => b.textContent === l && b.getAttribute("aria-pressed") === "true") &&
    !document.querySelector("#meta").textContent.includes("loading"), label);
};
const filter = async (page, prefix) => {
  await page.locator("#filters button", { hasText: new RegExp("^" + prefix) }).first().click();
};
const view = async (page, name) => {
  await page.locator("#views button", { hasText: new RegExp("^" + name + "$") }).click();
  await page.waitForFunction(n => [...document.querySelectorAll("#views button")]
    .some(b => b.textContent === n && b.getAttribute("aria-pressed") === "true"), name);
};
const toId = async (page, id) => page.evaluate(id => [...document.querySelectorAll("#rows td.id button")]
  .find(b => b.textContent === id).scrollIntoView({ block: "center", behavior: "smooth" }), id);
const scroll = async (page, y) => page.evaluate(y => window.scrollTo({ top: y, behavior: "smooth" }), y);

// 1) the recording
const ctx = await browser.newContext({ viewport: VP, recordVideo: { dir: vidDir, size: VP } });
const page = await ctx.newPage();
const hold = ms => page.waitForTimeout(ms);
await page.goto(base + "/");
await page.waitForSelector("#picker button");
await pick(page, "recorded-toy"); await hold(3000);
await filter(page, "PROVEN"); await hold(4000);           // 4 PROVEN rows of the toy
await filter(page, "FORBIDDEN"); await hold(3000);        // the planted whitelist violation
await filter(page, "All"); await hold(500);
await view(page, "How it works"); await hold(7000);       // Spec → Plan → Build → Prove → Revise for this verdict
await view(page, "Verdict"); await hold(500);
await pick(page, "recorded-f8-caught"); await hold(6000); // corrected oracle: PROVEN 0 (was 4), all MISSING
await pick(page, "recorded-rehearsal"); await hold(4000); // 児童扶養手当, 10 IDs, not conformant
await scroll(page, 400); await hold(3000);
await scroll(page, 0); await hold(1500);
await pick(page, "recorded-toy-stale"); await hold(2000); // v1.1 toy proof, --mark-stale onto v2.0
await filter(page, "Revise"); await hold(2500);           // the 31 IDs factory revise marks affected
await toId(page, "0270201"); await hold(5000);            // 0270201 STALE: law_params changed
await ctx.close();
const v = fs.readdirSync(vidDir).find(f => f.endsWith(".webm"));
fs.copyFileSync(vidDir + "/" + v, outDir + "/card-walkthrough.webm");

// 2) PNGs from a separate, unrecorded context
const ctx2 = await browser.newContext({ viewport: VP });
const p2 = await ctx2.newPage();
for (const [name, f] of [["toy", "PROVEN"], ["f8-caught", null], ["rehearsal", null]]) {
  await p2.goto(base + "/?fixtures/verdict-recorded-" + name + ".json");
  await p2.waitForSelector("#rows tr");
  await p2.waitForFunction(() => !document.querySelector("#meta").textContent.includes("loading"));
  if (f) await filter(p2, f);
  await p2.waitForTimeout(300);
  await p2.screenshot({ path: `${outDir}/card-recorded-${name}.png`, fullPage: name !== "f8-caught" });
}
// TK-5c: the How-it-works view (on recorded-toy) and the STALE card (Revise filter: the 31 affected IDs)
await p2.goto(base + "/?fixtures/verdict-recorded-toy.json");
await p2.waitForSelector("#rows tr td.id");
await view(p2, "How it works"); await p2.waitForTimeout(300);
await p2.screenshot({ path: `${outDir}/card-how-it-works.png`, fullPage: true });
await p2.goto(base + "/?fixtures/verdict-recorded-toy-stale.json");
await p2.waitForSelector("#rows tr td.id");
await filter(p2, "Revise"); await p2.waitForTimeout(300);
await toId(p2, "0270201"); await p2.waitForTimeout(800);
await p2.screenshot({ path: `${outDir}/card-recorded-toy-stale.png`, fullPage: false });
await ctx2.close();
await browser.close();
console.log("ok");
