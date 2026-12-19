"""hangar.artifacts.run_report: operator report from public outputs only (no truth)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from hangar.artifacts import run_report as rr


def write_run(root: Path, *, contacts: list | None = None, total_s: float = 600.0) -> Path:
    pub = root / "public"
    (pub / "result").mkdir(parents=True)
    rng = np.random.default_rng(0)
    n = 40000
    dt = np.dtype(
        [
            ("x", "<f4"),
            ("y", "<f4"),
            ("z", "<f4"),
            ("sensor", "u1"),
            ("platform", "u1"),
            ("sigma_mm", "<f4"),
        ]
    )
    pts = np.zeros(n, dt)
    pts["x"], pts["y"] = rng.uniform(0, 0.4, n), rng.uniform(0, 0.4, n)
    pts["z"] = 0.5
    pts["platform"] = np.arange(n) % 2
    pts["sigma_mm"] = np.where(pts["platform"] == 1, 2.0, 4.5)
    head = (
        f"ply\nformat binary_little_endian 1.0\nelement vertex {n}\n"
        + "".join(
            f"property {t} {k}\n"
            for k, t in [
                ("x", "float"),
                ("y", "float"),
                ("z", "float"),
                ("sensor", "uchar"),
                ("platform", "uchar"),
                ("sigma_mm", "float"),
            ]
        )
        + "end_header\n"
    )
    (pub / "result/cloud.ply").write_bytes(head.encode() + pts.tobytes())
    (pub / "result/fuse.json").write_text(
        json.dumps({"points": n, "sensors": ["ground:a", "drone:b"], "voxel_m": 0.0015})
    )
    targets = {
        "envelope": {"grid": {"pitch_m": 0.5}},
        "patches": [
            {
                "id": 0,
                "centroid_m": [0.2, 0.2, 0.6],
                "normal": [0, 0, 1],
                "area_m2": 1.0,
                "access": "overhead",
            },
            {
                "id": 1,
                "centroid_m": [5.0, 5.0, 0.5],
                "normal": [1, 0, 0],
                "area_m2": 0.5,
                "access": "ground",
            },
        ],
        "gaps": [
            {
                "rank": 0,
                "centroid_m": [3, 3, 0.5],
                "volume_m3": 2.0,
                "contact_m2": 1.0,
                "bbox_min_m": [2, 2, 0],
                "bbox_max_m": [4, 4, 1],
                "access": "ground",
            }
        ],
    }
    (pub / "scan_targets.json").write_text(json.dumps(targets))
    (pub / "platforms.json").write_text(
        json.dumps({"ground": {"budget_min": 30}, "drone": {"endurance_s": 2280, "reserve": 0.2}})
    )
    summary = {"object": "x/model.stl", "stage": "ground-drone", "scan_time_s": {"total": total_s},
               "collisions": contacts or [], "pose_error": {"secret": 1}, "score": {"coverage_3mm": 0.9}}  # fmt: skip
    (root / "summary.json").write_text(json.dumps(summary))
    (root / "private").mkdir()
    (root / "private/private.json").write_text("{}")
    return root


def test_report_reads_no_truth_and_flags_unmeasured_face(tmp_path: Path) -> None:
    run = write_run(tmp_path / "run")
    (run / "private").chmod(0)  # the report must not need private/
    try:
        rep = rr.build(run)
    finally:
        (run / "private").chmod(0o755)
    text = json.dumps(rep)
    assert "pose_error" not in text and "coverage_3mm" not in text
    assert "model.stl" not in text and "object" not in rep  # the case path is truth
    assert rep["schema"] == rr.SCHEMA
    # far face unverified; the near face is measured; the gap has no surface nearby
    assert [z["id"] for z in rep["zones"]] == ["F1"]
    assert rep["gaps"][0]["status"] == "away"
    assert rep["grade3_share"] == 0.681  # expected share within 3 mm, not a sigma <= 3 mm cut
    states = {c["id"]: c["state"] for c in rep["criteria"]}
    assert (
        states["contacts"] == "pass" and states["time"] == "pass" and states["unverified"] == "warn"
    )
    assert rep["verdict"] == "review" and rep["action"]["kind"] == "rescan"


def test_object_contact_fails_and_drives_the_action(tmp_path: Path) -> None:
    run = write_run(
        tmp_path / "run", contacts=[{"with": "object", "vehicle": "spot", "p": [1, 2, 0.5]}]
    )
    rep = rr.build(run)
    assert rep["verdict"] == "fail"
    assert rep["action"]["kind"] == "inspect" and "spot" in rep["action"]["text"]


def test_any_contact_fails(tmp_path: Path) -> None:
    run = write_run(
        tmp_path / "run", contacts=[{"with": "drone-2", "vehicle": "drone-1", "p": [1, 2, 9]}]
    )
    rep = rr.build(run)
    assert rep["verdict"] == "fail" and rep["action"]["kind"] == "inspect"
    assert "drone-2" in rep["action"]["text"]


def test_empty_scan_fails_and_says_explore(tmp_path: Path) -> None:
    run = write_run(tmp_path / "run")
    (run / "public/result/cloud.ply").unlink()
    summary = json.loads((run / "summary.json").read_text())
    summary.update(collisions=None, envelope_m3={"candidate": 0.0, "unresolved": 900.0})
    (run / "summary.json").write_text(json.dumps(summary))
    rep = rr.build(run)
    assert rep["verdict"] == "fail" and rep["action"]["kind"] == "explore"
    assert {c["id"]: c["state"] for c in rep["criteria"]}["found"] == "fail"


def test_station_contacts_and_camera_miss(tmp_path: Path) -> None:
    """Station-style contact logs read like joint ones; points with an empty candidate is review."""
    run = write_run(tmp_path / "run")
    summary = json.loads((run / "summary.json").read_text())
    hit = {"station": 9, "part": "body", "against": "object", "at": [-16.5, -17.0, 0.15]}
    summary.update(collisions=[hit], envelope_m3={"candidate": 0.0, "unresolved": 900.0})
    (run / "summary.json").write_text(json.dumps(summary))
    rep = rr.build(run)
    states = {c["id"]: c["state"] for c in rep["criteria"]}
    assert states["found"] == "warn" and states["contacts"] == "fail"
    assert rep["contacts"][0]["with"] == "object" and rep["contacts"][0]["p"] == hit["at"]
    assert "object for damage" in rep["action"]["text"] and "-16.5" in rep["action"]["text"]


def test_fixed_tls_poses_without_scan_ids(tmp_path: Path) -> None:
    """Fixed-TLS stations write poses with scan None; the report skips ray clearing for them."""
    (tmp_path / "ground").mkdir()
    pose = {"scan": None, "world_from_sensor": np.eye(4).tolist()}
    (tmp_path / "ground/poses.json").write_text(json.dumps({"poses": [pose]}))
    dt = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("platform", "u1"), ("scan", "<u4")])
    org = rr.ray_origins(np.zeros(4, dt), tmp_path)
    assert org is not None and np.isnan(org).all()


def test_mostly_unverified_faces_fail() -> None:
    """More than half the flagged face area unverified fails the run (Corey, 12/18)."""
    whole = {"points": 1000, "grade3_share": 0.9, "sigma_mm": 1.0}
    for unv, state in ((1.0, "pass"), (5.0, "warn"), (6.0, "fail")):
        rows = rr.criteria({}, {}, whole, (unv, 10.0), [])
        assert {c["id"]: c["state"] for c in rows}["unverified"] == state


def test_overrun_fails_time(tmp_path: Path) -> None:
    rep = rr.build(write_run(tmp_path / "run", total_s=4000.0))
    assert {c["id"]: c["state"] for c in rep["criteria"]}["time"] == "fail"


def test_calibration_per_robot_and_raw_fallback(tmp_path: Path) -> None:
    folder = tmp_path / "obs/drone-1"
    folder.mkdir(parents=True)
    rows = [
        {"scan": i, "kind": "scan", "drone": d, "fixes": {"navcam": [0, 0, 0]} if i != 3 else {}}
        for i, d in [(0, 1), (1, 0), (3, 0), (4, 0), (4, 1)]
    ]
    (folder / "meta.json").write_text(json.dumps(rows))
    cloud = np.zeros(6, [("platform", "u1"), ("scan", "u4"), ("sigma_mm", "f8")])
    cloud["sigma_mm"] = 4
    cloud["platform"][1:] = 1
    cloud["scan"][1:] = range(5)
    fuse = {
        "sensors": ["ground:riegl-vz-600i", "drone:photoneo-motioncam3d-l"],
        "registration": {"drone": "navcam+icp"},
    }
    sigma, counts = rr.report_sigma(cloud, tmp_path, fuse)
    assert sigma is not None
    np.testing.assert_allclose(sigma, [2.52, 2.2, 3, 4, 4, 4])
    assert counts == {"ground": 1, "drone-1": 1, "drone-2": 1}
    assert np.all(cloud["sigma_mm"] == 4)
    (folder / "meta.json").unlink()
    sigma, _ = rr.report_sigma(cloud, tmp_path, fuse)
    assert sigma is not None and np.all(sigma[1:] == 4)


def test_calibrated_tiles_and_cloud_share_keep_verdict_rules(tmp_path: Path) -> None:
    run = write_run(tmp_path / "run")
    path = run / "public/result/fuse.json"
    path.write_text(json.dumps({"sensors": ["ground:riegl-vz-600i", "drone:b"]}))
    rep = rr.build(run)
    assert rep["grade3_share"] == 0.788 and rep["sigma_mm_mean"] == 2.42  # P(|e| <= 3 | 2.42 mm)
    assert all(r["grade3_share"] > 0.7 and r["sigma_mm"] < 3 for r in rep["regions"])
    assert rep["method"]["calibration"]["raw_points"] == 20000
    assert next(c for c in rep["criteria"] if c["id"] == "uncertainty")["state"] == "pass"
    assert rep["verdict"] == "review"


def test_rays_through_an_empty_face_clear_it(tmp_path: Path) -> None:
    """A flagged face with no surface is cleared when scanner rays pass through its cell."""
    run = tmp_path / "run"
    pub = run / "public"
    (pub / "result").mkdir(parents=True)
    (pub / "ground").mkdir()
    dt = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("platform", "u1"), ("scan", "<u4")])
    pts = np.zeros(2000, dt)
    pts["x"], pts["y"], pts["z"] = 9.0, np.linspace(4.9, 5.1, 2000), 0.5  # a wall beyond the face
    head = (
        f"ply\nformat binary_little_endian 1.0\nelement vertex {len(pts)}\n"
        + "".join(
            f"property {t} {k}\n"
            for k, t in [
                ("x", "float"),
                ("y", "float"),
                ("z", "float"),
                ("platform", "uchar"),
                ("scan", "uint"),
            ]
        )
        + "end_header\n"
    )
    (pub / "result/cloud.ply").write_bytes(head.encode() + pts.tobytes())
    pose = np.eye(4)
    pose[:3, 3] = (1.0, 5.0, 0.5)
    (pub / "ground/poses.json").write_text(
        json.dumps({"poses": [{"scan": 0, "world_from_sensor": pose.tolist()}]})
    )
    grid = {"origin_m": [-9.75, -9.75, 0.25], "pitch_m": 0.5, "shape": [40, 40, 10]}
    face = {
        "id": 0,
        "centroid_m": [5.0, 5.0, 0.5],
        "normal": [1, 0, 0],
        "area_m2": 1.0,
        "access": "ground",
    }
    (pub / "scan_targets.json").write_text(
        json.dumps({"envelope": {"grid": grid}, "patches": [face], "gaps": []})
    )
    (run / "summary.json").write_text(json.dumps({"scan_time_s": {"total": 60}}))
    rep = rr.build(run)
    assert [z["id"] for z in rep["seen_empty"]] == ["F0"] and not rep["zones"]
