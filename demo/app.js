// The page: keeps the current problem and plan, shows the answer, and asks Python
// (in worker.js) to plan again when something changes.
import { makeMap } from "./map.js";
import { drawTimeline } from "./timeline.js";
import { clock, clockSeconds, html, inputTime } from "./util.js";

const COLOURS = ["#74baff", "#4fd69c", "#ffce45", "#c4aeff", "#ff8fa3"];
const NAMES = ["Noor", "Sam", "Tara", "Uri", "Vera", "Wes", "Yara", "Zed", "Bo", "Kit", "Liv", "Max"];
const SPEED = 90; // seconds of the day per second of play
const $ = (id) => document.getElementById(id);
const still = matchMedia("(prefers-reduced-motion: reduce)");

let town, map, example, moveNow;
let now = null; // {problem, plan, tracks, fleet, off, reasons}
let wanted = null; // the problem being planned, if any
let selected = null;
let draft = null; // pickup corner of a rider being added on the map
let time = 0;
let playing = false;
let version = 0;
let message = "";
const history = [];

// -- Python ----------------------------------------------------------------

const worker = new Worker("worker.js", { type: "module" });
const waiting = new Map();
let calls = 0;
let python = "loading";

worker.onmessage = ({ data }) => {
  if ("ready" in data) {
    python = data.ready ? "ready" : "failed";
    showStatus();
    return;
  }
  const { resolve, reject } = waiting.get(data.id);
  waiting.delete(data.id);
  if (data.error) reject(new Error(data.error));
  else resolve(data.result);
};
worker.onerror = () => {
  python = "failed";
  showStatus();
};

function ask(call, ...args) {
  calls += 1;
  const id = calls;
  worker.postMessage({ id, call, args });
  return new Promise((resolve, reject) => waiting.set(id, { resolve, reject }));
}

function showStatus() {
  const busy = wanted !== null;
  $("python").textContent =
    python === "failed"
      ? "Python did not load, so changes cannot be planned. The saved example still works."
      : python === "loading"
        ? busy
          ? "Loading Python, then planning your change…"
          : "Saved example. Loading Python…"
        : busy
          ? "Planning in your browser…"
          : "Python ready. Changes are planned in your browser.";
}

// -- looking things up -----------------------------------------------------

const riders = () => now.problem.riders;
const rider = (id) => riders().find((r) => r.id === id);
const vanName = (id) => now.problem.vans.find((v) => v.id === id)?.name ?? id;
const colour = (id) => COLOURS[Math.max(0, now.fleet.findIndex((v) => v.id === id)) % COLOURS.length];
const cornerOf = (place) => (typeof place === "string" ? town.places[place] : place);
const unserved = (id) => now.plan.unserved.includes(id);

function capacity(id) {
  const van = now.problem.vans.find((v) => v.id === id);
  return { seats: van.seats, wheelchairs: van.wheelchair_places };
}

function placeName(place) {
  if (typeof place === "string") return place;
  const [x, y] = town.corners[place];
  const near = Object.entries(town.places)
    .map(([name, n]) => [name, Math.hypot(town.corners[n][0] - x, town.corners[n][1] - y)])
    .sort((a, b) => a[1] - b[1])[0];
  return near[1] === 0 ? near[0] : `a corner near ${near[0]}`;
}

function boarding(r) {
  const b = now.problem.boarding;
  return b.base + b.extra_person * (r.party - 1) + (r.wheelchair ? b.wheelchair : 0);
}

// One entry per rider on a van: when boarding starts and when they are out.
function rides() {
  return now.plan.routes.flatMap((route) =>
    route.stops
      .filter((s) => s.kind === "pickup")
      .map((s) => {
        const r = rider(s.rider);
        const out = route.stops.find((d) => d.kind === "dropoff" && d.rider === s.rider);
        return {
          id: r.id, name: r.name, van: route.van,
          from: clockSeconds(s.time), to: clockSeconds(out.time) + boarding(r), there: clockSeconds(out.time),
          seats: r.party - (r.wheelchair ? 1 : 0), wheelchairs: r.wheelchair ? 1 : 0,
        };
      }),
  );
}

function span() {
  const starts = riders().map((r) => clockSeconds(r.earliest));
  const ends = riders().map((r) => clockSeconds(r.arrive_by));
  for (const route of now.plan.routes) {
    if (!route.stops.length) continue;
    starts.push(clockSeconds(route.leave));
    ends.push(clockSeconds(route.back));
  }
  const from = starts.length ? Math.min(...starts) : 7 * 3600;
  const to = ends.length ? Math.max(...ends) : from + 7200;
  return [Math.floor(from / 300) * 300, Math.ceil(to / 300) * 300];
}

// -- drawing the page --------------------------------------------------------

function render() {
  showAnswer();
  showHelp();
  showLists();
  showForms();
  redraw();
}

