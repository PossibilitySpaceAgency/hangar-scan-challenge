# Pass-1 fixed cameras: sourcing comparison

Claude camera-sourcing agent, 2026-12-17. Research note, tracked in the private repo (D16). The catalog entries are in `config/sensors.toml` (ids `axis-q1809-le`, `lucid-trt245s-mc`, `teledyne-bfs-pge-244s8m`, `axis-q1808-le`).

Grades follow `config/README.md`: `spec` (datasheet, page), `vendor` (maker web page), `third-party` (reseller), `derived` (our calculation), `assumption` (our judgement), `snippet` marks a figure seen only in a search-engine summary and not on the live page.

## Bottom line

| Position | Recommendation | Unit cost | x4 |
|---|---|---|---|
| Low corners (±38, ±35.65, 2.5) | **Axis Q1809-LE** (02870-001, 12–24 mm wide variant), wall arm included, two steel bollards in front of each pole/wall mount | $7,367.99 camera (CDW, observed) + 2 × $160 bollard (Uline H-11153F, snippet) | $30,752 |
| Roof (±20, ±20, 26.7) | **LUCID Triton2 TRT245S-MC** (24.5 MP mono, IMX540) + **Edmund #22-834 8 mm UAV lens** (1.2" full coverage) + **LUCID IP67 tube IPTC-D590L815**, on a strut bracket hung from roof steel | $1,550 + $1,030 (snippet; UK page observed £716 ex VAT) + $110 + ~$200 bracket (assumption) | $11,560 |
| **Total for 8** | | | **≈ $42,300** (cameras + optics + enclosures + bollards + bracket estimate; excludes PoE switch, cabling, M12 cables, install labour) |

All-Axis alternative (one SKU, one SDK, IK10 everywhere): 8 × $7,367.99 = $58,944 + $1,280 bollards = **$60,224**, about **$17.9k more** like for like (roof: 4 × $7,368 − 4 × $2,890), for simpler integration on the roof.

## Two premises in the brief do not hold

1. **No real ~6 mm C-mount lens fully covers a 1.1"/1.2" sensor with these specs.** Kowa LM6FC24M is a 1.1" lens (14.1 × 10.6 mm max, ~6.5 mm, −1.51 % distortion per resellers, third-party). On an IMX540 (14.58 × 12.62 mm) it vignettes the corners. The widest full-coverage 1.2" lens found is Edmund's 8 mm UAV Series #22-834: 85.8° × 74.0° on 1.2", 6.7 % maximum distortion, 19.3 mm image circle (vendor page, edmundoptics.co.uk, observed). The 1.2" HP+ line starts at 12–16 mm. Towin C0812028M25 (8 mm, 1.2") appeared but has no datasheet or price.
2. **A 6 mm lens on 2.74 µm pixels does not meet 20–35 mm at 110 m, even on paper.** Centre IFOV = 2.74 µm / 6 mm = 0.457 mrad, so 50 mm at 110 m. The "meets on paper" figure comes from dividing the HFOV by the pixel count, about 0.33 mrad. For a rectilinear lens the centre pixel is the coarsest, and from a low corner the far diagonal (106–110 m) sits near the optical axis. So the centre IFOV is the binding number.

## Geometry used

- Hangar 80 × 72 m, eaves 24 m, ridge 31 m.
- Low corner (38, 35.65, 2.5) → opposite floor corner: 105.9 m. → opposite corner at 31 m height: 109.7 m.
- Roof camera (20, 20, 26.7) → farthest floor corner: 86.3 m.
- GSD = IFOV × range (small angle). Footprint = 2R·tan(FOV/2). All `derived`.

## Candidate table

