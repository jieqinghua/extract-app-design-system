#!/usr/bin/env python3
"""Validate evidence integrity and cross-file consistency of a design package."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

try:
    from .render_design_md import render as render_design_md
    from .render_preview import render as render_preview, rounded_dimension
except ImportError:
    from render_design_md import render as render_design_md
    from render_preview import render as render_preview, rounded_dimension


REQUIRED_FILES = {
    "DESIGN.md",
    "design-tokens.json",
    "design-tokens.css",
    "design-preview.html",
    "extraction-evidence.md",
    "design-overrides.md",
    "source-manifest.json",
}
REQUIRED_HEADINGS = [
    "## Overview & Scope",
    "## Design Principles",
    "## Token Architecture",
    "## Colors",
    "## Typography",
    "## Layout & Spacing",
    "## Shapes, Borders & Elevation",
    "## Iconography & Imagery",
    "## Motion",
    "## Components",
    "## Patterns & Templates",
    "## Accessibility",
    "## Localization",
    "## Themes & Platform Variants",
    "## Evidence Summary",
    "## Conflicts & Unknowns",
    "## Do's and Don'ts",
    "## Versioning & Deprecation",
]
EVIDENCE = {"measured", "inferred", "confirmed", "unknown"}
GROUPS = ("colors", "typography", "spacing", "rounded", "elevation", "components")
OBSERVATION_KINDS = {"app-ui", "system-ui", "device-frame", "watermark", "mobbin-footer", "content-media", "unknown"}
SUPPORTED_COMPONENT_KINDS = {"button", "search", "input", "tab", "card", "icon-button", "navigation", "sheet"}
VERSIONS = ("0.1", "0.2", "0.3", "0.4", "0.5")
MEASURED_VERSIONS = {"0.4", "0.5"}
CURRENT_VERSION = "0.5"
DIMENSION_UNITS = {"0.4": "px@390", "0.5": "pt"}


def group_tokens(tokens: dict):
    for group in GROUPS:
        value = tokens.get(group, {})
        if not isinstance(value, dict):
            continue
        for key, item in value.items():
            if isinstance(item, dict):
                yield group, str(key), item


def validate_evidence_state(item: dict, path: str, errors: list[str]) -> None:
    evidence = item.get("evidence")
    if evidence not in EVIDENCE:
        errors.append(f"{path}.evidence must be one of {sorted(EVIDENCE)}")
    confidence = item.get("confidence")
    if not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
        errors.append(f"{path}.confidence must be numeric")
    elif not 0 <= confidence <= 1:
        errors.append(f"{path}.confidence must be between 0 and 1")


def bounds_are_normalized(bounds: Any) -> bool:
    if not isinstance(bounds, dict):
        return False
    values = [bounds.get(name) for name in ("x", "y", "width", "height")]
    if any(not isinstance(value, (int, float)) or isinstance(value, bool) for value in values):
        return False
    x, y, width, height = values
    return 0 <= x <= 1 and 0 <= y <= 1 and 0 < width <= 1 and 0 < height <= 1 and x + width <= 1.000001 and y + height <= 1.000001


def pixel_bounds_are_valid(bounds: Any, allow_negative_origin: bool = False) -> bool:
    if not isinstance(bounds, dict):
        return False
    values = [bounds.get(name) for name in ("x", "y", "width", "height")]
    if any(not isinstance(value, (int, float)) or isinstance(value, bool) for value in values):
        return False
    x, y, width, height = values
    origin_valid = True if allow_negative_origin else x >= 0 and y >= 0
    return origin_valid and width > 0 and height > 0


def validate_dimension_measurement(item: dict, path: str, refs: list[str], observations_by_id: dict[str, dict], errors: list[str], unit: str, typography: bool = False) -> None:
    if item.get("unit") != unit:
        errors.append(f"{path}.unit must be {unit}")
    measurement = item.get("measurement")
    if not isinstance(measurement, dict):
        errors.append(f"{path}.measurement is required for measured dimensions")
        return
    samples = measurement.get("samples")
    if not isinstance(samples, list) or not samples:
        errors.append(f"{path}.measurement.samples must contain instance measurements")
        return
    for index, sample in enumerate(samples):
        sample_path = f"{path}.measurement.samples[{index}]"
        if not isinstance(sample, dict):
            errors.append(f"{sample_path} must be an object")
            continue
        ref = sample.get("evidenceRef")
        if ref not in refs:
            errors.append(f"{sample_path}.evidenceRef must be listed in {path}.evidenceRefs")
        observation = observations_by_id.get(ref)
        if observation is None or not observation.get("included") or observation.get("kind") == "content-media":
            errors.append(f"{sample_path} must reference included non-content App evidence")
        value = sample.get("canonicalPx")
        candidate_range = sample.get("candidateRangePx")
        if not isinstance(value, (int, float)) and not (
            isinstance(candidate_range, list)
            and len(candidate_range) == 2
            and all(isinstance(part, (int, float)) and not isinstance(part, bool) for part in candidate_range)
        ):
            errors.append(f"{sample_path} requires canonicalPx or a two-value candidateRangePx")
        if not isinstance(sample.get("method"), str) or not sample.get("method"):
            errors.append(f"{sample_path}.method is required")
        uncertainty = sample.get("uncertaintyPx")
        if not isinstance(uncertainty, (int, float)) or isinstance(uncertainty, bool) or uncertainty < 0:
            errors.append(f"{sample_path}.uncertaintyPx must be non-negative")
        if typography and not any(marker in str(sample.get("method")) for marker in ("render-fit", "ink-height")):
            errors.append(f"{sample_path}.method must use render-fit or local ink-height clustering for typography")
    aggregation = measurement.get("aggregation")
    if aggregation not in {"single", "median-within-tolerance", "reconstruction-fit", "candidate-range"}:
        errors.append(f"{path}.measurement.aggregation is invalid")
    residual = measurement.get("fitResidualPx")
    if residual is not None and (not isinstance(residual, (int, float)) or isinstance(residual, bool) or residual < 0):
        errors.append(f"{path}.measurement.fitResidualPx must be non-negative")
    if typography and residual is not None and residual > 1.5:
        errors.append(f"{path}.measurement.fitResidualPx exceeds the 1.5{unit} typography gate")


def validate_normalized_value(item: dict, path: str, errors: list[str], field: str = "value") -> None:
    """Schema 0.5: a tidy value may only come from inside the measured uncertainty interval."""
    measured, normalized = item.get("measured"), item.get("normalized")
    if not isinstance(measured, dict) or not isinstance(normalized, dict):
        errors.append(f"{path} requires measured and normalized layers; run normalize_values.py")
        return
    m_value, uncertainty, n_value = measured.get("value"), measured.get("uncertainty"), normalized.get("value")
    if not isinstance(m_value, (int, float)) or not isinstance(uncertainty, (int, float)):
        errors.append(f"{path}.measured requires numeric value and uncertainty")
        return
    if not isinstance(normalized.get("rule"), str) or not normalized.get("rule"):
        errors.append(f"{path}.normalized.rule must name the snapping rule")
    if n_value == "full":
        if item.get("value") != "9999px":
            errors.append(f"{path}.value must be 9999px for a full radius")
        return
    if not isinstance(n_value, (int, float)) or isinstance(n_value, bool):
        errors.append(f"{path}.normalized.value must be a number or full")
        return
    if isinstance(measured.get("controlHeightsPt"), list) and n_value == "full":
        return
    if abs(n_value - m_value) > max(0.5, uncertainty) + 1e-6:
        errors.append(f"{path}.normalized.value {n_value} is outside the measured interval {m_value} ± {max(0.5, uncertainty)}; do not move a value further than its uncertainty")
    value = re.fullmatch(r"(-?\d+(?:\.\d+)?)px", str(item.get(field, "")))
    if not value or abs(float(value.group(1)) - n_value) > 1e-6:
        errors.append(f"{path}.{field} must equal the normalized value ({n_value}px)")


def validate_color_samples(item: dict, path: str, refs: list[str], errors: list[str]) -> None:
    """Schema 0.5: a measured color lists the sampled value of every instance."""
    if item.get("evidence") != "measured":
        return
    measurement = item.get("measurement")
    samples = measurement.get("samples") if isinstance(measurement, dict) else None
    if not isinstance(samples, list) or not samples:
        errors.append(f"{path}.measurement.samples must list each sampled instance ({{evidenceRef, value}}) for a measured color")
        return
    for index, sample in enumerate(samples):
        if not isinstance(sample, dict) or not re.fullmatch(r"#?[0-9A-Fa-f]{6}", str(sample.get("value", ""))):
            errors.append(f"{path}.measurement.samples[{index}].value must be a #RRGGBB color")
        elif sample.get("evidenceRef") not in refs:
            errors.append(f"{path}.measurement.samples[{index}].evidenceRef must be listed in {path}.evidenceRefs")


def validate_inconsistencies(tokens: dict, observations_by_id: dict[str, dict], errors: list[str]) -> None:
    entries = tokens.get("inconsistencies", [])
    if not isinstance(entries, list):
        errors.append("inconsistencies must be a list")
        return
    for index, entry in enumerate(entries):
        path = f"inconsistencies[{index}]"
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or "canonical" not in entry:
            errors.append(f"{path} requires path and canonical")
            continue
        variants = entry.get("variants")
        if not isinstance(variants, list) or not variants:
            errors.append(f"{path}.variants must list the deviating values")
            continue
        for v_index, variant in enumerate(variants):
            refs = variant.get("evidenceRefs", []) if isinstance(variant, dict) else []
            if not refs or any(ref not in observations_by_id for ref in refs):
                errors.append(f"{path}.variants[{v_index}].evidenceRefs must cite existing observations")


def validate_typography_text_evidence(item: dict, path: str, refs: list[str], observations_by_id: dict[str, dict], errors: list[str], unit: str = "pt", type_scale: bool = False) -> None:
    """Require typography tokens to cite one tight, single-style text run per sample.

    Component-level regions remain valid evidence for components, colors, and spacing,
    but cannot establish a typography token because they commonly contain several text
    styles (for example input value, placeholder, counter, and helper copy).
    """
    measurement = item.get("measurement")
    samples = measurement.get("samples", []) if isinstance(measurement, dict) else []
    roles: list[str] = []
    numeric_samples: list[tuple[float, float]] = []
    for index, sample in enumerate(samples):
        if not isinstance(sample, dict):
            continue
        sample_path = f"{path}.measurement.samples[{index}]"
        ref = sample.get("evidenceRef")
        observation = observations_by_id.get(ref)
        if observation is None:
            continue
        if observation.get("subject") != "text":
            errors.append(f"{sample_path} must reference an observation with subject: text, not a component or page region")
            continue
        text = observation.get("text")
        if not isinstance(text, dict):
            errors.append(f"{sample_path} text observation must include text metadata")
            continue
        role = text.get("role")
        if not isinstance(role, str) or not role.strip():
            errors.append(f"{sample_path} text observation requires text.role")
        else:
            roles.append(role)
        if text.get("scope") != "single-style-run":
            errors.append(f"{sample_path} text observation must declare text.scope: single-style-run")
        value = sample.get("canonicalPx")
        uncertainty = sample.get("uncertaintyPx")
        if isinstance(value, (int, float)) and not isinstance(value, bool) and isinstance(uncertainty, (int, float)) and not isinstance(uncertainty, bool):
            numeric_samples.append((float(value), float(uncertainty)))

    # Schema 0.5 groups text runs into type-scale levels, so one level may serve several roles.
    if roles and len(set(roles)) != 1 and not type_scale:
        errors.append(f"{path} typography samples must share one text.role; split visible roles into separate tokens")

    aggregation = measurement.get("aggregation") if isinstance(measurement, dict) else None
    if aggregation == "single" and len(samples) != 1:
        errors.append(f"{path}.measurement.aggregation single requires exactly one text sample")
    if aggregation == "median-within-tolerance":
        if len(numeric_samples) != len(samples):
            errors.append(f"{path}.measurement.aggregation median-within-tolerance requires numeric canonicalPx for every sample")
            return
        normalized = item.get("normalized", {}).get("value") if isinstance(item.get("normalized"), dict) else None
        if type_scale and isinstance(normalized, (int, float)):
            # A type-scale level: every run must be consistent with the level's size on its own.
            for value, uncertainty in numeric_samples:
                if abs(value - normalized) > max(0.5, uncertainty) + 1e-9:
                    errors.append(f"{path} sample {value} is further than its uncertainty from the level size {normalized}; it belongs to another level")
            return
        values = [value for value, _ in numeric_samples]
        if values and max(values) - min(values) > 1.0 + 1e-9:
            errors.append(f"{path} typography samples differ by more than 1{unit}; split them or record a conflict")
        if numeric_samples:
            lower = max(value - uncertainty for value, uncertainty in numeric_samples)
            upper = min(value + uncertainty for value, uncertainty in numeric_samples)
            if lower > upper + 1e-9:
                errors.append(f"{path} typography sample uncertainty intervals do not overlap; split them or record a conflict")


def get_path(data: dict, path: str) -> Any:
    current: Any = data
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def referenced_literals(tokens: dict) -> set[str]:
    literals: set[str] = set()
    for group, _, item in group_tokens(tokens):
        values: list[Any] = []
        if group in {"colors", "spacing", "rounded"}:
            values.append(item.get("value"))
        elif group == "typography":
            values.extend(item.get(name) for name in ("fontFamily", "fontSize", "fontWeight", "lineHeight", "letterSpacing"))
        for value in values:
            if value is None or isinstance(value, (dict, list)):
                continue
            text = str(value)
            if text and text.lower() != "unknown" and not re.fullmatch(r"\{[^{}]+\}", text):
                literals.add(text)
    return literals


def validation_warnings(package: Path) -> list[str]:
    token_file = package / "design-tokens.json"
    if not token_file.is_file():
        return []
    try:
        tokens = json.loads(token_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    version = tokens.get("version")
    if version in VERSIONS and version != CURRENT_VERSION:
        return [f"schema {version} is legacy; migrate to {CURRENT_VERSION} for logical-point measurement validation"]
    return []


def validate(package: Path, final: bool = False) -> list[str]:
    errors: list[str] = []
    if not package.is_dir():
        return [f"package directory does not exist: {package}"]
    missing = sorted(name for name in REQUIRED_FILES if not (package / name).is_file())
    errors.extend(f"missing required file: {name}" for name in missing)
    if errors:
        return errors

    try:
        tokens = json.loads((package / "design-tokens.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"invalid design-tokens.json: {exc}"]

    version = tokens.get("version")
    if version not in VERSIONS:
        errors.append(f"design-tokens.json version must be one of {', '.join(VERSIONS)}")
    unit = DIMENSION_UNITS.get(version, "pt")
    status = tokens.get("status")
    if status not in {"draft", "confirmed"}:
        errors.append("status must be draft or confirmed")
    if not tokens.get("name"):
        errors.append("name is required")
    for group in GROUPS:
        if not isinstance(tokens.get(group), dict):
            errors.append(f"{group} must be an object")

    source = tokens.get("source", {})
    images = source.get("images", []) if isinstance(source, dict) else []
    if not isinstance(images, list) or not images:
        errors.append("source.images must contain at least one image")

    observations_by_id: dict[str, dict] = {}
    if version in {"0.2", "0.3", "0.4", "0.5"}:
        assets_dir = package / "design-preview-assets"
        if not assets_dir.is_dir():
            errors.append("design-preview-assets must contain the source screenshots used by Preview")
        else:
            for image in images:
                filename = image.get("file") if isinstance(image, dict) else None
                relative = Path(filename) if isinstance(filename, str) else None
                if relative is None or relative.is_absolute() or ".." in relative.parts or not (assets_dir / relative).is_file():
                    errors.append(f"design-preview-assets missing source image: {filename}")
        localization = tokens.get("localization", {})
        if not isinstance(localization, dict) or localization.get("defaultLocale") != "zh-CN":
            errors.append("localization.defaultLocale must be zh-CN")
        if not isinstance(localization.get("supportedLocales"), list) or not {"zh-CN", "en"}.issubset(set(localization.get("supportedLocales", []))):
            errors.append("localization.supportedLocales must include zh-CN and en")

        detected = source.get("detected", {}) if isinstance(source, dict) else {}
        if not isinstance(detected, dict):
            errors.append("source.detected must be an object")
        else:
            for key, item in detected.items():
                if not isinstance(item, dict):
                    errors.append(f"source.detected.{key} must be an object")
                    continue
                validate_evidence_state(item, f"source.detected.{key}", errors)

        observations = source.get("observations", []) if isinstance(source, dict) else []
        if not isinstance(observations, list) or not observations:
            errors.append("source.observations must contain structured region evidence")
            observations = []
        image_files = {item.get("file") for item in images if isinstance(item, dict)}
        for index, observation in enumerate(observations):
            path = f"source.observations[{index}]"
            if not isinstance(observation, dict):
                errors.append(f"{path} must be an object")
                continue
            observation_id = observation.get("id")
            if not isinstance(observation_id, str) or not observation_id:
                errors.append(f"{path}.id is required")
            elif observation_id in observations_by_id:
                errors.append(f"duplicate observation id: {observation_id}")
            else:
                observations_by_id[observation_id] = observation
            if observation.get("file") not in image_files:
                errors.append(f"{path}.file must exist in source.images")
            if observation.get("kind") not in OBSERVATION_KINDS:
                errors.append(f"{path}.kind is invalid")
            if not isinstance(observation.get("included"), bool):
                errors.append(f"{path}.included must be boolean")
            if not bounds_are_normalized(observation.get("bounds")):
                errors.append(f"{path}.bounds must be normalized and remain inside the image")
            if version in MEASURED_VERSIONS:
                if not pixel_bounds_are_valid(observation.get("rawBoundsPx")):
                    errors.append(f"{path}.rawBoundsPx must contain positive source-pixel bounds")
                if not pixel_bounds_are_valid(observation.get("canonicalBoundsPx"), allow_negative_origin=True):
                    errors.append(f"{path}.canonicalBoundsPx must contain {unit} bounds")
                observation_measurement = observation.get("measurement")
                if not isinstance(observation_measurement, dict) or observation_measurement.get("unit") != unit:
                    errors.append(f"{path}.measurement.unit must be {unit}")
        observed_files = {observation.get("file") for observation in observations if isinstance(observation, dict)}
        for file in sorted(file for file in image_files if file and file not in observed_files):
            errors.append(f"source image has no region classification: {file}")

        for group, key, item in group_tokens(tokens):
            path = f"{group}.{key}"
            validate_evidence_state(item, path, errors)
            refs = item.get("evidenceRefs")
            if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) for ref in refs):
                errors.append(f"{path}.evidenceRefs must contain at least one observation id")
                refs = []
            for ref in refs:
                observation = observations_by_id.get(ref)
                if observation is None:
                    errors.append(f"{path}.evidenceRefs contains unknown observation: {ref}")
                elif not observation.get("included"):
                    errors.append(f"{path} must not reference excluded observation: {ref}")
                elif group in {"colors", "typography", "spacing", "rounded"} and observation.get("kind") == "content-media":
                    errors.append(f"{path} must not use content-media pixels as visual-token evidence: {ref}")
            if version in MEASURED_VERSIONS and group in {"spacing", "rounded"}:
                validate_dimension_measurement(item, path, refs, observations_by_id, errors, unit)
                if version == "0.5":
                    validate_normalized_value(item, path, errors)
            if version in MEASURED_VERSIONS and group == "typography":
                validate_dimension_measurement(item, path, refs, observations_by_id, errors, unit, typography=True)
                validate_typography_text_evidence(item, path, refs, observations_by_id, errors, unit, type_scale=version == "0.5")
                if version == "0.5" and str(item.get("fontSize", "unknown")).lower() != "unknown":
                    validate_normalized_value(item, path, errors, field="fontSize")
                if item.get("evidence") == "measured":
                    errors.append(f"{path}.evidence must not be measured because CSS typography is render-fitted")
            if version == "0.5" and group == "colors":
                validate_color_samples(item, path, refs, errors)
            if group == "components":
                if not isinstance(item.get("kind"), str) or not item.get("kind"):
                    errors.append(f"{path}.kind is required")
                properties = item.get("properties", {})
                if not isinstance(properties, dict):
                    errors.append(f"{path}.properties must be an object")
                    properties = {}
                if item.get("kind") in {"tab", "navigation"}:
                    count = properties.get("visibleItemCount")
                    structure = properties.get("itemStructure")
                    active_index = properties.get("activeIndex", 0)
                    active_treatment = properties.get("activeTreatment")
                    if not isinstance(count, int) or isinstance(count, bool) or not 2 <= count <= 6:
                        errors.append(f"{path}.properties.visibleItemCount must be an integer from 2 to 6")
                    if structure not in {"icon-label", "label-only", "icon-only"}:
                        errors.append(f"{path}.properties.itemStructure must describe the visible item anatomy")
                    if not isinstance(active_index, int) or isinstance(active_index, bool) or (isinstance(count, int) and not isinstance(count, bool) and not 0 <= active_index < count):
                        errors.append(f"{path}.properties.activeIndex must identify a visible item")
                    if active_treatment not in {"border", "fill", "underline", "tint", "none"}:
                        errors.append(f"{path}.properties.activeTreatment must record the visible selected-state treatment")
                    if active_treatment == "border":
                        if not properties.get("activeBorderWidth") or not properties.get("activeBorderColor"):
                            errors.append(f"{path}.properties border treatment requires activeBorderWidth and activeBorderColor")
                instances = item.get("instances")
                if not isinstance(instances, list) or not instances:
                    errors.append(f"{path}.instances must contain at least one visible instance")
                else:
                    for index, instance in enumerate(instances):
                        instance_path = f"{path}.instances[{index}]"
                        if not isinstance(instance, dict) or instance.get("evidenceRef") not in refs:
                            errors.append(f"{instance_path}.evidenceRef must be listed in the component evidenceRefs")
                variants = item.get("variants", {})
                if variants is not None and not isinstance(variants, dict):
                    errors.append(f"{path}.variants must be an object")
                    variants = {}
                for variant_key, variant in variants.items():
                    variant_path = f"{path}.variants.{variant_key}"
                    if not isinstance(variant, dict):
                        errors.append(f"{variant_path} must be an object")
                        continue
                    validate_evidence_state(variant, variant_path, errors)
                    variant_refs = variant.get("evidenceRefs")
                    if not isinstance(variant_refs, list) or not variant_refs or any(not isinstance(ref, str) for ref in variant_refs):
                        errors.append(f"{variant_path}.evidenceRefs must contain at least one observation id")
                        variant_refs = []
                    for ref in variant_refs:
                        observation = observations_by_id.get(ref)
                        if observation is None:
                            errors.append(f"{variant_path}.evidenceRefs contains unknown observation: {ref}")
                        elif not observation.get("included"):
                            errors.append(f"{variant_path} must not reference excluded observation: {ref}")
                    variant_kind = variant.get("kind", item.get("kind"))
                    variant_properties = variant.get("properties", {})
                    if not isinstance(variant_properties, dict):
                        errors.append(f"{variant_path}.properties must be an object")
                        variant_properties = {}
                    if variant_kind in {"tab", "navigation"}:
                        count = variant_properties.get("visibleItemCount")
                        structure = variant_properties.get("itemStructure")
                        active_index = variant_properties.get("activeIndex", 0)
                        active_treatment = variant_properties.get("activeTreatment")
                        if not isinstance(count, int) or isinstance(count, bool) or not 2 <= count <= 6:
                            errors.append(f"{variant_path}.properties.visibleItemCount must be an integer from 2 to 6")
                        if structure not in {"icon-label", "label-only", "icon-only"}:
                            errors.append(f"{variant_path}.properties.itemStructure must describe the visible item anatomy")
                        if not isinstance(active_index, int) or isinstance(active_index, bool) or (isinstance(count, int) and not isinstance(count, bool) and not 0 <= active_index < count):
                            errors.append(f"{variant_path}.properties.activeIndex must identify a visible item")
                        if active_treatment not in {"border", "fill", "underline", "tint", "none"}:
                            errors.append(f"{variant_path}.properties.activeTreatment must record the visible selected-state treatment")
                        if active_treatment == "border":
                            if not variant_properties.get("activeBorderWidth") or not variant_properties.get("activeBorderColor"):
                                errors.append(f"{variant_path}.properties border treatment requires activeBorderWidth and activeBorderColor")
                    variant_instances = variant.get("instances")
                    if not isinstance(variant_instances, list) or not variant_instances:
                        errors.append(f"{variant_path}.instances must contain at least one visible instance")
                    else:
                        for index, instance in enumerate(variant_instances):
                            instance_path = f"{variant_path}.instances[{index}]"
                            if not isinstance(instance, dict) or instance.get("evidenceRef") not in variant_refs:
                                errors.append(f"{instance_path}.evidenceRef must be listed in the variant evidenceRefs")

        conflicts = tokens.get("conflicts", [])
        if not isinstance(conflicts, list):
            errors.append("conflicts must be an array")
            conflicts = []
        for index, conflict in enumerate(conflicts):
            path = f"conflicts[{index}]"
            if not isinstance(conflict, dict):
                errors.append(f"{path} must be a structured object")
                continue
            for required in ("id", "path", "impact", "candidates", "resolutionStatus"):
                if required not in conflict:
                    errors.append(f"{path}.{required} is required")
            candidates = conflict.get("candidates", [])
            if not isinstance(candidates, list) or len(candidates) < 2:
                errors.append(f"{path}.candidates must contain at least two values")
                continue
            for candidate_index, candidate in enumerate(candidates):
                candidate_path = f"{path}.candidates[{candidate_index}]"
                refs = candidate.get("evidenceRefs", []) if isinstance(candidate, dict) else []
                if not isinstance(candidate, dict) or "value" not in candidate or not refs:
                    errors.append(f"{candidate_path} requires value and evidenceRefs")
                    continue
                for ref in refs:
                    observation = observations_by_id.get(ref)
                    if observation is None or not observation.get("included"):
                        errors.append(f"{candidate_path} references missing or excluded evidence: {ref}")
            if conflict.get("resolutionStatus") == "needs-confirmation" and isinstance(conflict.get("path"), str) and get_path(tokens, conflict["path"]) is not None:
                errors.append(f"{path} is unresolved but a canonical value still exists at {conflict['path']}")

        confirmation = tokens.get("confirmation", {})
        if not isinstance(confirmation, dict):
            errors.append("confirmation must be an object")
            confirmation = {}
        if status == "confirmed" and confirmation.get("userConfirmed") is not True:
            errors.append("confirmed status requires confirmation.userConfirmed: true")
        unresolved_high = any(
            isinstance(conflict, dict)
            and conflict.get("impact") == "high"
            and conflict.get("resolutionStatus") not in {"resolved", "accepted"}
            for conflict in conflicts
        )
        if final:
            if status != "confirmed":
                errors.append("--final requires status: confirmed")
            if confirmation.get("userConfirmed") is not True:
                errors.append("--final requires explicit user confirmation")
            if confirmation.get("overridesApplied") is not True:
                errors.append("--final requires confirmation.overridesApplied: true")
            if unresolved_high:
                errors.append("--final requires all high-impact conflicts to be resolved or accepted")
    elif final and status != "confirmed":
        errors.append("--final requires status: confirmed")

    design_md = (package / "DESIGN.md").read_text(encoding="utf-8")
    if not design_md.startswith("---\n"):
        errors.append("DESIGN.md must start with YAML front matter")
    elif design_md.count("\n---\n") < 1:
        errors.append("DESIGN.md YAML front matter must close with ---")
    for heading in REQUIRED_HEADINGS:
        if heading not in design_md:
            errors.append(f"DESIGN.md missing heading: {heading}")

    css = (package / "design-tokens.css").read_text(encoding="utf-8")
    if not re.search(r"--[a-z0-9-]+\s*:", css):
        errors.append("design-tokens.css must define at least one custom property")
    preview = (package / "design-preview.html").read_text(encoding="utf-8")
    if version in {"0.2", "0.3", "0.4", "0.5"}:
        for marker in ('<html lang="zh-CN">', 'data-set-locale="zh-CN"', 'data-set-locale="en"', 'class="source-strip"', 'class="token-table"', 'class="source-instance"', 'class="evidence-popover"'):
            if marker not in preview:
                errors.append(f"design-preview.html missing V0.2 marker: {marker}")

        for literal in referenced_literals(tokens):
            # The Preview rounds spacing and radius to whole pixels but shows font sizes exactly;
            # the exact value always lives in DESIGN.md and CSS.
            for filename, content, accepted in (("DESIGN.md", design_md, {literal}), ("design-tokens.css", css, {literal}), ("design-preview.html", preview, {literal, rounded_dimension(literal)})):
                if not any(value in content for value in accepted):
                    errors.append(f"{filename} is inconsistent: missing token value {literal}")

    if version in {"0.3", "0.4", "0.5"}:
        documentation = tokens.get("documentation")
        required_documentation = {
            "scope", "principles", "tokenArchitecture", "iconographyAndImagery", "motion",
            "patternsAndTemplates", "accessibility", "localization", "themesAndPlatforms",
            "dos", "donts", "versioning",
        }
        if not isinstance(documentation, dict):
            errors.append(f"documentation must be an object in schema {version}")
        else:
            for key in sorted(required_documentation - set(documentation)):
                errors.append(f"documentation.{key} is required in schema 0.3")
            for index, principle in enumerate(documentation.get("principles", [])):
                if not isinstance(principle, dict):
                    errors.append(f"documentation.principles[{index}] must be an object")
                    continue
                refs = principle.get("evidenceRefs", [])
                if principle.get("evidence") in {"measured", "inferred", "confirmed"} and not refs:
                    errors.append(f"documentation.principles[{index}] requires evidenceRefs")
                for ref in refs:
                    observation = observations_by_id.get(ref)
                    if observation is None or not observation.get("included"):
                        errors.append(f"documentation.principles[{index}] references missing or excluded evidence: {ref}")
            for key in ("iconographyAndImagery", "patternsAndTemplates", "themesAndPlatforms"):
                item = documentation.get(key, {})
                refs = item.get("evidenceRefs", []) if isinstance(item, dict) else []
                if isinstance(item, dict) and item.get("status") in {"observed", "inferred"} and not refs:
                    errors.append(f"documentation.{key} requires evidenceRefs when observed or inferred")
                for ref in refs:
                    observation = observations_by_id.get(ref)
                    if observation is None or not observation.get("included"):
                        errors.append(f"documentation.{key} references missing or excluded evidence: {ref}")

        expected_design = render_design_md(tokens)
        if design_md != expected_design:
            errors.append("DESIGN.md is stale or hand-edited; regenerate it from design-tokens.json")

        asset_urls = {
            str(item.get("file")): f"design-preview-assets/{quote(Path(str(item.get('file'))).as_posix())}"
            for item in images if isinstance(item, dict) and item.get("file")
        }
        expected_preview = render_preview(tokens, asset_urls)
        if preview != expected_preview:
            errors.append("design-preview.html is stale or contains product rules not generated from design-tokens.json")

        normative_paths = {
            f"{group}.{key}"
            for group in GROUPS
            for key in tokens.get(group, {})
            if isinstance(tokens.get(group), dict)
        }
        normative_paths.update(f"variants.{key}" for key in tokens.get("variants", {}) if isinstance(tokens.get("variants"), dict))
        for key, item in tokens.get("components", {}).items() if isinstance(tokens.get("components"), dict) else []:
            if isinstance(item, dict) and isinstance(item.get("variants"), dict):
                normative_paths.update(f"components.{key}.variants.{variant_key}" for variant_key in item["variants"])
        for path in sorted(normative_paths):
            if f"<!-- design-path: {path} -->" not in design_md:
                errors.append(f"DESIGN.md missing normative path: {path}")
            # Capture/source variants are machine-facing provenance. They remain in
            # DESIGN.md but are deliberately omitted from the end-user Preview.
            if not path.startswith("variants.") and f'data-design-path="{path}"' not in preview:
                errors.append(f"design-preview.html missing normative path: {path}")

    if version == "0.5":
        validate_inconsistencies(tokens, observations_by_id, errors)
    if version in MEASURED_VERSIONS:
        normalization = source.get("normalization", {}) if isinstance(source, dict) else {}
        if version == "0.4" and (not isinstance(normalization, dict) or normalization.get("canonicalViewportWidth") != 390 or normalization.get("unit") != unit):
            errors.append("source.normalization must define canonicalViewportWidth 390 and unit px@390")
        if version == "0.5" and (not isinstance(normalization, dict) or normalization.get("unit") != unit):
            errors.append("source.normalization.unit must be pt")
        viewports = normalization.get("viewports", []) if isinstance(normalization, dict) else []
        viewport_files = set()
        if not isinstance(viewports, list) or not viewports:
            errors.append("source.normalization.viewports must contain every source image")
        else:
            for index, viewport in enumerate(viewports):
                path = f"source.normalization.viewports[{index}]"
                if not isinstance(viewport, dict):
                    errors.append(f"{path} must be an object")
                    continue
                viewport_files.add(viewport.get("file"))
                if not pixel_bounds_are_valid(viewport.get("rawBoundsPx")):
                    errors.append(f"{path}.rawBoundsPx must define the detected App viewport")
                scale = viewport.get("scale")
                if version == "0.4":
                    width = viewport.get("rawBoundsPx", {}).get("width") if isinstance(viewport.get("rawBoundsPx"), dict) else None
                    if not isinstance(scale, (int, float)) or not isinstance(width, (int, float)) or abs(scale * width - 390) > 0.02:
                        errors.append(f"{path}.scale must map the App viewport width to 390px")
                    continue
                px_per_pt = viewport.get("pxPerPt")
                if not isinstance(px_per_pt, (int, float)) or isinstance(px_per_pt, bool) or px_per_pt <= 0:
                    errors.append(f"{path}.pxPerPt must be a positive number; ask the user which device took {viewport.get('file')}")
                elif not isinstance(scale, (int, float)) or abs(scale * px_per_pt - 1) > 0.001:
                    errors.append(f"{path}.scale must equal 1 / pxPerPt")
                if not isinstance(viewport.get("method"), str) or not viewport.get("method"):
                    errors.append(f"{path}.method must record how the scale was determined")
                if viewport.get("needsConfirmation") is True and final:
                    errors.append(f"--final requires a confirmed scale for {viewport.get('file')}")
        image_files = {item.get("file") for item in images if isinstance(item, dict)}
        if image_files != viewport_files:
            errors.append("source.normalization.viewports must match source.images exactly")
        if "reconstruction" in tokens or "temporaryAssets" in tokens or "temporaryReconstruction" in source:
            errors.append("temporary reconstruction artifacts must not be stored in the final package model")

    try:
        manifest = json.loads((package / "source-manifest.json").read_text(encoding="utf-8"))
        manifest_files = {item.get("file") for item in manifest.get("images", []) if isinstance(item, dict)}
        token_files = {item.get("file") for item in images if isinstance(item, dict)}
        if token_files and not token_files.issubset(manifest_files):
            errors.append("token source files must exist in source-manifest.json")
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"invalid source-manifest.json: {exc}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--final", action="store_true")
    args = parser.parse_args()
    for warning in validation_warnings(args.package):
        print(f"warning: {warning}", file=sys.stderr)
    errors = validate(args.package, final=args.final)
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1
    status = json.loads((args.package / "design-tokens.json").read_text(encoding="utf-8")).get("status")
    print(f"Valid design system package ({status})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
