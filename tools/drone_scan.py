"""Drone-scan experiment: camera envelope -> lidar survey -> structured-light captures ->
registration without truth poses -> PLY -> Judge at 3 mm and 100 mm.

    uv run --locked python tools/drone_scan.py --case concave-machine --placement a
    uv run --locked python tools/drone_scan.py --case b787 --crop-x -3,3   # a 6 m section
    uv run --locked python tools/drone_scan.py --case b787 --crop-x=-0.75,0.75 \
        --role overhead --sensor mplus --ts high      # ground + drone split, drone's share only

Needs the pass-1 envelope for the case (runs tools/run_case.py if missing). Writes
runs/drone/<case>/<placement>[-x<lo>_<hi>]/: <variant>.ply, private.json (Sim and Judge only)
and score.json. Firewall: the System calls get only the hangar map, the envelope box and Sim's
observations. Truth poses are used by the Judge and by the 'truth' variant, a reference ceiling
that is not a legal run (Rule 8). --crop-x limits both System's search box and the Judge's mesh
to a slab of x, so a section of a large object can be studied; it is an experiment knob, never
a per-object setting of a real run.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import trimesh

from hangar.artifacts import Envelope
from hangar.judge.cloud import score_cloud
from hangar.sim.cameras import Placement, place_object
from hangar.sim.experiments.drone import (
    AIRFRAMES,
    SCANNERS,
    TOTAL_STATIONS,
    TOTAL_STATIONS_HIGH,
    DroneSim,
    Leg,
    Mission,
)
from hangar.sim.experiments.drone.profiles import Drone
from hangar.site import load_map
from hangar.system.experiments.aerial import (
    Airframe,
    Box,
    FreeSpace,
    Keepout,
    PointIndex,
    RegParams,
    anchor_targets,
    budget_cut,
    capture_legs,
    coarse_map,
    fuse,
    in_hall,
    overhead_targets,
    register,
    residual_targets,
    surface_targets,
    survey_legs,
    target_values,
    transit_height,
    value_cut,
    write_ply,
)

ROOT = Path(__file__).resolve().parents[1]

HOME_SE = (36.0, -32.0, 0.0)


def _power(args: argparse.Namespace) -> Drone:
    base = AIRFRAMES[getattr(args, "airframe", "m400")]
    return {
        "battery-dock": replace(base, swap_s=120.0),
        "tether": replace(base, endurance_s=1e9),
        "battery": base,
    }[args.power]


VARIANTS: dict[str, RegParams | None] = {
    "truth": None,
    "onboard": RegParams(fixes=None, icp=False),
    "onboard+icp": RegParams(fixes=None, icp=True),
    "cameras": RegParams(fixes="cameras", icp=False, fix_sigma_m=0.010),
    "cameras+icp": RegParams(fixes="cameras", icp=True, fix_sigma_m=0.010),
    "ts": RegParams(fixes="ts", icp=False),
    "ts+icp": RegParams(fixes="ts", icp=True),
    "navcam+icp": RegParams(fixes="navcam", icp=True),
}


def _args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Drone-scan experiment (see module docstring).")
    ap.add_argument("--case", default="concave-machine")
    ap.add_argument("--placement", default="a")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--target-spacing", type=float, default=0.25)
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--samples", type=int, default=50_000)
    ap.add_argument("--views", type=int, default=1, help="captures per target (distinct looks)")
    ap.add_argument("--voxel", type=float, default=0.0015, help="output thinning voxel, m")
    ap.add_argument("--crop-x", default=None, help="lo,hi: study a slab of x only")
    ap.add_argument("--rescore", action="store_true", help="re-judge saved PLYs only")
    ap.add_argument(
        "--sensor",
        choices=sorted(SCANNERS),
        default="m",
        help="MotionCam-3D model: m (0.65 m), mplus (0.9 m), l (1.25 m)",
    )
    ap.add_argument(
        "--role",
        choices=("all", "overhead"),
        default="all",
        help="overhead: up-facing and >5 m targets only, never below the target",
    )
    ap.add_argument(
        "--ts",
        choices=("low", "high"),
        default="low",
        help="total stations on the 6 m (low) or 12 m (high) catwalk",
    )
    ap.add_argument(
        "--residual",
        type=Path,
        default=None,
        help="ground robot's hsc.coverage-residual file: plan only what it leaves",
    )
    ap.add_argument(
        "--sorties",
        type=int,
        default=1,
        help="battery-sized sorties to plan (default 1: one pack per scan, no dock; 0: no budget)",
    )
    ap.add_argument(
        "--power",
        choices=("battery-dock", "tether", "battery"),
        default="battery",
        help="battery-dock: 40 min packs, 2 min automatic swap (Infinit Dock M400 class); "
        "tether: unlimited (Elistair SAFE-T 2); battery: 40 min packs, no dock (default)",
    )
    ap.add_argument(
        "--airframe",
        choices=("m400", "spirit"),
        default="spirit",
        help="spirit (default, Corey 12/17 20:07 PT): Ascent Spirit coaxial, Blue UAS; "
        "m400: DJI Matrice 400 (superseded)",
    )
    ap.add_argument(
        "--mount-down-deg",
        type=float,
        default=45.0,
        help="scanner fixed to the body this many degrees below horizontal, aimed by turning "
        "the drone (default 45: tops and tall sides); see --gimbal",
    )
    ap.add_argument(
        "--gimbal",
        dest="mount_down_deg",
        action="store_const",
        const=None,
        help="scanner on a gimbal that can look any way (pre-v2 runs)",
    )
    ap.add_argument(
        "--scan-targets",
        type=Path,
        default=None,
        help="hsc.scan_targets/1 file for target values (default: the run's own)",
    )
    ap.add_argument(
        "--no-free-space",
        dest="free_space",
        action="store_false",
        help="let transits and stances enter envelope space nobody saw (pre-v2 behaviour)",
    )
    ap.add_argument("--out", type=Path, default=ROOT / "runs/drone")
    return ap.parse_args()


def _truth(args: argparse.Namespace) -> tuple[np.ndarray, np.ndarray]:
    """Sim and Judge only: the placed object mesh."""
    spec = tomllib.loads((ROOT / "config/cases.toml").read_text())
    case = next(c for c in spec["case"] if c["id"] == args.case)
    pl = next(p for p in case["placements"] if p["name"] == args.placement)
    return place_object(ROOT / case["mesh"], Placement(pl["x"], pl["y"], pl["yaw"]))


def _region(env_dir: Path, crop: tuple[float, float] | None) -> Box:
    """System input: the box around the envelope's candidate regions, nothing else."""
    if not (env_dir / "envelope.json").is_file():
        parts = env_dir.parts
        cmd = [sys.executable, str(ROOT / "tools/run_case.py"), "--case", parts[-2],
               "--placement", parts[-1]]  # fmt: skip
        subprocess.run(cmd, check=True)
    env = Envelope.load(env_dir)
    if not env.regions:
        raise SystemExit("envelope has no candidate region: nothing to scan")
    half = env.grid.pitch_m / 2
    # Small regions are floor "shadow ghosts" until the envelope's explain-away step lands
    # (agents/research/envelope/); a box over all of them spans the whole hangar. Keep regions
    # of at least 5 % of the largest one's volume (truth-free: envelope volumes only).
    big = max(r.volume_m3 for r in env.regions)
    regions = [r for r in env.regions if r.volume_m3 >= 0.05 * big]
    lo = np.min([r.bbox_min_m for r in regions], axis=0) - half
    hi = np.max([r.bbox_max_m for r in regions], axis=0) + half
    if crop:
        lo[0], hi[0] = max(lo[0], crop[0]), min(hi[0], crop[1])
    return Box(np.asarray(lo, float), np.asarray(hi, float))


