---
id: sim.mobile
part: sim
stage: acquisition
status: experimental
track: core
owner: codex
inputs: [scan plan, hangar map, object mesh, fiducial truth]
outputs: [scan observations, target measurements, collision log, true poses]
depends_on: []
spec: ../../system/ground/README.md
serves: [SCAN.PLT.arch.ground]
tests: [tests/test_mobile.py]
---
# Sim: ground mobile scanners (Phase A experiment)

Up: [sim](../) · Spec and results: [system.mobile](../../system/ground/README.md)

**Purpose.** Execute a `ScanPlan` from [system.mobile](../../system/ground/README.md) against the true scene and return only what real instruments would report.

**Contract.** In: the plan (stations, commanded az/el windows, angular step, floor paths), a `World` (map plus placed object for ray casting, object and map scenes for collision checks, true fiducial centres) and `Models` (scanner noise, pose error, seed). Out, to System: `obs/station-k/{scan.json, range.f32, targets.npz}`. Out, to the Judge only: true poses, the collision log, the models used.

**G1.** The pipeline adapter uses the X9 Premium catalogue with a 1.5× derate, a 368 s full dome per stop and `hsc.ground_scan/1` for the retained windows. The comparison runner still uses the Leica proxy below.

**Behaviour.**
- **Pose.** The platform stops at the planned station with 5 cm σ in xy, 1 cm in z and 1° in yaw; a raised mast adds a uniform ±1° twist (Will-Burt/GEROH quote ±0.5–1°). The scanner's compensator leaves 3″ of tilt.
- **Targets.** Wall fiducials that are in line of sight, within 60 m and facing the scanner within 72° return fitted centres with 2 mm σ per axis at 50 m (ScanStation P50 target acquisition spec, assumed for the RTC360), with a 0.5 mm floor, ×1.25 derate.
- **Scan.** Rays on the commanded az/el grid from the true pose; Leica RTC360 range noise (0.4/0.5/0.7 mm at 10/20/40 m), a per-setup range offset of 1 mm σ, 18″ angular noise, all ×1.25. No return below 0.5 m or beyond 130 m. The VZ-600i model (`VZ600I_NOISE`) follows its datasheet: precision 1.5 mm to 25 m and 2.0 mm at 100 m, a 3 mm per-setup range offset, 10″. The per-setup range offset also shifts each scanned wall target along its ray, because the same rangefinder measures it (AC-4); the private log records it as `range_bias_m`.
- **Collisions (Rule 17).** The base axis along every floor path and the raised mast at each station are tested against the object and the map (the floor excepted), and so is the walk home (`return_path`, body only, logged as station `"return"`). Hits are logged with part, position and penetration; nothing is silently passed.

**Limits.** No mixed pixels, edge effects, reflectance dropout or motion during a scan. The cable robot's cables are not collision-checked. Target IDs are assumed decoded without error.

**Contact limits.** The swept body is tested against all elevated map triangles, including low obstructions. Only the supporting floor at z = 0 and below is excluded. Axis samples approximate the body, so observed clearance cannot certify a trajectory. For G1, target centre noise still assumes the P50 proxy (2 mm at 50 m with a 0.5 mm floor). This needs X9 measurements.
