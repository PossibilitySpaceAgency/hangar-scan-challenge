"""Execution service: job lifecycle, HTTP API and the store mirror, with a stub pipeline."""

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pytest
import trimesh

from hangar.service.contract import JobStatus, Pipeline
from hangar.service.runner import Job, run_job
from hangar.service.server import Service, Store, make_handler

# Writes a PLY of the top face of a unit cube centred at (0, 0, 1.5); never reads the STL.
STUB = """
import sys, pathlib, numpy as np
work = pathlib.Path(sys.argv[1]); a = np.arange(-0.5, 0.5001, 0.002)
x, y = np.meshgrid(a, a); xyz = np.column_stack([x.ravel(), y.ravel(), np.full(x.size, 2.0)])
head = f"ply\\nformat binary_little_endian 1.0\\nelement vertex {len(xyz)}\\n"
head += "property float x\\nproperty float y\\nproperty float z\\nend_header\\n"
with open(work / "scan.ply", "wb") as f:
    f.write(head.encode()); xyz.astype("<f4").tofile(f)
(work / "run.json").write_text('{"coverage_estimate": 0.5}')
(work / "scan").mkdir(exist_ok=True)
(work / "scan" / "motion.json").write_text('{"schema": "hsc.motion/1", "vehicles": []}')
"""


def _stub(fail: bool = False) -> Pipeline:
    code = "raise SystemExit(3)" if fail else STUB
    return Pipeline(
        "stub",
        "test stub",
        lambda h, o, w: [sys.executable, "-c", code, str(w)],
        cloud="scan.ply",
        run_json="run.json",
    )


def _cube_stl(path: Path) -> Path:
    cube = trimesh.creation.box((1, 1, 1))
    cube.apply_translation((0, 0, 1.5))
    cube.export(path)
    return path


def _job(tmp: Path) -> Path:
    job = tmp / "job-000001"
    (job / "input").mkdir(parents=True)
    _cube_stl(job / "input" / "object.stl")
    return job


def test_job_runs_and_keeps_system_and_judge_apart(tmp_path):
    job = _job(tmp_path)
    status = run_job(Job(job, tmp_path / "map.stl", _stub()), JobStatus(id=job.name, pipeline="s"))
    assert status.state == "done", status.error
    assert not (job / "input/object.stl").exists()
    assert not (job / "work").exists()
    assert [s.state for s in status.stages] == ["done"] * 4
    assert status.summary["coverage_3mm"] == pytest.approx(1 / 6, abs=0.02)
    report = json.loads((job / "out" / "report.json").read_text())
    assert report["pipeline_report"]["run"] == {"coverage_estimate": 0.5}
    assert report["judge"]["score"]["schema"] == "hsc.cloud_score/1"
    assert json.loads((job / "status.json").read_text())["state"] == "done"
    # Coverage map for the page, from the Judge's own pass (no second scoring).
    cmap = json.loads((job / "out" / "coverage-map.json").read_text())
    assert cmap["coverage_3mm"] == pytest.approx(status.summary["coverage_3mm"])
    pts = np.frombuffer((job / "out" / "coverage-points.bin").read_bytes(), "<f4").reshape(-1, 4)
    assert 0 < len(pts) <= 20_000 and (pts[:, 3] >= 0).all()
    assert {"coverage-map.json", "coverage-points.bin", "motion.json"} <= set(status.outputs)


def test_operator_run_report_is_written_without_truth(tmp_path):
    """The package step writes out/run-report.json from the scan folder (no truth keys)."""
    summary = '{"object": "x/model.stl", "scan_time_s": {"total": 60}, "pose_error": {"s": 1}}'
    code = STUB + (
        "(work / 'scan' / 'public').mkdir(parents=True, exist_ok=True)\n"
        f"(work / 'scan' / 'summary.json').write_text({summary!r})\n"
    )
    pipe = Pipeline("stub", "t", lambda h, o, w: [sys.executable, "-c", code, str(w)], "scan.ply")
    job = _job(tmp_path)
    status = run_job(Job(job, tmp_path / "map.stl", pipe), JobStatus(id=job.name, pipeline="s"))
    assert status.state == "done", status.error
    assert "run-report.json" in status.outputs
    rep = json.loads((job / "out" / "run-report.json").read_text())
    assert rep["schema"] == "hsc.run_report.operator/2" and rep["points"] > 0
    assert "pose_error" not in json.dumps(rep) and "model.stl" not in json.dumps(rep)


def test_pipeline_progress_lines_reach_the_status(tmp_path):
    job, seen = _job(tmp_path), []
    code = (
        "import time\nfor s in ('envelope', 'scan'):\n    print('progress:', s, flush=True); time.sleep(1.5)\n"
        + STUB
    )
    pipe = Pipeline(
        "p", "progress", lambda h, o, w: [sys.executable, "-c", code, str(w)], cloud="scan.ply"
    )
    status = run_job(Job(job, tmp_path / "map.stl", pipe, notify=lambda s: seen.append(s.progress)),
                     JobStatus(id=job.name, pipeline="p"))  # fmt: skip
    assert status.state == "done", status.error
    assert "envelope" in seen and "scan" in seen and status.progress is None


