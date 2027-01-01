"""Render a Shorts script with the connected video agent without changing its repository.

The adapter uses the video agent's public Python package from the workflow checkout.
It places the one approved comments CTA in the renderer's own outro slot, suppresses
the renderer's automatic end card in memory, and keeps affiliate disclosure in
description.txt / pinned_comment.txt only.
"""
from __future__ import annotations

import os
import sys
from argparse import Namespace
from pathlib import Path
import re


def _apply_shorts_timing(cfg: dict, shorts_timing: dict | None = None) -> dict:
    """Map the Shorts timing config into the fields actually consumed by the video renderer."""
    timing = shorts_timing or {}
    length = cfg.setdefault("length", {})
    voice = cfg.setdefault("voice", {})
    length.update(
        {
            "wpm": timing.get("wpm", length.get("wpm", 155)),
            "lead_in": timing.get("lead_in", 0.20),
            "tail": timing.get("tail", 2.00),
        }
    )
    voice.update(
        {
            "pause_sentence": timing.get("pause_sentence", 0.12),
            "pause_section": timing.get("pause_section", 0.04),
        }
    )
    return cfg

def _apply_shorts_voice_rate(cfg: dict, voice_key: str) -> dict:
    """Apply the Shorts speech-rate adjustment to whichever Edge voice is selected.

    The renderer's spoken-audio duration is authoritative. The script estimator uses
    a nominal WPM and can under-estimate a particular neural voice; all Edge voices
    therefore receive the same Shorts-only rate adjustment, not just edge_male.
    """
    voice_options = cfg.get("voice", {}).get("options", {})
    selected = voice_options.get(voice_key)
    if isinstance(selected, dict) and selected.get("provider") == "edge":
        selected["rate"] = "+20%"
    return cfg


def _build_render_args(project_name: str, template: str, voice: str) -> Namespace:
    """Ordinary templates use local prescan without remote vision; list mode replaces indexing entirely."""
    return Namespace(
        asin=project_name,
        length="shorts",
        template=template,
        voice=voice,
        width=1080,
        height=1920,
        fps=None,
        crf=None,
        # Ordinary Shorts skip remote vision screening. The dedicated list template
        # replaces build_index_for entirely, so it also skips local prescan and selection.json.
        no_vision=True,
        reselect=False,
        all_assets=False,
        max_seconds=None,
        no_length_check=False,
        cmd="render",
    )



