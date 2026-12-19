"""Path evaluator (Evaluation side, D25: may read truth). Grades what each robot did in a run.

Reads a run's trajectory (``motion.json``, hsc.motion/1), its fused cloud (``cloud.ply`` with
the ``platform`` provenance field: 0 ground, 1 drone) and the placed object mesh. Answers, per
robot: how far and how high it moved, how much of its time went to scanning, how close its
views were to the surface, how much its tour wastes against a lower bound, and how many points
of 3 mm coverage the run would lose without it. Flags turn those into a verdict a person can
act on (``robot not needed``, ``climb-heavy``, ``oversampled`` ...). Nothing here feeds back
into System.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import open3d as o3d
import trimesh
from numpy.typing import NDArray

from hangar.judge.cloud.score import score_with_distances

F = NDArray[np.float64]

SCHEMA = "hsc.path_eval/1"


@dataclass(frozen=True)
class Limits:
    """Flag thresholds. Engineering judgement, not challenge rules; tune with evidence."""

    min_gain_pp: float = 2.0
    """A robot that adds less 3 mm coverage than this (percentage points) is not needed."""
    climb_share: float = 0.35
    """Drone: vertical travel above this share of its path is climb-heavy."""
    spike_m: float = 3.0
    """Drone: a vertical run longer than this near the object counts as a spike."""
    over_top_m: float = 6.0
    """Drone: flying higher than this above the object's top, near it, is wasted altitude."""
    captures_per_m2: float = 40.0
    """Drone: more captures than this per m² of object surface is oversampling."""
    tour_ratio: float = 1.6
    """Tour length over the minimum spanning tree of its stops; above this the order wastes."""
    ground_range_m: float = 8.0
    """Ground: median station-to-surface range above this means far stations (sparse points)."""
    standoff_tol: float = 0.5
    """Drone: median capture standoff off the nominal by more than this share."""
    drone_standoff_m: float | None = 1.252
    """Drone scanner's nominal standoff (MotionCam-3D L sweet spot); None skips the check."""
    samples: int = 20_000
    seed: int = 7
    """Judge surface draw for the per-platform coverage."""


def _nearest(points: F, query: F) -> F:
    if not len(points) or not len(query):
        return np.full(len(query), np.inf)
    idx = o3d.core.nns.NearestNeighborSearch(
        o3d.core.Tensor.from_numpy(np.ascontiguousarray(points))
    )
    idx.knn_index()
    _, d2 = idx.knn_search(o3d.core.Tensor.from_numpy(np.ascontiguousarray(query, np.float64)), 1)
    return np.sqrt(d2.numpy().ravel())


def _mst_length(p: F) -> float:
    """Euclidean minimum spanning tree length (Prim, O(n^2)); a lower bound on any tour/2."""
    n = len(p)
    if n < 2:
        return 0.0
    best = np.linalg.norm(p - p[0], axis=1)
    used = np.zeros(n, bool)
    used[0] = True
    total = 0.0
    for _ in range(n - 1):
        cand = np.where(used, np.inf, best)
        j = int(np.argmin(cand))
        total += float(cand[j])
        used[j] = True
        best = np.minimum(best, np.linalg.norm(p - p[j], axis=1))
    return total


