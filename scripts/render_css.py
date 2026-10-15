#!/usr/bin/env python3
"""Render design-tokens.css (CSS custom properties) from design-tokens.json.

One CSS px equals one logical point, so token values are used unchanged.
Regenerate after every change to the JSON; never edit the CSS by hand.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

TYPE_PROPS = (("fontFamily", "font-family"), ("fontSize", "font-size"), ("fontWeight", "font-weight"),
              ("lineHeight", "line-height"), ("letterSpacing", "letter-spacing"))


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", str(name).lower()).strip("-")


def css_value(value: Any) -> str | None:
    if value is None or isinstance(value, (dict, list)):
        return None
    text = str(value).strip()
    if not text or text.lower() == "unknown":
        return None
    reference = re.fullmatch(r"\{([a-z]+)\.([^{}]+)\}", text)
    if reference:
        group = {"colors": "color", "spacing": "spacing", "rounded": "radius", "elevation": "elevation"}.get(reference.group(1), reference.group(1))
        return f"var(--{group}-{slug(reference.group(2))})"
    return text


def render(data: dict) -> str:
    lines = ["/* Generated from design-tokens.json by render_css.py. Values are logical points (1 CSS px = 1 pt). */", ":root {"]
    for group, prefix in (("colors", "color"), ("spacing", "spacing"), ("rounded", "radius"), ("elevation", "elevation")):
        for key, item in (data.get(group) or {}).items():
            if isinstance(item, dict) and (value := css_value(item.get("value"))):
                lines.append(f"  --{prefix}-{slug(key)}: {value};")
    for key, item in (data.get("typography") or {}).items():
        if not isinstance(item, dict):
            continue
        for prop, css in TYPE_PROPS:
            if (value := css_value(item.get(prop))):
                lines.append(f"  --{css}-{slug(key)}: {value};")
    lines.append("}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tokens", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(render(json.loads(args.tokens.read_text(encoding="utf-8"))), encoding="utf-8")
    print(f"Wrote CSS custom properties to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
