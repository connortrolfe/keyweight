/**
 * Draws the pictures of the README: the banner, and the frames of the demo.
 *
 *   node art/readme.mjs <folder with photos of the window> <folder to write to>
 *
 * Needs what build.mjs needs. The window in the demo is the real program, photographed; the keys beside it, the sky and
 * the lettering are from the template's third version, whose Keyweight page has a keyboard, as flat as the window
 * (data-kind="tool") and with the window's flat weight. Both end up in docs/images as WebP.
 */
import fs from "node:fs";
import http from "node:http";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url)), REPO = path.dirname(HERE);
const KIT = path.join(process.env.TEMPLATE ?? path.join(REPO, "../crolfes-webtemplate"), "jade-obsidian-v3"), [, , SHOTS, FRAMES] = process.argv;
const { chromium } = createRequire(path.join(process.env.NODE_MODULES ?? path.join(HERE, "node_modules"), "x.js"))("playwright");

/** A piece of the keyboard: rows of [text, width in keys, name, extra class]. */
const BOARD = [
  [["`", 1, "`", "trigger"], ["1", 1], ["2", 1], ["3", 1], ["4", 1], ["5", 1]],
  [["Tab", 1.5, "tab", "mod"], ["Q", 1], ["W", 1, "w"], ["E", 1], ["R", 1], ["T", 1]],
  [["Caps", 1.75, "caps", "mod"], ["A", 1], ["S", 1], ["D", 1], ["F", 1], ["G", 1]],
];
const board = (u) => `<div class="kw-board" style="--u:${u}px">${BOARD.map((row) => `<div class="kw-row">${row.map(([text, w, key = text.toLowerCase(), cls = ""]) => `<span class="kw-key ${cls}" data-key="${key}" style="--w:${w}"><b>${text}</b></span>`).join("")}</div>`).join("")}</div>`;
const CSS = `
  html, body { margin: 0; background: transparent; overflow: hidden; } *, *::before, *::after { transition: none !important; animation: none !important; }
  .stage { position: relative; overflow: hidden; background: var(--bg-surface); border-radius: 14px; color: var(--text-primary); font-family: var(--font-sans); }
  .stage > canvas { position: absolute; inset: 0; width: 100%; height: 100%; }
  .stage .kw-board { width: calc(var(--u) * 5.55); overflow: hidden; padding: calc(var(--u) * .16); } .kw-key::after { transition: none; }
  .kw-key.held::after { opacity: 1 !important; transform: scale(var(--drop, 1)) !important; }
  .kw-board { border: 0; border-radius: 24px; box-shadow: none; background: var(--bg-sunken); } .kw-key::before, .kw-key.down::before, .kw-key.held::before { box-shadow: inset 0 calc(var(--u) * -0.05) 0 var(--bg-surface); } .kw-key.down::before { box-shadow: none; }
  .kw-key.trigger.down::before { background: #3e2905; } .kw-key.held b { color: var(--bg-base); } /* v4's --accent-soft */
  .kw-key::after { box-shadow: none; background: linear-gradient(var(--metal-deep), var(--metal-deep)) 50% 0 / 10% 27% no-repeat, radial-gradient(circle, transparent 0 57%, color-mix(in srgb, var(--metal-deep) 55%, var(--metal-mid)) 58% 60.5%, transparent 61.5%), var(--metal-mid); } /* .weight in art.css */
  .libra { position: absolute; } .libra svg { display: block; width: 100%; height: 100%; translate: none; } .word { position: absolute; }`;
const page_ = (css) => `<!doctype html><html data-kind="tool" data-palette="amber"><meta charset="utf-8">${["tokens", "components", "shell", "demos/keyweight/keyweight"].map((n) => `<link rel="stylesheet" href="/${n}.css">`).join("")}<style>${css}</style><body class="kw"></body></html>`;

/** Serve the template, and the photos under /shots/. */
function serve() {
  const types = { ".css": "text/css", ".js": "text/javascript", ".mjs": "text/javascript", ".woff2": "font/woff2", ".png": "image/png" };
  const server = http.createServer((req, res) => {
    const url = decodeURIComponent(req.url.split("?")[0]);
    if (url === "/") { res.setHeader("content-type", "text/html"); return res.end(page_(CSS)); }
    try { const body = fs.readFileSync(url.startsWith("/shots/") ? path.join(SHOTS, url.slice(7)) : path.join(KIT, url)); res.setHeader("content-type", types[path.extname(url)] ?? "text/plain"); res.end(body); } catch { res.statusCode = 404; res.end(); }
  });
  return new Promise((done) => server.listen(0, "127.0.0.1", () => done(server)));
}

