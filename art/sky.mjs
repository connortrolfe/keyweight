/**
 * Keyweight's sky: its own functions as small stars and the calls between them as hairlines, as plain SVG. The template's
 * engine would place them by itself, but this window is small, so the groups are placed by hand: what a hold runs through is
 * on the open sky, clear of the words, and the rest is behind the columns.
 */

/** Where each class or file of the program sits in the window, in pixels at 1x: [middle x, middle y, radius]. */
const AT = {
  KeyRouter: [692, 104, 40], KeyStateTracker: [603, 98, 24], StateMachine: [640, 184, 44], KeySimulator: [714, 246, 33], OverlayWindow: [604, 268, 32],
  ControlPanel: [134, 416, 56], Theme: [44, 104, 34], Button: [216, 34, 30], Segmented: [226, 132, 26], Slider: [110, 236, 34], NumberEntry: [50, 186, 26], Control: [214, 300, 32],
  Motion: [540, 26, 16], StateMark: [500, 334, 14], keys: [470, 26, 24], app: [612, 24, 10], config: [396, 28, 10], LogView: [420, 334, 26], theme: [560, 334, 10], widgets: [640, 336, 6], simulator: [30, 300, 6], overlay: [24, 250, 6],
};
/** The groups on the open sky. */
const OPEN = ["KeyRouter", "KeyStateTracker", "StateMachine", "KeySimulator", "OverlayWindow"];
/** The main functions that run when a hold starts: they light. The last one depends on the mode. */
const PATH = ["KeyRouter.handle", "KeyRouter._handle_key_down", "KeyStateTracker.get_pressed", "StateMachine.on_trigger_pressed", "StateMachine._push_state"];
const LAST = { continuous: "KeySimulator.hold_keys", strobe: "KeySimulator.strobe_keys" };

/**
 * Lay the program out. `map` is its skeleton (the template's tools/python-map.py), `unit` the template's stable number for
 * a name. Out: { sky(open, box), lit(mode, box) }, each giving an SVG of the piece of window inside box, [x, y, w, h].
 * Throws if the program has a class or file with no place above, or no longer has a function that lights.
 */
export function layOut(map, unit) {
  const stars = {}, n = (v) => +v.toFixed(2);
  for (const id of [...PATH, ...Object.values(LAST)]) if (!map.nodes[id]) throw new Error(`${id} lights, but the program has no such function: change PATH in sky.mjs`);
  // Busiest first. Of eight spots its name gives, a star takes the one farthest from those already in its group.
  for (const [id, { group, weight }] of Object.entries(map.nodes).sort((a, b) => b[1].weight - a[1].weight)) {
    if (!AT[group]) throw new Error(`${group} has no place in the window: add it to AT in sky.mjs`);
    const [gx, gy, r] = AT[group], near = Object.values(stars).filter((s) => s.group === group);
    const spots = Array.from({ length: 8 }, (_, i) => { const t = 6.283 * unit(id, `a${i}`), d = r * Math.sqrt(unit(id, `d${i}`)); return { x: gx + Math.cos(t) * d, y: gy + Math.sin(t) * d }; });
    const room = (p) => Math.min(99, ...near.map((s) => Math.hypot(s.x - p.x, s.y - p.y)));
    stars[id] = { ...spots.sort((a, b) => room(b) - room(a))[0], group, r: Math.min(1.55, 0.6 + 0.24 * Math.sqrt(weight)) };
  }
  const line = ([a, b]) => `M${n(stars[a].x)} ${n(stars[a].y)}L${n(stars[b].x)} ${n(stars[b].y)}`;
  const dots = (list, more = 0) => list.map((s) => `<circle cx="${n(s.x)}" cy="${n(s.y)}" r="${n(s.r + more)}"/>`).join("");
  const svg = (body, [x, y, w, h], cls) => `<svg class="${cls}" viewBox="${x} ${y} ${w} ${h}" width="${w}" height="${h}">${body}</svg>`;
  return {
    /** The stars at rest: of the open sky, with a few specks round them, or of the columns. Those show no calls from one group to another, which would cross the open sky. */
    sky(open, box) {
      const here = (id) => OPEN.includes(stars[id].group) === open, links = map.links.filter(([a, b]) => here(a) && here(b)), same = ([a, b]) => stars[a].group === stars[b].group;
      const specks = open ? Array.from({ length: 16 }, (_, i) => ({ x: box[0] + unit(`d${i}`, "x") * box[2], y: box[1] + unit(`d${i}`, "y") * box[3], r: 0.35 + 0.25 * unit(`d${i}`, "r") })) : [];
      return svg(`<path class="near" d="${links.filter(same).map(line).join("")}"/><path class="far" d="${links.filter((l) => open && !same(l)).map(line).join("")}"/><g class="speck">${dots(specks)}</g><g class="star">${dots(Object.keys(stars).filter(here).map((id) => stars[id]))}</g>`, box, `stars ${open ? "open" : "behind"}`);
    },
    /** What a hold lights, over the stars at rest. */
    lit(mode, box) {
      const ids = [...PATH, LAST[mode]], on = ids.map((id) => stars[id]);
      return svg(`<path d="${map.links.filter(([a, b]) => ids.includes(a) && ids.includes(b)).map(line).join("")}"/><g class="halo">${dots(on, 3)}</g>${dots(on, 0.4)}`, box, "lit");
    },
  };
}
