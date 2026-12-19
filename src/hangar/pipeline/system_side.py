"""System's test-time entry point. Run as ``python -I -m hangar.pipeline.system_side``.

It sees one public folder (map path, installation, measurements, the stage config and the
observations) and writes its products there. It never imports hangar.sim or hangar.judge:
the import contracts in pyproject.toml check this module like the rest of System.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from hangar.artifacts import Envelope, Installation, Measurements
from hangar.artifacts.scans import load_poses, save_poses
from hangar.site import load_map
from hangar.system.envelope import CarveParams, carve
from hangar.system.fusion import FuseParams, Fuser
from hangar.system.fusion.thin import thin
from hangar.system.scan_targets import write_targets


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["envelope", "plan", "localize", "fuse"])
    ap.add_argument("--public", type=Path, required=True)
    ap.add_argument("--map", type=Path, required=True)
    ap.add_argument("--stage", required=True, help="import path of the SystemStage class")
    ap.add_argument("--round", type=int, default=0)
    ap.add_argument("--options", default="{}")
    a = ap.parse_args()
    pub: Path = a.public
    opts = json.loads(a.options)
    hangar = load_map(a.map)
    if a.step == "envelope":
        inst = Installation.load(pub / "installation.json")
        env = carve(
            hangar,
            inst,
            Measurements.load(pub),
            CarveParams(**opts.get("carve", {})),
        )
        env.save(pub)
        write_targets(pub, env, inst, hangar)
        return
    from hangar.pipeline.stages import load

    env = Envelope.load(pub)
    poses_path = pub / "poses.json"
    poses, _ = load_poses(poses_path) if poses_path.is_file() else ([], {})
    if a.step == "fuse":
        stage_cls = load(a.stage)
        if hasattr(stage_cls, "fuse"):
            stage_cls(pub, hangar, env, opts).fuse(poses, pub / "result")
            return
        fp = FuseParams(**opts.get("fuse", {}))
        Fuser(hangar, env, fp).fuse(pub / "obs", poses, pub / "result")
        if fp.voxel_m > 0:
            raw = pub / "result/cloud.ply"
            thin(raw, pub / "result/thin.ply", fp.voxel_m)
            (pub / "result/thin.ply").replace(raw)
        return
    stage = load(a.stage)(pub, hangar, env, opts)
    if a.step == "plan":
        plan = stage.plan(a.round, poses)
        if plan is not None:
            plan.save(pub / f"plan-{a.round}.json")
    else:
        poses, rejected = stage.localize(pub / "obs")
        save_poses(poses_path, poses, rejected)


if __name__ == "__main__":
    main()
