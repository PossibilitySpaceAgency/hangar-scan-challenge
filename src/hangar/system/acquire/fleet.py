"""Which robots go: choose the fleet per envelope volume before anything moves (truth-free).

Corey 12/18: "Planner needs to evaluate whether/which bots are appropriate per volume. Small
object don't need drones. A tower wouldn't need Spot."

The ground planner is run once with every target face (access "all") inside the time box. Each
sampled envelope face is then ground-dense (the plan sees it at scan density), drone-able
(overhead role: up-facing, or above the ground robot's reach) or neither. From the shares:

- **Drone off** when the drone-able envelope surface the ground plan leaves is under
  ``drone_min_m2`` (a small or low object: Spot sees almost all of it, tops included). Up-facing
  faces up to one cell above the scanner head count as Spot's, since the envelope over-states
  height by up to a cell. Spot then takes every face.
- **Ground off** when the faces only the ground robot can take (down-facing, low sides) are
  under ``ground_min_share`` and most of the envelope is above its reach (a tower). The drones
  then take every face (role "all").
- Otherwise both go, with the D27 split (ground below, drone tops and high sides).

Shares are of sampled envelope faces, the same targets the planners use, not of the object.
Thresholds are engineering judgement, tuned on the joint-run 3 mm score (see
agents/research/path-eval/README.md); every decision and its numbers go into ``fleet.json``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from hangar.artifacts import Envelope
from hangar.site import HangarMap
from hangar.system.ground import PlanParams, Platform, Scanner, plan
from hangar.system.ground.plan import exposed_faces, search_mask


@dataclass(frozen=True)
class FleetRule:
    drone_min_m2: float = 1.0
    """Drone goes only if the drone-able envelope surface the ground plan leaves (m², envelope
    faces) is at least this. A share would mislead: the concave machine's tops are 5 % of its
    faces and worth ~10 pp at 3 mm."""
    ground_min_share: float = 0.15
    """Ground goes only if at least this share of faces is ground-only (down-facing or low)."""
    high_share: float = 0.6
    """Ground off also needs this share of faces above the ground robot's reach."""
    up_min: float = 0.25
    """A face is up-facing when its normal z is at least this (drone overhead role)."""
    reach_m: float = 5.0
    """Faces above this height are drone-able whatever their facing (drone overhead role)."""
    min_drones: int = 0
    """Drone floor (Corey 12/18 14:14 PT, "at least 1"): when the drone-off rule fires, still
    fly this many. Spot then plans exactly as it would alone (every face, fill) and the drone
    flies whatever that plan leaves: the shares are a planned prediction, and a box Spot can't
    see into (battery tray bays) left a hole with no drone."""
    force_ground: bool | None = None
    force_drones: int | None = None
    """Experiments: override the rule (config keys ``ground`` and ``drones``)."""

    @classmethod
    def from_cfg(cls, cfg: dict[str, Any] | None) -> FleetRule:
        cfg = cfg or {}
        kw: dict[str, Any] = {k: float(v) for k, v in cfg.items()
                              if k in cls.__dataclass_fields__ and not k.startswith("force")}  # fmt: skip
        if "min_drones" in kw:
            kw["min_drones"] = int(kw["min_drones"])
        if "ground" in cfg:
            kw["force_ground"] = bool(cfg["ground"])
        if "drones" in cfg:
            kw["force_drones"] = int(cfg["drones"])
        return cls(**kw)


def choose(
    hangar: HangarMap, env: Envelope, ground: tuple[Platform, Scanner, PlanParams], drones: int,
    rule: FleetRule | None = None,
) -> dict[str, Any]:  # fmt: skip
    """Decide the fleet. Returns a JSON-able record: ``ground`` (bool), ``drones`` (count),
    ``ground_access`` and ``drone_role`` for the planners, the shares and the reasons.
    ``ground`` is the ground robot's platform, scanner and plan parameters."""
    rule = rule or FleetRule()
    plat, scanner, params = ground
    forced: dict[str, Any] = {}
    if rule.force_ground is not None:
        forced["ground"] = rule.force_ground
    if rule.force_drones is not None:
        forced["drones"] = rule.force_drones
    probe = plan(hangar, env, plat, scanner, PlanParams(**{**params.__dict__, "access": "all"}))
    rows = np.asarray(probe.residual, float).reshape(-1, 8)
    n = len(rows)
    face_m2 = env.grid.pitch_m**2 * len(exposed_faces(env, search_mask(env))[0])
    out: dict[str, Any] = {"schema": "hsc.fleet/0-experimental", "rule": dict(rule.__dict__),
                           "faces": n, "ground": True, "drones": drones,
                           "ground_access": "ground" if drones else "all",
                           "drone_role": "overhead", "reasons": []}  # fmt: skip
    if not n:
        out["reasons"].append("no target faces: keep the configured fleet")
        return out
    z, nz, dense = rows[:, 2], rows[:, 5], rows[:, 7] > 0
    # An up-facing face no higher than the scanner head plus one cell can be the top of an
    # object below the head: the envelope over-states height by up to a cell (the 0.9 m drill
    # press reads 1.5 m), and the ground scanner sees such a top at a grazing angle (61 % of the
    # drill press's up-facing area at 3 mm). Only tops above that need the drone.
    head = max(plat.heads_m) + env.grid.pitch_m
    droneable = ((nz >= rule.up_min) & (z > head)) | (z > rule.reach_m)
    ground_only = (nz < -0.5) | ((np.abs(nz) <= 0.5) & (z <= rule.reach_m))
    high = z > rule.reach_m
    shares = {
        "ground_dense": float(dense.mean()),
        "drone_need": float((droneable & ~dense).mean()),
        "ground_only": float(ground_only.mean()),
        "high": float(high.mean()),
        "drone_need_m2": float((droneable & ~dense).mean()) * face_m2,
        "envelope_faces_m2": face_m2,
        "ground_plan_s": probe.est_s,
        "ground_plan_stations": len(probe.stations),
    }
    out["shares"] = {k: round(v, 3) for k, v in shares.items()}
    if forced:
        out.update(forced)
        if forced.get("drones") == 0:
            out["ground_access"] = "all"
        if forced.get("ground") is False:
            out["drone_role"] = "all"
        out["reasons"].append(f"forced by config: {forced}")
    elif drones and shares["drone_need_m2"] < rule.drone_min_m2:
        floor = min(rule.min_drones, drones)
        out.update(drones=floor, ground_access="all", ground_solo=True)
        out["reasons"].append(
            f"drone off: the ground plan leaves {shares['drone_need_m2']:.1f} m2 of envelope "
            f"surface drone-able and unseen (< {rule.drone_min_m2:.1f} m2)"
        )
        if floor:
            out["reasons"].append(
                f"drone floor: {floor} flies the residual of Spot's solo plan anyway"
            )
    elif (drones and shares["ground_only"] < rule.ground_min_share
          and shares["high"] >= rule.high_share):  # fmt: skip
        out.update(ground=False, drone_role="all")
        out["reasons"].append(
            f"ground off: {100 * shares['ground_only']:.0f} % of faces are ground-only "
            f"(< {100 * rule.ground_min_share:.0f} %) and {100 * shares['high']:.0f} % are above "
            f"{rule.reach_m:.0f} m"
        )
    else:
        out["reasons"].append("both: each robot has its own share of the faces")
    return out
