"""GMR-HSC-UI local server: endpoints, array encoding, traversal rejection, gated assets."""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

from hangar.artifacts.installation import Installation
from hangar.lab import studies
from hangar.lab.demo import write_demo
from hangar.lab.jobs import Jobs, JobSpec
from hangar.lab.server import Store, serve_in_thread


@pytest.fixture
def base(tmp_path: Path) -> Iterator[tuple[str, Path]]:
    runs, local = tmp_path / "runs", tmp_path / "local"
    write_demo(runs)
    (local / "site").mkdir(parents=True)
    (local / "site/challenge-digest.md").write_text("# Rules\nrule one\n")
    (local / "objects/obj1").mkdir(parents=True)
    (local / "objects/obj1/model.stl").write_bytes(b"solid x\nendsolid x\n")
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>ui</html>")
    srv, _ = serve_in_thread(Store(runs, local, dist))
    yield f"http://127.0.0.1:{srv.server_address[1]}", tmp_path
    srv.shutdown()


def get(url: str) -> tuple[int, bytes, dict[str, str]]:
    try:
        with urllib.request.urlopen(url) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def test_index_and_json(base: tuple[str, Path]) -> None:
    url, _ = base
    s, body, _h = get(url + "/api/index")
    idx = json.loads(body)
    assert s == 200
    assert {d["name"] for d in idx["layouts"]} == {"demo-4", "demo-8"}
    assert idx["cases"][0]["placements"][0]["envelope"] is True
    assert idx["objects"] == ["obj1"]
    assert idx["map"] is False and idx["rules"] is True
    s, body, _h = get(url + "/api/installation/demo-8")
    assert s == 200
    assert len(Installation.from_dict(json.loads(body)).cameras) == 8
    assert json.loads(get(url + "/api/coverage/demo-8")[1])["schema"] == "hsc.coverage/1"
    assert json.loads(get(url + "/api/score/demo-787/A")[1])["checks"]["S1"] == "pass"


def test_array_bytes(base: tuple[str, Path]) -> None:
    url, _ = base
    s, body, h = get(url + "/api/coverage/demo-8/gsd_mm.bin")
    assert s == 200 and h["X-Dtype"] == "float32"
    n = int(np.prod([int(x) for x in h["X-Shape"].split(",")]))
    assert len(body) == n * 4
    _s, vb, vh = get(url + "/api/coverage/demo-8/sep60.bin")
    assert vh["X-Dtype"] == "bool" and set(vb) <= {0, 1}
    assert get(url + "/api/envelope/demo-787/A/cls.bin")[0] == 200
    assert get(url + "/api/measurements/demo-787/A/c1.bin")[2]["X-Shape"] == "48,64"
    assert get(url + "/api/coverage/demo-8/nope.bin")[0] == 404


@pytest.mark.parametrize(
    "path",
    [
        "/api/installation/..%2F..%2Fetc",
        "/api/installation/%2e%2e",
        "/api/coverage/demo-8/..%2Fcoverage.bin",
        "/api/envelope/demo-787/..%2FA/cls.bin",
        "/api/object/..%2F..%2Fsite%2Fassets%2Fx.stl",
        "/../../etc/passwd",
        "/%2e%2e/%2e%2e/etc/passwd",
    ],
)
def test_traversal_rejected(base: tuple[str, Path], path: str) -> None:
    s, body, _h = get(base[0] + path)
    assert s in (200, 404) and b"root:" not in body
    if path.startswith("/api/"):
        assert s == 404


def test_gated_assets(base: tuple[str, Path]) -> None:
    url, _ = base
    s, body, _h = get(url + "/api/map.stl")
    assert s == 404 and json.loads(body)["error"]
    assert get(url + "/api/object/obj1.stl")[0] == 200
    assert get(url + "/api/object/missing.stl")[0] == 404
    assert b"rule one" in get(url + "/api/rules")[1]
    assert get(url + "/")[1] == b"<html>ui</html>"
    assert get(url + "/api/installation/absent")[0] == 404


