"""Truth-free boundary patches, gaps and planner access hints in hangar map metres."""

import json
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from hangar.artifacts import Envelope, Installation
from hangar.artifacts.envelope import CANDIDATE, EXCLUDED, RULED_OUT, UNRESOLVED
from hangar.kernel.coverage.oriented import surface_views
from hangar.site import HangarMap
from hangar.system.envelope.carve.carve import components

from .reach import PARAMS as REACH_PARAMS
from .reach import add_reach

PATCH_BIN_M = 2.0
STANDOFF_M = 2.5
GROUND_REACH_Z_M = 2.5
"""Highest patch a ground robot's sensor mast reaches without a lift (assumed)."""
GAP_TILE_M = 8.0
"""Gaps are cut into tiles of this size so that no gap spans the hall (E-7)."""
FACES = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]])


def neighbours(cls: np.ndarray, shape: tuple[int, ...]) -> list[np.ndarray]:
    """Class of the face neighbour in each of the 6 directions (EXCLUDED off-grid)."""
    c = cls.reshape(shape)
    out = []
    for f in FACES:
        n = np.full_like(c, EXCLUDED)
        src = [slice(None)] * 3
        dst = [slice(None)] * 3
        for a in range(3):
            if f[a] == 1:
                dst[a], src[a] = slice(0, -1), slice(1, None)
            elif f[a] == -1:
                dst[a], src[a] = slice(1, None), slice(0, -1)
        n[tuple(dst)] = c[tuple(src)]
        out.append(n.ravel())
    return out


def access(z: float, normal: np.ndarray) -> str:
    """Which platform class can put a sensor in front of the patch (hint, not a plan)."""
    if normal[2] < -0.5:
        return "under"  # look up from below: low ground sensor
    if normal[2] > 0.5:
        return "overhead"  # look down from above: drone or roof
    return "ground" if z <= GROUND_REACH_Z_M else "elevated"  # lift, mast or drone


def patches(env: Envelope, cand: np.ndarray, nb: list[np.ndarray]) -> list[dict]:
    """Candidate boundary faces grouped by (2 m bin, face direction)."""
    g = env.grid
    centres = g.centres()
    out = []
    for d, f in enumerate(FACES):
        for kind, other in (("known_empty", RULED_OUT), ("unknown", UNRESOLVED)):
            idx = np.flatnonzero(cand & (nb[d] == other))
            if not len(idx):
                continue
            pos = centres[idx] + f * g.pitch_m / 2
            keys = np.floor(pos / PATCH_BIN_M).astype(int)
            _, groups, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
            sums = np.zeros((len(counts), 3))
            np.add.at(sums, groups.ravel(), pos)
            for centre, count in zip(sums / counts[:, None], counts, strict=True):
                out.append(
                    {
                        "centroid_m": centre.round(2).tolist(),
                        "normal": f.tolist(),
                        "area_m2": round(float(count * g.pitch_m**2), 2),
                        "faces_toward": kind,
                    }
                )
    return out


def split_gaps(env: Envelope, nb: list[np.ndarray]) -> list[dict]:
    """Unresolved space next to the candidate, cut into GAP_TILE_M tiles and ranked.

    Only components that touch a candidate face count. Each component is cut at tile
    borders, so a shadow joined to static blind space along a wall stays local. Pieces are
    ranked by contact area with candidate (where the object may continue), then volume.
    """
    g = env.grid
    centres = g.centres()
    unres = env.cls == UNRESOLVED
    contact = unres * np.sum([nb[d] == CANDIDATE for d in range(6)], 0)
    lab = components(unres.reshape(g.shape)).ravel()
    keep = np.isin(lab, np.unique(lab[contact > 0])) & unres
    idx = np.flatnonzero(keep)
    if not len(idx):
        return []
    tile = np.floor(centres[idx] / GAP_TILE_M).astype(np.int64)
    keys = np.column_stack([lab[idx], tile])
    _, piece = np.unique(keys, axis=0, return_inverse=True)
    piece = piece.ravel()
    gaps = []
    for k in range(int(piece.max()) + 1):
        m = idx[piece == k]
        gap = centres[m]
        gaps.append({
            "volume_m3": round(float(len(m) * g.pitch_m**3), 2),
            "contact_m2": round(float(contact[m].sum() * g.pitch_m**2), 2),
            "centroid_m": gap.mean(0).round(2).tolist(),
            "bbox_min_m": (gap.min(0) - g.pitch_m / 2).round(2).tolist(),
            "bbox_max_m": (gap.max(0) + g.pitch_m / 2).round(2).tolist(),
            "access": "ground" if gap[:, 2].min() <= GROUND_REACH_Z_M else "overhead",
        })  # fmt: skip
    gaps.sort(key=lambda x: (-x["contact_m2"], -x["volume_m3"]))
    for i, gp in enumerate(gaps):
        gp["rank"] = i
    return gaps


