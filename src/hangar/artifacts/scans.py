"""Scan artifacts: the files an acquisition stage exchanges (pipeline README).

Plan (System -> Sim):  ``ScanPlan``, a list of ``ScanRequest``; each names a sensor and its
    windows in the sensor's own frame.
Observation (Sim -> System): one folder per window with ``scan.json`` (``ScanRecord``) and
    ``range.f32`` (float32 metres, NaN = no return), plus pose evidence per sensor.
Pose (System -> System): ``PoseEstimate`` per sensor (or per scan for a moving platform).

Directions are sensor-frame unit vectors. A grid window uses azimuth about +Z from +X and
elevation above XY, row-major (elevation rows, azimuth columns), bin centres. A platform
whose pattern is not a grid (a drone lidar) writes explicit ``dirs.f32`` (n x 3) instead.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

PLAN_SCHEMA = "hsc.scanplan/1"
SCAN_SCHEMA = "hsc.scan/1"
POSE_SCHEMA = "hsc.poses/1"


@dataclass(frozen=True)
class ScanWindow:
    """Rectangular area scan in the sensor frame. Angles in radians."""

    az0: float
    az1: float
    el0: float
    el1: float
    step_rad: float
    setting: str
    """Catalog setting name the step came from, e.g. '1.6 mm @ 10 m'."""

    @property
    def shape(self) -> tuple[int, int]:
        """(rows, columns) of the grid."""
        cols = max(1, int(np.ceil((self.az1 - self.az0) / self.step_rad)))
        rows = max(1, int(np.ceil((self.el1 - self.el0) / self.step_rad)))
        return rows, cols

    @property
    def count(self) -> int:
        r, c = self.shape
        return r * c

    def directions(self, start: int = 0, stop: int | None = None) -> NDArray[np.float32]:
        rows, cols = self.shape
        stop = rows * cols if stop is None else stop
        i = np.arange(start, stop)
        az = self.az0 + (i % cols + 0.5) * self.step_rad
        el = self.el0 + (i // cols + 0.5) * self.step_rad
        return _unit(az, el)


def _unit(az: NDArray[np.floating[Any]], el: NDArray[np.floating[Any]]) -> NDArray[np.float32]:
    ce = np.cos(el)
    return np.column_stack((ce * np.cos(az), ce * np.sin(az), np.sin(el))).astype(np.float32)


@dataclass(frozen=True)
class ScanRequest:
    sensor_id: str
    """Installed sensor (station) id, unique in the installation."""
    product: str
    """Catalog sensor id, e.g. 'leica-rtc700'."""
    windows: tuple[ScanWindow, ...]
    measure_targets: bool = False
    """Also measure every visible fiducial target in the sensor frame (resection input)."""


@dataclass(frozen=True)
class ScanPlan:
    acquisition: str
    requests: tuple[ScanRequest, ...]
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def rays(self) -> int:
        return sum(w.count for r in self.requests for w in r.windows)

    def save(self, path: str | Path) -> None:
        d = {"schema": PLAN_SCHEMA, **asdict(self)}
        Path(path).write_text(json.dumps(d, indent=1) + "\n")

    @staticmethod
    def load(path: str | Path) -> ScanPlan:
        d = json.loads(Path(path).read_text())
        if d.get("schema") != PLAN_SCHEMA:
            raise ValueError(f"expected {PLAN_SCHEMA}")
        reqs = tuple(
            ScanRequest(
                r["sensor_id"],
                r["product"],
                tuple(ScanWindow(**w) for w in r["windows"]),
                bool(r.get("measure_targets", False)),
            )
            for r in d["requests"]
        )
        return ScanPlan(d["acquisition"], reqs, d.get("meta", {}))


@dataclass(frozen=True)
class ScanRecord:
    """What the instrument reports about one scan. No pose: that is System's estimate."""

    sensor_id: str
    product: str
    scan: int
    window: ScanWindow | None
    """None when the folder carries explicit dirs.f32."""
    count: int
    duration_s: float
    """Instrument time for this scan, from the product's point rate and overheads."""
    point_sigma_m: tuple[float, float]
    """Approximate 1-sigma 3D point error a + b*r (m, m/m) from the derated datasheet."""

    def save(self, folder: Path) -> None:
        d = {"schema": SCAN_SCHEMA, **asdict(self)}
        (folder / "scan.json").write_text(json.dumps(d, sort_keys=True) + "\n")

    @staticmethod
    def load(folder: Path) -> ScanRecord:
        d = json.loads((folder / "scan.json").read_text())
        if d.pop("schema", None) != SCAN_SCHEMA:
            raise ValueError(f"{folder}: expected {SCAN_SCHEMA}")
        w = d.pop("window")
        return ScanRecord(
            window=ScanWindow(**w) if w else None, point_sigma_m=tuple(d.pop("point_sigma_m")), **d
        )


