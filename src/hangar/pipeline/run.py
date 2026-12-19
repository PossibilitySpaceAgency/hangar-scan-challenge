"""One local end-to-end run: object STL -> cameras -> envelope -> acquisition -> PLY -> Judge.

    uv run --locked python tools/run_scan.py OBJECT.stl --out runs/scan/NAME [--x --y --yaw]

Layout of ``--out``:
- public/   everything System may read and write: installation, measurements, the stage
            config, observations, poses, envelope, plans and result/cloud.ply
- private/  Sim truth (placement, station poses, true targets) for the Judge only
- sim-log.json, score.json, summary.json
System steps run as ``python -I -m hangar.pipeline.system_side`` with a neutral scratch folder as their
working directory, so the object file and private/ are never on their command line.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from hangar.artifacts import Installation
from hangar.artifacts.scans import ScanPlan, load_poses
from hangar.pipeline.stages import ROOT, STAGES, StageRef, load
from hangar.runs import limits, retention
from hangar.sim.cameras import Placement, capture, place_object
from hangar.site import load_map, map_path

DEFAULT_INSTALLATION = ROOT / "config/layouts/recommended.installation.json"
CAMERA_CAPTURE_S = 2.0
"""Assumed time to grab background-differenced frames from the fixed cameras."""


def progress(step: str) -> None:
    """One flushed stdout line per pipeline step (``progress: <step>``); the lab Run job tails
    it to show live progress while the run writes into a temp dir."""
    sys.stdout.write(f"progress: {step}\n")
    sys.stdout.flush()


def _system(step: str, pub: Path, stage: str, opts: dict[str, Any], round_: int = 0) -> str:
    cmd = [
        sys.executable, "-I", "-m", "hangar.pipeline.system_side", step,
        "--public", str(pub), "--map", str(map_path()), "--stage", stage,
        "--round", str(round_), "--options", json.dumps(opts),
    ]  # fmt: skip
    env = {key: os.environ[key] for key in ("PATH", "LANG", "SYSTEMROOT") if key in os.environ}
    env.update(retention.thread_limits())
    res = subprocess.run(cmd, cwd=pub, env=env, capture_output=True, text=True)
    if res.returncode < 0:  # killed by a signal: SIGKILL here is almost always the OOM killer
        sig = -res.returncode
        hint = " (out of memory?)" if sig == 9 else ""  # noqa: PLR2004 (SIGKILL)
        raise RuntimeError(f"system {step} killed by signal {sig}{hint}:\n{res.stderr[-4000:]}")
    if res.returncode:
        raise RuntimeError(f"system {step} failed:\n{res.stderr[-4000:]}")
    return res.stdout.strip()


def derived_seed(seed: int, stream: str) -> int:
    """Fixed, separate streams independent of case identity and execution order."""
    key = ("camera", "scanner", "judge").index(stream)
    return int(np.random.SeedSequence(seed, spawn_key=(key,)).generate_state(1)[0])


def judge(
    obj: tuple[np.ndarray, np.ndarray], cloud_path: Path, samples: int | None, seed: int = 7
) -> dict:
    """judge.cloud on the placed object; the PLY streams in chunks (flat memory)."""
    import trimesh

    from hangar.judge.cloud import iter_ply_xyz, score_cloud

    mesh = trimesh.Trimesh(obj[0], obj[1], process=False)
    _, _, chunks = iter_ply_xyz(cloud_path, 2_000_000)
    return score_cloud(
        mesh, chunks, seed=derived_seed(seed, "judge"), **({"samples": samples} if samples else {})
    )


def coverage_map(
    obj: tuple[np.ndarray, np.ndarray], out: Path, cloud_path: Path, samples: int | None, seed: int
) -> None:
    """Evaluation side (D25): where the cloud missed, beside score.json, for the Score heatmap.
    Same seed and sample count as judge(), so it matches score.json."""
    import trimesh

    from hangar.judge.cloud import coverage_map as cmap
    from hangar.judge.cloud.score import SAMPLES

    mesh = trimesh.Trimesh(obj[0], obj[1], process=False)
    cmap.write(out, mesh, cloud_path, derived_seed(seed, "judge"), samples or SAMPLES)


def pose_errors(private: dict[str, Any], pub: Path) -> dict[str, dict[str, float]]:
    """Judge-side: estimated vs true station pose (mm, arcsec)."""
    if "ground" in private:
        estimates = {}
        for key, folder in (("ground", pub / "ground"), ("drone", pub)):
            estimates.update(
                {f"{key}/{k}": v for k, v in pose_errors(private[key], folder).items()}
            )
        return estimates
    if not (pub / "poses.json").exists():  # a robot that never left home wrote no poses
        return {}
    poses, rejected = load_poses(pub / "poses.json")
    out: dict[str, dict[str, float]] = {}
    for p in poses:
        key = p.sensor_id if p.scan is None else f"{p.sensor_id}/{p.scan}"
        true = np.asarray(private["station_poses"][key])
        est = p.matrix
        dr = est[:3, :3].T @ true[:3, :3]
        ang = float(np.degrees(np.arccos(np.clip((np.trace(dr) - 1) / 2, -1, 1))) * 3600)
        out[key] = {
            "position_mm": round(float(np.linalg.norm(est[:3, 3] - true[:3, 3])) * 1000, 2),
            "rotation_arcsec": round(ang, 1),
        }
        if "footprint_range_m" in private:
            point = np.array([0.0, 0.0, private["footprint_range_m"], 1.0])
            out[key]["footprint_mm"] = float(np.linalg.norm((est - true) @ point) * 1000)
    for k, v in rejected.items():
        out[k] = {"rejected": v}  # type: ignore[dict-item]
    return out


@dataclass(frozen=True)
class RunConfig:
    stage: str = "fixed-tls"
    stage_config: Path | None = None
    """None: the stage's default config."""
    installation: Path = DEFAULT_INSTALLATION
    downsample: int = 8
    seed: int = 7
    options: dict[str, Any] = field(default_factory=dict)
    """Passed to System: {"carve": {...}, "plan": {...}, "fuse": {...}}."""
    samples: int | None = None
    skip_judge: bool = False
    ts_offset_mm: tuple[float, float, float] | None = None
    """Judge surface samples; None keeps the Judge's own default."""


