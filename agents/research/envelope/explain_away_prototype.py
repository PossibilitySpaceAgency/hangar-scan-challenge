"""Prototype for Codex (System owner): explain away ghost regions in the pass-1 envelope.

A candidate cell outside the largest candidate component is downgraded to UNRESOLVED when
fewer than min_support of its supporting cameras are left after removing every camera whose
line of sight to the cell first crosses a candidate cell of another component (more than
gap_m before the cell). Such support is explained by an occluder in front. Uses only
System's own outputs and the installation: no truth. Unresolved still counts as retained (E3).

    uv run --locked python agents/research/envelope/explain_away_prototype.py runs/cases/b787/a [gap_m]
"""

import json
import sys

import numpy as np

from hangar.artifacts import Envelope, Installation
from hangar.artifacts.envelope import CANDIDATE, UNRESOLVED
from hangar.system.envelope.carve.carve import components

d = sys.argv[1]
min_support = 3
gap_m = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
env = Envelope.load(d)
inst = Installation.load(d + "/installation.json")
g = env.grid
shape = g.shape
o = np.array(g.origin_m)
p = g.pitch_m
cls = env.cls.copy()
lab = components((cls == CANDIDATE).reshape(shape)).ravel()
on = lab >= 0
ids, cnt = np.unique(lab[on], return_counts=True)
main = ids[cnt.argmax()]
ghost = np.flatnonzero(on & (lab != main))
ijk = np.stack(np.unravel_index(ghost, shape), 1)
centre = o + ijk * p
explained = np.zeros(len(ghost), int)
for cam in inst.cameras:
    c = np.asarray(cam.pose.position)
    v = centre - c
    dist = np.linalg.norm(v, axis=1)
    u = v / dist[:, None]
    hit = np.zeros(len(ghost), bool)
    for s in np.arange(0.5, dist.max(), p / 2):
        ok = s < dist - gap_m
        q = np.floor((c + u * s - o) / p + 0.5).astype(int)
        inb = ok & np.all((q >= 0) & (q < np.array(shape)), 1)
        f = np.ravel_multi_index(tuple(np.clip(q, 0, np.array(shape) - 1).T), shape)
        other = inb & (cls[f] == CANDIDATE) & (lab[f] != lab[ghost])
        hit |= other
    explained += hit
unexpl = env.support[ghost].astype(int) - explained
down = ghost[unexpl < min_support]
cls[down] = UNRESOLVED
lab2 = components((cls == CANDIDATE).reshape(shape)).ravel()
n2 = len(np.unique(lab2[lab2 >= 0]))
cv = p**3
sys.stdout.write(
    json.dumps(
        {
            "run": d,
            "regions_before": int(len(ids)),
            "regions_after": n2,
            "ghost_cells": int(len(ghost)),
            "downgraded": int(len(down)),
            "candidate_m3_before": round(float((env.cls == CANDIDATE).sum() * cv), 1),
            "candidate_m3_after": round(float((cls == CANDIDATE).sum() * cv), 1),
        }
    )
    + "\n"
)
