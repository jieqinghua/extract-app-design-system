---
name: extract-app-design-system
description: Extract a conservative, evidence-backed draft design system from one or more app screenshots. Use when the user asks to analyze app UI screenshots, generate or update DESIGN.md and design tokens, compare repeated patterns across screens, detect variants or conflicts, or create a local visual design-system preview. Require only images as product input, automatically classify capture metadata and non-app regions, never invent components or hidden states, and require explicit consent before sending images to a cloud vision model.
---

# Extract App Design System

Turn screenshots into a traceable draft design-system package for humans and coding agents. Treat screenshots as incomplete evidence. Prefer omission over invention.

## Input

Require only one or more images, supplied as attachments or a local directory. Accept `context.md` when present, but never require the user to provide an App name, platform, device scale, theme, or capture source up front.

Infer optional metadata from the images. Keep nonessential uncertainty as `unknown`. Ask one compact confirmation question only when uncertainty would change screenshot grouping, exclusion boundaries, component identity, or a high-impact token. Before cloud analysis, state how many images will be sent and obtain explicit consent.

Default to a `draft` package. Use `confirmed` only after explicit user confirmation.

## Workflow

### 1. Inventory and classify

1. Run `scripts/inspect_sources.py <source-dir> --output <output-dir>/source-manifest.json` to record files, dimensions, hashes, and exact duplicates.
2. Detect the likely App, platform, theme, device scale, and capture source. Record each result with evidence and confidence; use `unknown` instead of guessing.
3. For every screenshot, classify normalized regions as `app-ui`, `system-ui`, `device-frame`, `watermark`, `mobbin-footer`, `content-media`, or `unknown`.
4. Exclude confidently identified system chrome, device frames, Mobbin attribution, unrelated watermarks, and content-media pixels from App token extraction. Keep content-media available as evidence that an image component exists, but never promote its colors to brand tokens.
5. Record every included and excluded region in `design-tokens.json`. If an uncertain boundary could materially affect a token, keep the package draft and ask the user once.

Do not count byte-identical duplicates as independent evidence. Do not silently merge different Apps, platforms, versions, or themes.

### 2. Observe visible evidence

Create observations before semantic tokens. Give every observation a stable ID, source filename, normalized bounds, region kind, inclusion decision, and reason.

Record only visible properties:

- UI colors and their visible uses;
- text hierarchy and visible characteristics;
- repeated spacing, radius, border, and elevation relationships;
- component instances and visible states;
- theme, platform, page, and capture differences.

Allow limited semantic inference from visible instances, such as identifying a prominent visible control as a primary action, but mark it `inferred`. Never infer exact fonts, hidden states, interaction behavior, responsive rules, accessibility behavior, or components absent from the supplied screenshots.

### 2.1 Normalize and measure at 390px

Schema `0.4` uses `px@390` for every geometric value. Detect the horizontal App viewport first; do not use device frames or external margins as the scaling width. Record `source.normalization` and compute `canonicalPx = sourcePx × 390 / appViewportWidth`.

Keep converted instance values to `0.01px`. A normative value may use `0.25px` precision when reconstruction fitting supports it; never snap to an assumed 4px or 8px grid. Run `scripts/measure_390.py` before emitting dimensional tokens.

Each observation must contain `rawBoundsPx`, `canonicalBoundsPx`, measurement method, unit, and uncertainty. Derive spacing by subtracting measured edges. Measure flat-color bounds from interior pixels and fit corner radii from several horizontal and vertical contour scans, excluding antialiasing, shadows, system UI, watermarks, and content-media.

Use `scripts/vision_ocr.swift` for local OCR when Apple Vision is available. OCR supplies text, line structure, and text boxes—not CSS font size. Before measuring typography, create one included `subject: text` observation for each visible single-style text run. Its bounds must tightly cover that run only, and its `text` metadata must include a semantic `role` (for example `screen-title`, `input-value`, `input-counter`, or `footnote`) and `scope: single-style-run`. Never cite a page, card, sheet, input, or any other multi-text component as typography evidence.

