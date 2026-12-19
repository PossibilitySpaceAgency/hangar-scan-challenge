# sim — the simulator (truth side)

Up: [hangar](../README.md) · Spec: [design § The firewall](../../../docs/design.md#the-firewall) · Owner: Codex

**Purpose.** Everything that knows the object: render what commercial sensors would observe, execute platform commands, and keep the true placement private. System never imports Sim (import contracts).

| Child | What |
|---|---|
| [ground](ground/README.md) | Spot ground scanner and comparison configurations |
| [cameras](cameras/README.md) | Fixed-camera capture of the envelope stage: frames, masks, drift and flip faults |
| [scanners](scanners/README.md) | Commercial TLS model: windowed scans with noise |
| [platforms](platforms/README.md) | Ground (Spot) and drone stage adapters: execute plans, contacts, timing |
| [experiments](experiments/README.md) | Drone and aerial Sim used by the ground-drone stage |


**Test.** `uv run --locked pytest -q tests/test_scan_pipeline.py tests/test_system_carve.py`
