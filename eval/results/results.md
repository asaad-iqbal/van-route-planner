# Measured results

Machine: Apple M1 Pro, Darwin arm64, Python 3.12.13.
Command: `make eval` (runs `scripts/evaluate.py`). One core, default settings, seed 1.
Cases are random requests in the made-up town (`src/vanplanner/cases.py`).

## 1. Against the best possible plan

300 tiny cases (6 riders and 2 vans, 7 and 2, 8 and 3). The best plan
comes from trying every stop order.

| Method | Serves as many as possible | Is a best plan | Extra driving, mean | worst |
|---|---|---|---|---|
| this planner | 300 of 300 | 294 | 0.06 % | 8.3 % |
| first come, best place | 273 of 300 | 74 | 6.84 % | 41.1 % |
| first come, added at the end | 27 of 300 | 0 | 17.68 % | 46.4 % |

Extra driving is counted only over cases where the method serves as many riders.

## 2. Larger cases

10 cases of each size. No best answer is known at these sizes.

| Riders, vans | Method | Riders served | Driving minutes per served rider |
|---|---|---|---|
| 12, 3 | this planner | 100.0 % | 12.1 |
| 12, 3 | first come, best place | 95.8 % | 13.2 |
| 12, 3 | first come, added at the end | 63.3 % | 16.3 |
| 25, 4 | this planner | 99.6 % | 10.6 |
| 25, 4 | first come, best place | 94.0 % | 12.4 |
| 25, 4 | first come, added at the end | 52.4 % | 15.2 |
| 50, 7 | this planner | 100.0 % | 9.2 |
| 50, 7 | first come, best place | 95.2 % | 11.4 |
| 50, 7 | first come, added at the end | 53.8 % | 14.9 |

| Riders, vans | Planning time, median | worst |
|---|---|---|
| 12, 3 | 0.08 s | 0.12 s |
| 25, 4 | 0.73 s | 0.98 s |
| 50, 7 | 6.6 s | 7.64 s |

## 3. The reasons, when not every plan can be tried

On larger problems the planner cannot try every plan. To see how much that costs,
the checking of every plan is switched off on small cases (7 riders and 1 van,
9 and 2) and each answer is then compared with the truth.

| Measure | Result |
|---|---|
| Riders left out that were explained | 55 |
| Times the search missed a way to fit the rider | 1 |
| Suggestions made | 109 |
| Suggested plans accepted by the independent checker | 109 of 109 |
| Suggestions that were the smallest possible of their kind | 100 of 109 |
| Same, for the first suggestion shown | 49 of 54 |

## 4. Time to explain one rider

| Riders, vans | Median | Worst | Riders timed |
|---|---|---|---|
| 12, 3 | 0.25 s | 0.35 s | 5 |
| 25, 3 | 1.47 s | 2.31 s | 5 |
| 50, 5 | 7.17 s | 10.9 s | 5 |
