#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const pixelmatch = require("pixelmatch").default || require("pixelmatch");
const { PNG } = require("pngjs");

function option(name) {
  const index = process.argv.indexOf(name);
  return index >= 0 ? process.argv[index + 1] : undefined;
}

const htmlPath = option("--html");
const sourcePath = option("--source");
const outputDir = option("--output-dir");
const width = Number(option("--width") || 390);
const height = Number(option("--height"));
if (!htmlPath || !sourcePath || !outputDir || !height) {
  console.error("usage: compare_reconstruction.mjs --html page.html --source source-390.png --output-dir temp --height N [--width 390]");
  process.exit(2);
}

fs.mkdirSync(outputDir, { recursive: true });
const renderedPath = path.join(outputDir, "rendered.png");
const diffPath = path.join(outputDir, "diff.png");
const browser = await chromium.launch({ headless: true, ...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE } : {}) });
try {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  await page.goto(pathToFileURL(path.resolve(htmlPath)).href);
  await page.screenshot({ path: renderedPath, fullPage: false });
} finally {
  await browser.close();
}

const source = PNG.sync.read(fs.readFileSync(sourcePath));
const rendered = PNG.sync.read(fs.readFileSync(renderedPath));
if (source.width !== rendered.width || source.height !== rendered.height) {
  throw new Error(`dimension mismatch: source ${source.width}x${source.height}, rendered ${rendered.width}x${rendered.height}`);
}
const diff = new PNG({ width: source.width, height: source.height });
const mismatchedPixels = pixelmatch(source.data, rendered.data, diff.data, source.width, source.height, { threshold: 0.1 });
fs.writeFileSync(diffPath, PNG.sync.write(diff));
const report = {
  canonicalViewportWidth: 390,
  comparisonBoundsPx: { width, height },
  mismatchedPixels,
  mismatchRatio: mismatchedPixels / (width * height),
  rendered: renderedPath,
  diff: diffPath,
  temporary: true,
};
fs.writeFileSync(path.join(outputDir, "comparison.json"), JSON.stringify(report, null, 2) + "\n");
console.log(JSON.stringify(report));
