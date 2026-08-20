#!/usr/bin/env python3
"""Normalize screenshot evidence and measurements to a 390px App viewport.

The script is deliberately local-first. It enriches a token model with raw and
canonical observation bounds, can create temporary normalized source images and
an evidence overlay, and exposes small measurement helpers used by tests and
future extraction passes. It never uploads source images.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path
from typing import Any, Iterable

CANONICAL_VIEWPORT_WIDTH = 390.0
DIMENSION_UNIT = "px@390"


def rounded(value: float, digits: int = 2) -> float:
    result = round(float(value), digits)
    return 0.0 if result == -0.0 else result


def canonical_scale(viewport_width_px: float, canonical_width: float = CANONICAL_VIEWPORT_WIDTH) -> float:
    if not isinstance(viewport_width_px, (int, float)) or isinstance(viewport_width_px, bool) or viewport_width_px <= 0:
        raise ValueError("viewport width must be a positive number")
    return canonical_width / float(viewport_width_px)


def bounds_from_normalized(bounds: dict[str, Any], width: float, height: float) -> dict[str, float]:
    return {
        "x": rounded(float(bounds["x"]) * width),
        "y": rounded(float(bounds["y"]) * height),
        "width": rounded(float(bounds["width"]) * width),
        "height": rounded(float(bounds["height"]) * height),
    }


def canonicalize_bounds(raw: dict[str, Any], viewport: dict[str, Any], scale: float) -> dict[str, float]:
    return {
        "x": rounded((float(raw["x"]) - float(viewport.get("x", 0))) * scale),
        "y": rounded((float(raw["y"]) - float(viewport.get("y", 0))) * scale),
        "width": rounded(float(raw["width"]) * scale),
        "height": rounded(float(raw["height"]) * scale),
    }


def _area(bounds: dict[str, Any]) -> float:
    return float(bounds.get("width", 0)) * float(bounds.get("height", 0))


def detect_horizontal_app_viewport(image: dict[str, Any], observations: Iterable[dict[str, Any]]) -> dict[str, float]:
    """Detect the horizontal App viewport while preserving the full captured height.

    A source may include system chrome above/below the App; that does not change
    the horizontal design scale. Device-frame captures should provide one broad
    app-ui observation, which wins by width and area.
    """
    width = float(image["width"])
    height = float(image["height"])
    candidates = [
        item for item in observations
        if item.get("file") == image.get("file")
        and item.get("kind") == "app-ui"
        and item.get("included") is True
        and isinstance(item.get("bounds"), dict)
    ]
    broad = [item for item in candidates if float(item["bounds"].get("width", 0)) >= 0.5]
    if not broad:
        return {"x": 0.0, "y": 0.0, "width": width, "height": height, "method": "full-source-width", "confidence": 0.5}
    best = max(broad, key=lambda item: (float(item["bounds"]["width"]), _area(item["bounds"])))
    bounds = best["bounds"]
    return {
        "x": rounded(float(bounds["x"]) * width),
        "y": 0.0,
        "width": rounded(float(bounds["width"]) * width),
        "height": height,
        "method": "widest-included-app-ui",
        "confidence": 0.9 if float(bounds["width"]) >= 0.8 else 0.7,
        "evidenceRef": best.get("id"),
    }


def normalization_for(data: dict[str, Any]) -> dict[str, Any]:
    source = data.get("source", {})
    images = source.get("images", []) if isinstance(source, dict) else []
    observations = source.get("observations", []) if isinstance(source, dict) else []
    existing = source.get("normalization", {}) if isinstance(source, dict) else {}
    existing_by_file = {
        str(item.get("file")): item
        for item in existing.get("viewports", [])
        if isinstance(item, dict) and item.get("file")
    } if isinstance(existing, dict) else {}
    viewports = []
    for image in images:
        if not isinstance(image, dict) or not image.get("file") or not image.get("width") or not image.get("height"):
            continue
        viewport = dict(existing_by_file.get(str(image["file"])) or detect_horizontal_app_viewport(image, observations))
        viewport_width = float(viewport.get("rawBoundsPx", viewport).get("width", image["width"]))
        raw_bounds = viewport.get("rawBoundsPx") if isinstance(viewport.get("rawBoundsPx"), dict) else {
            key: viewport[key] for key in ("x", "y", "width", "height")
        }
        scale = canonical_scale(viewport_width)
        viewports.append({
            "file": image["file"],
            "rawBoundsPx": {key: rounded(raw_bounds[key]) for key in ("x", "y", "width", "height")},
            "sourceWidthPx": image["width"],
            "sourceHeightPx": image["height"],
            "scale": rounded(scale, 8),
            "method": viewport.get("method", "explicit"),
            "confidence": viewport.get("confidence", 1),
            **({"evidenceRef": viewport["evidenceRef"]} if viewport.get("evidenceRef") else {}),
        })
    return {"canonicalViewportWidth": 390, "unit": DIMENSION_UNIT, "viewports": viewports}


def enrich_observations(data: dict[str, Any]) -> dict[str, Any]:
    source = data.setdefault("source", {})
    source["normalization"] = normalization_for(data)
    images = {str(item["file"]): item for item in source.get("images", []) if isinstance(item, dict) and item.get("file")}
    viewports = {str(item["file"]): item for item in source["normalization"]["viewports"]}
    for observation in source.get("observations", []):
        if not isinstance(observation, dict) or observation.get("file") not in images or not isinstance(observation.get("bounds"), dict):
            continue
        image = images[str(observation["file"])]
        viewport_item = viewports[str(observation["file"])]
        raw = bounds_from_normalized(observation["bounds"], float(image["width"]), float(image["height"]))
        canonical = canonicalize_bounds(raw, viewport_item["rawBoundsPx"], float(viewport_item["scale"]))
        observation["rawBoundsPx"] = raw
        observation["canonicalBoundsPx"] = canonical
        observation["measurement"] = {
            "unit": DIMENSION_UNIT,
            "method": "normalized-bounds-to-source-pixels",
            "uncertaintyPx": rounded(max(float(viewport_item["scale"]), 0.01)),
        }
    return data


def cluster_measurements(values: Iterable[float], max_spread: float = 1.0) -> dict[str, Any]:
    samples = sorted(float(value) for value in values)
    if not samples:
        raise ValueError("at least one measurement is required")
    spread = samples[-1] - samples[0]
    if spread <= max_spread:
        return {
            "status": "compatible",
            "value": rounded(statistics.median(samples)),
            "spreadPx": rounded(spread),
            "aggregation": "median-within-tolerance" if len(samples) > 1 else "single",
        }
    return {"status": "conflict", "values": [rounded(value) for value in samples], "spreadPx": rounded(spread), "aggregation": "structured-conflict"}


def spacing_between(first: dict[str, Any], second: dict[str, Any], axis: str = "vertical") -> float:
    if axis == "vertical":
        return rounded(float(second["y"]) - (float(first["y"]) + float(first["height"])))
    if axis == "horizontal":
        return rounded(float(second["x"]) - (float(first["x"]) + float(first["width"])))
    raise ValueError("axis must be vertical or horizontal")


def sample_solid_color(image_path: Path, raw_bounds: dict[str, Any], inset_ratio: float = 0.2) -> dict[str, Any]:
    try:
        from PIL import Image
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("Pillow and NumPy are required for color measurement") from exc
    image = Image.open(image_path).convert("RGB")
    x, y = int(raw_bounds["x"]), int(raw_bounds["y"])
    width, height = int(raw_bounds["width"]), int(raw_bounds["height"])
    inset_x = min(max(int(width * inset_ratio), 1), max(width // 2 - 1, 1))
    inset_y = min(max(int(height * inset_ratio), 1), max(height // 2 - 1, 1))
    crop = np.asarray(image.crop((x + inset_x, y + inset_y, x + width - inset_x, y + height - inset_y)))
    if crop.size == 0:
        raise ValueError("measurement bounds are empty after inset")
    pixels = crop.reshape(-1, 3)
    median = np.median(pixels, axis=0).round().astype(int)
    deviation = np.max(np.abs(pixels - median), axis=0).astype(int)
    return {
        "value": "#" + "".join(f"{channel:02X}" for channel in median),
        "maxChannelDeviation": int(deviation.max()),
        "sampleCount": int(len(pixels)),
        "method": "inset-median-rgb",
    }


def _circle_edge(radius: float, position: float) -> float:
    if position >= radius:
        return 0.0
    delta = radius - position - 0.5
    return radius - math.sqrt(max(radius * radius - delta * delta, 0.0))


def fit_corner_radius(edge_offsets: Iterable[float], max_radius: float) -> dict[str, Any]:
    observed = [float(value) for value in edge_offsets]
    if len(observed) < 3:
        raise ValueError("at least three edge offsets are required")
    candidates = [step / 4 for step in range(1, max(2, int(max_radius * 4) + 1))]
    best_radius, best_error = 0.0, float("inf")
    for radius in candidates:
        predicted = [_circle_edge(radius, index) for index in range(len(observed))]
        error = math.sqrt(sum((left - right) ** 2 for left, right in zip(observed, predicted)) / len(observed))
        if error < best_error:
            best_radius, best_error = radius, error
    return {"valuePx": rounded(best_radius), "fitResidualPx": rounded(best_error), "method": "quarter-circle-grid-fit"}


def write_temporary_assets(data: dict[str, Any], source_dir: Path, temp_dir: Path) -> None:
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Pillow is required for temporary reconstruction assets") from exc
    temp_dir.mkdir(parents=True, exist_ok=True)
    source = data.get("source", {})
    viewports = {str(item["file"]): item for item in source.get("normalization", {}).get("viewports", [])}
    cards = []
    for image_item in source.get("images", []):
        if not isinstance(image_item, dict) or str(image_item.get("file")) not in viewports:
            continue
        filename = str(image_item["file"])
        viewport = viewports[filename]
        bounds = viewport["rawBoundsPx"]
        image = Image.open(source_dir / filename).convert("RGB")
        crop = image.crop((int(bounds["x"]), int(bounds["y"]), int(bounds["x"] + bounds["width"]), int(bounds["y"] + bounds["height"])))
        target_height = round(crop.height * 390 / crop.width)
        normalized = crop.resize((390, target_height), Image.Resampling.LANCZOS)
        output_name = Path(filename).stem + "-390.png"
        normalized.save(temp_dir / output_name)
        overlays = []
        for observation in source.get("observations", []):
            if not isinstance(observation, dict) or observation.get("file") != filename or not observation.get("included"):
                continue
            box = observation.get("canonicalBoundsPx", {})
            overlays.append(
                f'<span class="box" title="{observation.get("id", "")}" style="left:{box.get("x",0)}px;top:{box.get("y",0)}px;width:{box.get("width",0)}px;height:{box.get("height",0)}px"></span>'
            )
        cards.append(f'<section><div class="stage" style="height:{target_height}px"><img src="{output_name}">{"".join(overlays)}</div></section>')
    html = """<!doctype html><meta charset=utf-8><style>body{margin:0;background:#111;color:#fff;font:12px system-ui;display:flex;gap:24px;padding:24px;align-items:flex-start}.stage{position:relative;width:390px}.stage img{display:block;width:390px;height:auto}.box{position:absolute;border:1px solid #00aaff;background:#00aaff18;box-sizing:border-box}</style>""" + "".join(cards)
    (temp_dir / "measurement-overlay.html").write_text(html, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tokens", type=Path)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--temporary-dir", type=Path)
    args = parser.parse_args()
    data = json.loads(args.tokens.read_text(encoding="utf-8"))
    data["version"] = "0.4"
    enrich_observations(data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.temporary_dir:
        write_temporary_assets(data, args.source_dir, args.temporary_dir)
    print(f"Wrote 390px-normalized schema 0.4 tokens to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
