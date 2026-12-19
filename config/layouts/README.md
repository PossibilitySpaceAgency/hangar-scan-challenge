# config/layouts — camera installations

Up: [config](../README.md) · Schema: [artifacts/installation.py](../../src/hangar/artifacts/installation.py) · Owner: Codex (design)

**Purpose.** Named fixed-camera installations (`*.installation.json`, `hsc.installation` schema): which catalog camera sits on which mount, with pose and lens. `recommended` is the current pick (`multiview8c03`, see `docs/engineering.md`); the others are compared layouts. Read by Design studies, Sim capture and System carving. Code never lists camera positions; add a layout here instead.

**Test.** `uv run --locked pytest -q tests/test_artifacts.py tests/test_design.py`
