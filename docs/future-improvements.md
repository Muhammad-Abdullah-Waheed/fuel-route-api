# Future improvements

Things that work today but are not perfect, to revisit after the basic
requirements are done.

## 1. The greedy fuel plan can still get stuck (rare)

**Where:** `fuel/services/fuel_plan.py`, `can_go_on` and `choose_next_stop`.

**What we do now:** before stopping at a station, `can_go_on` checks that at
least one place after it is within 500 miles. This removes one-step dead ends:
a cheap station 10 miles off the road whose detour pushes the next place
past 500 miles.

**What can still fail:** the check looks only **one stop ahead**. A station
can pass it because it reaches another station, and that one may also be a
dead end, two or more steps later. Then the plan raises `NoFuelPlanError`
even though a different choice earlier would have worked.

**How likely:** very unlikely on real US routes. It needs a station gap of
about 480 miles or more, combined with large offsets. The real routes we
tested had stations every few miles. Remote routes, or gaps left by the 310
stations we could not geocode, make it a bit more likely.

**Better fix (when making it efficient):**
- Work backwards from the finish once: mark every node from which the finish
  can be reached ("alive" nodes), checking from the last node to the first.
  Then let the greedy only choose alive nodes. That removes dead ends at any
  depth, in about the same time as one pass over the nodes.
- Or replace the greedy with dynamic programming over (station, fuel level).
  That gives the truly cheapest plan even with detours, which the greedy
  does not promise either.

## 2. The greedy is not guaranteed cheapest when there are detours

On-road only, a brute-force check agreed with the greedy every time. With
offsets, it was sometimes more expensive, on small made-up trips. The dynamic
programming idea above fixes both problems.
