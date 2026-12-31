// One lane per seat of every van: who is on board, and when. A full van looks full.
import { clock, el } from "./util.js";

const SEAT = 14;
const CHAIR = 8;
const GAP = 10;
const LEFT = 52;
const AXIS = 20;

export function drawTimeline(host, view, onPick) {
  const width = Math.max(280, host.clientWidth);
  const [from, to] = view.span;
  const x = (t) => LEFT + ((t - from) / (to - from)) * (width - LEFT - 4);
  const svg = el("svg", { role: "img", "aria-label": "Who is on board each van through the morning" });
  let y = AXIS;
  // Behind the lanes' blocks, sized once the height is known.
  const shade = view.wanted && el("rect", { class: "wanted" });

  for (const track of view.tracks) {
    const capacity = view.capacity(track.van);
    const chair = capacity.wheelchairs ? CHAIR : 0;
    const height = chair + capacity.seats * SEAT;
    svg.append(el("text", { x: 0, y: y + height / 2 + 4 }, view.vanName(track.van)));
    if (chair) svg.append(el("rect", { class: "lane", x: LEFT, y, width: width - LEFT - 4, height: chair - 2 }));
    svg.append(el("rect", { class: "lane", x: LEFT, y: y + chair, width: width - LEFT - 4, height: capacity.seats * SEAT }));

    if (shade && !shade.isConnected) svg.append(shade);
    const seatFree = new Array(capacity.seats).fill(0);
    const chairFree = new Array(capacity.wheelchairs).fill(0);
    for (const ride of view.rides.filter((r) => r.van === track.van).sort((a, b) => a.from - b.from)) {
      const colour = view.colour(track.van);
      const blocks = [];
      const take = (free, count, top, size) => {
        for (let unit = 0; unit < free.length && count > 0; unit += 1) {
          if (free[unit] > ride.from) continue;
          free[unit] = ride.to;
          blocks.push([top + unit * size, size]);
          count -= 1;
        }
      };
      take(chairFree, ride.wheelchairs, y, chair);
      take(seatFree, ride.seats, y + chair, SEAT);
      const g = el("g", { "data-rider": ride.id });
      for (const [top, size] of blocks) {
        g.append(el("rect", { class: "aboard", x: x(ride.from), y: top, width: Math.max(3, x(ride.to) - x(ride.from)), height: size - 1, fill: colour }));
      }
      const seatBlock = blocks.find(([, size]) => size === SEAT);
      if (seatBlock && x(ride.to) - x(ride.from) > ride.name.length * 7 + 6) {
        g.append(el("text", { class: "aboard-name", x: x(ride.from) + 4, y: seatBlock[0] + 10.5 }, ride.name));
      }
      svg.append(g);
    }
    y += height + GAP;
  }

  if (view.wanted) {
    const { from: a, to: b, name } = view.wanted;
    for (const [key, value] of Object.entries({ x: x(a), y: AXIS - 4, width: x(b) - x(a), height: y - AXIS })) shade.setAttribute(key, value);
    for (const t of [a, b]) svg.append(el("line", { class: "wanted-edge", x1: x(t), x2: x(t), y1: AXIS - 4, y2: y - 4 }));
    const late = x(a) > width - 190;
    svg.append(el("text", { class: "wanted-name", x: late ? x(b) : x(a), y: y + 12, "text-anchor": late ? "end" : "start" }, `${name} wants ${clock(a)} to ${clock(b)}`));
    y += 18;
  }

  // Hour marks, fewer on a narrow screen.
  const step = width < 480 ? 1800 : 900;
  for (let t = Math.ceil(from / step) * step; t <= to; t += step) {
    const edge = x(t) > width - 22 ? "end" : "middle";
    svg.append(el("text", { x: x(t), y: 11, "text-anchor": edge }, clock(t)));
  }

  const now = svg.appendChild(el("line", { class: "now", y1: AXIS - 6, y2: y - 2 }));
  svg.setAttribute("viewBox", `0 0 ${width} ${y + 6}`);
  svg.addEventListener("click", (event) => {
    const box = svg.getBoundingClientRect();
    const at = ((event.clientX - box.left) / box.width) * width;
    const time = from + ((at - LEFT) / (width - LEFT - 4)) * (to - from);
    onPick(Math.min(to, Math.max(from, time)), event.target.closest("[data-rider]")?.dataset.rider);
  });
  host.replaceChildren(svg);

  return (time) => {
    now.setAttribute("x1", x(time));
    now.setAttribute("x2", x(time));
  };
}