def _fly(
    sim: DroneSim, box: Box, args: argparse.Namespace
) -> tuple[Mission, Mission, dict[str, Any]]:
    """System plans; Sim flies. Survey with lidar, map coarsely, then the detail captures."""
    hangar = load_map().scene()
    body = _power(args)
    air = Airframe(standoff_m=SCANNERS[args.sensor].range_opt_m, role=args.role,
                   radius_m=body.radius_m, boom_m=body.boom_m,
                   mount_down_deg=getattr(args, "mount_down_deg", None))  # fmt: skip
    air = replace(air, transit_z_m=transit_height(box, hangar, air))
    legs = survey_legs(box, hangar, air)
    if legs:  # leave home straight up, cross at transit height, then go down to the first stop
        # Cross the hangar at the default transit (roof trusses sit above it), climb outside the
        # box to a raised transit only over the region.
        z, d, p0 = sim.rth_z_m, np.asarray(sim.dock, float), legs[0]["path"][0]
        lift = np.array([[d[0], d[1], z], [p0[0], p0[1], z]])
        legs[0] = {**legs[0], "path": np.vstack([lift, np.atleast_2d(legs[0]["path"])])}
    survey = sim.run(_legs(legs))
    cp, co = coarse_map(survey.observations, hangar, box)
    full = surface_targets(cp, co, args.target_spacing)
    surface = overhead_targets(full, air)
    if getattr(args, "residual", None):
        rows = np.array(json.loads(args.residual.read_text())["faces"], float)
        surface = residual_targets(surface, rows)
    if air.role == "overhead":
        surface = anchor_targets(full, surface)  # FU-4: >= 10 % on the ground-shared band
    value_dropped = 0
    if getattr(args, "sorties", 0):
        # Highest value first under the battery (envelope scan_targets, truth-free).
        st = _scan_targets(args)
        home = np.asarray(sim.dock, float) + [0.0, 0.0, 1.0]
        surface, value_dropped = value_cut(
            surface, target_values(surface[0], st), air, home, _budget_s(args, survey)
        )
    # Keep-out from everything sensed near the box, not just the box: stances and transits
    # can leave a cropped study slab, and the object continues beyond it.
    kp, _ = coarse_map(survey.observations, hangar, box, pad_m=4.0)
    plan, dropped = capture_legs(
        surface,
        Keepout(
            PointIndex(kp),
            hangar,
            air,
            _free_space(args, kp) if getattr(args, "free_space", True) else None,
        ),
        args.views,
        selected=True,
    )
    cut = 0
    if getattr(args, "sorties", 0):
        budget = replace(air, budget_s=_budget_s(args, survey))
        plan, cut = budget_cut(plan, budget, np.asarray(sim.dock) + [0.0, 0.0, 1.0])
    detail = sim.run(_legs(plan))
    back = sim.return_home(_exit(plan, box, hangar, air, sim.rth_z_m))  # SE home (D37)
    keep = [i for i, o in enumerate(detail.observations) if len(o["points_local"]) >= 500]
    detail.observations = [detail.observations[i] for i in keep]
    detail.private["truth"] = [detail.private["truth"][i] for i in keep]
    info = dict(survey_stops=len(survey.observations), coarse_points=len(cp),
                targets=len(surface[0]), captures=len(keep), dropped_targets=dropped,
                budget_cut=cut, value_dropped=value_dropped, **back,
                empty_captures=len(plan) - len(keep))  # fmt: skip
    return survey, detail, info


