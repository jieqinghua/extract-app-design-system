import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "benchmark"))

from score import ciede2000, delta_e, load_case, oracle_package, score_package  # noqa: E402


class BenchmarkScorerTests(unittest.TestCase):
    def test_ciede2000_matches_sharma_reference_pair(self):
        self.assertAlmostEqual(ciede2000((50, 2.6772, -79.7751), (50, 0, -82.7485)), 2.0425, places=4)

    def test_drift_case_colors_sit_in_their_intended_bands(self):
        case = load_case("03-drift")
        colors = case["expect"]["drift"][0]
        for variant in colors["variants"]:
            self.assertAlmostEqual(delta_e(colors["canonical"], variant["value"]), variant["deltaE"], places=1)
        self.assertGreater(delta_e("#2F6FEB", case["expect"]["distinct"][0]["value"]), 5)

    def test_oracle_scores_perfectly_on_every_case(self):
        for case_id in ("01-baseline", "02-mixed-devices", "03-drift"):
            case = load_case(case_id)
            report = score_package(oracle_package(case), case)
            self.assertEqual(report["overall"], 100.0, case_id)

    def test_proportional_390_scaling_loses_tokens_on_other_devices(self):
        # What a "scale every screenshot to 390px wide" extractor reports for the 375pt screenshot.
        case = load_case("02-mixed-devices")
        package = oracle_package(case)
        for category in ("spacing", "rounded"):
            for item in package[category].values():
                if item["value"] != "full":
                    item["value"] = f"{float(item['value'][:-2]) * 390 / 375:.2f}px"
                    item["unit"] = "px@390"
        report = score_package(package, case)
        self.assertLess(report["categories"]["spacing"]["recall"], 1.0)
        self.assertIsNotNone(report["unitWarning"])

    def test_promoting_drift_to_tokens_fails_checks(self):
        case = load_case("03-drift")
        package = oracle_package(case)
        package["colors"]["primary-alt"] = {"value": "#2A66E0"}
        package["spacing"]["lg-alt"] = {"value": "15pt", "unit": "pt"}
        package["inconsistencies"] = []
        report = score_package(package, case)
        failed = {check["id"] for check in report["checks"] if not check["passed"]}
        self.assertIn("drift:colors:#2A66E0:not-promoted", failed)
        self.assertIn("drift:spacing:15:not-promoted", failed)
        self.assertIn("drift:colors:#2A66E0:recorded", failed)
        self.assertLess(report["overall"], 90)

    def test_averaged_canonical_color_fails(self):
        case = load_case("03-drift")
        package = oracle_package(case)
        package["colors"]["primary"]["value"] = "#2E6CE7"  # mean of the three primaries
        report = score_package(package, case)
        canonical = next(c for c in report["checks"] if c["id"] == "drift:colors:#2F6FEB:canonical")
        self.assertFalse(canonical["passed"])

    def test_merging_pressed_state_into_primary_fails(self):
        case = load_case("03-drift")
        package = oracle_package(case)
        package["components"] = {}
        report = score_package(package, case)
        distinct = next(c for c in report["checks"] if c["id"].startswith("distinct:"))
        self.assertFalse(distinct["passed"])

    def test_names_do_not_matter_only_values(self):
        case = load_case("01-baseline")
        package = oracle_package(case)
        package["colors"] = {f"c{i}": item for i, item in enumerate(copy.deepcopy(package["colors"]).values())}
        self.assertEqual(score_package(package, case)["overall"], 100.0)


if __name__ == "__main__":
    unittest.main()
