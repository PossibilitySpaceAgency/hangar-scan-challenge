---
id: design.fleet
part: design
stage: acquisition
status: planned
track: optional
owner: claude
inputs: [envelope, scan_targets, catalog platforms, catalog sensors, platform profiles]
outputs: [fleet_curve, fleet_pick]
depends_on: []
spec: ../../../../docs/design.md#framed-modules
serves: [SCAN.PLT.fleet]
tests: []
---
# Fleet sizing and cost-performance curves (framed, spec only)

Up: [design](../README.md) · Spec: [design § Framed modules](../../../../docs/design.md#framed-modules) · Evidence: [fleet sketch sims](../../../../agents/research/fleet/README.md)

**Purpose.** Given one object, sweep fleet configurations (N ground robots × M drones, which platform and sensor on each) and return the cost-performance curve and the configuration to buy. This is the inverse of the challenge: the challenge fixes the requirements and asks for a system; this module fixes the object and the requirements a customer states (coverage at 3 mm, a time budget, a price ceiling) and returns the cheapest fleet that meets them, or the frontier when none does. The project lead, project chat 12/17 18:06 PT: "we'd want a module for eventual cost-performance curves to select different setups for a given object (opposite of challenge reqs)".

**Why it exists.** The sketch sims show the answer changes per object. On a compact feature-rich machine a single ground robot does most of the work and a second robot buys time, not coverage; on the 787 the drone share sets the clock and only more drones shorten it. A business that scans many kinds of object (D27) needs the selection to be a tool, not a one-off study.

**Contract (proposed).**
- In: the object's `Envelope` and `scan_targets.json` (truth-free; System side), the catalog (`config/{platforms,sensors}.toml`, prices with confidence), platform profiles (speed, battery, charge or swap time, payload, collision body), a requirement set `{coverage_3mm_min, coverage_100mm_min, time_max_s, budget_usd_max}` and a search space `{ground: [0..Nmax] × platform ids, air: [0..Mmax] × platform ids, sensors per platform}`.
- Out: `fleet_curve.json` (`hsc.fleet_curve/1`): one row per evaluated configuration with cost (point, low, high), sensor count against the 20-sensor limit, makespan, coverage at 3 mm and 100 mm (planner estimate and, when run, Judge), coverage at fixed clock times, collisions and minimum robot separation, and a `label` per value: measured (Sim + Judge), planner estimate, or model. Plus `fleet_pick.json`: the chosen row, the requirement it binds on, and the next-best alternative.

**Behaviour (proposed).**
1. Plan once per platform type from the envelope: ground stations and drone stances, each with its expected surface gain and dwell.
2. Split the work per fleet size: ground stations by angular sector, drone targets by bands along the object's principal axis, balanced by dwell; route each robot from its own dock; schedule battery swaps or charges from catalog figures.
3. Score each configuration cheaply with the planner's own coverage estimate; Sim + Judge only the Pareto front (cost, time, coverage at 3 mm).
4. Pick the cheapest configuration meeting every requirement; if none does, return the frontier and the binding requirement.
5. "Minimise the drone": optionally give ground robots every target they can reach first and send drones only to the ground plan's residual.

**UI (roadmap).** Scan › Platforms shows the final tested configuration as the default and an "Add platform" / "Add sensor" control that appends a ground robot, a drone or a sensor to the fleet from the catalog, reruns the curve and marks the result untested until a Sim + Judge run lands. The project lead, 12/17 18:06 PT: "In the sensor/platform controls, I want a final config after testing, but an 'add sensor/platform' button that adds them. That'd be a roadmap item".

**Acceptance check (proposed).** On three held-out objects, the pick meets its stated requirements when run end to end (Sim + System + Judge), and no configuration the sweep rejected as dominated beats it on all of cost, time and 3 mm coverage.

**Limits.** Planner estimates overstate coverage on hidden and grazing surfaces; only Judge rows are evidence. Robot-robot interference is a separation check, not a traffic planner. Prices with no public quote carry wide ranges, so a pick can flip inside the price band; the curve reports the band.