def _list_fast_asset_index(project):
    """Reuse each product's saved source selection: selected clip first, then selected still.

    If no usable saved selection exists, fall back to the product folder's own media.
    This keeps list Shorts deterministic and avoids vision/LLM asset analysis.
    """
    import json
    from adagent.common import video_info
    from PIL import Image

    if not project.compare or project.compare.get("kind") != "list":
        raise SystemExit("The list template requires a list.yaml render project.")

    image_ext = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
    video_ext = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
    entries = []

    def selected_names(project, product):
        # Comparison/list selections are stored once at the list-project root,
        # keyed by each linked product ASIN. Also accept a per-product manifest
        # for projects created by older/custom workflows.
        manifests = [project.dir / "selection.json", product.dir / "selection.json"]
        for manifest in manifests:
            if not manifest.is_file():
                continue
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
                by_product = data.get("products") or {}
                names = by_product.get(product.asin)
                if names is None:
                    names = by_product.get(product.asin.upper())
                if names is not None:
                    return [str(name) for name in names]
            except (OSError, ValueError, TypeError):
                print(f"  WARNING: ignoring unreadable selection manifest: {manifest}")
        return None

    def inspect(path, product, index, label):
        suffix = path.suffix.lower()
        if suffix in image_ext:
            try:
                with Image.open(path) as im:
                    im.verify()
                with Image.open(path) as im:
                    width, height = im.size
                if width <= 0 or height <= 0:
                    return None
                kind, duration = "image", 0.0
            except Exception:
                return None
        elif suffix in video_ext:
            try:
                info = video_info(path)
                width, height = int(info["width"]), int(info["height"])
                duration = float(info["duration"])
                if width <= 0 or height <= 0 or duration < 1.5:
                    return None
                kind = "clip"
            except Exception:
                return None
        else:
            return None

        return {
            "id": f"P{index}-A01",
            "file": path.name,
            "kind": kind,
            "usable": True,
            "reason": "",
            "description": f"{label} {'video clip' if kind == 'clip' else 'product image'}",
            "shows_product": True,
            "price_ui": False,
            "logo_watermark": False,
            "width": width,
            "height": height,
            "duration": duration,
            "path": str(path),
            "product": str(index),
            "label": label,
        }

    for index, (product, label) in enumerate(zip(project.compare["products"], project.compare["labels"]), 1):
        folder = product.assets_dir
        if not folder.is_dir():
            raise SystemExit(f"{product.asin}: assets/ folder is missing.")

        available = {p.name: p for p in folder.iterdir()
                     if p.is_file() and p.suffix.lower() in image_ext | video_ext}
        saved = selected_names(project, product)
        pinned_values = product.facts.get("assets_pin") or []
        if isinstance(pinned_values, str):
            pinned_values = [pinned_values]
        pinned = {str(x).casefold() for x in pinned_values}

        # A valid saved selection is authoritative. Do not silently pull in an
        # unselected clip or image from the source folder.
        candidates = ([available[name] for name in saved if name in available]
                      if saved is not None else list(available.values()))

        def rank(path):
            is_pinned = path.name.casefold() in pinned
            is_clip = path.suffix.lower() in video_ext
            return (0 if is_pinned else 1, 0 if is_clip else 1, path.name.casefold())

        chosen = None
        entry = None
        for path in sorted(candidates, key=rank):
            entry = inspect(path, product, index, label)
            if entry is not None:
                chosen = path
                break

        # If every saved file disappeared or became unreadable, recover from
        # the remaining media rather than failing the whole Shorts workflow.
        if chosen is None and saved is not None:
            print(f"  WARNING: {product.asin}: saved selection has no readable media; using folder fallback.")
            for path in sorted(available.values(), key=rank):
                entry = inspect(path, product, index, label)
                if entry is not None:
                    chosen = path
                    break

        if chosen is None:
            raise SystemExit(
                f"{product.asin}: no readable selected video clip or product image found in {folder}."
            )

        entries.append(entry)
        print(f"  list media {index}/{len(project.compare['products'])}: "
              f"{product.asin}/{chosen.name} ({entry['kind']})")

    return entries
