/**
 * Draws everything in keyweight/assets/ except the fonts (fonts.py makes those).
 *
 * Keyweight's window is Tk, which can't draw soft shadows, see-through panes or a night sky. So the look is drawn
 * here, once, by a browser, from Jade Obsidian v3's real stylesheets and sky engine, and the program only shows the
 * pictures. Run it after changing art.css, LAYOUT, the palette or the template; the program itself never needs it.
 *
 *   node art/build.mjs [palette]      (amber by default, the palette Keyweight wears on the portfolio)
 *
 * Needs Playwright with Chromium (NODE_MODULES says where, if not beside this file) and a clone of
 * crolfes-webtemplate beside this repo (KIT says where, if elsewhere).
 *
 * Writes into keyweight/assets, for 1x and 2x screens: <n>x/sheet.png (every control, side by side) and <n>x/<sky>.png (the
 * whole window's background, one for each kind of night). And theme.json: colours, sizes, and where each
 * control is on the sheet. theme.py reads that, so no colour or size is written twice.
 */
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url)), REPO = path.dirname(HERE), OUT = path.join(REPO, "keyweight/assets");
const KIT = process.env.KIT ?? path.join(REPO, "../crolfes-webtemplate/jade-obsidian-v3");
const { chromium } = createRequire(path.join(process.env.NODE_MODULES ?? path.join(HERE, "node_modules"), "x.js"))("playwright");
const palette = process.argv[2] ?? "amber";

/** Where things are in the window, in pixels at 1x. The columns and their hairlines are part of the background. */
const LAYOUT = {
  width: 760, height: 480,
  side: 268, // width of the settings column
  top: 52, // height of the bar over the right side
  log: 312, // where the event log's column starts
  blocks: [64, 128, 262], // hairlines across the settings column
  well: [288, 352, 452, 108], // the event log's well: x, y, width, height
  libra: [636, 178, 184], // the scales: middle x, middle y, height
};

/** Kinds of night and the hour that stands for each; theme.py picks one by the clock. */
const SKIES = { night: 22, dusk: 19, deep: 1, dawn: 5.75 };

/**
 * The controls: [class in art.css, width, height, margin, cut]. The margin is room for a shadow or a glow. `cut` is how
 * much of each end keeps its shape when the control is made wider; without one it has a single size.
 */
const SPRITES = {
  button: ["btn btn-secondary", 40, 28, 8, 12], "button-hover": ["btn btn-secondary hover", 40, 28, 8, 12], "button-down": ["btn btn-secondary down", 40, 28, 8, 12],
  "button-on": ["btn btn-secondary on", 40, 28, 8, 12], "button-on-hover": ["btn btn-secondary on hover", 40, 28, 8, 12], "button-on-down": ["btn btn-secondary on down", 40, 28, 8, 12],
  "ghost-hover": ["btn btn-ghost hover", 40, 28, 8, 12], "ghost-down": ["btn btn-ghost down", 40, 28, 8, 12],
  ring: ["ring", 40, 28, 8, 12], "ring-seg": ["ring-seg", 40, 34, 8, 14], "ring-thumb": ["ring-thumb", 18, 18, 8, 0],
  seg: ["seg", 40, 34, 4, 14], key: ["key", 40, 28, 8, 12],
  entry: ["input", 40, 28, 8, 12], "entry-focus": ["input focus", 40, 28, 8, 12], "entry-off": ["input off", 40, 28, 8, 12],
  track: ["track", 20, 6, 2, 5], "track-off": ["track off", 20, 6, 2, 5], fill: ["fill", 20, 6, 2, 5], "fill-off": ["fill off", 20, 6, 2, 5],
  thumb: ["thumb", 18, 18, 8, 0], "thumb-off": ["thumb off", 18, 18, 8, 0],
  kbd: ["chip", 40, 20, 4, 8], chip: ["chip", 40, 28, 8, 12], "chip-wait": ["chip wait", 40, 28, 8, 12],
  "badge-ready": ["badge badge-default badge-dot", 40, 22, 6, 17], "badge-on": ["badge badge-accent badge-dot", 40, 22, 6, 17], "badge-bad": ["badge badge-danger badge-dot", 40, 22, 6, 17],
  cap: ["cap", 64, 64, 30, 22],
  ...Object.fromEntries([0, 1, 2, 3, 4].map((i) => [`weight-${i}`, [`weight drop-${i}`, 50, 50, 24, 0]])),
  hud: ["hud", 60, 34, 0, 27], "hud-layout": ["hud layout", 60, 34, 0, 27],
  mark: ["mark", 26, 26, 1, 0], // its picture is put in below, like the scales'
  ...Object.fromEntries([1, 2, 3, 4].map((i) => [`libra-${i}`, [`libra lit-${i}`, 184 * 1.3, 184 * 1.3, 0, 0]])),
};

