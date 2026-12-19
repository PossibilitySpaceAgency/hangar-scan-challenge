"""Named projections of pipeline artifacts. Never serve arbitrary files below a run."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from hangar.lab.jobs import load_cases
from hangar.runs import Store, digest, file_hash, freeze_config

if TYPE_CHECKING:
    from hangar.lab.server import Handler


def read(path: Path) -> dict[str, Any]:
    if not path.is_file() or path.resolve() != path:
        return {}
    return json.loads(path.read_text())


def index(root: Path) -> dict[str, Path]:
    files = sorted(root.glob("**/summary.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    return {
        str(p.parent.relative_to(root)): p.parent
        for p in files
        if p.resolve() == p
        and all(
            re.fullmatch(r"[\w+][\w.+-]{0,80}", s, re.ASCII) and ".." not in s
            for s in p.parent.relative_to(root).parts
        )
    }


def project(row: dict[str, Any], keys: str) -> dict[str, Any]:
    return {k: row[k] for k in keys.split() if k in row}


def preview(folder: Path) -> Path | None:
    path = folder / "points.bin"
    if not path.is_file() or path.resolve() != path:
        return None
    size = path.stat().st_size
    return path if 0 < size <= 2_000_000 and size % 20 == 0 else None


def playback(root: Path, config: Path) -> dict[str, dict[str, str]]:
    """Recover only matched camera and joint jobs from the current local suite."""
    layout = "multiview8c03"
    installation = root / "design" / layout / "installation.json"
    if not (root / "local-playback").is_dir() or not installation.is_file():
        return {}
    current = freeze_config(config.parent, installation)
    base = root / "local-playback"
    journals = [
        p
        for p in base.iterdir()
        if p.is_dir() and p.resolve() == p and re.fullmatch("[a-f0-9]{64}", p.name)
    ]
    results = {}
    for journal in sorted(journals, key=lambda p: p.name == current["revision_id"]):
        if compatible(journal, config, current):
            results.update(_pairs(root, config, journal, layout))
    if results:
        return results
    # Any backend or config fix moves the revision digest and would orphan every saved
    # replay. For display only, fall back to the newest recorded suite and say so.
    for journal in sorted(journals, key=lambda p: p.stat().st_mtime):
        for name, row in _pairs(root, config, journal, layout).items():
            results[name] = {**row, "revision": journal.name, "earlier": "1"}
    return results


def compatible(journal: Path, config: Path, current: dict[str, Any]) -> bool:
    """The lab hashes the submission prose too. Reconstruct the original digest for display only."""
    if journal.name == current["revision_id"]:
        return True
    marker = journal / "writeup.sha256"
    if not marker.is_file() or marker.resolve() != marker:
        return False
    original = marker.read_text()
    if not re.fullmatch("[a-f0-9]{64}", original):
        return False
    hashes = [
        file_hash(p) for p in config.glob("*.toml") if p.name not in {"cases.toml", "writeup.toml"}
    ]
    catalog = digest(sorted([*hashes, original]))
    return digest({**current["inputs"], "catalog": catalog}) == journal.name


def _pairs(root: Path, config: Path, journal: Path, layout: str) -> dict[str, dict[str, str]]:
    revision = journal.name
    store = Store(root)
    cases = config / "cases.toml"
    suite = file_hash(cases)
    results = {}
    for case in load_cases(cases):
        name = case["id"]
        pose = next(
            (p for p in case["placements"] if p["name"] == "a" and not p.get("held_out")), None
        )
        if not case.get("mesh") or not pose:
            continue
        ids = {}
        for kind in ("case", "scan"):
            marker = journal / f"{name}-{kind}"
            if marker.is_file() and marker.resolve() == marker:
                ids[kind] = marker.read_text()
        if len(ids) != 2 or not all(re.fullmatch("[a-f0-9]{20}", v) for v in ids.values()):
            continue
        mesh = config.parent / case["mesh"]
        if not mesh.is_file():
            continue
        scenario = [(pose.get("x", 0), pose.get("y", 0), pose.get("yaw", 0)), file_hash(mesh)]
        for kind, uid in ids.items():
            row = store.get(uid)
            expected = digest(scenario + ([suite] if kind == "case" else []))
            if (
                not row
                or row["state"] != "complete"
                or row["revision_id"] != revision
                or row["inputs"].get("scenario") != expected
                or row["stage"] != kind
                or not row["artifacts"].get("score", {}).get("available")
            ):
                break
        else:
            folder = store.path(ids["scan"]) / "scan"
            if preview(folder) and (folder / "motion.json").is_file():
                results[name] = dict(
                    env=ids["case"], scan=ids["scan"], layout=layout, placement="a"
                )
    return results


def telemetry(folder: Path) -> dict[str, Any]:
    public = folder / "public"
    summary = project(
        read(folder / "summary.json"), "object stage points rays scan_time_s collisions wall_s"
    )
    rounds = []
    for entry in read(folder / "sim-log.json").get("rounds", []):
        sensors = {
            k: project(
                v,
                "instrument_s scans targets battery_wh battery_pct captures flown_m battery_used",
            )
            for k, v in entry.get("sensors", {}).items()
        }
        rounds.append({**project(entry, "acquisition platform collisions"), "sensors": sensors})
    observations = [read(p) for p in sorted(public.glob("obs/*/*/scan.json"))]
    # Which fixed-camera installation the run used (UX-039): runs count only for that installation.
    if inst := read(public / "installation.json").get("name"):
        summary["installation"] = inst
    ply = public / "result/cloud.ply"
    return {
        "summary": summary,
        "preview_available": preview(folder) is not None,
        "cloud_available": ply.is_file() and ply.resolve() == ply,
        # Joint runs keep each platform's own poses in public/<platform>/poses.json (UX-036).
        "platform_poses": {
            d.name: read(d / "poses.json").get("poses", [])
            for d in sorted(public.iterdir() if public.is_dir() else [])
            if (d / "poses.json").is_file()
        },
        "sensors": read(public / "result/fuse.json").get("sensors", []),
        "rounds": rounds,
        "poses": read(public / "poses.json").get("poses", []),
        "observations": [o for o in observations if o.get("schema") == "hsc.scan/1"],
        "registration": read(public / "registration.json"),  # drone ICP convergence (pose quality)
        "fuse": read(public / "result/fuse.json"),
        "coverage": read(public / "result/coverage.json"),
    }


def judge(folder: Path) -> dict[str, Any]:
    # `run_scan.py --rejudge --out RUN` writes rejudge.json beside score.json: the newer one wins,
    # so older runs pick up Judge additions (part centroids, UX-016) without a rescan.
    again, first = folder / "rejudge.json", folder / "score.json"
    if again.is_file() and (not first.is_file() or again.stat().st_mtime >= first.stat().st_mtime):
        return read(again).get("score", {})
    return read(first) or read(folder / "summary.json").get("score", {})


def offline(folder: Path, runs: dict[str, Path]) -> dict[str, Any]:
    return {
        "label": "Offline truth · Judge",
        "score": judge(folder),
        "private": project(read(folder / "private/private.json"), "station_poses"),
        "suite": [
            {"run": name, **project(judge(d), "coverage_3mm coverage_100mm rms_mm")}
            for name, d in runs.items()
        ],
    }


PLY_TYPES = {
    b"float": "<f4", b"float32": "<f4", b"double": "<f8", b"uchar": "u1", b"uint8": "u1",
    b"ushort": "<u2", b"uint16": "<u2", b"uint": "<u4", b"uint32": "<u4", b"int": "<i4",
}  # fmt: skip


def ply_dtype(header: bytes) -> np.dtype:
    """Vertex record layout from the header: the fused joint-run cloud carries more fields."""
    fields = re.findall(rb"property (\w+) (\w+)\n", header)
    if not fields:  # bare test fixtures: the original fixed-TLS writer's record
        return np.dtype(
            [
                ("x", "<f4"),
                ("y", "<f4"),
                ("z", "<f4"),
                ("sensor", "u1"),
                ("scan", "<u2"),
                ("ray", "<u4"),
            ]
        )
    if any(t not in PLY_TYPES for t, _ in fields):
        raise ValueError("unsupported PLY properties")
    return np.dtype([(name.decode(), PLY_TYPES[t]) for t, name in fields])


def sample(path: Path) -> bytes:
    """Read only a bounded strided view of the fusion writer's packed vertex records."""
    with path.open("rb") as stream:
        header = stream.read(4096).split(b"end_header\n", 1)[0]
    match = re.search(rb"element vertex (\d+)\n", header)
    if not match or b"format binary_little_endian" not in header:
        raise ValueError("unsupported PLY")
    dtype = ply_dtype(header)
    n = int(match[1])
    offset = len(header) + 11
    if path.stat().st_size != offset + n * dtype.itemsize:
        raise ValueError("unexpected vertex format")
    if not n:
        return b""
    pts = np.memmap(path, dtype=dtype, mode="r", offset=offset, shape=(n,))[
        :: (n + 99999) // 100000
    ]
    zero = np.zeros(len(pts), "<f4")
    names = dtype.names or ()
    cols = [pts[k] if k in names else zero for k in ("x", "y", "z", "sensor", "scan")]
    return np.column_stack(cols).astype("<f4").tobytes()


