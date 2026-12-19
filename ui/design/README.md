# GMR viewer design standard

Apply this standard to every stage, the system map, Rules, the simulation footer and the [BOM drawer](../src/chrome/bom/README.md). The [architecture](../../agents/research/ui-architecture/README.md) defines the four top-level stages and the tab row in the left panel. The [reviewed mock](../../agents/research/ui-selection-panels/mockup.html) supplies the visual reference. The [selection requirements](../../agents/research/ui-selection-panels/selection-panels-fr.md) and [Decisions](../../docs/design.md#decisions) supply the interaction and evidence rules.

## Shared visual values

Edit [theme.css](../src/theme.css) for both palettes, fonts, type scale, geometry, shadows and provenance colours. [style.css](../src/style.css) owns the shell and common controls, with [native bindings](../src/controls/README.md). [Inspector styles](../src/inspector/style.css) own evidence rows and groups. Modules may arrange their content locally. Use shared variables for colour and typography. Keep viewport data colours tied to their legend.

- Inter is the interface face. Use 13 px body, 15 px semibold titles, 12 px compact controls and 11 px metadata. Source Serif 4 distinguishes authored explanations. Set IDs, dates and versions in monospace.
- Use a 54 px top strip with a thin orange indicator on the active stage and a blue second line of evidence. Keep BOM accessible across stages. Allow scrolling when space runs out.
- Float content-height panels one gap from the top and outside canvas edges. The default widths are 290 and 380 px. Scroll inside the panel at its height limit. The viewport tools sit between them and simulation fills the bottom 48 px.
- Use quiet separators and one raised surface per panel. Reserve containers for plots, meters and range bars. An active choice has a visible accent. Use filled state pills and outline tags. Reserve orange fill for the primary action.
- Use native buttons, selects, range controls, details and tables for new panel content. Support keyboard activation, visible focus, and pointer and keyboard help. Describe the source of missing data.

## Evidence

Use [the shared inspector](../src/inspector/README.md). Lead with a breadcrumb and human name. Give each fact one home. Use collapsible Specifications, Performance, Cost and sourcing, Integration and Provenance groups in that order when present. Price confidence and totals come from the generated files.

Use [fields.js](../src/fields.js) and valueRow for facts. Place an 18 px source icon first, then a muted label, a right-aligned semibold value and a separate unit. Preserve tabular numbers on one line. Move long prose below its label. Use tables for comparisons and label units once. Give every calculation a formula and every grade a name in accessible help. Source links open the recorded page. Keep fixtures and unknown records distinct from commercial products.

## Checks for changes

Run npm run check --prefix ui and repeat with -- --real after generating BOM files. The [design check](../scripts/design.cjs) scans styles in every module and checks the mounted stage panels. The [UI checks](../scripts/check.cjs) exercise the workflow shell. Review the resulting runs/ui-shots images for density, legibility, missing information and alignment against the mock. If the standard changes, update the shared tokens and checks in the same change.
