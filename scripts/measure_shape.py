#!/usr/bin/env python3
"""Measure corner radii from the missing corner area, including antialiased pixels.

A rounded corner of radius r removes r² (1 - π/4) from the shape's bounding
box. Summing that missing area with fractional pixel coverage is far less
biased than fitting contour offsets that skip partly covered pixels, which
reads radii high.

The region must contain the whole shape plus a few pixels of background on
every side. Filled shapes and outline-only shapes (a 1px border on the same
color as the page) both work: each row is filled from the shape's outer
boundary inward. A corner covered by an image, a neighbour or a shadow gives a
wrong value; check `corners` and cite only clean ones.

usage:
  measure_shape.py radius <image> --region x,y,w,h --px-per-pt 3 [--corners tl,tr,bl,br]
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path
from typing import Any, Optional

CORNER_FACTOR = 1 - math.pi / 4


def _coverage(rgb, px_per_pt: float) -> Optional[Any]:
    """Coverage of the shape for a crop whose top-left pixel is background.

    The background comes from the crop's own top-left corner, which a rounded
    corner always leaves empty, so full-bleed shapes (sheets) work. Coverage is
    scaled by the contrast of the shape's own edge, not by the strongest pixel in
    the region (text inside a #F7F7F7 field would otherwise swamp the field).
    """
    import numpy as np
    background = np.median(rgb[:3, :3].reshape(-1, 3).astype(np.float32), axis=0)
    dist = np.abs(rgb.astype(np.float32) - background).max(axis=2)
    # Reference contrast: the peak within the shape's first point of edge (a 1pt border is
    # only 2px wide at 2x). Take the smaller of the two probes: one of them may run
    # straight from a thin border into content such as an image.
    band = max(2, int(round(px_per_pt)))
    edge_contrast = []
    for line in (dist[:, dist.shape[1] // 2], dist[dist.shape[0] // 2, :]):
        hits = np.flatnonzero(line >= 4)
        if hits.size and hits[0] + band < line.size:
            edge_contrast.append(float(line[hits[0]:hits[0] + band].max()))
    if not edge_contrast or min(edge_contrast) < 4:
        return None
    return np.clip(dist / min(edge_contrast), 0.0, 1.0)


def _filled(cov):
    """Fill each row from its first boundary pixel inward (outline shapes become solid)."""
    import numpy as np
    out = cov.copy()
    for row in out:
        hits = np.flatnonzero(row >= 0.5)
        if hits.size:
            row[hits[0] + 1:] = 1.0
    return out


def _edge(profile) -> Optional[float]:
    """Sub-pixel position where a 1-D coverage profile (outside -> inside) crosses into the shape."""
    import numpy as np
    hits = np.flatnonzero(profile >= 0.5)
    if hits.size == 0:
        return None
    i = int(hits[0])
    partial = float(profile[i - 1]) if i > 0 else 0.0
    # pixel i-1 is partly covered: the edge sits inside it
    return i - partial if partial > 0.02 else float(i)


def corner_radius(rgb, corner: str, px_per_pt: float = 3.0) -> Optional[dict[str, Any]]:
    """Radius in source pixels for one corner of a crop that contains the whole shape."""
    import numpy as np
    flip = {"tl": (False, False), "tr": (False, True), "bl": (True, False), "br": (True, True)}[corner]
    c = rgb[::-1] if flip[0] else rgb
    c = c[:, ::-1] if flip[1] else c
    c = _coverage(np.ascontiguousarray(c), px_per_pt)
    if c is None:
        return None
    filled = _filled(c)
    rows = np.flatnonzero(filled.max(axis=1) >= 0.5)
    cols = np.flatnonzero(filled.max(axis=0) >= 0.5)
    if rows.size < 4 or cols.size < 4:
        return None
    height, width = rows[-1] - rows[0] + 1, cols[-1] - cols[0] + 1
    mid_row, mid_col = rows[0] + height // 2, cols[0] + width // 2
    left = _edge(filled[mid_row])          # straight left edge, measured at mid-height
    top = _edge(filled[:, mid_col])        # straight top edge, measured at mid-width
    if left is None or top is None:
        return None
    n = int(min(height, width) // 2)
    x0, y0 = int(math.floor(left)), int(math.floor(top))
    square = filled[y0:y0 + n, x0:x0 + n]
    if square.shape != (n, n):
        return None
    outside = float((1.0 - square).sum())
    strip_left, strip_top = (left - x0) * n, (top - y0) * n
    missing = outside - strip_left - strip_top + (left - x0) * (top - y0)
    radius = math.sqrt(max(missing, 0.0) / CORNER_FACTOR)
    return {"radiusPx": round(radius, 2), "maxRadiusPx": round(min(height, width) / 2, 2), "missingAreaPx": round(missing, 2)}


def measure_radius(image_path: Path, region: dict[str, float], px_per_pt: float, corners: tuple[str, ...] = ("tl", "tr", "bl", "br")) -> dict[str, Any]:
    from PIL import Image
    import numpy as np
    with Image.open(image_path) as image:
        rgb = np.asarray(image.convert("RGB"))
    x0, y0 = max(0, int(region["x"])), max(0, int(region["y"]))
    x1 = min(rgb.shape[1], int(round(region["x"] + region["width"])))
    y1 = min(rgb.shape[0], int(round(region["y"] + region["height"])))
    crop = rgb[y0:y1, x0:x1]
    results = {}
    for corner in corners:
        result = corner_radius(crop, corner, px_per_pt)
        if result:
            results[corner] = {**result, "radiusPt": round(result["radiusPx"] / px_per_pt, 2)}
    if not results:
        return {"radiusPt": None, "note": "shape edges not found; include background on every side of the region"}
    values = [r["radiusPt"] for r in results.values()]
    max_pt = min(r["maxRadiusPx"] for r in results.values()) / px_per_pt
    radius = statistics.median(values)
    lossy = image_path.suffix.lower() in {".jpg", ".jpeg", ".webp"} or px_per_pt % 1
    return {
        "radiusPt": round(radius, 2),
        "uncertaintyPt": round(max(0.25, (statistics.pstdev(values) if len(values) > 1 else 0) + (1.0 if lossy else 0.5) / px_per_pt), 2),
        "controlHeightPt": round(2 * max_pt, 2),
        "isFull": bool(radius >= max_pt - 0.5),
        "corners": results,
        "method": "corner-area (antialias-weighted)",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    radius = sub.add_parser("radius")
    radius.add_argument("image", type=Path)
    radius.add_argument("--region", required=True, help="source-pixel x,y,width,height around the whole shape, with background margin")
    radius.add_argument("--px-per-pt", type=float, required=True)
    radius.add_argument("--corners", default="tl,tr,bl,br", help="clean corners to use, e.g. bl,br when the top corners hold an image")
    args = parser.parse_args()
    x, y, w, h = (float(v) for v in args.region.split(","))
    corners = tuple(c.strip() for c in args.corners.split(",") if c.strip())
    print(json.dumps(measure_radius(args.image, {"x": x, "y": y, "width": w, "height": h}, args.px_per_pt, corners), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