def _cameras(
    obj_path: Path | None, placement: Placement, pub: Path, cfg: RunConfig
) -> tuple[Any, Any]:
    """Sim: place the object, capture camera change masks, publish the public inputs."""
    inst = Installation.load(cfg.installation)
    hangar = load_map()
    obj = place_object(obj_path, placement) if obj_path else None
    capture(
        inst, hangar, obj, downsample=cfg.downsample, seed=derived_seed(cfg.seed, "camera")
    ).save(pub)
    inst.save(pub / "installation.json")
    return hangar, obj


def _acquire(
    sim: Any, pub: Path, cfg: RunConfig, wall: dict[str, float], ref: StageRef
) -> list[dict]:
    """Rounds of System plan -> Sim execute -> System localize until System stops."""
    logs: list[dict[str, Any]] = []
    role = ref.system.split(":")[0].rsplit(".", 1)[-1].replace("_", "-")
    if ref.ground:
        role = "drone"
    elif ref == STAGES["ground"]:
        role = "ground"
    act = "fly" if role == "drone" else "scan"
    for r in range(ref.max_rounds):
        t = time.time()
        progress(f"{role} round {r} plan")
        _system("plan", pub, ref.system, cfg.options, r)
        plan_path = pub / f"plan-{r}.json"
        if not plan_path.is_file():
            break
        progress(f"{role} round {r} {act}")
        logs.append(sim.execute(ScanPlan.load(plan_path), pub / "obs"))
        progress(f"{role} round {r} localize")
        _system("localize", pub, ref.system, cfg.options, r)
        wall[f"round_{r}"] = time.time() - t
    return logs


