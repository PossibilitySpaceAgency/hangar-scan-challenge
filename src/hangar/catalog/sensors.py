"""Read config/sensors.toml and turn an area-camera entry plus a lens/mode choice into
kernel intrinsics, keeping the grade and source of every value used.

Catalog part: reads datasheet-derived data only. Fails loudly on a missing value; it never
fills one in.
"""

from __future__ import annotations

import math
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hangar.kernel.camera import Intrinsics

ROOT = Path(__file__).resolve().parents[3]
SENSORS_TOML = ROOT / "config/sensors.toml"
GRADES = ("spec", "vendor", "third-party", "derived", "assumption", "measured")


class CatalogError(ValueError):
    """A catalog value the caller needs is missing, ambiguous or malformed."""


@dataclass(frozen=True)
class Graded:
    """One value with its grade (config/README.md) and source."""

    v: Any
    grade: str
    src: str
    cond: str | None = None

    @staticmethod
    def parse(raw: Any, where: str) -> Graded:
        if not isinstance(raw, dict) or "v" not in raw or "grade" not in raw:
            raise CatalogError(f"{where}: expected {{v, grade, src}}, got {raw!r}")
        if raw["grade"] not in GRADES:
            raise CatalogError(f"{where}: unknown grade {raw['grade']!r}")
        return Graded(raw["v"], raw["grade"], str(raw.get("src", "")), raw.get("cond"))

    def to_dict(self) -> dict[str, Any]:
        d = {"v": self.v, "grade": self.grade, "src": self.src}
        if self.cond:
            d["cond"] = self.cond
        return d


@dataclass(frozen=True)
class Mode:
    width_px: int
    height_px: int
    label: str


@dataclass(frozen=True)
class CameraOptics:
    """Kernel intrinsics for one product + lens/mode, and where each number came from."""

    optics_id: str
    product_id: str
    intrinsics: Intrinsics
    values: dict[str, Graded]
    """Every value used or derived: resolution, pitch, focal, FOVs, model crops."""
    price_usd: Graded | None
    notes: tuple[str, ...] = field(default=())

    def to_dict(self) -> dict[str, Any]:
        k = self.intrinsics
        hfov, vfov = k.fov_deg
        return {
            "optics_id": self.optics_id,
            "product_id": self.product_id,
            "model": {
                "width_px": k.width_px,
                "height_px": k.height_px,
                "pixel_pitch_m": k.pixel_pitch_m,
                "focal_m": k.focal_m,
                "hfov_deg": round(hfov, 3),
                "vfov_deg": round(vfov, 3),
                "ifov_mrad": round(1e3 * k.ifov_rad, 5),
            },
            "values": {name: g.to_dict() for name, g in self.values.items()},
            "price_usd": self.price_usd.to_dict() if self.price_usd else None,
            "notes": list(self.notes),
        }


def load_sensors(path: str | Path = SENSORS_TOML) -> dict[str, dict[str, Any]]:
    with open(path, "rb") as f:
        data = tomllib.load(f)
    out: dict[str, dict[str, Any]] = {}
    for entry in data.get("sensor", []):
        if entry["id"] in out:
            raise CatalogError(f"duplicate sensor id {entry['id']!r}")
        out[entry["id"]] = entry
    return out


def parse_modes(resolution: Graded) -> list[Mode]:
    """'7424x5568 (41 MP, 4:3); 7680x4320 (8K)' -> modes with their labels."""
    modes = []
    for part in str(resolution.v).split(";"):
        m = re.fullmatch(r"\s*(\d+)\s*[x×]\s*(\d+)\s*(?:\((.*)\))?\s*", part)
        if not m:
            raise CatalogError(f"cannot parse resolution {part!r}")
        modes.append(Mode(int(m.group(1)), int(m.group(2)), (m.group(3) or "").strip()))
    return modes


def _pick_mode(modes: list[Mode], mode: str | None, where: str) -> Mode:
    if mode is None:
        if len(modes) != 1:
            raise CatalogError(f"{where}: {len(modes)} resolution modes; choose one")
        return modes[0]
    hits = [m for m in modes if mode.lower() in m.label.lower()]
    if len(hits) != 1:
        labels = [m.label for m in modes]
        raise CatalogError(f"{where}: mode {mode!r} matches {len(hits)} of {labels}")
    return hits[0]


def _graded(d: dict[str, Any], key: str, where: str) -> Graded | None:
    return Graded.parse(d[key], f"{where}.{key}") if key in d else None


