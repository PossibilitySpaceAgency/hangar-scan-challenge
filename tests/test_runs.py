"""Run identity, partial success, dependency freshness and queue isolation."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from hangar.runs import RunQueue, Store, artifact_state, digest, freeze, verify_revision
from hangar.runs.record import validate_record
from hangar.runs.revision import validate_revision

FIXTURES = Path(__file__).parent / "fixtures/runs"


@pytest.fixture
def revision():
    return json.loads((FIXTURES / "revision.json").read_text())


def test_examples(revision):
    validate_revision(revision)
    record = json.loads((FIXTURES / "record.json").read_text())
    validate_record(record)
    assert record["revision_id"] == revision["revision_id"]
    assert artifact_state(record, "cloud", record["artifacts"]["cloud"]["inputs"]) == "current"
    assert artifact_state(record, "score", {}) == "missing"
    assert artifact_state({}, "cloud", {}) == "unknown"


def test_two_layouts_same_placement(tmp_path):
    paths = [tmp_path / name for name in ("layout", "map", "stage", "profile")]
    for p in paths:
        p.write_text(p.name)
    kwargs: dict[str, Any] = dict(
        installation=paths[0],
        map_path=paths[1],
        stage_config=paths[2],
        catalog=paths[3:],
        code="test",
    )
    store = Store(tmp_path)
    placement = {"scenario": digest("opaque")}
    a = freeze(**kwargs)
    run_a = store.create(a, placement)
    paths[0].write_text("changed optics")
    with pytest.raises(ValueError):
        verify_revision(a, **kwargs)
    b = freeze(**kwargs)
    run_b = store.create(b, placement)
    assert a["revision_id"] != b["revision_id"]
    for run in (run_b, run_a):
        uid = run["run_id"]
        store.update(uid, state="running", stage="design")
        (store.path(uid) / "coverage").write_text(run["revision_id"])
        rev = a if run == run_a else b
        deps = {k: rev["inputs"][k] for k in ("installation", "map")}
        store.update(
            uid,
            state="complete",
            stage="design",
            artifacts={"coverage": dict(path="coverage", inputs=deps, available=True)},
        )
    assert store.list()[0]["run_id"] == run_b["run_id"]
    previous = store.last_run(a["revision_id"])
    assert previous and previous["run_id"] == run_a["run_id"]
    current = store.last_run(b["revision_id"])
    method = freeze(**kwargs, method={"carve": 2})
    for config, state in ((a, "stale"), (b, "current"), (method, "current")):
        expected = {k: config["inputs"][k] for k in ("installation", "map")}
        assert artifact_state(current, "coverage", expected) == state
    assert artifact_state(current, "coverage", {}) == "unknown"
    assert (store.path(run_a["run_id"]) / "coverage").read_text() == a["revision_id"]


def test_parallel_acceptance(tmp_path, revision):
    with ThreadPoolExecutor(max_workers=4) as workers:
        records = list(workers.map(lambda _: Store(tmp_path).create(revision, {}), range(12)))
    assert sorted(r["sequence"] for r in records) == list(range(1, 13))
    store = Store(tmp_path)
    for row in store.list():
        store.update(row["run_id"], state="running", stage="scan")
        store.update(row["run_id"], state="complete", stage="scan")
    last = store.last_run(revision["revision_id"])
    assert last and last["sequence"] == 12


def test_failed_score_retains_cloud(tmp_path, revision):
    store = Store(tmp_path)
    uid = store.create(revision, {})["run_id"]
    with pytest.raises(ValueError):
        store.update(uid, state="complete", stage="scan")
    cloud = store.path(uid) / "scan.ply"
    cloud.touch()
    store.update(
        uid,
        state="running",
        stage="scan",
        artifacts={
            "cloud": dict(
                path=cloud.name, available=True, inputs={"revision": revision["revision_id"]}
            )
        },
    )
    store.update(uid, state="failed", stage="judge", reason="unavailable")
    saved = store.get(uid)
    assert saved and saved["artifacts"]["cloud"]["available"]
    with pytest.raises(ValueError):
        store.update(uid, state="running", stage="scan")
    cloud.unlink()
    saved = store.get(uid)
    assert saved and not saved["artifacts"]["cloud"]["available"]


def test_containment_and_tampering(tmp_path, revision):
    store = Store(tmp_path)
    uid = store.create(revision, {})["run_id"]
    folder = store.path(uid)
    (folder / "link").symlink_to(tmp_path)
    for bad in ("../escape", "/foo", "private/file", "private.json", "link/file"):
        with pytest.raises(ValueError):
            store.update(
                uid,
                state="running",
                stage="scan",
                artifacts={"bad": dict(path=bad, available=False, inputs={})},
            )
    with pytest.raises(ValueError):
        store.path("../escape")
    with pytest.raises(ValueError):
        store.create(revision, {"scenario": "not a hash"})
    (folder / "revision.json").write_text(json.dumps(dict(revision, revision_id=digest("wrong"))))
    with pytest.raises(ValueError):
        store.get(uid)


def test_queue_survives_failure():
    queue = RunQueue()
    done = threading.Event()
    events = []

    def fail():
        events.append(1)
        raise RuntimeError

    queue.submit(fail)
    queue.submit(lambda: events.append(2))
    queue.submit(done.set)
    assert done.wait(3)
    assert events == [1, 2]


def test_map_override_rejected_before_freeze_and_sim(monkeypatch, tmp_path):
    from hangar.runs import freeze_config
    from hangar.site import map_path

    repo = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("HSC_HANGAR_MAP", str(tmp_path / "different.stl"))
    with pytest.raises(ValueError, match="published hangar"):
        freeze_config(repo, repo / "config/layouts/recommended.installation.json")
    with pytest.raises(ValueError, match="published hangar"):
        map_path()


def test_reject_21st_installed_sensor_before_queue(tmp_path):
    from hangar.runs.revision import check_scan

    repo = Path(__file__).resolve().parents[1]
    installation = repo / "config/layouts/recommended.installation.json"
    check_scan(repo, installation)
    data = json.loads(installation.read_text())
    data["cameras"].append({**data["cameras"][0], "id": "one-more"})
    path = tmp_path / "21.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="21 counted"):
        check_scan(repo, path)


def test_release_evidence_requires_matching_revisions(tmp_path, revision):
    from hangar.runs.release import compare, evidence

    a, b = tmp_path / "cli", tmp_path / "http"
    report = {"schema": "hsc.run_report/1", "revision_id": revision["revision_id"]}
    for folder in (a, b):
        folder.mkdir()
        (folder / "scan.ply").write_bytes(b"fixture")
        (folder / "report.json").write_text(json.dumps(report))
    assert [r["result"] for r in compare(a, b)["checks"]] == ["pass", "unverified"]
    (b / "scan.ply").write_bytes(b"other")
    assert compare(a, b)["checks"][0]["result"] == "fail"
    (b / "report.json").write_text(json.dumps({**report, "revision_id": digest("different")}))
    with pytest.raises(ValueError, match="revision"):
        compare(a, b)
    with pytest.raises(ValueError, match="evidence"):
        evidence("S4", revision["revision_id"], "pass", "")


def test_kill_and_restart(tmp_path, revision):
    import subprocess
    import sys

    code = """
import json, sys, threading
from pathlib import Path
from hangar.runs import RunQueue, Store
root = Path(sys.argv[1])
store = Store(root)
queue = RunQueue(root / ".queue")
started = threading.Event()
def work():
    store.update("first", state="running", stage="scan")
    started.set()
    threading.Event().wait()
for uid in ("first", "second"):
    store.create(json.loads(sys.argv[2]), {}, run_id=uid)
    queue.submit(work, {"run_id":uid})
started.wait()
print("ready", flush=True)
threading.Event().wait()
"""
    proc = subprocess.Popen(
        [sys.executable, "-c", code, str(tmp_path), json.dumps(revision)],
        stdout=subprocess.PIPE,
        text=True,
    )
    store = Store(tmp_path)
    try:
        assert proc.stdout and proc.stdout.readline().strip() == "ready"
        RunQueue(tmp_path / ".queue")
        assert [r["state"] for r in store.list()] == ["queued", "running"]
    finally:
        proc.kill()
        proc.wait(timeout=5)
    RunQueue(tmp_path / ".queue")
    RunQueue(tmp_path / ".queue")
    assert len(store.list()) == 2
    assert all(r["state"] == "failed" and "restart" in r["reason"] for r in store.list())
