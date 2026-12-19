# Product inspector

[UI](../../../../README.md) · [Panel](panel.json)

The inspected model and the Placement choice are independent. Shortlist and selection changes persist.
## 5. Product card (FR-PC)

Opened from the Sensors shortlist, a camera's product pill, a BOM line, or an "In assemblies" row. With no picked product and none chosen for Placement, the card shows a one-line prompt instead of a default product (sidebar audit 12/18). The sidebar shows only items 0–1 (header, links, price line, actions); Expand opens the whole card below in the product modal (ui/src/shell/showcase). Source: `GET /api/catalog/<product>` (catalog.json entry).

0. **Top section (FR-PC0)**, the project lead's mockup comment: links and a thumbnail that enlarges on hover. In order:
   - **Thumbnail** 56 px left of the title; hover or keyboard focus shows a ~200 px preview beside the panel. Source: catalogue field `image = { url, license, src }` (on main at dc73b0c, passed through to catalog.json; no product has one yet, so the line-drawing fallback is the normal case for now). The server caches it under `runs/` so the UI loads it locally. Vendor photos are fine for local use; the public submission needs licensed images or our own renders from the 3D model. No image: a neutral line drawing by kind, never a stock photo.
   - **Quick links** row: Datasheet ↗ · Product page ↗ · 3D model ↗ · Price source ↗. A missing one shows dim and not clickable, tooltip says what is missing (Rule 16 for the model). Version and retrieved date in the tooltip. These replace the old Sources sub-section.
   - **Answer line:** unit price (the one large number) + confidence tier · "in N assemblies" · "n flags" in warn (no 3D model, dated/unverified/placeholder price, fields not published) with the list in the tooltip.
   - **Actions** (sensors, not rejected): "+ Shortlist" and "Select for Placement", the Sensors stage output (ux-review B1).
   - **Why** in serif.
1. **Header.** `make short-model`; qualifier line; pills: status (`candidate` / `selected` good / `rejected` bad), `kind · subtype`, roles, `counts toward 20` / `does not count` / `20-count unclear` (warn, Rule 4); id in mono. Rejected: the *why* renders as a red banner.
2. **Why.** The catalogue `why`, one paragraph.
3. **No key-fact tiles** (CR3b). Where a product is summarised inside another card (camera, BOM line), use one plain line of 3–4 facts by kind (camera: resolution · FOV · IFOV · price; TLS: range max · rate · accuracy · price; platform: payload · runtime · speed · price), no boxes.
4. **Grouped specs** in this order, each a collapsible section: kind-specific groups (camera: Imaging, Range; TLS: Range and rate, Beam; other sensors: Measurement, Beam; platform: Motion and payload) then Endurance (Rule 3), Physical, Integration, then Other fields (collapsed).
5. **Rule-required rows always show** even when missing (optional missing fields go to Provenance, item 10): Rule 2 (camera resolution, FOV, min range; range sensors range max, FOV, noise/accuracy), Rule 3 (battery and charge time for battery platforms).
6. **Tables** per FR-P3: Accuracy and noise (open), Scan settings (collapsed), Footprint at distance (open), Joints (collapsed).
7. **Price** per FR-C2.
8. **In assemblies:** assembly title, group · line item, qty, extended. Row opens the BOM drawer with that line selected.
9. **Sources** moved to the header quick links (item 0). Provenance keeps gaps and notes.
10. **Not published by vendor** (`gaps`, display names), collapsed. **Not recorded yet**: optional fields nobody has researched, one list instead of a row each (sidebar audit 12/18), collapsed. **Research notes** (`notes`, pre-wrapped, scrolls), collapsed.