def camera_optics(
    choice: dict[str, Any], sensors: dict[str, dict[str, Any]] | None = None
) -> CameraOptics:
    """Build intrinsics from a lens/mode choice (one [[optics]] table, see README).

    Model: undistorted pinhole. Focal length is the choice's graded `focal_mm`, or with
    `focal = "from-fov"` the pinhole focal that reproduces the horizontal FOV. Each image
    axis is then cropped so the pinhole FOV never exceeds a graded FOV for that axis, so
    the model never claims more field than the datasheet. GSD is range x pitch / focal.
    """
    sensors = load_sensors() if sensors is None else sensors
    oid = choice.get("id")
    pid = choice.get("product")
    if not oid or not pid:
        raise CatalogError(f"optics choice needs id and product: {choice!r}")
    where = f"optics {oid}"
    if pid not in sensors:
        raise CatalogError(f"{where}: product {pid!r} not in the catalog")
    entry = sensors[pid]
    if entry.get("modality") != "area-camera":
        raise CatalogError(f"{where}: {pid} is {entry.get('modality')!r}, not area-camera")

    values: dict[str, Graded] = {}
    res = _graded(entry, "resolution", pid)
    pitch = _graded(entry, "pixel_pitch_um", pid)
    if res is None or pitch is None:
        raise CatalogError(f"{where}: catalog entry {pid} lacks resolution or pixel_pitch_um")
    mode = _pick_mode(parse_modes(res), choice.get("mode"), where)
    values["resolution"] = Graded(
        f"{mode.width_px}x{mode.height_px}", res.grade, res.src, mode.label or None
    )
    values["pixel_pitch_um"] = pitch
    p_m = float(pitch.v) * 1e-6

    # FOVs: the choice may override the catalog (a mode-specific spec), never silently.
    fov_h = _graded(choice, "fov_h_deg", where) or _graded(entry, "fov_h_deg", pid)
    fov_v = _graded(choice, "fov_v_deg", where) or _graded(entry, "fov_v_deg", pid)
    if fov_h:
        values["fov_h_deg"] = fov_h
    if fov_v:
        values["fov_v_deg"] = fov_v

    focal_mm = _graded(choice, "focal_mm", where)
    rule = choice.get("focal")
    if (focal_mm is None) == (rule is None):
        raise CatalogError(f"{where}: give exactly one of focal_mm or focal = 'from-fov'")
    if focal_mm is not None:
        f_m = float(focal_mm.v) * 1e-3
        values["focal_mm"] = focal_mm
    elif rule == "from-fov":
        if fov_h is None:
            raise CatalogError(f"{where}: focal = 'from-fov' needs fov_h_deg")
        half_w = mode.width_px * p_m / 2
        f_m = half_w / math.tan(math.radians(float(fov_h.v)) / 2)
        values["focal_mm"] = Graded(
            round(f_m * 1e3, 4),
            "derived",
            f"pinhole: (width_px x pitch / 2) / tan(fov_h_deg / 2) = {mode.width_px} x {pitch.v} um",
        )
    else:
        raise CatalogError(f"{where}: unknown focal rule {rule!r}")

    w_px, h_px = mode.width_px, mode.height_px
    notes = []
    for axis, fov in (("width_px", fov_h), ("height_px", fov_v)):
        if fov is None:
            continue
        n = w_px if axis == "width_px" else h_px
        limit = 2 * f_m * math.tan(math.radians(float(fov.v)) / 2) / p_m
        if n > limit + 1:
            cropped = int(math.floor(limit))
            values[f"model_{axis}"] = Graded(
                cropped,
                "derived",
                f"pinhole crop to the graded FOV: 2 f tan({fov.v}/2) / pitch; sensor has {n} px",
            )
            notes.append(
                f"{axis} cropped {n} -> {cropped} so the pinhole model does not exceed {fov.v} deg"
            )
            if axis == "width_px":
                w_px = cropped
            else:
                h_px = cropped

    price = None
    pr = entry.get("price", {})
    if "point_usd" in pr:
        grade = "third-party" if pr.get("basis") == "distributor" else "vendor"
        price = Graded(pr["point_usd"], grade, str(pr.get("src", "")), pr.get("note"))
    if choice.get("note"):
        notes.append(str(choice["note"]))
    intr = Intrinsics(width_px=w_px, height_px=h_px, pixel_pitch_m=p_m, focal_m=f_m)
    return CameraOptics(str(oid), str(pid), intr, values, price, tuple(notes))


def load_optics(path: str | Path) -> dict[str, dict[str, Any]]:
    """[[optics]] tables keyed by id."""
    with open(path, "rb") as f:
        data = tomllib.load(f)
    out: dict[str, dict[str, Any]] = {}
    for o in data.get("optics", []):
        if o.get("id") in out:
            raise CatalogError(f"duplicate optics id {o.get('id')!r}")
        out[o["id"]] = o
    return out
