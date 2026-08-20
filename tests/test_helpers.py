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
from scripts.measure_390 import (
    bounds_from_normalized, canonical_scale, canonicalize_bounds,
    cluster_measurements, detect_horizontal_app_viewport, fit_corner_radius,
    sample_solid_color, spacing_between,
)
from scripts.render_design_md import render as render_design_md
from scripts.render_preview import prepare_source_assets, render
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
    def test_1170_and_780_normalize_exactly_to_390(self):
        self.assertEqual(canonical_scale(1170), 1 / 3)
        self.assertEqual(canonical_scale(780), 0.5)
        self.assertEqual(canonicalize_bounds({"x": 30, "y": 60, "width": 300, "height": 90}, {"x": 0, "y": 0}, 1 / 3), {"x": 10.0, "y": 20.0, "width": 100.0, "height": 30.0})

    def test_device_frame_uses_app_viewport_not_file_width(self):
        image = {"file": "frame.png", "width": 1400, "height": 2600}
        observations = [{"id": "app", "file": "frame.png", "kind": "app-ui", "included": True, "bounds": {"x": .1, "y": .02, "width": .8, "height": .96}}]
        viewport = detect_horizontal_app_viewport(image, observations)
        self.assertEqual(viewport["x"], 140)
        self.assertEqual(viewport["width"], 1120)

    def test_spacing_is_edge_subtraction(self):
        self.assertEqual(spacing_between({"x": 0, "y": 10, "width": 20, "height": 20}, {"x": 0, "y": 42, "width": 20, "height": 10}), 12)
        self.assertEqual(spacing_between({"x": 5, "y": 0, "width": 15, "height": 10}, {"x": 32, "y": 0, "width": 10, "height": 10}, "horizontal"), 12)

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
