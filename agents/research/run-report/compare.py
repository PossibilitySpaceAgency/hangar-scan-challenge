"""Before/after operator verdicts against the Judge (Evaluation side, D25).

Before: the report as of fdede95, raw fuser sigma, a sigma <= 3 mm cut, every gap counted and no
seen-empty clearing. After: the current report (per-robot sigma scales, 62b9f88; expected share
within 3 mm; faces and gaps cleared by scanner rays; gaps away from all measured surface skipped).
The Judge's coverage is read only here, to grade the verdicts.

    uv run --locked python agents/research/run-report/compare.py runs/cal/<id>[=cloud.ply] [...]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from hangar.artifacts import run_report as rr

CUT = 1 / np.sqrt(2.0)  # erf argument at sigma = 3 mm


def old_report(run: Path, cloud: Path | None) -> dict:
    saved = dict(rr.SCALES), rr.MIN_CLEAR_RAYS, rr.GAP_NEAR_M, rr.erf, rr.UNVERIFIED_FAIL
    rr.UNVERIFIED_FAIL = float("inf")
    rr.SCALES.update(dict.fromkeys(rr.SCALES, 1.0))
    rr.MIN_CLEAR_RAYS, rr.GAP_NEAR_M = 10**12, float("inf")
    rr.erf = lambda x: (x >= CUT).astype(float)
    try:
        return rr.build(run, cloud)
    finally:
        rr.SCALES.update(saved[0])
        rr.MIN_CLEAR_RAYS, rr.GAP_NEAR_M, rr.erf, rr.UNVERIFIED_FAIL = saved[1:]


def brief(rep: dict) -> dict:
    return {"verdict": rep["verdict"], "grade3": rep["grade3_share"],
            "unverified": rep["unverified_face_share"],
            "open": [c["id"] for c in rep["criteria"] if c["state"] != "pass"],
            "action": rep["action"]["text"]}  # fmt: skip


ROWS = []
for arg in sys.argv[1:]:
    run, cloud = Path(arg.split("=")[0]), Path(arg.split("=")[1]) if "=" in arg else None
    judge = json.loads((run / "score.json").read_text())
    ROWS.append({"run": run.name, "judge_3mm": judge["coverage_3mm"], "judge_rms_mm": judge["rms_mm"],
                 "before": brief(old_report(run, cloud)), "after": brief(rr.build(run, cloud))})  # fmt: skip
sys.stdout.write(json.dumps(ROWS, indent=1) + "\n")