/** Tokens the program writes text with or fills a plain area with. */
const COLOURS = ["bg-sunken", "bg-surface", "bg-elevated", "bg-overlay", "text-primary", "text-secondary", "text-muted", "text-faint", "accent", "accent-light", "color-danger-text", "metal-deep"];

/** Serve the template and this folder to the browser: modules and fonts don't load from file:// addresses. */
function serve() {
  const types = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".woff2": "font/woff2" };
  const server = http.createServer((req, res) => {
    const url = decodeURIComponent(req.url.split("?")[0]);
    if (url === "/") { res.setHeader("content-type", "text/html"); return res.end(PAGE); }
    const file = url.startsWith("/art/") ? path.join(HERE, url.slice(5)) : path.join(KIT, url);
    try { const body = fs.readFileSync(file); res.setHeader("content-type", types[path.extname(file)] ?? "text/plain"); res.end(body); } catch { res.statusCode = 404; res.end(); }
  });
  return new Promise((done) => server.listen(0, "127.0.0.1", () => done(server)));
}
const PAGE = `<!doctype html><html data-palette="${palette}"><meta charset="utf-8">${["tokens", "components", "shell"].map((n) => `<link rel="stylesheet" href="/${n}.css">`).join("")}<link rel="stylesheet" href="/art/art.css"><body></body></html>`;

/** Lay the controls out in rows on one sheet. Out: { name: [x, y, w, h, margin, cut] }, the box with its margin, and the sheet's size. */
function pack(sheetWidth = 640) {
  const at = {};
  let x = 0, y = 0, row = 0;
  for (const [name, [, w, h, m, cut]] of Object.entries(SPRITES).sort((a, b) => b[1][2] - a[1][2])) {
    const [bw, bh] = [Math.ceil(w + 2 * m), Math.ceil(h + 2 * m)];
    if (x + bw > sheetWidth) { x = 0; y += row; row = 0; }
    at[name] = [x, y, bw, bh, m, cut];
    x += bw; row = Math.max(row, bh);
  }
  return { at, size: [sheetWidth, y + row] };
}

/** Put PNGs into one Windows icon file. In: [size, bytes] of each. */
function ico(images) {
  const head = Buffer.alloc(6 + 16 * images.length);
  head.writeUInt16LE(1, 2); head.writeUInt16LE(images.length, 4);
  let at = head.length;
  images.forEach(([size, png], i) => {
    const e = 6 + 16 * i;
    head[e] = head[e + 1] = size % 256; // 0 stands for 256
    head.writeUInt16LE(1, e + 4); head.writeUInt16LE(32, e + 6); head.writeUInt32LE(png.length, e + 8); head.writeUInt32LE(at, e + 12);
    at += png.length;
  });
  return Buffer.concat([head, ...images.map(([, png]) => png)]);
}