def _free_space(args: argparse.Namespace, kp: Any) -> FreeSpace | None:
    """Keep out of envelope space nobody saw, or that the survey did not explain (v2, D30)."""
    run = ROOT / "runs/cases" / args.case / args.placement
    if not (run / "envelope.json").is_file():
        return None
    env = Envelope.load(run)
    g = env.grid
    return FreeSpace(env.cls.reshape(g.shape), np.asarray(g.origin_m), g.pitch_m, PointIndex(kp))


def _budget_s(args: argparse.Namespace, survey: Mission) -> float:
    """One sortie = 80 % of a pack (20 % landing reserve); several = repeated after swaps."""
    drone = _power(args)
    return (0.8 * drone.endurance_s * args.sorties + drone.swap_s * (args.sorties - 1)
            - survey.private["time_s"])  # fmt: skip


def _scan_targets(args: argparse.Namespace) -> dict[str, Any] | None:
    """hsc.scan_targets/1 for this run (System-readable, truth-free), if the run has one."""
    path = getattr(args, "scan_targets", None) or (
        ROOT / "runs/cases" / args.case / args.placement / "scan_targets.json"
    )
    return json.loads(Path(path).read_text()) if Path(path).is_file() else None


def _exit(plan: list[dict[str, Any]], box: Box, hangar: Any, air: Airframe, rth_z: float) -> Any:
    """Over a raised transit, leave the region before descending to the hangar-wide transit:
    climb at the last stop, cross at the raised height to the nearest point 3 m outside the
    box (inside the hall), then the return descends there, clear of the object."""
    if air.transit_z_m <= rth_z or not plan:
        return None
    end, z = np.asarray(plan[-1]["path"])[-1], air.transit_z_m
    lo, hi = box.lo[:2] - 3.0, box.hi[:2] + 3.0
    cands = [np.array([lo[0], end[1]]), np.array([hi[0], end[1]]),
             np.array([end[0], lo[1]]), np.array([end[0], hi[1]])]  # fmt: skip
    cands = [c for c in cands if in_hall(hangar, np.array([*c, z]))]
    if not cands:
        return None
    ex = min(cands, key=lambda c: float(np.linalg.norm(c - end[:2])))
    return np.array([[*end[:2], z], [*ex, z]])