def test_pipeline_failure_is_reported_not_raised(tmp_path):
    job = _job(tmp_path)
    status = run_job(Job(job, tmp_path / "m", _stub(True)), JobStatus(id=job.name, pipeline="s"))
    assert status.state == "failed" and "exit code 3" in (status.error or "")
    assert status.stage("pipeline").state == "failed"
    assert status.outputs == ["run.log"]


def test_object_outside_the_hangar_fails_validation(tmp_path):
    job = tmp_path / "job-000002"
    (job / "input").mkdir(parents=True)
    trimesh.creation.box((1, 1, 1)).apply_translation((100, 0, 0)).export(
        job / "input" / "object.stl"
    )
    status = run_job(Job(job, tmp_path / "m", _stub()), JobStatus(id=job.name, pipeline="s"))
    assert status.state == "failed" and "outside the hangar" in (status.error or "")


class _Capture(BaseHTTPRequestHandler):
    got: dict[str, bytes] = {}

    def do_PUT(self):
        n = int(self.headers["Content-Length"])
        _Capture.got[self.path] = self.rfile.read(n)
        self.send_response(204)
        self.end_headers()

    def log_message(self, format, *args):
        pass


def _serve(handler) -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


def test_http_upload_run_download_and_store_mirror(tmp_path):
    store, store_url = _serve(_Capture)
    service = Service(tmp_path / "root", tmp_path / "map.stl", _stub(), Store(store_url))
    server, url = _serve(make_handler(service))
    try:
        body = _cube_stl(tmp_path / "cube.stl").read_bytes()
        req = urllib.request.Request(
            f"{url}/api/jobs", data=body, method="POST", headers={"X-Job-Id": "abc-123456"}
        )
        with urllib.request.urlopen(req) as r:
            assert r.status == 202 and json.load(r)["id"] == "abc-123456"
        s = {}
        for _ in range(200):
            with urllib.request.urlopen(f"{url}/api/jobs/abc-123456") as r:
                s = json.load(r)
            if s["state"] in ("done", "failed"):
                break
            time.sleep(0.1)
        assert s["state"] == "done", s
        with urllib.request.urlopen(f"{url}/api/jobs/abc-123456/files/scan.ply") as r:
            assert r.read().startswith(b"ply\n")
        for bad in ("files/object.stl", "files/..%2Finput%2Fobject.stl"):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(f"{url}/api/jobs/abc-123456/{bad}")
            assert e.value.code == 404
        with urllib.request.urlopen(f"{url}/") as r:
            assert b"Upload an object" in r.read()
        with urllib.request.urlopen(f"{url}/replay/") as r:  # built 3D replay (ui build:replay)
            assert b"replay" in r.read()
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"{url}/replay/..%2F..%2Fserver.py")
        assert e.value.code == 404
        with urllib.request.urlopen(f"{url}/api/jobs") as r:
            assert json.load(r)["jobs"][0]["id"] == "abc-123456"
        assert json.loads(_Capture.got["/jobs/abc-123456/status.json"])["state"] == "done"
        assert _Capture.got["/jobs/abc-123456/scan.ply"].startswith(b"ply\n")
        assert "/jobs/abc-123456/object.stl" not in _Capture.got
    finally:
        server.shutdown()
        store.shutdown()


def test_http_rejects_bad_job_id_and_tiny_body(tmp_path):
    service = Service(tmp_path / "root", tmp_path / "map.stl", _stub(), Store(None))
    server, url = _serve(make_handler(service))
    try:
        for data, headers in ((b"x" * 100, {"X-Job-Id": "../evil"}), (b"x", {})):
            req = urllib.request.Request(
                f"{url}/api/jobs", data=data, method="POST", headers=headers
            )
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(req)
            assert e.value.code == 400
    finally:
        server.shutdown()


def test_fixed_tls_rejects_a_different_map(tmp_path):
    from hangar.service.contract import PIPELINES, REPO

    if not (REPO / ".local/site/assets/Hangar_model.stl").is_file():
        pytest.skip("published map unavailable")
    other = tmp_path / "map.stl"
    other.write_bytes(b"not the approved map")
    with pytest.raises(ValueError, match="published hangar map"):
        PIPELINES["fixed-tls"].argv(other, tmp_path / "object.stl", tmp_path)


def test_fixed_tls_http_cli_parity(tmp_path):
    _parity(tmp_path, "fixed-tls", 180)


@pytest.mark.skipif(not os.environ.get("HSC_SLOW"), reason="~15 min: set HSC_SLOW=1")
def test_ground_drone_http_cli_parity(tmp_path):
    """The production pipeline (Codex review P0): CLI, lab upload and HTTP give the same
    cloud and report. Run before submission: HSC_SLOW=1 pytest -k ground_drone_http."""
    _parity(tmp_path, "ground-drone", 1800)