def test_crane_sweep_folders(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    write_demo(runs)
    sweep = runs / "design/demo-8/crane+12"
    sweep.mkdir()
    src = runs / "design/demo-8"
    for f in ("coverage.json", "coverage.npz"):
        (sweep / f).write_bytes((src / f).read_bytes())
    srv, _ = serve_in_thread(Store(runs, tmp_path / "local", tmp_path))
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        idx = json.loads(get(url + "/api/index")[1])
        assert next(x for x in idx["layouts"] if x["name"] == "demo-8")["sweeps"] == ["crane+12"]
        assert get(url + "/api/coverage/demo-8/crane+12")[0] == 200
        assert get(url + "/api/coverage/demo-8/crane%2B12/views.bin")[0] == 200
        assert get(url + "/api/coverage/demo-8/crane+99")[0] == 404
    finally:
        srv.shutdown()


CASES_TOML = """
[[case]]
id = "c1"
mesh = ""
placements = [{ name = "a", x = 0.0, y = 0.0, yaw = 0.0 }, { name = "b", held_out = true }]
"""


@pytest.fixture
def jobbed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[str, Jobs]]:
    # The print-only fixture owns its own checkout and must never queue behind a real scan.
    from hangar.runs import retention

    monkeypatch.setattr(retention, "ROOT", tmp_path)
    (tmp_path / "src").mkdir()
    runs, config = tmp_path / "runs", tmp_path / "config"
    write_demo(runs)
    config.mkdir()
    (config / "stations").mkdir()
    (config / "stations/fixed-tls-12.json").write_text("{}")
    site = tmp_path / ".local/site/assets"
    site.mkdir(parents=True)
    (site / "Hangar_model.stl").write_bytes(b"fixture")
    (config / "cases.toml").write_text(CASES_TOML)
    (config / "sensors.toml").write_text('schema = "x"\n[[sensor]]\nid = "s1"\n')

    def argv(s: JobSpec) -> list[str]:
        return [sys.executable, "-c", f"print('ran {s.case}/{s.placement} ds={s.downsample}')"]

    jobs = Jobs(tmp_path, runs, argv=argv, cases=config / "cases.toml")
    srv, _ = serve_in_thread(Store(runs, tmp_path / "local", tmp_path, config), jobs=jobs)
    yield f"http://127.0.0.1:{srv.server_address[1]}", jobs
    srv.shutdown()


def post(url: str, body: object, headers: dict[str, str] | None = None) -> tuple[int, dict]:
    h = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(url, json.dumps(body).encode(), h, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_catalog_site_cases(jobbed: tuple[str, Jobs]) -> None:
    url, _ = jobbed
    cat = json.loads(get(url + "/api/catalog")[1])
    assert cat["sensors"]["sensor"][0]["id"] == "s1" and cat["platforms"] is None
    assert json.loads(get(url + "/api/catalog/sensors")[1])["schema"] == "x"
    assert get(url + "/api/catalog/secrets")[0] == 404
    site = json.loads(get(url + "/api/site")[1])
    assert site["map"] is False and site["search_volume"]["demo-8"]["grid"]["pitch_m"] > 0
    cases = json.loads(get(url + "/api/cases")[1])["case"]
    assert cases[0]["id"] == "c1" and cases[0]["mesh_present"] is True


def test_job_runs_and_logs(jobbed: tuple[str, Jobs]) -> None:
    url, _ = jobbed
    s, job = post(url + "/api/jobs", {"case": "c1", "placement": "a", "layout": "demo-8"})
    assert s == 202 and job["status"] in ("queued", "running")
    for _ in range(100):
        job = json.loads(get(url + f"/api/jobs/{job['id']}")[1])
        if job["status"] not in ("queued", "running"):
            break
        time.sleep(0.05)
    assert job["status"] == "done" and job["returncode"] == 0
    assert job["log"][-1] == "ran c1/a ds=8"
    assert json.loads(get(url + "/api/jobs")[1])["jobs"][0]["id"] == job["id"]


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"case": "c1", "placement": "b", "layout": "demo-8"}, 400),  # held out
        ({"case": "nope", "placement": "a", "layout": "demo-8"}, 400),
        ({"case": "c1", "placement": "a", "layout": "absent"}, 400),
        ({"case": "c1", "placement": "a", "layout": "demo-8", "downsample": 0}, 400),
        ({"case": "c1"}, 400),
    ],
)
def test_job_rejects(jobbed: tuple[str, Jobs], body: dict, code: int) -> None:
    assert post(jobbed[0] + "/api/jobs", body)[0] == code


