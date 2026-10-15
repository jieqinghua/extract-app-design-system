# Preview contract

Schema `0.5` Preview values come only from `design-tokens.json`. Units, scales, methods, uncertainty, and fit residuals are implementation evidence and remain in JSON/DESIGN.md rather than appearing under user-facing Preview token names. Temporary reconstructions and Pixelmatch diffs are QA inputs, not Preview content and not a second rule source.

Use this contract when generating or reviewing `design-preview.html`. Read [package-contract.md](package-contract.md) first. The Preview is a visual projection of `DESIGN.md` plus provenance, not a separate specification, raw extraction log, or reconstruction of the App.

## Source and metadata

- Default to `zh-CN`; provide an accessible `中文 / EN` switch for every viewer-owned heading, label, state, and metadata key.
- Keep token IDs, filenames, and raw token values stable rather than translating them.
- Copy every source screenshot byte-for-byte into `design-preview-assets/`.
- Show source screenshots in one image-only horizontal strip. Hide filenames, remove per-image container chrome, use a 12px image radius, and mark exact duplicates with a compact overlay badge rather than a filename caption.
- Replace the browser-default horizontal scrollbar with quiet, rounded viewer chrome. Keep the strip keyboard/trackpad scrollable and preserve horizontal overflow.
- Do not show the full region-observation ledger in Preview. Keep included and excluded observations in `design-tokens.json` and `extraction-evidence.md`.
- Name this opening section “原图信息 / Source information”. Do not add a standalone overview-and-scope panel; scope remains in `DESIGN.md` and the package evidence files.

## Evidence interaction

- Give every displayed token a keyboard-focusable evidence trigger. A component does not need a duplicate trigger when its complete evidence set is already visible in Page cases.
- On hover or focus, show the referenced source screenshots and draw the normalized observation bounds over each image with a `2px` viewer-blue outline. Do not add an inset, white inner outline, or secondary border.
- Include only observations with `included: true`. Never substitute another screenshot when the referenced asset is unavailable; show an unavailable state.
- Treat the source image and highlighted region as the complete visual explanation in Preview. Do not render filenames, coordinates, dimensions, or captions below evidence-popover images; detailed provenance remains in `design-tokens.json` and `extraction-evidence.md`.
- Position evidence popovers in viewport coordinates. On hover or focus, keep the full panel within the visible viewport by clamping horizontal position and flipping above the trigger when there is insufficient space below.
- Evidence popovers must not be clipped by a table, horizontal scroller, or section container. Reposition them after viewport or scroll changes.
- Scale each evidence image to its natural aspect ratio so the full source image and its normalized highlight remain visible; do not crop the image to fit a fixed-height preview.

## Token presentation

- Cover every normative path emitted in `DESIGN.md`; use an evidence-only representation when a truthful visual cannot be generated.
- Never introduce a product rule, component, state, principle, or pattern that is absent from `DESIGN.md`.

- Render colors as swatches with role, value, evidence state, and visual sources.
- Render typography in one compact comparison table with sample, family when known, size (with measured weight, line height, and the roles that use the level beneath it), evidence state, and visual sources. Do not show unavailable weight or line-height columns.
- Render spacing as one ordered comparison surface, not unrelated cards.
- Merge equal numeric spacing values into one row unless separate semantic roles are visibly established; make token names non-wrapping when the row has enough horizontal space.
- Render radius as an isolated single-component specimen. Do not render a phone, page scaffold, tabs, navigation, cards, or other unrelated controls for a radius token.
- Render elevation as compact, isolated reference surfaces. A full mobile-page scaffold is unnecessary when the only observed property is depth or shadow.
- Make visible shadows visibly distinguishable from flat surfaces. Never add a shadow when no component or elevation property cites one.
- Keep shape and elevation plates and their specimens at fixed dimensions; only the responsive column count may change.
- Stack Shapes above Elevation by default. Let each group use the full section width and reflow its fixed-size plates independently. Use side-by-side groups only when their content density is materially balanced; never let a vertical divider touch or visually crowd token content.
- Show the observed/equivalence statement for shadows. If exact CSS metrics are unavailable, say so explicitly; if close effects are merged, show the merged evidence rather than duplicating indistinguishable tokens.

## Surface hierarchy

