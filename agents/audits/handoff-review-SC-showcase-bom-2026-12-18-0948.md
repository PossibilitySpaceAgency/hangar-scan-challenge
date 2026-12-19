Verdict: PASS — SC showcase modals + BOM modal + hover cards, re-review of fix commit 0c95dfe..aae2fda

Reviewer: handoff-review (Claude subagent, read-only). This is a re-run after [handoff-review-SC-showcase-bom-2026-12-18-0945.md](handoff-review-SC-showcase-bom-2026-12-18-0945.md) failed (B1, B2). Scope as given by the caller: aae2fda's diff in `ui/src/shell/showcase/**`, `ui/src/chrome/bom/style.css`, `ui/src/panels/shared/product/header.js`, the screenshot move and the `agents/COLLAB.md` handoff entry.

**Gate.** I did not rerun `tools/check.sh`. The caller reports exit 0 at 0c95dfe (296 passed, 1 skipped), and aae2fda changes no Python file (Observed with `git show --stat`). I did run `npx eslint` on the changed UI paths: clean. I also ran the `design.cjs` checkStyles token regex on showcase.css, chrome/bom/style.css and hovercard.css: all pass (Observed). The tokens used (`--scrim`, `--shadow`, `--serif`, `--font`) are defined in `ui/src/theme.css:6,31,32,52,75` (Observed).

**Scope.** aae2fda touches only the claimed UI paths, the ledger and the PNGs. The six screens moved from `agents/research/ui-fresh/screens/showcase/` to `agents/research/showcase/screens/`, and the old folder is gone. `agents/` is outside the RS12 README roots in `tools/repo_lint.py:31-33`, so the new folder needs no README. There is no `pyproject.toml` or `DEBT` change.

## Prior blocks

| # | Status | Evidence |
|---|---|---|
| B1 | **Resolved** (Observed) | `agents/COLLAB.md:718`. The entry gives who, the last passing command (check.sh at 0c95dfe, ui lint, checkStyles on its three CSS files), the measured result (Playwright render with no console errors), the current failure (none in these paths, and the full design check stops on `replay.css`, which belongs to another thread), the next experiment (5174 preview with a scan_targets case, WebM playback) and explicit releases: showcase, bom and the hooks go to Claude UI, hovercard goes to declutter, and trade-study hooks are agreed. The thread keeps `agents/research/showcase/`. |
| B2 | **Resolved** (Observed) | The screens are now under `agents/research/showcase/screens/`, which the handoff entry claims as this thread's. Nothing is left in `ui-fresh/screens/`. |

Prior notes N1, N5, N7 and N11 are fixed as proposed (`stage.js:46`, `index.js:90`, `content.js:23`, `header.js:48`, `stage.js:25-27`). The N2 header comment is softened (`content.js:3`). N10 is mostly fixed (see N-b below).

## New findings in aae2fda

| # | Finding | Location | Grade | Class | Fix |
|---|---|---|---|---|---|
| N-a | **Platform test duplicated.** `product()` now has its own `/spot\|spirit/` test, which repeats the `PLATFORMS` regexes in the models index. If someone adds a platform model there and not here, it renders as a scaled sensor. | `ui/src/shell/showcase/stage.js:76`; `ui/src/viewport/models/index.js:7` | Observed | note | Export an `isPlatform(id)` (or `pick(PLATFORMS,…)`) from models/index.js and use it here. |
| N-b | **Dispose still leaks one material.** The traverse skips every `MeshStandardMaterial` because kit.js caches them. The floor disc's material is a fresh `MeshStandardMaterial` that is not in the cache, so one leaks per open. Geometries are not cached in kit.js (`box`/`cyl` build new ones), so disposing them is safe. | `ui/src/shell/showcase/stage.js:97`, `:136` | Observed | note | Dispose the disc material explicitly, or tag effect materials with `userData.own` and dispose by that tag. |
| N-c | **Modal look changed.** Switching to tokens changes the look. `--shadow` (`0 4px 14px #0004`) is much lighter than the old `0 24px 80px`, and `--scrim` (`#000a`, about 0.67) is darker than the old 0.5/0.55. The token use is correct. This is only a visual change the screens may not show. | `ui/src/chrome/bom/style.css:5-6`; `ui/src/shell/showcase/showcase.css:4,5` | Inferred | note | Take one look at the BOM and showcase modals in both themes. Add a `--shadow-modal` token only if they look flat. |
| N-d | **Shared-panel rule lives in the showcase CSS.** `.identity-x` (the Expand button's float) is in showcase.css but is used by the shared product header. It works because index.js imports the CSS on mount. | `ui/src/shell/showcase/showcase.css:52`; `ui/src/panels/shared/product/header.js:48` | Observed | note | None needed. Optionally scope it as `.crumb .sc-open`, as first proposed, so the name says where it applies. |

Still open from the prior report (outside this fix or not attempted): N3 (ui/README says "drawer", owned by Claude UI), N4 (hovercard.js comment, now owned by declutter), N6 (two BOM status notions), N8 (hover cards are pointer-only) and N9 (no focus management in the BOM modal). All are notes, and their owners are named in the handoff entry.

No law or truth issues in the diff. 0 blocks.