def test_job_post_needs_local_origin(jobbed: tuple[str, Jobs]) -> None:
    body = {"case": "c1", "placement": "a", "layout": "demo-8"}
    assert post(jobbed[0] + "/api/jobs", body, {"Origin": "https://evil.example"})[0] == 403
    assert post(jobbed[0] + "/api/jobs", body, {"Origin": "http://localhost:5173"})[0] == 202


def test_jobs_off_by_default(base: tuple[str, Path]) -> None:
    url, _ = base
    assert json.loads(get(url + "/api/jobs")[1])["enabled"] is False
    assert post(url + "/api/jobs", {"case": "c1"})[0] == 403


def test_module_projection(base: tuple[str, Path]) -> None:
    url, _ = base
    status, body, _ = get(url + "/api/modules")
    assert status == 200
    rows = json.loads(body)
    assert all(set(row) == {"id", "part", "stage", "status", "purpose"} for row in rows)
    patterns = next(row for row in rows if row["id"] == "design.patterns")
    assert patterns["part"] == "design" and patterns["stage"] == "placement"
    assert patterns["purpose"] and "\n" not in patterns["purpose"]
    assert get(url + "/api/modules/design.patterns")[0] == 404


def test_map_routes(base: tuple[str, Path]) -> None:
    url, _ = base
    assert get(url + "/arch/system-map.html")[0] == 200
    assert json.loads(get(url + "/arch/system-map.json")[1])["modules"]
    assert b"system.envelope.carve" in get(url + "/src/hangar/system/envelope/carve/README.md")[1]
    assert b"Mask resolution" in get(url + "/docs/engineering.md")[1]
    for path in ("/agents/COLLAB.md", "/.local/site/README.md", "/src/hangar/../README.md"):
        assert get(url + path)[0] == 404
    for name in ("hsc.architecture.json", "%2e%2e/config/cases.toml", "private.json"):
        assert get(url + "/arch/" + name)[0] == 404


def test_scan_projection(base: tuple[str, Path]) -> None:
    url, tmp = base
    run = tmp / "runs/scan/test"
    (run / "private").mkdir(parents=True)
    (run / "private/private.json").write_text('{"object":"secret","station_poses":{"hidden":[]}}')
    (run / "summary.json").write_text('{"points":1,"placement":"hidden","score":{"rms_mm":2}}')
    (run / "public/result").mkdir(parents=True)
    ply = b"ply\nformat binary_little_endian 1.0\nelement vertex 1\nend_header\n" + bytes(19)
    (run / "public/result/cloud.ply").write_bytes(ply)
    assert json.loads(get(url + "/api/scans")[1]) == ["test"]
    for prefix in ("/api/jobs/test/files/", "/api/scans/test/"):
        report = get(url + prefix + "report.json")[1]
        assert b"hidden" not in report and b"score" not in report
        assert json.loads(report)["summary"] == {"points": 1}
        assert json.loads(report)["cloud_available"] is True
        assert get(url + prefix + "scan.ply")[1] == ply
        for name in (
            "private/private.json",
            "private.json",
            "score.json",
            "%2e%2e/private/private.json",
            "summary.json",
        ):
            assert get(url + prefix + name)[0] == 404
    assert get(url + "/api/scans/test/points.bin")[1] == bytes(20)
    (run / "public/result/cloud.ply").unlink()
    archived = json.loads(get(url + "/api/scans/test/report.json")[1])
    assert archived["cloud_available"] is False and archived["summary"]["points"] == 1
    assert get(url + "/api/scans/test/points.bin")[0] == 404
    truth = json.loads(get(url + "/api/score/test/offline-truth.json")[1])
    assert set(truth["private"]) == {"station_poses"}
    assert truth["score"]["rms_mm"] == 2 and "hidden" in truth["private"]["station_poses"]
    (run / "public/result/fuse.json").symlink_to(run / "private/private.json")
    assert b"hidden" not in get(url + "/api/scans/test/report.json")[1]
    (run / "rejudge.json").write_text('{"score":{"rms_mm":1.5}}')
    assert json.loads(get(url + "/api/score/test/offline-truth.json")[1])["score"]["rms_mm"] == 1.5


