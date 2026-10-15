# Output schema 0.5

All new geometry uses logical points (`pt`, equal to Android `dp` and CSS `px`). Each image has its own scale, `source.normalization.viewports[*].pxPerPt`, measured on the detected App viewport—not necessarily the file width. Legacy `0.1`–`0.4` packages remain readable; `0.4` used `px@390` (proportional scaling to a 390px-wide viewport), which breaks when screenshots come from devices of different widths.

Token values stay CSS-compatible strings such as `"16px"`: one CSS px is one logical point, so `design-tokens.css` uses them unchanged while `unit: "pt"` states their meaning.

The `*Px` field names (`canonicalPx`, `canonicalBoundsPx`, `uncertaintyPx`, `fitResidualPx`, `candidateRangePx`) are kept for compatibility; in `0.5` they hold values in `pt`.

```json
"normalization": {
  "unit": "pt",
  "viewports": [{
    "file": "screen-01.png",
    "rawBoundsPx": {"x": 0, "y": 0, "width": 1170, "height": 2532},
    "pxPerPt": 3, "scale": 0.33333333, "logicalWidthPt": 390,
    "method": "device-table+home-indicator", "confidence": 0.97, "needsConfirmation": false
  }]
}
```

`method` is one of `device-table+home-indicator`, `home-indicator`, `device-table`, or `user-confirmed`. An unresolved scale (`pxPerPt: null`, `needsConfirmation: true`) fails validation; ask the user which device took the screenshot.

Each observation adds `rawBoundsPx`, `canonicalBoundsPx`, and `{unit, method, uncertaintyPx}`. Spacing, rounded, and typography entries require `unit: pt`, instance `measurement.samples`, and aggregation. Raw conversions retain `0.01pt`. Spacing and rounded tokens also carry two layers written by `normalize_values.py`: `measured` `{value, spread, uncertainty, samples}` and `normalized` `{value, rule}` (`multiple-of-4`, `multiple-of-2`, `integer`, `half-point`, or `full` with `controlHeightPt`). `value` equals the normalized value, which must lie within `measured.value ± max(0.5, measured.uncertainty)`. Typography samples use a render-fit or local ink-height method; failed fits use `fontSize: unknown` plus `candidateRangePx`, and font fitting evidence is never `measured`. Every typography sample must cite a tight `subject: "text"` observation with `text.role` and `text.scope: "single-style-run"`; a page or component region is never typography evidence. Temporary reconstruction paths and artifacts are forbidden. Same-role samples outside overlapping uncertainty intervals or beyond `1pt` become structured conflicts.

Use schema `0.5` for new packages. Preview may read legacy `0.1`–`0.4` packages, but new extraction runs must emit `0.5`.

## Core structure

