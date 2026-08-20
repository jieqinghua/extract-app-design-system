#!/usr/bin/env python3
"""Find large connected flat-color regions and estimate their corner contours."""

from __future__ import annotations

import argparse
import json
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image


def connected_regions(image_path: Path, color: str, tolerance: int = 2, min_pixels: int = 100) -> list[dict]:
    rgb = np.array([int(color[index:index + 2], 16) for index in (1, 3, 5)])
    pixels = np.asarray(Image.open(image_path).convert("RGB"), dtype=np.int16)
    mask = np.max(np.abs(pixels - rgb), axis=2) <= tolerance
    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    results = []
    for start_y, start_x in zip(*np.where(mask & ~seen)):
        if seen[start_y, start_x]:
            continue
        queue = deque([(int(start_x), int(start_y))])
        seen[start_y, start_x] = True
        points = []
        while queue:
            x, y = queue.popleft(); points.append((x, y))
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if 0 <= nx < width and 0 <= ny < height and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True; queue.append((nx, ny))
        if len(points) < min_pixels:
            continue
        xs = [point[0] for point in points]; ys = [point[1] for point in points]
        left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
        crop = mask[top:bottom + 1, left:right + 1]
        scan_count = min(96, crop.shape[0])
        top_left = []
        for row in range(scan_count):
            occupied = np.where(crop[row])[0]
            top_left.append(float(occupied[0])) if occupied.size else None
        results.append({
            "color": color.upper(), "pixelCount": len(points),
            "rawBoundsPx": {"x": left, "y": top, "width": right - left + 1, "height": bottom - top + 1},
            "topLeftEdgeOffsetsPx": top_left,
        })
    return sorted(results, key=lambda item: item["pixelCount"], reverse=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--color", action="append", required=True)
    parser.add_argument("--tolerance", type=int, default=2)
    parser.add_argument("--min-pixels", type=int, default=100)
    args = parser.parse_args()
    output = {color.upper(): connected_regions(args.image, color, args.tolerance, args.min_pixels) for color in args.color}
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