def contacts(logs: list[dict[str, Any]]) -> dict[str, Any]:
    """A fixed station reports the same setup contact every round. Count it once."""
    events: list[dict] = []
    observed = 0
    for log in logs:
        if log.get("collisions") is None:
            continue
        observed += 1
        for event in log["collisions"]:
            if event.get("phase") != "setup" or event not in events:
                events.append(event)
    return {
        "collisions": events if observed or not logs else None,  # no rounds: nothing moved
        "collision_rounds_checked": observed,
        "rounds": len(logs),
    }


def _summary(out: Path, cfg: RunConfig, logs: list[dict[str, Any]]) -> dict[str, Any]:
    pub = out / "public"
    fuse = json.loads((pub / "result/fuse.json").read_text())
    # Instrument time: stations in parallel, rounds in sequence.
    per_round = [
        max((s["instrument_s"] for s in lg["sensors"].values()), default=0.0) for lg in logs
    ]
    upper = [
        max((s.get("instrument_upper_s", 0.0) for s in lg["sensors"].values()), default=0.0)
        for lg in logs
    ]
    platform_s: dict[str, float] = {}
    for lg, t in zip(logs, per_round, strict=True):
        key = lg.get("platform", "")
        platform_s[key] = platform_s.get(key, 0.0) + t
    parallel = STAGES[cfg.stage].ground is not None
    if parallel:
        # The drone plans from its own survey and the ground plan's predicted residual
        # (written at planning time, before the ground robot moves), so both robots fly at
        # once; the mission ends when the slower one is home. Cross-robot contact is not
        # checked (the drone stays overhead of the ground robot's floor band).
        total = CAMERA_CAPTURE_S + max(platform_s.values(), default=0.0)
    else:
        total = CAMERA_CAPTURE_S + sum(per_round)
    return {
        "stage": cfg.stage,
        "stage_config": (cfg.stage_config or STAGES[cfg.stage].default_config).name,
        "points": fuse["points"],
        "sensors": fuse["sensors"],
        "envelope_m3": json.loads((pub / "envelope.json").read_text())["volumes_m3"],
        "rays": sum(s.get("rays", 0) for lg in logs for s in lg["sensors"].values()),
        "scan_time_s": {
            "cameras": CAMERA_CAPTURE_S,
            "rounds": [round(x, 1) for x in per_round],
            "total": round(total, 1),
            "upper_bound": round(total if parallel else CAMERA_CAPTURE_S + sum(upper), 1),
            "per_platform": {k or "all": round(v, 1) for k, v in platform_s.items()},
            "note": "Ground and drone in parallel from home (SE); the slower robot's return ends "
            "the scan. Compute excluded."
            if parallel
            else "Full X9 dome at each stop plus driving and estimated charging. Compute excluded."
            if cfg.stage == "ground"
            else (
                "instrument time, stations in parallel, compute excluded. total assumes every "
                "pulse lands in the window (lower bound); upper_bound assumes a full mirror "
                "turn per column. Leica does not publish area-scan timing."
            ),
        },
        **contacts(logs),
    }


@retention.exclusive()
def run(
    obj_path: Path | None, placement: Placement, out: Path, cfg: RunConfig | None = None
) -> dict[str, Any]:
    """One run into ``out`` (must not exist). Returns the summary also written there."""
    cfg = cfg or RunConfig()
    out = out.resolve()
    pub, priv = out / "public", out / "private"
    out.mkdir(parents=True, exist_ok=False)
    priv.mkdir()
    live = out / "public.live"  # the lab's live Run view follows this while the run goes
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        live.symlink_to(scratch, target_is_directory=True)
        try:
            with limits.monitor(scratch):
                result = _scan(obj_path, placement, scratch, cfg)
            retention.discard_raw(scratch)
        finally:
            live.unlink(missing_ok=True)
        shutil.move(str(scratch), pub)
    summary = _finish(out, cfg, result)
    if not (cfg.skip_judge and out.parent.name == "work"):
        retention.rotate(pub / "result/cloud.ply")
    return summary


