"""Keep two or more drones apart in time: hover holds planned before legs that would pass too
close to a drone already planned.

Each drone's planned flight is timed with the same model the aerial planner uses for its battery
budget (``_leg_time`` per segment, a capture hold per scan, the flight home at the end). Drones
are taken in order. Drone 0 flies as planned. For each later drone, every leg (and the flight
home) gets the shortest hover in place before it (in ``step_s`` steps) that keeps the airframe
centres ``sep_m`` apart from every earlier drone for the whole leg, hover included. A leg that
can't be cleared within ``max_wait_s`` by holding in place is flown instead as a climb to transit
height, a hold there, and a descent onto the stop's own clear column (the overhead planner's
entry move); whatever still conflicts is reported. Holds cost battery; they come out of the sortie reserve, and each drone's planned end
(``end_s``) is reported so the caller can compare it with the battery.
A real fleet manager would hold on live positions; this is the planned equivalent and it uses
only the plan. Every leg is stamped with its planned start (``not_before_s``): a drone that
runs early hovers until then, so an avoidance stop that skips a capture doesn't put it off the
timetable. A drone that runs late is not caught (a live fleet manager would).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from hangar.system.experiments.aerial import Airframe
from hangar.system.experiments.aerial.plan import _leg_time  # pyright: ignore[reportPrivateUsage]

F = np.ndarray


@dataclass
class Track:
    """Piecewise-linear timed positions: corner times ``t`` (n,) and positions ``p`` (n, 3)."""

    t: list[float]
    p: list[F]

    def add(self, dt: float, p: F) -> None:
        self.t.append(self.t[-1] + dt)
        self.p.append(np.asarray(p, float))

    def at(self, t: F) -> F:
        ts, ps = np.asarray(self.t), np.asarray(self.p)
        return np.stack([np.interp(t, ts, ps[:, i]) for i in range(3)], axis=1)


def _hold(action: str | None, air: Airframe) -> float:
    return air.capture_s if action == "scan" else (0.5 if action else 0.0)


def _fly(track: Track, path: F, air: Airframe) -> None:
    for b in np.atleast_2d(path):
        a = track.p[-1]
        track.add(_leg_time(np.vstack([a, b]), air), b)


def home_path(pos: F, home: F, via: F | None, rth_z: float) -> F:
    """The flight home exactly as the drone Sim flies it: exit waypoints, up or down to the
    return height, across, down onto the pad (1 m above it, then landing)."""
    pad = home + np.array([0.0, 0.0, 1.0])
    if via is not None and len(via):
        last = np.asarray(via, float)[-1]
        return np.vstack([via, [[*last[:2], rth_z]], [[*pad[:2], rth_z]], pad[None]])
    z = max(rth_z, float(pos[2]))
    return np.array([[*pos[:2], z], [*pad[:2], z], pad])


def _gap(track: Track, t0: float, others: list[Track], step_s: float) -> float:
    if not others:
        return float("inf")
    t = np.arange(t0, track.t[-1] + step_s, step_s)
    mine = track.at(t)
    return min(float(np.linalg.norm(mine - o.at(t), axis=1).min()) for o in others)


@dataclass
class Fleet:
    """What deconfliction needs besides the legs: the airframe timing, each drone's pad, the
    return height, and the separation rule."""

    air: Airframe
    homes: list[F]
    rth_z: float
    sep_m: float = 2.0
    step_s: float = 2.0
    max_wait_s: float = 180.0


def _clear(
    track: Track, fly: Any, done: list[Track], f: Fleet, climb: F | None = None
) -> tuple[Track, float, float]:
    """The shortest hover before ``fly(track)`` that keeps ``f.sep_m`` from every earlier
    drone; with ``climb``, the drone first flies there and hovers at that point instead.
    Returns the extended track, the hold and the closest approach."""
    wait = 0.0
    while True:
        trial = Track(list(track.t), list(track.p))
        if climb is not None:
            _fly(trial, climb, f.air)
        if wait:
            trial.add(wait, trial.p[-1])
        fly(trial)
        gap = _gap(trial, track.t[-1], done, 0.25)
        if gap >= f.sep_m or wait >= f.max_wait_s:
            return trial, wait, gap
        wait += f.step_s


def _place(
    track: Track, leg: dict[str, Any], done: list[Track], f: Fleet
) -> tuple[Track, list[dict[str, Any]], float, float]:
    """One leg with the shortest hold that keeps it clear: in place, else climb and hold."""
    path = np.asarray(leg["path"], float).reshape(-1, 3)

    def fly(tr: Track) -> None:
        _fly(tr, path, f.air)
        tr.add(_hold(leg["action"], f.air), tr.p[-1])

    trial, wait, gap = _clear(track, fly, done, f)
    if gap >= f.sep_m or leg["action"] != "scan":
        return trial, [{**leg, "wait_s": wait} if wait else leg], wait, gap
    # Holding in place doesn't clear it (the other drone works right here): climb the clear
    # column to transit height, wait there, cross and descend the stop's own clear column (the
    # overhead planner's entry move). Hold at the return height, not the local work height:
    # 2 m over the object is where the other drone works (path-eval concave trial: 0.78 m gap,
    # one contact with work_height "local").
    z, stop = max(f.air.transit_z_m, f.rth_z), path[-1]
    up = np.array([[*track.p[-1][:2], z]])
    down = np.array([[*stop[:2], z], stop])

    def enter(tr: Track) -> None:
        _fly(tr, down, f.air)
        tr.add(_hold(leg["action"], f.air), tr.p[-1])

    alt, w2, g2 = _clear(track, enter, done, f, climb=up)
    if g2 < f.sep_m:  # never fly a planned conflict: hold up there longer (the battery trim
        # in drone._hold pays for it), else drop the capture (blind pass small b: 0.72 m)
        alt, w2, g2 = _clear(track, enter, done, replace(f, max_wait_s=4 * f.max_wait_s), up)
        if g2 < f.sep_m:
            return track, [], 0.0, float("inf")
    climb = {"path": up.tolist(), "action": None, "look": leg["look"]}
    entry = {**leg, "path": down.tolist()}
    return alt, [climb, {**entry, "wait_s": w2} if w2 else entry], w2, g2


def _detour(leg: dict[str, Any], pos: F, f: Fleet) -> dict[str, Any]:
    """The leg after a dropped capture: up the current stance's clear column to the hold
    height, across, and down the next stop's column, never the straight line the skipped stop
    was planned for (it could cross the object)."""
    path = np.asarray(leg["path"], float).reshape(-1, 3)
    z, stop = max(f.air.transit_z_m, f.rth_z), path[-1]
    return {**leg, "path": [[*pos[:2], z], [*stop[:2], z], stop.tolist()]}


def _schedule(legs: list[dict[str, Any]], start: tuple[float, F], f: Fleet) -> float:
    """Stamp each leg with its planned start (``not_before_s``, mission clock) and return the
    planned end. A drone that runs early (an avoidance stop skipped a capture) hovers until the
    stamp, so the fleet stays on the timetable the holds were planned on."""
    tr = Track([start[0]], [np.asarray(start[1], float)])
    for leg in legs:
        if leg.get("wait_s"):
            tr.add(float(leg["wait_s"]), tr.p[-1])
        leg["not_before_s"] = round(tr.t[-1], 2)
        _fly(tr, np.asarray(leg["path"], float).reshape(-1, 3), f.air)
        tr.add(_hold(leg["action"], f.air), tr.p[-1])
    return tr.t[-1]


def _exit_high(
    track: Track, k: int, done: list[Track], f: Fleet
) -> tuple[Track, float, float, dict[str, Any]]:
    """An exit hold that can't clear low: climb the current (clear) column to the return
    height, hold there and fly home straight across (exact-window mast trial: a 720 s low
    hold still left 0.24 m). Returns the track, the hold at the top, the gap and the climb leg."""
    low = track.p[-1]
    top = np.array([*low[:2], max(f.rth_z, f.air.transit_z_m, float(low[2]))])
    climbed = Track(list(track.t), list(track.p))
    _fly(climbed, top[None], f.air)
    climbed.add(_hold(None, f.air), top)
    back = home_path(top, f.homes[k], None, f.rth_z)

    def home(tr: Track) -> None:
        _fly(tr, back, f.air)
        tr.add(1.0, f.homes[k])

    alt, wait, gap = _clear(climbed, home, done, f)
    leg = {"path": [top.tolist()], "action": None, "look": [1.0, 0.0, 0.0]}
    return alt, wait, gap, leg


def deconflict(
    fleet: list[list[dict[str, Any]]],
    starts: list[tuple[float, F]],
    exits: list[Any] | None,
    f: Fleet,
) -> tuple[list[list[dict[str, Any]]], dict[str, Any]]:
    """Add ``wait_s`` to legs (and an exit hold per drone) so planned drones stay ``f.sep_m``
    apart. ``starts`` is each drone's (mission time, position) at the start of this round; with
    ``exits`` the round ends with the flight home. Returns the new fleet and a report
    (``exit_wait_s`` is the hold before each drone's flight home)."""
    out: list[list[dict[str, Any]]] = []
    done: list[Track] = []
    rep: dict[str, Any] = {"sep_m": f.sep_m, "waits_s": [], "exit_wait_s": [], "unresolved": [],
                           "climbs": [], "end_s": [], "exit_not_before_s": [], "dropped": []}  # fmt: skip
    gaps = [float("inf")]
    for k, legs in enumerate(fleet):
        track = Track([starts[k][0]], [np.asarray(starts[k][1], float)])
        new: list[dict[str, Any]] = []
        holds, n0, climbs, dropped, skipped = [], len(gaps), 0, 0, False
        for leg in legs:
            if skipped:
                leg = _detour(leg, track.p[-1], f)  # noqa: PLW2901
            track, legs_k, wait, gap = _place(track, leg, done, f)
            skipped = not legs_k
            dropped += skipped
            new += legs_k
            holds.append(wait)
            gaps.append(gap)
            climbs += len(legs_k) > 1
        exit_wait = 0.0
        if exits is not None:
            via = None if exits[k] is None else np.asarray(exits[k], float)
            back = home_path(track.p[-1], f.homes[k], via, f.rth_z)

            def home(tr: Track, back: F = back, pad: F = f.homes[k]) -> None:
                _fly(tr, back, f.air)
                tr.add(1.0, pad)  # landing

            trial, exit_wait, gap = _clear(track, home, done, f)
            if gap < f.sep_m:  # hold longer before the flight home rather than fly a conflict
                longer = replace(f, max_wait_s=4 * f.max_wait_s)
                trial, exit_wait, gap = _clear(track, home, done, longer)
                high = _exit_high(track, k, done, longer) if gap < f.sep_m else None
                if high is not None and high[2] > gap:
                    trial, exit_wait, gap, up = high
                    new.append(up)
                    exits[k] = None  # home from the top, straight across at the return height
            track = trial
            gaps.append(gap)
        track.add(1e6, track.p[-1])  # parked on its pad, or hovering until the next plan
        exit_at = _schedule(new, starts[k], f) + exit_wait
        out.append(new)
        rep["exit_not_before_s"].append(round(exit_at, 2))
        done.append(track)
        rep["waits_s"].append(round(sum(holds), 1))
        rep["exit_wait_s"].append(round(exit_wait, 1))
        rep["unresolved"].append(sum(g < f.sep_m for g in gaps[n0:]))
        rep["climbs"].append(climbs)
        rep["dropped"].append(dropped)
        rep["end_s"].append(round(track.t[-2], 1))
    best = min(gaps)
    rep["min_gap_m"] = None if best == float("inf") else round(best, 3)
    return out, rep
