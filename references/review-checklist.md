# Review checklist

- Confirm every source has a detected App viewport and its own `pxPerPt` with a method; no image was scaled proportionally to a fixed width, and every `needsConfirmation` scale was confirmed by the user.
- Confirm spacing comes from `measure_gaps.py` (inset padding of controls, stack gaps between blocks), never from vertical ink distances next to text, radii from `measure_shape.py` corner-area measurement on clean corners, and typography from `measure_text.py` font metrics on tight text runs rather than OCR-box substitution.
- Confirm raw conversions retain 0.01pt precision and every spacing and radius token has `measured` and `normalized` layers from `normalize_values.py`, with no normalized value outside its uncertainty interval and no unhandled merge candidates.
- Confirm same-role samples aggregate only within the 1pt gate or remain a structured conflict.
- Confirm temporary reconstruction assets are absent from the final package.

## Source classification

- List every image, dimensions, hash, and duplicate relationship.
- Record automatically detected App, platform, theme, scale, and capture source with confidence.
- Record normalized regions for App UI, system UI, device frames, Mobbin/other watermarks, content media, and unknown areas.
- Confirm that excluded regions are not referenced by emitted tokens.
- Ask only when an uncertain region would materially change the result.

## Evidence review

- Require at least one included `evidenceRef` for every emitted token.
- For every typography sample, inspect the evidence highlight: it must cover one text run, not its parent input, card, sheet, button, or page. Require `subject: text`, `text.role`, and `text.scope: single-style-run` on that observation.
- Confirm typography tokens are type-scale levels built by `normalize_values.py` from `text.metrics`: one per (size, weight), each listing its `roles`. Every text observation has `text.content`; a level is never split by role, and a text run that mixes styles is split before measuring.
- Require a visible screenshot instance for every emitted component.
- For every component specimen, compare its container, radius, title type, internal spacing, and primary action against its cited Page case. If those facts were not recorded, require an evidence-only plate rather than a generic reconstruction.
- For every grouped control, require an explicit `activeTreatment`. Verify that its selected state matches the Page case; an underline is valid only when it is visibly observed.
- Remove conventional components that were not visible; do not complete an imagined library.
- Keep exact fonts, hidden states, behaviors, responsive rules, and inaccessible properties unknown unless supplied by the user.
- Treat content imagery as component evidence only, never as a source of brand colors.

## Cross-screen review

- Review every `inconsistencies` entry: the canonical value is on more screenshots, and the deviation is a one-screen slip. Ask the user only when the deviation could be intentional (for example a page-specific style).
- Confirm color tokens list per-instance samples and that no color more than 5 ΔE00 from its canonical value was merged into it.

- Count duplicates once.
- Separate theme/platform/version variants and page exceptions from shared tokens.
- Preserve unexplained same-role differences as structured conflicts with exact candidates and sources.
- Never average conflicts, choose by majority, or silently overwrite one candidate.

## Preview review

- Regenerate `DESIGN.md` and Preview from the same `design-tokens.json`; reject stale or hand-maintained projections.
- Confirm every normative token and component path appears in both outputs, with Preview adding only provenance and reviewer UI.

- Confirm every source screenshot loads in an image-only horizontal strip, filenames are hidden, image radius is 12px, per-image container chrome is absent, exact duplicates use a compact badge, and the scrollbar is custom viewer chrome.
- Confirm Preview-owned metadata labels switch between Chinese and English while token IDs remain stable.
- Keep the raw observation ledger out of Preview; preserve it in JSON and evidence Markdown.
- Open representative evidence triggers and confirm the correct source image and normalized region are shown.
- Confirm evidence popovers are image-only: filenames, coordinates, dimensions, and captions are absent beneath every screenshot while highlight overlays remain visible.
- Confirm typography uses one table and spacing uses one comparison surface.
- Confirm radius and elevation use isolated reference surfaces; components pair a conservative style specimen with a real source instance without inventing hidden UI.
- Require explicit visible item count, item anatomy, active index, and active treatment before drawing complete Tab, navigation, or chip groups.
- Require explicit elevation evidence before drawing component shadow.
- Merge same-value spacing rows unless the screenshots establish different semantic roles; verify long token names stay on one line when space allows.
- If repeated shadow effects are visually indistinguishable, merge them and label exact CSS metrics as unavailable when screenshots cannot support measurement.
- Verify evidence popovers show complete natural-ratio images and source-instance groups are compact horizontal strips without redundant per-image frames.
- Verify fixed shape/elevation plates remain the same size at narrow widths and only the number of columns changes.
- Verify Shapes and Elevation use full-width stacked groups when their token counts are imbalanced; the separator must be horizontal, padded, and visually detached from token content.
- Verify each component family renders one heading and grouped controls match their recorded count, labels, active item, and visible anatomy.
- Verify every Page-case evidence outline is exactly `2px` and has no white inset/inner border.
- Verify every component variant has one name, a fixed-size Component style plate, Style description, and Page cases; Page cases hide filenames/coordinates and replace the duplicate component-level View sources trigger.
- Test one single-case component and one multi-case component. Their card structure must match, image items must stay fixed-width, and the specimen must not overflow at desktop or narrow widths.
- Check that search, card, sheet, and button radii do not leak into one another.
- Compare at least one source-grounded component instance and its normalized highlight against the original screenshot in the browser.

## User interruption rule

Generate a draft without asking about harmless unknown metadata. Ask one compact question only for:

- mixed-App or mixed-theme ambiguity that changes aggregation;
- uncertain exclusion boundaries that contaminate tokens;
- high-impact same-role conflicts;
- explicit user confirmation or correction before finalization.

## Final gate

Keep `status: draft` by default. Use `confirmed` only when `confirmation.userConfirmed` is true, high-impact conflicts are resolved, and `confirmation.overridesApplied` is true. Preserve `design-overrides.md` on every rerun.
