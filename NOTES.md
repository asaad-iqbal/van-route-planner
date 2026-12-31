# Notes

## Not finished

- A suggestion is always one kind of change. It does not try two together, such as
  "pickup 3 minutes later and a ride 2 minutes longer".
- On larger problems a suggestion can be bigger than needed, and the search can
  miss a way to fit a rider. See "Where it fails" in the README.
- Explaining one rider takes many seconds at 50 riders, because the planner is run
  again for each candidate change.
- "Smallest" is proved only for problems with up to 12 riders that have to be
  served, and only when the check stays within its step limit.
- The town has one layout style. The JSON format takes a seed, not your own streets.
- Driving times never change with the time of day.
- The browser demo adds riders with fixed default times when you click the map.

## Not verified

- Run on macOS (Apple M1 Pro) only. Linux is what the CI workflow uses, but the
  workflows have not been run yet. Windows was not tried.
- The demo was checked in headless Google Chrome at 1440 px and 390 px (touch
  emulated). It was not tried on a real phone, in Firefox or in Safari.
- Screen reader use was not tested.
- The planner in the demo runs on Python 3.14 (Pyodide 314.0.8). The tests run on
  3.12 and 3.13.

## Choices made

- A van starts at its start place and must be back there before its shift ends.
- "Arrive by" means the van has reached the drop-off by then; getting out takes a
  little longer.
- A wheelchair user takes a wheelchair place and no seat.
- The goal is, in order: serve as many riders as possible, then drive as little as
  possible. Waiting time and ride time are limits, not goals.
- A suggestion never takes a booked rider's place. Times of booked riders may move
  inside what they asked for.
- No runtime dependencies: the same code has to run in the browser.
- The fonts in `demo/fonts/` are Bricolage Grotesque and Atkinson Hyperlegible
  Next, under the SIL Open Font License, with the licence texts beside them.