def _legs(d: list[dict[str, Any]]) -> list[Leg]:
    return [Leg(x["path"], x["action"], x["look"]) for x in d]


def _score(detail: Mission, box: Box, mesh: trimesh.Trimesh, args: argparse.Namespace,
           out: Path) -> dict[str, Any]:  # fmt: skip
    """Register with each variant, fuse, write the PLY and score it (Judge-side slab crop)."""
    crop = _crop(args)
    hangar = load_map().scene()
    obs = detail.observations
    results: dict[str, Any] = {}
    for name in args.variants.split(","):
        t1 = time.time()
        params = VARIANTS[name]
        if params is not None:  # footprint-scaled ICP pairing for the chosen sensor
            sc = SCANNERS[args.sensor]
            width = 2 * sc.range_opt_m * math.tan(sc.fov_v_rad / 2)
            params = replace(params, standoff_m=sc.range_opt_m, overlap_m=0.5 * width)
        if params is None:
            tr = detail.private["truth"]
            rot, cen = [np.array(t["R"]) for t in tr], [np.array(t["c"]) for t in tr]
            rep: dict[str, Any] = {"note": "truth poses: reference ceiling, not a legal run"}
        else:
            rot, cen, rep = register(obs, params)
        world = (o["points_local"] @ r.T + c for o, r, c in zip(obs, rot, cen, strict=True))
        pts, sen = fuse(world, hangar, box, args.voxel)
        write_ply(out / f"{name}.ply", pts, sen)
        judged = pts if crop is None else pts[(pts[:, 0] >= crop[0]) & (pts[:, 0] <= crop[1])]
        ev = score_cloud(mesh, judged, samples=args.samples, seed=args.seed)
        results[name] = dict(**_share(mesh, judged, args),
            metric_version=ev["metric_version"], threshold_version=ev["threshold_version"],
            coverage_3mm=round(ev["coverage_3mm"], 4), coverage_100mm=round(ev["coverage_100mm"], 4),
            rms_mm=None if ev["rms_mm"] is None else round(ev["rms_mm"], 3), points=ev["points"]["total"],
            excluded=ev["points"]["beyond_100mm"], pose_err_mm=_pose_error(detail.private["truth"], rot, cen, SCANNERS[args.sensor].range_opt_m),
            register=rep, seconds=round(time.time() - t1, 1),
        )  # fmt: skip
        brief = {k: v for k, v in results[name].items() if k != "register"}
        print(name, json.dumps(brief), flush=True)
    return results


