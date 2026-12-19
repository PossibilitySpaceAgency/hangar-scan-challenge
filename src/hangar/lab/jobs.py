"""Private lab adapter over the shared run store and queue."""

from __future__ import annotations

import json
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import time
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hangar import runs as records
from hangar.runs import limits, retention
from hangar.runs.revision import check_scan

Argv = Callable[["JobSpec"], list[str]]


@dataclass(frozen=True)
class JobSpec:
    case: str
    placement: str
    installation: Path
    layout: str
    downsample: int = 8
    kind: str = "case"
    mesh: Path | None = None
    pose: tuple[float, float, float] = (0, 0, 0)
    uid: str = field(default_factory=lambda: secrets.token_hex(10))
    stage: str = "ground-drone"
    """Acquisition stage for scan jobs (the gate's build; fixed-tls is the fallback)."""


@dataclass
class Job:
    id: str
    spec: JobSpec
    argv: list[str]
    log: Path
    revision: dict[str, Any]
    inputs: dict[str, str]
    reason: str | None = None
    status: str = "queued"  # queued | running | done | failed | cancelled
    created: float = field(default_factory=time.time)
    started: float | None = None
    ended: float | None = None
    returncode: int | None = None
    proc: subprocess.Popen[bytes] | None = None

    def view(self, tail: int = 0) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "revision_id": self.revision["revision_id"],
            "reason": self.reason,
            "spacing_mm": self.revision["inputs"]["spacing_mm"],
            "kind": self.spec.kind,
            "state": self.status,
            "case": self.spec.case,
            "placement": self.spec.placement,
            "layout": self.spec.layout,
            "downsample": self.spec.downsample,
            "status": self.status,
            "created": self.created,
            "started": self.started,
            "ended": self.ended,
            "returncode": self.returncode,
            "argv": self.argv,
        }
        if self.spec.kind == "scan":
            del out["argv"]
            # Scan logs stay private; only the pipeline's `progress: <step>` lines are shown (Run).
            if tail and self.log.is_file():
                lines = self.log.read_text(errors="replace").splitlines()
                out["progress"] = [x for x in lines if x.startswith("progress: ")][-1:]
            return out
        if tail and self.log.is_file():
            out["log"] = self.log.read_text(errors="replace").splitlines()[-tail:]
        return out


class JobError(ValueError):
    pass


def load_cases(path: Path) -> list[dict[str, Any]]:
    """Case ids and placements from config/cases.toml (data, no part import)."""
    if not path.is_file():
        return []
    return tomllib.loads(path.read_text()).get("case", [])


