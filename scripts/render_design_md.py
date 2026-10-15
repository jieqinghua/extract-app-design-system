#!/usr/bin/env python3
"""Render the complete normative DESIGN.md projection from design-tokens.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


TOKEN_GROUPS = ("colors", "typography", "spacing", "rounded", "elevation")


def localized(value: Any, locale: str = "en", fallback: str = "") -> str:
    if isinstance(value, dict):
        selected = value.get(locale) or value.get("zh-CN") or value.get("en")
        return str(selected if selected is not None else fallback)
    return fallback if value is None else str(value)


def scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "null"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)


def yaml_lines(value: Any, indent: int = 0) -> list[str]:
    prefix = " " * indent
    if isinstance(value, dict):
        lines: list[str] = []
        for key, child in value.items():
            if isinstance(child, (dict, list)):
                lines.append(f"{prefix}{key}:")
                lines.extend(yaml_lines(child, indent + 2))
            else:
                lines.append(f"{prefix}{key}: {scalar(child)}")
        return lines
    if isinstance(value, list):
        lines = []
        for child in value:
            if isinstance(child, dict):
                first, *rest = list(child.items())
                key, item = first
                if isinstance(item, (dict, list)):
                    lines.append(f"{prefix}- {key}:")
                    lines.extend(yaml_lines(item, indent + 4))
                else:
                    lines.append(f"{prefix}- {key}: {scalar(item)}")
                lines.extend(yaml_lines(dict(rest), indent + 2))
            elif isinstance(child, list):
                lines.append(f"{prefix}-")
                lines.extend(yaml_lines(child, indent + 2))
            else:
                lines.append(f"{prefix}- {scalar(child)}")
        return lines
    return [f"{prefix}{scalar(value)}"]


def normative_model(data: dict) -> dict:
    model: dict[str, Any] = {}
    for group in TOKEN_GROUPS:
        model[group] = {}
        for key, item in data.get(group, {}).items() if isinstance(data.get(group), dict) else []:
            if not isinstance(item, dict):
                continue
            model[group][key] = {name: value for name, value in item.items() if name not in {"evidenceRefs", "confidence"}}
    model["components"] = {}
    for key, item in data.get("components", {}).items() if isinstance(data.get("components"), dict) else []:
        if not isinstance(item, dict):
            continue
        model["components"][key] = {
            "kind": item.get("kind", "unknown"),
            "properties": item.get("properties", {}),
            "visibleStates": [instance.get("state", "visible") for instance in item.get("instances", []) if isinstance(instance, dict)],
            "variants": {
                str(variant_key): {
                    "properties": variant.get("properties", {}),
                    "visibleStates": [instance.get("state", "visible") for instance in variant.get("instances", []) if isinstance(instance, dict)],
                }
                for variant_key, variant in item.get("variants", {}).items()
                if isinstance(item.get("variants"), dict) and isinstance(variant, dict)
            },
        }
    model["variants"] = data.get("variants", {})
    return model


def marker(path: str) -> str:
    return f'<!-- design-path: {path} -->'


def section_note(documentation: dict, key: str, default: str = "Not observed in the supplied screenshots.") -> str:
    item = documentation.get(key, {}) if isinstance(documentation, dict) else {}
    if isinstance(item, dict):
        status = item.get("status")
        summary = localized(item.get("summary"), "en", default)
        return f"**Status:** `{status}`. {summary}" if status else summary
    return localized(item, "en", default)


def render(data: dict) -> str:
    documentation = data.get("documentation", {}) if isinstance(data.get("documentation"), dict) else {}
    frontmatter = {
        "version": data.get("version", "0.3"),
        "status": data.get("status", "draft"),
        "name": data.get("name", "Untitled design system"),
        "description": localized(data.get("description"), "en"),
        "normative": normative_model(data),
    }
    lines = ["---", *yaml_lines(frontmatter), "---", "", "# Design system", ""]

    lines += ["## Overview & Scope", "", localized(documentation.get("scope"), "en", localized(data.get("description"), "en")), ""]

    lines += ["## Design Principles", ""]
    principles = documentation.get("principles", []) if isinstance(documentation.get("principles"), list) else []
    if principles:
        for index, item in enumerate(principles):
            if isinstance(item, dict):
                principle_id = item.get("id") or f"principle-{index + 1}"
                title = item.get("title") or principle_id
                statement = item.get("statement") or item.get("summary")
                path = f"principles.{principle_id}"
                lines += [marker(path), f"- **{localized(title, 'en', str(principle_id))}** — {localized(statement, 'en')} (`{item.get('evidence', 'unknown')}`)"]
    else:
        lines.append("- Not observed in the supplied screenshots.")
    lines.append("")

    lines += ["## Token Architecture", "", section_note(documentation, "tokenArchitecture", "Tokens are grouped as global visual primitives, component references, and explicit variants."), ""]

    lines += ["## Colors", ""]
    for key, item in data.get("colors", {}).items():
        lines += [marker(f"colors.{key}"), f"- **{key}**: `{item.get('value', 'unknown')}` — {localized(item.get('role'), 'en', 'Observed color role.')} (`{item.get('evidence', 'unknown')}`)"]
    if not data.get("colors"): lines.append("- Not observed.")
    lines.append("")

    lines += ["## Typography", ""]
    style_fields = ("fontFamily", "fontSize", "fontWeight", "lineHeight", "letterSpacing", "fontSizeRange")
    for key, item in data.get("typography", {}).items():
        values = ", ".join(f"{name}=`{item[name]}`" for name in style_fields if name in item)
        roles = item.get("roles") if isinstance(item.get("roles"), list) else []
        used = f" — used for {', '.join(str(role) for role in roles)}" if roles else ""
        lines += [marker(f"typography.{key}"), f"- **{key}**: {values}{used} (`{item.get('evidence', 'unknown')}`)"]
    if not data.get("typography"): lines.append("- Not observed.")
    lines.append("")

    lines += ["## Layout & Spacing", ""]
    for key, item in data.get("spacing", {}).items():
        lines += [marker(f"spacing.{key}"), f"- **{key}**: `{item.get('value', 'unknown')}` (`{item.get('evidence', 'unknown')}`)"]
    if not data.get("spacing"): lines.append("- Not observed.")
    lines.append("")

    lines += ["## Shapes, Borders & Elevation", ""]
    for group, label in (("rounded", "Radius"), ("elevation", "Elevation")):
        for key, item in data.get(group, {}).items():
            lines += [marker(f"{group}.{key}"), f"- **{label} / {key}**: `{item.get('value', 'unknown')}` (`{item.get('evidence', 'unknown')}`)"]
    if not data.get("rounded") and not data.get("elevation"): lines.append("- Not observed.")
    lines.append("")

    for heading, key in (("Iconography & Imagery", "iconographyAndImagery"), ("Motion", "motion")):
        lines += [f"## {heading}", "", section_note(documentation, key), ""]

    lines += ["## Components", ""]
    for key, item in data.get("components", {}).items():
        props = ", ".join(f"{name}=`{value}`" for name, value in item.get("properties", {}).items())
        states = ", ".join(str(instance.get("state", "visible")) for instance in item.get("instances", []) if isinstance(instance, dict))
        lines += [marker(f"components.{key}"), f"- **{key}** (`{item.get('kind', 'unknown')}`): {props}. Visible states: `{states or 'unknown'}`. (`{item.get('evidence', 'unknown')}`)"]
        for variant_key, variant in item.get("variants", {}).items() if isinstance(item.get("variants"), dict) else []:
            if not isinstance(variant, dict):
                continue
            variant_props = ", ".join(f"{name}=`{value}`" for name, value in variant.get("properties", {}).items())
            variant_states = ", ".join(str(instance.get("state", "visible")) for instance in variant.get("instances", []) if isinstance(instance, dict))
            lines += [marker(f"components.{key}.variants.{variant_key}"), f"- **{key} / {variant_key}**: {variant_props}. Visible states: `{variant_states or 'unknown'}`. (`{variant.get('evidence', 'unknown')}`)"]
    if not data.get("components"): lines.append("- Not observed.")
    lines.append("")

    lines += ["## Patterns & Templates", "", section_note(documentation, "patternsAndTemplates"), ""]
    lines += ["## Accessibility", "", section_note(documentation, "accessibility"), ""]
    lines += ["## Localization", "", section_note(documentation, "localization"), ""]
    lines += ["## Themes & Platform Variants", "", section_note(documentation, "themesAndPlatforms")]
    for key, item in data.get("variants", {}).items() if isinstance(data.get("variants"), dict) else []:
        lines += [marker(f"variants.{key}"), f"- **{key}**: `{json.dumps(item, ensure_ascii=False, sort_keys=True)}`"]
    if not data.get("variants"):
        lines.append("- No explicit variants recorded.")
    lines.append("")

    included = sum(1 for item in data.get("source", {}).get("observations", []) if isinstance(item, dict) and item.get("included"))
    excluded = sum(1 for item in data.get("source", {}).get("observations", []) if isinstance(item, dict) and not item.get("included"))
    lines += ["## Evidence Summary", "", f"{included} included observations and {excluded} excluded regions are recorded in `design-tokens.json` and `extraction-evidence.md`.", ""]

    lines += ["## Conflicts & Unknowns", ""]
    conflicts = data.get("conflicts", []) if isinstance(data.get("conflicts"), list) else []
    unknowns = data.get("unknowns", []) if isinstance(data.get("unknowns"), list) else []
    drift = data.get("inconsistencies", []) if isinstance(data.get("inconsistencies"), list) else []
    if not conflicts and not unknowns and not drift:
        lines.append("- No unresolved conflicts or unknowns.")
    for item in drift:
        if isinstance(item, dict):
            seen = "; ".join(f"`{v.get('value')}` on {', '.join(v.get('screens', [])) or 'unknown screens'}"
                             for v in item.get("variants", []) if isinstance(v, dict))
            lines.append(f"- **Drift `{item.get('path', 'unknown')}`**: use `{item.get('canonical')}`; some screens deviate: {seen} (`{item.get('handling', 'recorded')}`)")
    for item in conflicts:
        if isinstance(item, dict): lines.append(f"- **Conflict `{item.get('path', item.get('id', 'unknown'))}`**: {localized(item.get('reason'), 'en')} (`{item.get('resolutionStatus', 'unknown')}`)")
    for item in unknowns:
        if isinstance(item, dict): lines.append(f"- **Unknown `{item.get('path', 'unknown')}`**: {localized(item.get('reason'), 'en')}")
    lines.append("")

    lines += ["## Do's and Don'ts", ""]
    for item in documentation.get("dos", []) if isinstance(documentation.get("dos"), list) else []:
        lines.append(f"- Do: {localized(item, 'en')}")
    for item in documentation.get("donts", []) if isinstance(documentation.get("donts"), list) else []:
        lines.append(f"- Don't: {localized(item, 'en')}")
    if not documentation.get("dos") and not documentation.get("donts"): lines.append("- No additional evidence-backed guidance recorded.")
    lines.append("")

    lines += ["## Versioning & Deprecation", "", section_note(documentation, "versioning", f"Package version {data.get('version', 'unknown')}; status `{data.get('status', 'draft')}`. No deprecations recorded."), ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tokens", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.tokens.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render(data), encoding="utf-8")
    print(f"Wrote DESIGN.md to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
