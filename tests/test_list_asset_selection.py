"""Tests for fast list mode's saved source-footage selection."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

VIDEO_AGENT_SRC = Path(__file__).resolve().parents[1] / "src" / "amazon-ad-agent"
if VIDEO_AGENT_SRC.is_dir():
    sys.path.insert(0, str(VIDEO_AGENT_SRC))

from render_shorts import _list_fast_asset_index


class ListAssetSelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.products = []
        for index in range(1, 4):
            folder = self.root / f"B0TEST000{index}"
            assets = folder / "assets"
            assets.mkdir(parents=True)
            Image.new("RGB", (640, 640), (index * 40, 30, 60)).save(assets / "product_image_01.jpg")
            Image.new("RGB", (640, 640), (20, index * 40, 60)).save(assets / "product_image_11.jpg")
            (assets / "selected_demo.mp4").write_bytes(b"video placeholder")
            (assets / "unselected_demo.mp4").write_bytes(b"video placeholder")
            self.products.append(SimpleNamespace(
                asin=f"B0TEST000{index}",
                dir=folder,
                assets_dir=assets,
                facts={"assets_pin": []},
            ))
        self.list_dir = self.root / "Top-3-Test-Products"
        self.list_dir.mkdir(exist_ok=True)
        self.project = SimpleNamespace(dir=self.list_dir, compare={
            "kind": "list",
            "products": self.products,
            "labels": ["Brand One", "Brand Two", "Brand Three"],
        })

    def tearDown(self):
        self.tmp.cleanup()

    def fake_video_info(self, path):
        return {"width": 1280, "height": 720, "duration": 8.0, "fps": 30.0}

    def test_uses_saved_selected_clip_per_product(self):
        for product in self.products:
        (self.root / "Top-3-Test-Products" / "selection.json").parent.mkdir(parents=True, exist_ok=True)
        (self.root / "Top-3-Test-Products" / "selection.json").write_text(json.dumps({
            "products": {product.asin: ["product_image_01.jpg", "selected_demo.mp4"] for product in self.products}
        }), encoding="utf-8")

        with patch("adagent.common.video_info", side_effect=self.fake_video_info):
            entries = _list_fast_asset_index(self.project)

        self.assertEqual([entry["kind"] for entry in entries], ["clip"] * 3)
        self.assertEqual([entry["file"] for entry in entries], ["selected_demo.mp4"] * 3)
        self.assertEqual([entry["product"] for entry in entries], ["1", "2", "3"])
        self.assertTrue(all(entry["usable"] and entry["duration"] == 8.0 for entry in entries))

    def test_saved_selection_is_authoritative_and_does_not_use_unselected_clip(self):
        for product in self.products:
        (self.root / "Top-3-Test-Products").mkdir(exist_ok=True)
        (self.root / "Top-3-Test-Products" / "selection.json").write_text(json.dumps({
            "products": {product.asin: ["product_image_01.jpg"] for product in self.products}
        }), encoding="utf-8")

        with patch("adagent.common.video_info", side_effect=self.fake_video_info):
            entries = _list_fast_asset_index(self.project)

        self.assertEqual([entry["kind"] for entry in entries], ["image"] * 3)
        self.assertEqual([entry["file"] for entry in entries], ["product_image_01.jpg"] * 3)

    def test_falls_back_to_clip_then_image_when_no_manifest_exists(self):
        with patch("adagent.common.video_info", side_effect=self.fake_video_info):
            entries = _list_fast_asset_index(self.project)

        self.assertEqual([entry["kind"] for entry in entries], ["clip"] * 3)
        self.assertEqual([entry["file"] for entry in entries], ["selected_demo.mp4"] * 3)

    def test_falls_back_to_readable_image_when_no_clip_is_available(self):
        for product in self.products:
            for path in product.assets_dir.glob("*.mp4"):
                path.unlink()

        entries = _list_fast_asset_index(self.project)
        self.assertEqual([entry["kind"] for entry in entries], ["image"] * 3)
        self.assertEqual([entry["file"] for entry in entries], ["product_image_01.jpg"] * 3)


if __name__ == "__main__":
    unittest.main()
