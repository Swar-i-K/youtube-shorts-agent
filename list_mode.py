"""Deterministic, no-LLM script package for the dedicated fast product-list Shorts template."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path


CTA = "The links are in the comments."


def _clean(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("|", ",").strip())


def _topic(project) -> str:
    title = _clean(project.conf.get("title"))
    title = re.sub(r"^top\s+\d+\s+", "", title, flags=re.I).strip(" .!?")
    return title or _clean(project.facts.get("category")) or "these products"


def _existing_longform_hook(project) -> str | None:
    """Read the first useful spoken hook line from a source project's long-form script."""
    project_dir = getattr(project, "dir", None)
    if not project_dir:
        return None
    path = Path(project_dir) / "script.md"
    if not path.is_file():
        return None
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return None

    in_hook = False
    for line in lines:
        stripped = line.strip()
        if stripped.lower() == "## hook":
            in_hook = True
            continue
        if in_hook and stripped.startswith("## "):
            break
        if not in_hook or not stripped.startswith("["):
            continue
        narration = stripped.split("|", 1)[0]
        narration = re.sub(r"^\[[^]]+\]\s*", "", narration)
        narration = _clean(narration)
        if not narration or re.search(r"\b(subscribe|let'?s dive|smash that like)\b", narration, re.I):
            continue
        sentence = re.split(r"(?<=[.!?])\s+", narration)[0].strip()
        if len(sentence.split()) >= 4:
            return sentence

    # Older scripts sometimes have only the metadata intro and no explicit hook section.
    for line in lines:
        if line.strip().upper().startswith("# INTRO:"):
            intro = _clean(line.split(":", 1)[1])
            sentence = re.split(r"(?<=[.!?])\s+", intro)[0].strip()
            if len(sentence.split()) >= 4:
                return sentence
    return None


def _fallback_problem_hook(topic: str, category: str = "") -> str:
    """Generate a short problem-led hook when no source long-form script exists."""
    value = f"{category} {topic}".casefold()
    if any(term in value for term in ("heated coffee mug", "heated mugs", "mug warmer", "coffee mug")):
        return "Tired of your coffee going cold?"
    if any(term in value for term in ("draft", "window insulation", "weather strip", "door seal")):
        return "Feeling cold drafts around your doors and windows?"
    if "shower steamer" in value:
        return "Want a more relaxing shower?"
    if "candle warmer" in value:
        return "Want candle fragrance without an open flame?"
    if "air purifier" in value:
        return "Trying to improve the air in your home?"
    return f"Need a practical solution for {topic}?"

def _product_label(product, fallback: str) -> str:
    facts = product.facts
    return _clean(facts.get("short_name") or facts.get("brand") or facts.get("product_name") or fallback)


def validate(project, cfg: dict | None = None) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    if project.conf.get("shorts_source_kind") != "list":
        errors.append("The list template requires list.yaml.")
    if not 3 <= len(project.products) <= 10:
        errors.append(f"List Shorts require 3–10 products; found {len(project.products)}.")
    labels = [_product_label(p, "") for p in project.products]
    if any(not label for label in labels):
        errors.append("Every listed product needs a short_name, brand or product_name in facts.yaml; ASINs are not spoken as product names.")
    if len({x.casefold() for x in labels}) != len(labels):
        errors.append("Product spoken names must be unique; set distinct short_name values in facts.yaml.")
    for product in project.products:
        if not _clean(product.facts.get("affiliate_url")):
            errors.append(f"{product.name}: facts.yaml is missing affiliate_url (needed for the pinned comment).")
    estimated = build_script(project, cfg or {})["estimated_seconds"]
    if estimated > 30.0:
        errors.append(
            f"Estimated narration is {estimated:.1f} seconds; fast list Shorts must stay at or below 30 seconds. "
            "Shorten product short_name values or reduce the spoken hook."
        )
    if not _clean(project.conf.get("title")):
        warnings.append("list.yaml has no title; the category will be used for the upload title and hook.")
    return errors, warnings


def _hashtags(project) -> list[str]:
    raw = _clean(project.conf.get("category") or project.facts.get("category") or "shopping")
    words = re.findall(r"[A-Za-z0-9]+", raw)
    tags = []
    if words:
        tags.append("#" + "".join(w[:1].upper() + w[1:] for w in words))
    for kw in project.facts.get("keywords") or []:
        words = re.findall(r"[A-Za-z0-9]+", str(kw))
        if words:
            tag = "#" + "".join(w[:1].upper() + w[1:] for w in words)
            if tag.lower() not in {x.lower() for x in tags}:
                tags.append(tag)
        if len(tags) >= 5:
            break
    return tags[:5]


