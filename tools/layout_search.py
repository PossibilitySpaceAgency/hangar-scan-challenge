"""Search an 8-camera layout on the multi-view objective and compare it with a baseline.

    uv run --locked python tools/layout_search.py \\
        --baseline config/layouts/recommended.installation.json \\
        --cavity 0.3 --name multiview8c03 --out config/layouts/multiview8c03.installation.json

Keeps the baseline's products and optics (low and roof), searches poses only, then reports
both layouts at --pitch on the oriented-probe metrics to runs/design/layout_search_<name>.json.
Map and catalog only (firewall).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from hangar.artifacts import Installation, InstalledCamera
from hangar.design import mount_check
from hangar.design.layout import candidates, nearest, search
from hangar.design.multiview import multiview, search_cells
from hangar.kernel.camera import Camera
from hangar.site import HangarMap, load_map

ROOT = Path(__file__).resolve().parents[1]


def _installation(
    name: str, cams: list[Camera], base: Installation, hangar: HangarMap, provenance: dict
) -> Installation:
    product = {("roof" if "roof" in c.id else "low"): c.product_id for c in base.cameras}
    rows = tuple(
        InstalledCamera(c.name, product[c.meta["kind"]], c.intrinsics, c.pose, dict(c.meta))
        for c in cams
    )
    draft = Installation(name, rows, base.crane_x_m, provenance=provenance)
    checks = {m["camera"]: m for m in mount_check(draft, hangar)}
    rows = tuple(
        InstalledCamera(
            r.id, r.product_id, r.intrinsics, r.pose, {**r.mount, "check": checks[r.id]}
        )
        for r in rows
    )
    return Installation(name, rows, base.crane_x_m, provenance=draft.provenance)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--baseline", type=Path, default=ROOT / "config/layouts/recommended.installation.json"
    )
    ap.add_argument(
        "--out", type=Path, default=ROOT / "config/layouts/multiview8.installation.json"
    )
    ap.add_argument("--name", default="multiview8")
    ap.add_argument("--search-pitch", type=float, default=2.0)
    ap.add_argument("--pitch", type=float, default=1.0)
    ap.add_argument(
        "--cavity", type=float, default=0.0, help="weight on roof-cavity cells with >=3 views"
    )
    args = ap.parse_args()
    t0 = time.time()
    hangar = load_map()
    scene = hangar.scene()
    base = Installation.load(args.baseline)
    low_k = next(c.intrinsics for c in base.cameras if "roof" not in c.id)
    roof_k = next(c.intrinsics for c in base.cameras if "roof" in c.id)
    cands = candidates(low_k, roof_k)
    pts, _, _ = search_cells(scene, args.search_pitch)
    start = [nearest(cands, c.camera(), s) for s, c in enumerate(base.cameras)]
    chosen, scores = search(cands, scene, pts, start, args.cavity)
    print(f"{len(cands)} candidates; restart scores {scores}; {time.time() - t0:.0f}s", flush=True)
    prov = {
        "tool": "tools/layout_search.py", "baseline": args.baseline.name, "cavity_weight": args.cavity,
        "search_pitch_m": args.search_pitch, "seed": 17,
    }  # fmt: skip
    new = _installation(args.name, [cands[i].cam for i in chosen], base, hangar, prov)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    new.save(args.out)
    out = {}
    for inst in (base, new):
        mv = multiview(inst.kernel_cameras(), scene, hangar.labels, args.pitch)
        out[inst.name] = {
            "stats": mv.stats,
            "cameras": [
                {"id": c.id, "position_m": [round(float(v), 2) for v in c.pose.position], **c.mount}
                for c in inst.cameras
            ],
        }
        print(inst.name, json.dumps(mv.stats), flush=True)
    dest = ROOT / f"runs/design/layout_search_{args.name}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(
        json.dumps({"pitch_m": args.pitch, "restart_scores": scores, "layouts": out}, indent=1)
        + "\n"
    )
    print(f"done in {time.time() - t0:.0f}s -> {args.out}, {dest}")


if __name__ == "__main__":
    main()
