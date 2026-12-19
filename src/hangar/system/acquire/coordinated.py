"""Optional ground coverage policy and two-strip scheduling for the joint scan. All times are mission seconds."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import numpy as np

from hangar.artifacts.envelope import RULED_OUT
from hangar.artifacts.scans import PoseEstimate, ScanPlan
from hangar.system.acquire.deconflict import (
    Fleet,
    Track,
    _fly,  # pyright: ignore[reportPrivateUsage]
    _hold,  # pyright: ignore[reportPrivateUsage]
    deconflict,
    home_path,
)
from hangar.system.acquire.drone import SystemStage as DroneStage
from hangar.system.acquire.drone import homes, search_box
from hangar.system.acquire.ground import SystemStage as GroundBase
from hangar.system.experiments.aerial import Airframe, Box, local_transit
from hangar.system.ground import PlanParams, Platform, Scanner
from hangar.system.ground.plan import exposed_faces, search_mask


def sparse_margin(mask: np.ndarray, pitch: float, clearance: float, fraction: float) -> float:
    """Widen ground clearance for sparse vertical structures with potentially unseen stays."""
    cells = np.argwhere(mask)
    if not len(cells):
        return clearance
    size = np.ptp(cells, axis=0) + 1
    if size[2] <= max(size[:2]) or len(cells) >= 0.05 * np.prod(size):
        return clearance
    # Clearance also erodes the hangar perimeter. The pad is 4 m from both walls.
    # Leave 0.6 m for Spot and 0.4 m for the half-cell diagonal of the floor grid.
    return max(clearance, min(3.0, float(size[2] * pitch * fraction)))


def size_fleet(record: dict, drone: dict, box: Box) -> None:
    """Estimate a single pack before launch. Preserve explicit fleet overrides."""
    rule = record["rule"]
    if (
        record["drones"] != 2
        or not record["ground"]
        or "shares" not in record
        or rule["force_drones"] is not None
        or rule["force_ground"] is not None
    ):
        return
    air = Airframe(**drone["airframe"])
    # One perimeter survey, central pass, headland turns, travel to and from the pads.
    w, h = box.hi[:2] - box.lo[:2] + 6
    home = np.array(drone["home_m"][:2])
    span = np.linalg.norm(home - (box.lo[:2] + box.hi[:2]) / 2)
    survey = (2 * span + 2 * box.hi[2] + 3 * (w + h)) / air.speed_mps + 1.5 * (w + h)
    # Allow 75% extra area for obliques and registration overlap. Estimate
    # two views per dense tile, with 1 s per reposition at the nominal Spirit speed.
    area = record["shares"]["drone_need_m2"]
    tile = 0.4 * drone["target_spacing_m"]
    detail = 1.75 * area / tile**2 * 2 * (air.capture_s + 1.0)
    usable = drone["endurance_s"] * (1 - drone["reserve"])
    record["single_estimate_s"] = round(float(survey + detail), 1)
    record["usable_s"] = usable
    if survey + detail <= usable:
        record["drones"] = 1
        record["reasons"].append("one drone fits the estimated survey, detail and return")
    else:
        record["reasons"].append("split the estimated work across two packs")


class GroundStage(GroundBase):
    """Retain first-view priority when a sampled hull cannot support a repeat-view estimate."""

    def _fleet(
        self, plat: Platform, scanner: Scanner, params: PlanParams, drones: int
    ) -> PlanParams | None:
        if self.cfg.get("reserve_pads", False):
            pads = homes(self.drone["home_m"], drones)
            params = replace(params, landing_pads=tuple((x, y) for x, y, _ in pads))
        ratio = float(self.cfg.get("support_radius_fraction", 0))
        if not np.isfinite(ratio) or ratio < 0:
            raise ValueError("support_radius_fraction must be finite and nonnegative")
        if ratio > 0:
            mask = search_mask(self.env)
            pitch = self.env.grid.pitch_m
            if sparse_margin(mask, pitch, 0, ratio) > 0:
                cells = np.argwhere(mask)
                height = (np.ptp(cells[:, 2]) + 1) * pitch
                upper = cells[cells[:, 2] >= np.median(cells[:, 2])]
                centre = np.array(self.env.grid.origin_m[:2]) + pitch * np.median(
                    upper[:, :2], axis=0
                )
                disk = (float(centre[0]), float(centre[1]), float(height * ratio))
                extra = int(self.cfg.get("support_extra_stations", 0))
                if extra < 0:
                    raise ValueError("support_extra_stations must be nonnegative")
                params = replace(
                    params, exclusion_disk=disk, max_stations=params.max_stations + extra
                )
        margin = float(self.cfg.get("sparse_margin_fraction", 0.0))
        if margin > 0:
            clearance = sparse_margin(
                search_mask(self.env), self.env.grid.pitch_m, params.clearance_m, margin
            )
            params = replace(params, clearance_m=clearance)
        return self._select(plat, scanner, params, drones)

    def _select(
        self, plat: Platform, scanner: Scanner, params: PlanParams, drones: int
    ) -> PlanParams | None:
        compact = self.cfg.get("compact", False)
        if compact and (params.exclusion_disk or self._upright(params.ground_reach_m)):
            # On tall faces, a wider offset can keep the scanner elevation in range.
            compact = False
            params = replace(params, fill=True, quality_max=0.8)
        if (params.fill or compact) and self.cfg.get("first_views_if_sampled", False):
            centres, _ = exposed_faces(self.env, search_mask(self.env))
            if len(centres) > params.target_samples:
                compact = False
                penalty = float(self.cfg.get("sampled_stop_penalty_s", 0))
                limit = int(self.cfg.get("sampled_max_stations", params.max_stations))
                if not np.isfinite(penalty) or penalty < 0 or limit < 1:
                    raise ValueError("Expected nonnegative finite stop penalty and positive limit")
                params = replace(
                    params,
                    fill=False,
                    stop_penalty_s=penalty,
                    max_stations=min(params.max_stations, limit),
                )
        selected = super()._fleet(plat, scanner, params, drones)
        if selected and self.cfg.get("size_fleet", False):
            self._size_fleet()
        if selected and compact:
            return replace(selected, compact=True)
        return selected

    def _upright(self, reach_m: float) -> bool:
        """Tall, narrow survey volumes benefit from oblique repeat views."""
        cells = np.argwhere(search_mask(self.env))
        if not len(cells):
            return False
        width, depth, height = (np.ptp(cells, axis=0) + 1) * self.env.grid.pitch_m
        return bool(height > max(reach_m, width, depth))

    def _size_fleet(self) -> None:
        path = self.pub / "fleet.json"
        decision = json.loads(path.read_text())
        box = search_box(self.env)
        if box is not None:
            size_fleet(decision, self.drone, box)
            path.write_text(json.dumps(decision, indent=1) + "\n")


def closest(a: Track, b: Track) -> float:
    """Minimum centre distance on both linear tracks, including waits and parked ends."""
    times = np.union1d(a.t, b.t)
    rel = a.at(times) - b.at(times)
    if len(rel) == 1:
        return float(np.linalg.norm(rel[0]))
    # Each interval is a line segment in relative coordinates. Project the origin onto it.
    step = np.diff(rel, axis=0)
    scale = np.maximum((step * step).sum(axis=1), 1e-24)
    u = np.clip(-(rel[:-1] * step).sum(axis=1) / scale, 0, 1)
    return float(np.linalg.norm(rel[:-1] + u[:, None] * step, axis=1).min())


def direct(legs: list[dict], start: tuple[float, np.ndarray], via: Any, f: Fleet, k: int) -> Track:
    """Nominal uninterrupted strip through landing, using the scheduler's leg model."""
    tr = Track([start[0]], [start[1]])
    for leg in legs:
        _fly(tr, np.asarray(leg["path"], float), f.air)
        tr.add(_hold(leg["action"], f.air), tr.p[-1])
    _fly(tr, home_path(tr.p[-1], f.homes[k], via, f.rth_z), f.air)
    tr.add(1.0, f.homes[k])
    return tr


