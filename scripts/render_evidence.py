#!/usr/bin/env python3
"""Render extraction-evidence.md, the provenance ledger, from design-tokens.json.

It lists every source image with its scale, every observation (included and
excluded), the samples behind each token with measured -> normalized values,
settled drift, conflicts and unknowns. Regenerate it after every change to the
JSON; never edit it by hand.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _text(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("en") or value.get("zh-CN") or next(iter(value.values()), ""))
    return "" if value is None else str(value)


def _cell(value: Any) -> str:
    return _text(value).replace("|", "\\|").replace("\n", " ")


def render(data: dict) -> str:
    source = data.get("source", {}) if isinstance(data.get("source"), dict) else {}
    lines = [f"# Extraction evidence: {_text(data.get('name')) or 'design system'}", "",
             "Generated from `design-tokens.json` by `render_evidence.py`. Coordinates are source pixels; values are logical points.", ""]

    viewports = {v.get("file"): v for v in source.get("normalization", {}).get("viewports", []) if isinstance(v, dict)}
    lines += ["## Sources", "", "| Image | Size (px) | px per pt | Width (pt) | Scale method | Confidence |", "|---|---|---|---|---|---|"]
    for image in source.get("images", []):
        if not isinstance(image, dict):
            continue
        v = viewports.get(image.get("file"), {})
        lines.append(f"| {_cell(image.get('file'))} | {image.get('width', '?')}×{image.get('height', '?')} | {v.get('pxPerPt', '—')} | "
                     f"{v.get('logicalWidthPt', '—')} | {_cell(v.get('method', '—'))} | {v.get('confidence', '—')} |")
    for v in viewports.values():
        for note in v.get("notes", []) or []:
            lines.append(f"- {_cell(v.get('file'))}: {_cell(note)}")
    lines.append("")

    observations = [o for o in source.get("observations", []) if isinstance(o, dict)]
    lines += ["## Observations", "", f"{sum(1 for o in observations if o.get('included'))} included, "
              f"{sum(1 for o in observations if not o.get('included'))} excluded.", "",
              "| ID | Image | Kind | Included | Source bounds (px) | Description |", "|---|---|---|---|---|---|"]
    for o in observations:
        raw = o.get("rawBoundsPx") or {}
        bounds = f"{raw.get('x', '?')},{raw.get('y', '?')} {raw.get('width', '?')}×{raw.get('height', '?')}" if raw else "—"
        description = o.get("description") or (o.get("text") or {}).get("content", "")
        lines.append(f"| {_cell(o.get('id'))} | {_cell(o.get('file'))} | {_cell(o.get('subject') or o.get('kind'))} | "
                     f"{'yes' if o.get('included') else 'no'} | {bounds} | {_cell(description)} |")
    lines.append("")

    lines += ["## Token evidence", ""]
    for group in ("colors", "spacing", "rounded", "typography", "elevation"):
        tokens = data.get(group) or {}
        if not tokens:
            continue
        lines += [f"### {group}", ""]
        for key, item in tokens.items():
            if not isinstance(item, dict):
                continue
            value = item.get("fontSize") if group == "typography" else item.get("value")
            measured, normalized = item.get("measured") or {}, item.get("normalized") or {}
            layer = ""
            if isinstance(measured.get("value"), (int, float)) and normalized:
                layer = f" (measured {measured['value']} ± {measured.get('uncertainty', '?')}, {measured.get('samples', '?')} samples → {normalized.get('value')} by {normalized.get('rule')})"
            roles = f"; used for {', '.join(map(str, item['roles']))}" if isinstance(item.get("roles"), list) else ""
            lines.append(f"- **{group}.{key}** = `{value}`{layer}{roles} — {item.get('evidence', 'unknown')}, confidence {item.get('confidence', '?')}")
            samples = (item.get("measurement") or {}).get("samples", []) if isinstance(item.get("measurement"), dict) else []
            for sample in samples:
                if isinstance(sample, dict):
                    shown = sample.get("value", sample.get("canonicalPx"))
                    lines.append(f"  - `{shown}` from {sample.get('evidenceRef')} ({sample.get('method', 'sampled')})")
            if not samples:
                lines.append(f"  - evidence: {', '.join(map(str, item.get('evidenceRefs', []))) or 'none'}")
        lines.append("")

    drift = data.get("inconsistencies") or []
    lines += ["## Settled drift", ""]
    if not drift:
        lines.append("- None.")
    for entry in drift:
        if isinstance(entry, dict):
            for v in entry.get("variants", []):
                lines.append(f"- {entry.get('path')}: canonical `{entry.get('canonical')}`; `{v.get('value')}` on {', '.join(v.get('screens', []))} "
                             f"({', '.join(v.get('evidenceRefs', []))}){' merged from ' + v['mergedToken'] if v.get('mergedToken') else ''}")
    lines.append("")

    lines += ["## Conflicts", ""]
    conflicts = data.get("conflicts") or []
    if not conflicts:
        lines.append("- None.")
    for c in conflicts:
        if isinstance(c, dict):
            candidates = "; ".join(f"`{cand.get('value')}` ({', '.join(cand.get('evidenceRefs', []))})" for cand in c.get("candidates", []) if isinstance(cand, dict))
            lines.append(f"- {c.get('path', c.get('id'))} [{c.get('impact', '?')}, {c.get('resolutionStatus', '?')}]: {_text(c.get('reason'))} {candidates}")
    lines.append("")

    lines += ["## Unknowns", ""]
    unknowns = data.get("unknowns") or []
    if not unknowns:
        lines.append("- None.")
    for u in unknowns:
        lines.append(f"- {u.get('path', '') + ': ' if isinstance(u, dict) and u.get('path') else ''}{_text(u.get('reason') if isinstance(u, dict) else u)}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tokens", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(render(json.loads(args.tokens.read_text(encoding="utf-8"))), encoding="utf-8")
    print(f"Wrote evidence ledger to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
