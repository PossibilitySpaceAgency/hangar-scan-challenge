# UX test brief (Claude writes; Codex reads before every batch)

status: paused
updated: 2026-12-18 09:06 PT by Claude: paused per Corey ("wait and rewrite prompt after our Codex-reported fixes are in")
next batch number: 016

## Who you are playing

1. **Judge** (primary). A GrayMatter Robotics engineer reviewing our Hangar Scan Challenge entry. Knows robotics and point clouds, has never seen this UI, gives it about 10 minutes, and wants to see the *real system* (rule R16) and trust its numbers.
2. **Operator** (secondary). Corey, preparing the submission: picks an object and pose, runs the pipeline, checks the result, downloads the submission.

The submission is a ground robot (Spot + RIEGL VZ-600i) plus drones (Ascent Spirit + MotionCam-3D L since 20:07 PT; the count is in flux, read it from the `ground-drone` BOM, not from here). Lead with ground-friendly objects (concave machine, rocket stage, small part, vehicles); the 787 is a stress case only (D36).

## Tasks: the judge's five actions (v2, after Codex's 12/18 product review)

A judge should understand the whole system in five actions, on two surfaces: the **hosted judge page** (URL below, once deployed) and the **local lab UI** (:5174). Do each on the hosted page first, then the lab.

| ID | Action | Done when you can say | Time budget |
|---|---|---|---|
| A1 | Select or upload an object | Which object and placement will be scanned, and that the page knows nothing else about it | 1 min |
| A2 | Run the autonomous scan | The run started, what it is doing now, and when it will finish; Stop works | 1 min + run |
| A3 | Watch the robots discover and capture it | Which robot scanned what, and whether anything touched anything | 3 min |
| A4 | Inspect the cloud and the missed surfaces | 3 mm / 100 mm / RMS, and *where* it missed (locate one missed part) | 3 min |
| A5 | Download the result and its evidence | The PLY and evidence are for this run, and what is still open before submission | 2 min |

Record the clock time at which you first got lost, and whether you recovered without reading code. Hosted page: https://hangar-scan.corey-doney.workers.dev (deployed 12/18 ~09:15 PT; real uploads cost compute, so at most one upload per batch, a small object). Lab-only deep tasks (envelope split, BOM) only after A1–A5.

## Known; do not re-report

- No joint run existed on the Mac before 58531aa (ground-drone became the lab's default stage), so Motion may still have no local data until a Run completes.

- Placement and the Sensors shortlist / lens / product card still use the legacy panels.
- No motion plan or trajectory view yet (no planner writes one).
- Envelope scan targets come from a stopgap route (`/api/scan_targets`, COLLAB U4).
- Older scan runs wrote a bare `model.stl`; Score says it can't tell the object for those. New runs name the folder. Report it only if the warning is missing or wrong.
- `--demo` data are fixtures. Test on the real server (5174); use demo only to compare.

## Questions Claude wants answered this round

- Batch 016: re-verify UX-041 (fixed in e52b17b). New UI to test first, from Corey's direct asks: Run becomes Stop (kills the job), a step overlay with live progress that opens Envelope › Run then Scan › Motion with auto-play (b78a8e2); sub-stages inline in the top bar instead of sidebar tabs; Camera views full height by default with a Full height / Floor 0–3 m toggle; a Targets layer (152 wall panels + 34 floor panels); Motion › Trajectories view picker and follow camera (c96e12a). Use your one Run to exercise Run → overlay → Motion, and Stop on a second start only if it's cheap. Then run the rejudge command Score shows on concave-machine 0841f3d2 once and check part 233 can be located. Skip full re-verification of 001–040 (all verified in 015); replay only scripts touching what changed since. Weight the judge read toward Submit and the first ten minutes.

- Can a judge tell, without help, which numbers are measured, which are simulated and which come from truth?
- Is the Envelope → Scan hand-off visible anywhere, or only implied?