class Jobs:
    """FIFO of case runs. `argv` builds the command so the runner can be swapped in one place."""

    def __init__(
        self, repo: Path, runs: Path, argv: Argv | None = None, cases: Path | None = None
    ) -> None:
        self.repo = repo
        self.runs = runs
        self.cases_path = cases or repo / "config/cases.toml"
        self.argv = argv or self.run_case_argv
        self._standard_runner = argv is None
        self.dir = runs / "jobs"
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self.store = records.Store(runs)
        self.scan_queue = records.RunQueue(runs / ".lab-queue", self._recover)
        self.case_queue = records.RunQueue(runs / ".lab-cases", self._recover)

    def _recover(self, ticket: dict[str, Any]) -> None:
        upload = ticket.get("upload")
        if upload and re.fullmatch(r"[0-9a-f]{24}\.stl", upload):
            (self.dir / "incoming" / upload).unlink(missing_ok=True)
        uid = ticket["run_id"]
        record = self.store.get(uid)
        if not record or record["state"] != "failed":
            return
        folder = self.store.path(uid)
        spec = JobSpec(installation=Path(ticket["installation"]), uid=uid, **ticket["spec"])
        self._jobs[uid] = Job(
            uid,
            spec,
            [],
            folder / "job.log",
            json.loads((folder / "revision.json").read_text()),
            record["inputs"],
            reason=record["reason"],
            status="failed",
            created=record["created"],
            ended=time.time(),
        )

    def run_case_argv(self, s: JobSpec) -> list[str]:
        if s.kind == "scan":
            x, y, yaw = s.pose
            return [
                sys.executable,
                "-m",
                "hangar.pipeline",
                "scan",
                "--spacing-mm",
                str(records.DEFAULT_SPACING_MM),
                *([str(s.mesh)] if s.mesh else []),
                "--x",
                str(x),
                "--y",
                str(y),
                "--yaw",
                str(yaw),
                "--out",
                str(self.store.path(s.uid) / "scan"),
                "--installation",
                str(s.installation),
                "--downsample",
                str(s.downsample),
                "--stage",
                s.stage,
            ]
        return [
            sys.executable, "-m", "hangar.pipeline", "case",
            "--case", s.case, "--placement", s.placement,
            "--installation", str(s.installation),
            "--downsample", str(s.downsample),
            "--out", str(self.store.path(s.uid) / "cases"),
        ]  # fmt: skip

    def installation_for(self, layout: str) -> Path | None:
        if not re.fullmatch(r"[A-Za-z0-9+][A-Za-z0-9+._-]{0,80}", layout) or ".." in layout:
            return None
        for p in (
            self.runs / "design" / layout / "installation.json",
            self.repo / "config/layouts" / f"{layout}.installation.json",
        ):
            if p.is_file():
                return p
        return None

    def submit(self, body: dict[str, Any]) -> Job:
        case, placement, layout = body.get("case"), body.get("placement"), body.get("layout")
        if not all(isinstance(v, str) for v in (case, placement, layout)):
            raise JobError("case, placement and layout are required strings")
        assert isinstance(case, str) and isinstance(placement, str) and isinstance(layout, str)
        ds = body.get("downsample", 8)
        if type(ds) is not int or not 1 <= ds <= 32:
            raise JobError("downsample must be an integer 1..32")
        spec_case = next((c for c in load_cases(self.cases_path) if c.get("id") == case), None)
        if spec_case is None:
            raise JobError(f"unknown case {case!r}")
        pl = next((p for p in spec_case.get("placements", []) if p.get("name") == placement), None)
        if pl is None:
            raise JobError(f"unknown placement {placement!r} for {case}")
        if pl.get("held_out"):
            raise JobError(f"{case}/{placement} is held out; run it from the CLI at a milestone")
        mesh = spec_case.get("mesh")
        if mesh and not (self.repo / mesh).is_file():
            raise JobError(f"mesh for {case} is not present on this machine")
        inst = self.installation_for(layout)
        if inst is None:
            raise JobError(f"no installation for layout {layout!r}")
        kind = body.get("kind", "case")
        if kind not in ("case", "scan"):
            raise JobError("unknown job kind")
        stage = body.get("stage", "ground-drone")
        if stage not in ("ground-drone", "fixed-tls", "ground"):
            raise JobError("unknown stage")
        pose = (pl.get("x", 0), pl.get("y", 0), pl.get("yaw", 0))
        return self.enqueue(
            JobSpec(
                case,
                placement,
                inst,
                layout,
                ds,
                kind,
                self.repo / mesh if mesh else None,
                pose,
                stage=stage,
            )
        )

    def upload(self, data: bytes, layout: str = "recommended", stage: str = "ground-drone") -> Job:
        count = int.from_bytes(data[80:84], "little")
        binary = count > 0 and len(data) == 84 + 50 * count
        ascii_stl = data.lstrip().startswith(b"solid") and b"vertex" in data and b"endsolid" in data
        if not binary and not ascii_stl:
            raise JobError("Expected a triangle mesh in STL format")
        inst = self.installation_for(layout)
        if not inst:
            raise JobError(f"Missing installation for {layout!r}")
        incoming = self.dir / "incoming"
        incoming.mkdir(parents=True, exist_ok=True)
        mesh = incoming / (secrets.token_hex(12) + ".stl")
        try:
            with limits.admission(len(data)):
                mesh.write_bytes(data)
            spec = JobSpec("upload", "origin", inst, layout, kind="scan", mesh=mesh, stage=stage)
            return self.enqueue(spec)
        except Exception as exc:
            mesh.unlink(missing_ok=True)
            if isinstance(exc, OSError):
                raise JobError(str(exc)) from exc
            raise

    def _discard_upload(self, spec: JobSpec) -> None:
        if spec.case == "upload" and spec.mesh and spec.mesh.parent == self.dir / "incoming":
            spec.mesh.unlink(missing_ok=True)

    def _inputs(self, spec: JobSpec) -> dict[str, str]:
        if spec.case == "upload" and spec.mesh is not None:
            return {"scenario": records.file_hash(spec.mesh)}
        scenario = [spec.pose, records.file_hash(spec.mesh) if spec.mesh else None]
        if spec.kind == "case":
            scenario.append(records.file_hash(self.cases_path))
        return {"scenario": records.digest(scenario)}

    def enqueue(self, spec: JobSpec) -> Job:
        jid = spec.uid
        revision = records.freeze_config(self.repo, spec.installation, spec.downsample)
        if spec.kind == "scan" and self._standard_runner:
            try:
                check_scan(self.repo, spec.installation)
            except ValueError as exc:
                raise JobError(str(exc)) from exc
        inputs = self._inputs(spec)
        job = Job(jid, spec, [], self.store.path(jid) / "job.log", revision, inputs)

        def publish() -> None:
            self.store.create(revision, inputs, run_id=jid)
            job.argv = self.argv(spec)

        with self._lock:
            queue = self.scan_queue if spec.kind == "scan" else self.case_queue
            worker = self._scan_worker if spec.kind == "scan" else self._worker
            queue.submit(
                lambda: worker(job),
                dict(
                    run_id=jid,
                    installation=str(spec.installation),
                    upload=spec.mesh.name if spec.case == "upload" and spec.mesh else None,
                    spec=dict(
                        case=spec.case,
                        placement=spec.placement,
                        layout=spec.layout,
                        kind=spec.kind,
                        downsample=spec.downsample,
                    ),
                ),
                publish=publish,
            )
            self._jobs[jid] = job
        return job

    def get(self, jid: str) -> Job | None:
        return self._jobs.get(jid)

    def list(self) -> list[Job]:
        return sorted(self._jobs.values(), key=lambda j: j.created, reverse=True)

    def cancel(self, jid: str) -> Job | None:
        with self._lock:
            job = self._jobs.get(jid)
            if job is None:
                return None
            if job.status == "queued":
                self._discard_upload(job.spec)
                job.status, job.ended = "cancelled", time.time()
                self.store.update(jid, state="failed", stage="queue", reason="cancelled")
            elif job.status == "running":
                job.status = "cancelled"
                if job.proc is not None:
                    _stop(job.proc)
        return job

    @retention.exclusive()
    def _scan_worker(self, job: Job) -> None:
        self._worker(job)

    def _worker(self, job: Job) -> None:
        with self._lock:
            if job.status == "cancelled":
                return
            job.status, job.started = "running", time.time()
            self.store.update(job.id, state="running", stage=job.spec.kind)
        reason = None
        artifacts = {}
        try:
            self._execute(job)
            artifacts, reason = self._results(job)
        except (ValueError, OSError) as error:
            reason = str(error)
        finally:
            self._discard_upload(job.spec)
        with self._lock:
            if job.status == "cancelled":
                reason = "cancelled"
            elif job.returncode:
                reason = f"pipeline exited {job.returncode}"
            self.store.update(
                job.id,
                state="failed" if reason else "complete",
                stage="judge" if reason and "cloud" in artifacts else job.spec.kind,
                reason=reason,
                artifacts=artifacts,
            )
            job.reason, job.ended, job.proc = reason, time.time(), None
            if job.status != "cancelled":
                job.status = "failed" if reason else "done"

    def _execute(self, job: Job) -> None:
        spec = job.spec
        current = records.freeze_config(self.repo, spec.installation, spec.downsample)
        if current != job.revision or self._inputs(spec) != job.inputs:
            raise ValueError("Inputs changed after acceptance")
        with job.log.open("wb") as out:
            with self._lock:
                if job.status == "cancelled":
                    return
                # Own process group: Stop must also end the System subprocesses (UI Stop, 12/18).
                proc = subprocess.Popen(
                    job.argv,
                    cwd=self.repo,
                    stdout=out,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                    **retention.child_options(),
                )
                job.proc = proc
            job.returncode = proc.wait()
            if spec.kind == "scan" and job.returncode == 0:
                self._operator_report(job, out)
        if (
            records.freeze_config(self.repo, spec.installation, spec.downsample) != job.revision
            or self._inputs(spec) != job.inputs
        ):
            raise ValueError("Inputs changed during execution")

    def _operator_report(self, job: Job, log: Any) -> None:
        """Operator run report for the report modal (hangar.artifacts.run_report, no truth).
        Optional: a failure stays in the job log and the run still completes."""
        scan = self.store.path(job.id) / "scan"
        argv = [sys.executable, "-m", "hangar.artifacts.run_report", str(scan)]
        try:
            subprocess.run(
                argv, cwd=self.repo, stdout=log, stderr=subprocess.STDOUT, timeout=900, check=False
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            log.write(f"run report skipped: {error}\n".encode())

    def _results(self, job: Job) -> tuple[dict[str, Any], str | None]:
        base = self.store.path(job.id)
        expected = {"revision": job.revision["revision_id"], **job.inputs}
        reason = None
        if job.spec.kind == "scan":
            summary = base / "scan/summary.json"
            paths = {
                "cloud": base / "scan/public/result/cloud.ply",
                "envelope": base / "scan/public/envelope.json",
            }
            if summary.is_file():
                data = json.loads(summary.read_text())
                reason = data.get("score_error")
                if data.get("score") and not reason:
                    paths["score"] = summary
        else:
            root = base / "cases" / job.spec.case / job.spec.placement
            paths = {
                name: root / f"{name}.json"
                for name in ("envelope", "score", "measurements", "exposure", "scan_targets")
            }
        paths["scene"] = base / "revision.json"
        return {
            name: {"available": True, "path": str(path.relative_to(base)), "inputs": expected}
            for name, path in paths.items()
            if path.is_file()
        }, reason


def _stop(proc: subprocess.Popen[bytes]) -> None:
    """End the job and every process it started (its own session); plain terminate on failure."""
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError, AttributeError):
        proc.terminate()
