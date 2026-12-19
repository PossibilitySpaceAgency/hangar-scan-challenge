"""Compare full pipeline scan folders against the five recorded placement-a baselines.

Usage: .venv/bin/python agents/research/path-eval/codex-check.py RUN_ROOT CONFIG
RUN_ROOT has small, concave, mast, rocket and b787 scan folders. Evaluator only.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from shutil import copyfile

REFERENCE = Path("agents/research/joint-runs")
MINIMUM = {"small": 0.70, "concave": 0.69, "mast": 0.85, "rocket": 0.0, "b787": 0.0}


def metrics(folder: Path, name: str) -> tuple[float, float]:
    """Run the same path evaluator on both motions. Count stationary transit separately."""
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch)
        for file in ("motion.json", "summary.json"):
            copyfile(folder / file, path / file)
        cmd = [sys.executable, "tools/eval_paths.py", scratch]
        if name == "b787":
            cmd.extend(["--object", ".local/site/assets/b787_10.stl"])
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        analysis = json.loads((path / "path_eval.json").read_text())
    vertical = sum(v["vertical_m"] for v in analysis["vehicles"] if v["kind"] == "drone")
    idle = 0.0
    for v in json.loads((folder / "motion.json").read_text())["vehicles"]:
        if v["kind"] != "drone":
            continue
        samples = v["samples"]
        for a, b in zip(samples, samples[1:], strict=False):
            if a["phase"] == "transit" and a["p"] == b["p"]:
                idle += b["t"] - a["t"]
    return round(vertical, 1), round(idle, 2)


def compare(folder: Path, config: dict) -> dict:
    name = folder.name
    ref = REFERENCE / f"{name}-a"
    old = json.loads((ref / "summary.json").read_text())
    new = json.loads((folder / "summary.json").read_text())
    truth = json.loads((folder / "private/private.json").read_text())
    if (
        any(new[k] != old[k] for k in ("object", "placement", "stage"))
        or truth["seed"] != 7
        or new["score"]["sampling"] != old["score"]["sampling"]
        or json.loads((folder / "public/platforms.json").read_text()) != config
    ):
        raise ValueError(f"{name}: case, seed, sampling or configuration mismatch")
    baseline = old["score"]["coverage_3mm"]
    score = new["score"]["coverage_3mm"]
    seconds = new["scan_time_s"]["total"]
    contacts = len(new["collisions"])
    before, after = metrics(ref, name), metrics(folder, name)
    plans = [
        json.loads(p.read_text())["meta"] for p in sorted((folder / "public").glob("plan-*.json"))
    ]
    unresolved = sum(sum(p["separation"]["unresolved"]) for p in plans)
    gaps = [r["min_separation_m"] for r in truth["drone"]["rounds"]]
    return {
        "baseline": baseline,
        "coverage_3mm": score,
        "rms_mm": round(new["score"]["rms_mm"], 3),
        "seconds": seconds,
        "contacts": contacts,
        "min_drone_m": min((g for g in gaps if g is not None), default=None),
        "min_spot_drone_m": new["ground_drone_min_m"],
        "unresolved": unresolved,
        "vertical_m": [before[0], after[0]],
        "stationary_transit_s": [before[1], after[1]],
        "pass": score >= max(MINIMUM[name], baseline)
        and seconds <= 1800
        and not contacts
        and not unresolved,
    }


def main(root: Path, config_path: Path) -> int:
    config = json.loads(config_path.read_text())
    rows = {name: compare(root / name, config) for name in MINIMUM}
    saved = {
        key: round(sum(row[key][0] - row[key][1] for row in rows.values()), 2)
        for key in ("vertical_m", "stationary_transit_s")
    }
    passed = all(row["pass"] for row in rows.values()) and min(saved.values()) > 0
    json.dump(dict(cases=rows, saved=saved, passed=passed), sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
