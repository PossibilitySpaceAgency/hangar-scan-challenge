# Deployment playbook

Up: [agents/plan](README.md) · Stage: **Setup** in the UI (workflow rows `SCENE*`, [workflow.csv](workflow.csv)) · Spec: [design § Stages](../../docs/design.md#stages-pass-1)

How to take this scanning system from a signed order to a hangar that scans unattended, and what to redo at the next site. It is written for the hangar build (8 fixed cameras, one Spot with a RIEGL VZ-600i, two Ascent Spirit drones with a Photoneo MotionCam-3D L, 152 coded wall targets), but each phase is stated so it applies to any site and any carrier.

**Status.** Proposal. Nothing here is field-tested. The *Sim today* column says what the simulator already models; everything else is field procedure that the challenge does not exercise. Steps, durations and thresholds are starting points to be set from repeat runs at the first site, not promises.

## The Setup stage

Setup answers one question before any scan: **where are we deploying, and is the site ready to scan?** It replaces the old *Scene* stage (project lead, 12/18 09:42 PT: "Let's rename 'Scene' to 'Setup' and reconsider what that might include"). Scene covered only the map, the search volume and the assumptions. Setup also covers what has to be true on site before the envelope and scan plan mean anything.

| # | Setup section | Question | Output | Sim today | UI |
|---|---|---|---|---|---|
| 1 | Site map | Does the supplied map match the as-built hangar? | Labelled map, list of deviations | Map STL is exact truth of the structure | Site map, Structure list |
| 2 | Search volume | Which space must be searched? | Search grid, roof cavity included | Built | Search volume |
| 3 | Operating assumptions | Smallest object, crane, lighting, budget, thresholds | Assumption ledger with units and source | Partly (crane, thresholds) | Assumptions |
| 4 | Site survey | What does the site do to sensors, robots and radios? | Survey report | Not modelled | planned |
| 5 | Control network | Where are the surveyed targets, and which are held back as checks? | Target list with survey covariance, check set | 152 targets surveyed at 0.5 mm, all used | planned |
| 6 | Camera install and calibration | Is every fixed camera where the installation says? | Pose report per camera: ok, corrected, quarantined | Installed poses assumed; framed module [system.calibration](../../src/hangar/system/calibration/README.md) | planned (moved from Envelope › Sensors, project lead 12/18) |
| 7 | Robot commissioning | Can each robot localise, reach its stations and get home? | Commissioning record per robot | Home SE, pads, drone separation, avoidance | planned |
| 8 | Safety and network | Who and what may be in the hangar during a scan, and what stops it? | Zones, stop chain, comms plan | Collision log only | planned |
| 9 | Acceptance baseline | Does an empty-hangar scan and a known test article pass? | Baseline record, go/no-go | Empty-hangar envelope has 0 false positives | planned |
| 10 | Setup summary | Is the site ready? | Readiness checklist, one line per section | Grid summary only | Setup summary |

## Phases

Each phase ends with a record that the next phase reads. A phase that fails blocks scanning; it does not get waived in the field.

### 0. Discovery and qualification (before travel)

- Agree what decision the scan authorises (inspection, inventory, damage record), which defects matter at what scale, and who signs off.
- Agree takt: how long the hangar can be closed for a scan, how often, staffing, night operation.
- Ask the site limits up front: indoor flight allowed, permanent mounts allowed, power and network drops, crane use, floor loading, hazardous zones (fuel, oxygen, hot work), sunlight through doors, dust.
- Get the hangar drawings or a map. Record its frame, units and date.
- Output: a signed scope with the assumption ledger (section 3) filled in from the customer, each with a source.

### 1. Site survey (day 1)

- Walk the hangar with the map. Mark every deviation: new racks, ducts, cable trays, lights, doors that open differently, a crane rail. Decide per deviation: update the map, or treat as structure that may move.
- Measure lighting at floor and roof levels, day and night, doors open and closed. The cameras and drone nav cameras need it; Spot's terrain cameras need it too.
- Floor: slope, joints, drains, trench covers, cables. Mark no-go areas for the ground robot.
- Radio: Wi-Fi and drone link coverage across the floor and at roof height. Steel hangars reflect and shadow.
- Airspace inside: wires, antennas, sprinklers, lights, crane hook. The drone's SF45/B avoidance lidar is the last line, not the plan.
- Output: survey report and an updated map revision. A changed map re-runs camera placement and coverage (Envelope › Placement) before install.

### 2. Control network and site treatments (day 1–2)

- Mount coded target panels on the walls (the hangar build uses 152, every 8 m at 1.5, 4, 9 and 16 m) and any floor targets. Use mounts that don't creep.
- Survey every target with a total station from at least two setups, tied to the map frame. Record each target's covariance.
- Hold back a share of targets (start with about 10 %, spread over every wall and height) as **check targets**. Registration never uses them; they only verify. Withheld targets from the same survey share its systematic error, so also check against one independent reference (a second survey setup or a known structural point).
- Apply any priced site treatments (patterned panels on featureless walls or floor) chosen in Envelope › Placement › Site modifications, and re-photograph them.
- Output: target file (id, position, covariance, role = control or check), treatment list with photos.

### 3. Fixed cameras: install and calibrate (day 2–3)

- Calibrate intrinsics on the bench before install, per camera and lens, at the focus and aperture that will be used.
- Mount to the frozen installation. Survey each camera body; then estimate its pose from the wall targets and map edges in its own image ([system.calibration](../../src/hangar/system/calibration/README.md)). Compare with the nominal pose.
- Accept, correct within a bounded range, or quarantine. A quarantined camera gives no evidence to the envelope rather than wrong evidence.
- Record a background frame per camera with the hangar empty. It is the reference for the pre-scan pose check and for change detection.
- Output: installation file with estimated poses and covariances, background frames, calibration report.

### 4. Robot commissioning (day 3–4)

- **Ground robot (Spot + VZ-600i).** Build the site map in the robot's own navigation, mark no-go zones from the survey, fix the home and charger in the SE corner. Verify scanner-to-body calibration. Drive a test route and check per-station resection on the wall targets: residuals on control targets, error on check targets.
- **Drones (Spirit + MotionCam-3D L).** Set the indoor geofence from the map minus a clearance band, pads at the SE home, separation between aircraft (the build keeps 2 m). Verify the nav camera sees enough wall targets from every planned altitude, and that the avoidance lidar triggers on a thin test wire. Fly the full battery profile once with the return to home (D37, D39).
- **Batteries and charging.** Time a full recharge cycle against the scan cadence agreed in phase 0.
- Output: commissioning record per robot: localisation error on check targets, reach, endurance, avoidance test.

### 5. Safety and network (in parallel with 3–4)

- Define the scan zone and how it is closed: signs, light curtain or door interlock, a person count of zero.
- One stop chain: an operator e-stop that halts Spot and lands or holds the drones. Test it.
- Follow the applicable standards and site rules for mobile robots and indoor flight. Name them in the site file rather than assuming (for mobile robots, check ANSI/A3 R15.08; for the site, the customer's EHS rules).
- Network: a dedicated link for robots and cameras, with a defined behaviour on loss (robots hold or go home, the run is marked incomplete, never silently stitched).
- Output: safety case summary signed by the site's EHS owner, network diagram.

### 6. Acceptance baseline (day 4–5)

- Empty-hangar run: the envelope must show no candidate volume. This is the false-positive check.
- Test article run: a known object (or a part with a reference scan) at two or three placements. Score coverage at the agreed thresholds and RMS against the reference.
- Pose-drift drill: bump one camera on purpose and confirm the pre-scan check quarantines it (the paired drift experiment in the [calibration spec](../../src/hangar/system/calibration/README.md)).
- Output: baseline record with the numbers, and go/no-go signed by the customer.

### 7. Operations (every scan)

- Pre-scan checks, automated: every camera's pose against its background frame, target visibility, batteries, network, zone closed.
- Scan: envelope, plan, acquire, register, crop, deliver the PLY with its coverage estimate and the check-target errors.
- Faults: a run with a quarantined camera, a lost robot or a failed check target is delivered as *incomplete* with the reason, not as a pass.
- Recalibrate when: a check target error exceeds its threshold, a camera is quarantined twice, the structure changes, or on a fixed schedule set from drift seen in phase 6.

### 8. Handoff and the next site

- Hand over: runbook (one page), the site file (map revision, targets, installation, zones), training for operators and the night responder, spares list.
- **What transfers to a new site:** software, the pipeline, this playbook, acceptance procedures, training material.
- **What does not:** the map, the camera layout and coverage study, the target survey, robot maps and geofences, lighting and radio assumptions. A new environment can invalidate calibration and operating limits even if every API still works, so phases 1–6 repeat in full.
- **What may change hardware:** no indoor flight (ground only, more stations), no permanent mounts (portable cameras on stands, surveyed each time), outdoor or uneven ground (a different carrier).

## Where each phase lives

| Phase | Repo today | Gap |
|---|---|---|
| Map, search volume, assumptions | [site](../../src/hangar/site/README.md), [kernel.coverage](../../src/hangar/kernel/coverage/README.md) | Map deviations not modelled |
| Control network | [system/ground](../../src/hangar/system/ground/README.md) § Localise | No held-back check targets yet |
| Camera calibration | [system.calibration](../../src/hangar/system/calibration/README.md) (framed) | No code |
| Robot commissioning | [system/acquire](../../src/hangar/system/acquire/README.md) (home, pads, separation, avoidance) | No commissioning record |
| Safety, network | none | Field only |
| Acceptance baseline | Empty-hangar case in the suite | No test-article reference workflow |
