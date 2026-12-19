"""Offline evaluation of saved, nominal cases. Never used by System.

Run from repo root after 'python -m hangar.pipeline case --all --out runs/los/cases':
python agents/research/envelope/unresolved/candidate_los.py --out runs/los runs/los/cases/*/a
Repeat with --margin-px 3 and a different output directory for the buffered ray diagnostic.
Supply one placement per invocation. Use the original 7dd4d62 cases for the published comparison.
"""

import argparse
import json
import sys
from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path

import numpy as np

from hangar.artifacts import CANDIDATE, CHANGE, NO_CHANGE, Envelope, Installation, Measurements
from hangar.kernel.camera import Camera, Pose
from hangar.kernel.raycast import MeshScene
from hangar.sim.cameras import Placement, place_object
from hangar.site import PART_ID, HangarMap, load_map
from hangar.system.envelope.carve.carve import (
    _near_interior_structure,
    _Pyramids,
    _sat,
    _window_sum,
    camera_evidence,
    expected_range,
)


@dataclass
class Case:
    xyz: np.ndarray
    radius: float
    near: np.ndarray
    hangar: HangarMap
    scene: MeshScene
    obj: MeshScene
    margin: int


def buffered(m: Measurements, name: str, margin: int) -> Measurements:
    """Require unchanged neighbours for the ray diagnostic only. Outside the mask is unknown."""
    mask = m.masks[name]
    h, w = mask.shape
    for _ in range(margin):
        padded = np.pad(mask, 1, constant_values=255)
        mask = np.maximum.reduce(
            [padded[i : i + h, j : j + w] for i, j in product(range(3), repeat=2)]
        )
    return replace(m, masks={name: mask})


def floor_rays(cam: Camera, m: Measurements, xyz: np.ndarray, expected: np.ndarray) -> np.ndarray:
    """Count mask rays crossing a whole in-frame cube, returning zero if any fails.

    A diagnostic on the bottom layer only. Thin features can fall between rays.
    """
    assert not cam.intrinsics.has_distortion
    result = np.zeros(len(xyz), int)
    floor = np.flatnonzero(xyz[:, 2] == 0.25)
    corners = xyz[floor, None, :] + np.array(list(product([-0.25, 0.25], repeat=3)))
    p = cam.world_to_pixel(corners.reshape(-1, 3))
    uv = p.uv.reshape(-1, 8, 2) / m.downsample
    front = (p.depth_m.reshape(-1, 8) > 0).all(1)
    ok = front & ((uv >= 0) & (uv < expected.shape[::-1])).all((1, 2))
    if not ok.any():
        return result

    # Enumerate pixels in the projected bounds, then intersect each ray with the cube.
    lo = np.floor(uv[ok].min(1)).astype(int)
    size = np.floor(uv[ok].max(1)).astype(int) - lo + 1
    area = size.prod(1)
    idx = np.repeat(np.arange(len(area)), area)
    steps = np.arange(len(idx)) - np.repeat(area.cumsum() - area, area)
    j = steps % size[idx, 0] + lo[idx, 0]
    i = steps // size[idx, 0] + lo[idx, 1]
    ids = floor[ok][idx]
    origins, dirs = cam.pixel_to_ray((np.column_stack((j, i)) + 0.5) * m.downsample)
    with np.errstate(divide="ignore", invalid="ignore"):
        left = (xyz[ids] - 0.25 - origins) / dirs
        right = (xyz[ids] + 0.25 - origins) / dirs
    entry = np.minimum(left, right).max(1)
    crosses = (entry > 0) & (entry < np.maximum(left, right).min(1))
    clear = (m.masks[cam.name][i, j] == NO_CHANGE) & np.isfinite(expected[i, j])
    clear &= expected[i, j] > entry
    result = np.bincount(ids[crosses], minlength=len(xyz))
    result[ids[crosses & ~clear]] = 0
    return result


