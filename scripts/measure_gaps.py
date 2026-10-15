#!/usr/bin/env python3
"""Measure padding inside containers and gaps between stacked blocks.

`inset` finds a container (button, chip, field, card) inside the region and the
bounding box of its content, then reports the four paddings in points. When the
content is a single text run, pass `--text`: horizontal paddings are corrected
for the glyphs' side bearings (ink starts ~0.04-0.08em inside the text box),
which turns 32.7 back into 32. Vertical padding next to text is reported but
flagged: the text's line box is invisible, so ink-to-edge distance includes
half-leading and is not a layout value.

`stack` finds content blocks on a flat background and reports the gaps between
them along one axis. Gaps between non-text blocks (cards, buttons, icons) are
layout values; gaps that touch text are ink gaps and are flagged the same way.

usage:
  measure_gaps.py inset <image> --region x,y,w,h --px-per-pt 3 [--text "提交"]
  measure_gaps.py stack <image> --region x,y,w,h --px-per-pt 3 [--axis y]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Optional

try:
    from .measure_text import CJK, estimate, measure_ink
except ImportError:
    from measure_text import CJK, estimate, measure_ink

# Median side bearing per side, in em, by the glyph at that end (tests/font-calibration/out).
SIDE_BEARING_EM = {"cjk": (0.044, 0.056), "upper": (0.062, 0.083), "digit": (0.042, 0.050), "lower": (0.039, 0.056)}
TRAILING_PUNCTUATION = set("，。、；：！？,.;:!?）)」』】")


def _kind(ch: str) -> str:
    if CJK.match(ch):
        return "cjk"
    if ch.isdigit():
        return "digit"
    return "upper" if ch.isupper() else "lower"


def _load(image_path: Path, region: dict[str, float]):
    from PIL import Image
    import numpy as np
    with Image.open(image_path) as image:
        rgb = np.asarray(image.convert("RGB")).astype(np.float32)
    x0, y0 = max(0, int(region["x"])), max(0, int(region["y"]))
    x1 = min(rgb.shape[1], int(round(region["x"] + region["width"])))
    y1 = min(rgb.shape[0], int(round(region["y"] + region["height"])))
    return rgb[y0:y1, x0:x1]


def edge_guess(px_per_pt: float) -> int:
    return max(2, int(round(px_per_pt)))


def _span(mask_1d) -> Optional[tuple[int, int]]:
    import numpy as np
    hits = np.flatnonzero(mask_1d)
    return (int(hits[0]), int(hits[-1])) if hits.size else None


def _box_blur(rgb):
    """3x3 mean, used only to find container edges in lossy captures (JPEG ringing)."""
    import numpy as np
    padded = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")
    return sum(padded[dy:dy + rgb.shape[0], dx:dx + rgb.shape[1]] for dy in range(3) for dx in range(3)) / 9.0


def measure_inset(image_path: Path, region: dict[str, float], px_per_pt: float, text: Optional[str] = None) -> dict[str, Any]:
    import numpy as np
    rgb = _load(image_path, region)
    lossy = image_path.suffix.lower() in {".jpg", ".jpeg", ".webp"} or px_per_pt % 1
    shape_source = _box_blur(rgb) if lossy else rgb
    background = np.median(shape_source[:3, :3].reshape(-1, 3), axis=0)
    dist_bg = np.abs(shape_source - background).max(axis=2)
    # Scale the threshold with the container's own contrast: compression noise in a white page
    # clears a fixed 4 levels, while a #F7F7F7 field on white is only 8 levels away.
    # (median over differing pixels = the fill's own contrast; icons and text are a minority),
    # capped at half the contrast of the container's own outer edge, so a light 1pt border
    # around a white card on a white page is not lost under a high-contrast image inside it.
    differing = dist_bg[dist_bg >= 4]
    threshold = max(4.0, 0.3 * float(np.median(differing))) if differing.size else 4.0
    band = edge_guess(px_per_pt)
    edge_contrast = []
    for line in (dist_bg[dist_bg.shape[0] // 2, :], dist_bg[:, dist_bg.shape[1] // 2]):
        hits = np.flatnonzero(line >= (6 if lossy else 4))
        if hits.size:
            edge_contrast.append(float(line[hits[0]:hits[0] + band].max()))
    if edge_contrast:
        threshold = max(4.0, min(threshold, 0.5 * min(edge_contrast)))
    container = dist_bg >= threshold
    rows, cols = _span(container.any(axis=1)), _span(container.any(axis=0))
    if rows is None or cols is None:
        return {"note": "no container found against the background"}
    # container fill: the dominant color inside the shape (content such as text or an icon
    # covers far less area than the fill)
    edge = int(np.ceil(1.5 * px_per_pt)) + 1
    mid = (rows[0] + rows[1]) // 2
    inside = []
    for r in range(rows[0] + edge, rows[1] - edge + 1, max(1, edge // 2)):
        span = _span(container[r])
        if span and span[1] - span[0] > 2 * edge:
            inside.append(rgb[r, span[0] + edge:span[1] - edge + 1])
    if not inside:
        return {"note": "container too small to measure"}
    fill = np.median(np.concatenate(inside), axis=0)
    # Border: CSS padding starts inside it. Antialiased edge pixels are mixes of background and
    # fill; border pixels are far from every such mix, so measure distance to that segment.
    line = shape_source[mid, cols[0]:cols[0] + 4 * edge_guess(px_per_pt)]
    span_vec = fill - background
    denom = float((span_vec ** 2).sum())
    t = np.clip(((line - background) @ span_vec) / denom, 0, 1)[:, None] if denom > 0 else np.zeros((len(line), 1))
    off_mix = np.abs(line - (background + t * span_vec)).max(axis=1)
    peak = float(off_mix.max()) if off_mix.size else 0.0
    # JPEG chroma bleed along saturated edges also leaves the mix line, so lossy captures need more.
    border_px = float(np.clip(off_mix / peak, 0, 1).sum()) if peak >= (20 if lossy else 10) else 0.0
    differs = np.abs(rgb - fill).max(axis=2) >= (60 if lossy else 24)
    # Search only inside the shape: on each row (column) between the container's own edges on
    # that row, so rounded ends and borders are never mistaken for content.
    content = np.zeros_like(differs)
    for r in range(rows[0], rows[1] + 1):
        span = _span(container[r])
        if span and span[1] - span[0] > 2 * edge:
            content[r, span[0] + edge:span[1] - edge + 1] |= differs[r, span[0] + edge:span[1] - edge + 1]
    vertical = np.zeros_like(differs)
    for c in range(cols[0], cols[1] + 1):
        span = _span(container[:, c])
        if span and span[1] - span[0] > 2 * edge:
            vertical[span[0] + edge:span[1] - edge + 1, c] |= differs[span[0] + edge:span[1] - edge + 1, c]
    content &= vertical
    c_rows, c_cols = _span(content.any(axis=1)), _span(content.any(axis=0))
    if c_rows is None or c_cols is None:
        return {"note": "container found, but no content inside it"}
    pt = lambda px: round(px / px_per_pt, 2)
    if border_px:
        cols = (cols[0] + border_px, cols[1] - border_px)
        rows = (rows[0] + border_px, rows[1] - border_px)
    result: dict[str, Any] = {
        "containerPt": {"width": pt(cols[1] - cols[0] + 1), "height": pt(rows[1] - rows[0] + 1)},
        "paddingPt": {"left": pt(c_cols[0] - cols[0]), "right": pt(cols[1] - c_cols[1]),
                      "top": pt(c_rows[0] - rows[0]), "bottom": pt(rows[1] - c_rows[1])},
        "uncertaintyPt": round(max(0.25, (1.5 if lossy else 1.0) / px_per_pt), 2),
        "method": "container-to-content ink",
    }
    if border_px:
        result["borderPt"] = pt(border_px)
    if text and text.strip():
        stripped = text.strip()
        crop = rgb[c_rows[0] - 2:c_rows[1] + 3, c_cols[0] - 2:c_cols[1] + 3].astype(np.uint8)
        ink = measure_ink(crop, cjk=bool(CJK.search(stripped)))
        size = estimate(ink, stripped, px_per_pt).get("fontSizePt") if ink else None
        if size:
            left_em = SIDE_BEARING_EM[_kind(stripped[0])][0]
            right_em = SIDE_BEARING_EM[_kind(stripped[-1])][1]
            result["paddingPt"]["left"] = round(result["paddingPt"]["left"] - left_em * size, 2)
            if stripped[-1] in TRAILING_PUNCTUATION:
                result["rightUnreliable"] = "text ends in punctuation, whose ink sits far inside its box"
            else:
                result["paddingPt"]["right"] = round(result["paddingPt"]["right"] - right_em * size, 2)
            result["fontSizePt"] = size
            # side bearings vary by glyph (山 sits further in than 全): ±0.04em
            result["uncertaintyPt"] = round(result["uncertaintyPt"] + 0.04 * size, 2)
            result["method"] = "container-to-text-box (side bearing corrected)"
            result["verticalIsInk"] = "top/bottom are ink distances around text, not layout values; do not emit them as spacing tokens"
    return result


def measure_stack(image_path: Path, region: dict[str, float], px_per_pt: float, axis: str = "y") -> dict[str, Any]:
    import numpy as np
    rgb = _load(image_path, region)
    lossy = image_path.suffix.lower() in {".jpg", ".jpeg", ".webp"} or px_per_pt % 1
    if lossy:
        rgb = _box_blur(rgb)
    background = np.median(np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]), axis=0)
    # A low fixed threshold: a #F7F7F7 chip and a 1pt #DDDDDD card border are both blocks.
    # Lossy captures are blurred first and need a little more to stay clear of ringing.
    dist = np.abs(rgb - background).max(axis=2)
    content = dist >= (6 if lossy else 4)
    profile_mask = content.any(axis=1 if axis == "y" else 0)
    strength = dist.max(axis=1 if axis == "y" else 0)
    blocks, start = [], None
    for i, on in enumerate(list(profile_mask) + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            blocks.append((start, i - 1))
            start = None
    min_gap = max(2, int(round(px_per_pt)))  # gaps under 1pt are inside a glyph or icon
    merged: list[list[int]] = []
    for a, b in blocks:
        if merged and a - merged[-1][1] - 1 < min_gap:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    band = max(2, int(round(px_per_pt)))
    merged = [m for m in merged if m[1] - m[0] + 1 >= band]  # specks under 1pt are noise

    def crossing(edge: int, inward: int) -> float:
        """Sub-pixel position where the profile reaches half of the block's own edge contrast.
        Blur and resampling move a threshold edge, but not the 50% point of a step."""
        def window(start: int, size: int):
            return strength[start:start + size] if inward > 0 else strength[max(0, start - size + 1):start + 1]
        reach = 2 * band + (8 if lossy else 2)
        local, ahead = float(window(edge, band).max()), float(window(edge, reach).max())
        if ahead >= 8 * local:
            # A faint ramp (JPEG ringing, ~1/16 of the edge) in front of a much stronger edge:
            # anchor on the strong one. A 1pt border before an image (~1/6) stays its own edge.
            steps = 0
            while steps < reach and strength[edge] < 0.25 * ahead and 0 <= edge + inward < len(strength):
                edge += inward
                steps += 1
            local = float(window(edge, band).max())
        half = 0.5 * local
        # inner: first pixel at or above half, searched inward from the threshold edge
        inner = edge
        while strength[inner] < half and 0 <= inner + inward < len(strength) and abs(inner - edge) < reach:
            inner += inward
        # outer: the pixel just outside it (walk outward while still at or above half)
        while 0 <= inner - inward < len(strength) and strength[inner - inward] >= half and abs(inner - edge) <= reach:
            inner -= inward
        outer = inner - inward
        if not 0 <= outer < len(strength):
            return float(inner) - 0.5 * inward
        lo, hi = float(strength[outer]), float(strength[inner])
        frac = min(1.0, max(0.0, (half - lo) / (hi - lo))) if hi > lo else 0.5
        return outer + inward * frac

    edges = [(crossing(a, +1), crossing(b, -1)) for a, b in merged]
    pt = lambda px: round(px / px_per_pt, 2)
    return {
        "axis": axis,
        "blocksPt": [{"start": pt(a), "size": pt(b - a)} for a, b in edges],
        "gapsPt": [pt(n[0] - p[1]) for p, n in zip(edges, edges[1:])],
        "uncertaintyPt": round(max(0.25, (1.5 if lossy else 1.0) / px_per_pt), 2),
        "method": "block-to-block ink",
        "note": "a gap that touches text is an ink distance, not a layout value",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    for name in ("inset", "stack"):
        p = sub.add_parser(name)
        p.add_argument("image", type=Path)
        p.add_argument("--region", required=True, help="source-pixel x,y,width,height (include background around a container)")
        p.add_argument("--px-per-pt", type=float, required=True)
        if name == "inset":
            p.add_argument("--text", help="visible characters when the content is one text run")
        else:
            p.add_argument("--axis", choices=("y", "x"), default="y")
    args = parser.parse_args()
    x, y, w, h = (float(v) for v in args.region.split(","))
    region = {"x": x, "y": y, "width": w, "height": h}
    if args.mode == "inset":
        result = measure_inset(args.image, region, args.px_per_pt, args.text)
    else:
        result = measure_stack(args.image, region, args.px_per_pt, args.axis)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
