"""Installation: the frozen output of Design. One definition drives Sim, FOV display and coverage (P2)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from hangar.kernel.camera import Camera, Intrinsics, Pose

SCHEMA = "hsc.installation/1"
_INTRINSIC_KEYS = ("width_px", "height_px", "pixel_pitch_m", "focal_m", "cx_px", "cy_px")
_DISTORTION_KEYS = ("k1", "k2", "k3", "p1", "p2")


@dataclass(frozen=True)
class InstalledCamera:
    id: str
    product_id: str
    """Catalog id from config/sensors.toml, or 'assumed:<name>' for a placeholder."""
    intrinsics: Intrinsics
    pose: Pose
    mount: dict[str, Any] = field(default_factory=dict)
    """Mount kind, the structure it attaches to, clearance and flags (P1)."""

    def camera(self) -> Camera:
        return Camera(self.id, self.intrinsics, self.pose, {"product_id": self.product_id})

    def to_dict(self) -> dict[str, Any]:
        k = self.intrinsics
        intr: dict[str, Any] = {
            key: getattr(k, key) for key in _INTRINSIC_KEYS if getattr(k, key) is not None
        }
        intr.update({key: getattr(k, key) for key in _DISTORTION_KEYS if getattr(k, key) != 0})
        return {
            "id": self.id,
            "product_id": self.product_id,
            "intrinsics": intr,
            "pose": {
                "position": [float(x) for x in self.pose.position],
                "rotation": [[float(x) for x in row] for row in self.pose.rotation],
            },
            "mount": self.mount,
        }

    @staticmethod
    def from_dict(d: dict[str, Any]) -> InstalledCamera:
        pose = Pose(
            np.asarray(d["pose"]["position"], dtype=np.float64),
            np.asarray(d["pose"]["rotation"], dtype=np.float64),
        )
        return InstalledCamera(
            d["id"], d["product_id"], Intrinsics(**d["intrinsics"]), pose, d.get("mount", {})
        )


@dataclass(frozen=True)
class Installation:
    name: str
    cameras: tuple[InstalledCamera, ...]
    crane_x_m: float | None = None
    """Crane bridge x assumed when the installation was designed; None if not modelled."""
    site_modifications: tuple[dict[str, Any], ...] = ()
    bom: tuple[dict[str, Any], ...] = ()
    provenance: dict[str, Any] = field(default_factory=dict)

    def kernel_cameras(self) -> list[Camera]:
        return [c.camera() for c in self.cameras]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "name": self.name,
            "cameras": [c.to_dict() for c in self.cameras],
            "crane_x_m": self.crane_x_m,
            "site_modifications": list(self.site_modifications),
            "bom": list(self.bom),
            "provenance": self.provenance,
        }

    @staticmethod
    def from_dict(d: dict[str, Any]) -> Installation:
        if d.get("schema") != SCHEMA:
            raise ValueError(f"expected schema {SCHEMA}, got {d.get('schema')!r}")
        return Installation(
            d["name"],
            tuple(InstalledCamera.from_dict(c) for c in d["cameras"]),
            d.get("crane_x_m"),
            tuple(d.get("site_modifications", ())),
            tuple(d.get("bom", ())),
            d.get("provenance", {}),
        )

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=1) + "\n")

    @staticmethod
    def load(path: str | Path) -> Installation:
        return Installation.from_dict(json.loads(Path(path).read_text()))
