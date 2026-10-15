# Font calibration

`scripts/measure_text.py` converts the ink height of a text run into a font size, and its stroke width into a weight. Both conversions depend on the typeface. These two scripts fit them for the Apple system stack (SF Pro + PingFang SC), which iOS screenshots use.

```bash
node tests/font-calibration/render.mjs            # renders calibration text at 2x and 3x (needs Chrome)
python3 tests/font-calibration/fit.py             # fits FONT_MODELS / WEIGHT_MODELS and prints the errors
```

Copy the printed constants into `scripts/measure_text.py`. The calibration strings are deliberately unrelated to the benchmark screens, so the model is never tuned on test answers.

Results with the current constants (sizes 10–34pt, weights 400–700, 2x and 3x):

| Glyph class | Font-size error within 0.5pt |
|---|---|
| CJK (with or without punctuation, digits) | 100% |
| Capitals, digits, ascenders | 100% |
| Lowercase with i/j dots | 99–100% |
| x-height lowercase, with or without descenders | 100% |

Weight accuracy at 13pt and up: Latin 100%, CJK 400/600 100%, CJK 500 82%.

Weights:

- **CJK**: PingFang SC has no Bold, so 700 renders as Semibold, both in this renderer and on iOS. The model reports CJK 600 as "600 or bolder".
- **Latin 700**: Chrome on macOS draws `-apple-system` 700 exactly like 600. The Latin 700 ratio is therefore the 600 value scaled by the 700/600 ratio from a second run:

  ```bash
  FONT_FAMILY='system-ui,"PingFang SC",sans-serif' node tests/font-calibration/render.mjs
  ```

  That run separates 700 (400–700: 384/384 each), but its size model is not used. `system-ui` loads the installed SF Pro files, whose metrics differ from the built-in system font in iOS screenshots.

Other typefaces (Roboto, Noto Sans CJK, a brand font) have different proportions. If the font is installed, calibrate it and pass the profile to `measure_text.py`:

```bash
FONT_FAMILY='Roboto,"Noto Sans CJK SC",sans-serif' node tests/font-calibration/render.mjs
python3 tests/font-calibration/fit.py --family "Roboto + Noto Sans CJK SC" --write-profile scripts/font_profiles/android.json
python3 scripts/measure_text.py package tokens.json --source-dir shots --font-profile scripts/font_profiles/android.json
```

Without a matching profile, record the font family as `unknown` and treat font sizes as low-confidence.
