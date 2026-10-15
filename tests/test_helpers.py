#!/usr/bin/env python3
import json
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))

from scripts.inspect_sources import build_manifest
from scripts.detect_scale import detect_scale, table_candidates
from scripts.normalize_units import (
    bounds_from_normalized, canonical_scale, canonicalize_bounds,
    cluster_measurements, detect_horizontal_app_viewport, enrich_observations,
    fit_corner_radius, normalization_for, sample_solid_color, spacing_between,
)
from scripts.measure_gaps import measure_inset, measure_stack
from scripts.measure_shape import measure_radius
from scripts.measure_text import estimate, glyph_class, measure_ink
from scripts.normalize_values import build_type_scale, cluster, normalize_token, normalize_tokens, snap
from scripts.render_css import render as render_css
from scripts.render_design_md import render as render_design_md
from scripts.render_preview import component_specimen, prepare_source_assets, render
from scripts.validate_package import validate, validation_warnings


def minimal_png(width=320, height=640):
    return b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + width.to_bytes(4, "big") + height.to_bytes(4, "big") + b"\x08\x06\x00\x00\x00"


def valid_tokens():
    return {
        "version": "0.3",
        "status": "draft",
        "name": "Test App",
        "description": {"zh-CN": "测试规范", "en": "Test system"},
        "localization": {"defaultLocale": "zh-CN", "supportedLocales": ["zh-CN", "en"]},
        "source": {
            "images": [{"file": "screen.png", "sha256": "abc"}],
            "detected": {
                "appName": {"value": "Test App", "evidence": "inferred", "confidence": 0.8},
                "platform": {"value": "unknown", "evidence": "unknown", "confidence": 0},
            },
            "observations": [
                {
                    "id": "screen:app-ui:main",
                    "file": "screen.png",
                    "kind": "app-ui",
                    "included": True,
                    "bounds": {"x": 0, "y": 0, "width": 1, "height": 0.9},
                    "description": "Visible UI",
                },
                {
                    "id": "screen:watermark:footer",
                    "file": "screen.png",
                    "kind": "watermark",
                    "included": False,
                    "bounds": {"x": 0, "y": 0.9, "width": 1, "height": 0.1},
                    "description": "Capture footer",
                },
            ],
        },
        "colors": {
            "accent": {
                "value": "#FF385C",
                "role": {"zh-CN": "强调色", "en": "Accent"},
                "evidence": "measured",
                "confidence": 0.95,
                "evidenceRefs": ["screen:app-ui:main"],
            }
        },
        "typography": {},
        "spacing": {},
        "rounded": {},
        "elevation": {},
        "components": {
            "search-field": {
                "kind": "search",
                "label": {"zh-CN": "搜索框", "en": "Search field"},
                "properties": {"backgroundColor": "#FFFFFF", "rounded": "9999px", "elevation": "visible soft diffuse shadow"},
                "evidence": "measured",
                "confidence": 0.9,
                "evidenceRefs": ["screen:app-ui:main"],
                "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible-default"}],
            }
        },
        "variants": {},
        "documentation": {
            "scope": {"zh-CN": "仅覆盖截图可见界面。", "en": "Visible screenshot UI only."},
            "principles": [],
            "tokenArchitecture": {"status": "inferred", "summary": {"zh-CN": "全局 token 与组件引用。", "en": "Global tokens and component references."}},
            "iconographyAndImagery": {"status": "not-observed", "summary": {"zh-CN": "未观察到。", "en": "Not observed."}},
            "motion": {"status": "not-observed", "summary": {"zh-CN": "未观察到。", "en": "Not observed."}},
            "patternsAndTemplates": {"status": "not-observed", "summary": {"zh-CN": "未观察到。", "en": "Not observed."}},
            "accessibility": {"status": "unknown", "summary": {"zh-CN": "未知。", "en": "Unknown."}},
            "localization": {"status": "unknown", "summary": {"zh-CN": "未知。", "en": "Unknown."}},
            "themesAndPlatforms": {"status": "unknown", "summary": {"zh-CN": "未知。", "en": "Unknown."}},
            "dos": [],
            "donts": [],
            "versioning": {"status": "draft", "summary": {"zh-CN": "草稿。", "en": "Draft."}},
        },
        "conflicts": [],
        "unknowns": [],
        "confirmation": {"userConfirmed": False, "overridesApplied": True},
    }


def valid_tokens_v04():
    tokens = valid_tokens()
    tokens["version"] = "0.4"
    tokens["source"]["images"][0].update({"width": 1170, "height": 2532})
    tokens["source"]["observations"].append({
        "id": "screen:text:body", "file": "screen.png", "kind": "app-ui", "included": True,
        "subject": "text", "text": {"role": "body", "scope": "single-style-run"},
        "bounds": {"x": 0.1, "y": 0.1, "width": 0.3, "height": 0.04},
        "description": "One visible body-text run only",
    })
    tokens["source"]["normalization"] = {
        "canonicalViewportWidth": 390,
        "unit": "px@390",
        "viewports": [{
            "file": "screen.png", "rawBoundsPx": {"x": 0, "y": 0, "width": 1170, "height": 2532},
            "sourceWidthPx": 1170, "sourceHeightPx": 2532, "scale": 0.33333333,
            "method": "full-source-width", "confidence": 1,
        }],
    }
    for observation in tokens["source"]["observations"]:
        raw = bounds_from_normalized(observation["bounds"], 1170, 2532)
        observation["rawBoundsPx"] = raw
        observation["canonicalBoundsPx"] = canonicalize_bounds(raw, {"x": 0, "y": 0}, 1 / 3)
        observation["measurement"] = {"unit": "px@390", "method": "source-pixel-bounds", "uncertaintyPx": 0.33}
    tokens["spacing"]["gutter"] = {
        "value": "40px", "unit": "px@390", "evidence": "measured", "confidence": 0.9,
        "evidenceRefs": ["screen:app-ui:main"],
        "measurement": {"aggregation": "single", "samples": [{
            "evidenceRef": "screen:app-ui:main", "rawPx": 120, "canonicalPx": 40,
            "method": "edge-subtraction", "uncertaintyPx": 0.33,
        }]},
    }
    tokens["typography"]["body"] = {
        "fontFamily": "unknown", "fontSize": "unknown", "fontSizeRange": "15–17px",
        "fontWeight": 400, "lineHeight": "unknown", "unit": "px@390",
        "evidence": "unknown", "confidence": 0.45, "evidenceRefs": ["screen:text:body"],
        "measurement": {"aggregation": "candidate-range", "fitResidualPx": 1.2, "samples": [{
            "evidenceRef": "screen:text:body", "candidateRangePx": [15, 17],
            "method": "local-playwright-render-fit", "uncertaintyPx": 1,
        }]},
    }
    return tokens


def valid_tokens_v05():
    tokens = valid_tokens_v04()
    tokens["version"] = "0.5"
    tokens["source"]["normalization"] = {
        "unit": "pt",
        "viewports": [{
            "file": "screen.png", "rawBoundsPx": {"x": 0, "y": 0, "width": 1170, "height": 2532},
            "sourceWidthPx": 1170, "sourceHeightPx": 2532, "pxPerPt": 3, "scale": 0.33333333,
            "logicalWidthPt": 390, "method": "device-table+home-indicator", "confidence": 0.97,
            "needsConfirmation": False,
        }],
    }
    for observation in tokens["source"]["observations"]:
        observation["measurement"]["unit"] = "pt"
    for group in ("spacing", "rounded", "typography"):
        for item in tokens[group].values():
            if item.get("unit") == "px@390":
                item["unit"] = "pt"
    tokens["colors"]["accent"]["measurement"] = {"samples": [{"evidenceRef": "screen:app-ui:main", "value": "#FF385C"}]}
    normalize_tokens(tokens)
    return tokens


def has_pil():
    try:
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401
        return True
    except ImportError:
        return False


def phone_screenshot(path: Path, width_pt: int, px_per_pt: float, home_indicator: bool = True, resize_to: int = 0):
    """A plain App screen with an optional 134x5pt home indicator, optionally resized afterwards."""
    from PIL import Image, ImageDraw
    width, height = round(width_pt * px_per_pt), round(width_pt * 2.16 * px_per_pt)
    image = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(image)
    draw.rectangle((16 * px_per_pt, 100 * px_per_pt, width - 16 * px_per_pt, 148 * px_per_pt), fill="#7A3FD1")
    if home_indicator:
        left = (width - 134 * px_per_pt) / 2
        bottom = height - 8 * px_per_pt
        draw.rounded_rectangle((left, bottom - 5 * px_per_pt, left + 134 * px_per_pt, bottom), radius=2.5 * px_per_pt, fill="#000000")
    if resize_to:
        image = image.resize((resize_to, round(height * resize_to / width)), Image.Resampling.LANCZOS)
    image.save(path)


