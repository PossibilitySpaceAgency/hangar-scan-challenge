"""Plan fixed-TLS scans from the pass-1 envelope. Reads only the map, envelope, layout and poses.

Two rounds:
0. ``survey_plan``: every station measures its visible targets (no area scan), so System can
   resect each station before it points anything.
1. ``window_plan``: each resected station area-scans only the angular tiles that contain open
   envelope cells it can see past the map, at the coarsest catalog setting whose spacing at
   the window's farthest open cell is at most ``target_spacing_m``.

Open cells are CANDIDATE cells plus UNRESOLVED cells within ``near_candidate_m`` of one.
With no candidate at all, every UNRESOLVED cell is open (the envelope's recovery case).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts import CANDIDATE, UNRESOLVED, Envelope
from hangar.artifacts.scans import (
    PoseEstimate,
    ScanPlan,
    ScanRequest,
    ScanWindow,
    StationLayout,
    TlsSpec,
)
from hangar.catalog import load_sensors
from hangar.site import HangarMap
from hangar.system.localization import localize

NAME = "fixed-tls"


@dataclass(frozen=True)
class PlanParams:
    target_spacing_m: float = 0.0025
    """Largest acceptable grid spacing at the farthest open cell in a window."""
    tile_rad: float = float(np.deg2rad(1.0))
    margin_rad: float = float(np.deg2rad(0.25))
    """Added to each cell's angular radius: pose error and beam jitter."""
    near_candidate_m: float = 2.0
    min_range_m: float = 0.0
    """Extra standoff on top of the product's minimum range."""


def survey_plan(layout: StationLayout) -> ScanPlan:
    reqs = tuple(ScanRequest(s.id, s.product, (), True) for s in layout.stations)
    return ScanPlan(NAME, reqs, {"round": 0, "purpose": "target resection"})


def dilate(mask: NDArray[np.bool_], k: int) -> NDArray[np.bool_]:
    out = mask.copy()
    for axis in range(3):
        src = out.copy()
        for s in range(1, k + 1):
            n = mask.shape[axis]
            if s >= n:
                break
            lo = [slice(None)] * 3
            hi = [slice(None)] * 3
            lo[axis], hi[axis] = slice(0, n - s), slice(s, n)
            out[tuple(lo)] |= src[tuple(hi)]
            out[tuple(hi)] |= src[tuple(lo)]
    return out


def open_cells(env: Envelope, near_m: float) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    """Centres of open cells and the flat open mask."""
    shape = env.grid.shape
    cand = (env.survey == CANDIDATE).reshape(shape)
    unres = (env.survey == UNRESOLVED).reshape(shape)
    if cand.any():
        k = int(np.ceil(near_m / env.grid.pitch_m))
        mask = cand | (unres & dilate(cand, k))
    else:
        mask = unres
    flat = mask.reshape(-1)
    return env.grid.centres()[flat], flat


def _tiles(
    cells: NDArray[np.float64], spec: TlsSpec, tile: float
) -> tuple[NDArray[np.bool_], NDArray[np.float64], float]:
    """Mark (el, az) tiles touched by each cell's angular disc; per-tile max range.

    ``cells`` columns: azimuth, elevation, angular radius (rad), range (m)."""
    az, el, rad, r = cells.T
    n_az = int(np.ceil(2 * np.pi / tile))
    el0 = spec.el_min_rad
    n_el = int(np.ceil((spec.el_max_rad - el0) / tile))
    # Difference array over an azimuth strip three turns wide, folded afterwards.
    diff = np.zeros((n_el + 1, 3 * n_az + 1), np.int64)
    c0 = np.floor((az - rad + np.pi) / tile).astype(np.int64) + n_az
    c1 = np.floor((az + rad + np.pi) / tile).astype(np.int64) + n_az
    r0 = np.clip(np.floor((el - rad - el0) / tile).astype(np.int64), 0, n_el - 1)
    r1 = np.clip(np.floor((el + rad - el0) / tile).astype(np.int64), 0, n_el - 1)
    wide = (c1 - c0) >= n_az - 1
    c0[wide], c1[wide] = n_az, 2 * n_az - 1
    np.add.at(diff, (r0, c0), 1)
    np.add.at(diff, (r0, c1 + 1), -1)
    np.add.at(diff, (r1 + 1, c0), -1)
    np.add.at(diff, (r1 + 1, c1 + 1), 1)
    marks = diff.cumsum(0).cumsum(1)[:n_el, : 3 * n_az] > 0
    mark = marks[:, :n_az] | marks[:, n_az : 2 * n_az] | marks[:, 2 * n_az :]
    rmax = np.zeros((n_el, n_az))
    rc = np.clip(np.floor((el - el0) / tile).astype(np.int64), 0, n_el - 1)
    cc = np.floor((az + np.pi) / tile).astype(np.int64) % n_az
    np.maximum.at(rmax, (rc, cc), r + rad * r)
    return mark, rmax, float(r.max())


