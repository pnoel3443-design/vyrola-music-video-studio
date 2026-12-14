#!/usr/bin/env node
// VYROLA Phase 5 — real design captures at the 3 required resolutions (macOS/Windows):
//
//   npm i -D playwright && npx playwright install chromium
//   node tools/design-shots.mjs [baseURL] [outDir]
//
// Saves 01-home-1920x1080.png, 02-home-1440x900.png, 03-home-1280x720.png
// (+ storyboard step) from the LIVE app — real captures for VYROLA-DESIGN-VALIDATION.md.
// Never spends money.

import { chromium } from "playwright";
import { mkdirSync } from "node:fs";

const base = process.argv[2] || "http://127.0.0.1:8091";
const outDir = process.argv[3] || "docs/screenshots";
mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({ headless: true });
const sizes = [[1920, 1080], [1440, 900], [1280, 720]];
for (const [width, height] of sizes) {
  const page = await browser.newPage({ viewport: { width, height } });
  await page.goto(base, { waitUntil: "networkidle", timeout: 30000 });
  await page.waitForTimeout(700);
  const file = `${outDir}/01-home-${width}x${height}.png`;
  await page.screenshot({ path: file, fullPage: false });
  console.log("saved", file);
  if (width === 1920) {
    // Design checklist: no overflow, no giant empty zones, sidebar + right column visible.
    const overflow = await page.evaluate(() =>
      document.documentElement.scrollWidth > window.innerWidth + 2);
    console.log("horizontal overflow:", overflow ? "YES (fix!)" : "no");
    for (const selector of [".nx-topbar", ".nx-sidebar", ".nx-right", ".nx-bottom", ".nx-create"]) {
      const box = await page.locator(selector).first().boundingBox();
      console.log(`${selector}:`, box ? `${Math.round(box.width)}x${Math.round(box.height)}` : "MISSING");
    }
  }
  await page.close();
}
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
await page.goto(base, { waitUntil: "networkidle", timeout: 30000 });
await page.fill("#nx-prompt-text", "Une recette de crêpes dans une cuisine moderne, voix française, musique douce.");
await page.click("#nx-create");
await page.waitForTimeout(6000);
await page.screenshot({ path: `${outDir}/02-storyboard-1920x1080.png` });
console.log("saved", `${outDir}/02-storyboard-1920x1080.png`);
await browser.close();
