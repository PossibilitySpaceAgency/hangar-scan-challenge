"""Drone stage after the ground stage (joint stage ``ground-drone``): survey, detail, register,
fuse with the ground cloud.

Round 0: lidar survey rings over the envelope's candidate box, leaving home straight up.
Round 1: structured-light captures on what the ground robot left (``ground/residual.json``),
overhead role, cut to one battery (80 % of the pack less the survey's time), then the exit and the
flight home. Localize registers the captures with the configured fixes (default: nav camera on the
wall targets + ICP between overlapping footprints, D34/D35). Fuse merges the ground returns
(re-read from ``ground/``) and the drone returns in one voxel merge with provenance.

System reads only public files: the map, the envelope, the joint stage config, the ground stage's
public outputs and the drone observations. It never sees the object or Sim truth.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np

from hangar.artifacts import Envelope
from hangar.artifacts.scans import PoseEstimate, ScanPlan, load_poses, save_poses
from hangar.site import HangarMap
from hangar.system.acquire.deconflict import Fleet, deconflict
from hangar.system.acquire.ground import SystemStage as GroundStage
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
    in_hall,
    local_transit,
    overhead_targets,
    register,
    residual_targets,
    surface_targets,
    survey_legs,
    target_values,
    transit_height,
    value_cut,
)
from hangar.system.fusion import Fuser
from hangar.system.fusion.tiles import MAX_POINTS, Returns, drone_sigma, merge_stages

REGISTRATION = {
    "navcam+icp": RegParams(fixes="navcam", icp=True),
    "cameras+icp": RegParams(fixes="cameras", icp=True, fix_sigma_m=0.010),
    "onboard+icp": RegParams(fixes=None, icp=True),
}


def search_box(env: Envelope) -> Box | None:
    """The box around the survey regions. Regions under 5 % of the largest one's
    volume are dropped as floor shadow ghosts; a box over all of them can span the hangar."""
    if not env.survey_bounds:
        return None
    half = env.grid.pitch_m / 2
    big = max(r.volume_m3 for r in env.survey_bounds)
    regions = [r for r in env.survey_bounds if r.volume_m3 >= 0.05 * big]
    lo = np.min([r.bbox_min_m for r in regions], axis=0) - half
    hi = np.max([r.bbox_max_m for r in regions], axis=0) + half
    return Box(np.asarray(lo, float), np.asarray(hi, float))


def _ser(legs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for lg in legs:
        row = {"path": np.atleast_2d(lg["path"]).tolist(), "action": lg["action"],
               "look": np.asarray(lg["look"], float).tolist()}  # fmt: skip
        if lg.get("wait_s"):
            row["wait_s"] = float(lg["wait_s"])  # deconfliction hold before the leg
        if "not_before_s" in lg:
            row["not_before_s"] = float(lg["not_before_s"])  # fleet timetable
        out.append(row)
    return out


def _exit(end: np.ndarray, box: Box, hangar: Any, air: Airframe, rth_z: float) -> Any:
    """Over a raised transit, leave the region before descending: climb at the last stop, cross
    at the raised height to the nearest point 3 m outside the box (inside the hall)."""
    if air.transit_z_m <= rth_z:
        return None
    z = air.transit_z_m
    lo, hi = box.lo[:2] - 3.0, box.hi[:2] + 3.0
    cands = [np.array([lo[0], end[1]]), np.array([hi[0], end[1]]),
             np.array([end[0], lo[1]]), np.array([end[0], hi[1]])]  # fmt: skip
    cands = [c for c in cands if in_hall(hangar, np.array([*c, z]))]
    if not cands:
        return None
    ex = min(cands, key=lambda c: float(np.linalg.norm(c - end[:2])))
    return np.array([[*end[:2], z], [*ex, z]])


# Per round, all drones. Localize holds every capture (~10 MB each): the edge-case antenna cart
# densified to 1,145 captures and peaked at 12.7 GB, over the hosted 12 GiB; the gate set
# peaks at 557 captures.
MAX_CAPTURES = 700


def homes(home: list[float], count: int) -> list[list[float]]:
    """Pads 3 m apart along the south wall, westward from the SE home (D37); the first pad
    is one slot west, because Spot parks on the home itself. Same rule as Sim's
    adapter; the pads are public site layout."""
    return [[home[0] - 3.0 * (k + 1), home[1], home[2]] for k in range(count)]


def partition(targets: np.ndarray, n: int, box: Box) -> list[tuple[np.ndarray, np.ndarray]]:
    """Split targets into n strips of equal count across the box's longer horizontal side, and
    give each drone its strip with a start point at the strip's low end. Every drone sweeps the
    same way, so a drone starts where its neighbour's sweep ends last, and two drones are near
    a shared edge at the same time only when one runs early (holds take care of that). Azimuth
    arcs failed here: arcs meet at the object's centre, where top targets of every arc are."""
    if n <= 1 or not len(targets):
        return [(np.arange(len(targets)), np.empty(0))]
    axis = int(np.argmax((box.hi - box.lo)[:2]))
    order = np.argsort(targets[:, axis], kind="stable")
    out = []
    for k in range(n):
        idx = order[k * len(order) // n : (k + 1) * len(order) // n]
        start = targets[idx[0]] if len(idx) else np.empty(0)
        out.append((idx, start))
    return out


def load_round(obs: Path, rnd: int) -> list[dict[str, Any]]:
    folder = obs / f"drone-{rnd}"
    if not (folder / "meta.json").is_file():
        return []
    out = []
    for row in json.loads((folder / "meta.json").read_text()):
        with np.load(folder / f"cap-{row['index']:05d}.npz") as z:
            out.append({**row, "points_local": z["points_local"], "R_est": z["R_est"],
                        "c_est": z["c_est"]})  # fmt: skip
    return out


class SystemStage:
    config_name = "platforms.json"

    def __init__(self, public: Path, hangar: HangarMap, env: Envelope, options: dict):
        self.pub, self.hangar, self.env, self.options = public, hangar, env, options
        self.cfg = json.loads((public / self.config_name).read_text())["drone"]
        self.scene = hangar.scene()
        self.home = np.asarray(self.cfg["home_m"], float)
        self.rth_z = float(self.cfg["rth_z_m"])
        self.n = int(self.cfg.get("count", 1))
        self.role = str(self.cfg["airframe"].get("role", "overhead"))
        chosen = public / "ground" / "fleet.json"
        self.fleet = json.loads(chosen.read_text()) if chosen.is_file() else None
        if self.fleet is not None:  # the ground stage chose the fleet for this volume
            self.n = int(self.fleet["drones"])
            self.role = str(self.fleet["drone_role"])
        self.sampling: dict[str, Any] = {}
        self.homes = [np.asarray(h, float) for h in homes(list(self.cfg["home_m"]), self.n)]
        self.max_captures = int(self.cfg.get("max_captures", MAX_CAPTURES))

    def _air(self, box: Box) -> Airframe:
        air = Airframe(**{**self.cfg["airframe"], "role": self.role})
        if self.cfg.get("cross_over_unresolved", False):
            box = self._over(box)
        if self.cfg.get("work_height", "return") == "local":  # box top + 2 m, not 18.5 m
            return replace(air, transit_z_m=local_transit(box, self.scene, air))
        return replace(air, transit_z_m=transit_height(box, self.scene, air))

    def _over(self, box: Box) -> Box:
        """The box raised to the top of any candidate or unresolved cell over its footprint,
        for the crossing height. Thin parts (a mast's whip) can sit in unresolved cells above
        the candidate box: crossing at 2 m over the candidate top (20.75 m on mast a) hit
        the whip in the path-eval mast trial. Unresolved space is no-fly anyway (FreeSpace)."""
        g = self.env.grid
        cls = self.env.clearance.reshape(g.shape)
        o = np.asarray(g.origin_m, float)
        lo = np.clip(np.floor((box.lo - o) / g.pitch_m).astype(int), 0, np.array(g.shape) - 1)
        hi = np.clip(np.ceil((box.hi - o) / g.pitch_m).astype(int), 0, np.array(g.shape) - 1)
        sub = cls[lo[0] : hi[0] + 1, lo[1] : hi[1] + 1, :]
        k = np.argwhere((sub == FreeSpace.CANDIDATE) | (sub == FreeSpace.UNRESOLVED))[:, 2]
        if not len(k):
            return box
        top = max(float(box.hi[2]), float(o[2] + g.pitch_m * (k.max() + 0.5)))
        return Box(box.lo, np.array([box.hi[0], box.hi[1], top]))

    def plan(self, round_: int, _poses: list[PoseEstimate]) -> ScanPlan | None:
        box = search_box(self.env)
        if self.n == 0:  # the fleet choice left the drones home
            if round_ == 0:
                save_poses(self.pub / "poses.json", [], {})
            return None
        if box is None or round_ > 1:
            return None
        air = self._air(box)
        meta: dict[str, Any] = {"round": round_, "box": [box.lo.tolist(), box.hi.tolist()],
                                "transit_z_m": air.transit_z_m}  # fmt: skip
        if round_ == 0:
            legs = survey_legs(box, self.scene, air)
            fleet = []
            for k, home in enumerate(self.homes):  # contiguous share of the survey per drone
                part = legs[k * len(legs) // self.n : (k + 1) * len(legs) // self.n]
                if part:  # leave home straight up, cross at the transit, then the first stop
                    p0 = np.atleast_2d(part[0]["path"])[0]
                    lift = np.array([[*home[:2], self.rth_z], [p0[0], p0[1], self.rth_z]])
                    path = np.vstack([lift, np.atleast_2d(part[0]["path"])])
                    part = [{**part[0], "path": path}, *part[1:]]
                fleet.append(_ser(part))
            starts = [(0.0, h) for h in self.homes]
            fleet, sep = deconflict(fleet, starts, None, self._fleet(air))
            meta.update(phase="survey", legs=fleet[0], fleet=fleet, drones=self.n,
                        separation=sep)  # fmt: skip
            return ScanPlan("drone", (), meta)
        return self._detail(box, air, meta)

    def _fleet(self, air: Airframe) -> Fleet:
        return Fleet(air, self.homes, self.rth_z, float(self.cfg.get("separation_m", 2.0)))

    def _separate(self, fleet: list[list[dict[str, Any]]], survey: list[dict[str, Any]],
                  used: list[float], exits: list[Any], air: Airframe) -> tuple[list, dict]:  # fmt: skip
        """Round 1 holds: each drone starts where and when its own survey ended."""
        starts = []
        for k in range(self.n):
            own = [o for o in survey if o.get("drone", 0) == k]
            starts.append((used[k], np.asarray(own[-1]["c_est"]) if own else self.homes[k]))
        return deconflict(fleet, starts, exits, self._fleet(air))

    def _hold(self, fleet: list[list[dict[str, Any]]], survey: list[dict[str, Any]],
              used: list[float], box: Box, air: Airframe) -> tuple[list, list, dict, int]:  # fmt: skip
        """Exits, separation holds, and a battery check on the held plan: a drone whose held
        plan lands past the usable pack drops the last 5 % of its tour and the fleet is
        re-planned. Returns the held fleet, exits, the separation report and the trims."""
        trims = 0
        usable = (1 - float(self.cfg["reserve"])) * float(self.cfg["endurance_s"])
        usable *= int(self.cfg["sorties"])
        while True:
            exits = []
            for k, legs in enumerate(fleet):
                own = [o for o in survey if o.get("drone", 0) == k] or survey
                end = (np.atleast_2d(legs[-1]["path"])[-1] if legs
                       else np.asarray(own[-1]["c_est"]))  # fmt: skip
                via = _exit(end, box, self.scene, air, self.rth_z) if survey else None
                exits.append(None if via is None else via.tolist())
            held, sep = self._separate(fleet, survey, used, exits, air)
            over = [k for k, e in enumerate(sep["end_s"]) if e > usable and fleet[k]]
            if not over:
                return held, exits, sep, trims
            for k in over:
                fleet[k] = fleet[k][: len(fleet[k]) - max(1, len(fleet[k]) // 20)]
                trims += 1

    def _ladder(self) -> list[tuple[float, int]]:
        """(target spacing, views) to try, base first, then denser."""
        base = float(self.cfg["target_spacing_m"])
        tries = [(base, int(self.cfg["views"]))]
        if self.cfg.get("densify", True):
            steps = [(0.7, 1), (0.6, 1), (0.5, 1), (0.5, 2), (0.5, 3), (0.4, 2), (0.4, 3)]
            tries += [(base * f, v) for f, v in steps]
        return tries

    def _usable(self, residual: Path) -> float:
        """Mission seconds the detail round may use: the usable pack, or with the drone floor
        (Spot planned this volume alone) only until Spot's planned return. Filling the pack
        there cost 9-14 min for 4-8 pp (truck cap, air compressor at bbaa67a), and the time to
        full scan is scored too."""
        pack = float(self.cfg["endurance_s"])
        usable = (1 - float(self.cfg["reserve"])) * pack * int(self.cfg["sorties"])
        spot_s = json.loads(residual.read_text()).get("est_s") if residual.is_file() else None
        if self.fleet is not None and self.fleet.get("ground_solo") and spot_s:
            usable = min(usable, float(spot_s))
        return usable

    def _detail(self, box: Box, air: Airframe, meta: dict[str, Any]) -> ScanPlan:
        """Round 1: captures on the residual, densified while one battery allows."""
        survey = load_round(self.pub / "obs", 0)
        cp, co = coarse_map(survey, self.scene, box)
        residual = self.pub / "ground" / "residual.json"
        rows = (
            np.array(json.loads(residual.read_text())["faces"], float)
            if residual.is_file()
            else None
        )
        kp, _ = coarse_map(survey, self.scene, box, pad_m=4.0)
        g = self.env.grid
        free = FreeSpace(self.env.clearance.reshape(g.shape), np.asarray(g.origin_m), g.pitch_m,
                         PointIndex(kp))  # fmt: skip
        keep = Keepout(PointIndex(kp), self.scene, air, free)  # v2: stay in seen-empty space
        st_path = self.pub / "scan_targets.json"
        scan_targets = json.loads(st_path.read_text()) if st_path.is_file() else None
        usable = self._usable(residual)
        used = [max((o["t_s"] for o in survey if o.get("drone", 0) == k), default=0.0)
                for k in range(self.n)]  # fmt: skip
        # Densify while the batteries allow: try the configured spacing first, then denser
        # target grids and second views; keep the densest plan that fits uncut on every drone
        # (a cut plan drops the tail of a tour, i.e. whole areas, so it is only the fallback).
        tries = self._ladder()
        best = None
        area = None  # drone target area, m2, estimated at the base spacing (truth-free)
        cap = float(self.cfg.get("max_captures_per_m2", math.inf))
        for spacing, views in tries:
            full = surface_targets(cp, co, spacing)
            surface = overhead_targets(full, air)
            if rows is not None:
                surface = residual_targets(surface, rows)
            if air.role == "overhead":
                surface = anchor_targets(full, surface)  # FU-4: >= 10 % on the shared band
            if area is None:
                area = max(len(surface[0]), 1) * spacing**2
            elif len(surface[0]) * views > min(self.max_captures, cap * area):
                # Memory caps it too (``max_captures``): localize holds every capture of a round.
                # Densifying past this only re-shoots the same small surface: the evaluator
                # found 123 captures/m2 of object on the 0.9 m small part (-1.8 pp at 3 mm).
                break
            fleet, cuts, dropped, n_targets = [], 0, 0, 0
            for k, (idx, start) in enumerate(partition(surface[0], self.n, box)):
                mine = (surface[0][idx], surface[1][idx])
                go = start if self.n > 1 and len(start) else None
                home, budget = self.homes[k] + [0.0, 0.0, 1.0], usable - used[k]
                planned, drop = capture_legs(mine, keep, views, selected=True, start=go)
                if best is None and budget_cut(planned, replace(air, budget_s=budget), home)[1]:
                    # Over one battery even at the base spacing: keep the highest-value
                    # targets (scan_targets value, truth-free), not whatever the tour reaches.
                    mine, _ = value_cut(mine, target_values(mine[0], scan_targets), air, home,
                                        budget)  # fmt: skip
                    planned, drop = capture_legs(mine, keep, views, selected=True, start=go)
                legs, cut = budget_cut(planned, replace(air, budget_s=budget), home)
                fleet.append(legs)
                cuts, dropped, n_targets = cuts + cut, dropped + drop, n_targets + len(mine[0])
            if best is None or not cuts:
                best = (fleet, cuts, dropped, n_targets, spacing, views)
            if cuts:
                break
        assert best is not None
        fleet, cut, dropped, n_targets, spacing, views = best
        ground_faces = 0 if rows is None else len(rows)
        fleet, exits, sep, trims = self._hold(fleet, survey, used, box, air)
        cut += trims
        meta.update(
            drone_area_m2=area, phase="detail", final=True, legs=_ser(fleet[0]), fleet=[_ser(f) for f in fleet],
            exit=exits[0], exits=exits, drones=self.n, survey_s=used, budget_s=usable,
            coarse_points=len(cp), targets=n_targets, dropped_targets=dropped,
            budget_cut=cut, ground_residual_faces=ground_faces, target_spacing_m=spacing,
            views=views, separation=sep, exit_waits=sep["exit_wait_s"],
            exit_not_before_s=sep["exit_not_before_s"],
        )  # fmt: skip
        return ScanPlan("drone", (), meta)

    def _captures(self) -> list[dict[str, Any]]:
        lo = int(self.cfg["min_capture_points"])
        return [o for o in load_round(self.pub / "obs", 1) if o["kind"] == "scan"
                and o["points"] >= lo]  # fmt: skip

    def localize(self, _obs: Path) -> tuple[list[PoseEstimate], dict[str, str]]:
        caps = self._captures()
        if not caps:
            return [], {}
        sc = self.cfg["scanner"]
        name = self.cfg["registration"]
        width = 2 * sc["range_opt_m"] * math.tan(sc["fov_v_rad"] / 2)
        params = replace(REGISTRATION[name], standoff_m=sc["range_opt_m"], overlap_m=0.5 * width)
        rot, cen, report = [], [], {}
        groups = sorted({o.get("drone", 0) for o in caps})
        caps = [o for k in groups for o in caps if o.get("drone", 0) == k]
        for k in groups:  # each airframe has its own odometry chain
            r_k, c_k, rep = register([o for o in caps if o.get("drone", 0) == k], params)
            rot, cen, report[f"drone-{k + 1}"] = rot + r_k, cen + c_k, rep
        out = []
        for o, r, c in zip(caps, rot, cen, strict=True):
            m = np.eye(4)
            m[:3, :3], m[:3, 3] = r, c
            q = {"fixed": float("navcam" in o["fixes"])}
            out.append(PoseEstimate(sc["product"], tuple(map(tuple, m.tolist())), name, q,
                                    o["scan"]))  # fmt: skip
        (self.pub / "registration.json").write_text(json.dumps(report, default=float) + "\n")
        return out, {}

    def _kept(self, fuser: Fuser, box: Box, loc: np.ndarray, m: np.ndarray) -> tuple[Any, Any]:
        """Mask of capture points kept (envelope crop, search box, 4-sigma map band) and their
        sigmas. Sensor-frame points `loc`, estimated pose `m`."""
        sc = self.cfg["scanner"]
        w = loc @ m[:3, :3].T + m[:3, 3]
        idx = np.rint((w - fuser.origin) / fuser.pitch).astype(np.int64)
        keep = np.all((idx >= 0) & (idx < fuser.shape), axis=1) & box.contains(w, 0.3)
        keep[keep] = fuser.crop[idx[keep, 0], idx[keep, 1], idx[keep, 2]]
        t = np.linalg.norm(loc, axis=1)
        sigma = drone_sigma(t, sc["noise_m"], sc["range_opt_m"], sc["scale_sigma"])
        if keep.any():
            band = fuser.p.floor_m + fuser.p.band_sigmas * sigma[keep]
            keep[keep] = self.scene.distance(w[keep]) > band
        return keep, sigma

    def _drone_returns(
        self, poses: list[PoseEstimate], box: Box, limit: int | None = None
    ) -> Iterator[Returns]:
        """World points from each registered capture, kept like the ground Fuser keeps them:
        inside the open envelope (dilated one cell) and the search box, and farther from the map
        than 8 mm + 4 sigma (sigma includes the registration prior, so floor seen through a
        few-mm pose error is not kept as object). With `limit`, a 1-in-64 pilot estimates the
        kept count and every capture is thinned by the same random fraction to fit it."""
        fuser = Fuser(self.hangar, self.env)
        by_scan = {o["scan"]: o for o in self._captures()}
        rng = np.random.default_rng(7)
        frac = 1.0
        if limit is not None:
            est = 0
            for p in poses:
                loc = by_scan[p.scan]["points_local"][::64].astype(np.float64)
                est += 64 * int(self._kept(fuser, box, loc, p.matrix)[0].sum())
            frac = min(1.0, 0.95 * limit / max(est, 1))
            self.sampling = {"drone_limit": limit, "drone_estimate": est, "drone_fraction": frac}
        left = limit if limit is not None else None
        for p in poses:
            raw = by_scan[p.scan]["points_local"]
            sel = np.arange(len(raw)) if frac >= 1 else np.flatnonzero(rng.random(len(raw)) < frac)
            loc = raw[sel].astype(np.float64)
            m = p.matrix
            keep, sigma = self._kept(fuser, box, loc, m)
            ray = sel[keep]
            if left is not None:
                ray = ray[:left]
                keep[np.flatnonzero(keep)[len(ray) :]] = False
                left -= len(ray)
            if not keep.any():
                continue
            loc, sigma = loc[keep], sigma[keep]
            w = loc @ m[:3, :3].T + m[:3, 3]
            t = np.linalg.norm(loc, axis=1)
            normals = -(loc / t[:, None]) @ m[:3, :3].T
            yield Returns(w, sigma, normals, 1, 1, int(p.scan or 0), ray.astype(np.uint32))

    def fuse(self, poses: list[PoseEstimate], result: Path) -> dict[str, Any]:
        gpub = self.pub / "ground"
        ground = GroundStage(gpub, self.hangar, Envelope.load(gpub), self.options)
        gposes, _ = load_poses(gpub / "poses.json")
        box = search_box(self.env)

        def batches() -> Iterator[Returns]:
            # Ground keeps at most 90 % of the point budget; the drones get what it leaves, so
            # the merge never overflows (two Spirits on the 787 did).
            used = 0
            for batch in ground.returns(gposes, MAX_POINTS * 9 // 10):
                used += len(batch.xyz)
                yield batch
            if box is not None:
                yield from self._drone_returns(poses, box, MAX_POINTS - used)

        voxel = float(self.options.get("fuse", {}).get("voxel_m", 0.0015))
        return merge_stages(
            batches(),
            [f"ground:{ground.product}", f"drone:{self.cfg['scanner']['product']}"],
            result,
            registration={
                "ground_sampling": ground.sampling,
                "drone_sampling": self.sampling,
                "drone": self.cfg["registration"],
                "drone_captures": len(poses),
            },  # fmt: skip
            voxel_m=voxel,
        )
