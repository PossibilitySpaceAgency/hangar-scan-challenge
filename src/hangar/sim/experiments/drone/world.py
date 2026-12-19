"""Truth side of the drone-scan experiment: fly a commanded mission through the hangar with the
object placed, and return only what real sensors would report.

Sim may read the object (Rule 7 allows the simulator to). What leaves this module is an
observation per capture: sensor-local points, the onboard pose estimate, tracker fixes. True
poses, hit ids and the collision log stay in `Mission.private`, which only the Judge reads.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray

from hangar.kernel.raycast import MeshScene
from hangar.sim.experiments.drone.profiles import (
    CAMERA_TRACK_SIGMA_M,
    M400,
    MID360,
    MOTIONCAM_M,
    NAVCAM,
    TOTAL_STATIONS,
    AreaScanner,
    Drone,
    NavCamera,
    SpinLidar,
    Tracker,
    wall_targets,
)

F = NDArray[np.float64]


def look_rotation(look: F) -> F:
    """Sensor frame -> world: z along look, x right, y down; world z is 'up' for the roll."""
    z = np.asarray(look, float) / np.linalg.norm(look)
    ref = np.array([1.0, 0.0, 0.0]) if abs(z[2]) > 0.95 else np.array([0.0, 0.0, -1.0])
    x = np.cross(ref, z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    return np.stack([x, y, z], axis=1)


def rot_small(w: F) -> F:
    """Rotation matrix for a rotation vector (Rodrigues)."""
    a = float(np.linalg.norm(w))
    if a < 1e-15:
        return np.eye(3)
    k = w / a
    kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(a) * kx + (1 - math.cos(a)) * kx @ kx


def rz(a: float) -> F:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


@dataclass
class Leg:
    """Fly the airframe centre through `path` (k, 3), then act: 'scan', 'lidar' or None."""

    path: F
    action: str | None
    look: F


@dataclass
class Mission:
    observations: list[dict[str, Any]] = field(default_factory=list)
    private: dict[str, Any] = field(default_factory=dict)


class DroneSim:
    def __init__(
        self,
        hangar_v: F,
        hangar_t: NDArray[np.int64],
        object_v: F | None,
        object_t: NDArray[np.int64] | None,
        *,
        seed: int,
        drone: Drone = M400,
        scanner: AreaScanner = MOTIONCAM_M,
        lidar: SpinLidar = MID360,
        trackers: tuple[Tracker, ...] = TOTAL_STATIONS,
        dock_m: tuple[float, float, float] = (0.0, 0.0, 0.0),
        rth_z_m: float = 18.5,
        navcam: bool = True,
    ) -> None:
        self.scene = MeshScene()
        self.scene.add_mesh(hangar_v, hangar_t, "hangar")
        if object_v is not None and object_t is not None:
            self.scene.add_mesh(object_v, object_t, "object")
        self.rng = np.random.default_rng([seed, 0xD70E])
        # Separate stream so the attitude fix leaves every other noise draw unchanged.
        self.att_rng = np.random.default_rng([seed, 0xA77])
        self.drone, self.scanner, self.lidar, self.trackers = drone, scanner, lidar, trackers
        self.dock = np.asarray(dock_m, float)
        self.rth_z_m = rth_z_m
        self.pos = self.dock + np.array([0.0, 0.0, 1.0])
        self.t = 0.0
        self.since_swap = 0.0
        self.swaps = 0
        self.flown_m = 0.0
        self.drift_p = np.zeros(3)
        self.drift_yaw = 0.0
        self.collisions: list[dict[str, Any]] = []
        self.truth: list[dict[str, Any]] = []
        self.blocked_fixes = 0
        self.blocked: list[dict[str, Any]] = []
        self._halted = False
        self.navcam: NavCamera | None = NAVCAM if navcam else None
        self.targets, self.target_n = wall_targets()

    # ---- motion -----------------------------------------------------------------------
    def _avoid(self, pts: F) -> F:
        """D30: if the airframe sphere would meet anything (object or hangar) along the path and
        the drone has avoidance, it brakes and holds short of it. The leg ends there, its
        capture is skipped, and the obstacle is reported as a sensed point (an observation)."""
        d = self.drone
        self._halted = False
        if d.avoid_range_m is None or len(pts) < 2:
            return pts
        stop_m = d.speed_mps**2 / (2 * d.accel_mps2) + d.speed_mps * d.avoid_latency_s
        acc = 0.0
        for k, (p0, p1) in enumerate(zip(pts[:-1], pts[1:], strict=True)):
            n = float(np.linalg.norm(p1 - p0))
            m = max(1, int(math.ceil(n / 0.05)))
            s = p0 + (p1 - p0) * (np.arange(1, m + 1)[:, None] / m)
            dist = self.scene.distance(s)
            bad = np.flatnonzero(dist < d.radius_m + 0.02)
            if len(bad):
                along = acc + np.arange(1, m + 1) * n / m
                hit = float(along[bad[0]])
                back = max(0.0, hit - stop_m - d.radius_m)
                q = self._point_along(pts, back)
                obstacle = self.scene.closest(s[bad[:1]])[0][0]
                self.blocked.append(dict(t_s=round(self.t, 1), at=q.round(3).tolist(),
                    obstacle=(obstacle + self.rng.normal(0, 0.03, 3)).round(3).tolist()))  # fmt: skip
                self._halted = True
                return np.vstack([pts[: k + 1], q[None]])
            acc += n
        return pts

    @staticmethod
    def _point_along(pts: F, s_m: float) -> F:
        acc = 0.0
        for p0, p1 in zip(pts[:-1], pts[1:], strict=True):
            n = float(np.linalg.norm(p1 - p0))
            if acc + n >= s_m:
                return p0 + (p1 - p0) * ((s_m - acc) / max(n, 1e-9))
            acc += n
        return pts[-1].copy()

    def _check_path(self, pts: F, look: F) -> None:
        d = self.drone
        if len(pts) < 2:
            return
        seg = np.diff(pts, axis=0)
        lens = np.linalg.norm(seg, axis=1)
        samples = [pts[:1]]
        for p0, s, n in zip(pts[:-1], seg, lens, strict=True):
            k = max(1, int(math.ceil(n / 0.05)))
            samples.append(p0 + s * (np.arange(1, k + 1)[:, None] / k))
        q = np.concatenate(samples)
        sensor = q + look * d.boom_m
        for what, pts_, r in (("airframe", q, d.radius_m), ("scanner", sensor, 0.12)):
            dist = self.scene.distance(pts_)
            bad = np.flatnonzero(dist < r)
            if len(bad):
                i = int(bad[np.argmin(dist[bad])])
                part = self._part(pts_[i])
                self.collisions.append(
                    dict(t_s=round(self.t, 1), part=what, hit=part, at=pts_[i].round(3).tolist(),
                         penetration_m=round(float(r - dist[i]), 3), samples=int(len(bad)))
                )  # fmt: skip

    def _part(self, p: F) -> str:
        # Which mesh is nearest: the first hit among six axis probes.
        return "object" if len(self.scene.names) > 1 and self._closest_gid(p) == 1 else "hangar"

    def _closest_gid(self, p: F) -> int:
        dirs = np.array(
            [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float
        )
        h = self.scene.cast(np.repeat(p[None], 6, 0), dirs)
        return int(h.geometry_id[int(np.argmin(h.t))])

    def _seg_time(self, pts: F) -> float:
        """Trapezoidal velocity profile per segment: every corner of a leg is a stop."""
        v, a = self.drone.speed_mps, self.drone.accel_mps2
        t = 0.0
        for d in np.linalg.norm(np.diff(pts, axis=0), axis=1):
            t += d / v + v / a if d >= v * v / a else 2 * math.sqrt(d / a)
        return t

    def _fly(self, path: F, look: F) -> None:
        pts = np.vstack([self.pos[None], path])
        dist = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
        leg_s = self._seg_time(pts)
        back_s = float(np.linalg.norm(path[-1] - self.dock)) / self.drone.speed_mps
        if self.since_swap + leg_s + back_s + self.drone.capture_s > self.drone.endurance_s:
            # Return to home at rth_z_m (the autopilot's RTH: climb, cross, descend), swap,
            # and come back the same way. Both legs are collision-checked.
            home = self.dock + np.array([0.0, 0.0, 1.0])
            z = max(self.rth_z_m, float(self.pos[2]))
            back = np.array([self.pos, [*self.pos[:2], z], [*home[:2], z], home])
            self._check_path(back, look)
            out = float(np.linalg.norm(np.diff(back, axis=0), axis=1).sum())
            self.t += self._seg_time(back) + self.drone.swap_s
            self.flown_m += out
            self.pos = home
            self.since_swap = 0.0
            self.swaps += 1
            z1 = max(self.rth_z_m, float(path[0][2]))
            pts = np.vstack([home[None], [[*home[:2], z1]], [[*path[0][:2], z1]], path])
            dist = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
            leg_s = self._seg_time(pts)
        pts = self._avoid(pts)
        dist = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
        leg_s = self._seg_time(pts)
        self._check_path(pts, look)
        self.t += leg_s
        self.since_swap += leg_s
        self.flown_m += dist
        # Onboard odometry error grows as a random walk in distance flown.
        d = self.drone
        self.drift_p += self.rng.normal(0, d.drift_m_per_sqrt_m * math.sqrt(dist), 3)
        self.drift_yaw += float(self.rng.normal(0, d.yaw_drift_rad_per_sqrt_m * math.sqrt(dist)))
        self.pos = pts[-1].copy()

    def return_home(self, via: F | None = None) -> dict[str, float]:
        """End of the job: fly the planner's exit waypoints `via` (if any), then home at rth_z_m
        (climb or descend, cross, descend) and land on the dock. Collision-checked like any leg;
        returns its time and distance."""
        home = self.dock + np.array([0.0, 0.0, 1.0])
        if via is not None and len(via):
            last = np.asarray(via, float)[-1]
            back = np.vstack([self.pos[None], via, [[*last[:2], self.rth_z_m]],
                              [[*home[:2], self.rth_z_m]], home[None]])  # fmt: skip
        else:
            z = max(self.rth_z_m, float(self.pos[2]))
            back = np.array([self.pos, [*self.pos[:2], z], [*home[:2], z], home])
        look = np.append((home - self.pos)[:2], 0.0)
        n = float(np.linalg.norm(look))
        self._check_path(back, look / n if n > 1e-6 else np.array([1.0, 0.0, 0.0]))
        dt = self._seg_time(back)
        dist = float(np.linalg.norm(np.diff(back, axis=0), axis=1).sum())
        self.t += dt
        self.since_swap += dt
        self.flown_m += dist
        self.pos = home
        return {"return_s": round(dt, 1), "return_m": round(dist, 1)}

    # ---- pose truth and estimates -----------------------------------------------------
    def _hover_pose(self, sensor_cmd: F, look: F) -> tuple[F, F]:
        d = self.drone
        sig = np.array([d.hover_sigma_m, d.hover_sigma_m, d.hover_sigma_v_m])
        c = sensor_cmd + self.rng.normal(0, 1, 3) * sig
        r = rot_small(self.rng.normal(0, d.att_sigma_rad, 3)) @ look_rotation(look)
        return r, c

    def _estimate(self, r: F, c: F) -> tuple[F, F]:
        # IMU gives roll and pitch from gravity (0.05 deg); yaw and position drift.
        tilt = rot_small(np.append(self.rng.normal(0, math.radians(0.05), 2), 0.0))
        return rz(self.drift_yaw) @ tilt @ r, c + self.drift_p

    def _fixes(self, c: F, r: F) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for tr in self.trackers:
            o = np.asarray(tr.position_m, float)
            v = c - o
            rng_ = float(np.linalg.norm(v))
            if rng_ > tr.range_max_m:
                continue
            h = self.scene.cast(o[None], (v / rng_)[None])
            if float(h.t[0]) < rng_ - 0.05:
                self.blocked_fixes += 1
                continue
            out[tr.id] = (c + self.rng.normal(0, tr.sigma_m, 3)).tolist()
        # Fixed-camera LED tracking: assumed always triangulable (see README limits).
        out["cameras"] = (c + self.rng.normal(0, CAMERA_TRACK_SIGMA_M, 3)).tolist()
        nav = self._navcam_fix(c, r) if self.navcam is not None else None
        if nav is not None:
            out["navcam"], out["navcam_sigma"], out["navcam_R"], out["navcam_att_sigma"] = nav
        return out

    def _navcam_fix(
        self, c: F, rot: F
    ) -> tuple[list[float], float, list[list[float]], float] | None:
        """Resection on wall targets. The airframe yaws to face whichever wall shows the most
        targets (the scanner points on its own gimbal), counting targets in the FoV, in range,
        facing the camera within 70 deg and in line of sight; sigma from their mean range.
        Resection solves orientation too (AC-3): the scanner's attitude is the camera's through
        the calibrated mount, with the per-target bearing error and the extrinsic error."""
        cam = self.navcam
        assert cam is not None
        v = self.targets - c
        r = np.linalg.norm(v, axis=1)
        u = v / r[:, None]
        base = (r <= cam.range_max_m) & (np.einsum("ij,ij->i", -u, self.target_n) > math.cos(1.22))
        el = np.arcsin(np.clip(u[:, 2], -1, 1))
        best = np.array([], np.int64)
        for fwd in np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]], float):
            az = np.arctan2(np.linalg.norm(np.cross(fwd, u * [1, 1, 0]), axis=1), u @ fwd)
            ok = base & (u @ fwd > 0) & (np.abs(az) <= cam.fov_h_rad / 2)
            idx = np.flatnonzero(ok & (np.abs(el) <= cam.fov_v_rad / 2))
            if len(idx):
                h = self.scene.cast(np.repeat(c[None], len(idx), 0), u[idx])
                idx = idx[h.t >= r[idx] - 0.05]
            if len(idx) > len(best):
                best = idx
        if len(best) < cam.min_targets:
            return None
        rm = float(r[best].mean())
        sig = math.hypot(cam.geometry * rm * cam.centroid_px * cam.ifov_rad / math.sqrt(len(best)),
                         cam.extrinsic_m)  # fmt: skip
        att = math.hypot(1.5 * cam.centroid_px * cam.ifov_rad / math.sqrt(len(best)),
                         cam.extrinsic_rad)  # fmt: skip
        noisy = rot_small(self.att_rng.normal(0, att, 3)) @ rot
        return (c + self.rng.normal(0, sig, 3)).tolist(), sig, noisy.tolist(), att

    # ---- sensors ----------------------------------------------------------------------
    def _area_scan(self, r: F, c: F) -> tuple[F, int]:
        s = self.scanner
        u = np.arange(-s.fov_h_rad / 2, s.fov_h_rad / 2, s.step_rad)
        v = np.arange(-s.fov_v_rad / 2, s.fov_v_rad / 2, s.step_rad)
        uu, vv = np.meshgrid(np.tan(u), np.tan(v), indexing="xy")
        d = np.stack([uu.ravel(), vv.ravel(), np.ones(uu.size)], 1)
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        world = d @ r.T
        h = self.scene.cast(np.repeat(c[None], len(d), 0), world)
        cos = np.abs(np.einsum("ij,ij->i", h.normal, world))
        keep = (
            np.isfinite(h.t) & (h.t >= s.range_min_m) & (h.t <= s.range_max_m)
            & (cos >= math.cos(s.max_incidence_rad))
        )  # fmt: skip
        t = h.t[keep]
        scale = 1 + self.rng.normal(0, s.scale_sigma)
        t = t * scale + self.rng.normal(0, 1, len(t)) * s.noise_m * (t / s.range_opt_m) ** 2
        on_object = int((h.geometry_id[keep] == 1).sum())
        return d[keep] * t[:, None], on_object

    def _lidar_scan(self, r: F, c: F) -> F:
        s = self.lidar
        az = np.arange(0, 2 * math.pi, s.step_rad)
        el = np.arange(s.elev_min_rad, s.elev_max_rad, s.step_rad)
        aa, ee = np.meshgrid(az, el)
        d = np.stack([np.cos(ee) * np.cos(aa), np.cos(ee) * np.sin(aa), np.sin(ee)], -1)
        d = d.reshape(-1, 3)
        h = self.scene.cast(np.repeat(c[None], len(d), 0), d @ r.T)
        keep = np.isfinite(h.t) & (h.t >= s.range_min_m) & (h.t <= s.range_max_m)
        t = h.t[keep] + self.rng.normal(0, s.noise_m, int(keep.sum()))
        return d[keep] * t[:, None]

    # ---- mission ----------------------------------------------------------------------
    def run(self, legs: list[Leg]) -> Mission:
        m = Mission()
        self.truth, self.collisions = [], []
        t0, flown0, swaps0, blocked0 = self.t, self.flown_m, self.swaps, self.blocked_fixes
        for leg in legs:
            look = np.asarray(leg.look, float)
            look /= np.linalg.norm(look)
            self._fly(np.asarray(leg.path, float).reshape(-1, 3), look)
            if leg.action is None or self._halted:
                continue  # a halted leg (D30) holds short of the obstacle and skips its capture
            centre = self.pos
            if leg.action == "scan":
                r, c = self._hover_pose(centre + look * self.drone.boom_m, look)
                pts, on_obj = self._area_scan(r, c)
                dt = self.drone.capture_s
            else:
                yaw = math.atan2(look[1], look[0])
                r = rot_small(self.rng.normal(0, self.drone.att_sigma_rad, 3)) @ rz(yaw)
                c = centre + self.rng.normal(0, self.drone.hover_sigma_m, 3)
                pts, on_obj = self._lidar_scan(r, c), -1
                dt = 0.5
            self.t += dt
            self.since_swap += dt
            r_est, c_est = self._estimate(r, c)
            m.observations.append(
                dict(kind=leg.action, sensor=self.scanner.id if leg.action == "scan" else self.lidar.id,
                     points_local=pts.astype(np.float32), R_est=r_est, c_est=c_est,
                     fixes=self._fixes(c, r), t_s=self.t)
            )  # fmt: skip
            self.truth.append(dict(R=r.tolist(), c=c.tolist(), on_object=on_obj))
        m.private = dict(
            truth=self.truth, collisions=self.collisions, time_s=round(self.t - t0, 1),
            flown_m=round(self.flown_m - flown0, 1), swaps=self.swaps - swaps0,
            blocked_fixes=self.blocked_fixes - blocked0, avoided=list(self.blocked),
        )  # fmt: skip
        return m