def read_scan(folder: Path) -> tuple[ScanRecord, NDArray[np.float32], NDArray[np.float32] | None]:
    """(record, ranges, explicit directions or None). Ranges are memory-mapped."""
    rec = ScanRecord.load(folder)
    ranges = np.memmap(folder / "range.f32", dtype="<f4", mode="r", shape=(rec.count,))
    dirs = None
    if rec.window is None:
        dirs = np.fromfile(folder / "dirs.f32", dtype="<f4").reshape(rec.count, 3)
    elif rec.window.count != rec.count:
        raise ValueError(f"{folder}: window has {rec.window.count} rays, record {rec.count}")
    return rec, ranges, dirs


def scan_folders(obs: Path) -> list[Path]:
    """Every scan folder under an observation directory, in a stable order."""
    return sorted(p.parent for p in obs.rglob("scan.json"))


@dataclass(frozen=True)
class GroundScan:
    """Retained X9 window at one stop. Only complete angular bins are kept."""

    station: int
    window_deg: tuple[float, float, float, float]
    step_rad: float
    scanner: str

    def metadata(self) -> dict[str, Any]:
        if (
            type(self.station) is not int
            or self.station < 0
            or not isinstance(self.scanner, str)
            or not self.scanner
            or not np.isfinite(self.step_rad)
            or self.step_rad <= 0
            or len(self.window_deg) != 4
            or not np.isfinite(self.window_deg).all()
        ):
            raise ValueError("invalid ground scan")
        import math

        a, b, c, d = map(math.radians, self.window_deg)
        if not (a < b and c < d):
            raise ValueError("invalid ground scan window")
        return dict(
            **asdict(self),
            rows=max(1, int((d - c) / self.step_rad)),
            cols=max(1, int((b - a) / self.step_rad)),
        )

    def save(self, folder: Path) -> None:
        data = dict(schema="hsc.ground_scan/1", **self.metadata())
        (folder / "scan.json").write_text(json.dumps(data, allow_nan=False) + "\n")

    @classmethod
    def load(cls, folder: Path) -> GroundScan:
        data = json.loads((folder / "scan.json").read_text())
        if data.pop("schema", None) != "hsc.ground_scan/1":
            raise ValueError("expected hsc.ground_scan/1")
        rows, cols = data.pop("rows", None), data.pop("cols", None)
        data["window_deg"] = tuple(data["window_deg"])
        scan = cls(**data)
        expected = scan.metadata()
        if (rows, cols) != (
            expected["rows"],
            expected["cols"],
        ) or folder.name != f"station-{scan.station}":
            raise ValueError("inconsistent station or grid")
        if (folder / "range.f32").stat().st_size != 4 * rows * cols:
            raise ValueError("incomplete ground scan")
        return scan