def _scan(
    obj_path: Path | None, placement: Placement, pub: Path, cfg: RunConfig
) -> tuple[dict, Any, list[dict], dict]:
    ref = STAGES[cfg.stage]
    wall: dict[str, float] = {}
    t = time.time()
    progress("cameras")
    hangar, obj = _cameras(obj_path, placement, pub, cfg)
    progress("envelope")
    _system("envelope", pub, ref.system, cfg.options)
    wall["cameras_and_envelope"] = time.time() - t
    config = cfg.stage_config or ref.default_config

    def acquire(ref: StageRef, pub: Path, cfg: RunConfig, role: str) -> tuple[list[dict], dict]:
        sim_cls = load(ref.sim)
        shutil.copy(config, pub / sim_cls.config_name)
        sim_options = dict(cfg.options)
        if cfg.ts_offset_mm is not None:
            sim_options["ts_offset_mm"] = cfg.ts_offset_mm
        seed = derived_seed(cfg.seed, "scanner")
        if role == "drone":
            seed = int(np.random.SeedSequence(seed, spawn_key=(1,)).generate_state(1)[0])
        sim = sim_cls(pub, (hangar.vertices, hangar.triangles), obj, seed, sim_options)
        elapsed: dict[str, float] = {}
        logs = _acquire(sim, pub, cfg, elapsed, ref)
        if role != "ground":  # the joint fuse re-reads the ground returns: fuse them once
            t = time.time()
            progress("fuse")
            _system("fuse", pub, ref.system, cfg.options)
            elapsed["fuse"] = time.time() - t
        wall.update({f"{role}_{k}" if role else k: v for k, v in elapsed.items()})
        if role:
            logs = [dict(log, platform=role) for log in logs]
        return logs, sim.private()

    logs = []
    truth = {}
    if ref.ground:
        ground = pub / "ground"
        ground.mkdir()
        for name in ("installation.json", "envelope.json", "envelope.npz", "scan_targets.json"):
            shutil.copy(pub / name, ground / name)
        rounds, truth["ground"] = acquire(
            ref.ground, ground, replace(cfg, ts_offset_mm=None), "ground"
        )
        logs.extend(rounds)
        for name in ("poses.json",):
            if not (ground / name).is_file():
                raise ValueError(f"Missing ground handoff: {name}")
    elif cfg.ts_offset_mm is not None:
        raise ValueError("A datum fault requires a ground and drone pipeline")
    rounds, last = acquire(ref, pub, cfg, "drone" if ref.ground else "")
    logs.extend(rounds)
    private = {
        "object": str(obj_path) if obj_path else None,
        "placement": placement.__dict__,
        **({**truth, "drone": last} if ref.ground else last),
    }
    private["seed"] = cfg.seed
    return private, obj, logs, wall


def _walk(path: list[Any], t0: float, t1: float, z: float = 0.0) -> list[dict[str, Any]]:
    """Interior corners of a floor path as walk samples between t0 and t1, timed by distance
    (the ends are the stance samples either side)."""
    pts = np.asarray(path, float).reshape(-1, 2)
    if len(pts) < 3 or t1 <= t0:  # noqa: PLR2004 (a path with interior corners)
        return []
    d = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    ts = t0 + (t1 - t0) * d / max(float(d[-1]), 1e-9)
    return [{"t": round(float(t), 2), "p": [round(float(x), 3), round(float(y), 3), z],
             "phase": "walk"} for (x, y), t in zip(pts[1:-1], ts[1:-1], strict=True)]  # fmt: skip