def main() -> None:
    root = Path(__file__).resolve().parent
    video_root = root / "video-agent"
    if not video_root.is_dir():
        raise SystemExit("The connected video-agent checkout is missing.")
    sys.path.insert(0, str(video_root))
    os.chdir(video_root)  # the video agent resolves config.yaml and projects/ from its working directory

    from adagent import cli  # imported only after the connected checkout is on sys.path

    template = os.environ.get("TEMPLATE", "best").strip().lower()
    if template == "list":
        original_load_config = cli.load_config
        def load_config_with_list_template():
            config = original_load_config()
            import copy
            templates = config.setdefault("templates", {})
            if "list" not in templates:
                base = copy.deepcopy(templates.get("best") or next(iter(templates.values())))
                base["label"] = "Fast Product List"
                templates["list"] = base
            return config
        cli.load_config = load_config_with_list_template
        def fast_index(project, cfg, **kwargs):
            return _list_fast_asset_index(project)
        cli.A.build_index_for = fast_index
        from adagent import selection as selection_module
        selection_module.record_usage = lambda *args, **kwargs: None
        # No image/video provider, local prescan, selection manifest, usage-history update or thumbnail analysis runs in list mode.
        cli.TH.generate_thumbnail = lambda *args, **kwargs: "Skipped for list fast mode"

    project_name = os.environ.get("VIDEO_PROJECT", "").strip()
    if not project_name:
        raise SystemExit("VIDEO_PROJECT is not set.")
    script_path = root / "output" / os.environ.get("PROJECT", project_name) / "script.md"
    if not script_path.is_file():
        raise SystemExit(f"Generated Shorts script is missing: {script_path}")

    args = _build_render_args(
        project_name,
        os.environ.get("TEMPLATE", "best"),
        os.environ.get("VOICE", "inworld_female"),
    )

    # _prep loads the renderer's own project/facts/assets and applies its normal checks.
    cfg, project, entries, warnings = cli._prep(args)
    # The video agent's SHORTS_FORMAT switch forces an in-video disclosure. Override
    # that setting on this in-memory config only; the checked-out repository is untouched.
    cfg["video"]["width"], cfg["video"]["height"] = 1080, 1920
    cfg["cta"]["intro"] = False
    cfg["cta"]["outro"] = False
    cfg["disclosure"]["mode"] = "description_only"
    # Preserve the established Shorts timing window for every existing template.
    cfg["length"].update({"min_minutes": 0.10, "max_minutes": 0.50, "target_minutes": 0.42})
    if template == "list":
        cfg["length"].update({"min_minutes": 0.05, "max_minutes": 0.49, "target_minutes": 0.42})
        cfg["video"]["cinematic"] = False
    import yaml

    shorts_config = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8")) or {}
    _apply_shorts_timing(cfg, shorts_config.get("shorts_timing") or {})
    _apply_shorts_voice_rate(cfg, args.voice)

    script = cli.S.md_to_script(script_path.read_text(encoding="utf-8"))
    cta = "The link is in the comments." if project.compare is None else "The links are in the comments."
    cta_rows = [s for s in script["segments"] if s["text"].strip() == cta]
    if len(cta_rows) != 1 or not script["segments"] or script["segments"][-1] is not cta_rows[0]:
        raise SystemExit("Shorts handoff requires exactly one final comments CTA; refusing to render.")
    # The renderer otherwise appends its stock subscribe/like/share/thanks outro.
    # Using its own-outro path prevents that; the CTA remains the only spoken close.
    cta_rows[0]["section"] = "outro"

    original_assemble = cli.S.assemble

    def assemble_without_endcard(current_script, current_project, current_cfg):
        segments = original_assemble(current_script, current_project, current_cfg)
        for segment in segments:
            segment.pop("endcard", None)
        spoken_outros = [s for s in segments if s["section"] == "outro"]
        if len(spoken_outros) != 1 or spoken_outros[0]["text"].strip() != cta:
            raise RuntimeError("Renderer assembly added or changed spoken outro content.")
        return segments

    # In-memory adapter only. No source file in amazon-video-agent is edited.
    cli.S.assemble = assemble_without_endcard

    # The list showcase already carries the product name and rank. Remove the
    # duplicate rank chip from the generic overlay layer for a cleaner callout.
    original_build_overlays = cli.build_overlays

    def build_overlays_without_duplicate_rank(*overlay_args, **overlay_kwargs):
        if overlay_kwargs.get("kind") == "list":
            overlay_kwargs["product_labels"] = None
            overlay_kwargs["rank_notes"] = None
        return original_build_overlays(*overlay_args, **overlay_kwargs)

    cli.build_overlays = build_overlays_without_duplicate_rank

    # Replace the source renderer's default ranked-list callout only for this
    # Shorts run. The custom recap uses the reference's centered title and
    # sequential card-rise animation with a sage/olive/jade botanical palette.
    # Other templates and the connected video-agent repository remain untouched.
    if template == "list":
        from shorts_list_visuals import BotanicalListShowcase
        cli.ListShowcase = BotanicalListShowcase
        cli.BroadcastHUD = BotanicalListShowcase

    cli.run_render(args, cfg, project, entries, warnings, script)


if __name__ == "__main__":
    main()