def test_envelope_finishes_while_scan_waits(jobbed: tuple[str, Jobs]) -> None:
    from hangar.runs import retention

    _, jobs = jobbed
    body = {"case": "c1", "placement": "a", "layout": "demo-8"}
    with retention.exclusive():
        scan = jobs.submit({**body, "kind": "scan"})
        envelope = jobs.submit(body)
        deadline = time.monotonic() + 5
        while envelope.status in ("queued", "running") and time.monotonic() < deadline:
            time.sleep(0.02)
        assert envelope.status == "done"
        assert scan.status == "queued"
        jobs.cancel(scan.id)


def test_scan_queue(jobbed: tuple[str, Jobs]) -> None:
    url, jobs = jobbed
    body = {"kind": "scan", "case": "c1", "placement": "a", "layout": "demo-8"}
    status, view = post(url + "/api/jobs", body)
    assert status == 202 and "argv" not in view
    job = jobs.get(view["id"])
    assert job and str(jobs.store.path(job.id) / "scan") in jobs.run_case_argv(job.spec)
    assert post(url + "/api/jobs", {**body, "layout": "../demo-8"})[0] == 400
    assert post(url + "/api/jobs", {**body, "kind": "other"})[0] == 400
    job.log.parent.mkdir(parents=True, exist_ok=True)
    job.log.write_text("private/path\nprogress: cameras\nprogress: envelope\n")
    assert job.view(tail=40)["progress"] == ["progress: envelope"]
    assert "log" not in job.view(tail=40)
    # Live view: what the running scan has written so far, by step (Corey 12/18).
    scan = jobs.store.path(job.id) / "scan"
    assert json.loads(get(url + f"/api/jobs/{job.id}/live")[1])["files"] == []
    (scan / "public/obs/drone-0").mkdir(parents=True)
    (scan / "public/envelope.json").write_text('{"volumes_m3":{}}')
    for r in (0, 1):
        (scan / f"public/plan-{r}.json").write_text(json.dumps({"meta": {"round": r}}))
    (scan / "public/obs/drone-0/cap-00000.npz").write_bytes(b"")
    (scan / "private").mkdir()
    (scan / "private/private.json").write_text('{"object":"secret"}')
    live = json.loads(get(url + f"/api/jobs/{job.id}/live")[1])
    assert live["files"] == ["envelope.json", "drone-plan.json"]
    assert live["obs"]["drone"] == {"drone-0": 1}
    plan = json.loads(get(url + f"/api/jobs/{job.id}/live/drone-plan.json")[1])
    assert plan["meta"]["round"] == 1
    for name in ("score.json", "private.json", "..%2Fprivate%2Fprivate.json"):
        assert get(url + f"/api/jobs/{job.id}/live/{name}")[0] == 404
    assert get(url + "/api/jobs/nope/live")[0] == 404
    # While the pipeline runs, public/ is scratch linked as public.live, followed only into tmp.
    import shutil
    import tempfile

    shutil.rmtree(scan / "public")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "scan_targets.json").write_text('{"patches":[]}')
        (scan / "public.live").symlink_to(tmp)
        assert json.loads(get(url + f"/api/jobs/{job.id}/live")[1])["files"] == [
            "scan_targets.json"
        ]
        (scan / "public.live").unlink()
        (scan / "public.live").symlink_to(scan / "private")
        assert json.loads(get(url + f"/api/jobs/{job.id}/live")[1])["files"] == []