Default to the fast local path: pass each tight text observation to `scripts/measure_text_scale.py`, cluster only samples with the same `text.role`, and mark any resulting `fontSize` as `inferred`. Treat ink height as clustering evidence, not a proven CSS font size. Keep font family `unknown` unless a stable local candidate wins across instances. Do not emit font weight or line height unless the user explicitly requests them. If a text run contains multiple roles or styles, split it before measuring; if same-role samples differ by more than `1px@390` or their uncertainty intervals do not overlap, split the token or record a conflict instead of averaging.

Do not reconstruct a page or run Pixelmatch by default. The normal extraction path is measurement-only and should complete without browser rendering. Use `scripts/fit_typography.mjs` or a temporary 390px reconstruction with `scripts/compare_reconstruction.mjs` only when a user asks for pixel-level calibration of a specific component or when a measured value has a material conflict. Store those temporary artifacts outside the final package; persist only the selected measurement and error summary.

### 3. Build evidence-linked tokens

Read [output-schema.md](references/output-schema.md) and [package-contract.md](references/package-contract.md) before writing outputs.

- Give every emitted token at least one `evidenceRef` that resolves to an included observation.
- Give every component a supported `kind`, at least one visible `instance`, and evidence for that instance. When several visible controls share one semantic family (for example menu, icon-only, primary, and secondary buttons), emit one component family with explicit `variants` instead of unrelated component keys.
- Model a component specimen as a visible, stateful structure, not as its component-kind default. Before drawing it, record the container/presentation, visible child anatomy, selected-state treatment, and the properties that differ from a plain control. For grouped controls, record `visibleItemCount`, `itemStructure`, `visibleLabels`, `activeIndex`, and `activeTreatment` (`border`, `fill`, `underline`, or `none`); record border color/width only when visible. For sheets, record `presentation`, backdrop visibility, visible header anatomy, title typography, and primary-action treatment only when each is visible.
- Render an isolated component specimen only when those properties can reproduce its visible structure without a generic substitute. If the evidence does not establish the structure, show the fixed evidence-only plate and the real Page case; do not fill gaps with a conventional dialog, tab underline, pill button, spacing, type scale, or shadow.
- Omit a component entirely when no screenshot visibly contains it. Never complete a conventional component inventory for neatness.
- Keep page-specific styles scoped to the page and theme/platform differences in `variants`.
- Preserve unexplained disagreements as structured `conflicts`. Do not average values, use majority voting, or select a canonical value without evidence or user confirmation.
- Aggregate typography samples only when every cited observation is `subject: text`, every text run has the same `text.role`, uncertainty intervals overlap, and their spread is at most `1px@390`; use the robust median and retain every sample. Otherwise split the tokens or emit a structured conflict.
- When the same numeric spacing value appears under multiple names, merge it into one canonical spacing token and combine its evidence references unless the screenshots prove a distinct semantic role or a user explicitly asks to preserve the distinction.
- For shadows, record an exact CSS value only when the source evidence supports measuring it. If repeated visible shadow effects are materially indistinguishable, merge them; otherwise describe the visible effect and mark exact metrics as unknown rather than inventing a number.

### 4. Review only what needs attention

Read [review-checklist.md](references/review-checklist.md) before presenting results.

Generate the draft without asking about harmless unknown metadata. Ask the user only about high-impact ambiguity, unresolved same-role conflicts, uncertain exclusions that contaminate tokens, or a correction required before finalization. Record corrections in `design-overrides.md` and never overwrite existing user content.

### 5. Write and validate the package

Read [preview-contract.md](references/preview-contract.md) before rendering or reviewing the visual Preview.

Create:

```text
design-system/
├── DESIGN.md
├── design-tokens.json
├── design-tokens.css
├── design-preview.html
├── design-preview-assets/
├── extraction-evidence.md
├── design-overrides.md
└── source-manifest.json
```

