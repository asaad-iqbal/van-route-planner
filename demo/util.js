// Small helpers shared by the page, the map and the timeline.
const SVG = "http://www.w3.org/2000/svg";

export function el(name, attributes = {}, text) {
  const node = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

export function html(name, properties = {}, ...children) {
  const node = document.createElement(name);
  Object.assign(node, properties);
  node.append(...children);
  return node;
}

export function clockSeconds(text) {
  const [h, m, s = 0] = text.split(":").map(Number);
  return h * 3600 + m * 60 + s;
}

export function clock(seconds) {
  const whole = Math.floor(seconds / 60);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

// "8:05" as the "08:05" that a time input wants.
export function inputTime(text) {
  return clock(clockSeconds(text)).padStart(5, "0");
}

// Where a van is: `moves` is [time, corner], in a straight line between entries.
export function positionAt(moves, corners, time) {
  let i = 0;
  while (i + 1 < moves.length && moves[i + 1][0] <= time) i += 1;
  const [t0, a] = moves[i];
  if (i + 1 === moves.length || time <= t0) return corners[a];
  const [t1, b] = moves[i + 1];
  const part = (time - t0) / (t1 - t0);
  return [0, 1].map((axis) => corners[a][axis] + part * (corners[b][axis] - corners[a][axis]));
}

export function loadAt(cargo, time) {
  let load = { seats: 0, wheelchairs: 0 };
  for (const change of cargo) {
    if (change.time > time) break;
    load = change;
  }
  return load;
}
