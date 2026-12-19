# Hangar workpieces

The [suite](../../config/cases.toml) loads **one object at a time**. Select its name in the lab or use its folder ID on the CLI. The empty hangar is a separate false-positive control. All fifteen binary STLs are tracked in this private repo, in metres with Z up and the centre of the XY bounding box at the origin. Only Sim and offline evaluation get the object.

## Why these fifteen

GrayMatter's [industry overview](https://graymatter-robotics.com/solutions/), [steel tray grinding](https://www.fanucamerica.com/case-studies/grinding-out-results-how-a-steel-fabricator-boosted-output-upskilled-workers), [truck caps](https://www.techbriefs.com/component/content/article/53212-how-smartcap-uses-ai-powered-robots-to-manufacture-steel-truck-cap-systems) and [shipbuilding demonstrations](https://www.hii.com/news/hii-teams-with-graymatter-robotics-to-integrate-physical-ai-into-manned-and-unmanned-shipbuilding) motivated the mix. These are test geometries. We have no customer CAD or knowledge of the challenge's hidden objects.

The previews are independently scaled. Click a name for its source, licence and changes. Clearance is a conservative lower bound in metres for placements a and b, rounded down. Dimensions are local X × Y × Z in metres.

| Workpiece | Preview | Dimensions | Triangles | Clearance a / b | What can go missing |
|---|---|---|---:|---|---|
| [Welded battery tray](battery-tray/SOURCE.md) | ![Tray](battery-tray/preview.png) | 1.52 × 0.99 × 0.67 | 14,884 | 18.83 / 14.73 | Six deep bays, fork pockets, lifting holes |
| [Pickup truck cap](truck-cap/SOURCE.md) | ![Cap](truck-cap/preview.png) | 1.94 × 2.45 × 0.89 | 9,990 | 18.61 / 5.88 | Window returns, thin walls and inner roof |
| [Portable air compressor](air-compressor/SOURCE.md) | ![Compressor](air-compressor/preview.png) | 0.60 × 1.68 × 1.18 | 79,037 | 18.32 / 12.13 | Motor fins, handle and tank underside |
| [ABB IRB 6700 arm](industrial-arm/SOURCE.md) | ![Arm](industrial-arm/preview.png) | 2.42 × 0.82 × 2.28 | 66,530 | 18.59 / 13.30 | Wrist face, joint gaps and overhangs |
| [Marine propeller](marine-propeller/SOURCE.md) | ![Propeller](marine-propeller/preview.png) | 2.92 × 2.92 × 1.94 | 38,200 | 17.98 / 3.90 | Undercut blade roots and thin trailing edges |
| [Engine inlet ring](nacelle-inlet/SOURCE.md) | ![Inlet](nacelle-inlet/preview.png) | 3.62 × 3.62 × 1.51 | 67,104 | 16.60 / 13.39 | Rolled lip, inner throat, 72 flange holes |
| [Ship hull block](hull-block/SOURCE.md) | ![Hull block](hull-block/preview.png) | 12.80 × 6.40 × 2.16 | 29,242 | 17.33 / 4.21 | Repeated stiffeners and openings behind deep webs |
| [Perseverance rover](concave-machine/SOURCE.md) | ![Rover](concave-machine/preview.png) | 2.70 × 3.11 × 1.85 | 199,454 | 19.64 / 16.74 | Suspension, belly and arm cavities |
| [Global Hawk UAV](global-hawk/SOURCE.md) | ![UAV](global-hawk/preview.png) | 35.40 × 17.40 × 6.33 | 36,667 | 13.16 / 11.68 | Thin wings and landing gear. Only span is calibrated |
| [NASA crawler-transporter](crawler-transporter/SOURCE.md) | ![Crawler](crawler-transporter/preview.png) | 39.93 × 32.75 × 7.73 | 270,861 | 11.76 / 9.46 | Track shoes, undercarriage and cross braces |
| [Space Shuttle orbiter](shuttle-orbiter/SOURCE.md) | ![Orbiter](shuttle-orbiter/preview.png) | 37.37 × 23.80 × 16.11 | 45,136 | 3.39 / 3.39 | Engine bells, belly and high tail |
| [Patrol vessel on keel blocks](patrol-vessel/SOURCE.md) | ![Patrol vessel](patrol-vessel/preview.png) | 50.00 × 12.00 × 12.69 | 24,240 | 6.81 / 6.81 | Recessed ports, flared hull and deck overhangs |
| [Steel through-truss bridge span](truss-bridge/SOURCE.md) | ![Bridge](truss-bridge/preview.png) | 57.62 × 15.20 × 10.71 | 29,782 | 8.60 / 7.46 | Top bracing, gusset holes and girders below deck |
| [Horizontal process vessel](process-vessel/SOURCE.md) | ![Vessel](process-vessel/preview.png) | 48.00 × 12.24 × 15.07 | 135,994 | 4.43 / 4.43 | Nozzles, underside and saddle openings |
| Boeing 787-10 (the challenge's own `b787_10.stl`, raised 10 mm so the tyres touch z = 0) | | 68.30 × 60.12 × 17.03 | 107,074 | 4.26 / 3.79 | Full-hangar stress case, high tail and nacelles |

## Checks and interpretation

Run `.venv/bin/pytest -q tests/test_object_suite.py`. Every triangle lies inside a checked box. Each box must clear every above-floor map triangle's box and the three starting positions by 2 m, an engineering buffer. Feet, wheels or rails touch z = 0. Static clearance says nothing about a future robot route. Placement b is reserved for blind runs. The geometry check also covers the shifted crane fault.

Judge draws 200,000 independent area-weighted samples per object by default. At least 150,000 samples clear the floor by 3 mm in the repeatable test. The five additional large models also undergo a two-million-point draw. At least 1.9 million samples must clear the floor by 3 mm. The largest approximate 95% sampling half-width on whole-object coverage is 0.22 percentage points at 200,000 samples and 0.07 at two million. This precision does not extend to individual holes or wires. Raw triangle counts, measured point counts and Judge samples describe different things. Hidden faces count in coverage. The arm, compressor, rover, UAV, crawler and orbiter are multi-surface visualization meshes with open seams. The other nine are closed solids. See [scan evidence](../../docs/engineering.md) for scope.

## Rebuilding the assets

The committed STLs run without downloads. Raw sources stay in ignored `raw/` folders. From the repo root with the locked dev environment, run these only to regenerate geometry.

- `.venv/bin/python .local/objects/import_models.py --fetch` downloads the compressor, arm and UAV and checks [hashes](sources.sha256). It also grounds the challenge sample without changing the original.
- `.venv/bin/python .local/objects/marine-propeller/build.py --fetch` downloads the OpenFOAM geometry and builds the mounted propeller.
- `.venv/bin/python .local/objects/workpieces.py` makes four original solids with assumed dimensions for the tray, cap, inlet and ship block.
- `.venv/bin/python -I .local/objects/prepare.py concave-machine` rebuilds the rover from its NASA GLB with DracoPy, as described in the script. Its historical ID stays stable for scan pairing and fault tests.

- `.venv/bin/python .local/objects/launch_vehicles.py --fetch` verifies [NASA files](large.sha256), scales the crawler by length and assembles the orbiter.
- `.venv/bin/python .local/objects/large_fabrications.py` makes three original closed solids for the bridge, patrol vessel and process vessel.

The drill press, wire mast, cut-down rocket and mixed vehicle group are retired. [Regression poses](regression.toml) retain the old thin-feature labels and coordinates so historical studies remain interpretable. The 42 MB vehicle-group mesh stays local.

## Placement a scans

2026-12-18, recommended installation, seed 7, downsample 8. These simulated scans ran on the shared checkout during development. Use the table to check the assets. Pipeline revisions varied across runs. For the common check use `--stage fixed-tls --spacing-mm 25` with the default 12 fixed stations. This deliberately coarse scan exposes visibility gaps at low cost. Mobile columns use the default `ground-drone` stage on five objects. A dash means no completed mobile run. All 15 runs logged zero contacts. Only the mobile runs test robot motion.

| Workpiece | Fixed points | Fixed 3 mm | Fixed 100 mm | Mobile points | Mobile 3 mm | Mobile 100 mm |
|---|---:|---:|---:|---:|---:|---:|
| Welded battery tray | 61,634 | 6.77% | 97.12% | 4,168,080 | 32.49% | 83.57% |
| Pickup truck cap | 148,487 | 13.00% | 100.00% | 7,503,883 | 55.45% | 100.00% |
| Portable air compressor | 41,114 | 10.49% | 99.44% | 3,433,178 | 74.08% | 99.54% |
| ABB IRB 6700 arm | 78,820 | 9.97% | 97.01% | 7,250,938 | 70.67% | 97.28% |
| Marine propeller | 214,323 | 14.83% | 97.69% | — | — | — |
| Engine inlet ring | 426,378 | 15.91% | 96.66% | — | — | — |
| Ship hull block | 2,769,933 | 7.20% | 95.40% | — | — | — |
| Perseverance rover | 222,667 | 7.72% | 96.86% | 24,262,117 | 68.91% | 98.57% |
| Global Hawk UAV | 3,514,764 | 13.00% | 84.99% | — | — | — |
| Boeing 787-10 | 30,677,724 | 19.84% | 95.64% | — | — | — |

**Why the tray stays.** The mobile run returned 4.17 million points. In the 60,000-sample heatmap, 11,060 of 11,068 samples on the flat outer walls had a return within 3 mm. None of the 5,987 bay-floor samples did. To repeat the count, transform `coverage-map.npz` XYZ back to tray coordinates and count `dist_mm <= 3`. Select the bay floors at z = 139 mm and flat walls at |x| = 720 or |y| = 455 mm with 139 < z < 653 mm. Use a 0.001 mm tolerance on coordinate equality. The table uses the full 200,000 samples.

**Small components.** Judge groups faces by shared vertices rounded to 1 µm, which can merge parts counted separately on import. The 200,000-sample draw missed 137 of the rover's 1,859 connected mesh components and 3 of the compressor's 249. For the fixed runs we made a separate 512-point draw on each of the 2,043 components with fewer than 512 samples. Of the previously unsampled components, 76 on the rover and none on the compressor had at least one return within 3 mm. Nearby surfaces can supply such a hit. This checks proximity only. The whole-object scores above stay unchanged.

To reproduce a single scan and the supplementary check, give the scanner the case's path and placement from the TOML. The scanner command dispatches the model to Sim. The diagnostic reads the completed PLY and uses only evaluation-side truth. Run one job at a time. Run the diagnostic before the next scan, since local storage keeps only the newest PLY. Earlier scores, heatmaps and motion files remain available.

```sh
.venv/bin/python -m hangar.pipeline scan .local/objects/air-compressor/model.stl --x -6 --y -10 --yaw 35 --stage fixed-tls --spacing-mm 25 --out runs/scan/compressor-check
.venv/bin/python .local/objects/detail_check.py runs/scan/compressor-check
```

## Large workpiece accuracy

These two independent simulations use placement a, the recommended installation, 12 fixed TLS stations, seed 7, downsample 8 and two million area-weighted Judge samples each. Target spacing was 40 mm to keep the serial checks small. The earlier ten ran at 25 mm. Treat the groups separately. Both logged zero setup contacts. The crawler, bridge and process vessel have the same two-million-sample geometry check and two verified poses each. They have no measured return counts yet. These runs do not test moving robot routes.

**Return accuracy** measures how close each simulated point is to the nearest mesh surface. The percentage uses all returns. RMS in millimetres uses only points within 100 mm, following Judge. **Surface coverage** goes in the opposite direction. It asks how many sampled mesh locations have a nearby return, including the hidden side of the object. The 3 mm threshold applies to distance. It does not require a 3 mm grid.

| Object | Simulated points | Within 3 mm | Return accuracy | RMS (mm) | Surface ≤3 mm | Surface ≤100 mm |
|---|---:|---:|---:|---:|---:|---:|
| Space Shuttle orbiter | 6,743,414 | 5,201,551 | 77.14% | 2.63 | 5.88% | 81.49% |
| Patrol vessel | 12,104,407 | 9,151,341 | 75.60% | 2.69 | 9.45% | 94.64% |

Use the same settings to reproduce a single check. Only the newest local PLY is retained.

```sh
.venv/bin/python -m hangar.pipeline scan .local/objects/shuttle-orbiter/model.stl --x 1 --y -5 --yaw 10 --stage fixed-tls --spacing-mm 40 --samples 2000000 --out runs/scan/shuttle-check
```
