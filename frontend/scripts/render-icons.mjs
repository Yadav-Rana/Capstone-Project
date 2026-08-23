// Renders src/app/icon.svg (the one source of the logo) into the PNG set the
// PWA manifest and iOS need, using the Playwright Chromium already installed
// for the E2E suite. Run: node scripts/render-icons.mjs
import { chromium } from "@playwright/test";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const svg = await readFile(path.join(root, "src/app/icon.svg"), "utf8");
const out = path.join(root, "public");
await mkdir(path.join(out, "icons"), { recursive: true });

const browser = await chromium.launch();
const page = await browser.newPage({ deviceScaleFactor: 1 });

async function render(file, size, { maskable = false } = {}) {
  // maskable icons need the mark inside the safe zone (inner 80%) on a solid
  // background that fills the whole square
  const html = maskable
    ? `<body style="margin:0;background:#4f7a45"><div style="width:${size}px;height:${size}px;display:grid;place-items:center">
         <div style="width:${size * 0.8}px;height:${size * 0.8}px">${svg.replace("<svg ", '<svg style="width:100%;height:100%" ')}</div></div></body>`
    : `<body style="margin:0;background:transparent"><div style="width:${size}px;height:${size}px">${svg.replace("<svg ", '<svg style="width:100%;height:100%" ')}</div></body>`;
  await page.setViewportSize({ width: size, height: size });
  await page.setContent(html);
  const png = await page.screenshot({ omitBackground: !maskable, clip: { x: 0, y: 0, width: size, height: size } });
  await writeFile(path.join(out, file), png);
  console.log("wrote", file);
}

await render("icons/icon-192.png", 192);
await render("icons/icon-512.png", 512);
await render("icons/icon-512-maskable.png", 512, { maskable: true });
await render("apple-touch-icon.png", 180, { maskable: true });
await render("icons/icon-64.png", 64);
await render("icons/icon-32.png", 32);
await browser.close();
