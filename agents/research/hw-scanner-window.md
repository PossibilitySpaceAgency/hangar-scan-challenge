# Ground scanner with a programmable scan window (2026-12-18)

Question (ground thread via coordinator): Spot fits only 3 full X9 scans (~6 min each) in the drone's 32 min sortie. Which mm-class scanner can scan a programmable window through an API, and how long per window?

## Answer: RIEGL VZ-600i (catalogue `riegl-vz-600i`)

- **API, verified:** RIEGL's open ROS 2 driver (https://github.com/riegllms/ros-riegl-vz, README) sets `scan_pattern = [line start, line stop, line increment, frame start, frame stop, frame increment]` in degrees, starts acquisition, optionally registers the scan position onboard, and publishes the cloud. Covers VZ-400i / 600i / 1200i. Grade: vendor.
- **Accuracy (datasheet, spec):** precision 1.5 mm @ 25 m, 3D position accuracy 3 mm @ 50 m, ranging 3 mm to 50 m, 105 deg vertical FOV, <6 kg + 0.5 kg battery (fits Spot's 14 kg payload). Up to 2.2 MHz PRR, 4 to 420 lines/s.
- **Time per window (derived, not measured):** Panorama_6mm (<30 s for ~30 M points) implies ~1.07 M usable points/s over a 105 deg line. The polygon mirror sweeps the whole line, so window time depends on its **width** only: line rate ~ 1.07e6 x step / 105 deg.

| Standoff, 3 mm spacing | Step | Lines/s | 30 deg wide | 60 deg wide | Full 360 |
|---|---|---|---|---|---|
| 5 m | 0.034 deg | ~350 | ~3 s | ~5 s | ~60 s |
| 10 m | 0.017 deg | ~175 | ~10 s | ~20 s | ~120 s |
| 15 m | 0.011 deg | ~117 | ~15 s | ~30 s | ~180 s |

Add ~10 s start/stop overhead per window (assumption; not published). Even a full 360 at 3 mm / 10 m (~2 min) is about 3x faster than the X9's 368 s.

- **Price:** none published (Aniwaa "upon request"). A Hong Kong government ceiling of HKD 866,200 (~USD 111k incl. accessories) is in the catalogue as context. Budget it as quote-required, roughly 2x the X9.
- **Risks:** pattern efficiency at arbitrary steps, per-window overhead, licence terms and Spot mounting are unverified; ask RIEGL support.

## Others checked

| Scanner | Window via API? | Evidence |
|---|---|---|
| FARO Focus Premium Max | Not publicly. LS SDK_DEV discontinued (final 2022-02-16, Windows only); LS Web API is NDA + partner contract, docs not public | knowledge.faro.com SDK and LS Web API pages |
| Z+F IMAGER 5016A | No public control API found | web search, datasheet |
| Leica ScanStation P50 | Onboard UI sets a field of view; SDK only via Leica partner programme | Leica developer-partner page |
| Leica RTC360 / RTC700 | Scriptable start via Cyclone 3DR / FIELD 360, no windowing | earlier catalogue research |
| Photoneo MotionCam-3D L on the arm | Snapshot in ~ms, but small footprint (~1-2 m) and arm reach; use for gap fill, not bulk | catalogue entries |