| | Axis Q1809-LE | LUCID TRT245S-MC + EO 8 mm | Teledyne BFS-PGE-244S8M + EO 8 mm | Basler a2A5328-4gmPRO + EO 8 mm | Axis Q1808-LE | Hanwha PNO-A9082R |
|---|---|---|---|---|---|---|
| Sensor | 4/3" RGB CMOS (spec p.2) | Sony IMX540 mono, global shutter (spec p.1) | IMX540 mono, 1.2" (vendor) | IMX540-AAMJ mono, 1.2" (vendor) | 4/3", 10 MP (spec) | 1/1.2", 8 MP (vendor) |
| Resolution | 7424 × 5568 (41 MP) / 7680 × 4320 (8K) (spec p.2) | 5320 × 4600 (spec p.1) | 5320 × 4600 (vendor) | 5328 × 4608 (vendor) | 3712 × 2784 / 3840 × 2160 (spec) | 3840 × 2160 (vendor) |
| Pixel pitch | 2.315 µm (spec p.2) | 2.74 µm (spec p.1) | 2.74 µm | 2.74 µm | 4.63 µm (spec) | not captured |
| HFOV × VFOV | 87° × 64° (41 MP), 90° × 49° (8K) at 12 mm (spec p.2) | 85.8° × 74.0° (vendor, EO lens page) | same lens: 85.8° × 74.0° | same | 90° × 49° (spec) | 109° × 59° (vendor) |
| IFOV | 0.193 mrad centre (2.315/12), 0.2045 mrad mean H (derived) | 0.3425 mrad centre, 0.281 mean H (derived) | 0.3425 centre | 0.3425 centre | ~0.41 mrad mean (derived) | ~0.50 mrad mean (derived) |
| GSD @ 40 m | 7.7–8.2 mm | 13.7 mm | 13.7 mm | 13.7 mm | ~16 mm | ~20 mm |
| GSD @ 86 m (roof worst) | 17.6 mm | **29.5 mm** | 29.5 mm | 29.5 mm | ~35 mm | ~43 mm |
| GSD @ 110 m (low worst) | **21–22.5 mm** | 37.7 mm (fails) | 37.7 mm | 37.7 mm | ~45 mm (fails) | ~54 mm (fails) |
| Interface | 1000BASE-T; H.264/H.265/MJPEG; VAPIX, ONVIF | 2.5GigE, GigE Vision/GenICam, M12 X-coded | 1 GigE, GigE Vision | 1 GigE, GigE Vision | as Q1809 | ONVIF |
| PoE | 802.3at Class 4 (−20…55 °C) or 802.3bt Class 6 (−40…55 °C) (spec p.5) | 802.3af, ~5 W (spec p.2) | PoE, 4.2 W | 802.3af, 4.6 W | PoE | 802.3at |
| PTP | listed in protocols (spec p.3); accuracy not stated | IEEE 1588 (spec p.2) | not on model spec page (family has it elsewhere) | not confirmed | listed (family) | not listed (NTP only) |
| IP / IK | IP66/IP67, NEMA 4X; IK10 body, IK08 glass (spec p.4) | IP67 with IP67 lens tube and cables (spec p.2); no IK | none bare; needs housing | none bare | IP66/67, IK10 body/IK08 glass | IP66/67, IK10 (vendor) |
| Operating temp | −20…55 °C at 30 W; −40…55 °C at 60 W (spec p.5) | −20…55 °C (spec p.2) | 0…50 °C (vendor) | −10…50 °C (vendor) | | −50…55 °C (vendor) |
| Mass | 3.4 kg with 24 mm lens (spec p.5) | 90 g body (spec p.2) + 175 g lens | 53 g body | <105 g body | | |
| Price | **$7,367.99**, CDW, MPN 02870-001, 2026-12-17 (third-party, observed) | **$1,550**, thinklucid.com store, both TRT245S SKUs, 2026-12-17 (list, observed) | **$2,225**, teledynevisionsolutions.com table, 2026-12-17 (list, observed) | not published for GigE PRO; USB PRO $2,599 (snippet) | not captured | not captured |
| Verdict | **Low corners.** Only candidate meeting 110 m GSD with IK10 | **Roof.** Meets 86 m GSD, cheapest, raw mono, fixed prime | Dominated by LUCID (price, temp, no IP67 tube path) | Dominated (no price, PTP unconfirmed, 4 fps) | Rejected: 10 MP | Rejected: 8 MP |

Datasheets and pages:
- Axis Q1809-LE datasheet T10205951/EN/M10.2/202609: https://www.axis.com/dam/public/00/db/b0/datasheet-axis-q1809-le-bullet-camera-en-US-555470.pdf
- Axis Q1808-LE datasheet: https://www.axis.com/dam/public/23/fd/36/datasheet-axis-q1808-le-bullet-camera-en-US-555486.pdf
- CDW Q1809-LE: https://www.cdw.com/product/axis-q18-series-q1809-le-network-surveillance-camera-bullet-taa-compl/8368224 . SHI ($7,010) and CDW ($6,052.99) list 03019-001, which aio.lv labels the 150 mm tele variant. Do not use those prices.
- LUCID Triton2 datasheet (PDF dated 2025-12-01): https://dce9ugryut4ao.cloudfront.net/Triton2-Datasheet.pdf . It says 4/3" for the TRT245S, but 5320 × 4600 × 2.74 µm = 19.3 mm diagonal = 1.2", which matches the LUCID web table.
- LUCID store: https://thinklucid.com/product/triton2-24-mp-imx540/ . IP67 tube: https://thinklucid.com/product/ip67-c-mount-lens-tube-inner-59mm-inner-length-81-5mm/ ($110, 59 mm ID × 81.5 mm inner length, 68 mm OD, 92 mm long)
- Edmund 8 mm UAV #22-834: https://www.edmundoptics.com/p/8mm-focal-length-uav-series-fixed-focal-length-lens/55985/ (US page refused automated fetch; UK page read: £716 ex VAT, 55 mm diameter, 66.5–73.7 mm length, 175 g, 6.7 % max distortion)
- Teledyne BFS-PGE-244S8M spec: https://softwareservices.flir.com/BFS-PGE-244S8/latest/Model/spec.html ; price table: https://teledynevisionsolutions.com/products/blackfly-s-gige
- Basler a2A5328-4gmPRO: https://docs.baslerweb.com/a2a5328-4gmpro
- Hanwha PNO-A9082R: https://www.hanwhavision.com/us/products/product-details/PNO-A9082R
- Uline H-11153F 6.5" × 42" bollard: https://www.uline.com/Product/Detail/H-11153F/Safety-Guards-Barriers/Heavy-Duty-Safety-Bollard-65-x-42-Fixed ($160 each, $150 at 4+; snippet, not opened)

