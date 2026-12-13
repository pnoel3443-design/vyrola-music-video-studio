#!/usr/bin/env node
// VYROLA — capture real screenshots of the studio (macOS / Windows). Run:
//
//   npm i -D playwright && npx playwright install chromium
//   node tools/take-screenshots.mjs [baseURL] [outDir]
//
// Saves: 01-video.png, 02-singers.png, 03-scenario.png, 04-concert.png
// from the LIVE studio — real captures, not mock-ups. Never spends money.

import { chromium } from "playwright";
import { mkdirSync } from "node:fs";

const base = process.argv[2] || "http://127.0.0.1:8000";
const outDir = process.argv[3] || "docs/screenshots";
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1680, height: 1000 } });

const panels = [
  ["video", "01-video.png"],
  ["singers", "02-singers.png"],
  ["scenario", "03-scenario.png"],
];
for (const [panel, file] of panels) {
  await page.goto(base, { waitUntil: "networkidle", timeout: 30000 });
  await page.click(`.nav[data-panel="${panel}"]`);
  await page.waitForTimeout(600);
  await page.screenshot({ path: `${outDir}/${file}`, fullPage: false });
  console.log("saved", `${outDir}/${file}`);
}
// Concert card lives in the scenario panel — scroll to it.
await page.goto(base, { waitUntil: "networkidle", timeout: 30000 });
await page.click('.nav[data-panel="scenario"]');
await page.waitForTimeout(400);
await page.locator("#concert-card").scrollIntoViewIfNeeded();
await page.screenshot({ path: `${outDir}/04-concert.png` });
console.log("saved", `${outDir}/04-concert.png`);
await browser.close();
