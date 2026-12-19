"""Prepare NASA's crawler and an orbiter on four shop stands. See each SOURCE.md."""

import argparse
import hashlib
import subprocess
from collections.abc import Iterator
from urllib.parse import quote

import numpy as np
import open3d as o3d
import trimesh
from import_models import NASA, ROOT, prepare, save

CRAWLER = "crawler-transporter"
ORBITER = "shuttle-orbiter"


def acquire(*, fetch: bool) -> None:
    for row in (ROOT / "large.sha256").read_text().splitlines():
        digest, name = row.split("  ", 1)
        is_crawler = name == "Crawler.glb"
        source = "Crawler" if is_crawler else "Space Shuttle (D)"
        target = ROOT / (CRAWLER if is_crawler else ORBITER) / "raw" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if fetch:
            url = NASA + "/" + quote(source + "/" + name)
            subprocess.run(["curl", "-fsSL", url, "-o", target], check=True)
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected contents of {name}")


def stands(mesh: trimesh.Trimesh) -> Iterator[trimesh.Trimesh]:
    """Land four adjustable shop jacks against the belly at ray-cast heights, in metres."""
    scene = o3d.t.geometry.RaycastingScene()
    scene.add_triangles(
        o3d.core.Tensor(np.asarray(mesh.vertices, np.float32)),
        o3d.core.Tensor(np.asarray(mesh.faces, np.uint32)),
    )
    for x in (-7.5, 6.0):
        for y in (-1.24, 1.24):
            ray = o3d.core.Tensor([[x, y, 0, 0, 0, 1]], dtype=o3d.core.Dtype.Float32)
            h = scene.cast_rays(ray)["t_hit"].item()
            if not 1.7 < h < 4.0:
                raise ValueError(f"Missed the belly at {x}, {y}")
            for r, lo, hi in [(0.85, 0, 0.15), (0.30, 0.15, 1.4), (0.19, 1.4, h - 0.16)]:
                yield trimesh.creation.cylinder(r, hi - lo, sections=64).apply_translation(
                    [x, y, (hi + lo) / 2]
                )
            # Rounded head. Seat against the local tangent at the ray contact.
            yield trimesh.creation.icosphere(3, 0.16).apply_translation([x, y, h - 0.16])


def orbiter() -> trimesh.Trimesh:
    # This set already has its dorsal fin along +Z. Body, doors and engines use inches.
    def part(suffix: str) -> trimesh.Trimesh:
        return prepare.load_scene(ROOT / ORBITER / "raw" / f"Space Shuttle (D){suffix}.glb", False)

    pieces = [part(tag) for tag in ("", " door-prt", " door-stb")]
    bell = part(" eng")
    # Centres estimated from the three aft sockets. The supplied nozzle has its own origin.
    bell.apply_translation([0, 1.75, -0.877])
    for xyz in [(-524, -56, -49.6), (-524, 55, -49.8), (-510, 0, 56)]:
        pieces.append(bell.copy().apply_translation(xyz))
    airframe = prepare.place(trimesh.util.concatenate(pieces).apply_scale(0.0254))
    airframe.apply_translation([0, 0, 2.0])
    return trimesh.util.concatenate([airframe, *stands(airframe)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    acquire(fetch=parser.parse_args().fetch)
    crawler = prepare.load_scene(ROOT / CRAWLER / "raw/Crawler.glb", True)
    save(CRAWLER, crawler.apply_scale(131 * 0.3048 / crawler.extents[0]))
    save(ORBITER, orbiter())
