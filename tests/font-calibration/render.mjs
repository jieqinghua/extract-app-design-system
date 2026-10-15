#!/usr/bin/env node
// Render calibration text at known sizes and weights so measure_text.py can fit
// ink-height -> font-size and stroke-width -> weight models.
//
// The strings deliberately differ from the benchmark screens: calibrating on the
// benchmark's own text would tune the model to the answers.
//
// usage: node tests/font-calibration/render.mjs   -> out/ (PNGs + samples.json)
// Requires Google Chrome. No npm packages.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.join(here, "out");
// -apple-system is the built-in font iOS screenshots use; size models are fitted on it.
// Chrome on macOS draws its 700 exactly like 600, so the Latin 700 stroke ratio comes from
// a second run with FONT_FAMILY='system-ui,"PingFang SC",sans-serif' (see README).
// PingFang SC has no Bold: CJK 700 renders as Semibold here and on iOS alike.
// Set FONT_FAMILY to calibrate another typeface (e.g. Roboto, Noto Sans CJK).
const FAMILY = process.env.FONT_FAMILY || '-apple-system,"PingFang SC","Helvetica Neue",sans-serif';
const chromePath = process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";

const TEXTS = [
  "设计规范测量", "颜色间距字号", "阅读体验优化", "通知中心设置", "我的订单记录",
  "HEXAGON", "WORLD 2048", "0123456789", "Hello world", "black bird",
  "aware", "summer", "Happy day", "Typography", "jumping", "query", "gym",
  "版本 2.4 更新", "共 36 条评论", "mini union", "jumping in", "QUAY gap", "注意 gap 设置", "Pay 2 go", "你好，世界。再见、朋友；", "价格：128 元（含税）",
];
const SIZES = [10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 22, 24, 28, 32, 34];
const WEIGHTS = [400, 500, 600, 700];
const SCALES = [2, 3];

function pageHtml(items) {
  const rows = items.map((item, i) =>
    `<div id="t${i}" style="position:absolute;left:12px;top:${item.top}px;font-size:${item.size}px;font-weight:${item.weight};line-height:${Math.round(item.size * 1.5)}px;white-space:nowrap">${item.text}</div>`);
  return `<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;background:#fff;color:#000;font-family:${FAMILY};-webkit-font-smoothing:antialiased}
</style></head><body>${rows.join("")}</body></html>`;
}

async function launch() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "font-cal-"));
  const proc = spawn(chromePath, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--hide-scrollbars", "--force-color-profile=srgb", "about:blank"], { stdio: "ignore" });
  const portFile = path.join(profile, "DevToolsActivePort");
  for (let i = 0; i < 150 && !fs.existsSync(portFile); i++) await new Promise((r) => setTimeout(r, 100));
  const port = fs.readFileSync(portFile, "utf8").split("\n")[0];
  const targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
  const ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
  await new Promise((r) => ws.addEventListener("open", r));
  let id = 0;
  const pending = new Map();
  ws.addEventListener("message", (e) => {
    const m = JSON.parse(e.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); }
  });
  const send = (method, params = {}) => new Promise((r) => { const n = ++id; pending.set(n, r); ws.send(JSON.stringify({ id: n, method, params })); });
  const close = async () => {
    ws.close();
    const exited = new Promise((r) => proc.once("exit", r));
    proc.kill();
    await exited;
    fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  };
  return { send, close };
}

fs.rmSync(outDir, { recursive: true, force: true });
fs.mkdirSync(outDir, { recursive: true });
const browser = await launch();
const samples = [];
try {
  for (const weight of WEIGHTS) for (const size of SIZES) {
    // One short page per weight and size: very tall captures drift out of register with element boxes.
    const items = [];
    let top = 12;
    for (const text of TEXTS) { items.push({ text, size, weight, top }); top += Math.round(size * 1.5) + 8; }
    const html = path.join(outDir, `w${weight}-s${size}.html`);
    fs.writeFileSync(html, pageHtml(items));
    for (const scale of SCALES) {
      await browser.send("Emulation.setDeviceMetricsOverride", { width: 420, height: top + 12, deviceScaleFactor: scale, mobile: false });
      await browser.send("Page.navigate", { url: `file://${html}` });
      await new Promise((r) => setTimeout(r, 300));
      await browser.send("Runtime.evaluate", { expression: "document.fonts.ready", awaitPromise: true });
      const { result } = await browser.send("Runtime.evaluate", {
        expression: `JSON.stringify([...document.querySelectorAll('div')].map(d => { const r = d.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }))`,
        returnByValue: true,
      });
      const boxes = JSON.parse(result.value);
      const shot = await browser.send("Page.captureScreenshot", { format: "png" });
      const file = `w${weight}-s${size}-x${scale}.png`;
      fs.writeFileSync(path.join(outDir, file), Buffer.from(shot.data, "base64"));
      items.forEach((item, i) => {
        const [x, y, w, h] = boxes[i];
        samples.push({ file, scale, text: item.text, size: item.size, weight: item.weight, lineHeight: Math.round(item.size * 1.5),
          boxPx: { x: Math.floor(x * scale) - 2, y: Math.floor(y * scale), width: Math.ceil(w * scale) + 4, height: Math.ceil(h * scale) } });
      });
    }
    fs.rmSync(html);
  }
  console.log(`rendered ${samples.length} runs`);
} finally {
  await browser.close();
}
fs.writeFileSync(path.join(outDir, "samples.json"), JSON.stringify(samples, null, 1));
