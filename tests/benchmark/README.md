# Extraction benchmark

Measures how accurately the skill turns screenshots into a design system. Screens are rendered from a known spec (`design.json`), so every expected color, spacing, radius, and type value is known exactly.

The rules the benchmark checks are in [`references/measurement-rules.md`](../../references/measurement-rules.md).

## Cases

| Case | Screenshots | What it tests |
|---|---|---|
| `01-baseline` | 4 × 390pt @3x PNG | Control group: clean input, one device. System chrome and photos must be excluded. |
| `02-mixed-devices` | 375@2x, 390@3x, 430@3x, Android 412@2.625x, plus a 393@3x capture resized to 828px JPEG | Per-image scale detection. The same tokens must come out of every device. The 828px image collides with the real 414@2x device width. |
| `03-drift` | 4 × 390pt @3x PNG with deliberate slips | Near-identical primaries (ΔE 0.35 and 3.4), a 15 vs 16pt spacing slip, a 12 vs 13pt caption slip, and a pressed button (ΔE 9.5) that must stay separate. |

## Run

Requires Google Chrome and Node 18+ (no npm packages). Resizing and JPEG conversion use macOS `sips`.

```bash
node tests/benchmark/build.mjs                 # all cases, or pass case ids
```

This writes `out/<case>/screenshots/` (the only input an extractor may see), `out/<case>/truth.json` (ground truth including each image's real px-per-pt scale), and `out/<case>/html/`. `out/` is generated and ignored by git.

Run the skill on `out/<case>/screenshots/`, then score the package:

```bash
python3 tests/benchmark/score.py <package-dir> --case 02-mixed-devices --json report.json
```

`python3 tests/benchmark/score.py --case 03-drift --oracle` scores a perfect extraction, which checks the scorer itself.

## Scoring

- Tokens are matched **by value, not by name**, one-to-one, nearest first. Colors match within ΔE00 3.0; numbers within 0.75pt (so 15 and 16 are different tokens).
- Per category: precision, recall, F1, exact matches, and mean error (ΔE00 or pt). Typography also reports font-weight and line-height accuracy.
- Known non-tokens are not penalized: status bar and home indicator ink, and the scrim composite (`allowedExtraColors`).
- Case checks (03): the canonical value must be emitted exactly (ΔE ≤ 0.5, so an average fails), drift values must not become tokens, drift ≥ the record threshold must appear in `conflicts` or `inconsistencies`, and distinct values must appear as a token, variant, state, or conflict.
- `overall = 100 × (0.75 × mean F1 + 0.25 × check pass rate)`.
- Values are compared in pt. A package in another unit is still scored, with a unit warning.

## Adding a case

Add `cases/<id>.json` with `captures` (screen, profile, optional `overrides` of CSS variables, `resizeWidth`, `format`, `quality`) and `expect` (`drift`, `distinct`). Screens use only token variables from `design.json` for product styling; fixed px values are system chrome, icons, or control heights.
