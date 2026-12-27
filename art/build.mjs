/**
 * Draws everything in keyweight/assets/ except the fonts (fonts.py makes those).
 *
 * Keyweight's window is Tk, which can't draw smooth round corners or a sky of small stars. So the look is drawn
 * here, once, by a browser, from Jade Obsidian v4's real stylesheets, and the program only shows the pictures. Run it after changing art.css, sky.mjs, LAYOUT, the palette, the template or the program's functions (they
 * are the stars); the program itself never needs it.
 *
 *   node art/build.mjs [palette]      (amber by default, the palette Keyweight wears on the portfolio)
 *
 * Needs Playwright with Chromium (NODE_MODULES says where, if not beside this file) and a clone of
 * crolfes-webtemplate beside this repo (TEMPLATE says where, if elsewhere).
 *
 * Writes into keyweight/assets, for 1x and 2x screens: <n>x/sheet.png (every control, side by side) and <n>x/sky.png (the
 * whole window's background). And theme.json: colours, sizes, and where each
 * control is on the sheet. theme.py reads that, so no colour or size is written twice.
 */
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { layOut } from "./sky.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url)), REPO = path.dirname(HERE), OUT = path.join(REPO, "keyweight/assets");
const TEMPLATE = process.env.TEMPLATE ?? path.join(REPO, "../crolfes-webtemplate"), KIT = path.join(TEMPLATE, "jade-obsidian-v4");
const { chromium } = createRequire(path.join(process.env.NODE_MODULES ?? path.join(HERE, "node_modules"), "x.js"))("playwright");
const palette = process.argv[2] ?? "amber";

/**
 * Where things are in the window, in pixels at 1x. The columns and their lines are part of the background. The height is as
 * much as the double-size pictures can have on a screen 1080 pixels high (theme.py checks), so grow the width instead.
 */
const LAYOUT = {
  width: 800, height: 480,
  side: 296, // width of the settings column
  top: 64, // height of the bar over the right side, and of the name beside it
  log: 324, // where the event log's column starts
  blocks: [63, 132, 284], // lines across the settings column; the first goes on from the one under the bar
  lines: [320, 374, 464, 96], // the event log's text: x, y, width, height
  lit: [624, 68, 172, 252], // the piece of open sky that lights: x, y, width, height
};

/**
 * The mark before the word that says how things are ("Holding"): one ring, and what is inside it is the state. Every state
 * has the same parts, so one can turn into any other: disc is the disc's radius, wedge how many hundredths of the ring's
 * inside are filled, clockwise from the top, and slash how long the line across it is. The program names them in the same
 * order (widgets.py), and has the same number of steps.
 */
const STATES = {
  ready: { colour: "text-muted", disc: 0, wedge: 0, slash: 0 },
  hold: { colour: "accent-light", disc: 3.85, wedge: 0, slash: 0 },
  tap: { colour: "accent-light", disc: 0, wedge: 50, slash: 0 },
  bad: { colour: "color-danger-text", disc: 0, wedge: 0, slash: 13 },
};
const STATE_STEPS = 16;

/** Draw state a on its way to state b: part of 0 is a, 1 is b. What leaves goes first and what comes starts later, so the two are never both at full size. */
function stateMark(a, b, part) {
  const between = (key) => {
    const from = STATES[a][key], to = STATES[b][key], p = to < from ? Math.min(1, part / 0.7) : Math.max(0, (part - 0.3) / 0.7);
    return from + (to - from) * p;
  };
  const disc = between("disc"), wedge = between("wedge"), slash = between("slash");
  // Each part is left out at nothing: a line of no length would still show its round ends.
  return `<svg viewBox="0 0 16 16" style="color:color-mix(in srgb, var(--${STATES[b].colour}) ${part * 100}%, var(--${STATES[a].colour}))">
    <circle class="line" cx="8" cy="8" r="6.2" stroke-width="1.6"/>
    ${wedge ? `<circle class="line" cx="8" cy="8" r="3.1" stroke-width="6.2" pathLength="100" stroke-dasharray="${wedge} 200" transform="rotate(-90 8 8)"/>` : ""}
    ${disc ? `<circle cx="8" cy="8" r="${disc}"/>` : ""}
    ${slash ? `<rect x="${8 - slash / 2}" y="7.15" width="${slash}" height="1.7" rx=".85" transform="rotate(-45 8 8)"/>` : ""}</svg>`;
}
/** Every pair of states once, as [a, b]; the program plays a pair backwards for the way back. */
const PAIRS = Object.keys(STATES).flatMap((a, i, all) => all.slice(i + 1).map((b) => [a, b]));

