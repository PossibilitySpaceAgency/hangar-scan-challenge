"""Validate Sim input before capture. No geometry is passed to System."""

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import trimesh

HANGAR_INTERIOR = ((-40.0, -36.0, 0.0), (40.0, 36.0, 31.51))
"""Published interior (metres, z up). The sample 787's gear dips 10 mm into the floor, so
crossing the interior only adds a warning to the report."""
HANGAR_OUTER = ((-40.5, -36.5, -0.5), (40.5, 36.5, 31.51))
"""Outside the shell: the upload cannot be in this hangar's frame, so the job fails."""


def validate_object(path: Path) -> dict[str, Any]:
    """Check the upload is a usable STL inside the hangar. Returns facts for the report."""
    try:
        mesh = trimesh.load_mesh(path, file_type="stl", process=False)
    except Exception as exc:  # trimesh raises many types for bad files
        raise ValueError(f"could not read the STL: {exc}") from exc
    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
        raise ValueError("the STL has no triangles")
    v = np.asarray(mesh.vertices)
    if not np.isfinite(v).all():
        raise ValueError("the STL has non-finite vertices")
    lo, hi = v.min(axis=0), v.max(axis=0)
    olo, ohi = np.asarray(HANGAR_OUTER[0]), np.asarray(HANGAR_OUTER[1])
    if (lo < olo).any() or (hi > ohi).any():
        raise ValueError(
            "the object reaches outside the hangar (x ±40.5, y ±36.5, z −0.5 to 31.5 m); "
            f"its bounds are {lo.round(3).tolist()} to {hi.round(3).tolist()} m. "
            "Upload the object in the hangar's world frame, in metres."
        )
    ilo, ihi = np.asarray(HANGAR_INTERIOR[0]), np.asarray(HANGAR_INTERIOR[1])
    depth = float(max((ilo - lo).max(), (hi - ihi).max(), 0.0))
    warnings = []
    if depth > 0:
        warnings.append(f"the object reaches {1000 * depth:.0f} mm into the hangar walls or floor")
    return dict(
        triangles=int(len(mesh.faces)),
        bounds_m=[lo.tolist(), hi.tolist()],
        area_m2=float(mesh.area),
        bytes=path.stat().st_size,
        warnings=warnings,
    )


if __name__ == "__main__":
    try:
        facts = validate_object(Path(sys.argv[1]))
    except ValueError as exc:
        sys.exit(str(exc))
    sys.stdout.write(json.dumps(facts))