def write_package(package: Path, tokens: dict):
    asset_urls = {
        image["file"]: f'design-preview-assets/{image["file"]}'
        for image in tokens.get("source", {}).get("images", [])
        if isinstance(image, dict) and image.get("file")
    }
    preview = render(tokens, asset_urls)
    assets = package / "design-preview-assets"
    assets.mkdir(exist_ok=True)
    for image in tokens.get("source", {}).get("images", []):
        if isinstance(image, dict) and image.get("file"):
            target = assets / image["file"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(minimal_png())
    (package / "design-tokens.json").write_text(json.dumps(tokens, ensure_ascii=False), encoding="utf-8")
    (package / "source-manifest.json").write_text(json.dumps({"version": "0.2", "images": tokens.get("source", {}).get("images", [])}), encoding="utf-8")
    (package / "DESIGN.md").write_text(render_design_md(tokens), encoding="utf-8")
    (package / "design-tokens.css").write_text(":root { --color-accent: #FF385C; --spacing-gutter: 40px; --font-weight-body: 400; }", encoding="utf-8")
    (package / "design-preview.html").write_text(preview, encoding="utf-8")
    (package / "extraction-evidence.md").write_text("# Evidence", encoding="utf-8")
    (package / "design-overrides.md").write_text("# Overrides\n", encoding="utf-8")


class HelperTests(unittest.TestCase):
    def test_scale_converts_source_pixels_to_points(self):
        self.assertEqual(canonical_scale(3), 1 / 3)
        self.assertEqual(canonical_scale(2), 0.5)
        self.assertEqual(canonicalize_bounds({"x": 30, "y": 60, "width": 300, "height": 90}, {"x": 0, "y": 0}, 1 / 3), {"x": 10.0, "y": 20.0, "width": 100.0, "height": 30.0})

    def test_same_point_size_on_different_devices_normalizes_identically(self):
        # A 16pt-wide element on a 375pt @2x phone and on a 430pt @3x phone.
        data = {"source": {
            "images": [{"file": "se.png", "width": 750, "height": 1334}, {"file": "max.png", "width": 1290, "height": 2796}],
            "observations": [
                {"id": "a", "file": "se.png", "kind": "app-ui", "included": True, "bounds": {"x": 0, "y": 0.1, "width": 32 / 750, "height": 0.02}},
                {"id": "b", "file": "max.png", "kind": "app-ui", "included": True, "bounds": {"x": 0, "y": 0.1, "width": 48 / 1290, "height": 0.02}},
            ],
            "normalization": {"viewports": [
                {"file": "se.png", "pxPerPt": 2, "method": "device-table"},
                {"file": "max.png", "pxPerPt": 3, "method": "device-table+home-indicator"},
            ]},
        }}
        enrich_observations(data)
        widths = [observation["canonicalBoundsPx"]["width"] for observation in data["source"]["observations"]]
        self.assertEqual(widths, [16.0, 16.0])
        self.assertEqual(data["source"]["normalization"]["unit"], "pt")

    def test_user_confirmed_scale_overrides_detection(self):
        data = {"source": {"images": [{"file": "a.png", "width": 828, "height": 1792}], "observations": [],
                           "normalization": {"viewports": [{"file": "a.png", "pxPerPt": 2, "method": "device-table"}]}}}
        viewport = normalization_for(data, confirmed={"a.png": 2.107})["viewports"][0]
        self.assertEqual(viewport["pxPerPt"], 2.107)
        self.assertEqual(viewport["method"], "user-confirmed")
        self.assertAlmostEqual(viewport["logicalWidthPt"], 392.98, places=2)

    def test_missing_scale_is_unresolved_not_guessed(self):
        data = {"source": {"images": [{"file": "a.png", "width": 1000, "height": 2000}], "observations": []}}
        viewport = normalization_for(data)["viewports"][0]
        self.assertIsNone(viewport["pxPerPt"])
        self.assertTrue(viewport["needsConfirmation"])

    def test_device_table_lists_every_known_device_for_a_width(self):
        self.assertEqual([c["logicalWidthPt"] for c in table_candidates(1170)], [390])
        self.assertEqual(len(table_candidates(1080)), 4)
        self.assertEqual(table_candidates(1000), [])

    @unittest.skipUnless(has_pil(), "Pillow and NumPy are required")
    def test_detect_scale_confirms_device_table_with_home_indicator(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "phone.png"
            phone_screenshot(path, 390, 3)
            result = detect_scale(path)
            self.assertEqual(result["pxPerPt"], 3)
            self.assertEqual(result["method"], "device-table+home-indicator")
            self.assertFalse(result["needsConfirmation"])

    @unittest.skipUnless(has_pil(), "Pillow and NumPy are required")
    def test_detect_scale_catches_resized_capture_that_mimics_another_device(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "resized.png"
            phone_screenshot(path, 393, 3, resize_to=828)  # 828px is also a real 414pt @2x width
            result = detect_scale(path)
            self.assertEqual(result["method"], "home-indicator")
            self.assertAlmostEqual(result["pxPerPt"], 828 / 393, delta=0.02)
            self.assertTrue(any("resized" in note for note in result["notes"]))

    @unittest.skipUnless(has_pil(), "Pillow and NumPy are required")
    def test_detect_scale_asks_when_there_is_no_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "unknown.png"
            phone_screenshot(path, 375, 2, home_indicator=False, resize_to=1000)
            result = detect_scale(path)
            self.assertIsNone(result["pxPerPt"])
            self.assertTrue(result["needsConfirmation"])
            self.assertIn(375, [c["logicalWidthPt"] for c in result["candidates"]])

    @unittest.skipUnless(has_pil(), "Pillow and NumPy are required")
    def test_detect_scale_matches_benchmark_ground_truth(self):
        out = SKILL_DIR / "tests" / "benchmark" / "out"
        truths = sorted(out.glob("*/truth.json"))
        if not truths:
            self.skipTest("benchmark not built (node tests/benchmark/build.mjs)")
        for truth_file in truths:
            truth = json.loads(truth_file.read_text(encoding="utf-8"))
            for image in truth["images"]:
                result = detect_scale(truth_file.parent / "screenshots" / image["file"])
                self.assertIsNotNone(result["pxPerPt"], image["file"])
                self.assertAlmostEqual(result["pxPerPt"] / image["pxPerPt"], 1, delta=0.005, msg=f"{truth['case']}/{image['file']}")

    def test_validator_accepts_v05_points(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            write_package(package, valid_tokens_v05())
            self.assertEqual(validate(package), [])
            self.assertEqual(validation_warnings(package), [])

    def test_validator_requires_v05_scale_per_image(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v05()
            tokens["source"]["normalization"]["viewports"][0]["pxPerPt"] = None
            write_package(package, tokens)
            self.assertTrue(any("pxPerPt must be a positive number" in error for error in validate(package)))

    def test_snap_stays_inside_the_uncertainty_interval(self):
        self.assertEqual(snap(16.33, 0.33, "spacing"), {"value": 16, "rule": "multiple-of-4"})
        self.assertEqual(snap(13.6, 0.33, "spacing"), {"value": 14, "rule": "multiple-of-2"})
        self.assertEqual(snap(23.07, 0.33, "spacing"), {"value": 23, "rule": "integer"})  # 24 is too far
        self.assertEqual(snap(15.0, 0.17, "spacing"), {"value": 15, "rule": "integer"})   # a real 15 stays 15
        self.assertEqual(snap(17.25, 0.33, "rounded"), {"value": 17, "rule": "integer"})
        self.assertEqual(snap(9.5, 0.17, "rounded"), {"value": 10, "rule": "integer"})    # tie goes to even

    def test_snap_prefers_platform_type_ramp_for_font_sizes(self):
        self.assertEqual(snap(14.67, 0.33, "fontSize", "ios"), {"value": 15, "rule": "ios-type-ramp"})
        self.assertEqual(snap(14.2, 0.33, "fontSize", "android"), {"value": 14, "rule": "android-type-ramp"})
        self.assertEqual(snap(18.6, 0.3, "fontSize", "ios"), {"value": 19, "rule": "integer"})

    def test_cluster_does_not_chain_and_keeps_one_point_apart_values_separate(self):
        values = lambda groups: [[v for v, _ in g] for g in groups]
        self.assertEqual(values(cluster([(12, .2), (12.5, .2), (13, .2), (13.5, .2)])), [[12, 12.5], [13, 13.5]])
        self.assertEqual(values(cluster([(15, .17), (15, .17), (16, .17), (16, .17)])), [[15, 15], [16, 16]])
        self.assertEqual(values(cluster([(23.6, .3), (24.4, .3), (15.1, .3), (15.68, .3), (16, .3)])), [[15.1, 15.68, 16], [23.6, 24.4]])
        self.assertEqual(values(cluster([(15.1, .3), (15.68, .3), (16, .3), (16.16, .3)])), [[15.1], [15.68, 16, 16.16]])

    def test_normalize_token_writes_both_layers(self):
        item = {"value": "16.33px", "measurement": {"samples": [
            {"canonicalPx": 16.0, "uncertaintyPx": 0.33}, {"canonicalPx": 16.33, "uncertaintyPx": 0.33}, {"canonicalPx": 16.5, "uncertaintyPx": 0.33}]}}
        self.assertIsNone(normalize_token(item, "spacing"))
        self.assertEqual(item["measured"]["value"], 16.33)
        self.assertEqual(item["normalized"], {"value": 16, "rule": "multiple-of-4"})
        self.assertEqual(item["value"], "16px")

    def test_normalize_token_refuses_samples_that_are_several_values(self):
        item = {"value": "16px", "measurement": {"samples": [{"canonicalPx": 15, "uncertaintyPx": 0.17}, {"canonicalPx": 16.5, "uncertaintyPx": 0.17}]}}
        problem = normalize_token(item, "spacing")
        self.assertIn("split", problem)
        self.assertNotIn("normalized", item)

    def test_normalize_token_keeps_values_exactly_one_point_apart_separate(self):
        item = {"value": "16px", "measurement": {"samples": [{"canonicalPx": 16, "uncertaintyPx": 0.17}, {"canonicalPx": 16, "uncertaintyPx": 0.17}, {"canonicalPx": 15, "uncertaintyPx": 0.17}]}}
        problem = normalize_token(item, "spacing")
        self.assertIn("2 separate values", problem)
        self.assertNotIn("normalized", item)

    def test_wide_cluster_is_one_value_when_every_interval_shares_a_point(self):
        values = lambda groups: [[v for v, *_ in g] for g in groups]
        self.assertEqual(values(cluster([(15.49, .62), (15.83, .62), (16.68, .62)])), [[15.49, 15.83, 16.68]])
        self.assertEqual(values(cluster([(15.0, .17), (16.0, .17)])), [[15.0], [16.0]])

    def test_fully_round_controls_of_different_heights_share_full(self):
        data = {"source": {"images": [{"file": "a"}], "observations": [{"id": "o", "file": "a"}]}, "rounded": {"full": {
            "measurement": {"samples": [{"evidenceRef": "o", "canonicalPx": 17.99, "uncertaintyPx": 0.33, "controlHeightPt": 36},
                                        {"evidenceRef": "o", "canonicalPx": 19.98, "uncertaintyPx": 0.33, "controlHeightPt": 40},
                                        {"evidenceRef": "o", "canonicalPx": 9.98, "uncertaintyPx": 0.33, "controlHeightPt": 20}]}}}}
        report = normalize_tokens(data)
        self.assertEqual(report["problems"], {})
        self.assertEqual(data["rounded"]["full"]["value"], "9999px")
        self.assertEqual(data["rounded"]["full"]["measured"]["controlHeightsPt"], [20.0, 36.0, 40.0])

    @unittest.skipUnless(has_pil(), "Pillow and NumPy are required")
    def test_inset_finds_bordered_white_card_on_white_page(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "card.png"
            # white card, 1pt #DDDDDD border, a dark image block and a text block 16pt inside
            self._draw(path, "#FFFFFF", [(20, 20, 200, 120, 16, "#FFFFFF", "#DDDDDD"), (21, 21, 198, 50, 0, "#3A7BD5", None),
                                         (36, 86, 120, 16, 0, "#222222", None)], size=(240, 160))
            result = measure_inset(path, {"x": 16 * 3, "y": 76 * 3, "width": 208 * 3, "height": 68 * 3}, 3)
            self.assertAlmostEqual(result["paddingPt"]["left"], 15, delta=0.5)  # 16 from the outer edge, minus a 1pt border

    def test_pill_radius_normalizes_to_full_when_control_height_is_known(self):
        item = {"value": "17.97px", "measurement": {"controlHeightPt": 36, "samples": [{"canonicalPx": 17.97, "uncertaintyPx": 0.33}]}}
        normalize_token(item, "rounded")
        self.assertEqual(item["normalized"]["value"], "full")
        self.assertEqual(item["value"], "9999px")

    def test_normalize_tokens_reports_merge_candidates(self):
        data = {"spacing": {
            "page": {"measurement": {"samples": [{"canonicalPx": 16.2, "uncertaintyPx": 0.33}]}},
            "card-padding": {"measurement": {"samples": [{"canonicalPx": 15.8, "uncertaintyPx": 0.33}]}},
        }}
        report = normalize_tokens(data)
        self.assertEqual(report["mergeCandidates"], [["spacing.page", "spacing.card-padding"]])

    def test_validator_rejects_normalized_value_outside_uncertainty(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v05()
            gutter = tokens["spacing"]["gutter"]
            gutter["normalized"] = {"value": 44, "rule": "multiple-of-4"}
            gutter["value"] = "44px"
            write_package(package, tokens)
            (package / "design-tokens.css").write_text(":root { --color-accent: #FF385C; --spacing-gutter: 44px; --font-weight-body: 400; }", encoding="utf-8")
            self.assertTrue(any("outside the measured interval" in error for error in validate(package)))

    def test_validator_requires_normalized_layers_in_v05(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v05()
            del tokens["spacing"]["gutter"]["normalized"]
            write_package(package, tokens)
            self.assertTrue(any("requires measured and normalized layers" in error for error in validate(package)))

    def test_glyph_class_picks_the_calibrated_model(self):
        self.assertEqual(glyph_class("海边小屋"), "cjk")
        self.assertEqual(glyph_class("¥680 / 晚"), "cjk")
        self.assertEqual(glyph_class("Typography"), "cap+desc")
        self.assertEqual(glyph_class("mini"), "dot")
        self.assertEqual(glyph_class("aware"), "x")
        self.assertEqual(glyph_class("…"), None)

    def test_font_size_inverts_the_ink_model(self):
        # 16pt CJK at 3x: ink = 0.9346 * 48 - 0.153 = 44.71px
        result = estimate({"lines": 1, "inkExtentPx": 44.71, "strokePx": 3.43, "linePitchPx": None}, "海边小屋", 3)
        self.assertAlmostEqual(result["fontSizePt"], 16, delta=0.05)
        self.assertEqual(result["fontWeight"], 400)
        self.assertGreaterEqual(result["fontSizeUncertaintyPt"], 0.25)

    @unittest.skipUnless(has_pil(), "Pillow and NumPy are required")
    def test_measure_ink_finds_lines_and_keeps_dots_with_their_glyphs(self):
        import numpy as np
        image = np.full((120, 200, 3), 255, dtype=np.uint8)
        image[10:13, 20:24] = 0      # dot of an i, 3px gap above the stem
        image[16:40, 20:24] = 0
        image[16:40, 40:44] = 0
        image[70:94, 20:24] = 0      # second line, 54px pitch
        result = measure_ink(image)
        self.assertEqual(result["lines"], 2)
        self.assertAlmostEqual(result["inkExtentPx"], 27, delta=1.5)  # line 1 includes the dot
        self.assertEqual(result["linePitchPx"], 57)  # median of top pitch 60 and bottom pitch 54

    def _text_data(self, runs):
        observations, images = [], set()
        for index, (file, role, size, weight) in enumerate(runs):
            images.add(file)
            observations.append({"id": f"t{index}", "file": file, "kind": "app-ui", "included": True, "subject": "text",
                                 "text": {"role": role, "scope": "single-style-run", "metrics": {"fontSizePt": size, "fontSizeUncertaintyPt": 0.3, "fontWeight": weight}}})
        return {"source": {"images": [{"file": f} for f in sorted(images)], "observations": observations}, "typography": {"old": {}}}

    def test_type_scale_groups_roles_by_size_and_weight(self):
        data = self._text_data([("a", "card-title", 20.2, 600), ("b", "sheet-title", 19.9, 600), ("a", "body", 16.1, 400),
                                ("b", "list-label", 15.8, 400), ("a", "button", 15.1, 600), ("b", "chip", 14.9, 600)])
        build_type_scale(data, "ios", {o["id"]: o["file"] for o in data["source"]["observations"]}, 2, [])
        self.assertEqual(sorted(data["typography"]), ["text-15", "text-16", "text-20"])
        self.assertEqual(data["typography"]["text-20"]["roles"], ["card-title", "sheet-title"])
        self.assertEqual(data["typography"]["text-16"]["fontWeight"], 400)
        self.assertEqual(data["typography"]["text-20"]["fontFamily"], "system-ui, SF Pro, PingFang SC")

    def test_type_scale_records_one_screen_size_slip_as_drift(self):
        data = self._text_data([("home", "card-meta", 12.0, 400), ("home", "card-meta", 12.1, 400),
                                ("detail", "detail-meta", 13.0, 400), ("form", "section", 12.9, 400), ("sheet", "body", 16, 400)])
        inconsistencies = []
        build_type_scale(data, "ios", {o["id"]: o["file"] for o in data["source"]["observations"]}, 4, inconsistencies)
        self.assertNotIn("text-12", data["typography"])
        self.assertEqual(inconsistencies[0]["canonical"], 13)
        self.assertEqual(inconsistencies[0]["variants"][0]["value"], 12)
        self.assertEqual(inconsistencies[0]["variants"][0]["screens"], ["home"])

    def test_type_scale_keeps_adjacent_sizes_that_share_a_screen(self):
        data = self._text_data([("home", "meta", 12.0, 400), ("home", "caption", 13.0, 400), ("detail", "caption", 13.0, 400), ("form", "caption", 13.1, 400)])
        inconsistencies = []
        build_type_scale(data, "ios", {o["id"]: o["file"] for o in data["source"]["observations"]}, 3, inconsistencies)
        self.assertIn("text-12", data["typography"])
        self.assertEqual(inconsistencies, [])

    def _numeric_data(self, samples_by_token, screens):
        observations = [{"id": f"{f}:o", "file": f} for f in screens]
        data = {"source": {"images": [{"file": f} for f in screens], "observations": observations}, "spacing": {}, "components": {}}
        for key, samples in samples_by_token.items():
            data["spacing"][key] = {"evidenceRefs": [f"{f}:o" for f, _ in samples],
                                    "measurement": {"samples": [{"evidenceRef": f"{f}:o", "canonicalPx": v, "uncertaintyPx": 0.17} for f, v in samples]}}
        return data

    def test_one_screen_slip_inside_a_token_becomes_recorded_drift(self):
        data = self._numeric_data({"page-inset": [("a", 16), ("b", 16), ("d", 16), ("c", 15)]}, ["a", "b", "c", "d"])
        report = normalize_tokens(data)
        self.assertEqual(report["problems"], {})
        self.assertEqual(data["spacing"]["page-inset"]["value"], "16px")
        self.assertEqual(data["inconsistencies"][0]["variants"][0]["value"], 15)
        self.assertEqual(data["inconsistencies"][0]["variants"][0]["screens"], ["c"])

    def test_rerunning_normalization_keeps_settled_drift(self):
        data = self._numeric_data({"page-inset": [("a", 16), ("b", 16), ("d", 16), ("c", 15)]}, ["a", "b", "c", "d"])
        normalize_tokens(data)
        normalize_tokens(data)
        self.assertEqual(len(data["inconsistencies"]), 1)
        self.assertEqual([v["value"] for v in data["inconsistencies"][0]["variants"]], [15])

    def test_evenly_split_values_are_not_treated_as_drift(self):
        data = self._numeric_data({"page-inset": [("a", 16), ("b", 16), ("c", 15), ("d", 15)]}, ["a", "b", "c", "d"])
        report = normalize_tokens(data)
        self.assertIn("spacing.page-inset", report["problems"])

    def test_drift_token_is_merged_and_references_rewritten(self):
        data = self._numeric_data({"inset": [("a", 16), ("b", 16), ("d", 16)], "form-inset": [("c", 15)]}, ["a", "b", "c", "d"])
        data["components"] = {"card": {"properties": {"padding": "{spacing.form-inset}"}}}
        normalize_tokens(data)
        self.assertNotIn("form-inset", data["spacing"])
        self.assertEqual(data["components"]["card"]["properties"]["padding"], "{spacing.inset}")
        self.assertEqual(data["inconsistencies"][0]["variants"][0]["mergedToken"], "spacing.form-inset")

    def _color_data(self, tokens, screens):
        observations = [{"id": f"{f}:o", "file": f} for f in screens]
        data = {"source": {"images": [{"file": f} for f in screens], "observations": observations}, "colors": {}, "components": {}}
        for key, samples in tokens.items():
            data["colors"][key] = {"value": samples[0][1], "evidenceRefs": [f"{f}:o" for f, _ in samples],
                                   "measurement": {"samples": [{"evidenceRef": f"{f}:o", "value": v} for f, v in samples]}}
        return data

    def test_color_noise_merges_silently_drift_is_recorded_distinct_is_refused(self):
        data = self._color_data({"accent": [("a", "#2F6FEB"), ("d", "#2F6FEB"), ("b", "#3070EB"), ("c", "#2A66E0")]}, ["a", "b", "c", "d"])
        report = normalize_tokens(data)
        self.assertEqual(data["colors"]["accent"]["value"], "#2F6FEB")
        recorded = [v["value"] for v in data["inconsistencies"][0]["variants"]]
        self.assertEqual(recorded, ["#2A66E0"])  # 3070EB is noise, 2A66E0 is drift
        data = self._color_data({"accent": [("a", "#2F6FEB"), ("b", "#2F6FEB"), ("c", "#1C56C8")]}, ["a", "b", "c"])
        report = normalize_tokens(data)
        self.assertIn("colors.accent", report["problems"])

    def test_lossy_only_color_shift_is_noise_not_drift(self):
        data = self._color_data({"on-accent": [("a.png", "#FFFFFF"), ("b.png", "#FFFFFF"), ("c.jpg", "#F3FEFF")]}, ["a.png", "b.png", "c.jpg"])
        normalize_tokens(data)
        self.assertEqual(data["inconsistencies"], [])
        self.assertEqual(data["colors"]["on-accent"]["value"], "#FFFFFF")

    @unittest.skipUnless(has_pil(), "Pillow and NumPy are required")
    def test_stack_gap_survives_blur_and_resampling(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "stack.png"
            self._draw(path, "#FFFFFF", [(20, 10, 200, 1, 0, "#DDDDDD", None), (20, 35, 200, 48, 12, "#2F3A8F", None)], size=(240, 100))
            image = Image.open(path)
            image.resize((round(image.width * 0.877), round(image.height * 0.877)), Image.Resampling.LANCZOS).save(Path(temp) / "small.jpg", quality=75)
            scale = 3 * 0.877
            result = measure_stack(Path(temp) / "small.jpg", {"x": 10 * scale, "y": 4 * scale, "width": 220 * scale, "height": 86 * scale}, scale, "y")
            self.assertAlmostEqual(result["gapsPt"][0], 24, delta=0.75)

    def test_color_tokens_within_noise_share_one_value(self):
        data = self._color_data({"accent": [("a", "#2F6FEB"), ("d", "#2F6FEB")], "button": [("b", "#3070EB")]}, ["a", "b", "c", "d"])
        normalize_tokens(data)
        self.assertEqual(data["colors"]["button"]["value"], "#2F6FEB")

    def test_validator_checks_type_levels_against_each_samples_uncertainty(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v05()
            body = tokens["typography"]["body"]
            body.update({"fontSize": "16px", "measured": {"value": 15.9, "uncertainty": 1.0}, "normalized": {"value": 16, "rule": "ios-type-ramp"}})
            body.pop("fontSizeRange", None)
            body["measurement"] = {"aggregation": "median-within-tolerance", "samples": [
                {"evidenceRef": "screen:text:body", "canonicalPx": 16.1, "uncertaintyPx": 0.5, "method": "font-metric ink-height"},
                {"evidenceRef": "screen:text:body", "canonicalPx": 15.1, "uncertaintyPx": 1.0, "method": "font-metric ink-height"}]}
            write_package(package, tokens)
            (package / "design-tokens.css").write_text(":root { --color-accent: #FF385C; --spacing-gutter: 40px; --font-size-body: 16px; --font-weight-body: 400; }", encoding="utf-8")
            errors = validate(package)
            self.assertFalse([e for e in errors if "typography.body" in e], errors)
            body["measurement"]["samples"][1]["uncertaintyPx"] = 0.5
            write_package(package, tokens)
            (package / "design-tokens.css").write_text(":root { --color-accent: #FF385C; --spacing-gutter: 40px; --font-size-body: 16px; --font-weight-body: 400; }", encoding="utf-8")
            self.assertTrue(any("belongs to another level" in e for e in validate(package)))

    def _rounded_shape(self, path, radius_pt, outline=False, fill="#2F3A8F", page="#FFFFFF", scale=3):
        """A 200x48pt rounded rectangle drawn at 4x and downsampled, so its edges are antialiased."""
        from PIL import Image, ImageDraw
        k = 4 * scale
        image = Image.new("RGB", (240 * k, 88 * k), page)
        box = (20 * k, 20 * k, 220 * k, 68 * k)
        draw = ImageDraw.Draw(image)
        if outline:
            draw.rounded_rectangle(box, radius=radius_pt * k, fill=page, outline="#DDDDDD", width=k)
        else:
            draw.rounded_rectangle(box, radius=radius_pt * k, fill=fill)
        image.resize((240 * scale, 88 * scale), Image.Resampling.LANCZOS).save(path)
        return {"x": 16 * scale, "y": 16 * scale, "width": 208 * scale, "height": 56 * scale}

    @unittest.skipUnless(has_pil(), "Pillow and NumPy are required")
    def test_corner_area_measures_filled_outline_and_pill_shapes(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "shape.png"
            region = self._rounded_shape(path, 12)
            self.assertAlmostEqual(measure_radius(path, region, 3)["radiusPt"], 12, delta=0.3)
            region = self._rounded_shape(path, 12, outline=True)
            self.assertAlmostEqual(measure_radius(path, region, 3)["radiusPt"], 12, delta=0.4)
            region = self._rounded_shape(path, 8, fill="#F7F7F7")  # low-contrast field on white
            self.assertAlmostEqual(measure_radius(path, region, 3)["radiusPt"], 8, delta=0.4)
            region = self._rounded_shape(path, 24)
            result = measure_radius(path, region, 3)
            self.assertTrue(result["isFull"])
            self.assertAlmostEqual(result["controlHeightPt"], 48, delta=0.5)
            json.dumps(result)  # the CLI prints this; numpy scalars would not serialize

    def _draw(self, path, page, shapes, size=(240, 100), scale=3):
        """Draw rounded rectangles in pt at 4x supersampling, then downsample (antialiased edges)."""
        from PIL import Image, ImageDraw
        k = 4 * scale
        image = Image.new("RGB", (size[0] * k, size[1] * k), page)
        draw = ImageDraw.Draw(image)
        for x, y, w, h, radius, fill, outline in shapes:
            draw.rounded_rectangle((x * k, y * k, (x + w) * k - 1, (y + h) * k - 1), radius=radius * k, fill=fill,
                                   outline=outline, width=k if outline else 0)
        image.resize((size[0] * scale, size[1] * scale), Image.Resampling.LANCZOS).save(path)

    @unittest.skipUnless(has_pil(), "Pillow and NumPy are required")
    def test_inset_measures_padding_inside_filled_and_bordered_containers(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "inset.png"
            # blue button, 32pt padding to a white "label" block
            self._draw(path, "#FFFFFF", [(20, 20, 160, 48, 12, "#2F3A8F", None), (52, 36, 96, 16, 0, "#FFFFFF", None)])
            result = measure_inset(path, {"x": 16 * 3, "y": 16 * 3, "width": 168 * 3, "height": 56 * 3}, 3)
            self.assertAlmostEqual(result["paddingPt"]["left"], 32, delta=0.4)
            self.assertAlmostEqual(result["paddingPt"]["right"], 32, delta=0.4)
            # white field with a 1pt grey border on a grey page; padding counts from inside the border
            self._draw(path, "#F7F7F7", [(20, 20, 160, 44, 8, "#FFFFFF", "#DDDDDD"), (33, 36, 60, 12, 0, "#6A6A6A", None)])
            result = measure_inset(path, {"x": 16 * 3, "y": 16 * 3, "width": 168 * 3, "height": 52 * 3}, 3)
            self.assertAlmostEqual(result["borderPt"], 1, delta=0.3)
            self.assertAlmostEqual(result["paddingPt"]["left"], 12, delta=0.4)

    @unittest.skipUnless(has_pil(), "Pillow and NumPy are required")
    def test_stack_measures_gaps_between_low_contrast_blocks(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "stack.png"
            chips = [(10 + i * 64, 30, 56, 36, 18, "#F7F7F7", None) for i in range(3)]
            self._draw(path, "#FFFFFF", chips)
            result = measure_stack(path, {"x": 4 * 3, "y": 26 * 3, "width": 200 * 3, "height": 44 * 3}, 3, "x")
            self.assertEqual(len(result["gapsPt"]), 2)
            for gap in result["gapsPt"]:
                self.assertAlmostEqual(gap, 8, delta=0.3)

    def test_specimens_draw_only_recorded_anatomy(self):
        sheet = {"presentation": "bottom-sheet", "backdropVisible": True, "headerAction": "none", "grabberVisible": True,
                 "titleFontSize": "20px", "titleFontWeight": 600, "primaryActionBackgroundColor": "#2F3A8F", "primaryActionTextColor": "#FFFFFF",
                 "specimenRows": [{"kind": "radio-list", "labels": ["1", "2", "3"], "activeIndex": 1}]}
        html = component_specimen("sheet", "Sheet", sheet)
        self.assertNotIn("specimen-sheet-close", html)
        self.assertIn("specimen-sheet-grabber", html)
        self.assertEqual(html.count("specimen-sheet-radio-row"), 3)
        self.assertIn("specimen-sheet-close", component_specimen("sheet", "Sheet", {**sheet, "headerAction": "close"}))
        field = component_specimen("input", "Bio", {"backgroundColor": "#FFFFFF", "borderColor": "#DDDDDD", "borderWidth": "1px"})
        self.assertIn("no-icon", field)
        self.assertIn("has-border", field)
        self.assertNotIn("no-icon", component_specimen("search", "Search", {"leadingIcon": "search"}))
        chips = component_specimen("button", "Chips", {"appearance": "chip-group", "visibleItemCount": 4, "itemStructure": "label-only",
                                                        "itemLayout": "row", "activeIndex": 0, "activeTreatment": "fill", "visibleLabels": ["a", "b", "c", "d"]})
        self.assertIn('data-layout="row"', chips)
        tabs = component_specimen("navigation", "Tabs", {"visibleItemCount": 4, "itemStructure": "icon-label", "activeIndex": 0, "activeTreatment": "tint"})
        self.assertNotIn("--specimen-active-weight", tabs)

    def test_close_colors_on_the_same_screen_stay_distinct(self):
        data = self._color_data({"surface": [("a", "#FFFFFF"), ("b", "#FFFFFF"), ("c", "#FFFFFF")], "surface-muted": [("a", "#F7F7F7"), ("c", "#F7F7F7")]}, ["a", "b", "c"])
        report = normalize_tokens(data)
        self.assertEqual(data["colors"]["surface-muted"]["value"], "#F7F7F7")
        self.assertIn(["colors.surface", "colors.surface-muted"], report["nearColors"])

    def test_validator_requires_color_samples_in_v05(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v05()
            del tokens["colors"]["accent"]["measurement"]
            write_package(package, tokens)
            self.assertTrue(any("must list each sampled instance" in error for error in validate(package)))

    def test_css_contains_every_token_literal_and_resolves_references(self):
        data = {"colors": {"accent": {"value": "#2F6FEB"}}, "spacing": {"page": {"value": "16px"}},
                "rounded": {"pill": {"value": "9999px"}}, "elevation": {"flat": {"value": "none"}},
                "typography": {"text-16": {"fontFamily": "system-ui, SF Pro, PingFang SC", "fontSize": "16px", "fontWeight": 400, "lineHeight": "24px"},
                               "text-11": {"fontSize": "11px", "fontFamily": "unknown"}},
                "components": {}}
        css = render_css(data)
        for literal in ("#2F6FEB", "16px", "9999px", "system-ui, SF Pro, PingFang SC", "400", "24px", "11px"):
            self.assertIn(literal, css)
        self.assertNotIn("unknown", css)

    def test_validator_rejects_px390_units_in_v05(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v05()
            tokens["spacing"]["gutter"]["unit"] = "px@390"
            write_package(package, tokens)
            self.assertTrue(any("spacing.gutter.unit must be pt" in error for error in validate(package)))

    def test_device_frame_uses_app_viewport_not_file_width(self):
        image = {"file": "frame.png", "width": 1400, "height": 2600}
        observations = [{"id": "app", "file": "frame.png", "kind": "app-ui", "included": True, "bounds": {"x": .1, "y": .02, "width": .8, "height": .96}}]
        viewport = detect_horizontal_app_viewport(image, observations)
        self.assertEqual(viewport["x"], 140)
        self.assertEqual(viewport["width"], 1120)

    def test_spacing_is_edge_subtraction(self):
        self.assertEqual(spacing_between({"x": 0, "y": 10, "width": 20, "height": 20}, {"x": 0, "y": 42, "width": 20, "height": 10}), 12)
        self.assertEqual(spacing_between({"x": 5, "y": 0, "width": 15, "height": 10}, {"x": 32, "y": 0, "width": 10, "height": 10}, "horizontal"), 12)

    @unittest.skipUnless(has_pil(), "Pillow and NumPy are required")
    def test_measure_solid_color_ignores_border(self):
        from PIL import Image, ImageDraw
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "solid.png"
            image = Image.new("RGB", (40, 40), "#000000")
            ImageDraw.Draw(image).rectangle((4, 4, 35, 35), fill="#FF6800")
            image.save(path)
            result = sample_solid_color(path, {"x": 4, "y": 4, "width": 32, "height": 32})
            self.assertEqual(result["value"], "#FF6800")
            self.assertEqual(result["maxChannelDeviation"], 0)

    def test_radius_fit_uses_quarter_pixel_candidates(self):
        result = fit_corner_radius([6.0, 4.1, 2.8, 1.8, 1.0, 0.4], 12)
        self.assertEqual((result["valuePx"] * 4) % 1, 0)
        self.assertLess(result["fitResidualPx"], 2)

    def test_radius_fit_reports_square_corner_as_zero(self):
        result = fit_corner_radius([0.0, 0.0, 0.0, 0.0], 12)
        self.assertEqual(result["valuePx"], 0)
        self.assertEqual(result["fitResidualPx"], 0)

    def test_aggregation_separates_noise_and_conflict(self):
        compatible = cluster_measurements([15.7, 16.0, 16.3])
        conflict = cluster_measurements([16, 18])
        self.assertEqual(compatible["status"], "compatible")
        self.assertEqual(compatible["value"], 16)
        self.assertEqual(conflict["status"], "conflict")

    def test_validator_accepts_v04_measurements(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v04()
            write_package(package, tokens)
            self.assertEqual(validate(package), [])

    def test_validator_accepts_fractional_px_rounded_in_preview(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v04()
            tokens["spacing"]["gutter"]["value"] = "40.25px"
            tokens["spacing"]["gutter"]["measurement"]["samples"][0]["canonicalPx"] = 40.25
            write_package(package, tokens)
            (package / "design-tokens.css").write_text(":root { --color-accent: #FF385C; --spacing-gutter: 40.25px; --font-weight-body: 400; }", encoding="utf-8")
            self.assertNotIn("40.25px", (package / "design-preview.html").read_text(encoding="utf-8"))
            self.assertEqual(validate(package), [])

    def test_validator_accepts_fractional_font_size_shown_exactly_in_preview(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v04()
            tokens["typography"]["body"]["fontSize"] = "15.75px"
            for sample in tokens["typography"]["body"]["measurement"]["samples"]:
                sample["canonicalPx"] = 15.75
            write_package(package, tokens)
            (package / "design-tokens.css").write_text(":root { --color-accent: #FF385C; --spacing-gutter: 40px; --font-size-body: 15.75px; --font-weight-body: 400; }", encoding="utf-8")
            self.assertIn("15.75px", (package / "design-preview.html").read_text(encoding="utf-8"))
            self.assertFalse([e for e in validate(package) if "missing token value" in e])

    def test_validator_rejects_v04_without_normalization(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v04()
            del tokens["source"]["normalization"]
            write_package(package, tokens)
            self.assertTrue(any("source.normalization" in error for error in validate(package)))

    def test_validator_rejects_dimension_without_instances(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v04()
            del tokens["spacing"]["gutter"]["measurement"]
            write_package(package, tokens)
            self.assertTrue(any("measurement is required" in error for error in validate(package)))

    def test_validator_rejects_measured_font_fit(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v04()
            tokens["typography"]["body"]["evidence"] = "measured"
            write_package(package, tokens)
            self.assertTrue(any("must not be measured" in error for error in validate(package)))

    def test_validator_rejects_component_region_as_typography_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v04()
            tokens["typography"]["body"]["evidenceRefs"] = ["screen:app-ui:main"]
            tokens["typography"]["body"]["measurement"]["samples"][0]["evidenceRef"] = "screen:app-ui:main"
            write_package(package, tokens)
            errors = validate(package)
            self.assertTrue(any("subject: text" in error for error in errors))

    def test_validator_rejects_mixed_text_roles_in_one_typography_token(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v04()
            text_observation = {
                "id": "screen:text:footnote", "file": "screen.png", "kind": "app-ui", "included": True,
                "subject": "text", "text": {"role": "footnote", "scope": "single-style-run"},
                "bounds": {"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.04}, "description": "One footnote run only",
            }
            raw = bounds_from_normalized(text_observation["bounds"], 1170, 2532)
            text_observation["rawBoundsPx"] = raw
            text_observation["canonicalBoundsPx"] = canonicalize_bounds(raw, {"x": 0, "y": 0}, 1 / 3)
            text_observation["measurement"] = {"unit": "px@390", "method": "source-pixel-bounds", "uncertaintyPx": 0.33}
            tokens["source"]["observations"].append(text_observation)
            tokens["typography"]["body"]["fontSize"] = "16px"
            tokens["typography"]["body"]["evidence"] = "inferred"
            tokens["typography"]["body"]["evidenceRefs"].append("screen:text:footnote")
            tokens["typography"]["body"]["measurement"] = {"aggregation": "median-within-tolerance", "samples": [
                {"evidenceRef": "screen:text:body", "canonicalPx": 16, "method": "local ink-height clustering", "uncertaintyPx": 1},
                {"evidenceRef": "screen:text:footnote", "canonicalPx": 16, "method": "local ink-height clustering", "uncertaintyPx": 1},
            ]}
            write_package(package, tokens)
            errors = validate(package)
            self.assertTrue(any("share one text.role" in error for error in errors))

    def test_validator_rejects_text_observation_that_spans_multiple_styles(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v04()
            tokens["source"]["observations"][-1]["text"]["scope"] = "multi-style-component"
            write_package(package, tokens)
            errors = validate(package)
            self.assertTrue(any("single-style-run" in error for error in errors))

    def test_validator_rejects_typography_samples_outside_aggregation_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v04()
            second = {
                "id": "screen:text:body-two", "file": "screen.png", "kind": "app-ui", "included": True,
                "subject": "text", "text": {"role": "body", "scope": "single-style-run"},
                "bounds": {"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.04}, "description": "A second body-text run only",
            }
            raw = bounds_from_normalized(second["bounds"], 1170, 2532)
            second["rawBoundsPx"] = raw
            second["canonicalBoundsPx"] = canonicalize_bounds(raw, {"x": 0, "y": 0}, 1 / 3)
            second["measurement"] = {"unit": "px@390", "method": "source-pixel-bounds", "uncertaintyPx": 0.33}
            tokens["source"]["observations"].append(second)
            tokens["typography"]["body"]["fontSize"] = "16px"
            tokens["typography"]["body"]["evidence"] = "inferred"
            tokens["typography"]["body"]["evidenceRefs"].append("screen:text:body-two")
            tokens["typography"]["body"]["measurement"] = {"aggregation": "median-within-tolerance", "samples": [
                {"evidenceRef": "screen:text:body", "canonicalPx": 14, "method": "local ink-height clustering", "uncertaintyPx": 0.2},
                {"evidenceRef": "screen:text:body-two", "canonicalPx": 16, "method": "local ink-height clustering", "uncertaintyPx": 0.2},
            ]}
            write_package(package, tokens)
            errors = validate(package)
            self.assertTrue(any("more than 1px@390" in error for error in errors))

    def test_validator_rejects_temporary_reconstruction_model(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v04()
            tokens["reconstruction"] = {"html": "temporary.html"}
            write_package(package, tokens)
            self.assertTrue(any("temporary reconstruction" in error for error in validate(package)))
    def test_manifest_requires_only_images(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "screen.png").write_bytes(minimal_png())
            manifest = build_manifest(root)
            self.assertEqual(manifest["version"], "0.2")
            self.assertIsNone(manifest["contextFile"])
            self.assertEqual(manifest["images"][0]["width"], 320)
            self.assertEqual(len(manifest["images"][0]["sha256"]), 64)

    def test_manifest_flags_byte_identical_duplicates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            png = minimal_png(10, 10)
            (root / "one.png").write_bytes(png)
            (root / "two.png").write_bytes(png)
            manifest = build_manifest(root)
            self.assertEqual(manifest["images"][1]["duplicateOf"], "one.png")
            self.assertIn("Byte-identical duplicate", manifest["warnings"][0])

    def test_preview_is_chinese_first_and_bilingual(self):
        preview = render(valid_tokens())
        self.assertIn('<html lang="zh-CN">', preview)
        self.assertIn('data-set-locale="zh-CN"', preview)
        self.assertIn('data-set-locale="en"', preview)
        self.assertIn("原图信息", preview)
        self.assertNotIn("概览与范围", preview)
        self.assertNotIn("区域证据与排除", preview)
        self.assertIn("App 名称", preview)
        self.assertIn("Platform", preview)
        self.assertNotIn("#2563eb", preview.lower())

    def test_preview_uses_horizontal_source_gallery_and_visual_evidence(self):
        preview = render(valid_tokens(), {"screen.png": "design-preview-assets/screen.png"})
        self.assertIn('class="source-strip"', preview)
        self.assertIn('overflow-x:auto', preview)
        self.assertIn('border-radius:12px', preview)
        self.assertIn('.source-strip::-webkit-scrollbar', preview)
        self.assertIn('scrollbar-color:#d7d9dd transparent', preview)
        self.assertIn('class="evidence-popover"', preview)
        self.assertIn('class="evidence-highlight"', preview)
        self.assertIn('src="design-preview-assets/screen.png"', preview)
        source_section = preview.split('class="source-strip"', 1)[1].split('class="meta-grid"', 1)[0]
        self.assertNotIn('<figcaption>', source_section)

    def test_evidence_popovers_use_viewport_positioning_and_reflow(self):
        preview = render(valid_tokens(), {"screen.png": "design-preview-assets/screen.png"})
        self.assertIn('.evidence-popover { position:fixed;', preview)
        self.assertIn('function placeEvidencePopover(evidence)', preview)
        self.assertIn('window.addEventListener(\'resize\', repositionVisibleEvidence)', preview)
        self.assertIn('window.addEventListener(\'scroll\', repositionVisibleEvidence, true)', preview)

    def test_evidence_popovers_hide_filename_and_coordinate_captions(self):
        preview = render(valid_tokens(), {"screen.png": "design-preview-assets/screen.png"})
        self.assertIn('class="evidence-shot"', preview)
        self.assertIn('class="evidence-highlight"', preview)
        self.assertNotIn('<figcaption>', preview)
        self.assertNotIn('.evidence-shot figcaption', preview)

    def test_preview_uses_section_surfaces_not_token_card_chrome(self):
        preview = render(valid_tokens())
        self.assertIn('class="section-panel"', preview)
        self.assertIn('class="grid token-grid"', preview)
        self.assertIn('class="visual-stack"', preview)
        self.assertIn('.card { position:relative; min-width:0; padding:16px; background:transparent; }', preview)
        self.assertNotIn('border:1px solid var(--line); border-radius:16px; background:var(--panel); padding:16px;', preview)

    def test_prepare_source_assets_copies_original_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "sources"
            output = root / "package" / "design-preview.html"
            source.mkdir()
            original = minimal_png()
            (source / "screen.png").write_bytes(original)
            mapping = prepare_source_assets(valid_tokens(), source, output)
            self.assertEqual(mapping["screen.png"], "design-preview-assets/screen.png")
            self.assertEqual((root / "package" / "design-preview-assets" / "screen.png").read_bytes(), original)

    def test_preview_does_not_invent_unseen_component(self):
        tokens = valid_tokens()
        tokens["components"] = {
            "listing-card": {
                "evidence": "measured",
                "confidence": 0.9,
                "sources": ["screen.png"],
            }
        }
        preview = render(tokens)
        self.assertIn("listing-card", preview)
        self.assertIn("不生成模拟控件", preview)
        self.assertNotIn('<button class="button-preview"', preview)
        self.assertNotIn("primary-cta", preview)

    def test_preview_uses_real_component_token_values(self):
        tokens = valid_tokens()
        tokens["components"] = {
            "primary-cta": {
                "kind": "button",
                "label": {"zh-CN": "继续", "en": "Continue"},
                "properties": {"backgroundColor": "{colors.accent}", "textColor": "#FFFFFF", "rounded": "9999px"},
                "evidence": "measured",
                "confidence": 0.9,
                "evidenceRefs": ["screen:app-ui:main"],
                "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible-default"}],
            }
        }
        preview = render(tokens)
        self.assertIn("background:#FF385C", preview)
        self.assertIn('class="component-specimen"', preview)
        self.assertIn('border-radius:9999px', preview)
        self.assertNotIn('class="phone-wireframe"', preview)
        self.assertNotIn("#2563eb", preview.lower())

    def test_preview_maps_typography_css_and_respects_flat_elevation(self):
        tokens = valid_tokens()
        tokens["typography"] = {
            "body": {
                "fontFamily": "system-ui", "fontSize": "16px", "fontWeight": 400, "lineHeight": 1.5,
                "evidence": "inferred", "confidence": 0.7, "evidenceRefs": ["screen:app-ui:main"],
            }
        }
        tokens["elevation"] = {
            "flat": {"value": "flat", "evidence": "measured", "confidence": 0.9, "evidenceRefs": ["screen:app-ui:main"]}
        }
        preview = render(tokens)
        self.assertIn("font-family:system-ui", preview)
        self.assertNotIn("fontFamily:", preview)
        self.assertIn('class="token-table"', preview)
        self.assertIn('class="elevation-stage"', preview)
        self.assertIn('class="elevation-surface" data-depth="flat"', preview)
        elevation_section = preview.split('<section><h2><span data-locale="zh-CN">形状与层级', 1)[1].split('<section><h2><span data-locale="zh-CN">组件', 1)[0]
        self.assertNotIn('class="phone-wireframe"', elevation_section)

    def test_preview_renders_source_instances_without_generic_page_context(self):
        tokens = valid_tokens()
        base = tokens["components"]["search-field"]
        tokens["components"].update({
            "category-tab": {**base, "kind": "tab", "label": {"zh-CN": "分类标签", "en": "Category tabs"}, "properties": {"visibleItemCount": 3, "itemStructure": "icon-label", "activeIndex": 0, "activeTreatment": "fill"}},
            "listing-card": {**base, "kind": "card", "label": {"zh-CN": "房源卡片", "en": "Listing card"}},
            "bottom-navigation": {**base, "kind": "navigation", "label": {"zh-CN": "底部导航", "en": "Bottom navigation"}, "properties": {"visibleItemCount": 5, "itemStructure": "icon-label", "activeIndex": 0, "activeTreatment": "fill"}},
            "detail-sheet": {**base, "kind": "sheet", "label": {"zh-CN": "详情面板", "en": "Detail sheet"}},
        })
        preview = render(tokens)
        self.assertIn('class="source-instance"', preview)
        self.assertNotIn('class="phone-wireframe"', preview)
        self.assertNotIn('data-highlight="search"', preview)
        self.assertNotIn('data-highlight="tabs"', preview)
        self.assertNotIn('data-highlight="card"', preview)
        self.assertNotIn('data-highlight="navigation"', preview)
        self.assertNotIn('data-highlight="sheet"', preview)
        self.assertIn("组件样式", preview)
        self.assertIn("样式说明", preview)
        self.assertIn("页面案例", preview)
        self.assertIn('class="component-layout"', preview)

    def test_group_components_use_readable_ordinal_labels(self):
        tokens = valid_tokens()
        base = tokens["components"]["search-field"]
        tokens["components"] = {
            "category-tab": {**base, "kind": "tab", "properties": {"visibleItemCount": 3, "itemStructure": "icon-label", "activeIndex": 0, "activeTreatment": "fill"}},
            "bottom-navigation": {**base, "kind": "navigation", "properties": {"visibleItemCount": 5, "itemStructure": "icon-label", "activeIndex": 0, "activeTreatment": "fill"}},
        }
        preview = render(tokens)
        self.assertIn("选项一", preview)
        self.assertIn("选项五", preview)
        self.assertIn('class="source-instance"', preview)
        self.assertNotIn('class="phone-wireframe"', preview)
        self.assertNotIn('<i class="wf-label"', preview)

    def test_component_product_color_only_affects_the_highlighted_target(self):
        tokens = valid_tokens()
        base = tokens["components"]["search-field"]
        tokens["components"] = {
            "search-submit-button": {**base, "kind": "button", "properties": {"backgroundColor": "#FF385C", "textColor": "#FFFFFF", "rounded": "9999px"}},
            "services-explore-button": {**base, "kind": "button", "properties": {"backgroundColor": "#222222", "textColor": "#FFFFFF", "rounded": "16px"}},
        }
        preview = render(tokens)
        self.assertIn('background:#FF385C', preview)
        self.assertIn('background:#222222', preview)
        self.assertNotIn('--wf-target-bg', preview)
        self.assertNotIn('class="phone-wireframe"', preview)

    def test_preview_does_not_invent_group_anatomy_or_search_shadow(self):
        tokens = valid_tokens()
        tokens["components"]["search-field"]["properties"].pop("elevation")
        tokens["components"]["tabs"] = {
            "kind": "tab", "label": "Tabs", "properties": {}, "evidence": "measured", "confidence": 0.9,
            "evidenceRefs": ["screen:app-ui:main"], "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
        }
        preview = render(tokens)
        self.assertIn("缺少可见项目数量、项目结构或选中态证据", preview)
        self.assertIn('class="source-instance"', preview)
        self.assertNotIn('class="phone-wireframe"', preview)
        self.assertNotIn('data-highlight="tabs"', preview)

    def test_button_family_renders_explicit_variants_and_real_icons(self):
        tokens = valid_tokens()
        tokens["components"] = {
            "button": {
                "kind": "button", "label": {"zh-CN": "按钮", "en": "Button"}, "properties": {},
                "evidence": "inferred", "confidence": 0.9,
                "evidenceRefs": ["screen:app-ui:main"],
                "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
                "variants": {
                    "icon-menu": {
                        "kind": "button", "label": {"zh-CN": "菜单", "en": "Menu"},
                        "properties": {"appearance": "icon-only", "icon": "menu", "backgroundColor": "#FFFFFF", "rounded": "9999px"},
                        "evidence": "measured", "confidence": 0.9, "evidenceRefs": ["screen:app-ui:main"],
                        "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
                    },
                    "primary": {
                        "kind": "button", "label": {"zh-CN": "继续", "en": "Continue"},
                        "properties": {"backgroundColor": "#FF385C", "textColor": "#FFFFFF", "rounded": "16px"},
                        "evidence": "measured", "confidence": 0.9, "evidenceRefs": ["screen:app-ui:main"],
                        "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
                    },
                },
            }
        }
        preview = render(tokens)
        self.assertIn('data-design-path="components.button.variants.icon-menu"', preview)
        self.assertIn('data-design-path="components.button.variants.primary"', preview)
        self.assertIn('icon-menu"', preview)
        self.assertEqual(preview.count('class="component-variant"'), 2)
        self.assertNotIn('class="phone-wireframe"', preview)

    def test_evidence_highlight_uses_true_source_aspect_ratio(self):
        tokens = valid_tokens()
        tokens["source"]["images"][0].update({"width": 320, "height": 640})
        preview = render(tokens, {"screen.png": "asset.png"})
        self.assertIn('class="evidence-image" style="aspect-ratio:320/640"', preview)
        self.assertIn('data-natural-width="320" data-natural-height="640"', preview)
        self.assertIn('class="evidence-highlight" style="left:0.000%;top:0.000%;width:100.000%;height:90.000%', preview)

    def test_preview_uses_full_image_fit_for_evidence_popovers(self):
        preview = render(valid_tokens(), {"screen.png": "asset.png"})
        self.assertIn("function fitEvidenceImages(popover)", preview)
        self.assertIn("image.style.height", preview)
        self.assertIn("object-fit:fill", preview)

    def test_preview_keeps_fixed_shape_and_elevation_plates(self):
        tokens = valid_tokens()
        tokens["rounded"] = {
            "circle": {"value": "9999px", "evidence": "measured", "confidence": 0.9, "evidenceRefs": ["screen:app-ui:main"]},
            "input": {"value": "28px", "evidence": "measured", "confidence": 0.9, "evidenceRefs": ["screen:app-ui:main"]},
        }
        tokens["elevation"] = {
            "floating": {
                "value": "visible soft diffuse shadow", "evidence": "measured", "confidence": 0.8,
                "measurement": {"zh-CN": "精确值未知。", "en": "Exact value unknown."},
                "evidenceRefs": ["screen:app-ui:main"],
            }
        }
        preview = render(tokens)
        self.assertIn('class="shape-grid token-grid"', preview)
        self.assertIn('class="elevation-grid token-grid"', preview)
        self.assertIn('class="visual-stack"', preview)
        self.assertEqual(preview.count('class="visual-group"'), 2)
        self.assertIn('.visual-group + .visual-group { margin-top:24px; padding-top:24px; border-top:1px solid var(--line); }', preview)
        self.assertIn('grid-template-columns:repeat(auto-fill,300px)', preview)
        self.assertNotIn('class="visual-pairs"', preview)
        self.assertNotIn('.visual-pairs > div + div', preview)
        self.assertIn('.isolated-specimen { width:300px; height:190px;', preview)
        self.assertIn('.elevation-stage { width:300px; height:190px;', preview)
        self.assertIn('grid-template-columns:300px; justify-content:start', preview)

    def test_preview_merges_component_heading_and_matches_tabs_anatomy(self):
        tokens = valid_tokens()
        tokens["components"] = {
            "mode-tabs": {
                "kind": "tab", "label": {"zh-CN": "工作模式切换", "en": "Work mode tabs"},
                "properties": {
                    "backgroundColor": "#E8E8E9", "textColor": "#222222", "activeColor": "#222222",
                    "inactiveColor": "#999999", "activeBackgroundColor": "#FFFFFF", "rounded": "14px",
                    "visibleItemCount": 2, "itemStructure": "label-only", "activeIndex": 0, "activeTreatment": "fill",
                    "visibleLabels": [{"zh-CN": "云端工作", "en": "Cloud work"}, {"zh-CN": "连接电脑", "en": "Connect computer"}],
                },
                "evidence": "measured", "confidence": 0.9, "evidenceRefs": ["screen:app-ui:main"],
                "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
            }
        }
        preview = render(tokens)
        self.assertEqual(preview.count('class="component-variant-title"><strong>mode-tabs'), 1)
        self.assertIn("云端工作", preview)
        self.assertIn("连接电脑", preview)
        self.assertIn("--specimen-active-bg:#FFFFFF", preview)
        self.assertIn('.component-specimen { width:320px; height:250px;', preview)

    def test_preview_keeps_six_tab_labels_inside_the_specimen(self):
        tokens = valid_tokens()
        tokens["components"]["category-tabs"] = {
            "kind": "tab", "label": "Categories", "evidence": "measured", "confidence": .9,
            "evidenceRefs": ["screen:app-ui:main"], "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
            "properties": {"visibleItemCount": 6, "itemStructure": "label-only", "activeIndex": 0, "activeTreatment": "fill", "backgroundColor": "#FFFFFF", "activeColor": "#222", "inactiveColor": "#777", "rounded": "0px", "visibleLabels": ["我的", "大学", "高中", "初中小学", "词组", "留学"]},
        }
        preview = render(tokens)
        self.assertIn('.specimen-group[data-structure="label-only"] { width:100%;', preview)
        self.assertIn('text-overflow:ellipsis', preview)
        self.assertIn('初中小学', preview)

    def test_preview_draws_observed_dialog_anatomy(self):
        tokens = valid_tokens()
        tokens["components"] = {"notice": {
            "kind": "sheet", "label": "Notice", "evidence": "measured", "confidence": .9,
            "evidenceRefs": ["screen:app-ui:main"], "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
            "properties": {"presentation": "bottom-sheet", "backdropVisible": True, "headerAction": "close", "title": "新的⼀天, 04:00 开始", "titleFontSize": "16px", "titleFontWeight": "600", "specimenRows": [{"kind": "outline-action", "label": "已阅读"}], "primaryActionLabel": "我知道了", "primaryActionBackgroundColor": "#111111", "primaryActionTextColor": "#FFFFFF", "rounded": "28px"},
        }}
        preview = render(tokens)
        self.assertIn('class="specimen-sheet-stage"', preview)
        self.assertIn('新的⼀天, 04:00 开始', preview)
        self.assertIn('我知道了', preview)

    def test_preview_uses_recorded_border_selection_without_white_inset(self):
        tokens = valid_tokens()
        tokens["components"] = {"ratio-options": {
            "kind": "tab", "label": "Ratios", "evidence": "measured", "confidence": .9,
            "evidenceRefs": ["screen:app-ui:main"], "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
            "properties": {"visibleItemCount": 3, "itemStructure": "icon-label", "activeIndex": 2, "activeTreatment": "border", "activeBorderWidth": "2px", "activeBorderColor": "#111111", "backgroundColor": "#F4F4F4", "activeBackgroundColor": "#FFFFFF", "activeColor": "#111111", "inactiveColor": "#111111", "rounded": "14px", "visibleLabels": ["1:1", "4:3", "9:16"]},
        }}
        preview = render(tokens)
        self.assertIn('data-active-treatment="border"', preview)
        self.assertIn('--specimen-active-border-width:2px', preview)
        self.assertNotIn('specimen-item.is-active:after', preview)
        self.assertIn('.evidence-highlight { position:absolute; border:2px solid var(--focus);', preview)
        self.assertNotIn('box-shadow:0 0 0 1px #fff inset', preview)

    def test_preview_uses_evidence_only_sheet_without_complete_anatomy(self):
        tokens = valid_tokens()
        tokens["components"] = {"sheet": {
            "kind": "sheet", "label": "Notice", "evidence": "measured", "confidence": .9,
            "evidenceRefs": ["screen:app-ui:main"], "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
            "properties": {"title": "Notice", "primaryActionLabel": "Confirm", "rounded": "16px"},
        }}
        preview = render(tokens)
        self.assertIn("未记录足以忠实重绘的组件结构", preview)
        component_section = preview.split('<section><h2><span data-locale="zh-CN">组件', 1)[1]
        self.assertNotIn('class="specimen-sheet-stage"', component_section)

    def test_validator_rejects_group_without_selected_state_treatment(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens_v04()
            tokens["components"]["ratio-options"] = {
                "kind": "tab", "label": "Ratios", "evidence": "measured", "confidence": .9,
                "evidenceRefs": ["screen:app-ui:main"], "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
                "properties": {"visibleItemCount": 3, "itemStructure": "icon-label", "activeIndex": 1, "activeTreatment": "border", "activeBorderWidth": "2px", "activeBorderColor": "#111111"},
            }
            write_package(package, tokens)
            self.assertEqual(validate(package), [])
            del tokens["components"]["ratio-options"]["properties"]["activeTreatment"]
            write_package(package, tokens)
            self.assertTrue(any("activeTreatment" in error for error in validate(package)))

    def test_preview_hides_internal_measurement_and_process_sections(self):
        tokens = valid_tokens_v04()
        preview = render(tokens)
        self.assertNotIn('px@390 ·', preview)
        self.assertNotIn('Evidence summary', preview)
        self.assertNotIn('Themes &amp; explicit variants', preview)
        self.assertNotIn('Do&#x27;s and Don&#x27;ts', preview)

    def test_preview_renders_inferred_principles_and_rounds_user_dimensions(self):
        tokens = valid_tokens()
        tokens["documentation"]["principles"] = [{
            "id": "contrast",
            "title": {"zh-CN": "浅色画布与清晰文字层级", "en": "Light canvas and clear type"},
            "summary": {"zh-CN": "用白色画布和深色文字建立层级。", "en": "Use a white canvas and dark type for hierarchy."},
            "evidence": "inferred",
            "evidenceRefs": ["screen:app-ui:main"],
        }]
        tokens["spacing"] = {"gutter": {"value": "16.25px", "evidence": "measured", "confidence": .9, "evidenceRefs": ["screen:app-ui:main"]}}
        tokens["rounded"] = {"button": {"value": "19.5px", "evidence": "measured", "confidence": .9, "evidenceRefs": ["screen:app-ui:main"]}}
        preview = render(tokens)
        self.assertIn("浅色画布与清晰文字层级", preview)
        self.assertIn("用白色画布和深色文字建立层级。", preview)
        self.assertIn("16px", preview)
        self.assertIn("20px", preview)
        self.assertNotIn("16.25px", preview)
        self.assertNotIn("19.5px", preview)

    def test_preview_groups_header_action_with_button_and_uses_bubble_icon(self):
        tokens = valid_tokens()
        tokens["components"] = {
            "button": {
                "kind": "button", "label": "Button", "properties": {}, "evidence": "inferred", "confidence": 0.9,
                "evidenceRefs": ["screen:app-ui:main"], "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
                "variants": {
                    "icon-menu": {
                        "kind": "button", "label": "Menu", "properties": {"appearance": "icon-only", "icon": "menu", "backgroundColor": "#FFFFFF", "rounded": "9999px"},
                        "evidence": "measured", "confidence": 0.9, "evidenceRefs": ["screen:app-ui:main"], "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
                    },
                    "icon-header-action": {
                        "kind": "button", "label": "Header action", "properties": {"appearance": "icon-only", "icon": "header-action", "backgroundColor": "#FFFFFF", "rounded": "9999px"},
                        "evidence": "measured", "confidence": 0.9, "evidenceRefs": ["screen:app-ui:main"], "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
                    },
                },
            }
        }
        preview = render(tokens)
        self.assertEqual(preview.count('data-design-path="components.button.variants.'), 2)
        self.assertIn('class="specimen-icon icon-header-action"', preview)
        self.assertIn('.icon-header-action:before', preview)

    def test_preview_uses_compact_horizontal_source_instances(self):
        tokens = valid_tokens()
        tokens["components"]["search-field"]["evidenceRefs"] = ["screen:app-ui:main", "screen:app-ui:main"]
        tokens["components"]["search-field"]["instances"] = [
            {"evidenceRef": "screen:app-ui:main", "state": "first"},
            {"evidenceRef": "screen:app-ui:main", "state": "second"},
        ]
        preview = render(tokens, {"screen.png": "asset.png"})
        self.assertIn("grid-auto-flow:column", preview)
        self.assertIn("grid-auto-columns:128px", preview)
        self.assertIn(".source-instance { width:128px; min-width:128px; margin:0; padding:0; border:0; background:transparent; }", preview)
        self.assertIn(".source-instance-image { position:relative; width:128px; max-width:128px;", preview)
        self.assertIn('data-instance-count="2"', preview)
        component_section = preview.split('<section><h2><span data-locale="zh-CN">组件', 1)[1].split('<section><h2><span data-locale="zh-CN">更多规范', 1)[0]
        self.assertNotIn('<figcaption>', component_section)
        self.assertNotIn('data-evidence-trigger="component-', component_section)

    def test_spacing_uses_balanced_table_columns(self):
        tokens = valid_tokens()
        tokens["spacing"] = {
            "page-gutter": {"value": "20px", "evidence": "measured", "confidence": 0.8, "evidenceRefs": ["screen:app-ui:main"]}
        }
        preview = render(tokens)
        self.assertIn('class="spacing-table"', preview)
        self.assertIn('class="spacing-header"', preview)
        self.assertIn('grid-template-columns:minmax(150px,220px) 72px minmax(120px,1fr) 110px', preview)
        row = preview.split('data-design-path="spacing.page-gutter"', 1)[1].split('</div>', 4)
        self.assertIn('class="value">20px', row[0])

    def test_component_variants_use_uniform_four_part_layout(self):
        tokens = valid_tokens()
        preview = render(tokens, {"screen.png": "asset.png"})
        component_section = preview.split('<section><h2><span data-locale="zh-CN">组件', 1)[1].split('<section><h2><span data-locale="zh-CN">更多规范', 1)[0]
        self.assertIn('class="component-variant-title"', component_section)
        self.assertIn("组件样式", component_section)
        self.assertIn("样式说明", component_section)
        self.assertIn("页面案例", component_section)
        self.assertIn('class="property-list"', component_section)
        self.assertNotIn("查看来源", component_section)
        self.assertNotIn("screen.png · x=", component_section)

    def test_preview_uses_more_guidance_without_draft_token_cards(self):
        preview = render(valid_tokens())
        self.assertIn("更多规范", preview)
        self.assertNotIn("Token 架构", preview)
        self.assertNotIn("版本与弃用", preview)

    def test_validator_rejects_group_component_without_visible_anatomy(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens()
            tokens["components"]["tabs"] = {
                "kind": "tab", "label": "Tabs", "properties": {}, "evidence": "measured", "confidence": 0.9,
                "evidenceRefs": ["screen:app-ui:main"], "instances": [{"evidenceRef": "screen:app-ui:main", "state": "visible"}],
            }
            write_package(package, tokens)
            errors = validate(package)
            self.assertTrue(any("visibleItemCount" in error for error in errors))
            self.assertTrue(any("itemStructure" in error for error in errors))

    def test_validator_accepts_evidence_backed_v03_draft(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            write_package(package, valid_tokens())
            self.assertEqual(validate(package), [])

    def test_validator_rejects_stale_design_projection(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            write_package(package, valid_tokens())
            design = package / "DESIGN.md"
            design.write_text(design.read_text(encoding="utf-8").replace("#FF385C", "#000000", 1), encoding="utf-8")
            self.assertTrue(any("DESIGN.md is stale" in error for error in validate(package)))

    def test_validator_rejects_preview_product_rule_not_in_model(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            write_package(package, valid_tokens())
            preview = package / "design-preview.html"
            preview.write_text(preview.read_text(encoding="utf-8").replace("</main>", '<div data-design-path="components.fake-button">fake</div></main>'), encoding="utf-8")
            self.assertTrue(any("design-preview.html is stale" in error for error in validate(package)))

    def test_validator_rejects_excluded_token_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens()
            tokens["colors"]["accent"]["evidenceRefs"] = ["screen:watermark:footer"]
            write_package(package, tokens)
            errors = validate(package)
            self.assertTrue(any("must not reference excluded observation" in error for error in errors))

    def test_validator_rejects_component_without_visible_instance(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens()
            tokens["components"]["search-field"]["instances"] = []
            write_package(package, tokens)
            errors = validate(package)
            self.assertTrue(any("visible instance" in error for error in errors))

    def test_final_rejects_unresolved_high_impact_conflict(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens()
            tokens["status"] = "confirmed"
            tokens["confirmation"]["userConfirmed"] = True
            tokens["conflicts"] = [{
                "id": "button-color", "path": "components.button.properties.backgroundColor", "impact": "high",
                "reason": "Two visible colors", "resolutionStatus": "needs-confirmation",
                "candidates": [
                    {"value": "#FF385C", "evidenceRefs": ["screen:app-ui:main"]},
                    {"value": "#2563EB", "evidenceRefs": ["screen:app-ui:main"]},
                ],
            }]
            write_package(package, tokens)
            errors = validate(package, final=True)
            self.assertTrue(any("high-impact conflicts" in error for error in errors))

    def test_unresolved_conflict_rejects_existing_canonical_value(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            tokens = valid_tokens()
            tokens["conflicts"] = [{
                "id": "accent-color", "path": "colors.accent.value", "impact": "high",
                "reason": "Two visible colors", "resolutionStatus": "needs-confirmation",
                "candidates": [
                    {"value": "#FF385C", "evidenceRefs": ["screen:app-ui:main"]},
                    {"value": "#2563EB", "evidenceRefs": ["screen:app-ui:main"]},
                ],
            }]
            write_package(package, tokens)
            errors = validate(package)
            self.assertTrue(any("canonical value still exists" in error for error in errors))

    def test_legacy_schema_gets_migration_warning(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp)
            (package / "design-tokens.json").write_text('{"version":"0.1"}', encoding="utf-8")
            self.assertTrue(validation_warnings(package))


if __name__ == "__main__":
    unittest.main()