/**
 * The controls: [classes, width, height, margin, cut]. The margin is room for what reaches outside it (the focus line, a
 * weight in the air). `cut` is how much of each end keeps its shape when the control is made wider; without one it has a
 * single size.
 */
const SPRITES = {
  button: ["btn", 48, 40, 0, 21], "button-hover": ["btn hover", 48, 40, 0, 21],
  main: ["btn main", 48, 40, 0, 21], "main-hover": ["btn main hover", 48, 40, 0, 21], "quiet-hover": ["btn quiet hover", 48, 40, 0, 21],
  ring: ["ring", 48, 40, 7, 21], "ring-thumb": ["ring-thumb", 20, 20, 7, 0],
  seg: ["well", 48, 40, 0, 21], key: ["picked", 40, 34, 0, 18], entry: ["box", 48, 40, 0, 21],
  track: ["track", 20, 6, 0, 5], thumb: ["thumb", 20, 20, 0, 0], "thumb-off": ["thumb off", 20, 20, 0, 0],
  kbd: ["chip small", 40, 22, 0, 8], chip: ["chip", 40, 28, 0, 10], "chip-wait": ["chip wait", 40, 28, 0, 10],
  ...Object.fromEntries(PAIRS.flatMap(([a, b]) => Array.from({ length: STATE_STEPS + 1 }, (_, i) => [`state-${a}-${b}-${i}`, ["state", 16, 16, 0, 0]]))), // put in below too
  cap: ["cap", 64, 64, 0, 22],
  ...Object.fromEntries([0, 1, 2, 3, 4].map((i) => [`weight-${i}`, [`weight drop-${i}`, 50, 50, 24, 0]])),
  hud: ["hud", 60, 36, 0, 27], "hud-layout": ["hud layout", 60, 36, 0, 27],
  mark: ["mark", 26, 26, 1, 0], // its picture is put in below, like the lit stars'
  ...Object.fromEntries(["continuous", "strobe"].flatMap((mode) => [1, 2, 3, 4].map((i) => [`lit-${mode}-${i}`, [`lit-${i}`, LAYOUT.lit[2], LAYOUT.lit[3], 0, 0]]))),
};

/** Tokens the program writes text with or fills a plain area with. */
const COLOURS = ["bg-base", "bg-raised", "bg-elevated", "bg-overlay", "text-primary", "text-secondary", "text-muted", "accent", "accent-light", "on-accent"];