def main() -> None:
    """Run one case end to end and write the PLYs and score.json."""
    args = _args()
    crop = _crop(args)
    tag = args.placement + (f"-x{crop[0]:g}_{crop[1]:g}" if crop else "")
    tag += f"-v{args.views}" if args.views > 1 else ""
    tag += "-residual" if args.residual else ""
    tag += f"-s{args.sorties}" if args.sorties else ""
    if (args.sensor, args.role, args.ts) != ("m", "all", "low"):
        tag += f"-{args.sensor}-{args.role}-ts{args.ts}"
    tag += f"-{args.power}"
    if args.airframe != "m400":
        tag += f"-{args.airframe}"
    if args.mount_down_deg is not None:
        tag += f"-fix{args.mount_down_deg:g}"
    out = args.out / args.case / tag
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if args.rescore:
        _rescore(out, args)
        return
    box = _region(ROOT / "runs/cases" / args.case / args.placement, crop)  # type: ignore[arg-type]
    ov, ot = _truth(args)
    hmap = load_map()
    # Home in the SE corner, shared by every robot (D37; +x east, +y north). Clear of the 1.5 m catwalks by the
    # 0.85 m airframe radius plus margin (map extent +-40, +-36 m).
    dock = HOME_SE
    sim = DroneSim(
        hmap.vertices,
        hmap.triangles,
        ov,
        ot,
        seed=args.seed,
        dock_m=dock,
        scanner=SCANNERS[args.sensor],
        drone=_power(args),
        trackers=TOTAL_STATIONS_HIGH if args.ts == "high" else TOTAL_STATIONS,
    )
    survey, detail, info = _fly(sim, box, args)
    print(json.dumps(info), f"sim {time.time() - t0:.0f}s", flush=True)
    mesh = _judge_mesh(ov, ot, crop)
    results = _score(detail, box, mesh, args, out)
    sp, dp = survey.private, detail.private
    summary = dict(
        case=args.case, placement=args.placement, crop_x=crop, views=args.views, seed=args.seed,
        sensor=SCANNERS[args.sensor].id, role=args.role, ts=args.ts, power=args.power,
        object_area_m2=round(float(mesh.area), 2), region=dict(lo=box.lo.round(2).tolist(),
        hi=box.hi.round(2).tolist()), **info,
        mission_time_s=round(sp["time_s"] + dp["time_s"] + info["return_s"], 1),
        flown_m=round(sp["flown_m"] + dp["flown_m"] + info["return_m"], 1), battery_swaps=sp["swaps"] + dp["swaps"],
        collisions=sp["collisions"] + dp["collisions"], ts_blocked_fixes=dp["blocked_fixes"],
        avoided=dp.get("avoided", []),
        captures_with_ts_fix=sum(any(k.startswith("ts") for k in o["fixes"])
                                 for o in detail.observations),
        results=results, wall_s=round(time.time() - t0, 1),
    )  # fmt: skip
    private = dict(survey={k: v for k, v in sp.items() if k != "truth"},
                   detail={k: v for k, v in dp.items() if k != "truth"})  # fmt: skip
    (out / "private.json").write_text(json.dumps(private, indent=1, default=float) + "\n")
    (out / "score.json").write_text(json.dumps(summary, indent=1, default=float) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, default=float))


def _rescore(out: Path, args: argparse.Namespace) -> None:
    """Judge saved PLYs again (for example after a Judge change) without re-flying."""
    ov, ot = _truth(args)
    crop = _crop(args)
    mesh = _judge_mesh(ov, ot, crop)
    for ply in sorted(out.glob("*.ply")):
        raw = ply.read_bytes()
        body = raw[raw.index(b"end_header\n") + 11 :]
        rec = np.frombuffer(body, np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("s", "u1")]))
        pts = np.stack([rec["x"], rec["y"], rec["z"]], 1).astype(np.float64)
        if crop:
            pts = pts[(pts[:, 0] >= crop[0]) & (pts[:, 0] <= crop[1])]
        ev = score_cloud(mesh, pts, samples=args.samples, seed=args.seed)
        print(ply.stem, json.dumps(dict(coverage_3mm=round(ev["coverage_3mm"], 4),
              coverage_100mm=round(ev["coverage_100mm"], 4), rms_mm=ev["rms_mm"],
              area_m2=round(float(mesh.area), 1))), flush=True)  # fmt: skip


