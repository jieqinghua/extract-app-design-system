# Decimal normalization (normalize_values.py)

Change: spacing and radius tokens carry a `measured` and a `normalized` layer. A value snaps to a tidier number only inside its own uncertainty interval, in priority order: multiple of 4, multiple of 2, integer, half point. Pill and circle radii become `full` when the control height is known. Samples that form several values are refused, and same-value tokens are reported as merge candidates.

Blind reruns with one fresh agent per case, set up like the earlier runs. Each used about 230–270k tokens and took 14–17 minutes.

| | Case 02 before → after | Case 03 before → after |
|---|---|---|
| **Overall** | 67.7 → **93.1** | 79.2 → **73.0** |
| Colors F1 | 1.00 → 1.00 | 1.00 → 1.00 |
| Spacing F1 | 0.80 → 0.80 | 0.67 → **0.80** |
| Rounded F1 | 0.91 → **1.00** | 0.83 → **1.00** (exact 1/5 → 5/5) |
| Typography F1 | 0.00 → 0.92 | 0.63 → 0.00 |
| Drift checks | — | 9/11 → 9/11 |

## What normalization fixed

- Every spacing and radius value that matched the truth is now exact in both cases. The baseline in case 03 had 8.25, 8.5, 12.75, 16.5, and 20.5.
- The off-grid radius 20.25 is gone.
- Both runs used the new `full` rule for pills and circles.
- Both runs acted on the merge candidates. They merged same-role insets and gave a reason for every pair they kept apart.

## What the scores do not show

- **Typography swings with the agent, not the skill.** Neither run had a rule for converting ink height to font size.
  - The case 02 agent assumed a ratio of 0.92 and rounded, which happened to land on the truth: 0.92 F1.
  - The case 03 agent left every `fontSize` unknown: 0 F1.
  
  The overall scores therefore move for reasons unrelated to this change. Item 3 (font metrics) must make this deterministic.
- **Spacing recall is still 4 of 6.** No run has found 4pt (stacked text gaps) or 32pt (section gaps). This is a detection gap, not a normalization one.
- **Case 03 drift handling is unchanged.** The 15 vs 16pt inset and the button colors became conflicts with no canonical value. The 12 vs 13pt caption drift is invisible while font sizes are unknown. Item 4 addresses this.

## Bug found by a blind run, fixed

`normalize_token` compared the sample spread with `> 1pt`. Samples exactly 1pt apart (15 and 16) were therefore snapped to one value, even though `cluster()` treats them as two. The check now uses `cluster()` directly, and a regression test covers it.

## Tooling gaps reported again

- No generator for `design-tokens.css` or `extraction-evidence.md`.
- `measure_text_scale.py` fails on CJK text: strokes split into fragments, and full-height glyphs are filtered out.
- The sheet specimen hard-codes a close button.
- The chip-group specimen uses a fixed 3-column grid.
- `activeTreatment` has no value for a color-only tint.
