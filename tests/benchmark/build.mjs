#!/usr/bin/env node
// Render benchmark screens from design.json tokens and capture them as device screenshots.
//
// usage: node build.mjs [case-id ...]        (default: every case in cases/)
// output: out/<case>/screenshots/  - the only input an extractor may see
//         out/<case>/truth.json    - ground truth, including the real px-per-pt scale of every image
//         out/<case>/html/         - rendered pages, for debugging
//
// Requires Google Chrome. Resizing and JPEG conversion use macOS `sips`. No npm packages.
import { spawn, execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const design = JSON.parse(fs.readFileSync(path.join(here, "design.json"), "utf8"));
const baseCss = fs.readFileSync(path.join(here, "screens", "base.css"), "utf8");
const chromePath = process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";

function tokenCss(tokens) {
  const lines = [];
  for (const [name, value] of Object.entries(tokens.colors)) lines.push(`--color-${name}: ${value};`);
  for (const [name, value] of Object.entries(tokens.spacing)) lines.push(`--space-${name}: ${value}px;`);
  for (const [name, value] of Object.entries(tokens.rounded)) lines.push(`--radius-${name}: ${value === "full" ? "9999px" : `${value}px`};`);
  for (const [name, spec] of Object.entries(tokens.typography)) {
    lines.push(`--font-${name}-size: ${spec.fontSize}px;`, `--font-${name}-weight: ${spec.fontWeight};`, `--font-${name}-line: ${spec.lineHeight}px;`);
  }
  return lines.join("\n  ");
}

function pageHtml(screen, profile, overrides = {}) {
  const body = fs.readFileSync(path.join(here, "screens", `${screen}.html`), "utf8");
  const profileVars = `--statusbar-h: ${profile.statusBar}px; --home-safe: ${profile.homeSafe}px; --home-ind-display: ${profile.homeSafe ? "block" : "none"};`;
  const overrideVars = Object.entries(overrides).map(([key, value]) => `${key}: ${value};`).join(" ");
  return `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root {
  ${tokenCss(design.tokens)}
  ${profileVars}
}
${overrideVars ? `:root { ${overrideVars} }` : ""}
${baseCss}
</style></head><body>
${body}
</body></html>
`;
}

async function launchChrome() {
  const profileDir = fs.mkdtempSync(path.join(os.tmpdir(), "benchmark-chrome-"));
  const proc = spawn(chromePath, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profileDir}`, "--hide-scrollbars", "--force-color-profile=srgb", "about:blank"], { stdio: "ignore" });
  const portFile = path.join(profileDir, "DevToolsActivePort");
  for (let i = 0; i < 150 && !fs.existsSync(portFile); i++) await new Promise((r) => setTimeout(r, 100));
  if (!fs.existsSync(portFile)) throw new Error(`Chrome did not start: ${chromePath}`);
  const port = fs.readFileSync(portFile, "utf8").split("\n")[0];
  const targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
  const ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.addEventListener("open", resolve); ws.addEventListener("error", reject); });
  let nextId = 0;
  const pending = new Map();
  const events = [];
  ws.addEventListener("message", (event) => {
    const message = JSON.parse(event.data);
    if (message.id && pending.has(message.id)) {
      const { resolve, reject } = pending.get(message.id);
      pending.delete(message.id);
      message.error ? reject(new Error(message.error.message)) : resolve(message.result);
    } else if (message.method) {
      events.push(message.method);
    }
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++nextId;
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
  await send("Page.enable");
  const close = async () => {
    ws.close();
    const exited = new Promise((resolve) => proc.once("exit", resolve));
    proc.kill();
    await exited;
    fs.rmSync(profileDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  };
  return { send, events, close };
}

async function capture(browser, htmlFile, profile) {
  await browser.send("Emulation.setDeviceMetricsOverride", { width: profile.width, height: profile.height, deviceScaleFactor: profile.dpr, mobile: true });
  browser.events.length = 0;
  await browser.send("Page.navigate", { url: `file://${htmlFile}` });
  for (let i = 0; i < 100 && !browser.events.includes("Page.loadEventFired"); i++) await new Promise((r) => setTimeout(r, 50));
  await browser.send("Runtime.evaluate", { expression: "document.fonts.ready", awaitPromise: true });
  const { result } = await browser.send("Runtime.evaluate", { expression: "innerWidth" });
  if (result.value !== profile.width) throw new Error(`layout width ${result.value} != ${profile.width}`);
  const shot = await browser.send("Page.captureScreenshot", { format: "png" });
  return Buffer.from(shot.data, "base64");
}

function imageSize(file) {
  const output = execFileSync("sips", ["-g", "pixelWidth", "-g", "pixelHeight", file], { encoding: "utf8" });
  return { width: Number(/pixelWidth: (\d+)/.exec(output)[1]), height: Number(/pixelHeight: (\d+)/.exec(output)[1]) };
}

async function buildCase(caseFile, browser) {
  const spec = JSON.parse(fs.readFileSync(caseFile, "utf8"));
  const outDir = path.join(here, "out", spec.id);
  fs.rmSync(outDir, { recursive: true, force: true });
  for (const dir of ["html", "screenshots"]) fs.mkdirSync(path.join(outDir, dir), { recursive: true });
  const images = [];
  for (const [index, item] of spec.captures.entries()) {
    const profile = design.profiles[item.profile];
    if (!profile) throw new Error(`${spec.id}: unknown profile ${item.profile}`);
    const stem = `screen-${String(index + 1).padStart(2, "0")}`;
    const htmlFile = path.join(outDir, "html", `${stem}-${item.screen}.html`);
    fs.writeFileSync(htmlFile, pageHtml(item.screen, profile, item.overrides));
    const pngFile = path.join(outDir, "screenshots", `${stem}.png`);
    fs.writeFileSync(pngFile, await capture(browser, htmlFile, profile));
    let finalFile = pngFile;
    if (item.resizeWidth) execFileSync("sips", ["--resampleWidth", String(item.resizeWidth), pngFile], { stdio: "ignore" });
    if (item.format === "jpeg") {
      finalFile = path.join(outDir, "screenshots", `${stem}.jpg`);
      execFileSync("sips", ["-s", "format", "jpeg", "-s", "formatOptions", String(item.quality ?? 80), pngFile, "--out", finalFile], { stdio: "ignore" });
      fs.rmSync(pngFile);
    }
    const size = imageSize(finalFile);
    images.push({
      file: path.basename(finalFile),
      screen: item.screen,
      profile: item.profile,
      logicalWidthPt: profile.width,
      logicalHeightPt: profile.height,
      deviceScale: profile.dpr,
      pixelWidth: size.width,
      pixelHeight: size.height,
      pxPerPt: Number((size.width / profile.width).toFixed(6)),
      statusBarPt: profile.statusBar,
      homeIndicatorSafeAreaPt: profile.homeSafe,
      resized: Boolean(item.resizeWidth),
      format: item.format ?? "png",
      overrides: item.overrides ?? {},
    });
    console.log(`  ${spec.id}/${path.basename(finalFile)}  ${item.screen} @ ${item.profile}  ${size.width}x${size.height}  ${images.at(-1).pxPerPt} px/pt`);
  }
  const truth = { case: spec.id, description: spec.description, unit: design.unit, tokens: design.tokens, expect: spec.expect, images };
  fs.writeFileSync(path.join(outDir, "truth.json"), JSON.stringify(truth, null, 2) + "\n");
}

const caseDir = path.join(here, "cases");
const requested = process.argv.slice(2);
const caseFiles = fs.readdirSync(caseDir).filter((f) => f.endsWith(".json")).sort()
  .filter((f) => !requested.length || requested.includes(path.basename(f, ".json")))
  .map((f) => path.join(caseDir, f));
if (!caseFiles.length) throw new Error(`no matching cases: ${requested.join(", ")}`);
const browser = await launchChrome();
try {
  for (const file of caseFiles) await buildCase(file, browser);
} finally {
  await browser.close();
}