function showAnswer() {
  const who = $("who");
  const left = now.plan.unserved.map(rider);
  who.replaceChildren(
    html("span", { className: "label", textContent: left.length ? "Left out:" : "Everyone rides." }),
    ...left.map((r) =>
      html("button", { type: "button", textContent: r.name, ariaPressed: String(r.id === selected), onclick: () => select(r.id) }),
    ),
  );

  const r = rider(selected);
  let sentence = "No riders yet. Click the map or use the form to add one.";
  let advice = message;
  let certainty = "";
  let offer = null;
  if (r && !unserved(r.id)) {
    const ride = rides().find((x) => x.id === r.id);
    sentence = `${r.name} rides in ${vanName(ride.van)}: picked up at ${placeName(r.from)} at ${clock(ride.from)}, at ${placeName(r.to)} by ${clock(ride.there)}.`;
    certainty = `Asked for a pickup from ${r.earliest} to ${r.latest}, arriving by ${r.arrive_by}${r.party > 1 ? `, ${r.party} people` : ""}${r.wheelchair ? ", with a wheelchair" : ""}.`;
  } else if (r) {
    const reason = now.reasons[r.id];
    sentence = reason ? reason.headline : `${r.name} is not in the plan. Looking for the reason…`;
    if (reason) {
      offer = reason.suggestions[0] ?? null;
      advice = reason.advice;
      const smallest = !offer || offer.kind === "extra van" ? "" : offer.smallest_proved
        ? " No smaller change of this kind works."
        : " A smaller change may exist.";
      certainty = reason.certainty_text + smallest;
    }
  }
  $("sentence").textContent = sentence;
  $("advice").textContent = advice;
  $("certainty").textContent = certainty;
  $("try").hidden = !offer;
  $("try").onclick = () => adopt(offer);
  $("undo").hidden = history.length === 0;
}

function showHelp() {
  const reason = unserved(selected) ? now.reasons[selected] : null;
  $("help").hidden = !reason;
  if (!reason) return;
  $("suggestions").replaceChildren(
    ...reason.suggestions.map((s) =>
      html("li", {}, html("span", { textContent: s.text }), html("button", { type: "button", textContent: "Try", ariaLabel: `Try: ${s.text}`, onclick: () => adopt(s) })),
    ),
  );
  if (!reason.suggestions.length) $("suggestions").replaceChildren(html("li", { textContent: reason.advice }));
  $("notes").replaceChildren(...reason.notes.map((n) => html("li", { textContent: n })));
  $("van-reasons").replaceChildren(
    ...reason.vans.map((v) => {
      const item = html("li", {}, swatch(colour(v.van)), `${vanName(v.van)}: ${v.text}.`);
      return item;
    }),
  );
}

function swatch(c) {
  const mark = html("span", { className: "swatch" });
  mark.style.setProperty("--c", c);
  return mark;
}

function showLists() {
  const carried = new Map(rides().map((r) => [r.id, r.van]));
  $("riders").replaceChildren(
    ...riders().map((r) => {
      const van = carried.get(r.id);
      const button = html(
        "button",
        { type: "button", ariaPressed: String(r.id === selected), className: van ? "" : "out", onclick: () => select(r.id) },
        swatch(van ? colour(van) : "#ff7a3d"),
        r.name,
      );
      button.title = van ? `rides in ${vanName(van)}` : "left out";
      button.ariaLabel = `${r.name}, ${button.title}`;
      return html("li", {}, button);
    }),
  );
  $("vans").replaceChildren(
    ...now.fleet.map((v) => {
      const box = html("input", { type: "checkbox", checked: !now.off.has(v.id) });
      box.onchange = () => toggleVan(v.id, box.checked);
      const detail = `${v.seats} seats${v.wheelchair_places ? ", wheelchair place" : ""}, ${v.shift[0]} to ${v.shift[1]}`;
      return html("label", {}, box, swatch(colour(v.id)), `${v.name}: ${detail}`);
    }),
  );
}

function showForms() {
  const r = rider(selected);
  $("change").hidden = !r;
  if (!r) return;
  $("change-name").textContent = r.name;
  const form = $("change-form");
  for (const key of ["earliest", "latest", "arrive_by"]) form.elements[key].value = inputTime(r[key]);
  form.elements.max_ride_min.value = r.max_ride_min;
}

