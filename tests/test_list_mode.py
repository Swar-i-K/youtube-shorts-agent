"""Offline tests for the deterministic fast list Shorts package."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import list_mode


class FastListTests(unittest.TestCase):
    def setUp(self):
        self.products = [
            SimpleNamespace(name=f"B0TEST000{i}", facts={
                "short_name": f"Brand {i}", "brand": f"Brand {i}",
                "product_name": f"Brand {i} product", "affiliate_url": f"https://link.amazon/{i}"
            })
            for i in range(1, 6)
        ]
        self.tmp = tempfile.TemporaryDirectory()
        self.project_dir = Path(self.tmp.name) / "Top-5-Test-Products"
        self.project_dir.mkdir()
        self.project = SimpleNamespace(
            name="Top-5-Test-Products",
            dir=self.project_dir,
            products=self.products,
            labels=[f"Brand {i}" for i in range(1, 6)],
            facts={"category": "test products", "keywords": ["test products", "product list"]},
            conf={"shorts_source_kind": "list", "title": "Top 5 test products", "order": "countdown"},
        )
        self.cfg = {"shorts_timing": {"wpm": 155, "pause_sentence": 0.12, "pause_section": 0.04,
                                     "lead_in": 0.2, "tail": 2.0}}

    def tearDown(self):
        self.tmp.cleanup()

    def test_fast_script_reuses_problem_hook_from_existing_longform_script(self):
        (self.project_dir / "script.md").write_text(
            "## hook\\n"
            "[1] Tired of feeling a cold breeze sneaking through every window and door crack? | assets: P1-A04 | p: 1\\n"
            "[I1] If you are new here, subscribe to the channel. | p: 2\\n"
            "## criteria\\n",
            encoding="utf-8",
        )
        script = list_mode.build_script(self.project, self.cfg)
        self.assertEqual(
            script["segments"][0]["text"],
            "Tired of feeling a cold breeze sneaking through every window and door crack? Here are 5 picks.",
        )
        self.assertEqual(script["script_origin"], "existing_long_form_script")

    def test_fast_script_generates_problem_hook_when_no_longform_script_exists(self):
        self.project.facts["category"] = "heated coffee mugs and mug warmers"
        script = list_mode.build_script(self.project, self.cfg)
        self.assertEqual(
            script["segments"][0]["text"],
            "Tired of your coffee going cold? Here are 5 picks.",
        )
        self.assertEqual(script["script_origin"], "generated_from_project_facts")

    def test_fast_script_keeps_all_products_in_source_order_and_one_cta(self):
        script = list_mode.build_script(self.project, self.cfg)
        self.assertEqual(script["product_names"], [f"Brand {i}" for i in range(1, 6)])
        self.assertEqual([s["product"] for s in script["segments"][1:-1]], ["1", "2", "3", "4", "5"])
        self.assertEqual(sum(s["text"] == list_mode.CTA for s in script["segments"]), 1)
        self.assertLess(script["estimated_seconds"], 30)

    def test_writer_exports_parser_compatible_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = list_mode.write_project(Path(tmp), self.project, self.cfg, "2026-12-29")
            content = (Path(tmp) / self.project.name / "script.md").read_text(encoding="utf-8")
            self.assertIn("## hook", content)
            self.assertIn("product: 5", content)
            self.assertIn("The links are in the comments.", content)
            self.assertEqual(result["lines"], 7)

    def test_validation_requires_affiliate_urls_and_unique_spoken_names(self):
        self.products[1].facts["affiliate_url"] = ""
        errors, _ = list_mode.validate(self.project, self.cfg)
        self.assertTrue(any("affiliate_url" in error for error in errors))

    def test_validation_blocks_narration_over_30_seconds(self):
        products = [
            SimpleNamespace(name=f"B0TEST{i:04d}", facts={
                "short_name": ("Brand " + str(i) + " " + " ".join(["product"] * 12)),
                "brand": f"Brand {i}",
                "product_name": f"Brand {i} product",
                "affiliate_url": f"https://link.amazon/{i}",
            })
            for i in range(10)
        ]
        project = SimpleNamespace(
            name="Top-10-Test-Products",
            products=products,
            labels=[f"Brand {i}" for i in range(10)],
            facts={"category": "test products", "keywords": []},
            conf={"shorts_source_kind": "list", "title": "Top 10 test products", "order": "countdown"},
        )
        errors, _ = list_mode.validate(project, self.cfg)
        self.assertTrue(any("at or below 30 seconds" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
