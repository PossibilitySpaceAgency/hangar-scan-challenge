"""Run one job: validate the upload, run the pipeline, score with the Judge, package outputs.

Every stage after validation is a subprocess. The service holds the uploaded STL (it is the
simulator's input) but never passes it to anything except the pipeline command, whose Sim
stage builds the scene from it, and the Judge, which runs after the cloud is written.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from hangar.runs import limits, retention
from hangar.service.contract import (
    EXECUTED,
    OUTPUTS,
    REPORT_SCHEMA,
    STAGES,
    JobStatus,
    Pipeline,
)
from hangar.service.records import Execution

Notify = Callable[[JobStatus], None]


class JobError(RuntimeError):
    pass


def _write_status(job_dir: Path, status: JobStatus, notify: Notify | None) -> None:
    tmp = job_dir / "status.json.tmp"
    tmp.write_text(json.dumps(status.to_json(), indent=2) + "\n")
    tmp.replace(job_dir / "status.json")
    if notify:
        notify(status)


def _last_progress(log: Path, start: int) -> str | None:
    """Last `progress:` line the current stage wrote to run.log after byte `start`."""
    with log.open("rb") as f:
        f.seek(start)
        lines = [
            ln
            for ln in f.read().decode(errors="replace").splitlines()
            if ln.startswith("progress:")
        ]
    return lines[-1].removeprefix("progress:").strip() if lines else None


def _run(
    argv: list[str], log: Path, cwd: Path, timeout_s: float,
    progress: Callable[[str], None] | None = None,
) -> None:  # fmt: skip
    """Run one stage command into run.log; report each new `progress:` line it prints."""
    with log.open("ab") as out:
        out.write(f"\n$ {' '.join(argv)}\n".encode())
        out.flush()
        start, seen, t0 = out.tell(), None, time.monotonic()
        options: retention.ChildOptions = (
            retention.child_options()
            if progress
            else {"env": {**os.environ, **retention.thread_limits()}}
        )
        proc = subprocess.Popen(argv, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, **options)
        while proc.poll() is None:
            if time.monotonic() - t0 > timeout_s:
                proc.kill()
                proc.wait()
                raise JobError(f"timed out after {timeout_s:.0f} s: {argv[2:4]}")
            if progress and (line := _last_progress(log, start)) and line != seen:
                seen = line
                progress(line)
            time.sleep(1.0)
    if proc.returncode != 0:
        raise JobError(f"exit code {proc.returncode}; see run.log")


@dataclass(frozen=True)
class Job:
    """One job folder and what runs in it."""

    dir: Path
    hangar: Path
    pipeline: Pipeline
    notify: Notify | None = None
    timeout_s: float = 3 * 3600
    judge: bool = True
    execution: Execution | None = None

    @property
    def obj(self) -> Path:
        return (self.dir / "input" / "object.stl").resolve()

    @property
    def work(self) -> Path:
        return (self.dir / "work").resolve()

    @property
    def out(self) -> Path:
        return (self.dir / "out").resolve()


def _stage_pipeline(job: Job, status: JobStatus) -> None:
    argv = job.pipeline.argv(job.hangar.resolve(), job.obj, job.work)

    def progress(line: str) -> None:
        status.progress = line
        _write_status(job.dir, status, job.notify)

    _run(argv, job.out / "run.log", job.work, job.timeout_s, progress)
    status.progress = None
    if job.execution:
        job.execution.verify(job.hangar, job.obj)
    cloud = job.work / job.pipeline.cloud
    if not cloud.is_file():
        raise JobError(f"the pipeline wrote no cloud at {job.pipeline.cloud}")
    shutil.move(cloud, job.out / "scan.ply")  # a move: hosted disk can't hold two copies
    motion = job.work / "scan" / "motion.json"  # run root of the scan pipelines
    if motion.is_file():  # the simulator's record of the run (evaluation side, D25), for the replay
        shutil.copyfile(motion, job.out / "motion.json")
    _envelope_outputs(job.work / "scan" / "public", job.out)
    for rel in job.pipeline.scratch:
        shutil.rmtree(job.work / rel, ignore_errors=True)
    report = job.work / job.pipeline.run_json if job.pipeline.run_json else None
    if report and report.is_file():
        run = json.loads(report.read_text())
        if isinstance(run, dict):
            run = {k: v for k, v in run.items() if k not in job.pipeline.truth_keys}
        (job.out / "run.json").write_text(json.dumps(run, indent=1) + "\n")


def _operator_report(job: Job) -> None:
    """The System-side operator report (hangar.artifacts.run_report, reads no truth) for the
    report page. Optional: on failure run.log keeps the reason and the job goes on without it."""
    run, cloud = job.work / "scan", job.out / "scan.ply"
    if not (run / "summary.json").is_file() or not cloud.is_file():
        return
    out = job.out / "run-report.json"
    argv = [sys.executable, "-m", "hangar.artifacts.run_report", str(run),
            "--cloud", str(cloud), "--out", str(out)]  # fmt: skip
    try:
        _run(argv, job.out / "run.log", job.work, 600)
    except JobError as exc:
        out.unlink(missing_ok=True)
        with (job.out / "run.log").open("a") as log:
            log.write(f"run report skipped: {exc}\n")


def _stage_judge(job: Job, status: JobStatus) -> None:
    del status
    argv = [sys.executable, "-m", "hangar.judge.cloud", str(job.obj),
            str(job.out / "scan.ply"), "--out", str(job.out / "score.json"),
            "--map", str(job.work / "map")]  # fmt: skip
    seed = int(np.random.SeedSequence(7, spawn_key=(2,)).generate_state(1)[0])
    _run([*argv, "--seed", str(seed)], job.out / "run.log", job.work, 1800)
    _map_outputs(job.work / "map", job.out)


ENVELOPE_JSON = ("envelope.json", "scan_targets.json", "measurements.json")


def _envelope_outputs(public: Path, out: Path) -> None:
    """The System's own envelope, scan targets and camera change masks (all System side, no
    truth), so the app's Envelope stage can show an upload. The npz arrays go out as one raw
    little-endian pack, arrays.bin, indexed by arrays.json ({key: dtype, shape, offset}); mask
    keys are "mask:<camera id>". Optional evidence: a pipeline without an envelope skips it."""
    for name in ENVELOPE_JSON:
        if (public / name).is_file():
            shutil.copyfile(public / name, out / name)
    index: dict[str, dict[str, object]] = {}
    offset = 0
    with (out / "arrays.bin").open("wb") as pack:
        for npz, prefix in (("envelope.npz", ""), ("measurements.npz", "mask:")):
            if not (public / npz).is_file():
                continue
            with np.load(public / npz, allow_pickle=False) as z:
                for key in z.files:
                    a = z[key]
                    a = (
                        a.astype(np.uint8)
                        if a.dtype == np.bool_
                        else a.astype(a.dtype.newbyteorder("<"))
                    )
                    data = np.ascontiguousarray(a).tobytes()
                    index[prefix + key] = {"dtype": "bool" if z[key].dtype == np.bool_ else a.dtype.name,
                                           "shape": list(a.shape), "offset": offset}  # fmt: skip
                    pack.write(data)
                    offset += len(data)
    if not index:
        (out / "arrays.bin").unlink()
        return
    (out / "arrays.json").write_text(json.dumps(index) + "\n")


MAP_POINTS = 20_000


def _map_outputs(src: Path, out: Path) -> None:
    """Coverage map for the page: the region summary as is, and the samples as a flat float32
    (x, y, z, dist_mm) array the browser reads without an npz parser. Optional evidence."""
    if not (src / "coverage-map.json").is_file() or not (src / "coverage-map.npz").is_file():
        return
    shutil.copyfile(src / "coverage-map.json", out / "coverage-map.json")
    with np.load(src / "coverage-map.npz") as z:
        xyz, dist = z["xyz"], z["dist_mm"]
    keep = np.random.default_rng(0).permutation(len(dist))[:MAP_POINTS]
    pts = np.column_stack([xyz[keep], dist[keep]]).astype("<f4")
    (out / "coverage-points.bin").write_bytes(pts.tobytes())


def _stage_validate(job: Job, status: JobStatus) -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-m", "hangar.sim.cameras.upload", str(job.obj)],
        cwd=job.work,
        capture_output=True,
        text=True,
        timeout=job.timeout_s,
    )
    if result.returncode:
        raise JobError(result.stderr.strip() or "Sim rejected the upload")
    status.object = json.loads(result.stdout)


def _stage_package(job: Job, status: JobStatus) -> None:
    _operator_report(job)
    _package(job.dir, status, job.pipeline)


_STAGE_FNS: dict[str, Callable[[Job, JobStatus], None]] = {
    "validate": _stage_validate,
    "pipeline": _stage_pipeline,
    "judge": _stage_judge,
    "package": _stage_package,
}


@retention.exclusive()
def run_job(job: Job, status: JobStatus) -> JobStatus:
    """Run every stage, updating status.json as it goes. Never raises for a job failure."""
    try:
        (job.dir / "work").mkdir()
        try:
            result = _execute(job, status)
            retention.rotate(job.dir / "out/scan.ply")
            return result
        finally:
            shutil.rmtree(job.dir / "work", ignore_errors=True)
    finally:
        (job.dir / "input/object.stl").unlink(missing_ok=True)


def _execute(job: Job, status: JobStatus) -> JobStatus:
    (job.dir / "out").mkdir()
    status.state, status.started = "running", time.time()
    execution = job.execution
    current = None
    try:
        limits.capacity()
        if execution is None and job.pipeline.name in EXECUTED:
            execution = Execution.accept(job.dir, job.hangar, job.obj)
            job = replace(job, execution=execution)
        for name in STAGES:
            current = status.stage(name)
            if name == "judge" and not job.judge:
                current.state = "skipped"
                continue
            current.state, current.started = "running", time.time()
            if execution:
                execution.update(status, name, job.out)
                if name == "pipeline":
                    execution.verify(job.hangar, job.obj)
            _write_status(job.dir, status, job.notify)
            _STAGE_FNS[name](job, status)
            current.state, current.ended = "done", time.time()
        status.state = "done"
    except Exception as exc:  # a job failure is reported, never raised into the worker
        message = str(exc) if isinstance(exc, JobError) else f"internal error: {exc!r}"
        status.state, status.error = "failed", message
        if current:
            current.state, current.ended, current.note = "failed", time.time(), message
        if current and current.name == "judge":
            (job.out / "score.json").unlink(missing_ok=True)
            _stage_package(job, status)
        else:
            for name in OUTPUTS:
                if name != "run.log":
                    (job.out / name).unlink(missing_ok=True)
    status.ended = time.time()
    if execution:
        execution.update(status, current.name if current else "validate", job.out)
    status.outputs = [n for n in OUTPUTS if (job.out / n).is_file()]
    _write_status(job.dir, status, job.notify)
    return status


def _package(job_dir: Path, status: JobStatus, pipeline: Pipeline) -> None:
    out = job_dir / "out"
    score = json.loads((out / "score.json").read_text()) if (out / "score.json").is_file() else None
    run = json.loads((out / "run.json").read_text()) if (out / "run.json").is_file() else None
    stages = {s.name: (s.ended or time.time()) - s.started for s in status.stages if s.started}
    if score:
        status.summary = dict(
            coverage_3mm=score["coverage_3mm"],
            coverage_100mm=score["coverage_100mm"],
            rms_mm=score["rms_mm"],
            points=score["points"]["total"],
        )
    lookup = job_dir / "work/scan/report.json"
    sensors = json.loads(lookup.read_text()).get("sensors") if lookup.is_file() else None
    report = dict(
        schema=REPORT_SCHEMA,
        sensors=sensors,
        run_id=status.run_id,
        revision_id=status.revision_id,
        score_error=status.stage("judge").note,
        job=status.id,
        pipeline=dict(name=pipeline.name, description=pipeline.description),
        object=status.object,
        wall_time_s=stages,
        pipeline_report=dict(
            note=(
                "The pipeline's own report, with any truth-side fields removed. It is "
                "built without the object STL."
            ),
            run=run,
        ),
        judge=dict(
            note=(
                "Score against the uploaded STL, computed by the Judge after the cloud was "
                "written. It never feeds back into the run."
            ),
            score=score,
        ),
    )
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