@dataclass(frozen=True)
class PoseEstimate:
    sensor_id: str
    world_from_sensor: tuple[tuple[float, ...], ...]
    """4 x 4, metres."""
    method: str
    quality: dict[str, float]
    """Method-specific residuals, e.g. fit_rms_mm, check_max_mm, targets."""
    scan: int | None = None
    """None: valid for every scan of the sensor (a fixed station)."""

    @property
    def matrix(self) -> NDArray[np.float64]:
        return np.asarray(self.world_from_sensor, dtype=np.float64)


def save_poses(path: Path, poses: list[PoseEstimate], rejected: dict[str, str]) -> None:
    d = {"schema": POSE_SCHEMA, "poses": [asdict(p) for p in poses], "rejected": rejected}
    path.write_text(json.dumps(d, indent=1) + "\n")


def load_poses(path: Path) -> tuple[list[PoseEstimate], dict[str, str]]:
    d = json.loads(path.read_text())
    if d.get("schema") != POSE_SCHEMA:
        raise ValueError(f"expected {POSE_SCHEMA}")
    poses = [
        PoseEstimate(
            p["sensor_id"],
            tuple(tuple(r) for r in p["world_from_sensor"]),
            p["method"],
            p["quality"],
            p.get("scan"),
        )
        for p in d["poses"]
    ]
    return poses, d["rejected"]


# --- commercial TLS datasheet facts, parsed from a catalog row ------------------------------

EL_LIMITS_DEG = {"riegl-vz-600i": (-40.0, 65.0)}
"""Upright elevation limits where the vertical FoV alone does not fix them (catalog notes)."""

TARGET_RANGE_M = 75.0
"""RTC700 datasheet p.2: target measurements to 75 m. Used for every TLS (assumption)."""


@dataclass(frozen=True)
class TlsSpec:
    """Public datasheet facts System may plan with and Sim models. Metres, radians, seconds.

    Built by ``from_catalog`` from a ``config/sensors.toml`` row, so every number keeps its
    source there. ``derate`` is ours, not the vendor's (graded ``assumption``).
    """

    product: str
    range_min_m: float
    range_max_m: float
    el_min_rad: float
    el_max_rad: float
    point_rate_hz: float
    settings: dict[str, float]
    """Setting name -> angular step (rad), from spacing at 10 m."""
    noise_table: tuple[tuple[float, float], ...]
    """(range m, 1-sigma random range noise m), from the datasheet."""
    range_accuracy: tuple[float, float]
    """1-sigma range accuracy a + b*r (m, m/m): systematic per setup plus noise."""
    angle_sigma_rad: float
    derate: float = 1.5
    """Multiplier on the published noise and accuracy: they hold at 89 % albedo, best case."""
    window_overhead_s: float = 5.0
    """Assumed per-window time (repositioning, acceleration), not published."""
    target_s: float = 3.0
    """Assumed time per target measurement, not published."""

    def noise_sigma_m(self, r: NDArray[np.float64]) -> NDArray[np.float64]:
        rr, ss = zip(*self.noise_table, strict=True)
        return self.derate * np.interp(r, rr, ss)

    def accuracy_m(self, r: NDArray[np.float64]) -> NDArray[np.float64]:
        a, b = self.range_accuracy
        return self.derate * (a + b * r)

    def point_sigma_m(self, r: NDArray[np.float64]) -> NDArray[np.float64]:
        """Approximate 1-sigma 3D point error, for gates and bands."""
        return np.sqrt(self.accuracy_m(r) ** 2 + 2 * (self.derate * self.angle_sigma_rad * r) ** 2)

    @staticmethod
    def from_catalog(row: dict[str, Any], *, derate: float = 1.5) -> TlsSpec:
        def v(key: str) -> float:
            return float(row[key]["v"])

        if row.get("modality") != "tls":
            raise ValueError(f"{row.get('id')}: not a TLS row")
        fov_v = v("fov_v_deg")
        if row["id"] in EL_LIMITS_DEG:
            el_min, el_max = np.deg2rad(EL_LIMITS_DEG[row["id"]])
        elif fov_v >= 180:  # spinning mirror: one blind cone centred on nadir
            el_min, el_max = np.deg2rad(-90.0 + (360.0 - fov_v) / 2), np.deg2rad(90.0)
        else:
            el_min, el_max = np.deg2rad(-fov_v / 2), np.deg2rad(fov_v / 2)
        settings = {
            s["name"]: float(s["spacing_mm_at_10m"]) / 10_000.0
            for s in row.get("setting", [])
            if "spacing_mm_at_10m" in s
        }
        noise = tuple(
            sorted((float(n["at_m"]), float(n["sigma_mm"]) / 1000) for n in row.get("noise", []))
        )
        acc = {a["kind"]: a for a in row.get("accuracy", [])}
        rng = acc.get("range", {})
        a = float(rng.get("const_mm", 1.0)) / 1000
        b = float(rng.get("ppm", 0.0)) * 1e-6
        if not noise:  # no separate noise rows: take a precision row, else half the accuracy
            prec = acc.get("precision")
            noise = ((float(prec["at_m"]), float(prec["mm"]) / 1000),) if prec else ((10.0, a / 2),)
        angle = np.deg2rad(float(acc.get("angle", {}).get("arcsec", 10.0)) / 3600)
        rate = row.get("point_rate_hz") or row.get("pulse_rate_hz")
        return TlsSpec(
            product=str(row["id"]),
            range_min_m=v("range_min_m"),
            range_max_m=v("range_max_m"),
            el_min_rad=float(el_min),
            el_max_rad=float(el_max),
            point_rate_hz=float(rate["v"]) if rate else 1e6,
            settings=settings,
            noise_table=noise,
            range_accuracy=(a, b),
            angle_sigma_rad=float(angle),
            derate=derate,
        )


