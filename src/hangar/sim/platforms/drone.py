"""Fly a drone scan plan in the drone experiment Sim and publish its observations.

Joint stage ``ground-drone``: one or more drones (``drone.count``, homes side by side in the SE
corner) fly while the ground robot scans. Each round's plan carries one leg list per drone
(``fleet``; path, action, look, optional ``wait_s`` hover before the leg or ``not_before_s``
planned start on the fleet timetable). Sim flies each drone's legs one at a time so it can record a
timed trajectory for the viewer (motion.json, evaluation side). Observations go to
``obs/drone-<round>/cap-<i>.npz`` plus ``meta.json``: points in the sensor frame, the onboard
pose estimate, the fixes, the mission clock and which drone took it. Truth (true capture poses,
trajectories, contacts, including drone-to-drone contacts from the timed tracks) stays in
``private()``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from hangar.artifacts.scans import ScanPlan
from hangar.sim.experiments.drone import DroneSim, Leg, load_config


def homes(home: list[float], count: int) -> list[list[float]]:
    """Pads 3 m apart along the south wall, westward from the SE home (D37); the first pad
    is one slot west, because Spot parks on the home itself."""
    return [[home[0] - 3.0 * (k + 1), home[1], home[2]] for k in range(count)]


def _cut_at(pts: np.ndarray, q: np.ndarray) -> np.ndarray:
    """The polyline ``pts`` up to the point nearest ``q`` on it, ending at ``q``."""
    best, j = np.inf, 0
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        ab = b - a
        s = float(np.clip((q - a) @ ab / max(float(ab @ ab), 1e-12), 0.0, 1.0))
        dist = float(np.linalg.norm(a + s * ab - q))
        if dist < best:
            best, j = dist, i
    return np.vstack([pts[: j + 1], q[None]])


def _corner_times(sim: DroneSim, pts: np.ndarray, span: float) -> np.ndarray:
    """Distribute flight time using the same stop-to-stop profile as the simulator."""
    dt = [sim._seg_time(pts[i : i + 2]) for i in range(len(pts) - 1)]  # pyright: ignore[reportPrivateUsage]
    t = np.r_[0.0, np.cumsum(dt)]
    return t * (span / t[-1]) if t[-1] else np.full(len(pts), span)


class _Drone:
    """One airframe's Sim and its truth log."""

    def __init__(self, k: int, sim: DroneSim):
        self.k, self.sim = k, sim
        self.track: list[dict[str, Any]] = [{"t": 0.0, "p": sim.dock.tolist(), "phase": "dock"}]
        self.captures: list[dict[str, Any]] = []
        self.collisions: list[dict[str, Any]] = []
        self.avoided: list[Any] = []

    def leg(self, leg: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        sim = self.sim
        wait = float(leg.get("wait_s", 0.0))
        if "not_before_s" in leg:  # fleet timetable: hover until the leg's planned start
            wait = max(float(leg["not_before_s"]) - sim.t, 0.0)
        if wait > 0:  # hover in place (deconfliction hold): costs battery, no motion
            sim.t += wait
            sim.since_swap += wait
            self.track.append({"t": round(sim.t, 2), "p": sim.pos.round(3).tolist(),
                               "phase": "transit"})  # fmt: skip
        t0, p0 = sim.t, sim.pos.copy()
        path = np.asarray(leg["path"], float).reshape(-1, 3)
        look = np.asarray(leg["look"], float)
        m = sim.run([Leg(path, leg["action"], look)])
        # Samples at the leg's corners; a sample's phase is the motion FROM it to the next one
        # (hsc.motion/1). The viewer interpolates between the simulated corner times.
        pts = np.vstack([p0[None], path])
        act = leg["action"]
        hold = sim.drone.capture_s if act == "scan" else (0.5 if act else 0.0)
        if not np.allclose(sim.pos, path[-1], atol=1e-3):
            # Avoidance stop (D30): the drone held short and skipped the action. Log where it
            # really went, not the planned corners, so contact checks see its true position.
            pts, act, hold = _cut_at(pts, np.asarray(sim.pos, float)), None, 0.0
        move_s = max(sim.t - t0 - hold, 0.0)
        times = _corner_times(sim, pts, move_s)
        yaw = float(np.arctan2(look[1], look[0]))
        if len(self.track) == 1:
            self.track[0]["phase"] = "takeoff"
        for k in range(1, len(pts)):
            t = round(t0 + times[k], 2)
            last = k == len(pts) - 1
            self.track.append({"t": t, "p": pts[k].round(3).tolist(), "yaw": yaw,
                               "phase": ("scan" if act == "scan" else "survey") if last and act
                               else "transit"})  # fmt: skip
        if act:
            self.track.append({"t": round(sim.t, 2), "p": pts[-1].round(3).tolist(),
                               "yaw": yaw, "phase": "transit"})  # fmt: skip
        self.collisions += m.private["collisions"]
        self.avoided += m.private.get("avoided", [])
        return m.observations, m.private

    def home(
        self, via: Any, wait_s: float = 0.0, not_before_s: float | None = None
    ) -> dict[str, float]:
        sim = self.sim
        if not_before_s is not None:
            wait_s = max(not_before_s - sim.t, 0.0)
        if wait_s > 0:  # deconfliction hold before the flight home
            sim.t += wait_s
            sim.since_swap += wait_s
            self.track.append({"t": round(sim.t, 2), "p": sim.pos.round(3).tolist(),
                               "phase": "transit"})  # fmt: skip
        n0, t0, p0 = len(sim.collisions), sim.t, sim.pos.copy()
        via_a = None if via is None else np.asarray(via, float)
        back = sim.return_home(via_a)
        pad = sim.dock + [0.0, 0.0, 1.0]
        # Corners of the flight home, timed like leg().
        if via_a is not None and len(via_a):
            corners = np.vstack([via_a, [[*via_a[-1][:2], sim.rth_z_m]],
                                 [[*pad[:2], sim.rth_z_m]], pad[None]])  # fmt: skip
        else:
            z = max(sim.rth_z_m, float(p0[2]))
            corners = np.array([[*p0[:2], z], [*pad[:2], z], pad])
        pts = np.vstack([p0[None], corners])
        if self.track:
            self.track[-1]["phase"] = "rth"
        times = _corner_times(sim, pts, sim.t - t0)
        for k in range(1, len(pts) - 1):
            self.track.append({"t": round(t0 + times[k], 2),
                               "p": pts[k].round(3).tolist(),
                               "phase": "land" if k == len(pts) - 2 else "rth"})  # fmt: skip
        self.track.append({"t": round(sim.t, 2), "p": sim.dock.tolist(), "phase": "dock"})
        self.collisions += sim.collisions[n0:]
        return back

    def truth(self) -> dict[str, Any]:
        return {"id": f"drone-{self.k + 1}", "home_m": self.sim.dock.tolist(),
                "track": self.track, "captures": self.captures,
                "collisions": self.collisions, "avoided": self.avoided}  # fmt: skip


def _at(track: list[dict[str, Any]], t: np.ndarray) -> np.ndarray:
    ts = np.array([s["t"] for s in track], float)
    p = np.array([s["p"] for s in track], float)
    return np.stack([np.interp(t, ts, p[:, i]) for i in range(3)], axis=1)


def separation(
    drones: list[_Drone], rnd: int, *, final: bool = True, step_s: float = 0.25
) -> tuple[float | None, list[dict[str, Any]]]:
    """Closest approach between every pair of airframes (centres, from the timed tracks, linear
    between corners) and a contact for each pair that came within two airframe radii, logged
    once per approach on the lower-numbered drone. Before the final round a track stops where the
    next round picks it up, so only the span every track covers is checked.
    Returns (min centre distance, new contacts)."""
    if len(drones) < 2:
        return None, []
    ends = [d.track[-1]["t"] for d in drones]
    end = max(ends) if final else min(ends)
    t = np.arange(0.0, end + step_s, step_s)
    pos = [_at(d.track, t) for d in drones]
    best, hits = float("inf"), []
    for i in range(len(drones)):
        for j in range(i + 1, len(drones)):
            dist = np.linalg.norm(pos[i] - pos[j], axis=1)
            best = min(best, float(dist.min()))
            reach = drones[i].sim.drone.radius_m + drones[j].sim.drone.radius_m
            close = dist < reach
            starts = np.flatnonzero(close & ~np.r_[False, close[:-1]])
            for s in starts:
                k = s + int(np.argmin(dist[s:][: np.argmax(~close[s:]) or None]))
                c = dict(t_s=round(float(t[k]), 1), part="airframe", hit=f"drone-{j + 1}",
                         at=pos[i][k].round(3).tolist(),
                         penetration_m=round(float(reach - dist[k]), 3), samples=1,
                         round=rnd, vehicle=f"drone-{i + 1}")  # fmt: skip
                if c["t_s"] not in {x["t_s"] for x in drones[i].collisions
                                    if x.get("hit") == c["hit"]}:  # fmt: skip
                    drones[i].collisions.append(c)  # one contact per approach, on the pair's first
                    hits.append(c)
    return round(best, 3), hits


class SimStage:
    config_name = "platforms.json"

    def __init__(
        self,
        public: Path,
        hangar: tuple[np.ndarray, np.ndarray],
        obj: tuple[np.ndarray, np.ndarray] | None,
        seed: int,
        _options: dict,
    ):
        cfg = json.loads((public / self.config_name).read_text())["drone"]
        conf = load_config(cfg["config"])
        sim_kw = dict(conf["sim"])
        ov, ot = obj if obj is not None else (None, None)
        self.drones = []
        for k, home in enumerate(homes(list(sim_kw["dock_m"]), int(cfg.get("count", 1)))):
            kw = {**sim_kw, "dock_m": tuple(home)}
            sim = DroneSim(
                np.asarray(hangar[0]), np.asarray(hangar[1]), ov, ot,
                seed=int(np.random.SeedSequence(seed, spawn_key=(k,)).generate_state(1)[0])
                if k else seed,
                navcam=bool(conf["navcam"]), **kw,
            )  # fmt: skip
            self.drones.append(_Drone(k, sim))
        first = self.drones[0].sim
        self.scanner = first.scanner
        self.next_scan = 0
        self.truth: dict[str, Any] = {
            "airframe": first.drone.id,
            "mount_down_deg": conf["planner"].get("mount_down_deg"),
            "scanner": self.scanner.id,
            "home_m": [float(v) for v in sim_kw["dock_m"]],  # the site home (Spot parks here)
            "station_poses": {},
            "footprint_range_m": self.scanner.range_opt_m,
            "rounds": [],
        }

    def execute(self, plan: ScanPlan, obs: Path) -> dict[str, Any]:
        fleet = plan.meta.get("fleet") or [plan.meta["legs"]]
        exits = plan.meta.get("exits") or [plan.meta.get("exit")] * len(fleet)
        rnd = int(plan.meta["round"])
        folder = obs / f"drone-{rnd}"
        folder.mkdir(parents=True, exist_ok=True)
        meta: list[dict[str, Any]] = []
        sensors: dict[str, Any] = {}
        collisions: list[dict[str, Any]] = []
        for drone, legs, via in zip(self.drones, fleet, exits, strict=False):
            sim = drone.sim
            t0, flown0, n_hits = sim.t, sim.flown_m, len(drone.collisions)
            rays = captured = 0
            for leg in legs:
                observations, private = drone.leg(leg)
                for o, tr in zip(observations, private["truth"], strict=True):
                    i = len(meta)
                    np.savez(folder / f"cap-{i:05d}.npz", points_local=o["points_local"],
                             R_est=o["R_est"], c_est=o["c_est"])  # fmt: skip
                    row = {"index": i, "drone": drone.k, "kind": o["kind"],
                           "sensor": o["sensor"], "t_s": o["t_s"], "fixes": o["fixes"],
                           "points": int(len(o["points_local"]))}  # fmt: skip
                    if o["kind"] == "scan":
                        row["scan"] = self.next_scan
                        pose = np.eye(4)
                        pose[:3, :3], pose[:3, 3] = tr["R"], tr["c"]
                        key = f"{self.scanner.id}/{self.next_scan}"
                        self.truth["station_poses"][key] = pose.tolist()
                        drone.captures.append(
                            {"t": round(o["t_s"], 2), "p": np.round(tr["c"], 3).tolist(),
                             "look": np.round(np.asarray(tr["R"])[:, 2], 4).tolist(),
                             "on_object": tr["on_object"], "scan": self.next_scan}
                        )  # fmt: skip
                        self.next_scan += 1
                        captured += 1
                    rays += row["points"]
                    meta.append(row)
            waits = plan.meta.get("exit_waits") or [0.0] * len(fleet)
            due = plan.meta.get("exit_not_before_s") or [None] * len(fleet)
            if plan.meta.get("final") and "return_height_m" in plan.meta:
                sim.rth_z_m = float(plan.meta["return_height_m"])
            back = (drone.home(via, float(waits[drone.k]), due[drone.k])
                    if plan.meta.get("final") else {})  # fmt: skip
            elapsed = sim.t - t0
            stat = dict(
                instrument_s=round(elapsed, 1), instrument_upper_s=round(elapsed, 1),
                rays=rays, captures=captured, flown_m=round(sim.flown_m - flown0, 1),
                battery_used=round(sim.since_swap / sim.drone.endurance_s, 3), **back,
            )  # fmt: skip
            # Drones fly in parallel: one sensor entry each, so the round time is the slowest.
            sensors[self.scanner.id if drone.k == 0 else f"{self.scanner.id}#{drone.k + 1}"] = stat
            for c in drone.collisions[n_hits:]:
                c.setdefault("round", rnd)
                c.setdefault("vehicle", f"drone-{drone.k + 1}")
            collisions += drone.collisions[n_hits:]
        gap, hits = separation(self.drones, rnd, final=bool(plan.meta.get("final")))
        collisions += hits
        (folder / "meta.json").write_text(json.dumps(meta, default=float) + "\n")
        self.truth["rounds"].append({"round": rnd, "phase": plan.meta.get("phase"),
                                     "drones": sensors, "min_separation_m": gap})  # fmt: skip
        return {"sensors": sensors, "collisions": collisions}

    def private(self) -> dict[str, Any]:
        out = dict(self.truth)
        out["drones"] = [d.truth() for d in self.drones]
        first = out["drones"][0]
        # Single-drone keys kept for readers of earlier runs.
        out.update(track=first["track"], captures=first["captures"],
                   collisions=[c for d in out["drones"] for c in d["collisions"]])  # fmt: skip
        return out
