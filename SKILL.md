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

## Setup

Scripts require Python 3.9+. Pixel measurement (`detect_scale.py` anchors, `normalize_units.py` color sampling, `measure_shape.py`, `measure_text.py`) and the tests need `python3 -m pip install -r <skill-dir>/requirements.txt`. The optional calibration scripts (`fit_typography.mjs`, `compare_reconstruction.mjs`) need Node 18+ and `npm install` in `<skill-dir>`; the default path does not use them.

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

Allow limited semantic inference from visible instances, such as identifying a prominent visible control as a primary action, but mark it `inferred`. Never claim an exact font as fact (the platform system font is recorded as `inferred`, with the size model calibrated on it; a visibly custom typeface stays `unknown`), and never infer hidden states, interaction behavior, responsive rules, accessibility behavior, or components absent from the supplied screenshots.

### 2.1 Normalize to logical points

Schema `0.5` expresses every geometric value in logical points (`pt`; equal to Android `dp` and CSS `px`). Never scale screenshots proportionally to one width: a 16pt margin is 16pt on 375, 390, and 430pt phones, and proportional scaling would split it into three values.

Detect the horizontal App viewport first; do not use device frames or external margins as the scaling width. Then determine each image's own scale in source pixels per point:

```bash
python3 <skill-dir>/scripts/normalize_units.py <tokens.json> --source-dir <source-dir> --output <tokens.json>
```

It runs `scripts/detect_scale.py` per image (device-width table, confirmed by the 134pt iOS home indicator when visible), records `source.normalization.viewports[*].pxPerPt` with method and confidence, and converts observation bounds with `canonicalPx = sourcePx / pxPerPt`. A device-table match without an anchor is accepted at lower confidence. When an image has no table match and no anchor, or matches several devices, the script exits with status 2 and lists the images: ask the user once which device took them, then rerun with `--px-per-pt FILE=VALUE`. Never guess a scale; a wrong scale shifts every token on that screenshot.

Write token values as CSS-compatible strings (`"16px"`; one CSS px is one point) with `unit: "pt"`. Keep converted instance values to `0.01pt`. Legacy schema `0.4` packages (`px@390`) remain readable but new packages must use `0.5`.

Each observation must contain `rawBoundsPx`, `canonicalBoundsPx`, measurement method, unit, and uncertainty. Derive spacing by subtracting measured edges. Measure flat-color bounds from interior pixels, excluding antialiasing, shadows, system UI, watermarks, and content-media.

Measure corner radii from the missing corner area, which counts antialiased pixels instead of skipping them:

```bash
python3 <skill-dir>/scripts/measure_shape.py radius <image> --region x,y,w,h --px-per-pt <pxPerPt> [--corners bl,br]
```

The region (source pixels) must contain the whole shape plus a few pixels of background on every side; filled and outline-only shapes both work. Pass only clean corners: leave out a corner covered by an image, a neighbour, a tab bar, or the screen edge. Record each result as a radius sample (`canonicalPx` = `radiusPt`, `uncertaintyPx` = `uncertaintyPt`, method `corner-area`) and copy `controlHeightPt` onto that sample so a pill or circle normalizes to `full`. `controlHeightPt` is only meaningful when the region contains the whole shape.

Measure spacing with the gap tool instead of eyeballing edges:

```bash
python3 <skill-dir>/scripts/measure_gaps.py inset <image> --region x,y,w,h --px-per-pt <pxPerPt> [--text "提交"]
python3 <skill-dir>/scripts/measure_gaps.py stack <image> --region x,y,w,h --px-per-pt <pxPerPt> [--axis x|y]
```

`inset` gives a container's padding: for a button, chip, or field whose content is one text run, pass `--text`, and horizontal padding is corrected for glyph side bearings and for a border. Measure the inner padding of every button, chip, and field this way; these are often the only evidence of large spacing values. `stack` gives gaps between blocks (cards, chips, buttons, list groups) on a flat background. Vertical distances that touch text are ink distances, not layout values, because the text's line box is invisible: do not emit them as spacing tokens, and record text-to-text spacing as an unknown unless a line height for both runs is known.

Sample colors per instance: every color token lists `measurement.samples` with one `{evidenceRef, value}` per sampled instance on every screenshot where the color appears. Use `sample_solid_color` for flat areas and `text.metrics.textColor` (written by `measure_text.py` from fully covered stroke pixels) for text. Do not pre-select one value; `normalize_values.py` picks the canonical value and records drift.

Use `scripts/vision_ocr.swift` for local OCR when Apple Vision is available. OCR supplies text, line structure, and text boxes—not CSS font size. Create one included `subject: text` observation for each visible single-style text run, on every screenshot. Its bounds must tightly cover that run only, and its `text` metadata must include a semantic `role` (for example `screen-title`, `input-value`, `input-counter`, or `footnote`), `scope: single-style-run`, and `content`: the exact visible characters, which choose the glyph model. A paragraph that wraps is one run; its lines give the line height. Never cite a page, card, sheet, input, or any other multi-text component as typography evidence.

Then measure every run:

```bash
python3 <skill-dir>/scripts/measure_text.py package <tokens.json> --source-dir <source-dir>
```

