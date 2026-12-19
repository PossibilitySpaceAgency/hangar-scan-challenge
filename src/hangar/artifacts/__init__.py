"""Typed artifacts exchanged between firewall parts (design spec § Code structure)."""

from hangar.artifacts.coverage import CoverageMap
from hangar.artifacts.envelope import (
    CANDIDATE,
    CELL_CLASS,
    EXCLUDED,
    RULED_OUT,
    UNRESOLVED,
    Envelope,
    GridSpec,
    Region,
)
from hangar.artifacts.installation import Installation, InstalledCamera
from hangar.artifacts.measurements import CHANGE, NO_CHANGE, NO_DATA, Measurements

__all__ = [
    "CANDIDATE",
    "CELL_CLASS",
    "CHANGE",
    "CoverageMap",
    "EXCLUDED",
    "NO_CHANGE",
    "NO_DATA",
    "RULED_OUT",
    "UNRESOLVED",
    "Envelope",
    "GridSpec",
    "InstalledCamera",
    "Installation",
    "Measurements",
    "Region",
]