function redraw() {
  const r = rider(selected);
  const carried = rides();
  const ride = carried.find((x) => x.id === selected);
  const view = {
    tracks: now.tracks,
    colour,
    vanName,
    capacity,
    rides: carried,
    span: span(),
    draft,
    ride: ride && { van: ride.van, from: ride.from, to: ride.there },
    rider: r && { from: cornerOf(r.from), to: cornerOf(r.to), fromName: placeName(r.from), toName: placeName(r.to) },
    waiting: riders().map((x) => {
      const on = carried.find((c) => c.id === x.id);
      return { from: cornerOf(x.from), earliest: x.earliest, until: on ? on.from : clockSeconds(x.latest), out: !on };
    }),
    wanted: r && unserved(r.id) ? { from: clockSeconds(r.earliest), to: clockSeconds(r.arrive_by), name: r.name } : null,
  };
  const slider = $("time");
  [slider.min, slider.max] = view.span;
  time = Math.min(view.span[1], Math.max(view.span[0], time));
  map.draw(view);
  moveNow = drawTimeline($("timeline"), view, (t, id) => {
    stop();
    if (id && id !== selected) select(id);
    setTime(t);
  });
  setTime(time);
}

function setTime(t) {
  time = t;
  $("time").value = t;
  $("time").setAttribute("aria-valuetext", clock(t));
  $("clock").textContent = clock(t);
  map.tick(t);
  moveNow(t);
}

// -- playing -----------------------------------------------------------------

let last = 0;
function frame(stamp) {
  if (!playing) return;
  const [from, to] = [Number($("time").min), Number($("time").max)];
  const next = time + (Math.min(100, stamp - last) / 1000) * SPEED;
  last = stamp;
  setTime(next > to ? from : next);
  requestAnimationFrame(frame);
}

function play() {
  playing = true;
  $("play").textContent = "Pause";
  last = performance.now();
  requestAnimationFrame(frame);
}

function stop() {
  playing = false;
  $("play").textContent = "Play";
}

// -- changing things ---------------------------------------------------------

function select(id) {
  selected = id;
  message = "";
  const r = rider(id);
  if (r) time = clockSeconds(r.earliest) - 300;
  render();
  explain(id);
}

// Ask why a rider is left out, unless the answer is already known.
async function explain(id) {
  if (!id || !unserved(id) || now.reasons[id] || python === "failed") return;
  const state = now;
  try {
    const told = await ask("why", JSON.stringify(state.problem), JSON.stringify(state.plan), id);
    if (state !== now) return;
    if (told.fits) {
      Object.assign(state, { plan: told.fits.plan, tracks: told.fits.tracks, reasons: {} });
      message = "Looking again, the planner found a place.";
    } else {
      state.reasons[id] = told;
    }
    render();
  } catch (error) {
    fail(error);
  }
}

function remember() {
  history.push({ ...now, off: new Set(now.off), selected });
  if (history.length > 30) history.shift();
}

// Plan a changed problem. The shown plan stays until the new one arrives.
async function change(problem, { off = now.off, fleet = now.fleet, pick = selected } = {}) {
  if (python === "failed") return fail(new Error("Python did not load, so this cannot be planned."));
  version += 1;
  const mine = version;
  wanted = { problem, off, fleet };
  $("problem-note").textContent = "";
  document.querySelector(".say").classList.add("busy");
  showStatus();
  try {
    const told = await ask("plan", JSON.stringify(problem), JSON.stringify(now.plan));
    if (mine !== version) return;
    remember();
    now = { problem: told.problem, plan: told.plan, tracks: told.tracks, fleet, off, reasons: {} };
    selected = rider(pick) ? pick : (now.plan.unserved[0] ?? riders()[0]?.id ?? null);
    message = "";
  } catch (error) {
    if (mine !== version) return;
    fail(error);
  }
  wanted = null;
  document.querySelector(".say").classList.remove("busy");
  showStatus();
  render();
  explain(selected);
}

function fail(error) {
  $("problem-note").textContent = `That did not work: ${error.message}`;
  $("problem-note").scrollIntoView({ block: "nearest", behavior: still.matches ? "auto" : "smooth" });
}

// The next change builds on the newest one, even if it is still being planned.
const draftProblem = () => structuredClone((wanted ?? now).problem);

// A suggestion comes with the plan that proves it, so it is shown at once.
function adopt(suggestion) {
  remember();
  const known = new Map(suggestion.problem.vans.map((v) => [v.id, v]));
  const fleet = now.fleet.map((v) => known.get(v.id) ?? v);
  for (const v of suggestion.problem.vans) if (!fleet.some((f) => f.id === v.id)) fleet.push(v);
  now = { problem: suggestion.problem, plan: suggestion.plan, tracks: suggestion.tracks, fleet, off: now.off, reasons: {} };
  const r = rider(selected);
  message = `Tried: ${suggestion.text.replace(`${r.name} would fit `, "")} The plan below is the proof.`;
  const ride = rides().find((x) => x.id === selected);
  if (ride) time = ride.from - 120;
  render();
}

function undo() {
  const back = history.pop();
  if (!back) return;
  version += 1;
  wanted = null;
  document.querySelector(".say").classList.remove("busy");
  const { selected: was, ...state } = back;
  now = state;
  selected = was;
  message = "";
  showStatus();
  render();
  explain(selected);
}