def _parity(tmp_path, pipeline: str, timeout: float) -> None:
    import subprocess

    from hangar.lab.jobs import Jobs
    from hangar.runs import Store as RunStore
    from hangar.service.contract import PIPELINES, REPO

    hangar = REPO / ".local/site/assets/Hangar_model.stl"
    if not hangar.is_file():
        pytest.skip("published map unavailable")
    cube = _cube_stl(tmp_path / "cube.stl")
    cli = tmp_path / "cli"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "hangar.service",
            "run",
            str(cube),
            "--out",
            str(cli),
            "--hangar",
            str(hangar),
        ],
        check=True,
        timeout=timeout,
        env={**os.environ, "HANGAR_PIPELINE": pipeline},
    )
    expected = json.loads((cli / "out/report.json").read_text())
    lab = Jobs(REPO, tmp_path / "lab")
    upload = lab.upload(cube.read_bytes(), stage=pipeline)
    deadline = time.monotonic() + timeout
    while upload.status in {"queued", "running"} and time.monotonic() < deadline:
        time.sleep(0.25)
    assert upload.status == "done", upload.reason
    assert upload.revision["revision_id"] == expected["revision_id"]
    cloud = lab.store.path(upload.id) / "scan/public/result/cloud.ply"
    assert cloud.read_bytes() == (cli / "out/scan.ply").read_bytes()
    root = tmp_path / "http"
    server, url = _serve(make_handler(Service(root, hangar, PIPELINES[pipeline], Store(None))))
    try:
        with urllib.request.urlopen(url + "/api/jobs", data=cube.read_bytes()) as response:
            job = json.load(response)
        endpoint = url + "/api/jobs/" + job["id"]
        deadline = time.monotonic() + timeout
        while job["state"] in {"queued", "running"} and time.monotonic() < deadline:
            time.sleep(0.25)
            with urllib.request.urlopen(endpoint) as response:
                job = json.load(response)
        assert job["state"] == "done", job
        with urllib.request.urlopen(endpoint + "/files/scan.ply") as response:
            assert response.read() == (cli / "out/scan.ply").read_bytes()
        with urllib.request.urlopen(endpoint + "/files/report.json") as response:
            report = json.load(response)
        assert report["revision_id"] == expected["revision_id"] == job["revision_id"]
        assert report["sensors"] == expected["sensors"] and report["sensors"]
        record = RunStore(root).get(job["run_id"])
        assert record and record["state"] == "complete"
        assert set(record["artifacts"]) == {"cloud", "score", "report"}
    finally:
        server.shutdown()


def test_failed_scoring_keeps_cloud_and_report(tmp_path, monkeypatch):
    from hangar.service import runner

    def fail(job, status):
        raise runner.JobError("forced judge failure")

    monkeypatch.setitem(runner._STAGE_FNS, "judge", fail)
    job = _job(tmp_path)
    status = run_job(
        Job(job, tmp_path / "map.stl", _stub()), JobStatus(id=job.name, pipeline="stub")
    )
    assert status.state == "failed"
    assert "scan.ply" in status.outputs and "score.json" not in status.outputs
    assert (
        json.loads((job / "out/report.json").read_text())["score_error"] == "forced judge failure"
    )


def test_service_restart_exposes_interrupted_jobs(tmp_path):
    import subprocess

    code = """
import sys, threading
from pathlib import Path
from hangar.service.server import Service, Store
from hangar.service.contract import Pipeline
root = Path(sys.argv[1])
class Block(Service):
    def _notify(self, status):
        if status.id == "job-two":
            print("ready", flush=True)
            threading.Event().wait()

    def _worker(self, queued, execution):
        threading.Event().wait()
server = Block(root, root, Pipeline("stub", "test", lambda *args: [], "a", "b"), Store(None))
server.submit(b"fixture", "job-one")
server.submit(b"fixture", "job-two")
"""
    proc = subprocess.Popen(
        [sys.executable, "-c", code, str(tmp_path)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert proc.stdout and proc.stdout.readline().strip() == "ready"
    finally:
        proc.kill()
        proc.wait(timeout=5)
    service = Service(tmp_path, tmp_path, _stub(), Store(None))
    assert {row["id"] for row in service.jobs()} == {"job-one", "job-two"}
    assert all(row["state"] == "failed" and "restart" in row["error"] for row in service.jobs())


def test_results_page_clears_previous_job_outputs():
    """Codex review P0: switching to a running job must not leave the last job's files up."""
    from hangar.service.contract import REPO

    page = (REPO / "src/hangar/service/static/index.html").read_text()
    show = page[page.index("function show(s)") : page.index("async function results")]
    running = show[show.index('if (s.state !== "done"') : show.index("return;")]
    assert "clearResults()" in running
    clear = page[page.index("function clearResults()") :].split("\n", 1)[0]
    for reset in ('$("results").hidden = true', '$("hero").innerHTML = ""',
                  '$("downloads").innerHTML = ""', "map.set(null, null)",
                  'removeAttribute("href")'):  # fmt: skip
        assert reset in clear
    # Deploy test: a new submit drops the finished job's replay and report links before the POST.
    go = page[page.index('$("go").addEventListener') :].split("fetch(", 1)[0]
    assert "clearResults()" in go
