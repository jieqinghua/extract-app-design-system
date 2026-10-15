# Gap measurement, weight 700, Preview fixes

Changes since [type scale and drift](2026-10-14-type-scale-and-drift.md):

- **`measure_gaps.py`**:
  - `inset` measures container padding, corrected for glyph side bearings and borders.
  - `stack` measures gaps between blocks, finding each edge at the half-contrast point.
- **Font weight.** Latin 700 now has a model: Chrome draws `-apple-system` 700 like 600, so the 700 ratio comes from a `system-ui` run. CJK 700 is reported as "600 or bolder", because PingFang SC has no Bold.
- **Font profiles** for non-Apple typefaces.
- **`measure_text.py`** now outputs tight ink bounds and the text color.
- **`render_evidence.py`** generates the evidence ledger.
- **Preview specimens** draw only recorded anatomy:
  - chip layout follows the recorded arrangement;
  - the sheet close button, grabber and radio rows appear only when recorded;
  - the field icon and border appear only when recorded;
  - `activeTreatment: tint` is supported;
  - active labels are not bolded by default.

Blind runs, set up as before. All three were interrupted by an API usage limit and resumed from where they stopped.

| Case | Previous | **Now** | Spacing | Weight exact |
|---|---|---|---|---|
| 01 baseline | 95.0 | **97.7** | 5/6 (32 found) | 6/6 |
| 02 mixed devices | 95.0 | **95.0** | 4/6 | 6/6 |
| 03 drift | 96.2 | **98.3** (11/11 checks) | 5/6 (32 found) | 6/6 |

- In every case, colors, radii and the type scale are 100% precision and recall, and every matched value is exact.
- **Case 02 still misses 32pt.** That agent measured the bar-to-button gap but not the booking button's inner padding. SKILL.md asks for every button, so this is agent variance, not a tool gap.
- **4pt is not measurable from pixels.** It only separates text runs, whose line boxes are invisible. The skill now records it as unknown rather than emitting an ink distance.

## Tool checks against true element boxes

These checks are evaluation only; nothing was tuned on them.

- **Container padding (`inset`):** 14 of 14 visible controls and cards are correct, including the bordered white card, the bordered input, and the resized JPEG. The two misses in the raw run are eval artifacts: a card covered by the tab bar, and a run without `--text`.
- **Gaps (`stack`):** chip gaps (8) and card gaps (24) are correct on 2x, 3x and the resized JPEG (24.14).

## Bugs the runs found, fixed after they ran

1. **`inset` failed on a white card with a 1pt border on a white page.** The threshold is now capped at half the container's own edge contrast.
2. **One glyph's larger side bearing split a padding cluster.** "山" reads 0.7pt high. Text-padding uncertainty is now ±0.04em, and a wide cluster counts as one value when every sample's interval shares a point.
3. **Fully round controls of different heights could not share `full`.** `controlHeightPt` is now recorded per sample.
4. **`stack` could overshoot an edge on blurred captures.** The interpolation fraction is now clamped, and faint JPEG ringing in front of a strong edge no longer anchors the edge.
5. **JPEG ringing on white text was recorded as color drift.** A color shift seen only in lossy captures, within 5 ΔE, is now treated as noise.
6. **SKILL.md said "never infer exact fonts" while the script writes the Apple stack.** The rule now allows an `inferred` platform system font and keeps custom typefaces `unknown`.

113 tests.