def _phase_time(samples: list[dict[str, Any]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for a, b in zip(samples[:-1], samples[1:], strict=True):
        out[a["phase"]] = out.get(a["phase"], 0.0) + float(b["t"]) - float(a["t"])
    return {k: round(v, 1) for k, v in out.items()}


def _spikes(p: F, near: NDArray[np.bool_], spike_m: float) -> int:
    """Vertical runs (consecutive samples moving mostly up or down) longer than spike_m that
    start or end near the object."""
    count, run, start = 0, 0.0, 0
    for i in range(len(p) - 1):
        d = p[i + 1] - p[i]
        vertical = abs(d[2]) > 2 * np.linalg.norm(d[:2]) and abs(d[2]) > 0.05
        if vertical and (run == 0 or np.sign(d[2]) == np.sign(run)):
            if run == 0:
                start = i
            run += d[2]
            continue
        if abs(run) > spike_m and (near[start] or near[i]):
            count += 1
        run = d[2] if vertical else 0.0
        start = i
    if abs(run) > spike_m and (near[start] or near[-1]):
        count += 1
    return count


def vehicle_metrics(v: dict[str, Any], surface: F, top_z: float, lim: Limits) -> dict[str, Any]:
    s = v["samples"]
    p = np.array([x["p"] for x in s], float)
    seg = np.diff(p, axis=0)
    horiz = float(np.linalg.norm(seg[:, :2], axis=1).sum())
    vert = float(np.abs(seg[:, 2]).sum())
    caps = np.array([c["p"] for c in v.get("captures", [])], float).reshape(-1, 3)
    out: dict[str, Any] = {
        "id": v["id"], "kind": v["kind"], "product": v.get("product"), "sensor": v.get("sensor"),
        "time_s": round(float(s[-1]["t"]) - float(s[0]["t"]), 1), "phase_s": _phase_time(s),
        "path_m": round(horiz + vert, 1), "horizontal_m": round(horiz, 1),
        "vertical_m": round(vert, 1), "captures": len(caps),
    }  # fmt: skip
    if len(caps):
        rng = _nearest(surface, caps)
        out["range_to_surface_m"] = {"median": round(float(np.median(rng)), 2),
                                     "p90": round(float(np.percentile(rng, 90)), 2)}  # fmt: skip
        mst = _mst_length(caps)
        tour = float(np.linalg.norm(np.diff(caps, axis=0), axis=1).sum())
        out["tour_m"] = round(tour, 1)
        out["tour_over_mst"] = round(tour / mst, 2) if mst > 0 else None
    if v["kind"] == "drone":
        d = _nearest(surface, p)
        near = d < 5.0
        out["max_over_top_m"] = round(float(p[near, 2].max() - top_z), 1) if near.any() else None
        out["climb_share"] = round(vert / max(horiz + vert, 1e-9), 2)
        out["spikes"] = _spikes(p, near, lim.spike_m)
    return out


def coverage_by_platform(
    mesh: trimesh.Trimesh, xyz: F, platform: NDArray[np.integer], samples: int, seed: int
) -> dict[str, Any]:
    """3 mm / 100 mm coverage of the union and of each platform alone, and each platform's
    marginal gain (union minus everything else), percentage points. Same surface draw."""
    _, face = trimesh.sample.sample_surface(mesh, samples, seed=seed)[:2]
    nz = mesh.face_normals[face][:, 2]
    facing = {"up": nz > 0.5, "side": np.abs(nz) <= 0.5, "down": nz < -0.5}
    dist: dict[str, F] = {}

    def cov(mask: NDArray[np.bool_], key: str) -> tuple[float, float]:
        pts = xyz[mask] if mask.any() else np.zeros((0, 3))
        if not len(pts):
            dist[key] = np.full(samples, np.inf)
            return 0.0, 0.0
        r, d = score_with_distances(mesh, pts, samples=samples, seed=seed, max_components=1)
        dist[key] = d
        return 100 * r["coverage_3mm"], 100 * r["coverage_100mm"]

    def by_facing(key: str) -> dict[str, float]:
        return {f: round(100 * float((dist[key][m] <= 0.003).mean()), 1) if m.any() else 0.0
                for f, m in facing.items()}  # fmt: skip

    all_ = np.ones(len(xyz), bool)
    u3, u100 = cov(all_, "union")
    out: dict[str, Any] = {
        "union_3mm": round(u3, 2), "union_100mm": round(u100, 2),
        "surface_share": {f: round(100 * float(m.mean()), 1) for f, m in facing.items()},
        "union_3mm_by_facing": by_facing("union"), "platforms": {},
    }  # fmt: skip
    names = {0: "ground", 1: "drone"}
    for k in sorted(set(int(x) for x in np.unique(platform))):
        alone3, alone100 = cov(platform == k, f"alone{k}")
        rest3, rest100 = cov(platform != k, f"rest{k}")
        out["platforms"][names.get(k, str(k))] = {
            "points": int((platform == k).sum()),
            "alone_3mm": round(alone3, 2), "alone_100mm": round(alone100, 2),
            "gain_3mm_pp": round(u3 - rest3, 2), "gain_100mm_pp": round(u100 - rest100, 2),
            "alone_3mm_by_facing": by_facing(f"alone{k}"),
        }  # fmt: skip
    return out


def object_facts(mesh: trimesh.Trimesh) -> dict[str, Any]:
    lo, hi = mesh.bounds
    size = hi - lo
    return {"area_m2": round(float(mesh.area), 3), "bbox_m": [lo.round(3).tolist(),
            hi.round(3).tolist()], "size_m": size.round(3).tolist()}  # fmt: skip


def _drone_flags(v: dict[str, Any], lim: Limits) -> list[str]:
    vid, out = v["id"], []
    if v["climb_share"] > lim.climb_share:
        out.append(f"{vid}: {100 * v['climb_share']:.0f} % of its path is vertical: climb-heavy")
    if v["spikes"]:
        out.append(f"{vid}: {v['spikes']} vertical spikes over {lim.spike_m:.0f} m near the object")
    top = v.get("max_over_top_m")
    if top is not None and top > lim.over_top_m:
        out.append(f"{vid}: climbs {top:.1f} m above the object's top near it")
    rng, nominal = v.get("range_to_surface_m"), lim.drone_standoff_m
    if nominal and rng and abs(rng["median"] - nominal) > lim.standoff_tol * nominal:
        out.append(f"{vid}: median standoff {rng['median']} m vs nominal {nominal} m")
    return out


def flags(vehicles: list[dict[str, Any]], cov: dict[str, Any] | None, obj: dict[str, Any],
          lim: Limits) -> list[str]:  # fmt: skip
    out = []
    for name, row in (cov or {}).get("platforms", {}).items():
        if row["gain_3mm_pp"] < lim.min_gain_pp:
            out.append(f"{name}: adds {row['gain_3mm_pp']:.1f} pp at 3 mm "
                       f"(< {lim.min_gain_pp}): not needed for this object")  # fmt: skip
    caps = sum(v["captures"] for v in vehicles if v["kind"] == "drone")
    per_m2 = caps / max(obj["area_m2"], 1e-9)
    if per_m2 > lim.captures_per_m2:
        out.append(f"drones: {caps} captures on {obj['area_m2']:.1f} m2 "
                   f"({per_m2:.0f}/m2 > {lim.captures_per_m2:.0f}): oversampled")  # fmt: skip
    for v in vehicles:
        if (v.get("tour_over_mst") or 0) > lim.tour_ratio:
            out.append(f"{v['id']}: capture tour {v['tour_over_mst']}x its spanning tree: "
                       "wasteful order")  # fmt: skip
        rng = v.get("range_to_surface_m")
        if v["kind"] == "drone":
            out += _drone_flags(v, lim)
        elif rng and rng["median"] > lim.ground_range_m:
            out.append(f"{v['id']}: median station range {rng['median']} m: far stations")
    return out


def evaluate(
    motion: dict[str, Any], mesh: trimesh.Trimesh,
    cloud: tuple[F, NDArray[np.integer]] | None, lim: Limits | None = None,
) -> dict[str, Any]:  # fmt: skip
    """Grade one run. ``cloud`` is (xyz, platform) from the fused PLY, or None to skip coverage."""
    lim = lim or Limits()
    surface = np.asarray(trimesh.sample.sample_surface(mesh, 20_000, seed=lim.seed)[0], float)
    top_z = float(mesh.bounds[1][2])
    vehicles = [
        vehicle_metrics(v, surface, top_z, lim) for v in motion["vehicles"] if len(v["samples"]) > 1
    ]  # fmt: skip  (a robot left home is not graded)
    cov = coverage_by_platform(mesh, *cloud, lim.samples, lim.seed) if cloud is not None else None
    obj = object_facts(mesh)
    return {
        "schema": SCHEMA,
        "object": obj,
        "mission_s": round(max((v["time_s"] for v in vehicles), default=0.0), 1),
        "vehicles": vehicles,
        "coverage": cov,
        "flags": flags(vehicles, cov, obj, lim),
        "limits": lim.__dict__,
    }


def _fmt(d: dict[str, float]) -> str:
    return "/".join(str(d[k]) for k in ("up", "side", "down"))


def markdown(r: dict[str, Any], title: str = "") -> str:
    lines = [f"## {title}" if title else "## Path evaluation", ""]
    o = r["object"]
    lines.append(
        f"Object {o['size_m']} m, {o['area_m2']} m2. Mission {r['mission_s'] / 60:.1f} min."
    )
    if r["coverage"]:
        c = r["coverage"]
        lines.append(f"Union 3 mm {c['union_3mm']} %, 100 mm {c['union_100mm']} %. "
                     f"Surface share up/side/down {_fmt(c['surface_share'])} %, union 3 mm by "
                     f"facing {_fmt(c['union_3mm_by_facing'])} %.")  # fmt: skip
        for name, row in c["platforms"].items():
            lines.append(f"- {name}: alone {row['alone_3mm']} % (up/side/down "
                         f"{_fmt(row['alone_3mm_by_facing'])}), adds {row['gain_3mm_pp']} pp at 3 mm")  # fmt: skip
    lines += ["", "| Robot | Time min | Path m | Vertical m | Captures | Range median m | Tour/MST | Spikes |",
              "|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for v in r["vehicles"]:
        rng = v.get("range_to_surface_m", {}).get("median", "")
        lines.append(f"| {v['id']} | {v['time_s'] / 60:.1f} | {v['path_m']} | {v['vertical_m']} | "
                     f"{v['captures']} | {rng} | {v.get('tour_over_mst', '')} | {v.get('spikes', '')} |")  # fmt: skip
    lines += ["", "Flags:" if r["flags"] else "Flags: none"]
    lines += [f"- {f}" for f in r["flags"]]
    return "\n".join(lines) + "\n"