def build_script(project, cfg: dict) -> dict:
    count = len(project.products)
    title = _clean(project.conf.get("title")) or f"Top {count} {_clean(project.facts.get('category'))} picks"
    topic = _topic(project)
    source_hook = _existing_longform_hook(project)
    if source_hook:
        hook = source_hook
        if not re.search(r"\b(here are|check out|meet)\b", hook, re.I):
            hook = f"{hook} Here are {count} picks."
        script_origin = "existing_long_form_script"
    else:
        hook = f"{_fallback_problem_hook(topic, _clean(project.conf.get('category') or project.facts.get('category')))} Here are {count} picks."
        script_origin = "generated_from_project_facts"
    labels = [_product_label(p, p.name) for p in project.products]
    segments = [{"id": "h1", "section": "hook", "text": hook, "product": "all", "priority": 2}]
    for index, label in enumerate(labels, 1):
        segments.append({"id": f"p{index}", "section": "products", "text": label, "product": str(index), "priority": 2})
    segments.append({"id": "cta", "section": "outro", "text": CTA, "product": "all", "priority": 1})
    timing = cfg.get("shorts_timing") or {}
    wpm = float(timing.get("wpm", 155))
    pauses = float(timing.get("pause_sentence", 0.12)) * len(segments)
    section_pauses = float(timing.get("pause_section", 0.04)) * 2
    words = sum(len(s["text"].split()) for s in segments)
    seconds = words / max(1.0, wpm / 60.0) + pauses + section_pauses + float(timing.get("lead_in", 0.2)) + float(timing.get("tail", 2.0))
    return {
        "title": title,
        "description_intro": hook,
        "tags": [_clean(x) for x in (project.facts.get("keywords") or project.conf.get("keywords") or []) if _clean(x)][:15],
        "hashtags": _hashtags(project),
        "angle": "list",
        "script_origin": script_origin,
        "order": project.conf.get("order", "countdown"),
        "segments": segments,
        "estimated_seconds": round(seconds, 2),
        "estimated_minutes": round(seconds / 60.0, 3),
        "product_names": labels,
    }


def script_to_md(script: dict, project) -> str:
    products = "; ".join(f"{i}={label} ({p.name})" for i, (p, label) in enumerate(zip(project.products, script["product_names"]), 1))
    lines = [
        f"# TITLE: {script['title']}",
        f"# INTRO: {script['description_intro']}",
        f"# TAGS: {', '.join(script['tags'])}",
        "# ANGLE: list",
        f"# PRODUCTS: {products}",
        f"# ORDER: {script['order']}",
        "#",
        "# HOW TO EDIT: keep every product line and the single comments CTA; product order follows list.yaml.",
        "# Format: [id] narration | product: 1-10/all | p: 1-3",
        "",
        "## hook",
        f"[h1] {script['segments'][0]['text']} | p: 2",
        "",
        "## products",
    ]
    for segment in script["segments"][1:-1]:
        lines.append(f"[{segment['id']}] {segment['text']} | product: {segment['product']} | p: 2")
    lines += ["", "## outro", f"[cta] {CTA} | p: 1", ""]
    return "\n".join(lines)


def write_project(base: Path, project, cfg: dict, today: str) -> dict:
    script = build_script(project, cfg)
    out = Path(base) / project.name
    out.mkdir(parents=True, exist_ok=True)
    md = script_to_md(script, project)
    (out / "script.md").write_text(md, encoding="utf-8")
    (out / "script_keywords_marked.md").write_text(md, encoding="utf-8")
    tags = ", ".join(script["tags"])
    hashtags = " ".join(script["hashtags"])
    (out / "youtube_upload.md").write_text(
        "\n".join([
            f"# YouTube upload package: {project.name}", "",
            "## Title", "", script["title"], "",
            "## Description intro", "", script["description_intro"], "",
            "## Tags", "", tags, "",
            "## Hashtags", "", hashtags, "",
            "## Spoken CTA", "", CTA, "",
            "Affiliate disclosure and product URLs are added to the description/pinned comment by the render workflow.", ""
        ]), encoding="utf-8"
    )
    (out / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    rows = []
    rows.append({"line": "h1", "section": "hook", "narration": script["segments"][0]["text"],
                 "visual": "Fast opening; first source-selected product clip or fallback image may appear.", "product": "all"})
    for segment, product in zip(script["segments"][1:-1], project.products):
        rows.append({"line": segment["id"], "section": "products", "narration": segment["text"],
                     "visual": f"One image selected from {product.name}/assets/.", "product": product.name})
    rows.append({"line": "cta", "section": "outro", "narration": CTA,
                 "visual": "Hold the final product image; no promotional end card.", "product": "all"})
    with (out / "shot_list.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["line", "section", "narration", "visual", "product"])
        writer.writeheader()
        writer.writerows(rows)
    (out / "shot_list.md").write_text(
        "\n".join(["# Shot list", "", "| Line | Narration | Visual |", "|---|---|---|"] +
                  [f"| {r['line']} | {r['narration']} | {r['visual']} |" for r in rows]) + "\n",
        encoding="utf-8"
    )
    (out / "video_brief.md").write_text(
        "\n".join([
            f"# Fast list Shorts brief: {project.name}", "",
            f"- Products: {len(project.products)}; exact order from list.yaml.",
            "- Narration: source long-form hook when available (otherwise a generated problem hook), one short product name per item, one comments CTA.",
            f"- Script source: {script['script_origin']}.",
            "- Assets: one source-selected clip per product when available; otherwise one readable product image. selection.json is respected.",
            "- Asset analysis: bypassed; no vision model or local pre-scan. Existing source footage selections are reused.",
            f"- Estimated duration: {script['estimated_seconds']} seconds.", f"- Run date: {today}", ""
        ]), encoding="utf-8"
    )
    return {"dir": str(out), "minutes": script["estimated_minutes"], "lines": len(script["segments"])}


