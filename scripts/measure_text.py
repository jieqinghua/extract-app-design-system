#!/usr/bin/env python3
"""Estimate font size, line height and weight of tight single-style text runs.

Ink height is not a font size, and the ratio between them depends on which
glyphs are in the run: CJK characters fill ~0.93em, capitals and digits ~0.71em,
lowercase without ascenders only ~0.53em, and descenders add more. The model
below was fitted on text rendered at known sizes with the Apple system stack
(SF Pro + PingFang SC); see tests/font-calibration/. The strings used for
fitting are unrelated to any test screen.

Measurement uses a row projection of the whole run (not connected components,
which split CJK strokes into fragments):

- ink extent: first to last row whose strongest pixel exceeds 15% of the run's
  contrast, with fractional coverage at both ends;
- font size: (ink extent - b) / a, with (a, b) chosen by the run's glyph class;
- line height: median pitch between line bands when the run has two or more lines;
- weight: stroke width (40th percentile of antialias-weighted horizontal runs)
  / font size, mapped to the nearest calibrated weight. Always `inferred`. CJK
  tops out at 600 ("600 or bolder"): PingFang SC has no Bold.

Batch mode reads a design-tokens.json (schema 0.5), measures every included
`subject: text` observation using its source image and the image's pxPerPt,
and writes the result to `observation.text.metrics`.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Optional

CJK = re.compile("[\\u3000-\\u303f\\u3400-\\u4dbf\\u4e00-\\u9fff\\uf900-\\ufaff\\uff00-\\uffef]")
ASCENDER_LOWER = set("bdfhklt")
DOTTED_LOWER = set("ij")  # the dot rises above the x-height
DESCENDER = set("gjpqy")
X_LOWER = set("acemnorsuvwxz")

# ink_px = a * font_px + b, fitted per glyph class (tests/font-calibration/fit.py).
FONT_MODELS: dict[str, tuple[float, float]] = {
    "cjk": (0.9340, -0.161),
    "cjk+desc": (1.0406, -0.210),
    "cap": (0.7421, -0.067),
    "cap+desc": (0.9368, -0.089),
    "dot": (0.7381, -0.179),
    "dot+desc": (0.9366, -0.210),
    "x": (0.5450, -0.077),
    "x+desc": (0.7363, -0.100),
}
# stroke width / font size by weight (tests/font-calibration/fit.py).
# CJK: PingFang SC has no Bold, so 600 is the heaviest weight that exists ("600 or bolder").
# Latin 700: Chrome draws -apple-system 700 like 600, so its ratio is the 600 value scaled by
# the 700/600 ratio measured with system-ui (0.1428 / 0.1235).
WEIGHT_MODELS: dict[str, dict[int, float]] = {
    "cjk": {400: 0.0717, 500: 0.0942, 600: 0.1047},
    "latin": {400: 0.0810, 500: 0.1074, 600: 0.1153, 700: 0.1333},
}


def glyph_class(text: str) -> Optional[str]:
    """Which calibrated model fits the tallest and lowest glyphs of the run."""
    letters = [ch for ch in text if not ch.isspace()]
    if not letters:
        return None
    desc = any(ch in DESCENDER for ch in letters)
    if any(CJK.match(ch) for ch in letters):
        top = "cjk"
    elif any(ch.isupper() or ch.isdigit() or ch in ASCENDER_LOWER for ch in letters):
        top = "cap"  # capitals, digits and ascenders share one height in SF Pro (~0.74em)
    elif any(ch in DOTTED_LOWER for ch in letters):
        top = "dot"
    elif any(ch in X_LOWER or ch in DESCENDER for ch in letters):
        top = "x"
    else:
        return None
    return f"{top}+desc" if desc else top


def _contrast(rgb):
    import numpy as np
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    background = np.median(border, axis=0)
    return np.abs(rgb.astype(np.float32) - background).max(axis=2)


def measure_ink(rgb, cjk: bool = False) -> Optional[dict[str, Any]]:
    """Row-projection metrics of one text run crop (H x W x 3, source pixels).

    With `cjk`, narrow glyphs (CJK punctuation such as ，。 that sits below the
    character body, and embedded digits) are ignored when finding each line's
    top and bottom, so they do not inflate the font-size estimate.
    """
    import numpy as np
    contrast = _contrast(rgb)
    full = float(np.percentile(contrast, 99.5))
    if full < 30:
        return None
    row_max = contrast.max(axis=1)
    inked = np.flatnonzero(row_max >= 0.15 * full)
    if inked.size == 0:
        return None
    # bands: groups of inked rows. A gap shorter than a quarter of the tallest group is
    # inside a glyph (the dot of i/j, the strokes of 二), not between lines.
    groups, start, prev = [], inked[0], inked[0]
    for row in inked[1:]:
        if row - prev > 1:
            groups.append([start, prev])
            start = row
        prev = row
    groups.append([start, prev])
    tall = max(b - a + 1 for a, b in groups)
    bands = [groups[0]]
    for a, b in groups[1:]:
        if a - bands[-1][1] - 1 < 0.25 * tall:
            bands[-1][1] = b
        else:
            bands.append([a, b])
    tall = max(b - a + 1 for a, b in bands)
    bands = [(a, b) for a, b in bands if b - a + 1 >= 0.4 * tall]  # drop stray specks

    def extent(top: int, bottom: int) -> float:
        profile = row_max
        if cjk:
            cols = (contrast[top:bottom + 1] >= 0.15 * full).any(axis=0)
            edges = np.flatnonzero(np.diff(np.concatenate([[0], cols.astype(np.int8), [0]])))
            wide = [(s, e) for s, e in zip(edges[::2], edges[1::2]) if e - s >= 0.35 * (bottom - top + 1)]
            if wide:
                keep = np.zeros(contrast.shape[1], dtype=bool)
                for s, e in wide:
                    keep[s:e] = True
                profile = np.zeros_like(row_max)
                profile[top:bottom + 1] = contrast[top:bottom + 1][:, keep].max(axis=1)
                rows = np.flatnonzero(profile >= 0.15 * full)
                top, bottom = int(rows[0]), int(rows[-1])
        cov_top = min(1.0, profile[top] / full)
        cov_bottom = min(1.0, profile[bottom] / full)
        return (bottom - top - 1) + cov_top + cov_bottom if bottom > top else cov_top

    extents = [extent(a, b) for a, b in bands]
    coverage = np.clip(contrast / full, 0, 1)
    runs: list[float] = []
    for top, bottom in bands:
        h = bottom - top + 1
        for row in range(top + int(h * 0.2), bottom - int(h * 0.2) + 1):
            line = coverage[row]
            edges = np.flatnonzero(np.diff(np.concatenate([[0], (line >= 0.5).astype(np.int8), [0]])))
            # antialias-weighted run width: coverage summed over the run and one pixel either side
            runs += [float(line[max(0, s - 1):min(len(line), e + 1)].sum()) for s, e in zip(edges[::2], edges[1::2])]
    pitch = None
    if len(bands) >= 2:
        tops = [a for a, _ in bands]
        bottoms = [b for _, b in bands]
        diffs = [t2 - t1 for t1, t2 in zip(tops, tops[1:])] + [b2 - b1 for b1, b2 in zip(bottoms, bottoms[1:])]
        pitch = float(statistics.median(diffs))
    return {
        "lines": len(bands),
        "inkExtentPx": round(float(statistics.median(extents)), 3),
        "strokePx": float(np.percentile(runs, 40)) if runs else None,
        "linePitchPx": pitch,
    }


def estimate(ink: dict[str, Any], text: str, px_per_pt: float, edge_uncertainty_px: float = 0.5) -> dict[str, Any]:
    """Turn ink metrics into font size / line height / weight estimates in pt."""
    cls = glyph_class(text)
    out: dict[str, Any] = {"glyphClass": cls, "lines": ink["lines"], "inkHeightPt": round(ink["inkExtentPx"] / px_per_pt, 2)}
    if cls is None:
        out["fontSizePt"] = None
        out["note"] = "no recognisable glyphs in text; cannot convert ink height to font size"
        return out
    a, b = FONT_MODELS[cls]
    size_px = (ink["inkExtentPx"] - b) / a
    out["fontSizePt"] = round(size_px / px_per_pt, 2)
    uncertainty = max(0.5, edge_uncertainty_px / a / px_per_pt)
    if cls.startswith("cjk"):
        # The tallest of only two or three characters varies more than calibration runs.
        glyphs = len(CJK.findall(text))
        uncertainty = max(uncertainty, 1.0 if glyphs <= 2 else 0.75 if glyphs == 3 else 0.5)
    out["fontSizeUncertaintyPt"] = round(uncertainty, 2)
    if ink["linePitchPx"]:
        out["lineHeightPt"] = round(ink["linePitchPx"] / px_per_pt, 2)
        out["lineHeightUncertaintyPt"] = round(1 / px_per_pt, 2)
    if ink["strokePx"] and size_px > 0:
        ratio = ink["strokePx"] / size_px
        table = WEIGHT_MODELS["cjk" if cls.startswith("cjk") else "latin"]
        out["strokeRatio"] = round(ratio, 4)
        out["fontWeight"] = min(table, key=lambda w: abs(table[w] - ratio))
        if out["fontWeight"] == max(table):
            out["fontWeightNote"] = f"{max(table)} or bolder"
    out["method"] = "font-metric ink-height (Apple system fonts)"
    return out


def load_font_profile(path: Path) -> str:
    """Replace the built-in Apple models with a profile written by tests/font-calibration/fit.py."""
    profile = json.loads(Path(path).read_text(encoding="utf-8"))
    FONT_MODELS.update({cls: tuple(model) for cls, model in profile["fontModels"].items()})
    for script, table in profile.get("weightModels", {}).items():
        WEIGHT_MODELS[script] = {int(weight): float(ratio) for weight, ratio in table.items()}
    return str(profile.get("family", path))


def measure_region(image_path: Path, region: dict[str, float], text: str, px_per_pt: float) -> dict[str, Any]:
    from PIL import Image
    import numpy as np
    with Image.open(image_path) as image:
        rgb = np.asarray(image.convert("RGB"))
    x0, y0 = max(0, int(region["x"])), max(0, int(region["y"]))
    x1 = min(rgb.shape[1], int(round(region["x"] + region["width"])))
    y1 = min(rgb.shape[0], int(round(region["y"] + region["height"])))
    pad = 2  # background ring around the run
    crop = rgb[max(0, y0 - pad):y1 + pad, max(0, x0 - pad):x1 + pad]
    ink = measure_ink(crop, cjk=str(glyph_class(text)).startswith("cjk"))
    if ink is None:
        return {"fontSizePt": None, "note": "no ink found in region"}
    lossy = image_path.suffix.lower() in {".jpg", ".jpeg", ".webp"}
    result = estimate(ink, text, px_per_pt, edge_uncertainty_px=1.0 if lossy or px_per_pt % 1 else 0.5)
    result.update(ink_box_and_color(crop, max(0, x0 - pad), max(0, y0 - pad), lossy))
    return result


def ink_box_and_color(crop, offset_x: int, offset_y: int, lossy: bool) -> dict[str, Any]:
    """Tight ink bounds (source px) and the text color from fully covered stroke cores."""
    import numpy as np
    contrast = _contrast(crop)
    full = float(np.percentile(contrast, 99.5))
    rows = np.flatnonzero(contrast.max(axis=1) >= 0.15 * full)
    cols = np.flatnonzero(contrast.max(axis=0) >= 0.15 * full)
    out: dict[str, Any] = {}
    if rows.size and cols.size:
        out["inkBoundsPx"] = {"x": int(offset_x + cols[0]), "y": int(offset_y + rows[0]),
                              "width": int(cols[-1] - cols[0] + 1), "height": int(rows[-1] - rows[0] + 1)}
    core = crop[contrast >= 0.9 * full]
    if core.shape[0] >= 6:
        median = np.median(core.reshape(-1, 3), axis=0).round().astype(int)
        out["textColor"] = "#" + "".join(f"{int(c):02X}" for c in median)
        out["textColorSamplePx"] = int(core.shape[0])
        if lossy:
            out["textColorNote"] = "lossy capture: stroke color may be shifted by compression"
    return out


def measure_package(tokens: dict, source_dir: Path) -> list[str]:
    """Write text.metrics onto every included text observation. Returns problems."""
    source = tokens.get("source", {})
    viewports = {v.get("file"): v for v in source.get("normalization", {}).get("viewports", [])}
    problems = []
    for observation in source.get("observations", []):
        if not (isinstance(observation, dict) and observation.get("included") and observation.get("subject") == "text"):
            continue
        text = observation.get("text", {})
        content = text.get("content") if isinstance(text, dict) else None
        viewport = viewports.get(observation.get("file"), {})
        raw = observation.get("rawBoundsPx")
        if not content or not viewport.get("pxPerPt") or not isinstance(raw, dict):
            problems.append(f"{observation.get('id')}: needs text.content, rawBoundsPx and a resolved pxPerPt")
            continue
        metrics = measure_region(source_dir / observation["file"], raw, content, float(viewport["pxPerPt"]))
        text["metrics"] = metrics
        if metrics.get("fontSizePt") is None:
            problems.append(f"{observation.get('id')}: {metrics.get('note')}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    one = sub.add_parser("region", help="measure one region")
    one.add_argument("image", type=Path)
    one.add_argument("--region", required=True, help="source-pixel x,y,width,height")
    one.add_argument("--text", required=True, help="the visible characters of the run")
    one.add_argument("--px-per-pt", type=float, required=True)
    one.add_argument("--font-profile", type=Path, help="calibration profile for a non-Apple typeface")
    batch = sub.add_parser("package", help="measure every text observation in design-tokens.json")
    batch.add_argument("tokens", type=Path)
    batch.add_argument("--source-dir", type=Path, required=True)
    batch.add_argument("--output", type=Path)
    batch.add_argument("--font-profile", type=Path, help="calibration profile for a non-Apple typeface")
    args = parser.parse_args()
    if args.font_profile:
        family = load_font_profile(args.font_profile)
        print(f"using font profile: {family}", file=sys.stderr)
    if args.mode == "region":
        x, y, w, h = (float(part) for part in args.region.split(","))
        print(json.dumps(measure_region(args.image, {"x": x, "y": y, "width": w, "height": h}, args.text, args.px_per_pt), ensure_ascii=False))
        return 0
    tokens = json.loads(args.tokens.read_text(encoding="utf-8"))
    problems = measure_package(tokens, args.source_dir)
    (args.output or args.tokens).write_text(json.dumps(tokens, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for problem in problems:
        print(f"needs attention: {problem}", file=sys.stderr)
    return 2 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