def test_bom_allowlist(base: tuple[str, Path]) -> None:
    url, tmp = base
    folder = tmp / "runs/bom/example"
    folder.mkdir(parents=True)
    for name in ("bom.json", "sensor-config.json", "compliance.json", "private.json"):
        (folder / name).write_text('{"assembly":"example"}')
        assert get(url + "/api/bom/example/" + name)[0] == (404 if name == "private.json" else 200)
    assert json.loads(get(url + "/api/index")[1])["assemblies"] == [
        "example",
        "fixture-2",
        "fixture-4",
    ]
    (folder.parent / "index.json").write_text('{"assemblies":["example"]}')
    (folder.parent / "catalog.json").write_text('{"products":[{"id":"instrument"}]}')
    assert json.loads(get(url + "/api/bom")[1])["assemblies"] == ["example"]
    assert json.loads(get(url + "/api/bom/example")[1])["compliance"]["assembly"] == "example"
    assert json.loads(get(url + "/api/catalog/instrument")[1])["id"] == "instrument"


def test_demo_hardware(base: tuple[str, Path]) -> None:
    url, _ = base
    assert len(json.loads(get(url + "/api/bom")[1])["assemblies"]) == 2
    assert json.loads(get(url + "/api/bom/fixture-2")[1])["exports"] == ["bom.csv"]
    assert get(url + "/api/bom/fixture-2/bom.csv")[0] == 200
    assert get(url + "/api/bom/fixture-2/bom.pdf")[0] == 404
    assert get(url + "/api/bom/%2e%2e/bom.csv")[0] == 404
    assert json.loads(get(url + "/api/catalog/fixture-camera")[1])["status"] == "fixture"


def test_evaluation(base: tuple[str, Path]) -> None:
    url, tmp = base
    folder = tmp / "runs/design/demo-8"
    (folder / "painted.json").write_text('{"stats":{"area_m2":20}}')
    assert json.loads(get(url + "/api/evaluation/demo-8")[1]) == {
        "painted": {"stats": {"area_m2": 20}}
    }
    assert get(url + "/api/evaluation/demo-8/private.json")[0] == 404


