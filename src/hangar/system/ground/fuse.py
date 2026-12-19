"""Turn windowed scans plus resected poses into one object-only PLY in the world frame.

A return is kept when it is measured (never inferred), lies clear of every mapped surface by
a range-dependent band, and falls inside the dilated search cells of the envelope. Each
point keeps its station index; `rays.u64` keeps its ray index within that scan.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.artifacts.envelope import Envelope
from hangar.artifacts.ply import VERTEX, header
from hangar.artifacts.scans import GroundScan
from hangar.kernel.raycast import MeshScene
from hangar.system.ground.localize import fiducial_layout, resect
from hangar.system.ground.plan import dilate, search_mask

BATCH = 2_000_000


def scan_directions(
    meta: dict[str, Any], start: int, stop: int, index: NDArray[np.integer] | None = None
) -> NDArray[np.float32]:
    """Row-major (elevation rows, azimuth columns) bin centres in the scanner frame, for rays
    start..stop, or only rays start + index. Trig runs once per row and column, then gathers."""
    lo, _, el_lo, _ = (math.radians(a) for a in meta["window_deg"])
    step, cols = meta["step_rad"], meta["cols"]
    i = np.arange(start, stop) if index is None else start + np.asarray(index, np.int64)
    out = np.empty((len(i), 3), np.float32)
    if not len(i):
        return out
    row, col = np.divmod(i, cols)
    r0 = int(row.min())
    row -= r0
    el = el_lo + (np.arange(r0, r0 + int(row.max()) + 1) + 0.5) * step
    az = lo + (np.arange(cols) + 0.5) * step
    ce = np.cos(el)[row]
    out[:, 0] = ce * np.cos(az)[col]
    out[:, 1] = ce * np.sin(az)[col]
    out[:, 2] = np.sin(el)[row]
    return out


def fuse(map_scene: MeshScene, env: Envelope, obs: Path, out: Path) -> dict[str, Any]:
    surveyed, _ = fiducial_layout()
    occ = dilate(search_mask(env))
    g = env.grid
    origin = np.asarray(g.origin_m)
    shape = np.array(g.shape)
    names = sorted(
        (p for p in obs.iterdir() if p.is_dir()), key=lambda p: int(p.name.split("-")[1])
    )
    out.mkdir(parents=True, exist_ok=True)
    stations = []
    count = 0
    with (out / "cloud.ply").open("wb") as cloud, (out / "rays.u64").open("wb") as rays:
        cloud.write(header(0))
        for sensor, folder in enumerate(names):
            meta = GroundScan.load(folder).metadata()
            with np.load(folder / "targets.npz") as t:
                pose, why = resect(t["ids"], t["local"], surveyed)
            if pose is None:
                stations.append(dict(name=folder.name, rejected=why))
                continue
            ranges = np.fromfile(folder / "range.f32", dtype="<f4")
            before = count
            for s in range(0, len(ranges), BATCH):
                r = ranges[s : s + BATCH]
                valid = np.flatnonzero(np.isfinite(r))
                if not len(valid):
                    continue
                d = scan_directions(meta, s, s + len(r))[valid] @ pose.rotation.T
                xyz = pose.origin + d * r[valid, None]
                k = np.floor((xyz - origin + g.pitch_m / 2) / g.pitch_m).astype(np.int64)
                inside = np.all((k >= 0) & (k < shape), axis=1)
                keep = np.zeros(len(xyz), bool)
                keep[inside] = occ[tuple(k[inside].T)]
                idx = np.flatnonzero(keep)
                if not len(idx):
                    continue
                band = 0.008 + 0.0003 * r[valid[idx]]
                clear = map_scene.distance(xyz[idx]) > band
                idx = idx[clear]
                v = np.empty(len(idx), dtype=VERTEX)
                v["xyz"] = xyz[idx]
                v["sensor"] = sensor
                v.tofile(cloud)
                (s + valid[idx]).astype("<u8").tofile(rays)
                count += len(idx)
            stations.append(
                dict(
                    name=folder.name,
                    points=count - before,
                    origin_m=pose.origin.tolist(),
                    rotation=pose.rotation.tolist(),
                    fit_rms_sigma=pose.fit_rms_sigma,
                    check_max_sigma=pose.check_max_sigma,
                    targets=pose.targets,
                )
            )
        cloud.seek(0)
        cloud.write(header(count))
    report = dict(points=count, stations=stations, frame="world_m",
                  rejected=sum("rejected" in s for s in stations))  # fmt: skip
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    return report