It writes `text.metrics` on each text observation, including `inkBoundsPx` (the tight ink box, for evidence highlights) and `textColor`: font size from ink height with a model calibrated on Apple system fonts (SF Pro, PingFang SC; see `tests/font-calibration/`), line height from the pitch of two or more lines, and weight from stroke width (`600` means 600 or bolder). All of it is `inferred`. Do not hand-author typography tokens: `normalize_values.py` builds them from these metrics. If the App visibly uses a custom typeface, the size model may be off by more than its stated uncertainty; record that as an unknown.

Do not reconstruct a page or run Pixelmatch by default. The normal extraction path is measurement-only and should complete without browser rendering. Use `scripts/fit_typography.mjs` or a temporary 1x (one pixel per point) reconstruction with `scripts/compare_reconstruction.mjs` only when a user asks for pixel-level calibration of a specific component or when a measured value has a material conflict. Store those temporary artifacts outside the final package; persist only the selected measurement and error summary.

### 2.2 Normalize and reconcile measurements

Measured values always carry decimals (16.33, 8.16, 20.15), and shipped screens rarely follow their own spec exactly. After writing every spacing, radius, and color token with its `measurement.samples` and measuring text, run:

```bash
python3 <skill-dir>/scripts/normalize_values.py <tokens.json>
```

For each token it records `measured` (median, spread, uncertainty, sample count) and `normalized` (the tidy value and the rule that chose it), and sets `value` to the normalized one. A value only moves to a tidier number inside its own uncertainty interval, `median ± max(0.5pt, uncertainty)`: spacing prefers multiples of 4, then 2, then integers, then half points; radii prefer integers. Add `controlHeightPt` to each radius sample of a pill or circle (from `measure_shape.py`) so the token normalizes to `full`; fully round controls of different heights (a 36pt chip, a 40pt avatar) can share one `full` token this way. Never edit a normalized value by hand, and never move a value further than its uncertainty to reach a nicer number; validation fails if you do.

It also builds the type scale: one typography token per (font size, weight) level, named `text-<size>` (plus `-<weight>` when one size has several weights), with `roles` listing every text role that uses it. Font sizes snap to the platform type ramp, then integers. Do not rename or split these levels by role.

It reconciles values across screenshots instead of leaving every disagreement for the user:

- **Drift.** Two values one step apart (1pt, or colors 2–5 ΔE00 apart) that never appear on the same screenshot, where the minority appears on at most a third of the screenshots and on fewer than the majority, are one value with an implementation slip. The majority value becomes canonical and the other is recorded in `inconsistencies` with its screens and evidence. A drift token is merged into the canonical one and `{token}` references are rewritten. Values that share a screenshot are two real values and stay separate.
- **Color noise.** Samples or tokens within 2 ΔE00 are the same color; one canonical hex is used.
- **Distinct values.** A color more than 5 ΔE00 from the token's canonical value, or numeric samples that are not a one-screen slip, are refused (exit status 2). Split them into a state or variant token when the context explains the difference (pressed, disabled, selected, dark theme, a different component); otherwise record a structured conflict.

It lists merge candidates (tokens that normalize to the same value) and near colors that share screens; merge them unless the screenshots show distinct roles. Never average values.

### 3. Build evidence-linked tokens

Read [output-schema.md](references/output-schema.md) and [package-contract.md](references/package-contract.md) before writing outputs.

- Give every emitted token at least one `evidenceRef` that resolves to an included observation.
- Give every component a supported `kind`, at least one visible `instance`, and evidence for that instance. When several visible controls share one semantic family (for example menu, icon-only, primary, and secondary buttons), emit one component family with explicit `variants` instead of unrelated component keys.
- Model a component specimen as a visible, stateful structure, not as its component-kind default. Before drawing it, record the container/presentation, visible child anatomy, selected-state treatment, and the properties that differ from a plain control. For grouped controls, record `visibleItemCount`, `itemStructure`, `visibleLabels`, `activeIndex`, and `activeTreatment` (`border`, `fill`, `underline`, `tint` for a color-only change, or `none`); record border color/width only when visible, and `activeFontWeight` only when the selected label is visibly heavier. For sheets, record `presentation`, backdrop visibility, visible header anatomy, title typography, and primary-action treatment only when each is visible.
- Render an isolated component specimen only when those properties can reproduce its visible structure without a generic substitute. If the evidence does not establish the structure, show the fixed evidence-only plate and the real Page case; do not fill gaps with a conventional dialog, tab underline, pill button, spacing, type scale, or shadow.
- Omit a component entirely when no screenshot visibly contains it. Never complete a conventional component inventory for neatness.
- Keep page-specific styles scoped to the page and theme/platform differences in `variants`.
- Let `normalize_values.py` settle drift (majority value on more screenshots, deviation recorded in `inconsistencies`). Preserve every other disagreement as a structured `conflict`. Never average values, and never pick a canonical value by majority outside the drift rule.
- Typography tokens are type-scale levels built from text metrics. Each sample cites a tight `subject: text` run; one level may serve several roles.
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

Generate `DESIGN.md`, `design-tokens.css`, and `extraction-evidence.md` before Preview:

```bash
python3 <skill-dir>/scripts/render_design_md.py \
  <output-dir>/design-tokens.json \
  --output <output-dir>/DESIGN.md
python3 <skill-dir>/scripts/render_css.py \
  <output-dir>/design-tokens.json \
  --output <output-dir>/design-tokens.css
python3 <skill-dir>/scripts/render_evidence.py \
  <output-dir>/design-tokens.json \
  --output <output-dir>/extraction-evidence.md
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
