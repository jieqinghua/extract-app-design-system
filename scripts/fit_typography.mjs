#!/usr/bin/env node
/** Locally fit CSS typography against a target text crop. No network access. */

import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const pixelmatch = require("pixelmatch").default || require("pixelmatch");
const { PNG } = require("pngjs");

function arg(name, fallback = null) {
  const index = process.argv.indexOf(name);
  return index >= 0 ? process.argv[index + 1] : fallback;
}

const specPath = arg("--spec");
const targetPath = arg("--target");
const outputPath = arg("--output");
const debugDir = arg("--debug-dir");
if (!specPath || !targetPath || !outputPath) {
  throw new Error("usage: fit_typography.mjs --spec spec.json --target crop.png --output fit.json [--debug-dir dir]");
}

const spec = JSON.parse(fs.readFileSync(specPath, "utf8"));
const target = PNG.sync.read(fs.readFileSync(targetPath));
const candidates = spec.candidates || {};
const families = candidates.fontFamilies || ["system-ui"];
const sizes = candidates.fontSizesPx || [];
const weights = candidates.fontWeights || [400];
const lineHeights = candidates.lineHeights || [1.2, 1.4, 1.5];
const letterSpacings = candidates.letterSpacingsPx || [0];
if (!sizes.length) throw new Error("spec.candidates.fontSizesPx must not be empty");

const temporaryRoot = fs.mkdtempSync(path.join(os.tmpdir(), "design-font-fit-"));
const browser = await chromium.launch({ headless: true, ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE } : {}) });
const page = await browser.newPage({ viewport: { width: target.width, height: target.height }, deviceScaleFactor: 1 });
const results = [];

for (const fontFamily of families) for (const fontSizePx of sizes) for (const fontWeight of weights)
for (const lineHeight of lineHeights) for (const letterSpacingPx of letterSpacings) {
  const style = { fontFamily, fontSizePx, fontWeight, lineHeight, letterSpacingPx };
  await page.setContent(`<!doctype html><meta charset="utf-8"><style>
    *{box-sizing:border-box}html,body{margin:0;width:${target.width}px;height:${target.height}px;overflow:hidden;background:${spec.backgroundColor || "#fff"}}
    #text{position:absolute;left:${spec.insetX || 0}px;top:${spec.insetY || 0}px;width:${spec.textWidthPx || target.width}px;
      color:${spec.textColor || "#000"};font-family:${JSON.stringify(fontFamily)};font-size:${fontSizePx}px;font-weight:${fontWeight};
      line-height:${lineHeight};letter-spacing:${letterSpacingPx}px;white-space:${spec.whiteSpace || "normal"};text-align:${spec.textAlign || "left"}}
  </style><div id="text"></div>`);
  await page.locator("#text").evaluate((node, text) => { node.textContent = text; }, String(spec.text || ""));
  const renderedPath = path.join(temporaryRoot, "candidate.png");
  await page.screenshot({ path: renderedPath });
  const rendered = PNG.sync.read(fs.readFileSync(renderedPath));
  const diff = new PNG({ width: target.width, height: target.height });
  const mismatched = pixelmatch(target.data, rendered.data, diff.data, target.width, target.height, {
    threshold: spec.pixelmatchThreshold ?? 0.1,
    includeAA: false,
  });
  const box = await page.locator("#text").boundingBox();
  results.push({ ...style, mismatchRatio: mismatched / (target.width * target.height), renderedBoundsPx: box });
}

await browser.close();
results.sort((a, b) => a.mismatchRatio - b.mismatchRatio);
const best = results[0];
const acceptance = spec.maxMismatchRatio ?? 0.12;
const near = results.filter(item => item.mismatchRatio <= Math.max(acceptance, best.mismatchRatio * 1.05));
const report = {
  method: "local-playwright-pixelmatch-render-fit",
  accepted: best.mismatchRatio <= acceptance,
  best,
  candidateFontSizeRangePx: [Math.min(...near.map(item => item.fontSizePx)), Math.max(...near.map(item => item.fontSizePx))],
  comparedCandidates: results.length,
  maxMismatchRatio: acceptance,
  topCandidates: results.slice(0, 5),
  temporaryArtifactsPersisted: Boolean(debugDir),
};
if (debugDir) {
  fs.mkdirSync(debugDir, { recursive: true });
  fs.copyFileSync(path.join(temporaryRoot, "candidate.png"), path.join(debugDir, "last-candidate.png"));
}
fs.writeFileSync(outputPath, JSON.stringify(report, null, 2) + "\n");
