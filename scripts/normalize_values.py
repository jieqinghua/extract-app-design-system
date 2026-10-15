#!/usr/bin/env python3
"""Turn measured samples into design-token values without inventing precision.

Spacing and radius: every token keeps two layers,

    "measured":   {"value": 16.33, "spread": 0.34, "uncertainty": 0.33, "samples": 9}
    "normalized": {"value": 16, "rule": "multiple-of-4"}

and `value` becomes the normalized one. A value only moves to a tidier number
inside its own uncertainty interval, `[median - U, median + U]` with
`U = max(0.5pt, sample uncertainty)`, checked in priority order:

    spacing:      multiple-of-4 > multiple-of-2 > integer > half-point
    rounded:      integer > half-point            (full when radius >= height/2 - U)
    font size:    platform type ramp > integer
    line height:  integer > half-point

Ties go to the nearer candidate, then to the even one.

Typography: text observations measured by measure_text.py become a type scale,
one token per (font size, weight) level, with the roles that use it.

Colors: each token's per-instance samples collapse to one canonical hex.

Across screenshots, two values one step apart that never share a screenshot,
where the minority is on at most a third of the screenshots, are drift: the
majority value is canonical and the deviation goes to `inconsistencies`.
Anything else that disagrees is reported for a split or a conflict. Nothing is
averaged. The script never uploads images.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

try:
    from . import color_math
except ImportError:
    import color_math

MIN_UNCERTAINTY_PT = 0.5
MAX_CLUSTER_SPAN_PT = 1.0
TYPE_RAMPS = {
    "ios": (11, 12, 13, 15, 16, 17, 20, 22, 28, 34),
    "android": (11, 12, 14, 16, 22, 24, 28, 32, 36, 45, 57),
}


def _is_multiple(value: float, step: float) -> bool:
    return abs(value / step - round(value / step)) < 1e-9


def ladder(category: str, platform: Optional[str] = None) -> list[tuple[str, Callable[[float], bool]]]:
    if category == "spacing":
        return [
            ("multiple-of-4", lambda v: _is_multiple(v, 4)),
            ("multiple-of-2", lambda v: _is_multiple(v, 2)),
            ("integer", lambda v: _is_multiple(v, 1)),
            ("half-point", lambda v: _is_multiple(v, 0.5)),
        ]
    if category in {"rounded", "lineHeight"}:
        return [("integer", lambda v: _is_multiple(v, 1)), ("half-point", lambda v: _is_multiple(v, 0.5))]
    if category == "fontSize":
        ramp = TYPE_RAMPS.get((platform or "").lower())
        steps = [("integer", lambda v: _is_multiple(v, 1))]
        if ramp:
            steps.insert(0, (f"{platform.lower()}-type-ramp", lambda v, r=ramp: any(abs(v - size) < 1e-9 for size in r)))
        return steps
    raise ValueError(f"unknown category: {category}")


def interval(median: float, uncertainty: float) -> tuple[float, float]:
    u = max(MIN_UNCERTAINTY_PT, float(uncertainty))
    return median - u, median + u


def snap(median: float, uncertainty: float, category: str, platform: Optional[str] = None) -> dict[str, Any]:
    """Pick the highest-priority tidy value inside the uncertainty interval."""
    low, high = interval(median, uncertainty)
    candidates = [step / 2 for step in range(math.ceil(low * 2 - 1e-9), math.floor(high * 2 + 1e-9) + 1)]
    for rule, accepts in ladder(category, platform):
        fitting = [value for value in candidates if accepts(value)]
        if fitting:
            best = min(fitting, key=lambda v: (round(abs(v - median), 9), 0 if _is_multiple(v, 2) else 1, v))
            return {"value": int(best) if best == int(best) else best, "rule": rule}
    return {"value": round(median * 4) / 4, "rule": "off-grid"}


def summarize(samples: Iterable[tuple[float, float]]) -> dict[str, Any]:
    """samples: (value, uncertainty) pairs in pt."""
    pairs = [(float(v), float(u)) for v, u in samples]
    if not pairs:
        raise ValueError("at least one sample is required")
    values = [v for v, _ in pairs]
    return {
        "value": round(statistics.median(values), 2),
        "spread": round(max(values) - min(values), 2),
        "uncertainty": round(max(u for _, u in pairs), 2),
        "samples": len(pairs),
    }


def cluster(samples: Iterable[tuple[float, float]], max_span: float = MAX_CLUSTER_SPAN_PT) -> list[list[tuple[float, float]]]:
    """Group samples without chaining: a cluster never spans more than `max_span`."""
    # Extra tuple fields (e.g. a sample index) are carried through untouched.
    ordered = sorted((float(item[0]), float(item[1]), *item[2:]) for item in samples)
    if not ordered:
        return []
    # 1. Split wherever neighbours' uncertainty intervals do not overlap. Each interval is
    #    at least ±0.5pt, so exactly 1pt apart (15 vs 16) is always two values.
    groups: list[list[tuple[float, float]]] = [[ordered[0]]]
    for previous, current in zip(ordered, ordered[1:]):
        reach = max(MIN_UNCERTAINTY_PT, previous[1]) + max(MIN_UNCERTAINTY_PT, current[1])
        if current[0] - previous[0] >= reach - 1e-9:
            groups.append([current])
        else:
            groups[-1].append(current)

    # 2. A group wider than max_span is several values chained together: cut at its
    #    largest gap (ties: the gap nearest the middle) until every group fits.
    def split(group: list[tuple[float, float]]) -> list[list[tuple[float, float]]]:
        if group[-1][0] - group[0][0] <= max_span + 1e-9:
            return [group]
        # Wider than max_span, but one value if every sample's own interval contains it
        # (a glyph with a larger side bearing reads 0.7pt high with ±0.6pt uncertainty).
        low = max(v - max(MIN_UNCERTAINTY_PT, u) for v, u, *_ in group)
        high = min(v + max(MIN_UNCERTAINTY_PT, u) for v, u, *_ in group)
        if high - low > 1e-9:
            return [group]
        middle = (len(group) - 2) / 2
        cut = max(range(len(group) - 1), key=lambda i: (round(group[i + 1][0] - group[i][0], 9), -abs(i - middle)))
        return split(group[:cut + 1]) + split(group[cut + 1:])

    return [part for group in groups for part in split(group)]


def _sample_records(item: dict) -> list[dict]:
    measurement = item.get("measurement")
    samples = measurement.get("samples", []) if isinstance(measurement, dict) else []
    out = []
    for sample in samples:
        if not isinstance(sample, dict):
            continue
        value, u = sample.get("canonicalPx"), sample.get("uncertaintyPx", 0)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            out.append({"value": float(value), "u": float(u) if isinstance(u, (int, float)) else 0.0, "sample": sample})
    return out


def _samples_of(item: dict) -> list[tuple[float, float]]:
    return [(r["value"], r["u"]) for r in _sample_records(item)]


def _control_height(item: dict) -> Optional[float]:
    measurement = item.get("measurement", {})
    for source in (item, measurement if isinstance(measurement, dict) else {}):
        height = source.get("controlHeightPt")
        if isinstance(height, (int, float)) and not isinstance(height, bool):
            return float(height)
    return None


def _all_full(item: dict) -> Optional[list[float]]:
    """Heights when every radius sample records its own control height and is fully round."""
    heights = []
    for record in _sample_records(item):
        height = record["sample"].get("controlHeightPt")
        if not isinstance(height, (int, float)) or record["value"] < height / 2 - max(MIN_UNCERTAINTY_PT, record["u"]):
            return None
        heights.append(float(height))
    return heights or None


def _write_layers(item: dict, samples: list[tuple[float, float]], category: str, platform: Optional[str]) -> None:
    measured = summarize(samples)
    item["measured"] = measured
    height = _control_height(item) if category == "rounded" else None
    low, _ = interval(measured["value"], measured["uncertainty"])
    if height is not None and measured["value"] >= height / 2 - (measured["value"] - low):
        item["normalized"] = {"value": "full", "rule": "full", "controlHeightPt": height}
        item["value"] = "9999px"
        return
    item["normalized"] = snap(measured["value"], measured["uncertainty"], category, platform)
    item["value"] = f"{item['normalized']['value']}px"


def normalize_token(item: dict, category: str, platform: Optional[str] = None) -> Optional[str]:
    """Write measured/normalized layers onto one token. Returns a problem message, or None."""
    samples = _samples_of(item)
    if not samples:
        return "no numeric measurement samples"
    groups = cluster(samples)
    if len(groups) > 1:
        listing = " | ".join(", ".join(f"{v:g}" for v, *_ in group) for group in groups)
        return f"samples form {len(groups)} separate values; split into separate tokens or record a conflict: {listing}"
    _write_layers(item, samples, category, platform)
    return None


def detected_platform(data: dict) -> Optional[str]:
    platform = data.get("source", {}).get("detected", {}).get("platform", {})
    value = platform.get("value") if isinstance(platform, dict) else platform
    return str(value).lower() if isinstance(value, str) and value.lower() in TYPE_RAMPS else None


# ---------------------------------------------------------------------------
# Cross-screen drift
#
# Two values one step apart (15 vs 16pt, 12 vs 13pt, or colors 2-5 dE apart) are
# treated as one value with an implementation slip when they never appear on the
# same screenshot and the minority value appears on at most a third of the
# screenshots (and on fewer than the majority). The majority value is canonical;
# the other is recorded in `inconsistencies` for review. Values that share a
# screenshot are two real values. Nothing is ever averaged.
# ---------------------------------------------------------------------------

DRIFT_STEP_PT = 1.0
DRIFT_SCREEN_SHARE = 1 / 3


def _files_by_observation(data: dict) -> dict[str, str]:
    return {o.get("id"): o.get("file") for o in data.get("source", {}).get("observations", []) if isinstance(o, dict)}


def _screen_count(data: dict) -> int:
    images = data.get("source", {}).get("images", [])
    return max(1, len([i for i in images if isinstance(i, dict) and i.get("file")]))


def _is_minor_drift(major: dict, minor: dict, total_screens: int) -> bool:
    if major["screens"] & minor["screens"]:
        return False
    if len(minor["screens"]) >= len(major["screens"]):
        return False
    return len(minor["screens"]) <= max(1.0, total_screens * DRIFT_SCREEN_SHARE)


def _rank(group: dict) -> tuple[int, int]:
    return (len(group["screens"]), group["count"])


def _record(inconsistencies: list, path: str, canonical: Any, minor_value: Any, screens: set, refs: list, extra: Optional[dict] = None) -> None:
    entry = next((e for e in inconsistencies if e["path"] == path), None)
    if entry is None:
        entry = {"path": path, "canonical": canonical, "canonicalBasis": "most-screens", "variants": [],
                 "handling": "merged-drift", "impact": "low"}
        inconsistencies.append(entry)
    variant = {"value": minor_value, "screens": sorted(screens), "evidenceRefs": sorted(set(refs))}
    variant.update(extra or {})
    existing = next((v for v in entry["variants"] if v.get("value") == minor_value), None)
    if existing is None:
        entry["variants"].append(variant)
    else:
        existing["screens"] = sorted(set(existing.get("screens", [])) | set(variant["screens"]))
        existing["evidenceRefs"] = sorted(set(existing.get("evidenceRefs", [])) | set(variant["evidenceRefs"]))


def _rewrite_references(data: Any, old: str, new: str) -> Any:
    if isinstance(data, dict):
        return {k: _rewrite_references(v, old, new) for k, v in data.items()}
    if isinstance(data, list):
        return [_rewrite_references(v, old, new) for v in data]
    if isinstance(data, str) and data == "{" + old + "}":
        return "{" + new + "}"
    return data


def _resolve_numeric_token(item: dict, path: str, category: str, platform: Optional[str], files: dict, total: int, inconsistencies: list) -> Optional[str]:
    records = _sample_records(item)
    if not records:
        return "no numeric measurement samples"
    heights = _all_full(item) if category == "rounded" else None
    if heights:
        # Fully round controls of different heights (chip 36, avatar 40, radio 20) share `full`.
        item["measured"] = {**summarize([(r["value"], r["u"]) for r in records]), "controlHeightsPt": sorted(set(heights))}
        item["normalized"] = {"value": "full", "rule": "full"}
        item["value"] = "9999px"
        return None
    groups = cluster([(r["value"], r["u"], i) for i, r in enumerate(records)])
    if len(groups) == 1:
        _write_layers(item, [(r["value"], r["u"]) for r in records], category, platform)
        return None
    summaries = []
    for group in groups:
        members = [records[g[2]] for g in group]
        median = statistics.median(m["value"] for m in members)
        summaries.append({
            "members": members,
            "value": snap(median, max(m["u"] for m in members), category, platform)["value"],
            "screens": {files.get(m["sample"].get("evidenceRef")) for m in members} - {None},
            "count": len(members),
        })
    summaries.sort(key=_rank, reverse=True)
    major, minors = summaries[0], summaries[1:]
    if not all(abs(float(m["value"]) - float(major["value"])) <= DRIFT_STEP_PT + 1e-9 and _is_minor_drift(major, m, total) for m in minors):
        listing = " | ".join(", ".join(f"{m['value']:g}" for m in g["members"]) for g in summaries)
        return f"samples form {len(groups)} separate values that are not a one-screen slip; split into separate tokens or record a conflict: {listing}"
    keep = [m["sample"] for m in major["members"]]
    for minor in minors:
        refs = [m["sample"].get("evidenceRef") for m in minor["members"]]
        _record(inconsistencies, path, major["value"], minor["value"], minor["screens"], refs)
    item["measurement"]["samples"] = keep
    if isinstance(item.get("evidenceRefs"), list):
        kept_refs = {s.get("evidenceRef") for s in keep}
        item["evidenceRefs"] = [r for r in item["evidenceRefs"] if r in kept_refs] or sorted(kept_refs)
    _write_layers(item, [(m["value"], m["u"]) for m in major["members"]], category, platform)
    return None


def _token_group(item: dict, files: dict) -> dict:
    records = _sample_records(item)
    refs = [r["sample"].get("evidenceRef") for r in records] or list(item.get("evidenceRefs", []))
    return {"screens": {files.get(r) for r in refs} - {None}, "count": max(1, len(records)), "refs": refs}


def _merge_numeric_tokens(data: dict, category: str, files: dict, total: int, inconsistencies: list) -> None:
    tokens = data.get(category) or {}
    changed = True
    while changed:
        changed = False
        keys = [k for k, v in tokens.items() if isinstance(v, dict) and isinstance(v.get("normalized"), dict)
                and isinstance(v["normalized"].get("value"), (int, float))]
        for a in keys:
            for b in keys:
                if a == b or a not in tokens or b not in tokens:
                    continue
                va, vb = tokens[a]["normalized"]["value"], tokens[b]["normalized"]["value"]
                if va == vb or abs(va - vb) > DRIFT_STEP_PT + 1e-9:
                    continue
                ga, gb = _token_group(tokens[a], files), _token_group(tokens[b], files)
                if _rank(ga) <= _rank(gb) or not _is_minor_drift(ga, gb, total):
                    continue
                _record(inconsistencies, f"{category}.{a}", va, vb, gb["screens"], gb["refs"], {"mergedToken": f"{category}.{b}"})
                del tokens[b]
                for group in ("components", "variants"):
                    if group in data:
                        data[group] = _rewrite_references(data[group], f"{category}.{b}", f"{category}.{a}")
                changed = True


# ---------------------------------------------------------------------------
# Type scale
# ---------------------------------------------------------------------------

TYPE_WEIGHT_SHARE = 0.25
APPLE_FAMILY = "system-ui, SF Pro, PingFang SC"


def _text_records(data: dict) -> list[dict]:
    out = []
    for obs in data.get("source", {}).get("observations", []):
        if not (isinstance(obs, dict) and obs.get("included") and obs.get("subject") == "text"):
            continue
        text = obs.get("text") if isinstance(obs.get("text"), dict) else {}
        metrics = text.get("metrics") if isinstance(text.get("metrics"), dict) else {}
        size = metrics.get("fontSizePt")
        if not isinstance(size, (int, float)):
            continue
        out.append({
            "ref": obs.get("id"), "file": obs.get("file"), "role": text.get("role", "text"),
            "value": float(size), "u": max(MIN_UNCERTAINTY_PT, float(metrics.get("fontSizeUncertaintyPt", 0.5))),
            "weight": metrics.get("fontWeight"), "lineHeight": metrics.get("lineHeightPt"),
            "lineHeightU": metrics.get("lineHeightUncertaintyPt", 0.5), "method": metrics.get("method", "font-metric ink-height"),
            "weightNote": metrics.get("fontWeightNote"),
        })
    return out


def _mode(values: list) -> Any:
    counts: dict[Any, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return max(counts, key=lambda v: (counts[v], -abs(v - 400) if isinstance(v, (int, float)) else 0)) if counts else None


def build_type_scale(data: dict, platform: Optional[str], files: dict, total: int, inconsistencies: list) -> Optional[str]:
    """Replace typography with one token per (font size, weight) level of the type scale."""
    records = _text_records(data)
    if not records:
        return None
    # Font sizes are whole points and the metric model is accurate to ~0.5pt, so each run is
    # snapped on its own and runs are grouped by that size. Interval clustering would let
    # 12.1 and 12.9 overlap and merge two real sizes.
    by_size: dict[float, list[dict]] = {}
    confident = [r for r in records if r["u"] <= MIN_UNCERTAINTY_PT + 1e-9]
    for record in confident or records:
        by_size.setdefault(snap(record["value"], MIN_UNCERTAINTY_PT, "fontSize", platform)["value"], []).append(record)
    # Low-confidence runs (very short CJK text) join the nearest level of the same weight
    # within their uncertainty instead of founding a level of their own.
    for record in (records if confident else []):
        if record in confident:
            continue
        options = [size for size, members in by_size.items()
                   if abs(size - record["value"]) <= record["u"] + 1e-9 and _mode([m["weight"] for m in members if m["weight"]]) == record["weight"]]
        size = min(options, key=lambda v: abs(v - record["value"])) if options else snap(record["value"], MIN_UNCERTAINTY_PT, "fontSize", platform)["value"]
        by_size.setdefault(size, []).append(record)
    groups = []
    for size, members in by_size.items():
        groups.append({
            "members": members,
            "value": size,
            "weight": _mode([m["weight"] for m in members if m["weight"]]),
            "screens": {m["file"] for m in members},
            "count": len(members),
        })
    # drift between adjacent sizes of the same weight
    changed = True
    while changed:
        changed = False
        for major in sorted(groups, key=_rank, reverse=True):
            for minor in groups:
                if minor is major or abs(minor["value"] - major["value"]) > DRIFT_STEP_PT + 1e-9 or minor["value"] == major["value"]:
                    continue
                if minor["weight"] != major["weight"] or not _is_minor_drift(major, minor, total):
                    continue
                _record(inconsistencies, f"typography.text-{_fmt(major['value'])}", major["value"], minor["value"], minor["screens"],
                        [m["ref"] for m in minor["members"]], {"field": "fontSize", "roles": sorted({m["role"] for m in minor["members"]})})
                groups.remove(minor)
                changed = True
                break
            if changed:
                break
    family = APPLE_FAMILY if platform == "ios" else "unknown"
    typography: dict[str, dict] = {}
    for group in sorted(groups, key=lambda g: -g["value"]):
        by_weight: dict[Any, list] = {}
        for m in group["members"]:
            by_weight.setdefault(m["weight"], []).append(m)
        major_weight = group["weight"]
        levels = {major_weight: []}
        for weight, members in by_weight.items():
            share = len(members) / len(group["members"])
            if weight == major_weight or weight is None or share < TYPE_WEIGHT_SHARE or len(members) < 2:
                levels[major_weight] += members
            else:
                levels[weight] = members
        for weight, members in sorted(levels.items(), key=lambda kv: -(kv[0] or 0)):
            name = f"text-{_fmt(group['value'])}" + (f"-{weight}" if len(levels) > 1 else "")
            typography[name] = _type_token(members, group["value"], weight, family, platform)
    data["typography"] = typography
    return None


def _fmt(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def _type_token(members: list[dict], size: float, weight: Any, family: str, platform: Optional[str]) -> dict:
    samples = [{"evidenceRef": m["ref"], "canonicalPx": round(m["value"], 2), "uncertaintyPx": round(m["u"], 2), "method": m["method"]} for m in members]
    measured = summarize([(m["value"], m["u"]) for m in members])
    token = {
        "fontFamily": family,
        "fontSize": f"{_fmt(size)}px",
        "unit": "pt",
        "evidence": "inferred",
        "confidence": 0.8 if len(members) > 1 else 0.65,
        "roles": sorted({m["role"] for m in members}),
        "evidenceRefs": sorted({m["ref"] for m in members}),
        "measurement": {"aggregation": "median-within-tolerance" if len(members) > 1 else "single", "samples": samples},
        "measured": measured,
        "normalized": {"value": size, "rule": snap(measured["value"], measured["uncertainty"], "fontSize", platform)["rule"]},
    }
    weights = [m["weight"] for m in members if m["weight"]]
    if weight:
        token["fontWeight"] = weight
        token["fontWeightEvidence"] = {"votes": {str(w): weights.count(w) for w in sorted(set(weights))}}
        notes = {m["weightNote"] for m in members if m.get("weightNote") and m["weight"] == weight}
        if notes:
            token["fontWeightEvidence"]["note"] = sorted(notes)[0]
    pitches = [(m["lineHeight"], m["lineHeightU"]) for m in members if isinstance(m["lineHeight"], (int, float))]
    if pitches:
        line_measured = summarize(pitches)
        line = snap(line_measured["value"], line_measured["uncertainty"], "lineHeight", platform)
        token["lineHeight"] = f"{_fmt(line['value'])}px"
        token["lineHeightMeasured"] = {**line_measured, "normalized": line}
    return token


# ---------------------------------------------------------------------------
# Colors
# ---------------------------------------------------------------------------

LOSSY_SUFFIXES = (".jpg", ".jpeg", ".webp")


def _color_records(item: dict, files: dict) -> list[dict]:
    measurement = item.get("measurement")
    samples = measurement.get("samples", []) if isinstance(measurement, dict) else []
    return [{"value": "#" + str(s["value"]).lstrip("#").upper(), "file": files.get(s.get("evidenceRef")), "ref": s.get("evidenceRef"), "sample": s}
            for s in samples if isinstance(s, dict) and color_math.is_hex(s.get("value"))]


def _resolve_color_token(item: dict, path: str, files: dict, inconsistencies: list) -> Optional[str]:
    records = _color_records(item, files)
    if not records:
        return None
    by_hex: dict[str, list] = {}
    for r in records:
        by_hex.setdefault(r["value"], []).append(r)
    ranked = sorted(by_hex, key=lambda h: (len({r["file"] for r in by_hex[h]}), len(by_hex[h])), reverse=True)
    canonical = ranked[0]
    distinct = [h for h in ranked[1:] if color_math.classify(color_math.delta_e(canonical, h)) == "distinct"]
    if distinct:
        return (f"samples include {', '.join(distinct)}, more than {color_math.DRIFT_DE} dE from {canonical}: "
                "split into a state/variant token or record a conflict")
    keep = []
    noise = []
    for h in ranked:
        delta = color_math.delta_e(canonical, h)
        # A value seen only in lossy captures within the drift band is compression (ringing
        # around text), not an implementation slip.
        lossy_only = all(str(r["file"] or "").lower().endswith(LOSSY_SUFFIXES) for r in by_hex[h])
        if h == canonical or color_math.classify(delta) == "noise" or (lossy_only and delta <= color_math.DRIFT_DE):
            keep += [r["sample"] for r in by_hex[h]]
            if h != canonical:
                noise.append(round(delta, 2))
        else:
            _record(inconsistencies, path, canonical, h, {r["file"] for r in by_hex[h]} - {None}, [r["ref"] for r in by_hex[h]], {"deltaE": round(delta, 2)})
    item["measurement"]["samples"] = keep
    item["value"] = canonical
    item["measured"] = {"value": canonical, "samples": len(keep), "maxNoiseDeltaE": max(noise) if noise else 0}
    return None


def _merge_color_tokens(data: dict, files: dict, total: int, inconsistencies: list) -> list[list[str]]:
    tokens = data.get("colors") or {}
    near: list[list[str]] = []
    changed = True
    while changed:
        changed = False
        keys = [k for k, v in tokens.items() if isinstance(v, dict) and color_math.is_hex(v.get("value"))]
        for a in keys:
            for b in keys:
                if a == b or a not in tokens or b not in tokens:
                    continue
                ha, hb = tokens[a]["value"].upper(), tokens[b]["value"].upper()
                if ha == hb:
                    continue
                delta = color_math.delta_e(ha, hb)
                ga = {"screens": {r["file"] for r in _color_records(tokens[a], files)} - {None}, "count": len(_color_records(tokens[a], files))}
                gb = {"screens": {r["file"] for r in _color_records(tokens[b], files)} - {None}, "count": len(_color_records(tokens[b], files))}
                # Colors that share a screenshot are two real colors however close they are
                # (#F7F7F7 next to #FFFFFF is a deliberate surface step, only 1.6 dE apart).
                if color_math.classify(delta) == "noise" and _rank(ga) > _rank(gb) and not (ga["screens"] & gb["screens"]):
                    tokens[b]["value"] = ha  # same color within noise: keep the role, use one value
                    tokens[b].setdefault("measured", {})["noiseOf"] = f"colors.{a}"
                    changed = True
                elif color_math.classify(delta) == "drift" and _rank(ga) > _rank(gb) and _is_minor_drift(ga, gb, total):
                    _record(inconsistencies, f"colors.{a}", ha, hb, gb["screens"], [r["ref"] for r in _color_records(tokens[b], files)],
                            {"deltaE": round(delta, 2), "mergedToken": f"colors.{b}"})
                    del tokens[b]
                    for group in ("components", "variants"):
                        if group in data:
                            data[group] = _rewrite_references(data[group], f"colors.{b}", f"colors.{a}")
                    changed = True
                elif color_math.classify(delta) != "distinct" and sorted([a, b]) not in near:
                    near.append(sorted([a, b]))
    return [[f"colors.{a}", f"colors.{b}"] for a, b in near if a in tokens and b in tokens]


# ---------------------------------------------------------------------------

def normalize_tokens(data: dict, platform: Optional[str] = None) -> dict[str, Any]:
    platform = platform or detected_platform(data)
    files = _files_by_observation(data)
    total = _screen_count(data)
    # Keep earlier records: settled drift samples were moved out of their tokens, so a rerun
    # cannot rediscover them. _record() deduplicates findings that are found again.
    inconsistencies = [e for e in data.get("inconsistencies", []) if isinstance(e, dict)]
    problems: dict[str, str] = {}
    for category in ("spacing", "rounded"):
        for key, item in list((data.get(category) or {}).items()):
            if isinstance(item, dict):
                problem = _resolve_numeric_token(item, f"{category}.{key}", category, platform, files, total, inconsistencies)
                if problem:
                    problems[f"{category}.{key}"] = problem
        _merge_numeric_tokens(data, category, files, total, inconsistencies)
    if any(isinstance(o, dict) and isinstance(o.get("text"), dict) and "metrics" in o["text"]
           for o in data.get("source", {}).get("observations", [])):
        build_type_scale(data, platform, files, total, inconsistencies)
    for key, item in list((data.get("colors") or {}).items()):
        if isinstance(item, dict):
            problem = _resolve_color_token(item, f"colors.{key}", files, inconsistencies)
            if problem:
                problems[f"colors.{key}"] = problem
    near_colors = _merge_color_tokens(data, files, total, inconsistencies)
    data["inconsistencies"] = inconsistencies
    merges: list[list[str]] = []
    for category in ("spacing", "rounded"):
        by_value: dict[str, list[str]] = {}
        for key, item in (data.get(category) or {}).items():
            if isinstance(item, dict) and isinstance(item.get("normalized"), dict):
                by_value.setdefault(str(item["normalized"]["value"]), []).append(f"{category}.{key}")
        merges += [paths for paths in by_value.values() if len(paths) > 1]
    return {"platform": platform, "problems": problems, "mergeCandidates": merges, "nearColors": near_colors,
            "inconsistencies": inconsistencies}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tokens", type=Path)
    parser.add_argument("--output", type=Path, help="defaults to overwriting the input")
    parser.add_argument("--platform", choices=sorted(TYPE_RAMPS), help="type ramp for font sizes; defaults to source.detected.platform")
    args = parser.parse_args()
    data = json.loads(args.tokens.read_text(encoding="utf-8"))
    report = normalize_tokens(data, args.platform)
    output = args.output or args.tokens
    output.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for category in ("spacing", "rounded"):
        for key, item in (data.get(category) or {}).items():
            if isinstance(item, dict) and isinstance(item.get("normalized"), dict):
                m, n = item["measured"], item["normalized"]
                print(f"{category}.{key}: {m['value']} ±{max(MIN_UNCERTAINTY_PT, m['uncertainty'])} ({m['samples']} samples) -> {n['value']} [{n['rule']}]")
    for key, item in (data.get("typography") or {}).items():
        if isinstance(item, dict) and isinstance(item.get("measured"), dict):
            print(f"typography.{key}: {item['measured']['value']} -> {item['fontSize']} weight {item.get('fontWeight', '?')} "
                  f"line {item.get('lineHeight', '-')} ({item['measured']['samples']} runs: {', '.join(item.get('roles', []))})")
    for entry in report["inconsistencies"]:
        variants = ", ".join(f"{v['value']} on {', '.join(v['screens'])}" for v in entry.get("variants", []))
        print(f"inconsistency: {entry['path']} canonical {entry['canonical']}; recorded drift: {variants}")
    for key, item in (data.get("colors") or {}).items():
        if isinstance(item, dict) and isinstance(item.get("measured"), dict) and item["measured"].get("noiseOf"):
            print(f"noise merge: colors.{key} now uses the value of {item['measured']['noiseOf']} ({item['value']}); they never share a screenshot")
    for paths in report["mergeCandidates"]:
        print(f"merge candidate: {', '.join(paths)} normalize to the same value; merge unless the screenshots show distinct roles")
    for pair in report["nearColors"]:
        print(f"near colors: {', '.join(pair)} differ by less than {color_math.DRIFT_DE} dE but share screens; merge or explain")
    for path, problem in report["problems"].items():
        print(f"needs attention: {path}: {problem}", file=sys.stderr)
    return 2 if report["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
