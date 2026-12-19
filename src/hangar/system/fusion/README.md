---
id: system.fusion
part: system
stage: registration
status: experimental
track: fallback
owner: codex
inputs: [scan observations, pose estimates, hangar map, envelope]
outputs: [cloud]
depends_on: [system.envelope]
spec: ../../../../docs/design.md#roadmap-to-submission
serves: [SCAN.CLD, SCAN.CLD.reg, SCAN.CLD.recov, SCAN.CLD.crop, SCAN.CLD.sum, SCAN.CLD.prov]
tests: [tests/test_scan_pipeline.py, tests/test_fusion_tiles.py, tests/test_fusion_anchors.py]
---
# Fusion: object-only cloud

Up: [system](../README.md) · Interface: [pipeline](../../pipeline/README.md)

**Purpose.** Turn every scan plus its estimated pose into one world-frame PLY of the object only, with provenance per point (`sensor`, `scan`, `ray`).

**Ground and drone.** [GroundAnchor](anchors.py) holds the resected ground cloud fixed while supplying point-to-plane terms for drone registration. Feed [merge_stages](tiles.py) bounded batches of foreground `Returns` in world metres. Orient the normals toward each scanner. Combine TLS point uncertainty with the resection fit (`ground_sigma`) and drone noise and scale with registration error (`drone_sigma`, floor 0.5 mm, unanchored prior 3 mm).

The merger groups 240 mm tiles in 256 temporary disk partitions. It revisits one partition at a time, starting at 1.5 mm voxels by default (1 mm optional), then 2, 2.5, 3 and 4 mm until the PLY fits 70 million points. Larger results fail explicitly. Peak memory depends on batch size and the densest partition. In a voxel containing opposing normals, separate normal octants protect thin edges. For more than 16 returns the split uses a conservative lower bound on the dot product, so some compatible returns can stay separate.

Each 28-byte vertex carries an inverse-variance mean position, the best return's `sensor/platform/scan/ray`, combined `sigma_mm`, multiplicity `n` capped at 255, and contributor `mask` (ground 1, drone 2). In `fuse.json`, `per_platform` counts input returns, `merged` counts best returns plus overlap, and `registration` holds the adapter's capture report. [Design and prototype](../../../../agents/research/fusion/README.md).

**Fixed TLS.** A return is kept when (1) it comes back at least 8 mm + 4σ before the map surface along the same estimated ray, (2) it lies more than 8 mm + 4σ from every map triangle, and (3) its cell is in the open envelope dilated by one cell. σ is the scan's derated point error a + b·r from its `scan.json`. Fixed poses come from resection.

**Fixed TLS thinning.** `voxel_m` (off by default) keeps one real return per voxel, out of core (`thin.py`). At 1 mm it removed only 3 % of the 787 cloud: the scans are not oversampled, so scan spacing is the size lever.

**Limits.** Object surface within about 1–2 cm of the floor or a wall is dropped with the band.