/** Put `html` on a sky of w by h pixels, and return the page. */
async function stage(w, h, html, scale) {
  const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: scale });
  page.on("pageerror", (e) => { throw e; });
  await page.goto(origin);
  await page.evaluate(async ({ w, h, html }) => {
    const { figureSvg } = await import("/tools/still-sky.mjs"), { markPaths } = await import("/constellations.js"), { nightSky } = await import("/night-sky.js");
    document.body.innerHTML = `<div class="stage" style="width:${w}px;height:${h}px"><canvas></canvas>${html.replace("{libra}", figureSvg("libra", { lit: true })).replace("{mark}", `<svg viewBox="2 2 24 24" width="30" height="30" style="color:var(--accent-light)">${markPaths("libra")}</svg>`)}</div>`;
    nightSky(document.querySelector("canvas"), { hour: 22, still: true, clear: () => [0, 0, w * 0.55, h] });
    await document.fonts.ready; await Promise.all([...document.images].map((i) => i.decode()));
  }, { w, h, html });
  await page.waitForTimeout(500);
  return page;
}

const server = await serve(), browser = await chromium.launch(), origin = `http://127.0.0.1:${server.address().port}/`;
fs.mkdirSync(FRAMES, { recursive: true });

// The banner: the name, what it does, and a key held down by a weight, under the scales.
const banner = await stage(1280, 420, `
  <div class="libra" style="left:628px;top:-22px;width:262px;height:262px;opacity:.9">{libra}</div>
  <div class="word" style="left:64px;top:52px;display:flex;align-items:center;gap:12px;font:700 24px/1 var(--font-display);letter-spacing:-.01em">{mark}Keyweight</div>
  <div class="word" style="left:62px;top:136px;font:800 68px/1 var(--font-display);letter-spacing:-.045em">Let go.<br>The key stays down.</div>
  <div class="word" style="left:64px;top:306px;font:400 21px/1.5 var(--font-sans);color:var(--text-secondary)">For games, tired hands, and anything that<br>wants a key held. Windows and Linux.</div>
  <div style="position:absolute;left:868px;top:112px">${board(92)}</div>`, 2);
await banner.evaluate(() => document.querySelector('[data-key="w"]').classList.add("down", "held"));
await banner.screenshot({ path: path.join(FRAMES, "banner.png"), omitBackground: true });
await banner.close();

/** The demo as scenes: [text, keys pressed, is W held, photo or [film, from ms], how long in ms]. A film plays its photos. */
const film = (tag) => fs.readdirSync(SHOTS).filter((f) => f.startsWith(`${tag}-`)).sort().map((f) => [f, +f.slice(tag.length + 1, -4)]);
const SCENES = [
  ["Hold any key", [], false, "idle.png", 900], ["Hold any key", ["w"], false, "idle.png", 1100],
  ["Tap the trigger", ["w", "\`"], true, "down", 620], ["Tap the trigger", ["w"], true, "held.png", 700],
  ["Let go. It stays down", [], true, "held.png", 2300],
  ["Press it again to stop", ["w"], false, "up", 620], ["Press it again to stop", [], false, "idle.png", 1300],
];
const demo = await stage(1200, 520, `
  <div class="word" id="n" style="left:40px;top:62px;font:600 15px/1 var(--font-sans);color:var(--accent-light)"></div>
  <div class="word" id="say" style="left:40px;top:90px;width:300px;font:700 30px/1.15 var(--font-display);letter-spacing:-.03em"></div>
  <div style="position:absolute;left:40px;top:216px">${board(52)}</div>
  <img id="shot" src="/shots/idle.png" style="position:absolute;left:372px;top:20px;width:800px;height:480px;border-radius:8px;box-shadow:0 0 0 1px var(--border-default)">`, 1);
const list = [];
let step = 0, before = "";
for (const [text, keys, held, photo, ms] of SCENES) {
  if (text !== before) { step++; before = text; }
  const shots = photo.endsWith(".png") ? [[photo, 0]] : film(photo);
  for (const [i, [file, at]] of shots.entries()) {
    const lasts = (shots[i + 1]?.[1] ?? ms) - at, drop = photo === "down" ? Math.max(1, 1.75 - (0.75 * at) / 190) : 1;
    await demo.evaluate(async ({ text, step, keys, held, file, drop }) => {
      document.querySelector("#n").textContent = `${step} of 4`; document.querySelector("#say").textContent = text;
      for (const k of document.querySelectorAll(".kw-key")) { const w = k.dataset.key === "w"; k.classList.toggle("down", keys.includes(k.dataset.key) || (w && held)); k.classList.toggle("held", w && held); k.style.setProperty("--drop", drop); }
      const img = document.querySelector("#shot"); if (!img.src.endsWith(file)) { img.src = `/shots/${file}`; await img.decode(); }
    }, { text, step, keys, held, file, drop });
    const name = `${String(list.length).padStart(3, "0")}.png`;
    await demo.screenshot({ path: path.join(FRAMES, name), omitBackground: true });
    list.push([name, Math.max(20, lasts)]);
  }
}
fs.writeFileSync(path.join(FRAMES, "frames.json"), JSON.stringify(list));
await browser.close(); server.close();
