"""HTTP service: upload an STL, run it in the background, download the PLY and the report.

Standard library only. The same API runs locally and inside the hosted container:

    GET  /                          upload page
    GET  /health                    {"ok": true, "busy": bool, "queued": n, "pipeline": name,
                                     "deploy": $HANGAR_DEPLOY (the Worker's DEPLOYED_AT)}
    POST /api/jobs                  body = raw STL bytes; optional header X-Job-Id; 202 + status
    GET  /api/jobs                  recent jobs, newest first
    GET  /api/jobs/<id>             status (hsc.job/1)
    GET  /api/jobs/<id>/files/<f>   f in OUTPUTS (never the uploaded STL)

If HANGAR_STORE_URL is set (the hosted container), every status change and each output file
is also PUT to <HANGAR_STORE_URL>/jobs/<id>/<name>, so results outlive the container.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from hangar.runs import RunQueue, limits
from hangar.runs.queue import INTERRUPTED
from hangar.service.contract import (
    EXECUTED,
    JOB_ID,
    MAX_STL_BYTES,
    OUTPUTS,
    JobStatus,
    Pipeline,
    StageRecord,
)
from hangar.service.records import Execution
from hangar.service.runner import Job, _write_status, run_job

STATIC = Path(__file__).with_name("static")
_MIME = {
    ".ply": "application/octet-stream",
    ".bin": "application/octet-stream",
    ".json": "application/json",
    ".log": "text/plain; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
}


class Store:
    """Optional mirror of job files to the hosted object store (via the Worker)."""

    def __init__(self, url: str | None) -> None:
        self.url = url.rstrip("/") if url else None
        # The store is a Worker-intercepted host: never route it through an HTTP proxy.
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def put(self, job: str, name: str, body: bytes, ctype: str) -> bool:
        """PUT one file; True when stored (or no store is configured)."""
        if not self.url:
            return True
        req = urllib.request.Request(
            f"{self.url}/jobs/{job}/{name}",
            data=body,
            method="PUT",
            headers={"Content-Type": ctype},
        )
        for attempt in range(4):
            try:
                with self.opener.open(req, timeout=120) as resp:
                    resp.read()
                return True
            except OSError:
                time.sleep(2**attempt)
        return False


class Service:
    def __init__(self, root: Path, hangar: Path, pipeline: Pipeline, store: Store) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.hangar = hangar.resolve()
        self.pipeline = pipeline
        self.store = store
        self.queue = RunQueue(self.root / ".service-queue", self._recover)
        self.busy = False
        self.lock = threading.Lock()

    def _recover(self, ticket: dict[str, Any]) -> None:
        data = self.status(ticket["id"])
        if not data or data["state"] not in ("queued", "running"):
            return
        data.pop("schema")
        data["stages"] = [StageRecord(**row) for row in data["stages"]]
        status = JobStatus(**data)
        status.state, status.error, status.ended = "failed", INTERRUPTED, time.time()
        for stage in status.stages:
            if stage.state == "running":
                stage.state, stage.note, stage.ended = "failed", INTERRUPTED, status.ended
        directory = self.root / status.id
        (directory / "input/object.stl").unlink(missing_ok=True)
        shutil.rmtree(directory / "work", ignore_errors=True)
        _write_status(directory, status, self._notify)

    def submit(self, body: bytes, job_id: str | None = None) -> JobStatus:
        if job_id is None:
            job_id = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4)
        if not JOB_ID.match(job_id):
            raise ValueError("bad job id")
        job_dir = self.root / job_id
        (job_dir / "input").mkdir(parents=True, exist_ok=False)
        upload = job_dir / "input/object.stl"
        try:
            with limits.admission(len(body)):
                upload.write_bytes(body)
            return self._enqueue(job_id, job_dir)
        except Exception:
            upload.unlink(missing_ok=True)
            raise

    def _enqueue(self, job_id: str, job_dir: Path) -> JobStatus:
        status = JobStatus(id=job_id, pipeline=self.pipeline.name)
        execution: Execution | None = None
        run_id = secrets.token_hex(16) if self.pipeline.name in EXECUTED else None

        def publish() -> None:
            nonlocal execution
            if run_id:
                execution = Execution.accept(
                    self.root, self.hangar, job_dir / "input/object.stl", run_id=run_id
                )
                status.run_id = run_id
                status.revision_id = execution.record["revision_id"]
            _write_status(job_dir, status, self._notify)

        self.queue.submit(
            lambda: self._worker(status, execution), dict(id=job_id, run_id=run_id), publish=publish
        )
        return status

    def status(self, job_id: str) -> dict[str, Any] | None:
        if not JOB_ID.match(job_id):
            return None
        path = self.root / job_id / "status.json"
        if not path.is_file():
            return None
        data = json.loads(path.read_text())
        data["outputs"] = [n for n in data.get("outputs", []) if self.file(job_id, n)]
        return data

    def jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        dirs = sorted(
            (p for p in self.root.iterdir() if p.is_dir() and JOB_ID.fullmatch(p.name)),
            reverse=True,
        )[:limit]
        return [s for p in dirs if (s := self.status(p.name))]

    def file(self, job_id: str, name: str) -> Path | None:
        if not JOB_ID.match(job_id) or name not in OUTPUTS:
            return None
        path = self.root / job_id / "out" / name
        return path if path.is_file() else None

    def _notify(self, status: JobStatus) -> None:
        if self.store.url and status.state in ("done", "failed"):
            for name in status.outputs:
                path = self.root / status.id / "out" / name
                if not self.store.put(status.id, name, path.read_bytes(), _MIME[path.suffix]):
                    status.error = (status.error or "") + f" [result store: {name} not saved]"
        body = (json.dumps(status.to_json(), indent=2) + "\n").encode()
        if not self.store.put(status.id, "status.json", body, "application/json"):
            sys.stderr.write(f"result store unreachable for job {status.id}\n")

    def _worker(self, queued: JobStatus, execution: Execution | None) -> None:
        with self.lock:
            self.busy = True
        try:
            job = Job(
                self.root / queued.id,
                self.hangar,
                self.pipeline,
                notify=self._notify,
                execution=execution,
            )
            run_job(job, JobStatus(id=queued.id, pipeline=queued.pipeline, created=queued.created))
        finally:
            with self.lock:
                self.busy = False


class Handler(BaseHTTPRequestHandler):
    """Routes the job API onto a Service. Bind one with make_handler()."""

    server_version = "hangar-service"
    service: Service

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 (base signature)
        """Quiet: the job log records what matters."""

    def _send(
        self, code: int, body: bytes, ctype: str, extra: dict[str, str] | None = None
    ) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj: Any, code: int = 200) -> None:
        self._send(code, (json.dumps(obj) + "\n").encode(), "application/json")

    def _health(self) -> None:
        s = self.service
        self._json(dict(ok=True, busy=s.busy, queued=s.queue.qsize(), pipeline=s.pipeline.name,
                        deploy=os.environ.get("HANGAR_DEPLOY", "")))  # fmt: skip

    def _file(self, job: str, name: str) -> None:
        path = self.service.file(job, name)
        if not path:
            self._json(dict(error="no such file"), 404)
            return
        disp = {"Content-Disposition": f'attachment; filename="{job}-{path.name}"'}
        self._send(200, path.read_bytes(), _MIME[path.suffix], disp)

    def _status(self, job: str) -> None:
        s = self.service.status(job)
        self._json(s or dict(error="no such job"), 200 if s else 404)

    def _replay(self, rest: list[str], directory: str = "replay") -> None:
        """The built 3D replay (ui/ `npm run build:replay`); the Worker serves the same files."""
        root = (STATIC / directory).resolve()
        path = (root / "/".join(rest or ["index.html"])).resolve()
        if not path.is_file() or root not in path.parents or path.suffix not in _MIME:
            self._json(dict(error="not found"), 404)
            return
        self._send(200, path.read_bytes(), _MIME[path.suffix])

    def do_GET(self) -> None:  # noqa: N802 (http.server naming)
        """Page, health, job list, job status and output files."""
        parts = [p for p in urlparse(self.path).path.split("/") if p]
        match parts:
            case []:
                self._send(200, (STATIC / "index.html").read_bytes(), _MIME[".html"])
            case ["replay", *rest]:
                self._replay(rest)
            case ["examples", *rest]:
                self._replay(rest, "examples")
            case ["health"]:
                self._health()
            case ["api", "jobs"]:
                self._json(dict(jobs=self.service.jobs()))
            case ["api", "jobs", job]:
                self._status(job)
            case ["api", "jobs", job, "files", name]:
                self._file(job, name)
            case _:
                self._json(dict(error="not found"), 404)

    def do_POST(self) -> None:  # noqa: N802 (http.server naming)
        """Accept a raw STL body as a new job."""
        if urlparse(self.path).path.rstrip("/") != "/api/jobs":
            self._json(dict(error="not found"), 404)
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if not 84 <= length <= MAX_STL_BYTES:
            code = 413 if length > MAX_STL_BYTES else 400
            self._json(dict(error=f"expected an STL body of 84 B to {MAX_STL_BYTES} B"), code)
            return
        body = self.rfile.read(length)
        try:
            status = self.service.submit(body, self.headers.get("X-Job-Id"))
        except limits.StorageLimitError as exc:
            self._json(dict(error=str(exc)), 507)
            return
        except (ValueError, FileExistsError) as exc:
            self._json(dict(error=str(exc)), 400)
            return
        self._json(status.to_json(), 202)


def make_handler(service: Service) -> type[Handler]:
    """A Handler class bound to one service."""
    return type("BoundHandler", (Handler,), {"service": service})


def serve(
    root: Path, hangar: Path, pipeline: Pipeline, host: str, port: int
) -> ThreadingHTTPServer:
    service = Service(root, hangar, pipeline, Store(os.environ.get("HANGAR_STORE_URL")))
    return ThreadingHTTPServer((host, port), make_handler(service))