const server = await serve(), browser = await chromium.launch(), origin = `http://127.0.0.1:${server.address().port}/`;
const map = JSON.parse(execFileSync("python3", [path.join(KIT, "tools/python-map.py"), REPO], { encoding: "utf8" })); // the sky is this program's own: its functions are the stars
const sheet = pack();
let colours;
for (const scale of [1, 2]) {
  const dir = path.join(OUT, `${scale}x`);
  fs.mkdirSync(dir, { recursive: true });

  // The controls, on nothing, so their edges and shadows are see-through.
  const page = await browser.newPage({ viewport: { width: sheet.size[0], height: sheet.size[1] }, deviceScaleFactor: scale });
  page.on("pageerror", (e) => { throw e; });
  await page.goto(origin);
  colours = await page.evaluate(async ({ at, sprites, names }) => {
    const { markPaths } = await import("/constellations.js"), { figureSvg } = await import("/tools/still-sky.mjs");
    document.body.className = "sheet";
    for (const [name, [x, y, , , m]] of Object.entries(at)) {
      const [cls, w, h] = sprites[name], el = document.createElement("div");
      el.className = cls; el.style.cssText = `left:${x + m}px;top:${y + m}px;width:${w}px;height:${h}px`;
      if (name === "mark") el.innerHTML = `<svg viewBox="2 2 24 24">${markPaths("libra")}</svg>`;
      if (name.startsWith("libra")) el.innerHTML = figureSvg("libra", { lit: true });
      document.body.append(el);
    }
    // Tk wants #rrggbb, whatever notation the browser hands back; a canvas turns any of them into that.
    const css = getComputedStyle(document.documentElement), pen = document.createElement("canvas").getContext("2d");
    return Object.fromEntries(names.map((n) => { pen.fillStyle = css.getPropertyValue(`--${n}`).trim(); return [n, pen.fillStyle]; }));
  }, { at: sheet.at, sprites: SPRITES, names: COLOURS });
  await page.screenshot({ path: path.join(dir, "sheet.png"), omitBackground: true });
  await page.close();

  // The window's background: the sky, and the columns over it.
  for (const [name, hour] of Object.entries(SKIES)) {
    const sky = await browser.newPage({ viewport: { width: LAYOUT.width, height: LAYOUT.height }, deviceScaleFactor: scale });
    await sky.goto(origin);
    await sky.evaluate(async ({ L, map, hour }) => {
      const px = (x, y, w, h) => `left:${x}px;top:${y}px;width:${w}px;height:${h}px`;
      document.body.innerHTML = `<canvas class="sky"></canvas><div class="frame-side" style="${px(0, 0, L.side, L.height)}">${L.blocks.map((y) => `<i style="top:${y}px"></i>`).join("")}</div>
        <div class="frame-top" style="${px(L.side, 0, L.width - L.side, L.top)}"></div><div class="frame-log" style="${px(L.side, L.log, L.width - L.side, L.height - L.log)}"></div><div class="well" style="${px(...L.well)}"></div>`;
      // The scales as they are at rest. Lit, they are a control of their own that goes over these.
      const { figureSvg } = await import("/tools/still-sky.mjs"), [x, y, size] = L.libra, box = size * 1.3;
      document.querySelector(".sky").insertAdjacentHTML("afterend", `<div class="libra rest" style="${px(x - box / 2, y - box / 2, box, box)}">${figureSvg("libra")}</div>`);
      const { nightSky } = await import("/night-sky.js");
      // Behind the columns, the program's own stars. The open sky has only the scales, which those would tangle with.
      const open = document.createElement("canvas");
      open.className = "sky"; open.style.clipPath = `inset(${L.top}px 0 ${L.height - L.log}px ${L.side}px)`;
      document.querySelector(".sky").after(open);
      nightSky(document.querySelector(".sky"), { map, hour, still: true });
      nightSky(open, { clear: () => [L.side, L.top, L.side + 290, L.log], hour, still: true });
    }, { L: LAYOUT, map, hour });
    await sky.waitForTimeout(400);
    await sky.screenshot({ path: path.join(dir, `${name}.png`) });
    await sky.close();
  }
}

// The program's icon: the scales, lit, on a piece of the same sky. The small sizes are only for Windows' icon file.
const icons = [];
for (const size of [16, 24, 32, 48, 64, 256]) {
  const page = await browser.newPage({ viewport: { width: size, height: size } });
  await page.goto(origin);
  await page.evaluate(async (size) => {
    const { markPaths } = await import("/constellations.js");
    document.body.className = "sheet";
    document.body.innerHTML = `<div class="icon-tile" style="inset:0;--s:${size}px"><svg viewBox="0 0 28 28">${markPaths("libra")}</svg></div>`;
  }, size);
  icons.push([size, await page.screenshot({ path: [48, 256].includes(size) ? path.join(OUT, `icon-${size}.png`) : undefined, omitBackground: true })]);
  await page.close();
}
fs.writeFileSync(path.join(REPO, "packaging/keyweight.ico"), ico(icons));
await browser.close(); server.close();
fs.writeFileSync(path.join(OUT, "theme.json"), JSON.stringify({ palette, layout: LAYOUT, colours, sprites: sheet.at }, null, 1) + "\n");