def probe(cam: Camera, m: Measurements, case: Case) -> dict[str, np.ndarray]:
    mask, d = m.masks[cam.name], m.downsample
    xyz, radius, near = case.xyz, case.radius, case.near
    hangar, scene, obj = case.hangar, case.scene, case.obj
    expected = expected_range(cam, scene, d)
    view, support, contradiction, clean = camera_evidence(cam, mask, expected, d, xyz, radius, near)
    assert not contradiction.any()
    p = cam.world_to_pixel(xyz)
    u, v = (p.uv / d).T
    r = radius * cam.intrinsics.f_px / p.depth_m / d
    h, w = mask.shape

    def bound(q: np.ndarray, n: int) -> np.ndarray:
        return np.nan_to_num(np.floor(q)).clip(0, n - 1).astype(int)

    i, j = bound(v, h), bound(u, w)
    i0, i1, j0, j1 = bound(v - r, h), bound(v + r, h), bound(u - r, w), bound(u + r, w)
    window = i0, i1, j0, j1
    changes = _window_sum(_sat(mask == CHANGE), *window)
    coarse = _Pyramids.build(mask, expected).query(*window)[2]
    span = np.maximum(i1 - i0, j1 - j0) + 1
    block = 2 ** np.ceil(np.log2(span)).astype(int)
    bh = (i1 // block - i0 // block + 1) * block
    bw = (j1 // block - j0 // block + 1) * block
    exact = np.array(
        [expected[a : b + 1, c : e + 1].min() for a, b, c, e in zip(*window, strict=True)]
    )
    threshold = p.range_m + np.where(near, radius, -radius)
    full = (u - r >= 0) & (u + r < w) & (v - r >= 0) & (v + r < h)
    # Compare only the minimum-range lookup on existing candidates. No relabeling or planning.
    exact_veto = full & (_window_sum(_sat(mask != NO_CHANGE), *window) == 0) & (exact > threshold)
    assert not (exact_veto & (coarse > threshold)).any()

    # Independent geometric check through the continuous cell centre, from the fitted pose.
    eye = np.broadcast_to(cam.pose.position, xyz.shape)
    direction = (xyz - eye) / p.range_m[:, None]
    bg = scene.cast(eye, direction)
    hit = obj.cast(eye, direction)
    shell = np.isin(hangar.labels[bg.primitive_id], [PART_ID["floor"], PART_ID["walls"]])
    los = (
        (p.depth_m > 0)
        & (u >= 0)
        & (u < w)
        & (v >= 0)
        & (v < h)
        & (bg.primitive_id >= 0)
        & shell
        & (bg.t > p.range_m)
        & (hit.t > bg.t)
    )
    return dict(
        clear_floor_rays=floor_rays(cam, buffered(m, cam.name, case.margin), xyz, expected),
        support=support,
        view=view,
        clean=clean,
        los=los,
        exact=exact_veto,
        centre_change=mask[i, j] == CHANGE,
        changes=changes,
        rows=i1 - i0 + 1,
        cols=j1 - j0 + 1,
        block_rows=bh,
        block_cols=bw,
        minimum=exact,
        coarse=coarse,
        threshold=threshold,
        distance=p.range_m,
        background=bg.t,
        object_hit=hit.t,
        centre_pixel=expected[i, j],
    )


def audit(folder: Path, out: Path, margin: int) -> None:
    meta = json.loads((folder / "private.json").read_text())
    e = Envelope.load(folder)
    ids = np.flatnonzero(e.cls == CANDIDATE)
    if not len(ids):
        sys.stdout.write(f"{meta['case']} 0 candidates\n")
        return
    assert not e.method["crane_masked"]
    assert e.method["params"]["min_contradictions"] == 1
    assert len(e.method["calibration"]) == 8 and e.grid.pitch_m == 0.5
    m = Measurements.load(folder)
    inst = Installation.load(folder / "installation.json")
    hangar = load_map()
    scene = hangar.scene()
    obj = MeshScene()
    p = meta["placement"]
    obj.add_mesh(
        *place_object(meta["mesh"], Placement(p["x"], p["y"], p["yaw"])), "evaluation only"
    )
    xyz = e.grid.centres()[ids]
    radius = e.method["cell_radius_m"]
    near = _near_interior_structure(hangar, xyz, radius)
    case = Case(xyz, radius, near, hangar, scene, obj, margin)
    cameras = {}
    for c in inst.kernel_cameras():
        fit = e.method["calibration"][c.name]
        assert fit["status"] == "registered"
        b = fit["background"]
        cam = Camera(c.name, c.intrinsics, Pose(np.array(b["position_m"]), np.array(b["rotation"])))
        cameras[c.name] = probe(cam, m, case)
    a = {
        k: np.stack([row[k] for row in cameras.values()], axis=1)
        for k in next(iter(cameras.values()))
    }
    for k, raw in [("support", e.support), ("view", e.views)]:
        np.testing.assert_array_equal(a[k].sum(1), raw[ids])
    dist = obj.distance(xyz)
    np.savez_compressed(
        out / (meta["case"] + ".npz"),
        allow_pickle=False,
        xyz=xyz,
        gap=dist,
        names=list(cameras),
        **a,
    )
    floor = xyz[:, 2] == e.grid.pitch_m / 2
    sys.stdout.write(f"{meta['case']}/{p['name']} ({len(ids)} candidates, {margin} px margin)\n")
    clear = (a["clear_floor_rays"] > 0).sum(1) >= 2
    # Check the hypothetical rule against actual samples, including near the object.
    with np.load(folder / "score.npz") as score:
        samples = score["points"].astype(float)
    centers = np.floor(samples / 0.5) * 0.5 + 0.25
    flagged = set(map(tuple, xyz[clear]))
    lost = sum(tuple(c) in flagged for c in centers[centers[:, 2] == 0.25])
    sys.stdout.write(
        f"2+ clear pixel sets: {(clear & (dist > 1)).sum()} distant floor cells, "
        f"{lost} surface samples at risk over all candidate floor cells\n"
    )
    sys.stdout.write("subset,cells,LOS,2+ clean,1 exact contradiction,2+ exact contradictions\n")
    veto = a["exact"].sum(1)
    for name, sel in [
        ("all", dist >= 0),
        ("floor", floor),
        ("floor gap > radius", floor & (dist > radius)),
        ("floor gap > 1m", floor & (dist > 1)),
        ("above floor gap > 1m", ~floor & (dist > 1)),
    ]:
        tests = a["los"].any(1), a["clean"].sum(1) >= 2, veto == 1, veto >= 2
        counts = [np.count_nonzero(sel & test) for test in tests]
        sys.stdout.write(",".join(map(str, [name, sel.sum(), *counts])) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--margin-px", type=int, choices=range(4), default=0)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for folder in args.cases:
        audit(folder, args.out, args.margin_px)