def _motion(private: dict[str, Any]) -> dict[str, Any] | None:
    """Evaluation-side trajectory for the viewer (hsc.motion/1, D25: evaluation may show truth).
    Both robots leave home at t = 0 (they run in parallel). A sample's phase is the motion from
    it to the next. Ground stances use Sim's timeline (walk share of drive time, window time)."""
    drone = private.get("drone")
    if not isinstance(drone, dict) or "track" not in drone:
        return None
    ground = private.get("ground", {})
    poses = ground.get("station_poses", {})
    g_end = float(ground.get("elapsed_s", 0.0))
    home = drone["home_m"]
    vehicles = []
    if poses:
        sensor = next(iter(poses)).split("/")[0]
        samples: list[dict[str, Any]] = [{"t": 0.0, "p": home, "phase": "walk"}]
        captures = []
        timeline = ground.get("timeline") or [
            {"arrive_s": g_end * (k + 1) / (len(poses) + 1), "scan_s": 0.0, "window_deg": None}
            for k in range(len(poses))
        ]
        paths = ground.get("paths") or []
        for k, (m, row) in enumerate(zip(poses.values(), timeline, strict=False)):
            p = np.asarray(m)[:3, 3].round(3).tolist()
            t0, t1 = float(row["arrive_s"]), float(row["arrive_s"]) + float(row["scan_s"])
            if k < len(paths):  # the floor path actually walked, timed by distance
                samples += _walk(paths[k], samples[-1]["t"], t0, samples[-1]["p"][2])
            samples += [{"t": round(t0, 1), "p": p, "phase": "stance"},
                        {"t": round(t1, 1), "p": p, "phase": "walk"}]  # fmt: skip
            look = [1.0, 0.0, 0.0]
            if row.get("window_deg"):
                a0, a1, e0, e1 = (np.radians(v) for v in row["window_deg"])
                az, el = (a0 + a1) / 2, (e0 + e1) / 2
                r = np.asarray(m)[:3, :3]
                look = r @ [np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)]
                look = np.round(look, 4).tolist()
            captures.append({"t": round(t0, 1), "p": p, "look": look})
        samples += _walk(
            ground.get("return_path") or [], samples[-1]["t"], g_end, samples[-1]["p"][2]
        )
        samples.append({"t": round(g_end, 1), "p": home, "phase": "dock"})
        vehicles.append({"id": "ground-1", "kind": "ground", "product": "boston-dynamics-spot",
                         "sensor": sensor, "home": home, "samples": samples,
                         "captures": captures})  # fmt: skip
    fleet = drone.get("drones") or [{"id": "drone-1", "home_m": drone["home_m"],
                                     "track": drone["track"], "captures": drone["captures"],
                                     "collisions": drone.get("collisions", [])}]  # fmt: skip
    for d in fleet:
        vehicles.append({"id": d["id"], "kind": "drone", "product": drone["airframe"],
                         "sensor": drone["scanner"], "home": d["home_m"], "samples": d["track"],
                         "mount_down_deg": drone.get("mount_down_deg"),
                         "captures": d["captures"]})  # fmt: skip
    hits = [{"t": c.get("t_s", 0.0), "p": c.get("at"), "vehicle": d["id"], "with": c.get("hit")}
            for d in fleet for c in d["collisions"]]  # fmt: skip
    arrive = {
        row.get("index", k): row["arrive_s"] for k, row in enumerate(ground.get("timeline", []))
    }
    arrive["return"] = g_end
    hits += [{"t": arrive.get(c.get("station"), 0.0), "p": c.get("at"), "vehicle": "ground-1",
              "with": c.get("against")} for c in ground.get("collisions") or []]  # fmt: skip
    cross = cross_robot(vehicles)
    hits += cross["contacts"]
    avoided = [{"t": a.get("t_s"), "p": a.get("at"), "vehicle": d["id"]}
               for d in fleet for a in d.get("avoided", [])]  # fmt: skip
    t_end = max((s["t"] for v in vehicles for s in v["samples"]), default=0.0)
    return {"schema": "hsc.motion/1", "t_end_s": t_end, "vehicles": vehicles, "stations": [],
            "collisions": hits, "avoided": avoided,
            "ground_drone_min_m": cross["min_m"]}  # fmt: skip


SPOT_R, DRONE_R, SPOT_Z = 0.6, 0.4, 0.6  # Spot body radius, Spirit radius, Spot half height (m)