# --- fixed station layout (public: nominal stations and surveyed target coordinates) --------

LAYOUT_SCHEMA = "hsc.stations/1"


@dataclass(frozen=True)
class Station:
    id: str
    product: str
    position_m: tuple[float, float, float]
    """Nominal (design) position of the scanner's origin. Truth differs by the install error."""
    mount: str
    """'upright' or 'inverted'."""
    yaw_deg: float = 0.0
    support: str = ""
    """What holds it: 'floor bollard', 'catwalk tripod', 'roof drop'. Priced in the BOM."""

    def nominal_rotation(self) -> NDArray[np.float64]:
        c, s = np.cos(np.deg2rad(self.yaw_deg)), np.sin(np.deg2rad(self.yaw_deg))
        rz = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
        if self.mount == "inverted":
            return rz @ np.diag([1.0, -1.0, -1.0])
        if self.mount != "upright":
            raise ValueError(f"{self.id}: mount {self.mount!r}")
        return rz


@dataclass(frozen=True)
class StationLayout:
    name: str
    stations: tuple[Station, ...]
    targets_m: tuple[tuple[float, float, float], ...]
    """Surveyed target centres: the coordinates System knows. Truth differs by survey error."""
    survey_sigma_m: float
    """1-sigma per axis of the target survey (assumption until a survey method is priced)."""
    notes: str = ""

    def save(self, path: str | Path) -> None:
        d = {"schema": LAYOUT_SCHEMA, **asdict(self)}
        Path(path).write_text(json.dumps(d, indent=1) + "\n")

    @staticmethod
    def load(path: str | Path) -> StationLayout:
        d = json.loads(Path(path).read_text())
        if d.pop("schema", None) != LAYOUT_SCHEMA:
            raise ValueError(f"expected {LAYOUT_SCHEMA}")
        st = tuple(Station(**{**s, "position_m": tuple(s["position_m"])}) for s in d["stations"])
        return StationLayout(
            d["name"],
            st,
            tuple(tuple(t) for t in d["targets_m"]),
            float(d["survey_sigma_m"]),
            d.get("notes", ""),
        )
