"""Run record lifecycle for local CLI commands without an adapter-owned output directory."""

from __future__ import annotations

import argparse
import json
import secrets
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from hangar.pipeline.stages import ROOT
from hangar.runs import Store, freeze_config


def _revision(args: argparse.Namespace) -> dict[str, Any]:
    return freeze_config(
        ROOT,
        args.installation,
        args.downsample,
        seed=args.seed,
        spacing_mm=args.spacing_mm,
        stage_config=args.stage_config,
        pipeline=args.stage,
        method=args.method,
    )


def _artifacts(base: Path, identities: dict) -> dict[str, dict]:
    """Only completed outputs enter the record. Never project Sim metadata."""
    files = {
        "cloud": "public/result/cloud.ply",
        "report": "report.json",
        "score": "score.json",
        "envelope": "public/envelope.json",
        "scan_targets": "public/scan_targets.json",
        "suite": "suite.json",
    }
    result = {}
    for name, file in files.items():
        if (base / file).is_file():
            result[name] = dict(path="output/" + file, available=True, inputs=identities)
    cases = list(base.glob("*/*/envelope.json"))
    for file in cases:
        rel = file.relative_to(base)
        for name in ("envelope", "score", "exposure", "measurements", "scan_targets"):
            path = rel.with_name(name + ".json")
            if (base / path).is_file():
                key = name if len(cases) == 1 else f"{name}/{rel.parent}"
                result[key] = dict(path=f"output/{path}", available=True, inputs=identities)
    # A partial run can have a cloud before the summary. After rotation only metadata remains.
    runs = {p.parent for p in base.glob("*/*/summary.json")}
    runs.update(p.parents[2] for p in base.glob("*/*/public/result/cloud.ply"))
    for run in sorted(runs):
        file = run / "public/result/cloud.ply"
        for name in ("cloud", "report", "score"):
            artifact = file if name == "cloud" else run / f"{name}.json"
            if artifact.is_file():
                result[f"{name}/{run.relative_to(base)}"] = dict(
                    path=f"output/{artifact.relative_to(base)}", available=True, inputs=identities
                )
    return result


def _failure(out: Path) -> str | None:
    suite = out / "suite.json"
    if suite.is_file():
        rows = json.loads(suite.read_text()).values()
        return next((r["score_error"] for r in rows if r.get("score_error")), None)
    summary = out / "summary.json"
    return json.loads(summary.read_text()).get("score_error") if summary.exists() else None


def execute(args: argparse.Namespace, command: Callable[[argparse.Namespace], None]) -> None:
    if args.out is not None:
        command(args)
        return
    store = Store(ROOT / "runs")
    revision = _revision(args)
    # Each invocation gets a distinct opaque scenario outside System, even for the same STL.
    inputs = {"scenario": secrets.token_hex(32)}
    rid = store.create(revision, inputs)["run_id"]
    args.out = store.path(rid) / "output"
    sys.stderr.write(f"Run {rid} at {args.out}\n")
    store.update(rid, state="running", stage="pipeline")
    try:
        if _revision(args) != revision:
            raise ValueError("configuration changed after acceptance")
        command(args)
        if _revision(args) != revision:
            raise ValueError("configuration changed during execution")
        reason = _failure(args.out)
        files = _artifacts(args.out, {"revision": revision["revision_id"], **inputs})
    except BaseException as exc:
        store.update(rid, state="failed", stage="pipeline", reason=type(exc).__name__)
        raise
    store.update(
        rid,
        state="failed" if reason else "complete",
        stage="judge" if reason else "pipeline",
        reason=reason,
        artifacts=files,
    )
