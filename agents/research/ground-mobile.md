# Ground-mobile scanning: TLS stations, scanner-carrying robots, crane-free overhead

Claude research subagent, 2026-12-17. Research note only. Nothing here edits `config/*.toml`. Where the catalog already holds a value, this note cites the catalog id rather than repeating the research.

Grades: `spec` (maker datasheet), `vendor` (maker web page or press release), `third-party` (reseller, bid sheet, article, paper), `derived` (our arithmetic), `estimate` (our judgement). **unverified** = seen only in a search snippet, or a number we could not find at all.

Rule of thumb used throughout (derived): TLS point spacing scales with range. A "6 mm @ 10 m" setting gives 3 mm at 5 m and 12 mm at 20 m. Coverage at 3 mm needs surface spacing of about 3–4 mm plus noise well under 3 mm. So stand-off distance and scan setting trade one for one.

## A. Repositionable TLS (moved station to station by a cart/AMR)

| Product | Full-dome time @ ~3 mm / ~6 mm at 10 m | Noise / 3D accuracy | Mass, battery | Built-in registration aid | Price USD (source) | Grade |
|---|---|---|---|---|---|---|
| Leica RTC700 (catalog `leica-rtc700`) | 3 mm: 102 s; 6 mm: 51 s (reseller). Datasheet: 6 mm + HDR ~100 s | 0.2 mm @ 10 m, 0.4 mm @ 50 m range noise; 1.3 mm @ 10 m, 3.7 mm @ 50 m 3D | 5.5 kg (+0.68 kg batt), ~4 h | VIS (successor of RTC360 VIS); survey workflows (resection, traverse, known backsight) | 80,992 distributor ([Datum Tech](https://datumtechsolutions.com/collections/laser-scanners/leica-geosystems)); rental 6,000/wk | spec + third-party (already in catalog) |
| Leica RTC360 (catalog `leica-rtc360`, superseded) | 3 mm: 1:40; 6 mm: 0:50; 12 mm: 0:25 | 1.9 mm @ 10 m 3D (catalog) | 5.35 kg + 2×0.34 kg | VIS: 5 cameras + IMU estimate the move between setups for automatic pre-alignment in the field. **No mm figure published** by Leica (VIS page, white paper, Cyclone REGISTER 360 docs all checked). Links are then refined cloud-to-cloud | 75,000 point (60–87k) catalog | third-party times ([ATG](https://atgusa.com/product_specs/rtc360-vs-faro/)) |
| Trimble X9 | High-speed: 3 mm @ 10 m in **6:08**; 4 mm in 3:15; 8 mm in 1:27. Standard: 5 mm 3:33, 8 mm 2:03 | Range noise <1.5 mm @ 30 m; range acc 2 mm; angle <16"; 3D 2.3 mm @ 10 m, 3.0 @ 20 m, 4.8 @ 40 m | 6.05 kg incl. battery; ~3.5 h per battery (3 supplied) | Auto-calibration every scan (no targets); survey-grade self-levelling <3" within ±10° (also inverted); IMU-tracked auto-registration against previous scan. **No registration mm figure published** | Instrument pack 22,000 + Core perpetual config 16,225 = **38,225**; or + Premium config 28,400 = **50,400** (Nebraska DOT bid sheet, list before 15 % discount) ([PDF](https://das.nebraska.gov/materiel/purchasing/121604%20OR/121604%20OR%20ITB%20SIELER5-23-25.pdf)) | spec ([datasheet via GAP](https://www.gap-group.co.uk/media/ailn1siv/sy6150-trimble-x9-3d-laser-scanner-technical-specs.pdf)); price third-party |
| Trimble X7 | Standard: 4 mm in 6:39; 5 mm in 3:43; 11 mm in 1:35. No 3 mm setting. Times include auto-cal and levelling | Range noise <2.5 mm @ 30 m; angle 21"; 3D 2.4 mm @ 10 m, 3.5 @ 20 m, 6.0 @ 40 m | 5.8 kg incl. battery; ~4 h | Same IMU auto-registration and auto-cal as X9. Turnkey X7 + FieldLink on Spot sold since Oct 2021 | ~35,000 "starting at" ([Aniwaa](https://www.aniwaa.com/product/3d-scanners/trimble-x7/)); vendor price not found | spec ([datasheet via GAP](https://www.gap-group.co.uk/media/z5tddtfr/sy1360-trimble-3d-laser-scanner-x7.pdf)); price third-party |
| FARO Focus Premium / Premium Max (catalog `faro-focus-premium-max`) | 3.1 mm @ 10 m: **7:40**; 6.1 mm: 2:18; 12.3 mm: 0:57 (standard quality) | 2 mm @ 10 m, 3.5 mm @ 25 m (third-party) | 4.4 kg incl. battery; ~4 h | On-site registration in SCENE; Trek = Focus on Spot (2020) | **No purchase price found** (two more searches). Rental Premium 350 from 1,448/month ([kwipped](https://www.kwipped.com/rentals/product/faro-focus-premium-350-scanner-rental-bundle/29269), snippet, unverified) | third-party ([ATG](https://atgusa.com/product_specs/rtc360-vs-faro/)) |
| Leica BLK360 G2 (catalog `leica-blk360-g2`) | No 3 mm setting. 6 mm: 75 s; 12 mm: 30 s (scan only) | 4 mm @ 10 m, 8 mm @ 20 m 3D; no range-noise spec | 0.85 kg incl. battery | VIS-style pre-registration in Cyclone FIELD 360; open SDK (catalog) | 22,400 distributor (catalog) | spec |

**What this means for us (A)**
- At 3 mm spacing the RTC700/RTC360 class is ~3.5× faster per station than X9 (102 s vs 368 s) and ~4.5× faster than FARO Premium (460 s). With a 6 mm setting at ≤5 m stand-off we get 3 mm surface spacing in ~50 s per RTC station. Scan time per station is the main time lever for the "time to full scan" score.
- No vendor publishes a mm figure for VIS or Trimble IMU auto-registration. Treat them as **coarse initialisation** for our own cloud-to-cloud/target refinement. Don't treat them as final registration. Modelling assumption (estimate, unverified): VIS/IMU pre-alignment of a few cm and <1°, good enough to seed ICP.
- Trimble X9 is the cheapest survey-grade option (≈38–50k list) and has per-scan auto-calibration and ±10° inverted levelling. Its 3D accuracy is also worse: 2.3 mm vs 1.3 mm @ 10 m on the RTC700. For the 3 mm coverage threshold, RTC700 noise (0.2 mm @ 10 m) leaves much more budget for registration error.
- BLK360 G2 cannot reach 3 mm spacing except at ≤5 m stand-off, and its 4 mm @ 10 m 3D accuracy eats the 3 mm budget. It is fit for envelope/100 mm coverage and is cheap and light (0.85 kg), so a Spot Arm can lift it.
- Battery: every TLS here runs ~3.5–4 h. At 1–2 min per station that is >100 stations per battery, so the robot battery binds first, not the scanner's.
- Automation risk: RTC700 remote control is only through Cyclone FIELD 360 over WLAN; no public API was verified (catalog note). BLK360 G2 has an SDK. Trimble X7/X9 are driven by FieldLink/Perspective, and the Spot integration proves remote triggering exists. API access is unverified for all three.

## B. Ground robot carrying a mast- or arm-mounted scanner

### Robots

| Product | Speed | Runtime / charge | Payload | Localisation | Scanner height reachable | Price USD (source) | Grade |
|---|---|---|---|---|---|---|---|
| Boston Dynamics Spot (catalog `boston-dynamics-spot`) | 1.6 m/s | ~90 min typical, ~60 min powering payloads; Dock: 80 % in ~50 min, 100 % in ~2 h at 25 °C (2.5/3.5 h at 35 °C) | 20.43 kg on top | GraphNav: lidar/visual map recorded once, then autonomous replay; Dock has a unique fiducial. **No localisation accuracy published** (tech summary is qualitative and warns it can go LOST in feature-poor areas) | Back-mounted TLS ≈ 0.9–1.1 m (estimate: 0.61 m body + mount) | 74,500 Explorer kit (2020, TechCrunch, in catalog); ~75k 2025 third-party ([Standard Bots](https://standardbots.com/articles/spot-robot)); arm and Dock price not found | spec ([BD support](https://support.bostondynamics.com/articles/Knowledge/Spot-Specifications-49916), [Dock](https://bostondynamics.com/wp-content/uploads/2020/10/spot-dock.pdf), [GraphNav](https://dev.bostondynamics.com/docs/concepts/autonomy/graphnav_tech_summary)) |
| Spot Arm | — | — | 11 kg lift max; **5 kg continuous at 0.5 m extension**; arm 8 kg | — | Gripper up to **1.8 m** above ground; reach 0.984 m | not found | spec ([BD arm spec](https://dev.bostondynamics.com/docs/concepts/arm/arm_specification)) |
| Spot + Leica BLK ARC (catalog `leica-blk-arc`) | walking | host battery (25 W) | 0.69 kg | GrandSLAM, ±10 mm indoor | ~1 m | quote only | spec |
| Spot + Trimble X7 (turnkey, Oct 2021) | walking | Spot-limited | X7 5.8 kg | Autowalk + FieldLink; X7 IMU registration | ~1 m (estimate) | not found | vendor ([Trimble](https://news.trimble.com/2021-10-19-Trimble-Releases-Turnkey-Autonomous-Robotic-Scanning-Solution?asPDF=1), [LiDAR News](https://lidarnews.com/autonomous-robotic-3d-laser-scanning-system/)) |
| FARO Trek (Focus on Spot, 2020) | walking | Spot-limited; Focus 4.5 h | Focus ~4.4 kg | Autowalk replays a recorded route; scans "automatically aligned to project control" (no mm) | ~1 m (estimate) | not found | vendor ([FARO](https://www.faro.com/en/News-Library/2020/FARO-Launches-Trek-the-Automated-3D-Laser-Scanning-Integration-with-Boston-Dynamics)) |
| Leica RTC360 on Spot | — | — | — | Leica product page exists; content did not load | — | — | unverified ([Leica](https://cm.leica-geosystems.com/products/laser-scanners/scanners/leica-rtc360/leica-rtc360-boston-dynamics-spot)) |
| Clearpath Husky A300 (catalog) | 2.0 m/s | 4 / 8 / 12 h (standard / enhanced / extended battery); charge time not stated | 100 kg | ROS 2; whatever we fit | Mast-limited | €22,500 ex VAT (≈ USD 24–26k, derived) ([Generation Robots](https://www.generationrobots.com/en/404267-husky-a300-ugv-mobile-base-1809.html)) | third-party |
| Clearpath Ridgeback (omni) | 1.1 m/s | 5–8 h | 100 kg; robot 135 kg; 960 × 793 mm | ROS | Mast-limited | not found | spec ([datasheet](https://www.mybotshop.de/Datasheet/Datasheet_Clearpath_Ridgeback.pdf)) |
| MiR600 (catalog `mir-mir600`) | 2.0 m/s | 8 h 20 min at max payload | 600 kg | ±100 mm free; ±2 mm only at a VL docking marker | Mast-limited | not researched | spec |

### Electric telescoping masts (Will-Burt, which now owns Clark Masts and GEROH)

| Mast | Nested → extended | Head payload | Mast mass | Extend time | Twist | Grade |
|---|---|---|---|---|---|---|
| GEROH KVK 8 (cable drive, non-locking) | 2.1 → 8 m | 45 kg | 63 kg | n/s | n/s | spec |
| GEROH KVK 10 / KVK 12 | 2.5 → 10 / 12 m | 50 / 40 kg | 83 / 88 kg | n/s | n/s | spec |
| GEROH 145-8 KVR 5 (locking) | 2.2 → 8 m | 50 kg | 67 kg | n/s | n/s | spec |
| Stiletto (composite) 10 m / 15 m | 1.7 → 9.9 m / 2.4 → 15.0 m | 113 / 91 kg | 121 / 145 kg | 162 s / 240 s | ±1° | spec |
| Stiletto HD 10 m | 2.0 → 10 m | 181 kg | 180 kg | 60 s | ±1° (48 % less deflection than Stiletto) | spec |
| Stiletto AL HD 12 m | 2.58 → 12 m | 272 kg | 260 kg | <130 s | ±0.7° | spec |
| GEROH SPM 260-12 / 300-15 / 360-18 (spindle) | 2.5 → 12 / 3.4 → 15 / 3.9 → 18 m | 250 kg | 305 / 600 / 675 kg | n/s | ±0.5° | spec |
| GEROH Low-Profile SPM 280-8 | 1.49 → 8 m | 80 kg | 245 kg | n/s | ±0.6° | spec |
| Clark QT-M / QTX-M15 (pneumatic, hand pump) | e.g. 2.8 → 15 m | 10 kg | n/s | n/s | n/s | spec; **not electric** ([leaflet](https://www.targikielce.pl/storage/file/core_files/2026/7/31/6fc407ec208c613463a7d77496d57d3d/PP-2465-E-TC-QT-M-Series-leaflet.pdf)) |

Source for all Will-Burt/GEROH rows: [Will-Burt Defense Electro-Mechanical Telescopic Masts brochure (2026)](https://willburt.com/wp-content/uploads/2026/03/Defense%20Electro-Mechanical%20Telescopic%20Masts%20Product%20Brochure.pdf). **No mast price found.** Will-Burt resellers quote by phone only ([Markertek](https://www.markertek.com/product/wilb-903614/will-burt-903614-25-foot-hurry-up-telescoping-mast)). Estimate (unverified): USD 15–60k depending on height and drive. Voltage and deflection for the KVK/KVR/SPM families are not published.

**What this means for us (B)**
- Spot is a short-endurance carrier: ~60 min with payload power, then ~50 min on the Dock to 80 %. Over a multi-hour 787 job, plan ~50 % duty cycle per Spot or carry spare batteries (swapping needs a human; the Dock is autonomous). Its scanner height (~1 m, or 1.8 m on the arm with ≤5 kg) cannot see a 787 upper fuselage (~6 m crown) or the tail (~17 m) at grazing angles.
- Husky A300 (100 kg) carries a GEROH KVK 8/KVK 10 class mast (63–83 kg) plus a 6 kg TLS to 8–10 m. That is within payload on paper, but a 10 m mast on a 1 m wheelbase is a **tip-over and sway risk** (estimate; no stability data for that combination). MiR600 (600 kg, 240 kg self-mass) can carry a Stiletto HD 10 m or AL HD 12 m. Stability still needs a check and probably outriggers. Masts are normally vehicle- or trailer-mounted.
- Mast twist ±0.5–1° means **the mast top pose can't come from kinematics**: 1° at 10 m range is ~175 mm. The scanner's own levelling gives tilt (RTC700 3", X9 <3" within ±10°). Heading and position must come from registration to the previous cloud or targets, or from a total-station prism on the head (catalog `leica-nova-ts60` + `leica-gpr1-gph1`). Extending under wind or vibration also needs a settle time before the scan.
- GraphNav and MiR give 2–10 cm class base pose (MiR ±100 mm spec; Spot unpublished). That is fine for navigation and seeding ICP, and useless for the 3 mm score. Final pose must come from scan-to-scan registration plus fiducials/total station.

## C. Crane-free overhead options (not drones)

| Option | Height / workspace | Payload | Speed | Unattended? | Price USD | Grade / source |
|---|---|---|---|---|---|---|
| Genie GS-4655 scissor (catalog `genie-gs-4655`) | 13.95 m platform, drivable at full height | 350 kg | 0.22 m/s raised; raise 92 s | **No.** Manned MEWP; autonomy would be a retrofit | not researched (rental likely) | spec |
| JLG autonomous boom (EC600AJ with autonomous end-effector) + leader-follower micro scissors | n/s | n/s | n/s | **Not commercially available.** Announced at CES Jan 2026 as a concept/demonstration with no release date. CES 2025 showed an AMR beside a MEWP, also a demo | n/a | third-party ([Equipment World](https://www.equipmentworld.com/technology/article/15814271/jlg-reveals-robotics-moves-for-aerial-lifts-to-start-2026), [JLG](https://www.jlg.com/en/directaccess/2025-recap-important-developments-in-mewps-whats-coming-next)) |
| Haulotte Pulseo electric scissors | up to 21 m, drivable at full height (headline) | n/s | n/s | No autonomy found | n/s | snippet, unverified ([RER](https://www.rermag.com/aerial-lifting/aerial-equipment/article/55316767/haulottes-new-electric-scissor-lifts-hit-21-meters-in-height-drivable-at-full-height)) |
| Mast on a mobile base (section B) | 8–18 m | 40–250 kg | extend 60–240 s | Yes in principle (electric, remote control); stability on an AMR unproven | not found | spec |
| Spidercam PRO (Ross Video) cable robot | flight space up to **120 × 120 m** (height not stated) | **34 kg** | 9 m/s | Record/playback of moves; operator-driven broadcast system. Winches 208–480 VAC; dolly battery ≥4 h | not found (rental/service model) | vendor ([cut sheet](https://documentation.rossvideo.com/files/Cut%20Sheets/Robotics/Spidercam/spidercam%20PRO%20Cut%20Sheet.pdf)) |
| Spidercam MINI | 60 × 60 m, 90 m wire | 10 kg | 6 m/s (sheet also says 10) | Pre-programmable paths | not found | vendor ([cut sheet](https://documentation.rossvideo.com/files/Cut%20Sheets/Robotics/Spidercam/spidercam%20MINI%20Cut%20Sheet.pdf)) |
| Fraunhofer IPA IPAnema 3 (industrial cable-driven parallel robot) | 16 × 11 × 6 m built; "up to 100 m edge" claimed | >250 kg | up to 10 m/s | Research/engineering service, not an off-the-shelf product | n/a | vendor ([Fraunhofer IPA](https://www.ipa.fraunhofer.de/en/current-research/robot-and-assistive-systems/intralogistics-and-material-flow/cable-driven-parallel-robot.html)) |

**What this means for us (C)**
- Spidercam PRO is the only commercial, catalogue-real overhead carrier found that spans an 80 × 72 m hangar and lifts a 6 kg TLS (34 kg payload). The open questions, all unverified: anchor height vs 24 m eaves and the 20 m crane, positioning accuracy (not published), price, and whether "record/playback" counts as autonomous under the rules. A cable dolly also swings, so the scanner pose must be self-registered just as on a mast. It can hover and scan downward at 3 mm-class spacing over wings and the fuselage crown, which no ground robot can see.
- No commercially autonomous MEWP exists as of Dec 2026. A scissor lift fails the "autonomous" rule unless we accept a retrofit, which isn't a real product.
- The practical crane-free height ladder is: Spot ~1 m → Spot Arm 1.8 m → AMR + mast 8–12 m (GEROH KVK / Stiletto HD) → cable robot (whole volume). For a 787 the crown (~6 m) needs ≥8 m sensor height to look down on it. The fin top (~17 m) can be scanned obliquely from the ground or a mast at range, at coarser spacing.

## Registration accuracy (literature)

| Method | Result | Source / grade |
|---|---|---|
| Sphere targets, network registration, 4 TLS (Z+F 5010C, Riegl VZ-400, Leica P40, Trimble TX8), 5 spheres per scan | Cyclone RMSE 1.0–1.7 mm; target residual RMS 1.05–1.57 mm; max 1.4–2.5 mm | third-party ([Sensors 2025, 25(24) 7512](https://www.mdpi.com/1424-8220/25/24/7512)) |
| Target-based vs ICP vs plane-based, FARO Focus 3D X130, two heritage sites | Plane-based misclosure 0.5–1.1 mm, absolute 1.3–2.1 mm; ICP mean 2.9 mm (64 % of pairs <4 mm); target-based 4.0 mm avg, max 13.8 mm horizontal (poor target geometry) | third-party ([ISPRS Archives XLII-2/W9, 2019](https://isprs-archives.copernicus.org/articles/XLII-2-W9/779/2019/isprs-archives-XLII-2-W9-779-2019.pdf)) |
| Point-to-point ICP vs point-to-plane, Leica ScanStation 2 | ICP forward/backward RMSE gap 4.3 mm avg (max 14.6), misclosure 5.4 mm; point-to-plane 0.03 mm and 0.8 mm | third-party ([ISPRS Annals II-5/W2, 2013](https://isprs-annals.copernicus.org/articles/II-5-W2/91/2013/isprsannals-II-5-W2-91-2013.pdf)) |
| Husky + FARO Focus S70, RTK-GNSS/odometry pose seeding then SCENE cloud-to-cloud (outdoor crops) | Nav + C2C mean point error 20.7 mm (max 30.2); sphere-target 13.7 mm (max 21.0) | third-party ([arXiv 2404.04404](https://arxiv.org/pdf/2404.04404)) |
| Leica RTC360 VIS / Trimble X7–X9 IMU auto-registration | **No published mm figure.** Vendors report average error, overlap and consistency per link in software | unverified |
| NavVis VLX 2/3 (mobile, SLAM) vs Z+F 5016 reference | mean ~1–4 mm on test field, max 12–15 mm, local shifts to 17 mm; TLS reference network max 2.6 mm | third-party ([ISPRS Archives XLVIII-1/W6, 2025](https://isprs-archives.copernicus.org/articles/XLVIII-1-W6-2025/107/2025/isprs-archives-XLVIII-1-W6-2025-107-2025.pdf)) |

Take-away: a well-designed sphere/target network gives **~1–2 mm RMS**. Point-to-plane cloud-to-cloud on good overlap gives **~1–3 mm**. Point-to-point ICP and poor geometry give 3–15 mm. Field robot systems with pose seeding report **14–21 mm**, but on vegetation, not rigid aircraft skin. On smooth, featureless fuselage, cloud-to-cloud ICP is poorly constrained along the fuselage axis (estimate). So plan fixed targets/spheres or total-station-measured prisms around the object, never on it.

## Published TLS-on-robot / aircraft examples

- **Spot + Leica BLK ARC at ST Engineering MRAS** (nacelle/thrust-reverser factory): scans the facility for a digital twin, not the aircraft. No accuracy figures ([BD case study](https://bostondynamics.com/case-studies/spot-at-st-engineering-mras/)).
- **Trimble X7 on Spot** (turnkey, 2021) and **FARO Trek** (Focus on Spot, 2020): construction sites. No aircraft example found.
- **Clearpath Husky A200 + FARO Focus M70** (UCL): stop-and-go TLS, ~5 min per scan, 8 scans in ~46 min including driving. Gmapping/AMCL pose seeding, manual final alignment ([UCL AAM](https://discovery.ucl.ac.uk/10169513/7/Pawar_Automated%20Multimodal%20Data%20Capture%20for%20Photorealistic%20Construction%20Progress%20Monitoring%20in%20Virtual%20Reality_AAM.pdf)).
- **Husky A200 + FARO Focus S70**: field phenotyping, 7–10 min per station; the authors propose a taller mast as future work ([arXiv 2404.04404](https://arxiv.org/pdf/2404.04404)).
- **CTI Systems "Twin Scan Control"**: a FARO Focus scans the actual aircraft in a paint hangar (Satys, Blagnac) so teleplatforms keep distance from the skin. Commercial and aircraft-specific, but fixed/overhead, not a ground robot. No numbers ([FARO case study](https://www.faro.com/en/Resource-Library/Case-Study/FARO-Scanner-Elevates-Aircraft-Painting), [Aviation Business News](https://www.aviationbusinessnews.com/mro/cti-systems-makes-breakthrough-with-anti-collision-aircraft-approach-control-system/)).
- **Air-Cobot (Airbus/Sterela 4MOB)**: ground robot circling the aircraft with 2D lidars and stereo, localised against the aircraft model. **Airbus Hangar of the Future** ground platform + drone: data acquisition cut from ~2 h to 15 min. No accuracy published ([Soton review](https://eprints.soton.ac.uk/510155/1/a-comprehensive-review-of-robotics-aided-aircraft-non-destructive-inspection-towards-the-smart-hangar.pdf)).
- **Univ. Cincinnati UAV + UGV + arm scanner**: AIAA 2020, simulation only ([UC](https://ceas.uc.edu/research/centers-labs/intelligent-robotics-and-autonomous-systems-laboratory/projects/robotics-assisted-3d-scanning-of-aircraft-for-reverse-engineering.html)).
- **No published example found of a TLS on Spot or an AMR scanning a whole aircraft.**

## Sources

- Trimble X9 datasheet (GAP Group host): https://www.gap-group.co.uk/media/ailn1siv/sy6150-trimble-x9-3d-laser-scanner-technical-specs.pdf
- Trimble X7 datasheet (GAP Group host): https://www.gap-group.co.uk/media/z5tddtfr/sy1360-trimble-3d-laser-scanner-x7.pdf
- Nebraska DOT bid 121604 (Trimble X9 unit prices): https://das.nebraska.gov/materiel/purchasing/121604%20OR/121604%20OR%20ITB%20SIELER5-23-25.pdf
- Aniwaa Trimble X7 price: https://www.aniwaa.com/product/3d-scanners/trimble-x7/
- ATG USA RTC360 vs FARO Premium scan times: https://atgusa.com/product_specs/rtc360-vs-faro/
- Leica VIS page: https://leica-geosystems.com/products/laser-scanners/scanners/leica-rtc360/visual_inertial_system_technology
- Leica SLAM white paper: https://leica-geosystems.com/en-in/products/laser-scanners/scanners/slam-in-terrestrial-laser-scanning-white-paper
- Cyclone REGISTER 360 RTC360 auto-registration: https://rcdocs.leica-geosystems.com/cyclone-register-360/latest/automatic-registration-from-rtc360
- Spot specifications: https://support.bostondynamics.com/articles/Knowledge/Spot-Specifications-49916
- Spot Dock: https://bostondynamics.com/wp-content/uploads/2020/10/spot-dock.pdf
- Spot Arm spec: https://dev.bostondynamics.com/docs/concepts/arm/arm_specification
- GraphNav technical summary: https://dev.bostondynamics.com/docs/concepts/autonomy/graphnav_tech_summary
- Spot price (third-party): https://standardbots.com/articles/spot-robot
- BD laser scanning / ST Engineering: https://bostondynamics.com/solutions/digital-twin/laser-scanning/ ; https://bostondynamics.com/case-studies/spot-at-st-engineering-mras/
- Trimble X7 + Spot: https://news.trimble.com/2021-10-19-Trimble-Releases-Turnkey-Autonomous-Robotic-Scanning-Solution?asPDF=1 ; https://lidarnews.com/autonomous-robotic-3d-laser-scanning-system/
- FARO Trek: https://www.faro.com/en/News-Library/2020/FARO-Launches-Trek-the-Automated-3D-Laser-Scanning-Integration-with-Boston-Dynamics
- Husky A300 price/runtime: https://www.generationrobots.com/en/404267-husky-a300-ugv-mobile-base-1809.html
- Ridgeback datasheet: https://www.mybotshop.de/Datasheet/Datasheet_Clearpath_Ridgeback.pdf
- Will-Burt electro-mechanical masts: https://willburt.com/wp-content/uploads/2026/03/Defense%20Electro-Mechanical%20Telescopic%20Masts%20Product%20Brochure.pdf
- Clark QT-M leaflet: https://www.targikielce.pl/storage/file/core_files/2026/7/31/6fc407ec208c613463a7d77496d57d3d/PP-2465-E-TC-QT-M-Series-leaflet.pdf
- Markertek Will-Burt (no online price): https://www.markertek.com/product/wilb-903614/will-burt-903614-25-foot-hurry-up-telescoping-mast
- JLG CES 2026: https://www.equipmentworld.com/technology/article/15814271/jlg-reveals-robotics-moves-for-aerial-lifts-to-start-2026 ; https://www.jlg.com/en/directaccess/2025-recap-important-developments-in-mewps-whats-coming-next
- Spidercam PRO / MINI: https://documentation.rossvideo.com/files/Cut%20Sheets/Robotics/Spidercam/spidercam%20PRO%20Cut%20Sheet.pdf ; https://documentation.rossvideo.com/files/Cut%20Sheets/Robotics/Spidercam/spidercam%20MINI%20Cut%20Sheet.pdf
- Fraunhofer IPA cable robots: https://www.ipa.fraunhofer.de/en/current-research/robot-and-assistive-systems/intralogistics-and-material-flow/cable-driven-parallel-robot.html
- Registration papers: https://www.mdpi.com/1424-8220/25/24/7512 ; https://isprs-archives.copernicus.org/articles/XLII-2-W9/779/2019/isprs-archives-XLII-2-W9-779-2019.pdf ; https://isprs-annals.copernicus.org/articles/II-5-W2/91/2013/isprsannals-II-5-W2-91-2013.pdf ; https://arxiv.org/pdf/2404.04404 ; https://isprs-archives.copernicus.org/articles/XLVIII-1-W6-2025/107/2025/isprs-archives-XLVIII-1-W6-2025-107-2025.pdf
- Robot TLS examples: https://discovery.ucl.ac.uk/10169513/7/Pawar_Automated%20Multimodal%20Data%20Capture%20for%20Photorealistic%20Construction%20Progress%20Monitoring%20in%20Virtual%20Reality_AAM.pdf ; https://eprints.soton.ac.uk/510155/1/a-comprehensive-review-of-robotics-aided-aircraft-non-destructive-inspection-towards-the-smart-hangar.pdf ; https://www.faro.com/en/Resource-Library/Case-Study/FARO-Scanner-Elevates-Aircraft-Painting