def _crop(args: argparse.Namespace) -> tuple[float, float] | None:
    if not args.crop_x:
        return None
    lo, hi = (float(v) for v in args.crop_x.split(","))
    return lo, hi


def _judge_mesh(v: np.ndarray, t: np.ndarray, crop: tuple[float, ...] | None) -> trimesh.Trimesh:
    """Judge-side: the placed mesh, or the part of it inside the x slab."""
    mesh = trimesh.Trimesh(v, t, process=False)
    if crop:
        # Cut exactly at both planes: long wing triangles straddle any slab edge.
        tris = _clip_x(mesh.triangles, crop[0], 1.0)
        tris = _clip_x(tris, crop[1], -1.0)
        mesh = trimesh.Trimesh(tris.reshape(-1, 3), np.arange(len(tris) * 3).reshape(-1, 3),
                               process=False)  # fmt: skip
    return mesh


def _clip_x(tris: np.ndarray, x0: float, side: float) -> np.ndarray:
    """Keep the part of each triangle with side * (x - x0) >= 0, re-triangulated as a fan."""
    d = side * (tris[:, :, 0] - x0)
    inside = d >= 0
    keep = [tris[inside.all(axis=1)]]
    for tri, dd in zip(tris[inside.any(axis=1) & ~inside.all(axis=1)],
                       d[inside.any(axis=1) & ~inside.all(axis=1)], strict=True):  # fmt: skip
        poly = []
        for k in range(3):
            a, b, da, db = tri[k], tri[(k + 1) % 3], dd[k], dd[(k + 1) % 3]
            if da >= 0:
                poly.append(a)
            if (da >= 0) != (db >= 0):
                poly.append(a + (b - a) * (da / (da - db)))
        keep += [np.array([[poly[0], poly[m], poly[m + 1]]]) for m in range(1, len(poly) - 1)]
    return np.concatenate(keep)


def _share(mesh: trimesh.Trimesh, pts: np.ndarray, args: argparse.Namespace) -> dict[str, Any]:
    """Judge-side: coverage of the drone's share of the true surface under the ground + drone
    split (faces with normal z >= 0.25, or centroid above 5 m). Same split rule as the planner's,
    applied to truth faces, so it measures how well the drone fills its share."""
    up = (mesh.face_normals[:, 2] >= 0.25) | (mesh.triangles_center[:, 2] >= 5.0)
    if not up.any():
        return {}
    sub = trimesh.Trimesh(mesh.vertices, mesh.faces[up], process=False)
    ev = score_cloud(sub, pts, samples=args.samples, seed=args.seed)
    return dict(share_area_m2=round(float(sub.area), 1), share_3mm=round(ev["coverage_3mm"], 4),
                share_100mm=round(ev["coverage_100mm"], 4))  # fmt: skip


def _pose_error(truth: list[dict[str, Any]], rot: list[np.ndarray], cen: list[np.ndarray],
                standoff_m: float = 0.653) -> dict[str, float]:  # fmt: skip
    """Judge-side: sensor-centre position error and the error at the footprint centre."""
    pos, foot = [], []
    f = np.array([0.0, 0.0, standoff_m])
    for t, r, c in zip(truth, rot, cen, strict=True):
        rt, ct = np.array(t["R"]), np.array(t["c"])
        pos.append(np.linalg.norm(c - ct))
        foot.append(np.linalg.norm((r @ f + c) - (rt @ f + ct)))
    p, q = 1000 * np.array(pos), 1000 * np.array(foot)
    return dict(centre_rms=round(float(np.sqrt(np.mean(p**2))), 2),
                footprint_rms=round(float(np.sqrt(np.mean(q**2))), 2),
                footprint_p95=round(float(np.percentile(q, 95)), 2))  # fmt: skip


if __name__ == "__main__":
    main()