Treat `design-tokens.json` as the canonical structured model. Generate a complete, agent-facing `DESIGN.md` containing every emitted normative token, component property, variant, and all required design-system sections. Use explicit `unknown` or `not observed` sections instead of inventing missing rules. Keep raw coordinates and the observation ledger in `design-tokens.json` and `extraction-evidence.md`.

Generate `DESIGN.md` before Preview:

```bash
python3 <skill-dir>/scripts/render_design_md.py \
  <output-dir>/design-tokens.json \
  --output <output-dir>/DESIGN.md
```

Generate the Chinese-first bilingual preview:

```bash
python3 <skill-dir>/scripts/render_preview.py \
  <output-dir>/design-tokens.json \
  --source-dir <source-dir> \
  --output <output-dir>/design-preview.html
```

The Preview follows the source gallery, bilingual UI, evidence popover, comparison table, isolated component specimen, source-instance crop, and token-isolation rules in the Preview contract. It must visualize the same normative paths as `DESIGN.md` and may add only provenance and reviewer UI. These visualizations may only explain observed instances; they must not introduce unobserved components, counts, anatomy, states, interactions, principles, or patterns.

Validate after every export:

```bash
python3 <skill-dir>/scripts/validate_package.py <output-dir>
```

Open the generated Preview in a browser and run the acceptance checks in `preview-contract.md`. Static validation is necessary but does not replace visual review.

Use `--final` only after the user confirms the review, all high-impact conflicts are resolved, and overrides are applied.

## Non-negotiable boundaries

- Never upload images without explicit consent in the current interaction.
- Never emit a token without included source evidence.
- Never emit a component without a visible screenshot instance.
- Never use excluded pixels as token evidence.
- Never turn a model inference into a measured fact.
- Never label a render-fitted font result `measured`; typography remains `inferred` or `unknown`.
- Never use a component, page, card, input, sheet, or container observation as typography evidence. Typography evidence must be a tight `subject: text` / `text.scope: single-style-run` observation for exactly one visible text style.
- Never place temporary reconstruction HTML, screenshots, or diffs in the final package.
- Never render an unsupported component as a generic button; show an evidence card instead.
- Never substitute a conventional selected state for the observed one. In particular, do not render an underline unless `activeTreatment: underline` is recorded; selected borders require explicit `activeTreatment: border` and their recorded border properties.
- Never render a generic mobile-page scaffold as component evidence. Use the real source screenshot and normalized bounds for page placement; if a faithful specimen cannot be drawn, show the source instance or an evidence-only card.
- Never use a radius or elevation token to draw a full page. Shapes and elevation are isolated single-component references only.
- Keep isolated shape and elevation plates at fixed dimensions; responsive layout may change the number of columns, but must not stretch the specimen or its comparison plate.
- Stack Shapes above Elevation by default so uneven token counts use the available width naturally. Within each group, reflow fixed-size plates into columns; do not force an imbalanced left/right split or place a vertical divider against token content.
- Source evidence previews must show the complete referenced image inside the viewport. Multiple source instances should form a compact horizontal strip without a redundant frame around every image.
- Keep evidence popovers image-only: preserve the normalized highlight overlay, but do not render filenames, coordinates, dimensions, or captions beneath the screenshots.
- Do not repeat a component title when a family card already supplies it; a single component must have one visible heading.
- Keep the opening source gallery image-only: hide filenames, remove per-image container chrome, use a 12px image radius, and style its horizontal scrollbar as viewer chrome.
- Give every component variant the same four-part structure: component name, fixed-size component specimen, style description, and page cases. Page cases replace a duplicate component-level evidence trigger and do not show filenames or normalized coordinates.
- Keep component specimen plates at a fixed width and height that can contain the observed component without overflow. Responsive layout may move description or page cases to another row, but must not stretch the specimen plate.
- Never overwrite `design-overrides.md`.
- Never hand-maintain `DESIGN.md` or Preview as separate product-rule sources; regenerate both from `design-tokens.json`.