function toggleVan(id, on) {
  const off = new Set((wanted ?? now).off);
  if (on) off.delete(id);
  else off.add(id);
  const fleet = (wanted ?? now).fleet;
  const problem = { ...draftProblem(), vans: fleet.filter((v) => !off.has(v.id)) };
  change(problem, { off, fleet });
}

function addRider(details) {
  const problem = draftProblem();
  const used = new Set(problem.riders.map((r) => r.name));
  let name = NAMES.find((n) => !used.has(n));
  let number = problem.riders.length + 1;
  while (!name) {
    number += 1;
    if (!used.has(`Rider ${number}`)) name = `Rider ${number}`;
  }
  const id = name.toLowerCase().replace(" ", "-");
  problem.riders.push({ id, name, ...details });
  change(problem, { pick: id });
}

function clickMap(event) {
  const corner = map.cornerAt(event);
  if (draft === null) {
    draft = corner;
    $("hint").replaceChildren(
      `Pickup: ${placeName(corner)}. Now click the drop-off. `,
      html("button", { type: "button", textContent: "Cancel", onclick: cancelDraft }),
    );
    redraw();
    return;
  }
  if (corner === draft) return;
  const ready = Math.round(time / 300) * 300;
  const details = {
    from: draft, to: corner, earliest: clock(ready), latest: clock(ready + 600), arrive_by: clock(ready + 2100),
    party: 1, wheelchair: false, max_ride_min: 25,
  };
  cancelDraft();
  addRider(details);
}

function cancelDraft() {
  draft = null;
  $("hint").textContent = "Click the map to add a rider: first the pickup, then the drop-off.";
  redraw();
}

// -- start ---------------------------------------------------------------------

function reset() {
  version += 1;
  wanted = null;
  history.length = 0;
  draft = null;
  message = "";
  document.querySelector(".say").classList.remove("busy");
  $("problem-note").textContent = "";
  $("hint").textContent = "Click the map to add a rider: first the pickup, then the drop-off.";
  const { problem, plan, tracks, reasons } = structuredClone(example);
  now = { problem, plan, tracks, fleet: problem.vans, off: new Set(), reasons };
  showStatus();
  select(plan.unserved[0] ?? problem.riders[0].id);
}

async function main() {
  const response = await fetch("example.json");
  if (!response.ok) throw new Error("the example is missing: run make demo");
  example = await response.json();
  town = example.town;
  map = makeMap($("map"), town);

  for (const select of [$("add-form").elements.from, $("add-form").elements.to]) {
    select.replaceChildren(...Object.keys(town.places).sort().map((name) => html("option", { textContent: name })));
  }
  $("add-form").elements.from.value = "Station";
  $("add-form").elements.to.value = "Clinic";
  $("add-form").onsubmit = (event) => {
    event.preventDefault();
    const f = event.target.elements;
    if (f.from.value === f.to.value) return fail(new Error("pickup and drop-off are the same place"));
    addRider({
      from: f.from.value, to: f.to.value, earliest: f.earliest.value, latest: f.latest.value, arrive_by: f.arrive_by.value,
      party: Number(f.party.value), wheelchair: f.wheelchair.checked, max_ride_min: Number(f.max_ride_min.value),
    });
    $("sentence").scrollIntoView({ block: "center", behavior: still.matches ? "auto" : "smooth" });
  };
  $("change-form").onsubmit = (event) => {
    event.preventDefault();
    const f = event.target.elements;
    const problem = draftProblem();
    const r = problem.riders.find((x) => x.id === selected);
    Object.assign(r, {
      earliest: f.earliest.value, latest: f.latest.value, arrive_by: f.arrive_by.value, max_ride_min: Number(f.max_ride_min.value),
    });
    change(problem);
    $("sentence").scrollIntoView({ block: "center", behavior: still.matches ? "auto" : "smooth" });
  };
  $("remove").onclick = () => {
    const problem = draftProblem();
    problem.riders = problem.riders.filter((x) => x.id !== selected);
    change(problem, { pick: null });
  };
  $("reset").onclick = reset;
  $("undo").onclick = undo;
  $("play").onclick = () => (playing ? stop() : play());
  $("time").oninput = (event) => {
    stop();
    setTime(Number(event.target.value));
  };
  $("map").addEventListener("click", clickMap);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && draft !== null) cancelDraft();
  });

  let width = 0;
  new ResizeObserver(([entry]) => {
    const next = Math.round(entry.contentRect.width);
    if (next !== width && now) {
      width = next;
      redraw();
    }
  }).observe($("map").parentElement);

  reset();
  if (!still.matches) play();
}

main().catch((error) => {
  $("sentence").textContent = "The demo could not start.";
  $("advice").textContent = error.message;
});