```json
{
  "version": "0.5",
  "status": "draft",
  "name": "Example App",
  "description": {
    "zh-CN": "基于截图观察到的界面规范。",
    "en": "Interface rules observed in the screenshots."
  },
  "localization": {
    "defaultLocale": "zh-CN",
    "supportedLocales": ["zh-CN", "en"]
  },
  "source": {
    "images": [{"file": "screen-01.png", "sha256": "..."}],
    "detected": {
      "appName": {"value": "Example App", "evidence": "inferred", "confidence": 0.9},
      "platform": {"value": "iOS", "evidence": "inferred", "confidence": 0.8},
      "theme": {"value": "light", "evidence": "inferred", "confidence": 0.9},
      "deviceScale": {"value": "unknown", "evidence": "unknown", "confidence": 0},
      "captureSource": {"value": "device", "evidence": "inferred", "confidence": 0.7}
    },
    "observations": [
      {
        "id": "screen-01:app-ui:main",
        "file": "screen-01.png",
        "kind": "app-ui",
        "included": true,
        "bounds": {"x": 0, "y": 0.05, "width": 1, "height": 0.9},
        "description": "Visible App interface"
      },
      {
        "id": "screen-01:text:search-placeholder",
        "file": "screen-01.png",
        "kind": "app-ui",
        "subject": "text",
        "text": {"role": "input-placeholder", "scope": "single-style-run"},
        "included": true,
        "bounds": {"x": 0.14, "y": 0.24, "width": 0.32, "height": 0.03},
        "description": "Visible placeholder text only; excludes the search-field container and icon"
      },
      {
        "id": "screen-01:watermark:footer",
        "file": "screen-01.png",
        "kind": "watermark",
        "included": false,
        "bounds": {"x": 0, "y": 0.95, "width": 1, "height": 0.05},
        "description": "Capture-provider attribution footer"
      }
    ]
  },
  "colors": {
    "accent": {
      "value": "#FF385C",
      "role": {"zh-CN": "可见的强调操作", "en": "Visible accent actions"},
      "evidence": "measured",
      "confidence": 0.96,
      "evidenceRefs": ["screen-01:app-ui:main"]
    }
  },
  "typography": {},
  "spacing": {},
  "rounded": {},
  "elevation": {},
  "components": {
    "button": {
      "kind": "button",
      "label": {"zh-CN": "按钮", "en": "Button"},
      "properties": {},
      "evidence": "inferred",
      "confidence": 0.9,
      "evidenceRefs": ["screen-01:component:menu"],
      "instances": [{"evidenceRef": "screen-01:component:menu", "state": "visible-default"}],
      "variants": {
        "icon-menu": {
          "label": {"zh-CN": "菜单按钮", "en": "Menu button"},
          "properties": {"appearance": "icon-only", "icon": "menu", "rounded": "{rounded.circle}"},
          "evidence": "measured",
          "confidence": 0.95,
          "evidenceRefs": ["screen-01:component:menu"],
          "instances": [{"evidenceRef": "screen-01:component:menu", "state": "visible-default"}]
        }
      }
    },
    "search-field": {
      "kind": "search",
      "label": {"zh-CN": "搜索框", "en": "Search field"},
      "properties": {
        "backgroundColor": "{colors.surface}",
        "rounded": "{rounded.pill}",
        "elevation": "{elevation.floating-search}"
      },
      "evidence": "measured",
      "confidence": 0.94,
      "evidenceRefs": ["screen-01:component:search"],
      "instances": [
        {"evidenceRef": "screen-01:component:search", "state": "visible-default"}
      ]
    }
  },
  "variants": {},
  "documentation": {
    "scope": {"zh-CN": "仅覆盖所提供截图中可见的 App UI。", "en": "Covers only visible App UI in the supplied screenshots."},
    "principles": [],
    "tokenArchitecture": {"status": "inferred", "summary": {"zh-CN": "全局 token、组件引用与显式变体。", "en": "Global tokens, component references, and explicit variants."}},
    "iconographyAndImagery": {"status": "not-observed", "summary": {"zh-CN": "未可靠观察到。", "en": "Not reliably observed."}},
    "motion": {"status": "not-observed", "summary": {"zh-CN": "静态截图无法证明动效。", "en": "Static screenshots do not establish motion."}},
    "patternsAndTemplates": {"status": "not-observed", "summary": {"zh-CN": "未可靠观察到。", "en": "Not reliably observed."}},
    "accessibility": {"status": "unknown", "summary": {"zh-CN": "截图无法证明无障碍行为。", "en": "Screenshots do not establish accessibility behavior."}},
    "localization": {"status": "unknown", "summary": {"zh-CN": "未观察到多语言行为。", "en": "Localization behavior was not observed."}},
    "themesAndPlatforms": {"status": "observed", "summary": {"zh-CN": "记录可见主题与平台，不推断其他变体。", "en": "Record visible theme and platform only."}},
    "dos": [],
    "donts": [],
    "versioning": {"status": "draft", "summary": {"zh-CN": "当前为草稿，无弃用项。", "en": "Draft package with no deprecations."}}
  },
  "conflicts": [],
  "unknowns": [],
  "confirmation": {
    "userConfirmed": false,
    "overridesApplied": true
  }
}
```

## Evidence rules

- Use normalized bounds from `0` to `1` for `x`, `y`, `width`, and `height`.
- Use observation kinds `app-ui`, `system-ui`, `device-frame`, `watermark`, `mobbin-footer`, `content-media`, or `unknown`.
- Set `included: false` for non-App chrome and content pixels excluded from token extraction.
- Use `measured`, `inferred`, `confirmed`, or `unknown` for evidence states.
- Require nonempty `evidenceRefs` on every emitted token and component. Every reference must resolve to an included observation.
- Require `kind`, `instances`, and an included evidence reference on every component.
- A component may include a `variants` object. Each variant requires its own `properties`, evidence state, confidence, `evidenceRefs`, and visible `instances`; variants are normative paths below the component family.
- Allow content-media to prove that an image-bearing component exists, but do not use content-media observations as color-token evidence.
- Omit unsupported or unseen components instead of adding empty placeholders.
- For schema `0.4` typography, every `measurement.samples[*].evidenceRef` must resolve to an included `subject: "text"` observation. Require `text.role` and `text.scope: "single-style-run"`; use the observation bounds for one visible text run only, not its containing input, card, sheet, page, or control group.
- For schema `0.5`, every text observation also carries `text.content` (the visible characters) and, after `measure_text.py`, `text.metrics` `{glyphClass, inkHeightPt, fontSizePt, fontSizeUncertaintyPt, lineHeightPt?, fontWeight?, method}`. Typography tokens are type-scale levels built by `normalize_values.py`: `text-<size>[-<weight>]` with `fontFamily`, `fontSize`, `fontWeight`, optional `lineHeight`, `roles`, `measured`/`normalized` font-size layers, and `evidence: inferred`. One level may cite text runs of several roles.
- For schema `0.5`, a `measured` color lists `measurement.samples` `[{evidenceRef, value}]`, one per sampled instance.

