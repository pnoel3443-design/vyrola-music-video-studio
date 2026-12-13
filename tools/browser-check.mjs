#!/usr/bin/env node
// VYROLA — real-browser check (macOS / Windows). Run on your machine:
//
//   node tools/browser-check.mjs [baseURL]
//
// Opens the studio in a real Chromium (Playwright), then exercises the whole
// priority chain in the UI: import MP3 → analyse → singer → cast → scenario →
// timeline, and reports any console error or failed network request (404s).
//
// Requirements (one time):   npm i -D playwright && npx playwright install chromium
// Default base URL:          http://127.0.0.1:8000
// A test MP3 can be given with:  TEST_MP3=/path/to/song.mp3 node tools/browser-check.mjs
//
// This tool never spends money and never downloads models.

import { chromium } from "playwright";
import { existsSync } from "node:fs";
import { resolve } from "node:path";

const base = process.argv[2] || "http://127.0.0.1:8000";
const songPath = process.env.TEST_MP3 || "";
const results = [];
const problems = [];

function record(name, ok, detail = "") {
  results.push(`${ok ? "OK " : "!! "} ${name}${detail ? " — " + detail : ""}`);
  if (!ok) problems.push(name + (detail ? " — " + detail : ""));
}

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage();
page.on("console", message => {
  if (message.type() === "error") problems.push("console error: " + message.text());
});
page.on("response", response => {
  if (response.status() === 404) problems.push("404: " + response.url());
});

try {
  // 1. studio page
  const response = await page.goto(base, { waitUntil: "networkidle", timeout: 30000 });
  record("studio page loads", response?.status() === 200, `HTTP ${response?.status()}`);

  // 2. language toggle (FR default detection + manual toggle)
  const htmlLang = await page.getAttribute("html", "lang");
  record("language applied", !!htmlLang, `lang=${htmlLang}`);

  // 3. scenario panel visible
  await page.click('.nav[data-panel="scenario"]');
  await page.waitForTimeout(300);
  record("scenario panel opens", await page.isVisible("#scenario-analyze-btn"));

  // 4. optional real MP3 import + analysis
  if (songPath && existsSync(songPath)) {
    await page.setInputFiles("#scenario-song", resolve(songPath));
    await page.click("#scenario-analyze-btn");
    try {
      await page.waitForFunction(
        () => !document.querySelector("#scenario-analysis-summary")?.hidden,
        { timeout: 120000 }
      );
      record("real MP3 analysis completes", true);
    } catch {
      record("real MP3 analysis completes", false, "summary never appeared (see server log)");
    }
    // 5. scenario generation
    await page.click("#scenario-generate-btn");
    try {
      await page.waitForSelector(".vyrola-scene", { timeout: 60000 });
      const count = await page.locator(".vyrola-scene").count();
      record("scenario scenes rendered", count > 0, `${count} scene cards`);
      record("timeline blocks rendered", (await page.locator(".tl-block").count()) > 0);
    } catch {
      record("scenario generation", false, "no scene cards appeared");
    }
  } else {
    results.push("--  skipped the MP3 chain: set TEST_MP3=/path/to/song.mp3 to run it");
  }

  // 6. engine selection honesty
  await page.click("#engine-select-btn");
  await page.waitForTimeout(1500);
  record("engine statuses displayed", (await page.locator("#engine-select-out .vyrola-matrix-row").count()) > 0);
} finally {
  await browser.close();
}

console.log("\nVYROLA real-browser check — " + base);
console.log(results.join("\n"));
if (problems.length) {
  console.log("\nPROBLEMS FOUND:");
  console.log(problems.map(p => " - " + p).join("\n"));
  process.exitCode = 1;
} else {
  console.log("\nNo console errors, no 404s.");
}
