"""Sim: fixed-camera change masks rendered from the map plus the object (part sim)."""

from hangar.sim.cameras.capture import Faults, Placement, capture, place_object
from hangar.sim.cameras.render import pixel_grid_rays, render_range

__all__ = ["Faults", "Placement", "capture", "pixel_grid_rays", "place_object", "render_range"]
