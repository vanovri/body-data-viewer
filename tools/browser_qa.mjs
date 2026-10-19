// Browser QA for the standalone DEXA twin. Captures console errors, WebGL state,
// heatmap screenshots and a raycast hover/click check. Evidence only, no claims.
import { chromium } from "playwright";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const viewer = resolve(root, "dexa_body_twin.html");
const outDir = resolve(root, "docs");
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({
  args: ["--enable-unsafe-swiftshader", "--use-angle=swiftshader", "--ignore-gpu-blocklist"],
});
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
const consoleErrors = [];
page.on("console", (msg) => { if (msg.type() === "error") consoleErrors.push(msg.text()); });
page.on("pageerror", (err) => consoleErrors.push("pageerror: " + err.message));

await page.goto(pathToFileURL(viewer).href, { waitUntil: "load" });
await page.waitForFunction(() => window.__DEXA_STATE__ && window.__DEXA_STATE__.ready === true, null, { timeout: 20000 });
await page.waitForTimeout(900);

const state0 = await page.evaluate(() => ({ ...window.__DEXA_STATE__ }));
await page.screenshot({ path: resolve(outDir, "preview.png") });

// Hover near the trunk, then click to lock the inspector.
const box = await page.locator("#scene").boundingBox();
await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.42);
await page.waitForTimeout(350);
const hovered = await page.evaluate(() => window.__DEXA_STATE__.hovered);
await page.mouse.click(box.x + box.width * 0.5, box.y + box.height * 0.42);
await page.waitForTimeout(250);
const selected = await page.evaluate(() => window.__DEXA_STATE__.selected);
const inspector = await page.locator("#reg-name").textContent();
await page.screenshot({ path: resolve(outDir, "preview-region.png") });

const modes = {};
for (const [key, label] of [["lean", "lean"], ["bmd", "bmd"]]) {
  await page.click(`[data-mode="${key}"]`);
  await page.waitForTimeout(550);
  modes[key] = {
    pressed: await page.getAttribute(`[data-mode="${key}"]`, "aria-pressed"),
    legend: (await page.locator("#legend-unit").textContent())?.trim() ?? "",
    note: (await page.locator("#legend-note").textContent())?.trim() ?? "",
  };
  await page.screenshot({ path: resolve(outDir, `preview-${label}.png`) });
}

const hash = createHash("sha256").update(readFileSync(viewer)).digest("hex");
const result = {
  viewer: "dexa_body_twin.html",
  viewer_sha256: hash,
  viewport: { width: 1440, height: 900 },
  webgl: { ready: state0.ready, renderer: state0.renderer, three: state0.threeRevision },
  regions: state0.regions,
  massGatePercent: state0.massGate,
  provenance: state0.provenance,
  interactions: { hovered, selected, inspector: inspector?.trim() },
  modes,
  consoleErrors,
  screenshots: ["preview.png", "preview-region.png", "preview-lean.png", "preview-bmd.png"],
};

writeFileSync(resolve(outDir, "browser-qa.json"), JSON.stringify(result, null, 2) + "\n");
console.log(JSON.stringify(result, null, 2));
await browser.close();
