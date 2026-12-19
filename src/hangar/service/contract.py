"""The execution contract: what a job is, which files it produces, and which pipeline runs it.

A job is one uploaded object STL run through one pipeline command, then scored by the Judge.
The service never imports a part. It runs the pipeline and the Judge as subprocesses, so the
firewall stays where the pipeline puts it.

Job folder (one per job, under the service root):

    <id>/input/object.stl      truth: only the pipeline's Sim stage and the Judge read it
    <id>/work/                 pipeline scratch (the pipeline decides what goes here)
    <id>/out/scan.ply          the stitched, object-only world-frame cloud (required)
    <id>/out/run.json          optional: the pipeline's own report (CoverageEstimate,
                               timeline, collisions, sensor poses). System side, no truth
    <id>/out/score.json        the Judge's Score against truth, computed after the run
    <id>/out/report.json       everything above joined for the viewer and the download
    <id>/out/run.log           stdout and stderr of every stage
    <id>/out/coverage-map.json the Judge's largest missed regions (optional evidence, D25)
    <id>/out/coverage-points.bin  float32 (x, y, z, dist_mm) surface samples for the page
    <id>/out/motion.json       the simulator's record of vehicle tracks and contacts (hsc.motion/1,
                               evaluation side, D25), for the hosted replay
    <id>/status.json           hsc.job/1, rewritten at each stage change

Pipeline contract: `argv(hangar, object, work)` writes its PLY at `work/<Pipeline.cloud>` and
may write a report at `work/<Pipeline.run_json>`; the runner copies them to `out/scan.ply`
and `out/run.json`, dropping the report's `truth_keys`. It gets no per-object settings
(Rule 10).
"""

from __future__ import annotations

import os
import re
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from hangar.runs import DEFAULT_SPACING_MM

JOB_SCHEMA = "hsc.job/1"
REPORT_SCHEMA = "hsc.run_report/1"
OUTPUTS = (
    "scan.ply", "report.json", "run-report.json", "score.json", "run.json", "run.log",
    "coverage-map.json", "coverage-points.bin", "motion.json",
    "envelope.json", "scan_targets.json", "measurements.json", "arrays.json", "arrays.bin",
)  # fmt: skip
"""Files a client may download, in display order. Never the input STL."""
JOB_ID = re.compile(r"^[a-z0-9][a-z0-9-]{5,63}$")
MAX_STL_BYTES = 256 * 1024 * 1024
STAGES = ("validate", "pipeline", "judge", "package")

Argv = Callable[[Path, Path, Path], list[str]]


@dataclass(frozen=True)
class Pipeline:
    name: str
    description: str
    argv: Argv
    cloud: str
    """Path of the PLY the pipeline writes, relative to the work folder."""
    run_json: str | None = None
    truth_keys: tuple[str, ...] = ()
    """Top-level keys of the pipeline report that come from truth; never copied to out/."""
    scratch: tuple[str, ...] = ()
    """Folders under work/ deleted once the cloud is out, to fit the hosted disk."""


REPO = Path(__file__).resolve().parents[3]
"""Checkout root (the service runs from a checkout or the image's /app, never a wheel)."""


def require_map(hangar: Path) -> None:
    """Refuse alternate maps until Sim can execute on the caller's map."""
    from hashlib import file_digest

    published = REPO / ".local/site/assets/Hangar_model.stl"
    with hangar.open("rb") as source, published.open("rb") as expected:
        if file_digest(source, "sha256").digest() != file_digest(expected, "sha256").digest():
            raise ValueError("this pipeline requires the published hangar map")


def _fixed_tls(hangar: Path, obj: Path, work: Path) -> list[str]:
    require_map(hangar)
    return [
        sys.executable,
        "-m",
        "hangar.pipeline",
        "scan",
        str(obj),
        "--out",
        str(work / "scan"),
        "--spacing-mm",
        str(DEFAULT_SPACING_MM),
        "--skip-judge",
        "--stage",
        "fixed-tls",
    ]


def _ground_drone(hangar: Path, obj: Path, work: Path) -> list[str]:
    require_map(hangar)
    return [
        sys.executable, "-m", "hangar.pipeline", "scan", str(obj),
        "--out", str(work / "scan"), "--skip-judge", "--stage", "ground-drone",
    ]  # fmt: skip


PIPELINES: dict[str, Pipeline] = {
    "fixed-tls": Pipeline(
        name="fixed-tls",
        description=(
            "F1 fallback: camera envelope, fixed commercial TLS window scans, target "
            "resection, fusion."
        ),
        argv=_fixed_tls,
        cloud="scan/public/result/cloud.ply",
        run_json="scan/summary.json",
        truth_keys=("score", "pose_error", "placement", "object"),
        scratch=("scan/public/obs",),
    ),
    "ground-drone": Pipeline(
        name="ground-drone",
        description=(
            "Submission build (gate 12/18): camera envelope, Spot + RIEGL VZ-600i windows and "
            "an Ascent Spirit + MotionCam-3D L in parallel, wall-target and nav-camera poses, "
            "one voxel merge."
        ),
        argv=_ground_drone,
        cloud="scan/public/result/cloud.ply",
        run_json="scan/summary.json",
        truth_keys=("score", "pose_error", "placement", "object"),
        scratch=("scan/public/obs", "scan/public/ground/obs"),
    ),
}
DEFAULT_PIPELINE = "ground-drone"
EXECUTED = ("fixed-tls", "ground-drone")
"""Pipelines that carry an accepted operational revision (records.Execution)."""


def pipeline_from_env() -> Pipeline:
    name = os.environ.get("HANGAR_PIPELINE", DEFAULT_PIPELINE)
    if name not in PIPELINES:
        raise ValueError(f"unknown pipeline {name!r}; known: {sorted(PIPELINES)}")
    return PIPELINES[name]


@dataclass
class StageRecord:
    name: str
    state: str = "pending"  # pending | running | done | failed | skipped
    started: float | None = None
    ended: float | None = None
    note: str | None = None


@dataclass
class JobStatus:
    id: str
    pipeline: str
    state: str = "queued"  # queued | running | done | failed
    created: float = field(default_factory=time.time)
    started: float | None = None
    ended: float | None = None
    run_id: str | None = None
    revision_id: str | None = None
    stages: list[StageRecord] = field(default_factory=lambda: [StageRecord(s) for s in STAGES])
    error: str | None = None
    outputs: list[str] = field(default_factory=list)
    object: dict[str, Any] = field(default_factory=dict)
    summary: dict[str, Any] = field(default_factory=dict)
    progress: str | None = None
    """Last `progress:` line of the running pipeline, for the page."""

    def stage(self, name: str) -> StageRecord:
        return next(s for s in self.stages if s.name == name)

    def to_json(self) -> dict[str, Any]:
        return {"schema": JOB_SCHEMA, **asdict(self)}