/** Serve the template and this folder to the browser: modules and fonts don't load from file:// addresses. */
function serve() {
  const types = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".woff2": "font/woff2" };
  const server = http.createServer((req, res) => {
    const url = decodeURIComponent(req.url.split("?")[0]);
    if (url === "/") { res.setHeader("content-type", "text/html"); return res.end(PAGE); }
    // The scales are from v3's constellations: v4 has none.
    const file = url.startsWith("/art/") ? path.join(HERE, url.slice(5)) : url === "/constellations.js" ? path.join(TEMPLATE, "jade-obsidian-v3", url) : path.join(KIT, url);
    try { const body = fs.readFileSync(file); res.setHeader("content-type", types[path.extname(file)] ?? "text/plain"); res.end(body); } catch { res.statusCode = 404; res.end(); }
  });
  return new Promise((done) => server.listen(0, "127.0.0.1", () => done(server)));
}
const PAGE = `<!doctype html><html data-palette="${palette}"><meta charset="utf-8">${["tokens", "components"].map((n) => `<link rel="stylesheet" href="/${n}.css">`).join("")}<link rel="stylesheet" href="/art/art.css"><body></body></html>`;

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
const map = JSON.parse(execFileSync("python3", [path.join(KIT, "tools/python-map.py"), path.join(REPO, "keyweight")], { encoding: "utf8" })); // the sky is this program's own: its functions are the stars
const stars = layOut(map);
const lit = Object.fromEntries(["continuous", "strobe"].map((mode) => [mode, stars.lit(mode, LAYOUT.lit)]));
const states = Object.fromEntries(PAIRS.flatMap(([a, b]) => Array.from({ length: STATE_STEPS + 1 }, (_, i) => [`state-${a}-${b}-${i}`, stateMark(a, b, i / STATE_STEPS)])));
const sheet = pack();
let colours;
for (const scale of [1, 2]) {
  const dir = path.join(OUT, `${scale}x`);
  fs.mkdirSync(dir, { recursive: true });

  // The controls, on nothing, so their edges are see-through.
  const page = await browser.newPage({ viewport: { width: sheet.size[0], height: sheet.size[1] }, deviceScaleFactor: scale });
  page.on("pageerror", (e) => { throw e; });
  await page.goto(origin);
  colours = await page.evaluate(async ({ at, sprites, names, lit, states }) => {
    const { markPaths } = await import("/constellations.js");
    document.body.className = "sheet";
    for (const [name, [x, y, , , m]] of Object.entries(at)) {
      const [cls, w, h] = sprites[name], el = document.createElement("div");
      el.className = cls; el.style.cssText = `left:${x + m}px;top:${y + m}px;width:${w}px;height:${h}px`;
      if (name === "mark") el.innerHTML = `<svg viewBox="2 2 24 24">${markPaths("libra")}</svg>`;
      if (states[name]) el.innerHTML = states[name];
      if (name.startsWith("lit-")) el.innerHTML = lit[name.split("-")[1]];
      document.body.append(el);
    }
    // Tk wants #rrggbb, whatever notation the browser hands back; a canvas turns any of them into that.
    const css = getComputedStyle(document.documentElement), pen = document.createElement("canvas").getContext("2d");
    return Object.fromEntries(names.map((n) => { pen.fillStyle = css.getPropertyValue(`--${n}`).trim(); return [n, pen.fillStyle]; }));
  }, { at: sheet.at, sprites: SPRITES, names: COLOURS, lit, states });
  await page.screenshot({ path: path.join(dir, "sheet.png"), omitBackground: true });
  await page.close();

  // The window's background: the open sky, and the columns beside it.
  const back = await browser.newPage({ viewport: { width: LAYOUT.width, height: LAYOUT.height }, deviceScaleFactor: scale });
  await back.goto(origin);
  await back.evaluate(({ L, open, behind }) => {
    const px = (x, y, w, h) => `left:${x}px;top:${y}px;width:${w}px;height:${h}px`, [side, top, log] = [[0, 0, L.side, L.height], [L.side, 0, L.width - L.side, L.top], [L.side, L.log, L.width - L.side, L.height - L.log]];
    document.body.style.background = "var(--bg-base)";
    document.body.innerHTML = `${open}${behind}<div class="frame-side" style="${px(...side)}"></div><div class="frame-top" style="${px(...top)}"></div><div class="frame-log" style="${px(...log)}"></div>
      ${L.blocks.map((y) => `<div class="rule" style="top:${y}px;width:${L.side - 1}px"></div>`).join("")}`;
  }, { L: LAYOUT, open: stars.sky(true, [0, 0, LAYOUT.width, LAYOUT.height]), behind: stars.sky(false, [0, 0, LAYOUT.width, LAYOUT.height]) });
  await back.screenshot({ path: path.join(dir, "sky.png") });
  await back.close();
}

// The program's icon: the scales on the same near-black. The small sizes are only for Windows' icon file.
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
