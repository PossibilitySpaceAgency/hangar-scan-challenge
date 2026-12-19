"""What a running scan job has written so far, for the live Run view (Corey 12/18: "each runstep
if possible should have some kind of activity/draw in the view").

GET /api/jobs/<id>/live lists the steps that have landed in the job's run folder, in pipeline
order, with capture counts. GET /api/jobs/<id>/live/<name> serves one of them: System-side
planner files while the run goes, and the evaluation-side motion, score and coverage map (D25)
only once written. Nothing here reads the object.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hangar.lab.scans import read, sample

if TYPE_CHECKING:
    from hangar.lab.server import Handler


# While the pipeline runs, public/ is a scratch folder that moves into place at the end; the run
# links it as public.live (pipeline/run.py). Follow the link only into the system temp folder.
def public(scan: Path) -> Path:
    link = scan / "public.live"
    if link.is_symlink():
        target = link.resolve()
        if target.is_dir() and target.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            return target
    return scan / "public"


def at(scan: Path, rel: str) -> Path:
    """A live file: public/... from the live scratch while the run goes, the rest from the run."""
    return public(scan) / rel.removeprefix("public/") if rel.startswith("public/") else scan / rel


# Live name -> file under the job's scan folder, in the order the pipeline writes them.
FILES = {
    "measurements.json": "public/measurements.json",
    "envelope.json": "public/envelope.json",
    "scan_targets.json": "public/scan_targets.json",
    "ground-plan.json": "public/ground/plan-0.json",
    "ground-poses.json": "public/ground/poses.json",
    "registration.json": "public/registration.json",
    "fuse.json": "public/result/fuse.json",
    "motion.json": "motion.json",
    "score.json": "score.json",
    "coverage-map.json": "coverage-map.json",
}
_PLAN = re.compile(r"plan-(\d+)\.json")


def drone_plan(scan: Path) -> Path | None:
    """The latest drone plan round the System has written (plan-<round>.json)."""
    plans = [
        (int(m.group(1)), p)
        for p in public(scan).glob("plan-*.json")
        if (m := _PLAN.fullmatch(p.name))
    ]
    return max(plans)[1] if plans else None


def summary(scan: Path) -> dict[str, Any]:
    pub = public(scan)
    have = [k for k, rel in FILES.items() if at(scan, rel).is_file()]
    if drone_plan(scan):
        have.append("drone-plan.json")
    obs = {
        "drone": {
            d.name: len(list(d.glob("cap-*.npz")))
            for d in sorted((pub / "obs").glob("drone-*"))
            if d.is_dir()
        },
        "ground": sum(
            1 for d in (pub / "ground/obs").glob("station-*") if (d / "scan.json").is_file()
        ),
    }
    return {"files": have, "obs": obs, "cloud": (pub / "result/cloud.ply").is_file()}


def _file(scan: Path, name: str) -> dict[str, Any] | None:
    """A live JSON file by its live name, or None while it is not written."""
    if name == "drone-plan.json":
        plan = drone_plan(scan)
        return read(plan) if plan else None
    return read(at(scan, FILES[name])) or None if name in FILES else None


def _points(h: Handler, scan: Path) -> None:
    ply = at(scan, "public/result/cloud.ply")
    if not ply.is_file():
        return h._404()
    data = sample(ply)
    shape = {"X-Dtype": "float32", "X-Shape": f"{len(data) // 20},5"}
    return h._send(200, data, "application/octet-stream", shape)


def route(h: Handler, scan: Path, rest: list[str]) -> None:
    if not scan.is_dir() or scan.resolve() != scan:
        return h._json({"files": [], "obs": {}, "cloud": False})
    name = rest[0] if rest else None
    if name is None:
        return h._json(summary(scan))
    if name.startswith("envelope.") and name.endswith(".bin"):
        return h._array(at(scan, "public/envelope.npz"), name.removeprefix("envelope.")[:-4])
    if name == "points.bin":
        return _points(h, scan)
    data = _file(scan, name)
    return h._json(data) if data is not None else h._404()
