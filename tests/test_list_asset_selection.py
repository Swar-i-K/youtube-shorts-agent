"""Tests for list mode's one-still-per-product asset selection."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from render_shorts import _list_fast_asset_index


class ListAssetSelectionTests(unittest.TestCase):
    def test_chooses_one_readable_image_per_product_and_ignores_clips(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            products = []
            for index in range(1, 4):
                folder = root / f"B0TEST000{index}" / "assets"
                folder.mkdir(parents=True)
                Image.new("RGB", (640, 640), (index * 40, 30, 60)).save(folder / "product_image_01.jpg")
                Image.new("RGB", (640, 640), (20, index * 40, 60)).save(folder / "product_image_11.jpg")
                (folder / "demo.mp4").write_bytes(b"video placeholder")
                products.append(SimpleNamespace(
                    asin=f"B0TEST000{index}",
                    assets_dir=folder,
                    facts={"assets_pin": []},
                ))

            project = SimpleNamespace(compare={
                "kind": "list",
                "products": products,
                "labels": ["Brand One", "Brand Two", "Brand Three"],
            })
            entries = _list_fast_asset_index(project)

            self.assertEqual(len(entries), 3)
            self.assertEqual([entry["product"] for entry in entries], ["1", "2", "3"])
            self.assertEqual([entry["file"] for entry in entries], ["product_image_01.jpg"] * 3)
            self.assertTrue(all(entry["kind"] == "image" and entry["usable"] for entry in entries))


if __name__ == "__main__":
    unittest.main()
