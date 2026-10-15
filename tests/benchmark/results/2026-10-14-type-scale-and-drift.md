# Type scale, corner-area radii and drift reconciliation

Changes since [normalized values](2026-10-14-normalized-values.md):

- `measure_text.py`: font size from ink height with calibrated per-glyph-class models (SF Pro + PingFang SC), line height from line pitch, and weight from stroke width.
- `normalize_values.py`:
  - builds a type scale (one level per size and weight, listing the roles that use it);
  - settles cross-screen drift (one step apart, never on the same screenshot, minority on at most a third of the screenshots);
  - merges color noise only when the colors never share a screenshot;
  - keeps settled drift across reruns.
- `measure_shape.py`: corner radius from missing corner area, with antialias coverage.
- `render_css.py` and `color_math.py`, and validator checks for type levels, color samples, and inconsistencies.

Final blind runs: one fresh agent per case, with the same isolation as every earlier run. Each used about 235–280k tokens and took 12–17 minutes.

| | Baseline (2026-10-13) | Logical points | Normalized values | **Now** |
|---|---|---|---|---|
| 01 baseline | 91.4 | — | — | **95.0** |
| 02 mixed devices | 59.9 | 67.7 | 93.1 | **95.0** |
| 03 drift | 79.2 | — | 73.0 | **96.2** (checks 11/11) |

Per category, all three cases now:

| | Colors | Spacing | Rounded | Typography |
|---|---|---|---|---|
| Precision | 1.00 | 1.00 | 1.00 | 1.00 |
| Recall | 6/6 | 4/6 | 5/5 | 6/6 |
| Matched values exact | all | all | all | all |

- **Font weight:** 5 of 6 exact in every case. The 28pt title is 700 but reads as 600, because the calibration renderer draws 700 like 600.
- **Line height:** 24pt is exact, found from the one wrapping paragraph.
- **Run-to-run variation:** fixed by moving typography into scripts. In the previous round, typography F1 was 0.92 for one agent and 0.00 for another. All three agents now produced the same six levels.

## Case 03 drift handling

All 11 checks pass:

- The canonical primary is `#2F6FEB`.
- `#3070EB` was absorbed as noise.
- `#2A66E0` was merged and recorded.
- The 15pt inset slip on one screen was merged into 16 and recorded.
- The 12pt caption slip on one screen was merged into 13 and recorded.
- The pressed button color `#1C56C8` (9.5 ΔE) was refused by the script and became a structured conflict.

## Measurement checks against true element boxes

These checks are an evaluation only; nothing was tuned on them.

- **Font size:** 134 of 141 text runs snapped to the true size. The misses were a covered card and a few two-character runs, before short runs were given wider uncertainty.
- **Radius:** 39 of 41 shapes snapped to the true radius. The misses were a card under the tab bar, and a resized JPEG card that read 16.74 for a true 16.

## Bugs the final runs found

1. **Near-white surfaces were merged.** Cross-token color noise merging turned `#F7F7F7` into `#FFFFFF`; the two are 1.6 ΔE apart but appear on the same screens. The merge now requires the colors to never share a screenshot.
2. **Reruns lost drift records.** Settled drift samples had been moved out of their tokens, so a rerun could not rediscover them. Records are now kept and deduplicated.
3. **Script and validator disagreed on type levels.** The validator now checks each sample against the level size within the sample's own uncertainty.
4. **Radius fits read high.** Agents reported this; for example 12.67 → 13 for a 12pt button. This was replaced by the corner-area measurement.
5. **`measure_shape.py` crashed when run from the command line.** `isFull` was a NumPy bool, which JSON cannot serialize. Fixed.

## Still open

- **Spacing recall is 4 of 6.** No run has found 4pt (text stack gaps inside cards) or 32pt (section gaps). Agents measure container-to-container gaps but not text-to-text or label-to-section gaps. The skill has no detector for these.
- **Weight 700 cannot be told from 600.** This is a calibration limit.
- **Fonts are only calibrated for the Apple system stack.** Android and custom typefaces need their own calibration.
- **Preview renderer gaps that agents avoid by using evidence-only plates:**
  - the chip group uses a fixed 3-column grid;
  - the sheet specimen always draws a close button;
  - the input specimen adds a search icon;
  - `activeTreatment` has no color-only tint value.
- **Agents still write their own helper scripts** for:
  - tightening text boxes to the ink;
  - sampling text colors;
  - generating `extraction-evidence.md`.