def write_targets(run: Path, env: Envelope, inst: Installation, hangar: HangarMap) -> None:
    """Write hsc.scan_targets/1 next to the public envelope."""
    env = replace(env, cls=env.survey, regions=env.survey_bounds)
    g = env.grid
    nb = neighbours(env.cls, g.shape)
    cand = env.cls == CANDIDATE
    ps = patches(env, cand, nb)
    pts = np.array([p["centroid_m"] for p in ps]) if ps else np.zeros((0, 3))
    nrm = np.array([p["normal"] for p in ps], float) if ps else np.zeros((0, 3))
    scene = hangar.scene()
    sv = surface_views(inst.kernel_cameras(), scene, pts, nrm) if ps else None
    hints = pts + nrm * STANDOFF_M
    clearance = scene.distance(hints) if ps else np.empty(0)
    for i, p in enumerate(ps):
        c, n = np.array(p["centroid_m"]), np.array(p["normal"], float)
        vp = hints[i]
        q = np.floor((vp - np.array(g.origin_m)) / g.pitch_m + 0.5).astype(int)
        inside = bool(np.all((q >= 0) & (q < np.array(g.shape))))
        vp_cls = int(env.clearance[np.ravel_multi_index(tuple(q), g.shape)]) if inside else EXCLUDED
        views = int(sv.views[i]) if sv is not None else 0
        p.update({
            "camera_views": views,
            "uncertainty": "high" if p["faces_toward"] == "unknown" or views < 2 else "low",
            "access": access(float(c[2]), n),
            "viewpoint_hint_m": vp.round(2).tolist(),
            "viewpoint_free": bool(vp_cls == RULED_OUT and clearance[i] > 0.5),
        })  # fmt: skip
        p["priority"] = round(p["area_m2"] * (2.0 if p["uncertainty"] == "high" else 1.0), 2)
    ps.sort(key=lambda p: -p["priority"])
    for i, p in enumerate(ps):
        p["id"] = i
    value = add_reach(ps, replace(env, cls=env.clearance), scene)
    gaps = split_gaps(env, nb)
    out = {
        "schema": "hsc.scan_targets/1",
        "frame": "hangar map metres, z up, floor z = 0",
        "installation": inst.name,
        "envelope": {"grid": g.to_dict(), "volumes_m3": env.volumes_m3(), "file": "envelope.npz"},
        "keep_out": {"classes": ["candidate", "unresolved"], "margin_m": 0.5},
        "regions": [asdict(r) for r in env.regions],
        "patches": ps,
        "gaps": gaps,
        "value_by_assign": {k: round(v, 2) for k, v in value.items()},
        "params": {
            **REACH_PARAMS,
            "gap_tile_m": GAP_TILE_M,
            "patch_bin_m": PATCH_BIN_M,
            "standoff_m": STANDOFF_M,
            "ground_reach_z_m": GROUND_REACH_Z_M,
        },
    }
    (run / "scan_targets.json").write_text(json.dumps(out, indent=1, default=float) + "\n")
