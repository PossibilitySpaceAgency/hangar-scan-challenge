"""Evaluation only. Print fit ratios on even scans and validation RMS on odd scans."""

import argparse
import json
from pathlib import Path

import numpy as np
import open3d as o3d

from hangar.artifacts.run_report import load_cloud, report_sigma
from hangar.judge.cloud.score import COVER_M, USE_M
from hangar.sim.cameras import Placement, place_object


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x, dtype=float))))


def evaluate(run: Path, cloud: Path, stride: int) -> None:
    pub = run / "public"
    truth = json.loads((run / "private/private.json").read_text())
    v, f = place_object(truth["object"], Placement(**truth["placement"]))
    scene = o3d.t.geometry.RaycastingScene(nthreads=2)
    scene.add_triangles(o3d.core.Tensor(v.astype("f")), o3d.core.Tensor(f.astype("I")))
    points = load_cloud(cloud)[::stride]
    distances = []
    for start in range(0, len(points), 200_000):
        batch = points[start : start + 200_000]
        xyz = np.column_stack([batch[k] for k in "xyz"])
        distances.append(scene.compute_distance(o3d.core.Tensor(xyz), nthreads=2).numpy())
    errors = np.concatenate(distances)
    used = errors <= np.float32(USE_M)
    within = int(np.count_nonzero(errors <= np.float32(COVER_M)))
    actual = rms(errors[used]) * 1000
    score = json.loads((run / "score.json").read_text())
    if stride == 1:
        assert len(points) == score["points"]["total"]
        assert within == score["points"]["within_3mm"]
        assert abs(actual - score["rms_mm"]) < 1e-6
    raw = points["sigma_mm"]
    sigma, counts = report_sigma(points, pub, json.loads((pub / "result/fuse.json").read_text()))
    assert sigma is not None and sum(counts.values()) == len(points)
    print(run, len(points), within, actual, "grade", (raw <= 3).mean(), (sigma <= 3).mean())  # noqa: T201
    meta = pub / "obs/drone-1/meta.json"
    rows = json.loads(meta.read_text()) if meta.exists() else []
    for robot, count in counts.items():
        if not count:
            continue
        if robot == "ground":
            take = points["platform"] == 0
        else:
            scans = [
                r["scan"] for r in rows if r["kind"] == "scan" and r["drone"] + 1 == int(robot[-1])
            ]
            take = (points["platform"] == 1) & np.isin(points["scan"], scans)
        assert take.sum() == count
        even = points["scan"] % 2 == 0
        fit, test = take & used & even, take & used & ~even
        ratio = 1000 * rms(errors[fit]) / rms(raw[fit])
        print(  # noqa: T201
            robot,
            "fit",
            ratio,
            "odd n/raw/calibrated/truth",
            test.sum(),
            rms(raw[test]),
            rms(sigma[test]),
            1000 * rms(errors[test]),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--cloud", type=Path)
    parser.add_argument("--stride", type=int, default=1)
    args = parser.parse_args()
    evaluate(args.run, args.cloud or args.run / "public/result/cloud.ply", args.stride)