def download(h: Handler, path: Path) -> None:
    with path.open("rb") as f:
        h.send_response(200)
        h.send_header("Content-Type", "application/octet-stream")
        h.send_header("Content-Disposition", 'attachment; filename="scan.ply"')
        h.send_header("Content-Length", str(path.stat().st_size))
        h.end_headers()
        shutil.copyfileobj(f, h.wfile)


def route(h: Handler, seg: list[str]) -> None:
    if seg == ["scans", "playback"]:
        return h._json(playback(h.store.runs, h.store.config))
    return _route_run(h, seg)


def _route_run(h: Handler, seg: list[str]) -> None:
    store = Store(h.store.runs)
    runs = {
        r["run_id"]: (store.path(r["run_id"]) / r["artifacts"]["cloud"]["path"]).parents[2]
        for r in store.list()
        if "cloud" in r["artifacts"]
        and r["artifacts"]["cloud"]["path"].endswith("/public/result/cloud.ply")
    }
    for name, folder in index(h.store.runs / "scan").items():
        if not (store.root / name).exists():
            runs[name] = folder
    if seg == ["scans"]:
        return h._json(list(runs))
    if (
        seg[0] == "jobs"
        and len(seg) == 4
        and seg[2] == "files"
        and seg[3] in ("scan.ply", "report.json")
    ):
        seg = ["scans", seg[1], seg[3]]
    folder = runs.get("/".join(seg[1:-1]))
    if folder is None:
        return h._404()
    if seg[0] == "score":
        return evaluation(h, folder, runs, seg[-1])
    if seg[0] != "scans":
        return h._404()
    if seg[-1] == "report.json":
        return h._json(telemetry(folder))
    return cloud(h, folder, seg[-1])


PLANNER_INPUT = ("scan_targets.json", "envelope.json")


# JSON files beside the cloud: Sim trajectory (U7, evaluation side, D25), the operator run report
# and the planner input the scan actually used (UX-029).
SIDE = {
    "motion.json": "motion.json",
    "run-report.json": "run-report.json",  # tools/run_report.py: operator report, no truth
    **{n: "public/" + n for n in PLANNER_INPUT},
}


def evaluation(h: Handler, folder: Path, runs: dict[str, Path], name: str) -> None:
    """Judge-side files of a run (D25): the offline-truth score and the coverage map."""
    if name == "offline-truth.json":
        return h._json(offline(folder, runs))
    if name == "coverage-map.json":  # tools/coverage_map.py: missed regions for the Score heatmap
        return h._json(read(folder / name) or None)  # null until the map is written (expected)
    if name.startswith("coverage-map.") and name.endswith(".bin"):
        return h._array(folder / "coverage-map.npz", name.removeprefix("coverage-map.")[:-4])
    return h._404()


def cloud(h: Handler, folder: Path, name: str) -> None:
    if name in SIDE:
        data = read(folder / SIDE[name])
        return h._json(data) if data else h._404()
    if name.startswith("envelope.") and name.endswith(".bin"):  # its envelope grid (UX-029)
        return h._array(folder / "public/envelope.npz", name.removeprefix("envelope.")[:-4])
    ply = folder / "public/result/cloud.ply"
    available = ply.is_file() and ply.resolve() == ply
    if name == "scan.ply" and available:
        return download(h, ply)
    if name == "points.bin":
        cached = preview(folder)
        if not cached and not available:
            return h._404()
        data = cached.read_bytes() if cached else sample(ply)
        return h._send(
            200,
            data,
            "application/octet-stream",
            {"X-Dtype": "float32", "X-Shape": f"{len(data) // 20},5"},
        )
    return h._404()
