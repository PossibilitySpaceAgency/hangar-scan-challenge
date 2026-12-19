---
id: sim.platforms
part: sim
stage: acquisition
status: experimental
track: core
owner: claude
inputs: [tracker fixes, survey bias, scan plan, hangar map, object mesh]
outputs: [tracker fixes, scan observations, collision log, true poses]
depends_on: [sim.mobile, sim.experiments, catalog]
spec: ../../../../docs/design.md#framed-modules
serves: [SCAN.PLT, SCAN.PLT.arch.ground, SCAN.PLT.kin, SCAN.PLT.bat, SCAN.PLT.model, SCAN.MOT, SCAN.MOT.view, SCAN.MOT.coll, SCAN.MOT.log]
tests: [tests/test_datum.py, tests/test_ground_stage.py, tests/test_ground_drone_stage.py]
---
# Platform simulation

Up: [hangar](../../) · Spec: [design § Framed modules](../../../../docs/design.md#framed-modules)

**Purpose.** Simulate a common total-station survey error for drone observations.
`datum_fixes(fixes, ts_offset_mm)` shifts each visible total-station position
in map metres by one mission-wide offset specified in millimetres. Cameras,
wall targets and actual sensor poses are unaffected. Only the resulting fixes
go to System. The [fusion fault](../../../../agents/research/fusion/README.md)
uses (5, −4, 3) mm.

**Test.** Run `python -m pytest tests/test_datum.py` for units, unchanged
independent fixes, missing trackers and invalid data.

**Ground acquisition.** The Spot adapter executes the [ground model](../ground/README.md) with the scanner the plan names: the Trimble X9 Premium (catalogue noise; every stop charged a full dome) or the RIEGL VZ-600i (`VZ600I_NOISE`; each window timed by the plan's per-window scanner model, `station_s`, plus walking and the walk home). It simulates only retained angular windows and logs a per-stop timeline for the viewer. The 1 h battery and 0.85 h charge intervals are estimates. No drive to a dock, docking failure or contact dynamics are simulated. Test with tests/test_ground_stage.py.

**Drone acquisition (`drone.py`, stage `ground-drone`).** Builds one `DroneSim` per drone (`drone.count`, pads 3 m apart starting one slot west of home, so Spot keeps the home itself; each with its own seed) from `load_config(drone.config)` and flies each drone's legs (`fleet` in the plan meta) one at a time, so it can log a timed track (take-off, transit, survey, scan, return home, landing) for `motion.json`. Observations go to `obs/drone-<round>/`: `meta.json` rows carry only `index drone kind sensor t_s fixes points scan` (`drone` is the airframe number), and `cap-*.npz` only `points_local R_est c_est` (noisy, sensor side; `tests/test_ground_drone_stage.py` pins the key sets). A leg's `wait_s` (and the plan's `exit_waits`) is flown as a hover in place that uses battery; a leg's `not_before_s` (fleet timetable) makes an early drone hover until then. After an avoidance stop the track ends where the drone really stopped, not at the planned corner. After each round, `separation()` checks every pair of timed tracks every 0.25 s and logs one contact per approach, on the lower-numbered drone, when centres come within two airframe radii; `min_separation_m` per round goes to the truth log. True capture poses, per-drone tracks, contacts and avoidance holds stay in `private()`. **Avoidance is idealised:** the D30 sensor is modelled as a distance query against the true scene within `avoid_range_m`, so it sees any obstacle of any diameter in 3D; a real 2D scanning lidar of the SF45/B class has a minimum detectable diameter and a scan plane. Every avoidance stop is logged (`avoided`) and shown in `motion.json`.
