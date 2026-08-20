#!/usr/bin/env python3
"""Fast local glyph-height measurement for grouping screenshot typography.

This is deliberately a measurement aid, not OCR: callers provide a text-only
region and the script returns connected ink-component heights in px@390.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image


def parse_region(value: str) -> tuple[int, int, int, int]:
    parts = [int(part.strip()) for part in value.split(",")]
    if len(parts) != 4 or parts[2] <= 0 or parts[3] <= 0:
        raise ValueError("region must be x,y,width,height")
    return tuple(parts)  # type: ignore[return-value]


def component_heights(mask: np.ndarray) -> list[dict[str, int]]:
    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    output = []
    for y, x in zip(*np.where(mask & ~seen)):
        if seen[y, x]:
            continue
        queue = deque([(int(x), int(y))]); seen[y, x] = True; points = []
        while queue:
            px, py = queue.popleft(); points.append((px, py))
            for nx, ny in ((px - 1, py), (px + 1, py), (px, py - 1), (px, py + 1)):
                if 0 <= nx < width and 0 <= ny < height and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True; queue.append((nx, ny))
        xs = [point[0] for point in points]; ys = [point[1] for point in points]
        box = {"x": min(xs), "y": min(ys), "width": max(xs) - min(xs) + 1, "height": max(ys) - min(ys) + 1, "pixels": len(points)}
        if box["pixels"] >= 8 and box["height"] >= 6:
            output.append(box)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--region", required=True, help="source-pixel x,y,width,height")
    parser.add_argument("--ink", choices=("dark", "light"), default="dark")
    parser.add_argument("--threshold", type=int, default=150)
    parser.add_argument("--viewport-width", type=float, default=1170)
    args = parser.parse_args()
    x, y, width, height = parse_region(args.region)
    pixels = np.asarray(Image.open(args.image).convert("RGB"))[y:y + height, x:x + width]
    luminance = pixels[..., 0] * .2126 + pixels[..., 1] * .7152 + pixels[..., 2] * .0722
    mask = luminance < args.threshold if args.ink == "dark" else luminance > args.threshold
    components = component_heights(mask)
    heights = [item["height"] for item in components if item["height"] <= height * .9]
    scale = 390 / args.viewport_width
    output = {
        "regionRawPx": {"x": x, "y": y, "width": width, "height": height},
        "componentCount": len(components),
        "medianGlyphHeightRawPx": round(statistics.median(heights), 2) if heights else None,
        "medianGlyphHeightPx390": round(statistics.median(heights) * scale, 2) if heights else None,
        "components": components,
        "method": "local-connected-ink-height",
    }
    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