def _rectangles(mark: NDArray[np.bool_]) -> list[tuple[int, int, int, int]]:
    """Greedy cover of marked tiles by (row0, row1, col0, col1) rectangles, inclusive."""
    open_runs: dict[tuple[int, int], int] = {}
    rects: list[tuple[int, int, int, int]] = []
    n_el = mark.shape[0]
    for row in range(n_el + 1):
        runs: set[tuple[int, int]] = set()
        if row < n_el:
            m = np.concatenate(([False], mark[row], [False])).astype(np.int8)
            d = np.diff(m)
            runs = set(
                zip(np.flatnonzero(d == 1).tolist(), (np.flatnonzero(d == -1) - 1).tolist(),
                    strict=True)
            )  # fmt: skip
        for run in list(open_runs):
            if run not in runs:
                rects.append((open_runs.pop(run), row - 1, run[0], run[1]))
        for run in runs:
            open_runs.setdefault(run, row)
    return rects


def _setting(spec: TlsSpec, r: float, target: float) -> tuple[str, float]:
    by_step = sorted(spec.settings.items(), key=lambda kv: -kv[1])
    for name, step in by_step:
        if step * r <= target:
            return name, step
    return by_step[-1]


def specs_for(layout: StationLayout) -> dict[str, TlsSpec]:
    """Station id -> datasheet facts of its product, from config/sensors.toml."""
    rows = load_sensors()
    return {s.id: TlsSpec.from_catalog(rows[s.product]) for s in layout.stations}


class SystemStage:
    """System side of the fixed-TLS acquisition stage, as ``hangar.pipeline`` drives it."""

    config_name = "stations.json"

    def __init__(self, public: Path, hangar: HangarMap, env: Envelope, options: dict[str, Any]):
        self.layout = StationLayout.load(public / self.config_name)
        self.specs = specs_for(self.layout)
        self.params = PlanParams(**options.get("plan", {}))
        self.scene = hangar.scene()
        self.cells, _ = open_cells(env, self.params.near_candidate_m)
        self.radius = env.grid.pitch_m * np.sqrt(3) / 2

    def plan(self, round_: int, poses: list[PoseEstimate]) -> ScanPlan | None:
        if round_ == 0:
            return survey_plan(self.layout)
        if round_ == 1:
            return self.window_plan(poses)
        return None

    def localize(self, obs: Path) -> tuple[list[PoseEstimate], dict[str, str]]:
        return localize(self.layout, obs)

    def _visible(self, pose: PoseEstimate) -> NDArray[np.float64]:
        """Open cells the station can see past the map: (k, 4) az, el, angular radius, range."""
        p, spec, t = self.params, self.specs[pose.sensor_id], pose.matrix
        v = self.cells - t[:3, 3]
        r = np.linalg.norm(v, axis=1)
        keep = (r > spec.range_min_m + p.min_range_m + self.radius) & (r < spec.range_max_m)
        v, r = v[keep], r[keep]
        if len(r):
            hit = self.scene.cast(np.broadcast_to(t[:3, 3], v.shape), v / r[:, None]).t
            v, r = v[hit >= r - self.radius], r[hit >= r - self.radius]
        local = v @ t[:3, :3]
        az = np.arctan2(local[:, 1], local[:, 0])
        el = np.arcsin(np.clip(local[:, 2] / np.maximum(r, 1e-9), -1, 1))
        rad = np.arcsin(np.clip(self.radius / np.maximum(r, 1e-9), 0, 1)) + p.margin_rad
        inside = (el + rad >= spec.el_min_rad) & (el - rad <= spec.el_max_rad)
        return np.column_stack((az, el, rad, r))[inside]

    def window_plan(self, poses: list[PoseEstimate]) -> ScanPlan:
        p = self.params
        reqs: list[ScanRequest] = []
        stats: dict[str, dict[str, float]] = {}
        for pose in poses:
            spec = self.specs[pose.sensor_id]
            cells = self._visible(pose)
            if not len(cells):
                stats[pose.sensor_id] = {"open_cells_seen": 0}
                continue
            mark, rmax, rall = _tiles(cells, spec, p.tile_rad)
            windows = []
            for r0, r1, c0, c1 in _rectangles(mark):
                far = float(rmax[r0 : r1 + 1, c0 : c1 + 1].max()) or rall
                name, step = _setting(spec, far, p.target_spacing_m)
                el_lo = spec.el_min_rad + r0 * p.tile_rad
                el_hi = min(spec.el_max_rad, spec.el_min_rad + (r1 + 1) * p.tile_rad)
                az_lo, az_hi = -np.pi + c0 * p.tile_rad, -np.pi + (c1 + 1) * p.tile_rad
                windows.append(ScanWindow(az_lo, az_hi, el_lo, el_hi, step, name))
            reqs.append(ScanRequest(pose.sensor_id, spec.product, tuple(windows)))
            stats[pose.sensor_id] = {
                "open_cells_seen": len(cells),
                "windows": len(windows),
                "rays": sum(w.count for w in windows),
                "max_range_m": round(rall, 1),
            }
        meta = {"round": 1, "params": asdict(p), "open_cells": len(self.cells), "stations": stats}
        return ScanPlan(NAME, tuple(reqs), meta)