- Use one quiet, borderless primary surface for each semantic section. Organize its tokens with whitespace, tables, or hairline dividers instead of nesting one outlined card per token.
- Treat Colors, Typography, Spacing, Shapes, and Elevation as section-level galleries or comparison surfaces; do not surround every swatch, radius, or elevation example with identical card chrome.
- Keep a visible boundary only where it communicates a distinct interactive layer: source media, evidence popovers, a source-grounded instance, or an isolated comparison state.
- Do not stack a bordered card inside another bordered card merely to achieve spacing. Viewer-owned outlines must be weaker than product evidence and must never read as product tokens.

## Source-grounded component instances

Do not reconstruct a generic page to explain placement. Every component variant uses the same four-part structure:

1. **组件名称 / Component name** identifies the component or family variant once.
2. **组件样式 / Component style** shows only the directly observed anatomy and recorded properties on a fixed-size specimen plate.
3. **样式说明 / Style description** lists the recorded properties without mixing them into page-case captions.
4. **页面案例 / Page cases** shows one or more real screenshots with normalized evidence highlights.

Use Page cases as the primary explanation of page placement. Hide filenames and normalized coordinate text in this view; the highlight itself is sufficient. If the screenshot does not support a faithful isolated specimen, keep the fixed specimen plate and state that only page-case evidence is available. Do not use a hardcoded phone, search header, content grid, or bottom navigation as a substitute for source evidence.

For visible grouped controls such as `tab`, `navigation`, and chip groups, the isolated specimen may show the complete observed group only when `visibleItemCount`, `itemStructure`, `activeIndex`, and `activeTreatment` are explicit. `activeTreatment` must be one of `border`, `fill`, `underline`, or `none`; never substitute an underline for a visible border. The source instance must still show the real group in its original screenshot.

For button families, render one `button` component section with separate evidence-backed variants such as `icon-menu`, `icon-header-action`, `primary-dark`, or `primary-green`. Variants must retain their own labels, properties, instances, and evidence; do not flatten visibly different states into one canonical style.

Render single and multiple Page cases with the same fixed-width image items in a compact horizontal strip. The source image itself is the evidence boundary; do not wrap every instance in a second viewer-owned card or add filename captions. Show all cited cases up to the Preview evidence limit.

Keep every component specimen plate at one fixed size large enough for the isolated anatomy. At narrower widths, reflow the style description and Page cases to another row; do not shrink or overflow the specimen.

For `tab` and `navigation`, require these evidence-backed properties:

- `visibleItemCount`: integer from 2 to 6;
- `itemStructure`: `icon-label`, `label-only`, or `icon-only`;
- `activeIndex`: zero-based index of the visibly active item.

For a visible dialog or sheet, draw the directly observed presentation, backdrop, header, title typography, content structure, and primary action only when those properties are recorded; do not substitute a conventional centered dialog, a whole mobile page, or placeholder content.

If group anatomy is missing, show an evidence-only card instead of inventing item count or structure. Never infer hidden states, labels, destinations, interactions, or additional components.

## Token isolation

Apply a token only to its target property. Keep search, card, sheet, and button radii separate. Keep viewer chrome colors separate from product colors. A component token must never mutate unrelated source instances or specimens.

## Preview acceptance

Verify in a browser, not only from generated HTML:

- all source images load and the strip overflows horizontally when needed;
- Chinese is the default and English switching works;
- raw observation sections are absent;
- evidence panels open by hover and keyboard focus and highlight the correct region with a `2px` outline and no white inner border;
- typography is a table;
- grouped components use recorded counts, anatomy, active treatment, and selected-state border/fill/underline behavior;
- visible shadow and flat examples are visually distinct;
- no component property leaks into another source instance or isolated specimen;
- no `.phone-wireframe` or generic page scaffold is used as component evidence;
- each displayed component shows the source image region whose bounds drive its evidence highlight.
- a component family or single component has one visible title, not a duplicated outer and inner heading;
- repeated source instances are horizontally compact and complete images are visible in evidence popovers;
- evidence popovers contain only complete source images and highlight overlays, with no filename or coordinate captions beneath them;
- fixed shape/elevation plates keep their dimensions at desktop and narrow widths while the number of columns adapts.
- Shapes and Elevation form full-width stacked groups by default, with whitespace and a horizontal hairline separating them instead of an imbalanced vertical split;
- the source gallery hides filenames, uses 12px image radii, has no per-image container chrome, and uses a custom rounded horizontal scrollbar;
- every component variant exposes exactly one name plus Component style, Style description, and Page cases;
- component cards do not repeat a View sources trigger when Page cases already display those sources;
- component specimen plates keep their fixed dimensions and no grouped control overflows them.
