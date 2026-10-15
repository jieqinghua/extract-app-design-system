#!/usr/bin/env python3
"""Score an extracted design-system package against a benchmark case's ground truth.

Tokens are matched by value, not by name: an extractor may call the primary color
"accent" or "brand" and still be right. Numeric values are compared in logical
points (pt / dp), the unit the benchmark ground truth uses.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path
from typing import Any, Callable, Optional

BENCHMARK_DIR = Path(__file__).resolve().parent
CATEGORIES = ("colors", "spacing", "rounded", "typography")
COLOR_MATCH_DE = 3.0       # same color for scoring purposes
COLOR_EXACT_DE = 1.0       # visually exact
CANONICAL_COLOR_DE = 0.5   # drift canonical must be a value that really occurs, not a blend
NUMBER_MATCH_PT = 0.75     # a 1pt difference is a different token
FULL_RADIUS = "full"


# ---------- color math ----------

def hex_to_rgb(value: str) -> tuple[int, int, int]:
    text = value.strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", text):
        raise ValueError(f"not a #RRGGBB color: {value}")
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def rgb_to_lab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    def linear(channel: int) -> float:
        c = channel / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (linear(c) for c in rgb)
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def ciede2000(lab1: tuple[float, float, float], lab2: tuple[float, float, float]) -> float:
    l1, a1, b1 = lab1
    l2, a2, b2 = lab2
    c1, c2 = math.hypot(a1, b1), math.hypot(a2, b2)
    c_bar7 = ((c1 + c2) / 2) ** 7
    g = 0.5 * (1 - math.sqrt(c_bar7 / (c_bar7 + 25 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if c1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if c2p else 0.0
    dlp, dcp = l2 - l1, c2p - c1p
    if c1p * c2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    else:
        dhp = h2p - h1p - 360 if h2p > h1p else h2p - h1p + 360
    dHp = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dhp / 2))
    lbp, cbp = (l1 + l2) / 2, (c1p + c2p) / 2
    if c1p * c2p == 0:
        hbp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbp = (h1p + h2p) / 2
    else:
        hbp = (h1p + h2p + 360) / 2 if h1p + h2p < 360 else (h1p + h2p - 360) / 2
    t = (1 - 0.17 * math.cos(math.radians(hbp - 30)) + 0.24 * math.cos(math.radians(2 * hbp))
         + 0.32 * math.cos(math.radians(3 * hbp + 6)) - 0.20 * math.cos(math.radians(4 * hbp - 63)))
    d_theta = 30 * math.exp(-(((hbp - 275) / 25) ** 2))
    rc = 2 * math.sqrt(cbp ** 7 / (cbp ** 7 + 25 ** 7))
    sl = 1 + 0.015 * (lbp - 50) ** 2 / math.sqrt(20 + (lbp - 50) ** 2)
    sc = 1 + 0.045 * cbp
    sh = 1 + 0.015 * cbp * t
    rt = -math.sin(math.radians(2 * d_theta)) * rc
    return math.sqrt((dlp / sl) ** 2 + (dcp / sc) ** 2 + (dHp / sh) ** 2 + rt * (dcp / sc) * (dHp / sh))


def delta_e(hex1: str, hex2: str) -> float:
    return ciede2000(rgb_to_lab(hex_to_rgb(hex1)), rgb_to_lab(hex_to_rgb(hex2)))


# ---------- ground truth ----------

def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_case(case: str | Path) -> dict:
    path = Path(case)
    if not path.is_file():
        path = BENCHMARK_DIR / "cases" / f"{case}.json"
    data = load_json(path)
    data["_path"] = str(path)
    return data


def truth_for(case: dict, design: Optional[dict] = None) -> dict:
    design = design or load_json(BENCHMARK_DIR / "design.json")
    tokens = design["tokens"]
    allowed = {value.upper(): reason for value, reason in design.get("allowedExtraColors", {}).items()}
    for item in case.get("expect", {}).get("distinct", []):
        if item["category"] == "colors":
            allowed[item["value"].upper()] = item.get("note", "expected distinct value")
    return {
        "colors": [(name, value.upper()) for name, value in tokens["colors"].items()],
        "spacing": [(name, float(value)) for name, value in tokens["spacing"].items()],
        "rounded": [(name, value if value == FULL_RADIUS else float(value)) for name, value in tokens["rounded"].items()],
        "typography": [(name, spec) for name, spec in tokens["typography"].items()],
        "fullRadiusEquivalent": design.get("fullRadiusEquivalent", {}),
        "allowedExtraRounded": design.get("allowedExtraRounded", {}),
        "allowedExtraColors": allowed,
        "expect": case.get("expect", {}),
    }


# ---------- extracted package ----------

def parse_number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*(px|pt|dp|px@\d+)?\s*", str(value))
    return float(match.group(1)) if match else None


def token_value(item: dict, field: str = "value") -> Any:
    """Prefer the normalized design value when an extractor emits both layers."""
    normalized = item.get("normalized")
    if isinstance(normalized, dict) and field in normalized:
        return normalized[field]
    return item.get(field)


def extracted_tokens(package: dict) -> dict:
    out: dict[str, list] = {category: [] for category in CATEGORIES}
    units: set[str] = set()
    skipped: list[str] = []
    for name, item in (package.get("colors") or {}).items():
        if not isinstance(item, dict):
            continue
        value = str(token_value(item) or "")
        try:
            hex_to_rgb(value)
            out["colors"].append((name, "#" + value.strip().lstrip("#").upper()))
        except ValueError:
            skipped.append(f"colors.{name}={value}")
    for category in ("spacing", "rounded"):
        for name, item in (package.get(category) or {}).items():
            if not isinstance(item, dict):
                continue
            raw = token_value(item)
            if isinstance(item.get("unit"), str):
                units.add(item["unit"])
            if str(raw).strip().lower() in {FULL_RADIUS, "pill", "circle"}:
                out[category].append((name, FULL_RADIUS))
                continue
            number = parse_number(raw)
            if number is None:
                skipped.append(f"{category}.{name}={raw}")
            elif category == "rounded" and number >= 999:
                out[category].append((name, FULL_RADIUS))
            else:
                out[category].append((name, number))
    for name, item in (package.get("typography") or {}).items():
        if not isinstance(item, dict):
            continue
        size = parse_number(token_value(item, "fontSize"))
        if size is None:
            skipped.append(f"typography.{name}.fontSize={item.get('fontSize')}")
            continue
        if isinstance(item.get("unit"), str):
            units.add(item["unit"])
        weight_note = str((item.get("fontWeightEvidence") or {}).get("note", "")) if isinstance(item.get("fontWeightEvidence"), dict) else ""
        out["typography"].append((name, {
            "fontSize": size,
            "fontWeight": parse_number(token_value(item, "fontWeight")),
            "lineHeight": parse_number(token_value(item, "lineHeight")),
            "weightAtLeast": "or bolder" in weight_note,
        }))
    out["_units"] = sorted(units)
    out["_skipped"] = skipped
    return out


def review_text(package: dict) -> str:
    """Places where an extractor may record drift or conflicts."""
    return json.dumps([package.get("conflicts", []), package.get("inconsistencies", [])], ensure_ascii=False).upper()


def normative_text(package: dict) -> str:
    keep = {key: package.get(key) for key in ("colors", "components", "variants", "conflicts", "inconsistencies")}
    return json.dumps(keep, ensure_ascii=False).upper()


# ---------- matching ----------

def greedy_match(truth: list, extracted: list, distance: Callable[[Any, Any], float], tolerance: float) -> list[tuple[int, int, float]]:
    pairs = sorted(
        (d, ti, ei)
        for ti, (_, tv) in enumerate(truth)
        for ei, (_, ev) in enumerate(extracted)
        if (d := distance(tv, ev)) <= tolerance
    )
    used_t, used_e, matches = set(), set(), []
    for d, ti, ei in pairs:
        if ti in used_t or ei in used_e:
            continue
        used_t.add(ti); used_e.add(ei); matches.append((ti, ei, d))
    return matches


def number_distance(full_equivalents: dict[str, float]) -> Callable[[Any, Any], float]:
    def distance(truth_value: Any, extracted_value: Any) -> float:
        if truth_value == FULL_RADIUS:
            return 0.0 if extracted_value == FULL_RADIUS else math.inf
        if extracted_value == FULL_RADIUS:
            return math.inf
        return abs(float(truth_value) - float(extracted_value))
    return distance


def f1(precision: float, recall: float) -> float:
    return 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)


def same_value(category: str, a: Any, b: Any) -> bool:
    if category == "colors":
        return delta_e(a, b) < 0.1
    if category == "typography":
        return a == b
    if FULL_RADIUS in (a, b):
        return a == b
    return abs(float(a) - float(b)) < 0.01


def distinct_values(category: str, items: list) -> list[tuple[str, Any, list[str]]]:
    """Collapse aliases (several names, one value) so precision measures invented values, not naming."""
    groups: list[tuple[str, Any, list[str]]] = []
    for name, value in items:
        for group in groups:
            if same_value(category, group[1], value):
                group[2].append(name)
                break
        else:
            groups.append((name, value, [name]))
    return groups


def score_category(category: str, truth: dict, extracted: dict) -> dict:
    truth_items, all_items = truth[category], extracted[category]
    groups = distinct_values(category, all_items)
    ext_items = [(" = ".join(names), value) for _, value, names in groups]
    if category == "colors":
        distance, tolerance, exact = delta_e, COLOR_MATCH_DE, COLOR_EXACT_DE
    elif category == "typography":
        distance, tolerance, exact = (lambda t, e: abs(t["fontSize"] - e["fontSize"])), NUMBER_MATCH_PT, 0.01
    else:
        full = truth["fullRadiusEquivalent"]
        # A pill radius may also be reported as half the control height.
        truth_items = [(n, v) for n, v in truth_items]
        distance, tolerance, exact = number_distance(full), NUMBER_MATCH_PT, 0.01
        if category == "rounded":
            base = distance
            def distance(t, e, _base=base):  # noqa: E731 - small closure keeps the pill rule local
                if t == FULL_RADIUS and e != FULL_RADIUS:
                    equivalents = list(full.values())
                    return min(abs(v - float(e)) for v in equivalents) if equivalents else math.inf
                return _base(t, e)
    matches = greedy_match(truth_items, ext_items, distance, tolerance)
    matched_ext = {ei for _, ei, _ in matches}
    extras = [ext_items[i] for i in range(len(ext_items)) if i not in matched_ext]
    allowed_extras = []
    if category == "colors":
        allowed = list(truth["allowedExtraColors"])
        allowed_extras = [item for item in extras if any(delta_e(item[1], value) <= COLOR_MATCH_DE for value in allowed)]
    elif category == "rounded":
        allowed = [float(value) for value in truth["allowedExtraRounded"]]
        allowed_extras = [item for item in extras if item[1] != FULL_RADIUS and any(abs(float(item[1]) - value) <= NUMBER_MATCH_PT for value in allowed)]
    false_positives = [item for item in extras if item not in allowed_extras]
    counted = len(ext_items) - len(allowed_extras)
    precision = len(matches) / counted if counted else 0.0
    recall = len(matches) / len(truth_items) if truth_items else 1.0
    result = {
        "truth": len(truth_items),
        "tokens": len(all_items),
        "extracted": len(ext_items),
        "fragmentation": round(len(all_items) / len(truth_items), 2) if truth_items else None,
        "matched": len(matches),
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1(precision, recall), 3),
        "exact": sum(1 for _, _, d in matches if d <= exact),
        "meanError": round(sum(d for _, _, d in matches) / len(matches), 3) if matches else None,
        "errorUnit": "deltaE2000" if category == "colors" else "pt",
        "missing": [truth_items[i][0] for i in range(len(truth_items)) if i not in {ti for ti, _, _ in matches}],
        "falsePositives": [f"{name}={value}" for name, value in false_positives],
        "pairs": [f"{truth_items[ti][0]} <- {ext_items[ei][0]} ({_fmt(d)})" for ti, ei, d in matches],
    }
    if category == "typography" and matches:
        # "600 or bolder" (CJK has no Bold) matches any truth weight at or above it.
        weights = [(truth_items[ti][1]["fontWeight"],
                    truth_items[ti][1]["fontWeight"] if ext_items[ei][1].get("weightAtLeast") and ext_items[ei][1]["fontWeight"] is not None
                    and truth_items[ti][1]["fontWeight"] >= ext_items[ei][1]["fontWeight"] else ext_items[ei][1]["fontWeight"])
                   for ti, ei, _ in matches]
        lines = [(truth_items[ti][1]["lineHeight"], ext_items[ei][1]["lineHeight"]) for ti, ei, _ in matches]
        result["fontWeight"] = {
            "reported": sum(1 for _, e in weights if e is not None),
            "exact": sum(1 for t, e in weights if e is not None and abs(t - e) < 1),
            "within100": sum(1 for t, e in weights if e is not None and abs(t - e) <= 100),
        }
        reported_lines = [(t, e) for t, e in lines if e is not None]
        result["lineHeight"] = {
            "reported": len(reported_lines),
            "meanError": round(sum(abs(t - e) for t, e in reported_lines) / len(reported_lines), 3) if reported_lines else None,
        }
    return result


def _fmt(value: float) -> str:
    return f"{value:.2f}"


# ---------- expectations ----------

def _values_in(category: str, extracted: dict) -> list[Any]:
    if category == "typography":
        return [spec["fontSize"] for _, spec in extracted["typography"]]
    return [value for _, value in extracted[category]]


def _closer(category: str, value: Any, target: Any, other: Any) -> bool:
    if category == "colors":
        return delta_e(value, target) < delta_e(value, other)
    if value == FULL_RADIUS:
        return False
    return abs(float(value) - float(target)) < abs(float(value) - float(other))


def _near(category: str, value: Any, target: Any, tolerance: Optional[float] = None) -> bool:
    if category == "colors":
        return delta_e(value, target) <= (tolerance if tolerance is not None else COLOR_MATCH_DE)
    if value == FULL_RADIUS:
        return False
    return abs(float(value) - float(target)) <= (tolerance if tolerance is not None else NUMBER_MATCH_PT)


def _recorded(category: str, value: Any, text: str) -> bool:
    if category == "colors":
        hexes = re.findall(r"#[0-9A-F]{6}\b", text)
        return any(delta_e(found, value) <= COLOR_EXACT_DE * 2 for found in hexes)
    number = float(value)
    return any(abs(float(found) - number) < 0.5 for found in re.findall(r"(?<![\w.#])(\d+(?:\.\d+)?)(?=\s*(?:PX|PT|DP)?\b)", text))


def check_expectations(truth: dict, extracted: dict, package: dict) -> list[dict]:
    checks = []
    review = review_text(package)
    normative = normative_text(package)
    for item in truth["expect"].get("drift", []):
        category, canonical = item["category"], item["canonical"]
        values = _values_in(category, extracted)
        # Flat areas of a lossless screenshot sample exactly; an averaged color lands 0.6-1.2 dE away.
        canonical_tol = CANONICAL_COLOR_DE if category == "colors" else 0.5
        has_canonical = any(_near(category, v, canonical, canonical_tol) for v in values)
        checks.append({
            "id": f"drift:{category}:{canonical}:canonical",
            "passed": has_canonical,
            "detail": "canonical value is emitted (most-used exact value, not an average)",
        })
        for variant in item["variants"]:
            value = variant["value"]
            promoted = any(_near(category, v, value) and _closer(category, v, value, canonical) for v in values)
            checks.append({
                "id": f"drift:{category}:{value}:not-promoted",
                "passed": not promoted,
                "detail": f"{value} must not become its own token; it is drift from {canonical}",
            })
            if variant.get("mustRecord"):
                checks.append({
                    "id": f"drift:{category}:{value}:recorded",
                    "passed": _recorded(category, value, review),
                    "detail": f"{value} must be listed in conflicts or inconsistencies for review",
                })
    for item in truth["expect"].get("distinct", []):
        category, value = item["category"], item["value"]
        found = _recorded(category, value, normative) if category == "colors" else any(_near(category, v, value) for v in _values_in(category, extracted))
        checks.append({
            "id": f"distinct:{category}:{value}",
            "passed": found,
            "detail": item.get("note", f"{value} must be kept as a separate token, variant, state or conflict"),
        })
    return checks


# ---------- report ----------

def score_package(package: dict, case: dict, design: Optional[dict] = None) -> dict:
    truth = truth_for(case, design)
    extracted = extracted_tokens(package)
    categories = {category: score_category(category, truth, extracted) for category in CATEGORIES}
    checks = check_expectations(truth, extracted, package)
    mean_f1 = sum(c["f1"] for c in categories.values()) / len(categories)
    check_rate = sum(1 for c in checks if c["passed"]) / len(checks) if checks else 1.0
    overall = 100 * (0.75 * mean_f1 + 0.25 * check_rate) if checks else 100 * mean_f1
    return {
        "case": case.get("id"),
        "overall": round(overall, 1),
        "meanF1": round(mean_f1, 3),
        "checksPassed": f"{sum(1 for c in checks if c['passed'])}/{len(checks)}",
        "units": extracted["_units"],
        "unitWarning": None if not extracted["_units"] or set(extracted["_units"]) <= {"pt", "dp"} else
            "values are not in logical points; screenshots from different devices will not line up",
        "skipped": extracted["_skipped"],
        "categories": categories,
        "checks": checks,
    }


def format_report(report: dict) -> str:
    lines = [f"Case {report['case']}: overall {report['overall']} / 100  (mean F1 {report['meanF1']}, checks {report['checksPassed']})"]
    if report["unitWarning"]:
        lines.append(f"  ! units {report['units']}: {report['unitWarning']}")
    lines.append(f"  {'category':<11}{'truth':>6}{'found':>7}{'match':>7}{'prec':>7}{'recall':>8}{'exact':>7}{'mean err':>10}")
    for name, c in report["categories"].items():
        err = "-" if c["meanError"] is None else f"{c['meanError']} {'dE' if c['errorUnit'] == 'deltaE2000' else 'pt'}"
        lines.append(f"  {name:<11}{c['truth']:>6}{c['extracted']:>7}{c['matched']:>7}{c['precision']:>7}{c['recall']:>8}{c['exact']:>7}{err:>10}")
    for name, c in report["categories"].items():
        if c["missing"]:
            lines.append(f"  missing {name}: {', '.join(c['missing'])}")
        if c["falsePositives"]:
            lines.append(f"  extra {name}: {', '.join(c['falsePositives'])}")
    typo = report["categories"]["typography"]
    if "fontWeight" in typo:
        fw, lh = typo["fontWeight"], typo["lineHeight"]
        lines.append(f"  font weight: {fw['exact']}/{typo['matched']} exact, {fw['within100']} within 100, {fw['reported']} reported; "
                     f"line height: {lh['reported']} reported, mean error {lh['meanError']}")
    for check in report["checks"]:
        lines.append(f"  [{'PASS' if check['passed'] else 'FAIL'}] {check['id']} - {check['detail']}")
    if report["skipped"]:
        lines.append(f"  skipped unparseable values: {', '.join(report['skipped'])}")
    return "\n".join(lines)


def oracle_package(case: dict, design: Optional[dict] = None) -> dict:
    """A perfect extraction for a case; used to verify the scorer itself."""
    design = design or load_json(BENCHMARK_DIR / "design.json")
    tokens = design["tokens"]
    package: dict[str, Any] = {
        "colors": {name: {"value": value} for name, value in tokens["colors"].items()},
        "spacing": {name: {"value": f"{value}pt", "unit": "pt"} for name, value in tokens["spacing"].items()},
        "rounded": {name: {"value": value if value == FULL_RADIUS else f"{value}pt", "unit": "pt"} for name, value in tokens["rounded"].items()},
        "typography": {name: {"fontSize": f"{s['fontSize']}pt", "fontWeight": s["fontWeight"], "lineHeight": f"{s['lineHeight']}pt", "unit": "pt"}
                       for name, s in tokens["typography"].items()},
        "inconsistencies": [],
        "components": {},
    }
    expect = case.get("expect", {})
    for item in expect.get("drift", []):
        package["inconsistencies"].append({
            "category": item["category"], "canonical": item["canonical"],
            "variants": [v["value"] for v in item["variants"]],
        })
    for index, item in enumerate(expect.get("distinct", [])):
        package["components"][f"state-{index}"] = {"properties": {"backgroundColor": item["value"]}}
    return package


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", nargs="?", type=Path, help="package directory or design-tokens.json")
    parser.add_argument("--case", required=True, help="case id (e.g. 01-baseline) or path to a case JSON")
    parser.add_argument("--json", type=Path, help="also write the full report as JSON")
    parser.add_argument("--oracle", action="store_true", help="score a perfect oracle extraction (scorer self-check)")
    args = parser.parse_args()
    case = load_case(args.case)
    if args.oracle:
        package = oracle_package(case)
    else:
        if args.package is None:
            parser.error("package is required unless --oracle is used")
        path = args.package / "design-tokens.json" if args.package.is_dir() else args.package
        package = load_json(path)
    report = score_package(package, case)
    print(format_report(report))
    if args.json:
        args.json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
