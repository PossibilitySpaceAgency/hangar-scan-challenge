# hangar — the backend package

Up: [README](../../README.md) · Spec: [design § Code structure](../../docs/design.md#code-structure) · Owner: Codex (backend), except `catalog/` (Claude hardware lead)

**Purpose.** Everything that runs in Python: the firewall parts, their shared types and kernels, and the orchestration and HTTP layers that run them. The browser client lives in `ui/` and only talks to the lab server over HTTP.

| Folder | Part | What it owns |
|---|---|---|
| [artifacts](artifacts/README.md) | shared | Versioned artifact types that cross parts (installation, measurements, envelope, scans) |
| [kernel](kernel/README.md) | shared | Truth-agnostic geometry: cameras, coverage, raycasting |
| [site](site/README.md) | shared | The public hangar map |
| [catalog](catalog/README.md) | catalog | Products, assemblies, BOM |
| [design](design/README.md) | design | Mounts, layouts, coverage studies |
| `sim/` ([parent](sim/README.md)) | sim | Truth: camera, scanner and platform models |
| [system](system/README.md) | system | The solution: envelope, acquisition, localization, fusion |
| [judge](judge/README.md) | judge | Scores against truth |
| [pipeline](pipeline/README.md) | orchestration | Runs Sim, System and Judge for one object |
| [service](service/README.md) | orchestration | Hosted execution service (STL in, PLY out) |
| [runs](runs/README.md) | orchestration | Immutable revisions, run artifacts and job queue |
| [lab](lab/README.md) | orchestration | Private browser UI server and run inspection (D26) |

**Names.** The drone's code is `sim.experiments.drone` (truth side) and `system.experiments.aerial` (System side); both are live in the `ground-drone` stage despite the folder name. The ground robot is `sim.ground` and `system.ground` (`tools/mobile_run.py` keeps its pre-promotion name). `lab` is the local UI server. A "joint run" in the research notes is a `ground-drone` stage run.

**Boundaries.** Import contracts in `pyproject.toml` (RS7): parts never import each other; they share only `artifacts`, `kernel` and `site`. Orchestration may run parts but the servers import none.

**Test.** `uv run --locked sh tools/check.sh` (the whole gate) or `uv run --locked pytest -q tests/test_<module>.py`. Each module README lists its `tests:`.