def stagger(
    tracks: list[Track], report: dict, f: Fleet, deadline: float
) -> tuple[int, float] | None:
    """Search one departure delay on either strip, keeping the earlier survey ends parked.

    Spend spare battery only to recover lost captures or resolve a conflict. Otherwise
    require no later landing and less aggregate time. No new waypoint or reversal is introduced.
    """
    ends = [t.t[-1] for t in tracks]
    incumbent = report["end_s"]
    restore = any(report["dropped"]) or any(report["unresolved"])
    for delay in np.arange(0.0, f.max_wait_s + f.step_s, f.step_s):
        if not restore and sum(ends) + delay >= sum(incumbent) - 0.1:
            break
        for k in sorted(range(2), key=ends.__getitem__):
            limit = deadline if restore else min(deadline, max(incumbent))
            if max(ends[k] + delay, ends[1 - k]) > limit:
                continue
            tr = tracks[k]
            later = Track([t + delay for t in tr.t], tr.p)
            if closest(later, tracks[1 - k]) >= f.sep_m:
                return k, float(delay)
    return None


def priority_swap(
    original: list[list[dict]],
    starts: list[tuple[float, np.ndarray]],
    via: list[Any],
    f: Fleet,
    incumbent: dict,
) -> tuple[list, dict, list] | None:
    """Give the second strip priority, keeping vehicles, pads and captures together."""
    if not any(incumbent["climbs"]) and not any(incumbent["unresolved"]):
        return None
    reverse_exits = via[::-1]
    candidate, report = deconflict(
        original[::-1], starts[::-1], reverse_exits, replace(f, homes=f.homes[::-1])
    )
    if any(report["unresolved"]) or any(report["dropped"]):
        return None
    if not any(incumbent["unresolved"]) and (
        max(report["end_s"]) > max(incumbent["end_s"])
        or sum(report["end_s"]) >= sum(incumbent["end_s"])
        or sum(report["climbs"]) > sum(incumbent["climbs"])
    ):
        return None
    for key in (
        "waits_s",
        "exit_wait_s",
        "unresolved",
        "climbs",
        "end_s",
        "exit_not_before_s",
        "dropped",
    ):
        report[key].reverse()
    report["priority_drone"] = 1
    return candidate[::-1], report, reverse_exits[::-1]