def test_evaluation_and_exposure_reports(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    write_demo(runs)
    design = runs / "design/demo-8"
    case = runs / "cases/demo-787/A"
    for folder, kind in ((design, "multiview"), (design, "painted"), (case, "exposure")):
        (folder / f"{kind}.json").write_text(json.dumps({"schema": f"hsc.{kind}/1"}))
        np.savez_compressed(folder / f"{kind}.npz", mask=np.array([[0, 2**31]], dtype=np.uint32))
    (design / "occlusion.json").write_text('{"schema":"hsc.occlusion/1"}')
    srv, _ = serve_in_thread(Store(runs, tmp_path / "local"))
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        idx = json.loads(get(url + "/api/index")[1])
        layout = next(x for x in idx["layouts"] if x["name"] == "demo-8")
        assert layout["evaluations"] == ["multiview", "painted", "occlusion"]
        placement = next(c for c in idx["cases"] if c["case"] == "demo-787")["placements"][0]
        assert placement["exposure"] is True
        for route in ("multiview/demo-8", "painted/demo-8", "exposure/demo-787/A"):
            status, body, _ = get(url + "/api/" + route)
            assert status == 200
            assert json.loads(body)["arrays"]["mask"] == {"dtype": "uint32", "shape": [1, 2]}
            status, body, headers = get(url + "/api/" + route + "/mask.bin")
            assert status == 200 and headers["X-Dtype"] == "uint32"
            assert headers["X-Shape"] == "1,2"
            np.testing.assert_array_equal(np.frombuffer(body, dtype="<u4"), [0, 2**31])
            assert get(url + "/api/" + route + "/missing.bin")[0] == 404
        assert get(url + "/api/occlusion/demo-8")[0] == 200
        assert get(url + "/api/occlusion/demo-8/mask.bin")[0] == 404
        assert get(url + "/api/painted/demo-4")[0] == 404
        assert get(url + "/api/exposure/demo-787/A/..%2Fsecret.bin")[0] == 404
    finally:
        srv.shutdown()


def test_report_metadata_without_server(tmp_path: Path) -> None:
    folder = tmp_path / "design" / "layout"
    folder.mkdir(parents=True)
    (folder / "multiview.json").write_text('{"arrays":{"mask":"camera bits"}}')
    np.savez_compressed(folder / "multiview.npz", mask=np.array([2**31], dtype=np.uint32))
    store = Store(tmp_path, tmp_path / "local")
    report = studies.read(folder, "multiview")
    assert report is not None
    assert report["arrays"] == {"mask": {"dtype": "uint32", "shape": [1]}}
    assert report["array_notes"] == {"mask": "camera bits"}
    result = store.array(folder / "multiview.npz", "mask")
    assert result is not None
    data, headers = result
    assert headers == {"X-Dtype": "uint32", "X-Shape": "1"}
    assert np.frombuffer(data, dtype="<u4")[0] == 2**31
    assert studies.read(folder, "unknown") is None
    assert studies.read(folder, "painted") is None
    assert store.index()["layouts"][0]["evaluations"] == ["multiview"]


def test_plan_alias(base: tuple[str, Path]) -> None:
    url, _ = base
    plan = json.loads(get(url + "/api/plan")[1])
    assert plan == json.loads(get(url + "/arch/system-map.json")[1])["plan"]
    assert any(row["id"] == "SHELL.run" for row in plan["rows"])


def test_bom_revision_summary(base: tuple[str, Path]) -> None:
    url, tmp = base
    path = tmp / "runs/bom/index.json"
    index = json.loads(path.read_text())
    index["assemblies"][1].update(revision_id="example", min_confidence="placeholder")
    path.write_text(json.dumps(index))
    view = json.loads(get(url + "/api/bom?revision_id=example")[1])["summary"]
    assert view["assembly"] == "fixture-4" and view["sensor_count"] == 4
    assert view["min_confidence"] == "placeholder" and view["unpriced"] == 1
    assert (view["low_usd"], view["total_usd"], view["high_usd"]) == (320, 400, 480)
    assert json.loads(get(url + "/api/bom?revision_id=other")[1])["summary"]["total_usd"] is None


def test_upload_selected_layout(jobbed: tuple[str, Jobs]) -> None:
    url, jobs = jobbed
    req = urllib.request.Request(
        url + "/api/jobs?layout=demo-8",
        b"solid demo vertex endsolid",
        {"Content-Type": "model/stl"},
    )
    with urllib.request.urlopen(req) as response:
        view = json.load(response)
    job = jobs.get(view["id"])
    assert job and job.spec.layout == "demo-8" and job.spec.installation.parent.name == "demo-8"


def test_stage_freshness_and_last_run(jobbed: tuple[str, Jobs]) -> None:
    url, jobs = jobbed
    assert json.loads(get(url + "/api/index")[1])["stages"]["ENV"]["state"] == "unknown"
    job = jobs.submit({"case": "c1", "placement": "a", "layout": "demo-8"})
    for _ in range(100):
        if job.status == "done":
            break
        time.sleep(0.05)
    assert job.status == "done"
    prefix = url + "/api/index?run_id=" + job.id
    stages = json.loads(get(prefix)[1])["stages"]
    assert stages["SCENE"] == {"state": "current", "last_run": job.id}
    assert stages["SCAN"]["state"] == "missing"
    other = json.loads(get(prefix + "&revision_id=" + "b" * 64)[1])
    assert other["stages"]["SCENE"] == {"state": "stale", "last_run": None}


def test_same_case_two_layouts(jobbed: tuple[str, Jobs]) -> None:
    url, jobs = jobbed

    def write_envelope(s: JobSpec) -> list[str]:
        output = jobs.store.path(s.uid) / "cases" / s.case / s.placement
        output.mkdir(parents=True)
        (output / "envelope.json").write_text(json.dumps({"layout": s.layout}))
        return [sys.executable, "-c", "pass"]

    jobs.argv = write_envelope
    pair = [
        jobs.submit({"case": "c1", "placement": "a", "layout": name})
        for name in ("demo-4", "demo-8")
    ]
    for _ in range(100):
        if all(job.status == "done" for job in pair):
            break
        time.sleep(0.05)
    assert pair[0].revision != pair[1].revision
    rows = json.loads(get(url + "/api/index")[1])["case_runs"]
    assert {r["layout"]: r["run_id"] for r in rows} == {j.spec.layout: j.id for j in pair}
    pair[0].spec.installation.write_text("{}")
    assert [r["run_id"] for r in json.loads(get(url + "/api/index")[1])["case_runs"]] == [
        pair[1].id
    ]
    for job in pair:
        path = url + "/api/envelope/c1/a?run_id=" + job.id
        assert json.loads(get(path)[1])["layout"] == job.spec.layout
    assert get(url + "/api/envelope/c1/a?run_id=unknown")[0] == 404


def test_failed_score_retains_download_and_sensor_table(jobbed: tuple[str, Jobs]) -> None:
    url, jobs = jobbed

    def simulate_failure(s: JobSpec) -> list[str]:
        scan = jobs.store.path(s.uid) / "scan"
        output = scan / "public/result"
        output.mkdir(parents=True)
        (output / "cloud.ply").write_bytes(b"ply\n")
        (output / "fuse.json").write_text('{"sensors":["scanner"]}')
        (scan / "summary.json").write_text('{"score_error":"forced failure"}')
        return [sys.executable, "-c", "pass"]

    jobs.argv = simulate_failure
    job = jobs.submit({"case": "c1", "placement": "a", "layout": "demo-8", "kind": "scan"})
    for _ in range(100):
        if job.status == "failed":
            break
        time.sleep(0.05)
    assert job.status == "failed" and job.reason == "forced failure"
    files = url + f"/api/jobs/{job.id}/files/"
    assert get(files + "scan.ply")[1] == b"ply\n"
    assert json.loads(get(files + "report.json")[1])["sensors"] == ["scanner"]
    stages = json.loads(get(url + f"/api/index?run_id={job.id}")[1])["stages"]
    assert stages["SCAN"]["state"] == "current" and stages["SCORE"]["state"] == "missing"


def test_viewport_aircraft(base: tuple[str, Path]) -> None:
    url, root = base
    assets = root / "local/site/assets"
    assets.mkdir()
    (assets / "b787_10.stl").write_bytes(b"aircraft")
    (assets / "other.stl").write_bytes(b"unlisted")
    assert "b787" in json.loads(get(url + "/api/index")[1])["objects"]
    assert get(url + "/api/object/b787.stl")[1] == b"aircraft"
    assert get(url + "/api/object/other.stl")[0] == 404
    (root / "local/objects/obj1/model.stl").unlink()
    (root / "local/objects/obj1/model.stl").symlink_to(assets / "other.stl")
    assert get(url + "/api/object/obj1.stl")[0] == 404


def test_scan_report_platform_poses(base: tuple[str, Path]) -> None:
    url, tmp = base
    run = tmp / "runs/scan/joint2"
    (run / "public/ground").mkdir(parents=True)
    (run / "summary.json").write_text('{"points":1}')
    (run / "public/installation.json").write_text('{"name":"multiview8c03"}')
    (run / "public/ground/poses.json").write_text('{"poses":[{"method":"wall resection"}]}')
    report = json.loads(get(url + "/api/scans/joint2/report.json")[1])
    assert report["summary"]["installation"] == "multiview8c03"
    assert report["platform_poses"] == {"ground": [{"method": "wall resection"}]}


def test_score_coverage_map(base: tuple[str, Path]) -> None:
    url, tmp = base
    run = tmp / "runs/scan/mapped"
    run.mkdir(parents=True)
    (run / "summary.json").write_text('{"points":1}')
    assert get(url + "/api/score/mapped/coverage-map.json")[:2] == (200, b"null")
    (run / "coverage-map.json").write_text('{"regions":[]}')
    np.savez(run / "coverage-map.npz", dist_mm=np.array([1.0, 9.0], dtype=np.float32))
    assert json.loads(get(url + "/api/score/mapped/coverage-map.json")[1]) == {"regions": []}
    status, body, head = get(url + "/api/score/mapped/coverage-map.dist_mm.bin")
    assert status == 200 and head["X-Dtype"] == "float32" and len(body) == 8


def test_scan_motion(base: tuple[str, Path]) -> None:
    url, tmp = base
    run = tmp / "runs/scan/joint"
    (run / "public/result").mkdir(parents=True)
    (run / "summary.json").write_text('{"points":1}')
    (run / "public/result/cloud.ply").write_bytes(b"ply\n")
    assert get(url + "/api/scans/joint/motion.json")[0] == 404
    (run / "motion.json").write_text('{"schema":"hsc.motion/1","vehicles":[]}')
    assert json.loads(get(url + "/api/scans/joint/motion.json")[1])["schema"] == "hsc.motion/1"


def test_scan_planner_input(base: tuple[str, Path]) -> None:
    url, tmp = base
    run = tmp / "runs/scan/planned"
    (run / "public/result").mkdir(parents=True)
    (run / "summary.json").write_text('{"points":1}')
    assert get(url + "/api/scans/planned/scan_targets.json")[0] == 404
    (run / "public/scan_targets.json").write_text('{"schema":"hsc.scan_targets/1","patches":[]}')
    (run / "public/envelope.json").write_text('{"volumes_m3":{"unresolved":2.0}}')
    assert json.loads(get(url + "/api/scans/planned/scan_targets.json")[1])["patches"] == []
    assert (
        json.loads(get(url + "/api/scans/planned/envelope.json")[1])["volumes_m3"]["unresolved"]
        == 2.0
    )


def test_scan_envelope_grid(base: tuple[str, Path]) -> None:
    url, tmp = base
    run = tmp / "runs/scan/gridded"
    (run / "public").mkdir(parents=True)
    (run / "summary.json").write_text('{"points":1}')
    assert get(url + "/api/scans/gridded/envelope.cls.bin")[0] == 404
    np.savez(run / "public/envelope.npz", cls=np.array([1, 2, 3], dtype=np.int8))
    assert get(url + "/api/scans/gridded/envelope.cls.bin")[1] == b"\x01\x02\x03"


def test_scan_points_fused_ply(base: tuple[str, Path]) -> None:
    url, tmp = base
    run = tmp / "runs/scan/fused"
    (run / "public/result").mkdir(parents=True)
    (run / "summary.json").write_text('{"points":1}')
    head = b"ply\nformat binary_little_endian 1.0\nelement vertex 1\n" + b"".join(
        b"property " + t + b"\n"
        for t in (
            b"float x",
            b"float y",
            b"float z",
            b"uchar sensor",
            b"uchar platform",
            b"uint scan",
        )
    )
    rec = np.array([(1.0, 2.0, 3.0, 4, 1, 5)], dtype="<f4,<f4,<f4,u1,u1,<u4").tobytes()
    (run / "public/result/cloud.ply").write_bytes(head + b"end_header\n" + rec)
    pts = np.frombuffer(get(url + "/api/scans/fused/points.bin")[1], "<f4")
    assert pts.tolist() == [1.0, 2.0, 3.0, 4.0, 5.0]


def test_stop_ends_job_children() -> None:
    """Stop in the UI cancels a job: its System subprocesses must end with it."""
    import os
    import subprocess

    from hangar.lab.jobs import _stop

    code = (
        "import subprocess, sys, time\n"
        "c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "print(c.pid, flush=True)\n"
        "time.sleep(60)\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", code], stdout=subprocess.PIPE, start_new_session=True
    )
    assert proc.stdout is not None
    child = int(proc.stdout.readline())
    _stop(proc)
    proc.wait(10)
    for _ in range(50):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            return
        stat = Path(f"/proc/{child}/stat")  # Linux: an unreaped orphan is a zombie, already ended
        if stat.is_file() and stat.read_text().split()[2] == "Z":
            return
        time.sleep(0.1)
    raise AssertionError("child still running")
