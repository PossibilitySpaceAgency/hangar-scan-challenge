# config/stations — fixed scanner stations

Up: [config](../README.md) · Owner: Codex (system.acquire)

**Purpose.** Fixed TLS station sets for the `fixed-tls` pipeline: `fixed-tls-12.json` lists the 12 station poses and scanner ids that `system.acquire` plans windows for.

**Test.** `uv run --locked pytest -q tests/test_scan_pipeline.py`

**Ground + drone.** `ground-drone.json` is the submission stage: Spot + VZ-600i windows time-boxed to the drone's sortie, plus the Spirit drone config; `tests/test_ground_drone_stage.py` checks it against the drone Sim config.

**Ground.** ground.json selects one physical X9 on Spot (the G1 ground-only stage). The stage counts the scanner once regardless of the route length. High speed 3 mm at 10 m uses 0.3 mrad and 368 s per full dome. The route limit is 20 stops. Run tests/test_ground_stage.py and tests/test_stage_sequence.py.
