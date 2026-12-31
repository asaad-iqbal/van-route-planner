# Van route planner

[![tests](https://github.com/asaad-iqbal/van-route-planner/actions/workflows/ci.yml/badge.svg)](https://github.com/asaad-iqbal/van-route-planner/actions/workflows/ci.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-informational)](LICENSE)

Plans shared vans for riders with pickup, drop-off, seats and time windows, and when
a rider cannot be served, says why and what small change would help.

> Independent demonstration, not part of any employer or client project. Written
> new, with made-up data. Built with an AI coding assistant.

![The demo: a rider does not fit, one click tries the suggested change](docs/media/demo.webp)

**[Try it in your browser](https://asaad-iqbal.github.io/van-route-planner/)**

On 300 tiny cases, where the best plan can be found by trying everything, the
planner served as many riders as possible in all 300 and found a best plan in 294.
Taking riders in the order they ask, each in the cheapest place, did that in 273 and
74 ([how this was measured](eval/results/results.md)).

## Run it

Needs [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/asaad-iqbal/van-route-planner && cd van-route-planner
```

```bash
uv run vanplanner plan examples/morning.json
```

```bash
make demo   # the browser demo on http://127.0.0.1:8000
```

## Example

The end of the output for [examples/morning.json](examples/morning.json): 12 riders,
3 vans.

```text
Served 10 of 12 riders, 116 minutes of driving.
Search: 400 steps, seed 1, stopped by no improvement.

Lena does not fit: every van fills up between 7:45 and 8:02.
  Lena would fit with a pickup up to 3 minutes later.
  There is room for Lena or for Finn or for Cleo or for Kofi, not both.
  Certain: every possible plan was checked. None serves Lena and everyone already booked.

Mina does not fit: the wheelchair place in Blue, the only one, is taken from 8:25 to 8:39.
  Mina would fit with a pickup up to 8 minutes later.
  There is room for Mina or for Omar, not both.
  Certain: every possible plan was checked. None serves Mina and everyone already booked.
```

A problem file names places in a made-up town and gives each rider a pickup window,
a latest arrival, a group size, a wheelchair flag and the longest ride they accept.
`vanplanner plan ... --out plan.json` writes the plan, and
`vanplanner check examples/morning.json plan.json` checks it against every rule.

## How it works

Start reading at [`src/vanplanner/reasons.py`](src/vanplanner/reasons.py): `explain`
is the whole idea in one function.

| Step | File | What it does |
|---|---|---|
| Town | [`town.py`](src/vanplanner/town.py) | Streets from a seed, with a river, three bridges, faster main roads and one-way blocks. Driving times are shortest paths on the streets. |
| Timing | [`schedule.py`](src/vanplanner/schedule.py) | Says whether one van can do its stops in a given order, and when. Exact. |
| Plan | [`solver.py`](src/vanplanner/solver.py) | Large neighbourhood search: take riders out, put them back with regret insertion, keep what pays off. |
| Proof | [`exact.py`](src/vanplanner/exact.py) | For small problems, looks at every possibility. |
| Why | [`blockers.py`](src/vanplanner/blockers.py), [`wording.py`](src/vanplanner/wording.py) | For each van, lifts one rule at a time to find the one that binds, then puts it in one sentence. |
| What helps | [`suggest.py`](src/vanplanner/suggest.py) | Finds the smallest later pickup, earlier start, longer ride, longer shift or smaller group that lets the rider in. |
| Check | [`checker.py`](src/vanplanner/checker.py) | Validates a finished plan against every rule, with its own driving times. |

A suggestion is only shown after the planner, run on the changed problem, returns a
plan with the rider and everyone already booked in it, and the checker accepts that
plan.

The browser demo runs the same Python package with
[Pyodide](https://pyodide.org/); nothing is sent to a server.

## Decisions

**Say how sure the answer is.** "Does not fit" from a search only means the search
found nothing. So each answer is one of three: proved because no van could make the
trip even when empty; every possible plan checked; or not found, and then it says it
is not a proof. Cost: the check of every plan only works up to 12 riders, so large
problems mostly get the third answer.

**Large neighbourhood search written here, not a solver library.** A library such as
OR-Tools would likely plan better and faster on large problems. Written here, the
same code can test one rule lifted at a time, and it runs in the browser with no
dependencies. Cost: no comparison against a strong external solver, and plain Python
is slow at 50 riders.

**Timing as "earliest possible times, then push".** Every rule is "at least this long
after" or "no later than", so there is an earliest time for every stop, and the order
works exactly when those times break no limit. This is shorter than the usual
eight-step procedure and is tested against trying every whole-number time.

**A checker that does not use the planner's timing or search code.** It costs a
second copy of the rules and of the shortest-path code. In return a bug in the
planner's timing cannot hide itself in the tests. Both still read the same data
classes, so a wrong boarding time there would fool both.

**A new rider never pushes out a booked one.** The goal serves as many riders as
possible, so a swap is never an improvement. When two riders compete for one place,
the answer says so ("room for Mina or for Omar, not both") and leaves the choice to
a person.

## Results

Measured with `make eval` on an Apple M1 Pro, Python 3.12, one core. Full tables:
[eval/results/results.md](eval/results/results.md).

| Measure | This planner | First come, best place |
|---|---|---|
| 300 tiny cases: served as many riders as possible | 300 | 273 |
| 300 tiny cases: found a best plan | 294 | 74 |
| 50 riders, 7 vans: riders served | 100 % | 95.2 % |
| 50 riders, 7 vans: driving minutes per served rider | 9.2 | 11.4 |

| Time, median | 12 riders | 25 riders | 50 riders |
|---|---|---|---|
| Plan the vans | 0.08 s | 0.73 s | 6.6 s |
| Explain one left-out rider | 0.25 s | 1.5 s | 7.2 s |

When the check of every plan is switched off, as it is on large problems, 55 left-out
riders on small cases could be compared with the truth: all 109 suggested plans
passed the checker, 100 of the 109 suggestions were the smallest possible of their
kind, and once the search missed that the rider fitted with no change at all. These
times are for Python on the machine; no script here times the browser demo.

## Where it fails

The inputs are saved in [eval/results/failures](eval/results/failures). Without
`--search-only`, these small cases are checked against every plan and answered
correctly; large problems have no such safety net.

**It misses that a rider fits.**

```bash
uv run vanplanner plan eval/results/failures/missed_a_way_to_fit.json --search-only
```

```text
Rider 4 does not fit: taking Rider 4 would make Rider 5 late in Van 1.
  Rider 4 would fit with a pickup up to 4 minutes later.
  Not certain: the search found no way. It does not try every plan, so this is not a proof.
```

The truth: a plan with all seven riders exists with no change at all.

**It asks for more than is needed.**

```bash
uv run vanplanner plan eval/results/failures/suggestion_not_smallest.json --search-only
```

```text
Rider 4 does not fit: taking Rider 4 would make Rider 1 and Rider 7 late in Van 1.
  Rider 4 would fit with a pickup up to 37 minutes later.
```

The truth: 27 minutes later is enough.

**It drives more than it has to.** Six riders, two vans:

```bash
uv run vanplanner plan eval/results/failures/more_driving_than_needed.json --no-why
```

```text
Served 6 of 6 riders, 91 minutes of driving.
```

Adding `--exact` tries every plan and finds one with 84 minutes.

## Limits

- Driving times never change with the time of day, and boarding time is fixed.
- One suggestion is one kind of change; two small changes together are not tried.
- "Smallest" is proved only when every plan can be checked (up to 12 riders).
  Otherwise the demo and the command line say a smaller change may exist.
- With the same seed the plan is the same, unless the time limit stops the search
  first; the output says what stopped it.
- The town is made up and has one layout style.

More in [NOTES.md](NOTES.md).

## Dependencies and licences

The package has no runtime dependencies.

| Used for | Package | Licence |
|---|---|---|
| Tests, lint, types | pytest, ruff, mypy | MIT |
| Python in the browser demo | Pyodide 314.0.8, loaded from jsDelivr | MPL-2.0 |
| Fonts in the demo | Bricolage Grotesque, Atkinson Hyperlegible Next | SIL OFL 1.1 |

## Published methods

- S. Ropke, D. Pisinger. An adaptive large neighborhood search heuristic for the
  pickup and delivery problem with time windows. *Transportation Science* 40(4), 2006.
- J.-F. Cordeau, G. Laporte. A tabu search heuristic for the static multi-vehicle
  dial-a-ride problem. *Transportation Research Part B* 37(6), 2003.
- P. Shaw. Using constraint programming and local search methods to solve vehicle
  routing problems. *CP 1998*.

## Licence

[MIT](LICENSE).
