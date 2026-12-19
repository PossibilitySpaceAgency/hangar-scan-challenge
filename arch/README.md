# arch — generated architecture graph and Blueprint

Up: [README](../README.md) · Spec: [design § Code structure](../docs/design.md#code-structure)

**Purpose.** Generated, do not edit. `tools/arch_graph.py` writes `hsc.architecture.{json,mmd}` from the module manifests; `tools/system_map.py` writes `system-map.{json,html}` (the Blueprint page: Story and Decisions tabs from `agents/plan/blueprint.toml`, `docs/design.md` § Decisions and README § Results; Plan tab from `agents/plan/workflow.csv`); `tools/roi.py` writes `roi.html` (ROI vs today's scanning process, from `agents/plan/roi.toml`, README § Results and the `ground-drone` BOM; the Blueprint Story links it). The lab server serves `system-map.json` to the UI. Whoever changes a manifest or the sheet regenerates and commits them.

**Test.** `python tools/arch_graph.py --check && python tools/system_map.py --check` (both in `tools/check.sh`); `tests/test_roi.py` fails if `roi.html` is stale.