## Inconsistencies (schema 0.5)

`normalize_values.py` records drift it has settled, so reviewers can see every deviation without it becoming a token:

```json
"inconsistencies": [
  {"path": "colors.accent", "canonical": "#E8590C", "canonicalBasis": "most-screens",
   "variants": [{"value": "#D95510", "deltaE": 3.22, "screens": ["screen-03.png"], "evidenceRefs": ["screen-03:button:save"]}],
   "handling": "merged-drift", "impact": "low"}
]
```

Each variant cites existing observations. Unsettled disagreements remain structured `conflicts`.
- Aggregate only text samples with the same `text.role`. `median-within-tolerance` requires numeric samples whose spread is at most `1pt` and whose uncertainty intervals overlap. Otherwise split the roles/tokens or record a conflict; do not duplicate an estimate across visibly different text regions.

## Component kinds

Use `button`, `search`, `input`, `tab`, `card`, `navigation`, or `sheet` when the visible instance fits. Treat icon-only controls as `button` variants with an explicit `appearance` and `icon` only when the icon is visibly evidenced. Keep `icon-button` readable for legacy packages, but new packages should group button variants under `components.button`. Use another descriptive kind only when necessary; Preview will show an evidence-only card for unsupported kinds.

Record only properties visible in the cited component observation. Do not infer shadow from component kind or reuse one component's radius on another element.

When two spacing tokens have the same numeric value, use one canonical token with merged `evidenceRefs` unless a distinct semantic role is visibly established. For elevation, an optional `measurement` may document a measured CSS value or explicitly state that static screenshots do not support exact CSS measurement; do not fabricate numeric shadow metrics.

For visible grouped controls such as `tab`, `navigation`, or a chip group, add the full observed state model:

```json
{
  "visibleItemCount": 5,
  "itemStructure": "icon-label",
  "activeIndex": 0,
  "activeTreatment": "border",
  "activeBorderWidth": "2px",
  "activeBorderColor": "{colors.text-primary}"
}
```

`visibleItemCount` must match the complete visible group and be from 2 to 6. `itemStructure` is `icon-label`, `label-only`, or `icon-only`. Omit the contextual group visualization when these facts cannot be established; do not default to a conventional count.

`activeTreatment` is one of `border`, `fill`, `underline`, `tint` (only the color changes), or `none`, and must match the visible selected item. Record `activeFontWeight` only when the selected label is visibly heavier. Never infer an underline because a group has an active index. Record `activeBorderWidth` and `activeBorderColor` only for a visible border treatment. A chip group records `itemLayout` (`row`, `scroll`, or `wrap`, as seen), and optionally `paddingX` and `gap` from `measure_gaps.py`. For a chip group with more than six visible items, use `kind: "button"`, `appearance: "chip-group"`, `itemStructure: "label-only"`, and an explicit `itemLayout` such as `wrap`; otherwise retain an evidence-only specimen.

For a visible `sheet`, use `presentation: "bottom-sheet"` or `"dialog"` and record only observed anatomy such as `backdropVisible`, `headerAction` (`close` draws a close button; `none` or `grabber` draw none), `grabberVisible`, `selectionColor`, `specimenRows` (`choice-row`, `ratio-row`, `outline-action`, or `radio-list` with `labels` and `activeIndex`), `titleFontSize`, `titleFontWeight`, and primary-action colors/radius. A rendered sheet specimen requires explicit presentation, header, title typography, and primary-action treatment; otherwise use an evidence-only plate rather than a generic modal.

## Preview

Read [preview-contract.md](preview-contract.md) before rendering. The Preview consumes observations for visual provenance but does not display the raw observation ledger. It must preserve token isolation and use explicit component properties for item count, anatomy, active item, radius, and elevation.

Search and input fields draw a leading search icon only with `leadingIcon: "search"`, and a border only with `borderColor` (and optional `borderWidth`).

## Structured conflicts

```json
{
  "id": "conflict-primary-button-color",
  "path": "components.primary-button.properties.backgroundColor",
  "impact": "high",
  "reason": {
    "zh-CN": "相同可见角色使用了两种颜色。",
    "en": "The same visible role uses two colors."
  },
  "candidates": [
    {"value": "#FF385C", "evidenceRefs": ["screen-01:component:cta"]},
    {"value": "#2563EB", "evidenceRefs": ["screen-02:component:cta"]}
  ],
  "resolutionStatus": "needs-confirmation"
}
```

Do not emit a canonical value at the conflicted path until the difference is explained as a variant/page exception or the user resolves it.

## DESIGN.md and Preview

Read [package-contract.md](package-contract.md). Generate both from the same JSON model. `DESIGN.md` must contain the complete 18-section normative projection and every emitted token/component property. Preview must carry the same stable normative paths and may add only source evidence and reviewer UI. Unknown sections remain explicit; never fill them with conventions.
