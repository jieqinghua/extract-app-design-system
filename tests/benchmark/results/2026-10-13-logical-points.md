# Logical points and per-image scale (schema 0.5)

Change: `detect_scale.py` and `normalize_units.py` replace proportional scaling to 390px. Each image gets its own `pxPerPt`, taken from a device-width table and confirmed by the iOS home indicator.

Blind rerun of case 02 with one fresh agent, set up the same way as the [baseline](2026-10-13-baseline.md). It used about 214k tokens and took 12.7 minutes.

| Case 02 mixed devices | Baseline (0.4, px@390) | Schema 0.5 (pt) |
|---|---|---|
| **Overall** | **59.9** | **67.7** |
| Colors F1 | 1.00 | 1.00 |
| Spacing F1 | 0.60 | **0.80** (4/4 found values exact) |
| Rounded F1 | 0.55 | **0.91** (5/5 matched, all exact) |
| Typography F1 | 0.25 | 0.00 (see below) |
| Conflicts caused by scaling | 7 | 0 |
| Unit warning | yes | no |

## Scale detection

All five images were correct, and none needed user confirmation:

| Image | Detected px/pt | Truth | Method |
|---|---|---|---|
| 375@2x PNG | 2.000 | 2 | device table (confidence 0.75) |
| 390@3x PNG | 3.000 | 3 | device table + home indicator |
| 430@3x PNG | 3.000 | 3 | device table + home indicator |
| Android 1082px PNG | 2.630 | 2.626 | device table + home indicator |
| 393@3x resized to 828px JPEG | 2.104 | 2.107 | home indicator; rejected the 414@2x table match |

## What did not improve

- **Typography dropped to 0.** The agent recorded ink heights but left every `fontSize` as `unknown`, because the skill gives no rule for converting ink height to font size. That is honest, but it gives nothing usable. Item 3 (font metrics) addresses this.
- **Spacing recall is still 4/6.** 4pt and 32pt were missed again.
- **One off-grid value.** The sheet radius came out as 20.25. Normalization (item 2) would snap it to 20.
- **Gaps in the skill's tooling, reported by the agent:**
  - The agent wrote its own corner edge extractor. `fit_corner_radius` needs edge offsets but nothing produces them.
  - `sample_solid_color` fails on 1–2px hairlines.
  - The sheet specimen always draws a close button.
  - `measure_text_scale.py` medians are unstable for CJK text.
