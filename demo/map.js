// The town map, drawn as SVG: streets, river, places, routes, riders and vans.
import { clockSeconds, el, positionAt, loadAt } from "./util.js";

const PAD = 220;

export function makeMap(svg, town) {
  const xs = town.corners.map((c) => c[0]);
  const ys = town.corners.map((c) => c[1]);
  const box = {
    x: Math.min(...xs) - PAD,
    y: Math.min(...ys) - PAD,
    w: Math.max(...xs) - Math.min(...xs) + 2 * PAD,
    h: Math.max(...ys) - Math.min(...ys) + 2 * PAD,
  };
  svg.setAttribute("viewBox", `${box.x} ${box.y} ${box.w} ${box.h}`);

  const layers = {};
  svg.replaceChildren();
  for (const name of ["ground", "routes", "places", "pins", "live"]) {
    layers[name] = svg.appendChild(el("g"));
  }
  drawGround(layers.ground, town);

  // One screen pixel in map units, so that text stays readable at any width.
  const pixel = () => box.w / (svg.getBoundingClientRect().width || box.w);
  let vans = [];

  function corner(n) {
    return town.corners[n];
  }

  // Everything that changes only when the plan or the chosen rider changes.
  function draw(view) {
    const px = pixel();
    const narrow = svg.getBoundingClientRect().width < 560;
    layers.routes.replaceChildren();
    view.tracks.forEach((track, index) => {
      const shift = (index - (view.tracks.length - 1) / 2) * 22;
      const points = (moves) => moves.map(([, n]) => `${corner(n)[0] + shift},${corner(n)[1] + shift}`).join(" ");
      const colour = view.colour(track.van);
      layers.routes.append(el("polyline", { class: "route", points: points(track.moves), stroke: colour, "stroke-width": 24 }));
      if (view.ride && view.ride.van === track.van) {
        const part = track.moves.filter(([t]) => t >= view.ride.from && t <= view.ride.to);
        layers.routes.append(el("polyline", { class: "route ride", points: points(part), stroke: colour, "stroke-width": 46 }));
      }
    });

    layers.places.replaceChildren();
    const wanted = new Set(view.rider ? [view.rider.from, view.rider.to] : []);
    for (const [name, n] of Object.entries(town.places)) {
      const [x, y] = corner(n);
      layers.places.append(el("rect", { x: x - 4 * px, y: y - 4 * px, width: 8 * px, height: 8 * px, fill: "#d5dfdd" }));
      // On a phone only the chosen rider's places are named, or the labels collide.
      if (!narrow && !wanted.has(n)) {
        const right = x > box.x + box.w * 0.85;
        layers.places.append(el("text", { class: "place", x: x + (right ? -8 : 8) * px, y: y - 8 * px, "font-size": 13 * px, "stroke-width": 4 * px, "text-anchor": right ? "end" : "start" }, name));
      }
    }

    layers.pins.replaceChildren();
    if (view.rider) {
      pin(view.rider.from, "from " + view.rider.fromName, true, px);
      pin(view.rider.to, "to " + view.rider.toName, false, px);
    }
    if (view.draft !== null) pin(view.draft, "new pickup", true, px);

    layers.live.replaceChildren();
    vans = view.tracks.map((track) => {
      const g = el("g");
      const r = Math.max(80, 11 * px);
      g.append(el("circle", { r, fill: view.colour(track.van), stroke: "#0d1716", "stroke-width": 2 * px }));
      g.append(el("text", { y: 4.5 * px, "font-size": 13 * px, "text-anchor": "middle", style: "fill:#0d1716;stroke:none;font-weight:700" }, view.vanName(track.van)[0]));
      const load = g.appendChild(el("text", { y: -r - 5 * px, "font-size": 12 * px, "stroke-width": 4 * px, "text-anchor": "middle" }));
      layers.live.append(g);
      return { track, g, load, capacity: view.capacity(track.van) };
    });
    draw.waiting = layers.live.appendChild(el("g"));
    draw.view = view;
  }

  function pin(n, label, filled, px) {
    const [x, y] = corner(n);
    const g = el("g", { class: "pin" });
    g.append(el("circle", { cx: x, cy: y, r: 9 * px, fill: filled ? "#ff7a3d" : "#142321", stroke: "#ff7a3d", "stroke-width": 4 * px }));
    const left = x > box.x + box.w * 0.7;
    const low = y > box.y + box.h * 0.86;
    g.append(el("text", { x: x + (left ? -14 : 14) * px, y: y + (low ? -12 : 20) * px, "font-size": 14 * px, "stroke-width": 5 * px, "text-anchor": left ? "end" : "start" }, label));
    layers.pins.append(g);
  }

  // Everything that moves with the clock.
  function tick(time) {
    const view = draw.view;
    if (!view) return;
    const px = pixel();
    for (const van of vans) {
      const [x, y] = positionAt(van.track.moves, town.corners, time);
      van.g.setAttribute("transform", `translate(${x} ${y})`);
      const load = loadAt(van.track.cargo, time);
      const parts = [];
      if (load.seats) parts.push(`${load.seats}/${van.capacity.seats}`);
      if (load.wheelchairs) parts.push("wheelchair");
      van.load.textContent = parts.join(" + ");
    }
    draw.waiting.replaceChildren();
    for (const rider of view.waiting) {
      if (time >= clockSeconds(rider.earliest) && time < rider.until) {
        const [x, y] = corner(rider.from);
        draw.waiting.append(el("circle", { cx: x - 9 * px, cy: y - 9 * px, r: 5 * px, fill: rider.out ? "#ff7a3d" : "#ffffff", stroke: "#0d1716", "stroke-width": 1.5 * px }));
      }
    }
  }

  // The corner nearest to a click.
  function cornerAt(event) {
    const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(svg.getScreenCTM().inverse());
    let best = 0;
    let bestDistance = Infinity;
    town.corners.forEach(([x, y], n) => {
      const d = (x - point.x) ** 2 + (y - point.y) ** 2;
      if (d < bestDistance) [best, bestDistance] = [n, d];
    });
    return best;
  }

  return { draw, tick, cornerAt };
}

function drawGround(layer, town) {
  layer.append(el("polyline", { class: "river", points: town.river.map((p) => p.join(",")).join(" "), "stroke-width": 120 }));
  for (const street of [...town.streets].sort((a, b) => a.main - b.main)) {
    const [ax, ay] = town.corners[street.a];
    const [bx, by] = town.corners[street.b];
    layer.append(el("line", { class: street.main ? "street main" : "street", x1: ax, y1: ay, x2: bx, y2: by, "stroke-width": street.main ? 48 : 22 }));
    if (street.oneway) {
      const angle = (Math.atan2(by - ay, bx - ax) * 180) / Math.PI;
      layer.append(el("path", { class: "arrow", d: "M-22,-30 L22,0 L-22,30", "stroke-width": 13, transform: `translate(${(ax + bx) / 2} ${(ay + by) / 2}) rotate(${angle})` }));
    }
  }
}
