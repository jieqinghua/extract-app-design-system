#!/usr/bin/env python3
"""Detect each screenshot's scale in source pixels per logical point (pt / dp / CSS px).

Screenshots from different devices share logical-point tokens, not pixel widths:
a 16pt margin is 48px on a 390pt @3x phone and 32px on a 375pt @2x phone. This
script estimates `pxPerPt` per image from two kinds of evidence:

1. device table - the App viewport width matches a known device width;
2. home indicator - the iOS home indicator is 134pt wide on every Face ID iPhone.

Fitting lengths to whole points was tried and rejected: any integer scale makes
every length a whole multiple, so it cannot tell 2x from a resized 2.1x capture.

A table match is only a candidate: resized captures collide with real devices
(a 393pt @3x capture resized to 828px looks like a 414pt @2x phone). An anchor
overrides the table when they disagree. When evidence is weak or ambiguous the
result says `needsConfirmation` and the agent asks the user once.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Optional

try:
    from .inspect_sources import image_size as source_image_size
except ImportError:
    from inspect_sources import image_size as source_image_size

# Portrait App-viewport pixel width -> (logical width, px per pt, platform).
DEVICE_TABLE: dict[int, list[tuple[float, float, str]]] = {
    640: [(320, 2, "iOS")],
    720: [(360, 2, "Android")],
    750: [(375, 2, "iOS")],
    828: [(414, 2, "iOS")],
    1080: [(375, 2.88, "iOS"), (360, 3, "Android"), (411.43, 2.625, "Android"), (392.73, 2.75, "Android")],
    1125: [(375, 3, "iOS")],
    1170: [(390, 3, "iOS")],
    1179: [(393, 3, "iOS")],
    1206: [(402, 3, "iOS")],
    1242: [(414, 3, "iOS")],
    1284: [(428, 3, "iOS")],
    1290: [(430, 3, "iOS")],
    1320: [(440, 3, "iOS")],
    1440: [(360, 4, "Android"), (411.43, 3.5, "Android")],
}
TABLE_TOLERANCE = 0.003          # relative width tolerance (1080 vs 1082)
ANCHOR_AGREEMENT = 0.012         # table and anchor agree within 1.2%
HOME_INDICATOR_PT = 134.0
COMMON_WIDTHS_PT = (320, 360, 375, 390, 393, 402, 411.43, 412, 414, 428, 430, 440)


def table_candidates(viewport_width_px: float) -> list[dict[str, Any]]:
    out = []
    for width, entries in DEVICE_TABLE.items():
        if abs(viewport_width_px - width) <= max(2.0, width * TABLE_TOLERANCE):
            for logical, px_per_pt, platform in entries:
                out.append({"pxPerPt": viewport_width_px / logical, "logicalWidthPt": logical,
                            "source": "device-table", "device": f"{logical:g}pt @{px_per_pt:g}x {platform}"})
    return out


def _load_rgb(image_path: Path, viewport: dict[str, float]):
    from PIL import Image
    import numpy as np
    image = Image.open(image_path).convert("RGB")
    x, y = int(round(viewport["x"])), int(round(viewport["y"]))
    w, h = int(round(viewport["width"])), int(round(viewport["height"]))
    rgb = np.asarray(image.crop((x, y, x + w, y + h)), dtype=np.int16)
    return rgb


def find_home_indicator(rgb) -> Optional[dict[str, Any]]:
    """Find a centered, thin, high-contrast pill in the bottom 4% of the viewport."""
    import numpy as np
    height, width, _ = rgb.shape
    band_top = int(height * 0.96)
    band = rgb[band_top:]
    gray = band.mean(axis=2)
    background = float(np.median(gray))
    mask = np.abs(gray - background) > 60
    rows = []
    for row_index in range(mask.shape[0]):
        row = mask[row_index]
        if not row.any():
            continue
        # longest run in this row
        best_len, best_start, run_len, run_start = 0, 0, 0, 0
        for col in range(width):
            if row[col]:
                if run_len == 0:
                    run_start = col
                run_len += 1
                if run_len > best_len:
                    best_len, best_start = run_len, run_start
            else:
                run_len = 0
        center = best_start + best_len / 2
        if 0.25 * width <= best_len <= 0.45 * width and abs(center - width / 2) <= 0.03 * width:
            rows.append((row_index, best_len))
    if not rows:
        return None
    # one contiguous block of rows
    rows.sort()
    blocks, current = [], [rows[0]]
    for item in rows[1:]:
        if item[0] == current[-1][0] + 1:
            current.append(item)
        else:
            blocks.append(current)
            current = [item]
    blocks.append(current)
    block = max(blocks, key=len)
    thickness = len(block)
    length = max(length for _, length in block)
    ratio = thickness / length
    if not 0.015 <= ratio <= 0.07:
        return None
    return {"widthPx": length, "thicknessPx": thickness, "pxPerPt": length / HOME_INDICATOR_PT,
            "yPx": band_top + block[0][0], "source": "home-indicator"}


def detect_scale(image_path: Path, viewport: Optional[dict[str, float]] = None, image_size: Optional[tuple[int, int]] = None) -> dict[str, Any]:
    """Return the chosen scale and the evidence behind it for one screenshot."""
    if viewport is None:
        if image_size is None:
            image_size = source_image_size(image_path)
        if image_size is None:
            raise ValueError(f"cannot read image size: {image_path}")
        viewport = {"x": 0, "y": 0, "width": image_size[0], "height": image_size[1]}
    width_px = float(viewport["width"])
    candidates = table_candidates(width_px)
    anchor = None
    notes: list[str] = []
    try:
        anchor = find_home_indicator(_load_rgb(image_path, viewport))
    except ImportError:
        notes.append("Pillow/NumPy unavailable: only the device table was used")

    chosen: Optional[dict[str, Any]] = None
    method, confidence, needs_confirmation = "unresolved", 0.0, True
    if anchor:
        agreeing = [c for c in candidates if abs(c["pxPerPt"] - anchor["pxPerPt"]) / anchor["pxPerPt"] <= ANCHOR_AGREEMENT]
        if agreeing:
            chosen = min(agreeing, key=lambda c: abs(c["pxPerPt"] - anchor["pxPerPt"]))
            method, confidence, needs_confirmation = "device-table+home-indicator", 0.97, False
        else:
            chosen = {"pxPerPt": anchor["pxPerPt"], "logicalWidthPt": width_px / anchor["pxPerPt"], "source": "home-indicator"}
            method, confidence, needs_confirmation = "home-indicator", 0.85, False
            if candidates:
                notes.append(f"pixel width matches {', '.join(c['device'] for c in candidates)} but the home indicator "
                             f"gives {anchor['pxPerPt']:.3f} px/pt; the image was probably resized")
    elif len(candidates) == 1:
        chosen = candidates[0]
        method, confidence, needs_confirmation = "device-table", 0.75, False
        notes.append("no anchor visible; a resized capture could also have this width")
    elif candidates:
        method = "ambiguous-device-table"
        notes.append(f"pixel width matches several devices: {', '.join(c['device'] for c in candidates)}; ask which device")
    else:
        notes.append("no device-table match and no anchor; ask which device took the screenshot")
    if chosen is None:
        options = candidates or [
            {"pxPerPt": width_px / w, "logicalWidthPt": w, "source": "common-width"} for w in COMMON_WIDTHS_PT
        ]
        candidates = options

    px_per_pt = chosen["pxPerPt"] if chosen else None
    return {
        "file": image_path.name,
        "viewportPx": {key: viewport[key] for key in ("x", "y", "width", "height")},
        "pxPerPt": round(px_per_pt, 6) if px_per_pt else None,
        "logicalWidthPt": round(width_px / px_per_pt, 2) if px_per_pt else None,
        "method": method,
        "confidence": confidence,
        "needsConfirmation": needs_confirmation,
        "candidates": candidates,
        "anchor": anchor,
        "notes": notes,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("images", nargs="+", type=Path, help="screenshot files or a directory")
    parser.add_argument("--output", type=Path, help="write results as JSON")
    args = parser.parse_args()
    files: list[Path] = []
    for item in args.images:
        files.extend(sorted(p for p in item.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}) if item.is_dir() else [item])
    results = [detect_scale(path) for path in files]
    for result in results:
        flag = "  ASK USER" if result["needsConfirmation"] else ""
        scale = f"{result['pxPerPt']:.4f} px/pt -> {result['logicalWidthPt']}pt wide" if result["pxPerPt"] else "unresolved"
        print(f"{result['file']}: {scale}  [{result['method']}, confidence {result['confidence']}]{flag}")
        for note in result["notes"]:
            print(f"    {note}")
    if args.output:
        args.output.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