Not researched to a datasheet: Avigilon H5 Pro 61 MP is a box camera that needs a separate lens and outdoor housing; its datasheet warns of partial occlusion at wide angles on the 40/61 MP variants. i-PRO: no 8K/32 MP model found; WV-X8571N (4 × 4K) is discontinued. Bosch: not researched.

## Position detail

### Low corners: Axis Q1809-LE

- **Why:** the only candidate found that meets 20–35 mm at the 106–110 m diagonal (21–22.5 mm), and that is IK10, PoE and PTP in one product, so it counts as one sensor. Remote zoom and focus let us trade FOV for GSD at install.
- **Mount:** on the wall or a short pole, using the supplied arm, at 2.5 m, yawed down the hangar diagonal and pitched up about 20–25° (assumption; the raycast sets it). VFOV 64° then covers roughly −7° to +57° elevation.
- **Protection:** IK10 body, IK08 glass (spec p.4). Two Uline 6.5" × 42" bollards per corner guard the pole base against tugs. A camera at 2.5 m is above a forklift body but within mast and load height, so site rules or a mesh guard ahead of the glass are open items. Lens window guarding is unpriced.
- **Power:** 802.3at Class 4 (30 W) is enough at −20…55 °C (spec p.5), so a standard PoE+ switch works and no 802.3bt switch is needed indoors.

### Roof: LUCID TRT245S-MC + Edmund 8 mm

- **Why:** the worst roof range is 86 m, where the centre GSD is 29.5 mm, inside the band. It is mono 12-bit raw over GenICam with hardware PTP, global shutter, and a fixed prime lens, so the intrinsics stay stable on an inaccessible mount. It costs about $2.7k against $7.4k.
- **Coverage on paper:** pointed at nadir from 26.7 m, 85.8° × 74.0° spans about ±24.5 m × ±20.1 m on the floor. That covers the 40 × 36 m floor quadrant (x −4.5…44.5, y −0.1…40.1 relative to the camera). Tilt toward the centre to overlap the neighbouring quadrants. The raycast confirms this.
- **Enclosure:** IP67 tube IPTC-D590L815. The lens (55 mm OD, ≤73.7 mm long) fits inside 59 mm × 81.5 mm on paper; check with CAD. The roof does not need IK10. Mount with a strut bracket from the purlins, priced at ~$200 (assumption).

## Integration risks (ranked)

1. **The corner HFOV is just under 90°.** Q1809-LE gives 87° in 41 MP mode, and the 8 mm lens gives 85.8°. A corner camera sitting 0.35–2 m inside the walls needs slightly more than 90° to see both wall lines, so about 1.5° wedges along each wall go unseen by that camera. Fallbacks: 8K mode (90° × 49°), yaw, or rely on the roof cameras. The raycast settles this; it is not claimed as met.
2. **Axis lens distortion is large and not published.** On a 17.19 mm wide sensor, a rectilinear 12 mm lens gives about 71°, yet the datasheet says 87°. So the lens has strong barrel distortion, or a wide end below 12 mm. Edge GSD is coarser than the 0.2045 mrad mean. Bound: if the lens were rectilinear at 87°, the effective focal would be 9.06 mm, giving a centre IFOV of 0.256 mrad (28 mm at 110 m), still inside the band. Full intrinsic calibration is required, with zoom and focus locked after it. Motorised optics can drift, so re-check after power cycles.
3. **Thin GSD margin at 110 m.** Bayer demosaicing (the sensor is RGB, not mono) and compression erode the effective resolution, so the effective GSD at 110 m may approach 35 mm. Use max-quality JPEG snapshots and record a `derate` at selection.
4. **The Axis outputs compressed RGB Bayer only.** There are no raw frames and no GenICam. Silhouettes have to come from JPEG/MJPEG snapshots via VAPIX or from H.265. The shutter type is not stated (probably rolling), which does not matter for a static scene. PTP is in the protocol list, but its timestamp accuracy is unpublished.
5. **Mixed SKUs mean two SDKs** (VAPIX + GenICam/Arena) and two calibration pipelines. The all-Axis option removes this for about +$17.9k.
6. **LUCID:** the M12 X-coded 2.5GigE and M8 GPIO IP67 cables are required for IP67 and are unpriced. Lens-in-tube fit and window vignetting at the 113° diagonal are unverified. 6.7 % distortion needs calibration (normal for machine vision).
7. **Edmund US price is a snippet.** The US page refused the fetch. The UK page shows £716 ex VAT, so confirm the $1,030 before BOM use.

## Next falsifiable experiment

Raycast the 8-camera layout (Axis 87° × 64° at both 0.2045 and 0.256 mrad low, LUCID 85.8° × 74.0° at 0.3425 mrad roof) against the empty-hangar search volume. Report blind cells along the walls near each low corner and the worst-cell GSD. If the wall wedges stay blind after counting roof views, try 8K mode on the low cameras.
