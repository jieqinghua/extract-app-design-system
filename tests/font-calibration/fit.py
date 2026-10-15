#!/usr/bin/env python3
"""Fit measure_text.py's FONT_MODELS and WEIGHT_MODELS from rendered calibration text.

usage: python tests/font-calibration/fit.py   (after node tests/font-calibration/render.mjs)
Prints the fitted constants and the resulting font-size and weight errors.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import measure_text  # noqa: E402


def linear_fit(xs: list[float], ys: list[float]) -> tuple[float, float]:
    a, b = np.polyfit(np.array(xs), np.array(ys), 1)
    return float(a), float(b)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-profile", type=Path, help="write the fitted models as a font profile for measure_text.py --font-profile")
    parser.add_argument("--family", default=os.environ.get("FONT_FAMILY", "-apple-system, PingFang SC"), help="label stored in the profile")
    args = parser.parse_args()
    out = HERE / "out"
    samples = json.loads((out / "samples.json").read_text(encoding="utf-8"))
    images: dict[str, np.ndarray] = {}
    rows = []
    for sample in samples:
        if sample["file"] not in images:
            images[sample["file"]] = np.asarray(Image.open(out / sample["file"]).convert("RGB"))
        box = sample["boxPx"]
        crop = images[sample["file"]][box["y"]:box["y"] + box["height"], box["x"]:box["x"] + box["width"]]
        cls = measure_text.glyph_class(sample["text"])
        ink = measure_text.measure_ink(crop, cjk=str(cls).startswith("cjk"))
        if ink is None or cls is None:
            continue
        rows.append({**sample, "cls": cls, "ink": ink, "sizePx": sample["size"] * sample["scale"]})

    font_models = {}
    by_class = defaultdict(list)
    for row in rows:
        by_class[row["cls"]].append(row)
    for cls, group in sorted(by_class.items()):
        font_models[cls] = linear_fit([r["sizePx"] for r in group], [r["ink"]["inkExtentPx"] for r in group])
    for cls in measure_text.FONT_MODELS:
        if cls not in font_models:
            base = cls.split("+")[0]
            font_models[cls] = font_models.get(base, measure_text.FONT_MODELS[cls])
            print(f"note: no calibration text for {cls}; reusing {base}")

    weight_models: dict[str, dict[int, float]] = {"cjk": {}, "latin": {}}
    ratios = defaultdict(list)
    for row in rows:
        if row["ink"]["strokePx"] and row["size"] >= 13:
            script = "cjk" if row["cls"].startswith("cjk") else "latin"
            ratios[(script, row["weight"])].append(row["ink"]["strokePx"] / row["sizePx"])
    for (script, weight), values in sorted(ratios.items()):
        weight_models[script][weight] = round(statistics.median(values), 4)
    # Weights the renderer drew identically to a lighter one carry no information.
    for script, table in weight_models.items():
        for weight in sorted(table, reverse=True):
            lighter = [w for w in table if w < weight]
            if lighter and abs(table[weight] - table[max(lighter)]) < 0.001:
                print(f"note: {script} {weight} renders like {max(lighter)}; dropped from the weight model")
                del table[weight]

    if args.write_profile:
        args.write_profile.write_text(json.dumps({
            "family": args.family,
            "fontModels": {cls: [round(a, 4), round(b, 3)] for cls, (a, b) in font_models.items()},
            "weightModels": {script: {str(w): r for w, r in table.items()} for script, table in weight_models.items()},
        }, indent=2) + "\n", encoding="utf-8")
        print(f"wrote font profile to {args.write_profile}")
    print("FONT_MODELS = {")
    for cls, (a, b) in font_models.items():
        print(f'    "{cls}": ({a:.4f}, {b:.3f}),')
    print("}")
    print("WEIGHT_MODELS =", json.dumps(weight_models))

    measure_text.FONT_MODELS.update(font_models)
    measure_text.WEIGHT_MODELS.update(weight_models)
    errors, weight_hits, weight_total = defaultdict(list), defaultdict(int), defaultdict(int)
    for row in rows:
        est = measure_text.estimate(row["ink"], row["text"], row["scale"])
        errors[row["cls"]].append(est["fontSizePt"] - row["size"])
        if row["size"] >= 13:
            key = ("cjk" if row["cls"].startswith("cjk") else "latin", row["weight"])
            weight_total[key] += 1
            expected = min(row["weight"], max(measure_text.WEIGHT_MODELS[key[0]]))
            weight_hits[key] += int(est.get("fontWeight") == expected)
    print("\nfont-size error (pt) by class: mean / max abs / share within 0.5pt")
    for cls, errs in sorted(errors.items()):
        within = sum(1 for e in errs if abs(e) <= 0.5) / len(errs)
        print(f"  {cls:10} n={len(errs):4}  {statistics.mean(errs):+.2f} / {max(abs(e) for e in errs):.2f} / {within:.0%}")
    print("\nweight accuracy (size >= 13)")
    for key in sorted(weight_total):
        print(f"  {key[0]:6} {key[1]}: {weight_hits[key]}/{weight_total[key]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
