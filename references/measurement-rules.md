# Measurement and normalization rules

Status: section 1 (logical points, per-image scale) is **adopted in schema 0.5** and implemented by `detect_scale.py` and `normalize_units.py`. Section 2 is **adopted** (spacing, radius, font size, line height, weight) and implemented by `normalize_values.py` and `measure_text.py`. Section 3 is **adopted** in `normalize_values.py`, with one refinement: drift additionally requires that the two values never share a screenshot. The benchmark in `tests/benchmark/` scores against all of them.

Screenshots are imperfect evidence: different devices, resampling, compression, antialiasing, and products that do not follow their own spec. The goal is not zero error; it is values a developer can use, with the error made visible.

## 1. One unit: logical points

Use logical points: `pt` on iOS, `dp` on Android, CSS `px` on the web. They are the units designers specify in.

**Never scale every screenshot proportionally to one width.** A 16pt margin is 16pt on 375, 390, and 430pt-wide phones. Scaling to 390px gives 16.64, 16, and 14.51, which turns one token into three.

For every image, determine `pxPerPt` and record how:

```json
"scale": {"pxPerPt": 3, "logicalWidthPt": 390, "method": "device-table+anchor", "candidates": [3], "confidence": 0.95}
```

Determine the scale in this order. (Fitting measured lengths to whole points was tested and rejected: any integer scale makes every length a whole multiple, so it cannot tell 2x from a resized 2.1x capture.)

1. **Device table.** Pixel width and aspect ratio match a known device: 750 → 375@2, 828 → 414@2, 1080 → 360@3 or 412@2.625, 1125 → 375@3, 1170 → 390@3, 1179 → 393@3, 1206 → 402@3, 1242 → 414@3, 1284 → 428@3, 1290 → 430@3, 1320 → 440@3. A table match is a candidate, not proof: resized images collide with real devices (a 393@3 capture resized to 828px looks like 414@2).
2. **System-UI anchors.** Confirm the candidate with elements whose size is fixed by the platform: the iOS home indicator (134 × 5pt), status bar height (20, 44, 47, 54, or 62pt, depending on device), tab bar (49pt plus safe area), and navigation bar (44pt); the Android status bar (24dp). `pxPerPt = measured px / known pt`.
3. **Ask once.** If two candidates still fit equally well, ask which device took the screenshots. Do not guess silently.

Width that depends on the screen (full-width cards, fill containers) is not a token. Record it as `fill` or a percentage. Only fixed dimensions become dimension tokens.

## 2. From decimal measurements to token values

Every dimension token keeps two layers:

```json
"spacing": {
  "page-inline": {
    "measured": {"value": 16.33, "spread": 0.34, "uncertainty": 0.33, "samples": 9},
    "normalized": {"value": 16, "rule": "multiple-of-4"},
    "unit": "pt"
  }
}
```

`DESIGN.md` and `design-tokens.css` use `normalized`. The Preview shows both. Raw samples stay in the JSON.

**2.1 Sample with uncertainty.** `valuePt = px / pxPerPt`. Per-sample uncertainty `u = edgeUncertaintyPx / pxPerPt`. Use 0.5px for a crisp edge in a lossless capture, 1px for JPEG, resized, or antialiased edges, and more for soft shadows and curves.

**2.2 Cluster without chaining.** Sort samples within one role. Neighbours belong together while their intervals `value ± max(0.5pt, u)` overlap, so values exactly 1pt apart (15 and 16) are always two values. A cluster may never span more than 1pt: cut a wider one at its largest gap. Clustering by nearest neighbour alone would chain 12 → 12.5 → 13 → 13.5 into one token.

**2.3 Representative value.** Use the median of the cluster, which is robust to one bad sample, not the mean. Keep every sample.

**2.4 Normalize inside the uncertainty interval only.** Let `U = max(0.5pt, cluster uncertainty)`. Search `[median − U, median + U]` for a candidate, in this priority order:

| Category | Priority (highest first) |
|---|---|
| spacing, size | multiple of 4 → multiple of 2 → integer → half point |
| radius | integer → half point; `full` when radius ≥ height / 2 − U |
| font size | platform type ramp (iOS 11, 12, 13, 15, 16, 17, 20, 22, 28, 34; Material 11, 12, 14, 16, 22, 24, 28, 32, 36, 45, 57) → integer |
| line height | integer → half point |
| font weight | nearest 100 (always `inferred`) |

If two candidates of the same priority fit, take the nearer one; if still tied, take the even one. Because the interval is at least ±0.5pt, a half point always fits, so every value normalizes. Never move a value further than its uncertainty to reach a nicer number.

Examples: 16.33 ± 0.33 → 16 (multiple of 4). 13.6 ± 0.33 → 14 (multiple of 2). 23.07 ± 0.33 → 23, not 24, which lies outside the interval. 15.0 ± 0.17 → 15: a real 15pt stays 15 and is handled as drift, not hidden. Radius 9.5 ± 0.17 → [9.0, 10.0] → 10 (even) before 9.

**2.5 Category notes.**
- **Colors:** sample the flat interior of a region, skipping a 2px band at its edges. Use the most frequent exact value (mode), not the mean, for lossless sources. For lossy sources use the median and record the ΔE spread.
- **Font size:** measure cap height or x-height and divide by the font's ratio: SF Pro cap height ≈ 0.705em; CJK ink height ≈ 0.88–0.92em of a PingFang SC character. Platform determines the likely font family, which can be reported as `inferred`.
- **Line height:** baseline-to-baseline distance in text with two or more lines. A single line cannot establish it.
- **Font weight:** stroke width relative to size, snapped to the nearest 100, always `inferred`.

## 3. When screenshots disagree

Treat values with the same role (same token role, or same property of the same component) as one group. Pick the **canonical** value in this order:

1. user confirmation;
2. the value used on the most screens;
3. the value with the most instances;
4. the value already on the normalization grid;
5. ask.

**Never average.** The average of `#2F6FEB`, `#3070EB`, and `#2A66E0` is a color no screen uses.

### Colors (CIEDE2000 distance from canonical)

| ΔE00 | Classification | Handling |
|---|---|---|
| ≤ 2.0 | noise (compression, rendering) | Same token. Silent merge; spread may be recorded. |
| 2.0–5.0 | drift (implementation slip) | Same token, canonical value. Record every other value in `inconsistencies` with its screens. |
| > 5.0 | distinct | Never merge. If context explains it (pressed, disabled, selected, dark theme, a different component), emit a variant or state. Otherwise emit a structured conflict; ask when the role is high impact (brand, primary action, body text). |

### Dimensions and type (after normalization)

| Difference | Handling |
|---|---|
| Same normalized value | Same token. |
| One step on the ladder (15 vs 16, 12 vs 13) and used on at most one third of the screens | Drift: canonical value plus an `inconsistencies` record. |
| Anything else in one role | Structured conflict. Different roles are separate tokens. |

### Recording drift

```json
"inconsistencies": [
  {
    "path": "colors.primary",
    "canonical": "#2F6FEB",
    "canonicalBasis": "most-screens",
    "variants": [{"value": "#2A66E0", "deltaE": 3.43, "screens": ["screen-03.png"], "evidenceRefs": ["screen-03:button:save"]}],
    "impact": "low",
    "handling": "merged-drift"
  }
]
```

`DESIGN.md` states the canonical value and notes that some screens deviate. The Preview flags the token and shows the deviating screens. This replaces the 0.4 rule "never choose by majority": majority is allowed only within the drift band, and the decision is always recorded.

## Accuracy targets

The benchmark `tests/benchmark/` measures these rules. Initial targets:

| Case | Target |
|---|---|
| 01 baseline | F1 ≥ 0.9 per category; every matched color within ΔE 1 |
| 02 mixed devices | same token set as 01; mean dimension error ≤ 0.5pt |
| 03 drift | every check passes |