class SystemStage(DroneStage):
    """Try whole-strip timing before accepting greedy detail holds and climbs."""

    def plan(self, round_: int, poses: list[PoseEstimate]) -> ScanPlan | None:
        result = super().plan(round_, poses)
        if result is not None:
            result.meta["return_height_m"] = self.rth_z
        return result

    def _crossing(self, box: Box, air: Airframe) -> Airframe:
        """Use a low common crossing plane only over a clear map and envelope slab."""
        g = self.env.grid
        pitch = g.pitch_m
        radius = air.radius_m + air.margin_m
        pad = np.array(self.homes)[:, :2]
        lo = np.minimum(pad.min(0), box.lo[:2] - 3)
        hi = np.maximum(pad.max(0), box.hi[:2] + 3)
        # Keep hold traffic above both working strips. Single flights need no hold lane.
        work = local_transit(box, self.scene, air)
        z = work + (3 if self.n > 1 else 0)
        if work < box.hi[2] + radius or z >= self.rth_z:
            return air
        bounds = np.array([[*lo, work], [*hi, z]])
        ijk = np.rint((bounds + np.array([[-radius], [radius]]) - g.origin_m) / pitch).astype(int)
        if np.any(ijk[0] < 0) or np.any(ijk[1] >= g.shape):
            return air
        slab = tuple(slice(a, b + 1) for a, b in zip(*ijk, strict=True))
        if np.any(self.env.clearance.reshape(g.shape)[slab] != RULED_OUT):
            return air
        xy = np.mgrid[lo[0] : hi[0] + pitch : pitch, lo[1] : hi[1] + pitch : pitch].reshape(2, -1).T
        for height in np.linspace(work, z, 1 + int(np.ceil((z - work) / pitch))):
            pts = np.column_stack((xy, np.full(len(xy), height)))
            if np.any(self.scene.distance(pts) <= radius + pitch * np.sqrt(3) / 2):
                return air
        self.rth_z = z
        return replace(air, transit_z_m=work)

    def _air(self, box: Box) -> Airframe:
        if self.cfg.get("over_sparse_supports", False) and sparse_margin(
            search_mask(self.env), self.env.grid.pitch_m, 0, 1
        ):
            box = self._over(box)
        air = super()._air(box)
        if self.cfg.get("low_transit", False) and self.homes:
            self.rth_z = float(self.cfg["rth_z_m"])
            return self._crossing(box, air)
        return air

    def _separate(
        self,
        fleet: list[list[dict[str, Any]]],
        survey: list[dict[str, Any]],
        used: list[float],
        exits: list[Any],
        air: Airframe,
    ) -> tuple[list, dict]:
        # The survey scheduler protects each aircraft at its last survey position.
        # Detail requires the complete lidar map. Departing earlier can cross another
        # aircraft's unfinished survey, which is absent from the detail tracks.
        if self.n > 1:
            used = [float(np.ceil(max(used) * 100) / 100)] * self.n
        if not self.cfg.get("stagger_strips", False) or self.n != 2 or not all(fleet):
            return super()._separate(fleet, survey, used, exits, air)
        # The existing scheduler stamps legs in place and can change the exit on a high hold.
        original = [[dict(leg) for leg in legs] for legs in fleet]
        via = list(exits)
        held, report = super()._separate(fleet, survey, used, exits, air)
        if not any(
            any(report[key])
            for key in ("climbs", "dropped", "unresolved", "exit_wait_s", "waits_s")
        ):
            return held, report
        f = self._fleet(air)
        starts = []
        for k in range(2):
            own = [o for o in survey if o.get("drone", 0) == k]
            if not own:
                return held, report
            starts.append((used[k], np.asarray(own[-1]["c_est"], float)))
        tracks = [direct(original[k], starts[k], via[k], f, k) for k in range(2)]
        deadline = (1 - float(self.cfg["reserve"])) * float(self.cfg["endurance_s"])
        choice = stagger(tracks, report, f, deadline)
        if choice is None:
            swapped = priority_swap(original, starts, via, f, report)
            if swapped is not None and max(swapped[1]["end_s"]) <= deadline:
                held, report, exits[:] = swapped
            return held, report
        k, delay = choice
        starts[k] = (used[k] + delay, starts[k][1])
        candidate, alt = deconflict(original, starts, via, f)
        if any(
            any(alt[key]) for key in ("climbs", "dropped", "unresolved", "exit_wait_s", "waits_s")
        ):
            return held, report
        # not_before_s is absolute. Record the initial hover for consumers of relative time.
        candidate[k][0]["wait_s"] = delay
        alt["waits_s"][k] = delay
        alt["stagger_s"] = delay
        alt["stagger_drone"] = k
        exits[:] = via
        return candidate, alt
