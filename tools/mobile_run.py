"""Ground mobile scanner experiment: envelope -> plan -> Sim scans -> resected poses -> PLY -> Judge.

    uv run --locked python tools/mobile_run.py --case small-part --arch A
    uv run --locked python tools/mobile_run.py --case b787 --arch B --step-mrad 0.6

Needs the pass-1 envelope from tools/run_case.py at <envelopes>/<case>/<placement>/.
Writes runs/mobile/<case>/<arch>/: plan.json, obs/ (Sim -> System), system/{cloud.ply,
rays.u64,report.json}, private.json (Sim truth) and score.json (Judge). System sees only the
map, the envelope and obs/; the object, placement and private.json go to Sim and Judge only.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
import shutil
import time
import tomllib
from pathlib import Path
from typing import Any

import numpy as np
import trimesh

from hangar.artifacts.envelope import Envelope
from hangar.artifacts.ply import VERTEX, header
from hangar.judge.cloud.score import score_with_distances
from hangar.kernel.raycast import MeshScene
from hangar.sim.cameras import Placement, place_object
from hangar.sim.ground import (
    VZ600I_NOISE,
    Body,
    Models,
    PoseError,
    ScannerNoise,
    World,
    execute,
    obstacles,
)
from hangar.site import load_map
from hangar.system.ground import (
    PLATFORMS,
    SCANNERS,
    PlanParams,
    fiducial_layout,
    fuse,
    plan,
)

ROOT = Path(__file__).resolve().parents[1]
BATTERY_H = {"A": 8.0, "B": 8.0, "C": None, "G1": 1.0, "G2": 8.0}
"""Husky A300 mid battery (4-12 h); MiR600 about 8 h; cable robot is mains powered."""
CHARGE_H = {"A": 3.0, "B": 3.0, "C": 0.0, "G1": 0.85, "G2": 3.0}
"""Spot: ~60 min powering a payload, Dock to 80 % in ~50 min (BD spec)."""


@dataclasses.dataclass(frozen=True)
class RunConfig:
    case: str
    placement: str = "a"
    arch: str = "A"
    step_mrad: float = 0.3
    seed: int = 7
    envelopes: Path = ROOT / "runs/gm-cases"
    out: Path = ROOT / "runs/mobile"
    max_stations: int = 20
    access: str = "all"
    scanner: str = "rtc-window"
    """Key in hangar.system.ground.SCANNERS: rtc-window (Phase A model), vz600i, x9-dome."""
    budget_min: float | None = None
    """Mission time box, return home included (one drone sortie is about 32 min)."""


def run(cfg: RunConfig) -> dict[str, Any]:
    cases = {c["id"]: c for c in tomllib.loads((ROOT / "config/cases.toml").read_text())["case"]}
    c = cases[cfg.case]
    pl = next(p for p in c["placements"] if p["name"] == cfg.placement)
    name = cfg.arch if cfg.access == "all" else f"{cfg.arch}-{cfg.access}"
    if cfg.scanner != "rtc-window":
        name += f"-{cfg.scanner}"
    if cfg.budget_min is not None:
        name += f"-{cfg.budget_min:g}min"
    out = cfg.out / cfg.case / name
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    wall: dict[str, float] = {}

    # ---- System: plan from the map and the envelope only.
    t = time.time()
    hmap = load_map()
    env = Envelope.load(cfg.envelopes / cfg.case / cfg.placement)
    plat = PLATFORMS[cfg.arch]
    scanner = dataclasses.replace(SCANNERS[cfg.scanner], step_rad=cfg.step_mrad / 1000)
    budget_s = None if cfg.budget_min is None else 60 * cfg.budget_min
    sp = plan(
        hmap,
        env,
        plat,
        scanner,
        PlanParams(
            max_stations=cfg.max_stations, seed=cfg.seed, access=cfg.access, budget_s=budget_s
        ),  # fmt: skip
    )
    plan_d = sp.to_dict()
    (out / "plan.json").write_text(json.dumps(plan_d, indent=1) + "\n")
    (out / "residual.json").write_text(json.dumps({
        "schema": "hsc.coverage-residual/0-experimental",
        "columns": ["x", "y", "z", "nx", "ny", "nz", "ground_owned", "ground_dense"],
        "platform": plat.id, "faces": sp.residual}) + "\n")  # fmt: skip
    wall["plan"] = time.time() - t

    # ---- Sim: the true scene, true poses, noisy observations.
    t = time.time()
    private, mesh = _simulate(cfg, c, pl, plan_d, out)
    wall["sim"] = time.time() - t

    # ---- System: resect, fuse, write the PLY.
    t = time.time()
    report = fuse(hmap.scene(), env, out / "obs", out / "system")
    wall["fuse"] = time.time() - t

    # ---- Judge: truth-side scores.
    t = time.time()
    score = _judge(cfg, mesh, report, private, out)
    score.update(platform=plat.label, scanner=scanner.id, stations=len(sp.stations),
                 rejected_stations=report["rejected"])  # fmt: skip
    score["timing"] = _timing(sp, plat, scanner, cfg.arch)
    score["time_box_min"] = cfg.budget_min
    score["planner_estimate"] = dict(dense_fraction=sp.dense_fraction, seen_fraction=sp.seen_fraction,
                                     targets=sp.targets)  # fmt: skip
    wall["judge"] = time.time() - t
    score["wall_s"] = {k: round(v, 1) for k, v in wall.items()}
    (out / "score.json").write_text(json.dumps(score, indent=1) + "\n")
    return score


def _simulate(
    cfg: RunConfig, c: dict[str, Any], pl: dict[str, Any], plan_d: dict[str, Any], out: Path
) -> tuple[dict[str, Any], trimesh.Trimesh | None]:
    hmap = load_map()
    plat = PLATFORMS[cfg.arch]
    mesh = None
    scene = hmap.scene()
    obj = MeshScene()
    if c.get("mesh"):
        v, t = place_object(ROOT / c["mesh"], Placement(pl["x"], pl["y"], pl["yaw"]))
        scene.add_mesh(v, t, "object")
        obj.add_mesh(v, t, "object")
        mesh = trimesh.Trimesh(v, t, process=False)
    fid_pts, fid_nrm = fiducial_layout()
    survey = np.random.default_rng([cfg.seed, 99]).normal(0, 0.0005, fid_pts.shape)
    body = Body(plat.body_radius_m, plat.body_height_m, plat.mast_radius_m, plat.overhead)
    world = World(scene, obj, obstacles(hmap.vertices, hmap.triangles), fid_pts + survey, fid_nrm)
    noise = VZ600I_NOISE if cfg.scanner == "vz600i" else ScannerNoise()
    private = execute(plan_d, world, body, Models(noise, PoseError(), cfg.seed), out)
    (out / "private.json").write_text(json.dumps(private, indent=1) + "\n")
    return private, mesh


def _judge(
    cfg: RunConfig, mesh: trimesh.Trimesh | None, report: dict[str, Any], private: dict[str, Any],
    out: Path,
) -> dict[str, Any]:  # fmt: skip
    score: dict[str, Any] = dataclasses.asdict(cfg)
    score["envelopes"] = str(cfg.envelopes)
    score["out"] = str(cfg.out)
    n = report["points"]
    ply = out / "system/cloud.ply"
    pts = np.memmap(ply, dtype=VERTEX, mode="r", offset=len(header(n)), shape=(n,))["xyz"]
    if mesh is not None and n:
        m, distances = score_with_distances(mesh, pts, samples=20_000, seed=7)
        score["by_facing"] = _by_facing(mesh, distances)
        score.update(coverage_3mm=m["coverage_3mm"], coverage_100mm=m["coverage_100mm"],
                     rms_mm=m["rms_mm"], points=m["points"]["total"],
                     metric_version=m["metric_version"], threshold_version=m["threshold_version"],
                     points_beyond_100mm=m["points"]["beyond_100mm"])  # fmt: skip
    else:
        empty = mesh is None
        score.update(coverage_3mm=None if empty else 0.0, coverage_100mm=None if empty else 0.0,
                     rms_mm=None, points=n, false_points=n if empty else None)  # fmt: skip
    score["pose_error"] = _pose_errors(report, private)
    score["collisions"] = len(private["collisions"])
    return score


def _by_facing(mesh: trimesh.Trimesh, dist: np.ndarray) -> dict[str, Any]:
    """3 mm and 100 mm coverage split by which way the sampled surface faces (Judge only)."""
    pts, face = trimesh.sample.sample_surface(mesh, len(dist), seed=7)[:2]  # same Judge draw
    nz = mesh.face_normals[face][:, 2]
    side = np.abs(nz) <= 0.5
    ground = (nz < -0.5) | (side & (pts[:, 2] < 6.0))  # D27 split, as plan.ground_owned
    out = {}
    for name, sel in (("up", nz > 0.5), ("side", side), ("down", nz < -0.5),
                      ("ground_owned", ground), ("drone_owned", ~ground)):  # fmt: skip
        if sel.any():
            out[name] = dict(share=float(sel.mean()), c3=float((dist[sel] <= 0.003).mean()),
                             c100=float((dist[sel] <= 0.1).mean()))  # fmt: skip
    return out


def _pose_errors(report: dict[str, Any], private: dict[str, Any]) -> dict[str, Any]:
    pos = []
    rot = []
    for st in report["stations"]:
        if "rejected" in st:
            continue
        k = int(st["name"].split("-")[1])
        tp = private["true_poses"][k]
        pos.append(1000 * np.linalg.norm(np.subtract(st["origin_m"], tp["origin_m"])))
        r = np.asarray(st["rotation"]).T @ np.asarray(tp["rotation"])
        rot.append(math.degrees(math.acos(min(1.0, (np.trace(r) - 1) / 2))) * 3600)
    if not pos:
        return {}
    return dict(position_mm_max=float(max(pos)), position_mm_mean=float(np.mean(pos)),
                rotation_arcsec_max=float(max(rot)), rotation_arcsec_mean=float(np.mean(rot)))  # fmt: skip


def _timing(sp: Any, plat: Any, scanner: Any, arch: str) -> dict[str, Any]:
    """Mission time from the plan: walk out and back home, setup, scan windows (the scanner's
    own time model), mast moves, and Dock charges when the battery runs out."""
    drive = (sum(sp.route_m) + sp.return_m) / plat.drive_mps
    scan = sum(scanner.window_s(tuple(st.window_deg)) for st in sp.stations)
    setup = len(sp.stations) * scanner.setup_s
    mast = sum(plat.mast_s for st in sp.stations if st.xyz[2] > plat.body_height_m + 0.3)
    total = drive + scan + setup + mast
    batt = BATTERY_H[arch]
    charges = 0 if batt is None else int(total / 3600 // batt)
    total += charges * CHARGE_H[arch] * 3600
    return dict(total_s=round(total), drive_s=round(drive), scan_s=round(scan), setup_s=round(setup),
                mast_s=round(mast), route_m=round(sum(sp.route_m), 1),
                return_m=round(sp.return_m, 1), charges=charges)  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--placement", default="a")
    ap.add_argument("--arch", default="A", choices=sorted(PLATFORMS))
    ap.add_argument("--step-mrad", type=float, default=0.3)
    ap.add_argument("--max-stations", type=int, default=20)
    ap.add_argument("--access", default="all", choices=["all", "ground"])
    ap.add_argument("--scanner", default="rtc-window", choices=sorted(SCANNERS))
    ap.add_argument(
        "--budget-min",
        type=float,
        default=None,
        help="time box incl. return home; one drone sortie is about 32 min",
    )
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--envelopes", type=Path, default=ROOT / "runs/gm-cases")
    ap.add_argument("--out", type=Path, default=ROOT / "runs/mobile")
    a = ap.parse_args()
    cfg = RunConfig(a.case, a.placement, a.arch, a.step_mrad, a.seed, a.envelopes, a.out,
                    a.max_stations, a.access, a.scanner, a.budget_min)  # fmt: skip
    print(json.dumps(run(cfg), indent=1))


if __name__ == "__main__":
    main()