def cross_robot(vehicles: list[dict[str, Any]], step_s: float = 0.5) -> dict[str, Any]:
    """Spot against each drone on the timed tracks (evaluation side). Spot is a vertical
    segment (floor to 1.2 m) along the floor paths it walked, the drone a sphere; a contact is
    a gap under the two radii, parked drones included."""
    spot = [v for v in vehicles if v["kind"] == "ground"]
    drones = [v for v in vehicles if v["kind"] == "drone"]
    out: dict[str, Any] = {"min_m": None, "contacts": []}
    if not spot or not drones:
        return out

    def track(v: dict[str, Any], t: np.ndarray) -> np.ndarray:
        ts = np.array([s["t"] for s in v["samples"]], float)
        ps = np.array([s["p"] for s in v["samples"]], float)
        return np.stack([np.interp(t, ts, ps[:, i]) for i in range(3)], axis=1)

    t_end = max(s["t"] for v in vehicles for s in v["samples"])
    t = np.arange(0.0, t_end + step_s, step_s)
    g = track(spot[0], t)
    best = np.inf
    for d in drones:
        q = track(d, t)
        dz = q[:, 2] - np.clip(q[:, 2], 0.0, 2 * SPOT_Z)  # to the nearest point on Spot's axis
        gap = np.hypot(np.linalg.norm(q[:, :2] - g[:, :2], axis=1), dz)
        best = min(best, float(gap.min()))
        bad = gap < SPOT_R + DRONE_R
        starts = np.flatnonzero(bad & ~np.r_[False, bad[:-1]])
        out["contacts"] += [{"t": round(float(t[i]), 1), "p": q[i].round(3).tolist(),
                             "vehicle": d["id"], "with": "ground-1"} for i in starts]  # fmt: skip
    out["min_m"] = round(best, 3)
    return out


def _finish(out: Path, cfg: RunConfig, result: tuple[dict, Any, list[dict], dict]) -> dict:
    private, obj, logs, wall = result
    pub = out / "public"
    (out / "private/private.json").write_text(json.dumps(private, indent=1) + "\n")
    (out / "sim-log.json").write_text(json.dumps({"rounds": logs}, indent=1) + "\n")
    report = _summary(out, cfg, logs)
    motion = _motion(private)
    if motion is not None:
        (out / "motion.json").write_text(json.dumps(motion) + "\n")
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    summary = {
        # Case folder and file (e.g. small-part/model.stl): the lab pairs runs by object (U6).
        "object": "/".join(Path(private["object"]).parts[-2:]) if private["object"] else None,
        "placement": private["placement"],
        **report,
    }
    if motion is not None:  # Spot against the drones (evaluation side, from the timed tracks)
        summary["ground_drone_min_m"] = motion["ground_drone_min_m"]
        cross = [c for c in motion["collisions"] if c.get("with") == "ground-1"]
        if cross and summary.get("collisions") is not None:
            summary["collisions"] = [*summary["collisions"], *cross]
    if obj is not None and not cfg.skip_judge:
        t = time.time()
        try:
            progress("judge")
            score = judge(obj, pub / "result/cloud.ply", cfg.samples, cfg.seed)
            summary["pose_error"] = pose_errors(private, pub)
            errors = [
                row["footprint_mm"]
                for key, row in summary["pose_error"].items()
                if key.startswith("drone/") and "footprint_mm" in row
            ]
            if errors:
                summary["drone_footprint_rms_mm"] = float(np.sqrt(np.mean(np.square(errors))))
            (out / "score.json").write_text(json.dumps(score, indent=1) + "\n")
            summary["score"] = score
            progress("coverage map")
            try:
                coverage_map(obj, out, pub / "result/cloud.ply", cfg.samples, cfg.seed)
            except Exception as exc:  # the map is a view; never fail a scored run over it
                summary["coverage_map_error"] = f"{type(exc).__name__}: {exc}"
        except Exception as exc:
            # Keep the cloud downloadable even if the independent evaluator fails.
            summary["score_error"] = type(exc).__name__
            (out / "private/judge-error.txt").write_text(str(exc))
        wall["judge"] = time.time() - t
    summary["wall_s"] = {k: round(v, 1) for k, v in wall.items()}
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary
