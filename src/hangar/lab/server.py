"""Local HTTP server for GMR-HSC-UI. Binds 127.0.0.1 only.

Serves artifact files and config data, computes nothing, and imports no part. The one
write path is POST /api/jobs, which queues a case run as a subprocess (see jobs.py).
"""

from __future__ import annotations

import argparse
import json
import re
import threading
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import numpy as np

from hangar.lab import hardware, layouts, live, projection, scans, studies, viewport
from hangar.lab.jobs import JobError, Jobs, load_cases

REPO = Path(__file__).resolve().parents[3]
_NAME = re.compile(r"^[A-Za-z0-9+][A-Za-z0-9.+_-]{0,80}$")  # "+" for crane+12 sweeps
_MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".map": "application/json",
}


def _safe(*parts: str) -> bool:
    return all(_NAME.match(p) and ".." not in p for p in parts)


class Store:
    """Resolves API names to files. Names are whitelisted tokens, never paths."""

    def __init__(
        self, runs: Path, local: Path, dist: Path | None = None, config: Path | None = None
    ) -> None:
        self.runs = runs.resolve()
        self.local = local.resolve()
        self.dist = (dist or runs / "ui-dist").resolve()
        self.config = (config or REPO / "config").resolve()

    def _json(self, path: Path) -> Any:
        return json.loads(path.read_text())

    def index(self) -> dict[str, Any]:
        layouts, cases = [], []
        design = self.runs / "design"
        if design.is_dir():
            for d in sorted(p for p in design.iterdir() if p.is_dir() and _safe(p.name)):
                layouts.append(
                    {
                        "name": d.name,
                        "installation": (d / "installation.json").is_file(),
                        "coverage": _has_cov(d),
                        "mounts": (d / "mounts.json").is_file(),
                        "evaluations": [
                            k
                            for k in studies.EVALUATIONS
                            if (d / f"{k}.json").is_file()
                            and (d / f"{k}.json").resolve() == d / f"{k}.json"
                        ],
                        "sweeps": sorted(
                            p.name
                            for p in d.iterdir()
                            if p.is_dir() and _safe(p.name) and _has_cov(p)
                        ),
                    }
                )
        croot = self.runs / "cases"
        if croot.is_dir():
            for c in sorted(p for p in croot.iterdir() if p.is_dir() and _safe(p.name)):
                pls = []
                for p in sorted(q for q in c.iterdir() if q.is_dir() and _safe(q.name)):
                    pls.append(
                        {
                            "placement": p.name,
                            "envelope": (p / "envelope.json").is_file(),
                            "measurements": (p / "measurements.json").is_file(),
                            "score": (p / "score.json").is_file(),
                            "scan_targets": (p / "scan_targets.json").is_file()
                            and (p / "scan_targets.json").resolve() == p / "scan_targets.json",
                            "exposure": (p / "exposure.json").is_file()
                            and (p / "exposure.json").resolve() == p / "exposure.json",
                        }
                    )
                cases.append({"case": c.name, "placements": pls})
        out: dict[str, Any] = {
            "assemblies": sorted(
                p.parent.name
                for p in self.runs.glob("bom/*/bom.json")
                if _safe(p.parent.name) and p.resolve() == p
            ),
            "layouts": layouts,
            "cases": cases,
            "objects": sorted(k for k in viewport.meshes(self.local) if _safe(k)),
            "case_runs": viewport.case_runs(self.runs, self.config),
            "map": (self.local / "site/assets/Hangar_model.stl").is_file(),
            "rules": (self.local / "site/challenge-digest.md").is_file(),
        }
        for key, rel in (
            ("design_summary", "design/summary.json"),
            ("cases_summary", "cases/summary.json"),
        ):
            f = self.runs / rel
            out[key] = self._json(f) if f.is_file() else None
        return out

    def folder(self, kind: str, a: str, b: str | None = None) -> Path | None:
        if not _safe(a) or (b is not None and not _safe(b)):
            return None
        root = {
            "design": self.runs / "design" / a / (b or ""),
            "case": self.runs / "cases" / a / (b or ""),
        }
        d = root.get(kind)
        return d if d and d.is_dir() else None

    def catalog(self) -> dict[str, Any]:
        """config/{sensors,platforms,optics}.toml as JSON, unchanged apart from the format."""
        out: dict[str, Any] = {
            "source": "config/*.toml (hand-maintained; grades in config/README.md)"
        }
        out["products"] = hardware.products(self.runs / "bom")
        for name in CATALOG:
            f = self.config / f"{name}.toml"
            out[name] = tomllib.loads(f.read_text()) if f.is_file() else None
        return out

    def cases(self) -> dict[str, Any]:
        """Case ids, placements and fault entries from config/cases.toml, plus mesh presence."""
        f = self.config / "cases.toml"
        spec = tomllib.loads(f.read_text()) if f.is_file() else {}
        cases = [
            {**c, "mesh_present": not c.get("mesh") or (self.config.parent / c["mesh"]).is_file()}
            for c in load_cases(f)
        ]
        return {"case": cases, "fault": spec.get("fault", [])}

    def site(self) -> dict[str, Any]:
        """What the Scene stage can know from files: map bounds, search grid, crane x.

        Measured from the map STL and the design coverage files; no Site code runs here.
        """
        stl = self.local / "site/assets/Hangar_model.stl"
        out: dict[str, Any] = {"map": stl.is_file(), "map_bounds_m": None, "triangles": None}
        if stl.is_file():
            b = _stl_bounds(stl)
            if b is not None:
                out["triangles"], lo, hi = b
                out["map_bounds_m"] = {"min": lo, "max": hi}
        grids: dict[str, Any] = {}
        for d in sorted((self.runs / "design").glob("*/coverage.json")):
            if _safe(d.parent.name):
                c = self._json(d)
                grids[d.parent.name] = {
                    "grid": c.get("grid"),
                    "crane_x_m": c.get("crane_x_m"),
                    "denominator_cells": c.get("denominator_cells"),
                    "cells_roof_cavity": (c.get("stats") or {}).get("cells_roof_cavity"),
                }
        out["search_volume"] = grids
        out["note"] = (
            "Bounds measured from the map file. Search grid, crane x and cell counts come from "
            "runs/design/*/coverage.json. Part labels are not served yet (Site owns them)."
        )
        return out

    @staticmethod
    def array(npz: Path, name: str) -> tuple[bytes, dict[str, str]] | None:
        if not npz.is_file() or not _safe(name):
            return None
        with np.load(npz, allow_pickle=False) as z:
            if name not in z.files:
                return None
            a = z[name]
        dtype = "bool" if a.dtype == np.bool_ else a.dtype.name
        a = np.ascontiguousarray(
            a.astype(np.uint8) if a.dtype == np.bool_ else a.astype(a.dtype.newbyteorder("<"))
        )
        return a.tobytes(), {"X-Dtype": dtype, "X-Shape": ",".join(str(s) for s in a.shape)}


CATALOG = ("sensors", "platforms", "optics")


def _has_cov(d: Path) -> bool:
    return (d / "coverage.json").is_file() and (d / "coverage.npz").is_file()


def _stl_bounds(path: Path) -> tuple[int, list[float], list[float]] | None:
    """Triangle count and axis bounds of a binary STL; None for ASCII or malformed files."""
    raw = path.read_bytes()
    if len(raw) < 84:
        return None
    n = int(np.frombuffer(raw, "<u4", 1, 80)[0])
    if len(raw) != 84 + 50 * n or n == 0:
        return None
    rec = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    v = np.frombuffer(raw, rec, n, 84)["v"].reshape(-1, 3)
    r = lambda a: [round(float(x), 3) for x in a]  # noqa: E731
    return n, r(v.min(0)), r(v.max(0))


def _local_origin(value: str | None) -> bool:
    if not value:
        return True
    host = urlparse(value).hostname if "//" in value else value.rsplit(":", 1)[0]
    return host in ("127.0.0.1", "localhost", "[::1]", "::1")


class Handler(BaseHTTPRequestHandler):
    store: Store
    jobs: Jobs | None

    def log_message(self, format: str, *args: Any) -> None:  # quiet
        pass

    def _send(
        self, code: int, body: bytes, ctype: str, headers: dict[str, str] | None = None
    ) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        if headers and "X-Dtype" in headers:
            self.send_header("Access-Control-Expose-Headers", "X-Dtype, X-Shape")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj: Any, code: int = 200) -> None:
        self._send(code, json.dumps(obj).encode(), "application/json")

    def _404(self, why: str = "not found") -> None:
        self._json({"error": why}, 404)

    def _file(self, path: Path, ctype: str) -> None:
        if not path.is_file():
            self._404(path.name + " absent")
            return
        self._send(200, path.read_bytes(), ctype)

    def parameter(self, key: str, default: str = "") -> str:
        return parse_qs(urlparse(self.path).query, keep_blank_values=True).get(key, [default])[0]

    def case_folder(self, case: str, placement: str) -> Path | None:
        run_id = self.parameter("run_id")
        if run_id:
            return projection.case_folder(self.store.runs, run_id, case, placement)
        return self.store.folder("case", case, placement)

    def do_GET(self) -> None:
        try:
            self._route(unquote(urlparse(self.path).path))
        except (OSError, ValueError, KeyError) as e:
            self._json({"error": type(e).__name__}, 500)

    def _route(self, path: str) -> None:
        s = self.store
        if path.endswith(".md"):
            doc = projection.map_document(path)
            return self._file(doc, "text/plain; charset=utf-8") if doc else self._404()
        if path.startswith("/arch/"):
            if path not in ("/arch/system-map.html", "/arch/system-map.json", "/arch/roi.html"):
                return self._404()
            asset = REPO / path.lstrip("/")
            return self._file(asset, _MIME[asset.suffix])
        if not path.startswith("/api/"):
            return self._static(path)
        seg = [p for p in path[5:].split("/") if p != ""]
        if any(
            not _safe(p.removesuffix(".bin").removesuffix(".stl")) for p in seg if p != "map.stl"
        ):
            return self._404("bad name")
        n = len(seg)
        if (
            seg[:1] == ["scans"]
            or seg[0:1] == ["score"]
            and (seg[-1] == "offline-truth.json" or seg[-1].startswith("coverage-map."))
            or (n == 4 and seg[0] == "jobs" and seg[2] != "live")
        ):
            return scans.route(self, seg)
        if seg[:1] == ["bom"] or (n == 2 and seg[0] == "catalog" and seg[1] not in CATALOG):
            return hardware.route(self, seg)
        if seg and seg[0] in (*studies.EVALUATIONS, "exposure"):
            return studies.route(self, seg)
        if n == 2 and seg[0] == "evaluation":
            folder = s.folder("design", seg[1])
            if folder is None:
                return self._404()
            files = {k: folder / f"{k}.json" for k in ("painted", "multiview", "occlusion")}
            return self._json(
                {k: s._json(p) for k, p in files.items() if p.is_file() and p.resolve() == p}
            )
        if seg == ["layout-files"]:  # U5 stopgap
            return layouts.route_get(self)
        if seg == ["plan"]:
            return self._json(s._json(REPO / "arch/system-map.json")["plan"])
        if seg == ["index"]:
            return self._json(
                {
                    **s.index(),
                    **projection.stages(
                        s.runs, self.parameter("run_id"), self.parameter("revision_id")
                    ),
                }
            )
        if seg == ["map.stl"]:
            return self._file(s.local / "site/assets/Hangar_model.stl", "model/stl")
        if seg == ["catalog"]:
            return self._json(s.catalog())
        if n == 2 and seg[0] == "catalog" and seg[1] in CATALOG:
            return self._json(s.catalog()[seg[1]])
        if seg == ["modules"]:
            return self._json(projection.modules())
        if seg == ["site"]:
            return self._json(s.site())
        if seg == ["cases"]:
            return self._json(s.cases())
        if seg and seg[0] == "jobs":
            return self._jobs_get(seg[1:])
        if seg == ["rules"]:
            return self._file(s.local / "site/challenge-digest.md", "text/markdown; charset=utf-8")
        if n == 2 and seg[0] == "object" and seg[1].endswith(".stl"):
            mesh = viewport.meshes(s.local).get(seg[1][:-4])
            return self._file(mesh, "model/stl") if mesh else self._404()
        if n >= 2 and seg[0] in ("installation", "coverage", "mounts"):
            d = s.folder("design", seg[1])
            if d is None:
                return self._404()
            if seg[0] == "mounts" and n == 2:
                return self._file(d / "mounts.json", "application/json")
            if seg[0] == "installation" and n == 2:
                return self._file(d / "installation.json", "application/json")
            if n == 2:
                return self._file(d / "coverage.json", "application/json")
            if n == 3 and seg[2].endswith(".bin"):
                return self._array(d / "coverage.npz", seg[2][:-4])
            if seg[0] == "coverage" and n in (3, 4):  # crane sweep: coverage/<layout>/<sweep>
                sw = s.folder("design", seg[1], seg[2])
                if sw is None:
                    return self._404()
                if n == 3:
                    return self._file(sw / "coverage.json", "application/json")
                if seg[3].endswith(".bin"):
                    return self._array(sw / "coverage.npz", seg[3][:-4])
        if n >= 3 and seg[0] in ("envelope", "measurements", "score", "scan_targets"):
            d = self.case_folder(seg[1], seg[2])
            if d is None:
                return self._404()
            if n == 3:
                artifact = d / f"{seg[0]}.json"
                if artifact.resolve() != artifact:
                    return self._404()
                return self._file(artifact, "application/json")
            if n == 4 and seg[3].endswith(".bin") and seg[0] not in ("score", "scan_targets"):
                return self._array(d / f"{seg[0]}.npz", seg[3][:-4])
        self._404()

    def _jobs_get(self, rest: list[str]) -> None:
        if len(rest) in (2, 3) and rest[1] == "live":  # what a running scan has written so far
            jobs = self.jobs
            job = jobs.get(rest[0]) if jobs else None
            if jobs is None or job is None or job.spec.kind != "scan":
                return self._404("no such scan job")
            return live.route(self, jobs.store.path(job.id) / "scan", rest[2:])
        if len(rest) > 1:
            return self._404()
        if self.jobs is None:
            return self._json({"enabled": False, "jobs": []})
        if not rest:
            return self._json({"enabled": True, "jobs": [j.view() for j in self.jobs.list()]})
        job = self.jobs.get(rest[0]) if len(rest) == 1 else None
        return self._json(job.view(tail=40)) if job else self._404("no such job")

    def do_POST(self) -> None:
        try:
            self._post(urlparse(self.path).path)
        except (OSError, ValueError, KeyError) as e:
            self._json({"error": type(e).__name__}, 500)

    def _post(self, path: str) -> None:
        # Local browser only: reject cross-site and DNS-rebinding requests.
        if not _local_origin(self.headers.get("Origin")) or not _local_origin(
            self.headers.get("Host")
        ):
            return self._json({"error": "local origin only"}, 403)
        if self.jobs is None:
            return self._json({"error": "jobs disabled (--demo or --no-jobs)"}, 403)
        seg = [p for p in path.split("/") if p]
        if seg == ["api", "jobs"]:
            if self.headers.get_content_type() in ("model/stl", "application/octet-stream"):
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 < size <= 256 * 1024**2:
                    return self._json({"error": "STL must be between 1 byte and 256 MiB"}, 413)
                try:
                    return self._json(
                        self.jobs.upload(
                            self.rfile.read(size), self.parameter("layout", "recommended")
                        ).view(),
                        202,
                    )
                except JobError as e:
                    return self._json({"error": str(e)}, 400)
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                return self._json({"error": "send application/json"}, 415)
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 <= size <= 4096:
                return self._json({"error": "body too large"}, 413)
            try:
                body = json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(body, dict):
                    raise JobError("body must be a JSON object")
                job = self.jobs.submit(body)
            except (JobError, json.JSONDecodeError) as e:
                return self._json({"error": str(e)}, 400)
            return self._json(job.view(), 202)
        if len(seg) == 4 and seg[:2] == ["api", "layout-files"] and seg[3] == "study":
            return layouts.route_post(self, seg[2]) if _NAME.match(seg[2]) else self._404()
        if len(seg) == 4 and seg[:2] == ["api", "jobs"] and seg[3] == "cancel":
            job = self.jobs.cancel(seg[2])
            return self._json(job.view()) if job else self._404("no such job")
        self._404()

    def _array(self, npz: Path, name: str) -> None:
        r = self.store.array(npz, name)
        if r is None:
            return self._404("no such array")
        self._send(200, r[0], "application/octet-stream", r[1])

    def _static(self, path: str) -> None:
        dist = self.store.dist
        rel = path.lstrip("/") or "index.html"
        f = (dist / rel).resolve()
        if not f.is_relative_to(dist) or not f.is_file():
            f = dist / "index.html"
        if not f.is_file():
            return self._send(
                404, b"UI not built: run `npm ci && npm run build` in ui/", "text/plain"
            )
        self._send(200, f.read_bytes(), _MIME.get(f.suffix, "application/octet-stream"))


class ViewerServer(ThreadingHTTPServer):
    # Chromium can request all vendor chunks, fonts and artifact arrays in a burst.
    request_queue_size = 64


def make_server(store: Store, port: int = 0, jobs: Jobs | None = None) -> ThreadingHTTPServer:
    handler = type("H", (Handler,), {"store": store, "jobs": jobs})
    return ViewerServer(("127.0.0.1", port), handler)


def serve_in_thread(
    store: Store, port: int = 0, jobs: Jobs | None = None
) -> tuple[ThreadingHTTPServer, threading.Thread]:
    srv = make_server(store, port, jobs)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, t


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="GMR-HSC-UI local server (127.0.0.1 only)")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--runs", type=Path, default=REPO / "runs")
    ap.add_argument("--local", type=Path, default=REPO / ".local")
    ap.add_argument("--dist", type=Path, default=None, help="built UI (default runs/ui-dist)")
    ap.add_argument(
        "--demo", action="store_true", help="serve synthetic fixtures from runs/ui-demo"
    )
    ap.add_argument("--no-jobs", action="store_true", help="read-only: refuse POST /api/jobs")
    a = ap.parse_args(argv)
    runs = a.runs
    if a.demo:
        from hangar.lab.demo import write_demo

        runs = a.runs / "ui-demo"
        write_demo(runs)
    store = Store(runs, a.local, a.dist or a.runs / "ui-dist")
    jobs = None if a.demo or a.no_jobs else Jobs(REPO, runs)
    srv = make_server(store, a.port, jobs)
    print(
        f"GMR-HSC-UI on http://127.0.0.1:{srv.server_address[1]}  runs={runs}  "
        f"jobs={'on' if jobs else 'off'}",
        flush=True,
    )
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
