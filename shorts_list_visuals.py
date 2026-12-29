"""Botanical, motion-led end card for the dedicated Shorts list template.

This module is loaded only by youtube-shorts-agent in TEMPLATE=list mode.
It deliberately leaves the connected video-agent repository untouched.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps


PALETTE = [
    (122, 145, 105, 255),  # sage
    (125, 132, 72, 255),   # olive
    (54, 126, 99, 255),    # jade
    (91, 117, 76, 255),    # moss
    (153, 174, 83, 255),   # avocado
]
BG = (242, 245, 235, 255)
PAPER = (252, 253, 248, 255)
INK = (30, 54, 42, 255)
MUTED = (91, 111, 91, 255)


def _font(size: int, bold: bool = False):
    paths = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"]
        if bold else
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"]
    )
    for path in paths:
        try:
            return ImageFont.truetype(path, max(10, int(size)))
        except OSError:
            continue
    return ImageFont.load_default()


def _fit(draw, text, font, width, max_lines=2):
    words = str(text or "").split()
    lines, current = [], ""
    for word in words:
        trial = (current + " " + word).strip()
        if not current or draw.textlength(trial, font=font) <= width:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and draw.textlength(lines[-1] + "…", font=font) > width:
            lines[-1] = lines[-1][:-1]
        lines[-1] = lines[-1].rstrip() + "…"
    return lines


def _rounded(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _product_image(product):
    folder = Path(getattr(product, "assets_dir", ""))
    if not folder.is_dir():
        return None
    extensions = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
    candidates = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in extensions]
    pinned = product.facts.get("assets_pin") or []
    if isinstance(pinned, str):
        pinned = [pinned]
    pinned = {str(x).casefold() for x in pinned}

    def rank(path):
        stem = "".join(ch for ch in path.stem.casefold() if ch.isalnum())
        if path.name.casefold() in pinned:
            return (0, path.name.casefold())
        if stem in {"productimage01", "productimage1", "main", "primary", "hero", "image01", "image1"}:
            return (1, path.name.casefold())
        return (2, path.name.casefold())

    for path in sorted(candidates, key=rank):
        try:
            with Image.open(path) as source:
                source.verify()
            with Image.open(path) as source:
                return source.convert("RGB")
        except Exception:
            continue
    return None


class BotanicalListShowcase:
    """A clean final recap: fixed header, sequential card rise, aligned product grid."""

    def __init__(self, rows, total, products, labels, rank_labels, best_for, cfg):
        self.W = int(cfg["video"]["width"])
        self.H = int(cfg["video"]["height"])
        self.products = products
        self.labels = labels
        self.best_for = best_for or []
        self.total = float(total)
        self.recap_start = max(0.0, self.total - min(6.0, max(4.0, self.total * 0.38)))
        self._cache = None
        self._images = [_product_image(p) for p in products]

    def _layout(self):
        n = len(self.labels)
        cols = min(5, n)
        rows = int(math.ceil(n / cols))
        margin = int(self.W * 0.045)
        gap = int(self.W * 0.014)
        card_w = (self.W - 2 * margin - gap * (cols - 1)) // cols
        top = int(self.H * 0.34)
        bottom = int(self.H * 0.88)
        row_gap = int(self.H * 0.025)
        card_h = (bottom - top - row_gap * (rows - 1)) // rows
        return cols, rows, margin, gap, card_w, top, card_h, row_gap

    def _build(self):
        if self._cache is not None:
            return self._cache
        W, H = self.W, self.H
        im = Image.new("RGBA", (W, H), BG)
        d = ImageDraw.Draw(im)

        # Soft botanical background accents, kept low-contrast behind the cards.
        d.ellipse((-int(W*.22), int(H*.04), int(W*.30), int(H*.52)), fill=(221, 231, 211, 255))
        d.ellipse((int(W*.74), int(H*.02), int(W*1.18), int(H*.46)), fill=(230, 237, 216, 255))
        d.rectangle((0, int(H*.29), W, int(H*.31)), fill=(242, 245, 235, 255))

        # Stable, centered title block.
        title = f"TOP {len(self.labels)} PICKS"
        title_font = _font(int(H*.050), True)
        subtitle_font = _font(int(H*.021), False)
        d.text((W//2, int(H*.105)), title, font=title_font, fill=INK, anchor="mm")
        d.rounded_rectangle((int(W*.40), int(H*.153), int(W*.60), int(H*.159)),
                            radius=int(H*.003), fill=PALETTE[0])
        d.text((W//2, int(H*.205)), "A QUICK LOOK AT THE PRODUCTS", font=subtitle_font,
               fill=MUTED, anchor="mm")

        cols, rows, margin, gap, card_w, top, card_h, row_gap = self._layout()
        for i, label in enumerate(self.labels):
            row, col = divmod(i, cols)
            x = margin + col * (card_w + gap)
            y = top + row * (card_h + row_gap)
            accent = PALETTE[i % len(PALETTE)]
            # Light card with a subtle outline and restrained green rank tab.
            _rounded(d, (x, y, x + card_w, y + card_h), int(H*.018), PAPER, (211, 222, 204, 255), 2)
            _rounded(d, (x + int(card_w*.06), y + int(card_h*.045),
                         x + int(card_w*.30), y + int(card_h*.13)),
                     int(H*.012), accent)
            d.text((x + int(card_w*.18), y + int(card_h*.087)), f"#{i+1}",
                   font=_font(int(H*.022), True), fill=(255,255,255,255), anchor="mm")

            img = self._images[i] if i < len(self._images) else None
            image_top = y + int(card_h*.16)
            image_h = int(card_h*.48)
            if img is not None:
                fitted = ImageOps.contain(img, (int(card_w*.82), image_h), Image.Resampling.LANCZOS)
                ix = x + (card_w - fitted.width)//2
                iy = image_top + (image_h - fitted.height)//2
                im.alpha_composite(fitted.convert("RGBA"), (ix, iy))
            else:
                # Neutral placeholder if the source project has no usable still.
                _rounded(d, (x+int(card_w*.10), image_top, x+int(card_w*.90), image_top+image_h),
                         int(H*.01), (236, 241, 231, 255))

            title_font_card = _font(int(H*(.018 if rows == 1 else .015)), True)
            title_lines = _fit(d, label, title_font_card, int(card_w*.84), 2)
            ty = image_top + image_h + int(card_h*.035)
            for line in title_lines:
                d.text((W//2 if False else x+int(card_w*.08), ty), line,
                       font=title_font_card, fill=INK)
                ty += int(H*.024 if rows == 1 else H*.019)

            detail = (self.best_for[i] if i < len(self.best_for) else "")
            if not detail and i < len(self.products):
                pros = self.products[i].facts.get("pros") or []
                detail = str(pros[0]).strip() if pros else ""
            if detail:
                detail_font = _font(int(H*(.013 if rows == 1 else .011)), False)
                detail_lines = _fit(d, detail, detail_font, int(card_w*.84), 2)
                ty += int(H*.008)
                for line in detail_lines:
                    d.text((x+int(card_w*.08), ty), line, font=detail_font, fill=MUTED)
                    ty += int(H*.017 if rows == 1 else H*.014)

            # Small accent rule anchors each card to the same baseline.
            d.rounded_rectangle((x+int(card_w*.08), y+card_h-int(H*.018),
                                 x+int(card_w*.92), y+card_h-int(H*.012)),
                                radius=4, fill=accent)

        # Simple footer, aligned to the center and consistent with the spoken CTA.
        footer_font = _font(int(H*.017), True)
        _rounded(d, (int(W*.25), int(H*.925), int(W*.75), int(H*.975)),
                 int(H*.025), (255,255,250,245), (216,226,208,255), 2)
        d.text((W//2, int(H*.950)), "PRODUCT LINKS IN THE COMMENTS",
               font=footer_font, fill=INK, anchor="mm")

        self._cache = np.asarray(im)
        return self._cache

    def apply(self, frame: np.ndarray, t: float) -> None:
        if t < self.recap_start:
            return
        elapsed = t - self.recap_start
        target = self._build()
        cols, rows, margin, gap, card_w, top, card_h, row_gap = self._layout()
        # Background and title settle first; cards rise sequentially from the lower-left.
        bg_alpha = min(1.0, max(0.0, elapsed / 0.24))
        # Keep cards hidden in the base layer so each one appears only on its own entrance.
        base_layer = Image.new("RGBA", (self.W, self.H), BG)
        header_h = max(0, top - int(self.H*.01))
        base_layer.alpha_composite(Image.fromarray(target).crop((0, 0, self.W, header_h)), (0, 0))
        footer_y = int(self.H*.915)
        base_layer.alpha_composite(Image.fromarray(target).crop((0, footer_y, self.W, self.H)), (0, footer_y))
        base_rgb = np.asarray(base_layer)[:, :, :3][:, :, ::-1].astype(np.float32)
        base = frame.astype(np.float32) * (1.0 - bg_alpha) + base_rgb * bg_alpha
        overlay = Image.new("RGBA", (self.W, self.H), (0,0,0,0))
        draw = ImageDraw.Draw(overlay)
        n = len(self.labels)
        for i in range(n):
            row, col = divmod(i, cols)
            x = margin + col * (card_w + gap)
            y = top + row * (card_h + row_gap)
            delay = 0.20 + i * 0.16
            progress = min(1.0, max(0.0, (elapsed - delay) / 0.48))
            if progress <= 0:
                # Hide not-yet-entered cards by painting over their final location with the base paper tone.
                continue
            eased = 1.0 - (1.0 - progress) ** 3
            start_x = -card_w - int(self.W*.06)
            current_x = int(start_x + (x - start_x) * eased)
            current_y = int(y + (1.0 - eased) * self.H*.24)
            crop = Image.fromarray(target).crop((x, y, x+card_w, y+card_h))
            overlay.alpha_composite(crop, (current_x, current_y))
        rgba = np.asarray(overlay)
        alpha = rgba[:, :, 3:4].astype(np.float32) / 255.0
        composed = base * (1.0 - alpha) + rgba[:, :, :3][:, :, ::-1].astype(np.float32) * alpha
        frame[:] = np.clip(composed, 0, 255).astype(np.uint8)
