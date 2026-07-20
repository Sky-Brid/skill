"""
JSON data pipeline for pptx_generator.

Handles tolerant parsing, field-alias normalization, and schema validation.
Rendering lives in pptx_generator.py.
"""

from __future__ import annotations

import ast
import json
import re
import sys

from themes import select_template
from pptx_images import (
    looks_like_image_slide,
    normalize_image_spec,
    pick_image_raw,
    validate_image_spec,
)

VALID_CHART_TYPES = {"bar", "line", "pie"}
VALID_SLIDE_TYPES = {"content", "chart", "image"}

# --------------------------------------------------------------------------- #
# Field alias normalization (tolerates weak-model JSON mismatches)
# --------------------------------------------------------------------------- #
ROOT_ALIASES = {
    "title": (
        "title", "Title", "main_title", "mainTitle", "deck_title", "name",
        "标题", "主标题",
    ),
    "subtitle": (
        "subtitle", "sub_title", "subTitle", "author", "Author", "speaker",
        "副标题", "作者",
    ),
    "notes": ("notes", "note", "speaker_notes", "speakerNotes", "备注", "演讲备注"),
    "template": (
        "template", "theme", "Theme", "style", "template_name", "模板", "主题",
    ),
    # Do NOT alias root "content" → slides (ambiguous with bullet lists)
    "slides": (
        "slides", "Slides", "pages", "Pages", "slide_list", "slideList",
        "幻灯片", "页面",
    ),
}

SLIDE_ALIASES = {
    "title": ("title", "Title", "heading", "name", "slide_title", "标题", "页标题"),
    "type": ("type", "Type", "slide_type", "slideType", "kind", "类型"),
    "content": (
        "content", "contents", "items", "points", "bullets", "bullet_points",
        "texts", "body", "text", "要点", "内容", "列表",
    ),
    "chart_data": (
        "chart_data", "chartData", "chart", "Chart", "data", "图表", "图表数据",
    ),
    "image": (
        "image", "Image", "images", "Images", "picture", "Picture",
        "img", "photo", "图片", "图像", "插图",
    ),
    "callout": (
        "callout", "highlight", "banner", "tip", "alert", "重点", "标注", "提示",
    ),
    "notes": ("notes", "note", "speaker_notes", "speakerNotes", "备注", "演讲备注"),
}

CHART_ALIASES = {
    "type": ("type", "Type", "chart_type", "chartType", "kind", "类型"),
    "categories": (
        "categories", "category", "labels", "names", "x", "axes", "分类", "标签",
    ),
    "series": (
        "series", "Series", "datasets", "dataset", "data", "series_list", "系列", "数据系列",
    ),
}

SERIES_ALIASES = {
    "name": ("name", "Name", "label", "title", "系列名", "名称"),
    "values": ("values", "Values", "data", "y", "nums", "numbers", "数值", "数据"),
}

CHART_TYPE_ALIASES = {
    "bar": {"bar", "column", "柱状图", "柱形图", "条形图"},
    "line": {"line", "trend", "折线图", "趋势图"},
    "pie": {"pie", "doughnut", "饼图", "圆环图"},
}


def _pick_alias(source, aliases, prefer_existing=None):
    """Return first non-empty value found under any alias key."""
    if prefer_existing and prefer_existing in source and source[prefer_existing] not in (None, "", [], {}):
        return source[prefer_existing]
    for key in aliases:
        if key in source and source[key] not in (None, "", [], {}):
            return source[key]
    if prefer_existing and prefer_existing in source:
        return source[prefer_existing]
    for key in aliases:
        if key in source:
            return source[key]
    return None


def _normalize_chart_type(raw) -> str:
    if raw is None:
        return "bar"
    text = str(raw).strip().lower()
    for canonical, aliases in CHART_TYPE_ALIASES.items():
        if text in aliases or text == canonical:
            return canonical
    return text


def _normalize_series_item(item) -> dict:
    if not isinstance(item, dict):
        return {"name": "系列1", "values": item if isinstance(item, list) else []}
    name = _pick_alias(item, SERIES_ALIASES["name"], prefer_existing="name")
    values = _pick_alias(item, SERIES_ALIASES["values"], prefer_existing="values")
    if values is None:
        values = []
    if not isinstance(values, list):
        values = [values]
    return {
        "name": str(name).strip() if name not in (None, "") else "系列1",
        "values": values,
    }


def _normalize_chart_data(chart_raw, slide_hint_type=None) -> dict:
    if not isinstance(chart_raw, dict):
        chart_raw = {}

    chart_type = _pick_alias(chart_raw, CHART_ALIASES["type"], prefer_existing="type")
    if chart_type is None and slide_hint_type in VALID_CHART_TYPES:
        chart_type = slide_hint_type
    chart_type = _normalize_chart_type(chart_type)

    categories = _pick_alias(chart_raw, CHART_ALIASES["categories"], prefer_existing="categories")
    if categories is None:
        categories = []
    if isinstance(categories, str):
        categories = [categories]

    series_raw = _pick_alias(chart_raw, CHART_ALIASES["series"], prefer_existing="series")
    if series_raw is None and "values" in chart_raw:
        series_raw = [{"name": "数值", "values": chart_raw["values"]}]
    if series_raw is None:
        series_raw = []
    if isinstance(series_raw, dict):
        series_raw = [series_raw]
    elif (
        isinstance(series_raw, list)
        and series_raw
        and not isinstance(series_raw[0], dict)
    ):
        series_raw = [{"name": "数值", "values": series_raw}]

    series = [_normalize_series_item(s) for s in series_raw]
    return {
        "type": chart_type,
        "categories": list(categories),
        "series": series,
    }


def _looks_like_chart(slide: dict) -> bool:
    if any(k in slide for k in ("chart_data", "chartData", "chart", "图表", "图表数据")):
        return True
    slide_type = str(slide.get("type", "")).strip().lower()
    if slide_type in VALID_CHART_TYPES or slide_type in {"chart", "图表"}:
        return True
    nested = slide.get("data") or slide.get("chart") or {}
    if isinstance(nested, dict) and (
        "categories" in nested or "labels" in nested or "series" in nested
    ):
        return True
    return False


def _normalize_slide(slide) -> dict:
    if isinstance(slide, str):
        return {"title": slide.strip() or "未命名", "type": "content", "content": []}
    if not isinstance(slide, dict):
        return {"title": "未命名", "type": "content", "content": []}

    title = _pick_alias(slide, SLIDE_ALIASES["title"], prefer_existing="title")
    content = _pick_alias(slide, SLIDE_ALIASES["content"], prefer_existing="content")
    callout = _pick_alias(slide, SLIDE_ALIASES["callout"], prefer_existing="callout")
    notes = _pick_alias(slide, SLIDE_ALIASES["notes"], prefer_existing="notes")
    raw_type = _pick_alias(slide, SLIDE_ALIASES["type"], prefer_existing="type")

    if content is None:
        content = []
    if isinstance(content, str):
        content = [content]
    elif not isinstance(content, list):
        content = [str(content)]

    hint_chart_type = None
    type_text = str(raw_type).strip().lower() if raw_type is not None else ""
    image_raw = _pick_alias(slide, SLIDE_ALIASES["image"], prefer_existing="image")
    if image_raw is None:
        image_raw = pick_image_raw(slide)

    if type_text in {"image", "picture", "photo", "img", "图片", "图像"} or (
        image_raw is not None and not _looks_like_chart(slide)
        and type_text not in VALID_CHART_TYPES
        and type_text not in {"chart", "图表"}
    ):
        slide_type = "image"
    elif type_text in VALID_CHART_TYPES:
        hint_chart_type = type_text
        slide_type = "chart"
    elif type_text in {"chart", "图表"} or _looks_like_chart(slide):
        slide_type = "chart"
    elif looks_like_image_slide(slide) and image_raw is not None:
        slide_type = "image"
    else:
        slide_type = "content"

    # If both content + image and type not explicit chart: prefer image with side text
    if slide_type == "content" and image_raw is not None:
        slide_type = "image"

    out = {
        "title": str(title).strip() if title not in (None, "") else "未命名",
        "type": slide_type,
        "content": [str(item) for item in content],
    }
    if callout not in (None, ""):
        out["callout"] = str(callout)
    if notes not in (None, ""):
        out["notes"] = str(notes)

    if slide_type == "chart":
        chart_raw = _pick_alias(slide, SLIDE_ALIASES["chart_data"], prefer_existing="chart_data")
        if not isinstance(chart_raw, dict):
            chart_raw = {
                k: v
                for k, v in slide.items()
                if k in (
                    "type", "categories", "labels", "series", "values", "data",
                    "分类", "系列", "数值", "图表类型",
                )
            }
            if hint_chart_type:
                chart_raw.setdefault("type", hint_chart_type)
        out["chart_data"] = _normalize_chart_data(chart_raw, slide_hint_type=hint_chart_type)

    if slide_type == "image":
        layout_hint = None
        if out["content"] and image_raw is not None:
            # default side-by-side when both text and image exist
            layout_hint = "right"
        caption_hint = ""
        if isinstance(image_raw, dict):
            out["image"] = normalize_image_spec(image_raw, layout_hint=layout_hint)
        else:
            out["image"] = normalize_image_spec(
                image_raw, layout_hint=layout_hint, caption_hint=caption_hint
            )
        # If single image + bullets and layout still full, upgrade to right
        if out["content"] and out["image"].get("layout") == "full" and len(out["image"].get("paths", [])) == 1:
            out["image"]["layout"] = "right"

    return out


def normalize_data(data: dict) -> dict:
    """
    Remap common alias/wrong field names from weaker models into the canonical schema
    expected by validate_data / renderers. Always returns a new dict.
    """
    if not isinstance(data, dict):
        raise ValueError("Root JSON must be an object")

    title = _pick_alias(data, ROOT_ALIASES["title"], prefer_existing="title")
    subtitle = _pick_alias(data, ROOT_ALIASES["subtitle"], prefer_existing="subtitle")
    notes = _pick_alias(data, ROOT_ALIASES["notes"], prefer_existing="notes")
    template = _pick_alias(data, ROOT_ALIASES["template"], prefer_existing="template")
    slides_raw = _pick_alias(data, ROOT_ALIASES["slides"], prefer_existing="slides")

    if isinstance(slides_raw, dict):
        slides_raw = [slides_raw]
    if slides_raw is None:
        slides_raw = []
    if not isinstance(slides_raw, list):
        raise ValueError("Field 'slides' must be an array")

    normalized = {
        "title": str(title).strip() if title not in (None, "") else "",
        "slides": [_normalize_slide(s) for s in slides_raw],
    }
    if subtitle not in (None, ""):
        normalized["subtitle"] = str(subtitle)
    if notes not in (None, ""):
        normalized["notes"] = str(notes)
    if template not in (None, ""):
        tpl = str(template).strip().lower()
        template_map = {
            "商务": "business", "business": "business",
            "创意": "creative", "creative": "creative",
            "教学": "academic", "学术": "academic", "academic": "academic", "培训": "academic",
            "数据": "data", "data": "data",
            "简约": "minimal", "minimal": "minimal",
        }
        normalized["template"] = template_map.get(tpl, tpl)

    return normalized


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def validate_data(data: dict) -> None:
    """Validate JSON schema per SKILL.md quality checklist (canonical fields only)."""
    if not isinstance(data, dict):
        raise ValueError("Root JSON must be an object")

    title = data.get("title")
    if not title or not str(title).strip():
        raise ValueError("Missing or empty required field: title")

    slides = data.get("slides")
    if not isinstance(slides, list) or len(slides) == 0:
        raise ValueError("Missing or empty required field: slides (at least 1 slide required)")

    explicit_template = data.get("template") or data.get("theme")
    if explicit_template:
        select_template(data)

    for index, slide_data in enumerate(slides, start=1):
        if not isinstance(slide_data, dict):
            raise ValueError(f"Slide #{index} must be an object")

        slide_title = slide_data.get("title")
        if not slide_title or not str(slide_title).strip():
            raise ValueError(f"Slide #{index} has missing or empty title")

        slide_type = slide_data.get("type", "content")
        if slide_type not in VALID_SLIDE_TYPES:
            raise ValueError(
                f"Slide #{index} ({slide_title}): invalid type '{slide_type}'. "
                f"Must be one of: {', '.join(sorted(VALID_SLIDE_TYPES))}"
            )

        if slide_type == "image":
            image = slide_data.get("image")
            validate_image_spec(image if isinstance(image, dict) else {}, index, slide_title)

        if slide_type == "chart":
            chart_data = slide_data.get("chart_data")
            if not isinstance(chart_data, dict):
                raise ValueError(f"Slide #{index} ({slide_title}): chart slide requires chart_data")

            chart_type = str(chart_data.get("type", "bar")).lower()
            if chart_type not in VALID_CHART_TYPES:
                raise ValueError(
                    f"Slide #{index} ({slide_title}): invalid chart type '{chart_type}'. "
                    f"Must be one of: {', '.join(sorted(VALID_CHART_TYPES))}"
                )

            categories = chart_data.get("categories", [])
            series_list = chart_data.get("series", [])
            if not categories:
                raise ValueError(f"Slide #{index} ({slide_title}): chart_data.categories must not be empty")
            if not series_list:
                raise ValueError(f"Slide #{index} ({slide_title}): chart_data.series must not be empty")

            expected_len = len(categories)
            for series in series_list:
                if not isinstance(series, dict):
                    raise ValueError(f"Slide #{index} ({slide_title}): each series must be an object")
                if "name" not in series or "values" not in series:
                    raise ValueError(
                        f"Slide #{index} ({slide_title}): each series requires 'name' and 'values'"
                    )
                values = series["values"]
                if not isinstance(values, list) or len(values) != expected_len:
                    raise ValueError(
                        f"Slide #{index} ({slide_title}): series '{series['name']}' values length "
                        f"({len(values) if isinstance(values, list) else 'invalid'}) "
                        f"must match categories length ({expected_len})"
                    )


# --------------------------------------------------------------------------- #
# Tolerant JSON parsing
# --------------------------------------------------------------------------- #
def repair_json_text(text: str) -> str:
    """Best-effort cleanup of common weak-model JSON syntax mistakes."""
    if text is None:
        return ""
    text = str(text).strip()
    if text.startswith("\ufeff"):
        text = text[1:].lstrip()

    fence = re.match(r"^```(?:json|JSON)?\s*\r?\n?(.*?)\r?\n?```\s*$", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    elif text.startswith("```"):
        text = re.sub(r"^```(?:json|JSON)?\s*\r?\n?", "", text)
        text = re.sub(r"\r?\n?```\s*$", "", text)
        text = text.strip()

    text = re.sub(r"(?m)^\s*//.*?$", "", text)
    text = re.sub(r"(?<!:)//.*?$", "", text, flags=re.MULTILINE)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r",(\s*[}\]])", r"\1", text)

    text = (
        text.replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u300c", '"')
        .replace("\u300d", '"')
        .replace("\u300e", '"')
        .replace("\u300f", '"')
    )

    text = re.sub(r"\bTrue\b", "true", text)
    text = re.sub(r"\bFalse\b", "false", text)
    text = re.sub(r"\bNone\b", "null", text)

    return text.strip()


def _coerce_root_object(data, source: str) -> dict:
    if isinstance(data, dict):
        return data
    raise ValueError(f"{source}: root JSON must be an object/dict, got {type(data).__name__}")


def loads_json_tolerant(raw: str, source: str = "input") -> tuple:
    """
    Parse JSON with repair fallbacks.
    Returns (data_dict, repaired_text_or_None).
    repaired_text_or_None is set when a non-raw path succeeded (caller may rewrite file).
    """
    errors = []

    try:
        return _coerce_root_object(json.loads(raw), source), None
    except json.JSONDecodeError as exc:
        errors.append(f"strict: {exc}")

    repaired = repair_json_text(raw)

    try:
        data = _coerce_root_object(json.loads(repaired), source)
        print(f"Note: JSON accepted after syntax repair from {source}", file=sys.stderr)
        return data, json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    except json.JSONDecodeError as exc:
        errors.append(f"repaired: {exc}")

    try:
        literal_py = (
            repaired.replace("null", "None")
            .replace("true", "True")
            .replace("false", "False")
        )
        data = ast.literal_eval(literal_py)
        data = _coerce_root_object(data, source)
        print(
            f"Note: JSON accepted via Python-literal fallback from {source}",
            file=sys.stderr,
        )
        return data, json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    except Exception as exc:
        errors.append(f"literal_eval: {exc}")

    raise ValueError(
        f"Invalid JSON in {source}. Tried strict parse, syntax repair, and "
        f"Python-literal fallback. Details: {' | '.join(errors)}"
    )


# --------------------------------------------------------------------------- #
# CLI: model JSON text → normalized validated JSON
# --------------------------------------------------------------------------- #
def prepare_json_text(raw: str, output_path: str, source: str = "input") -> dict:
    """Parse raw JSON text (tolerant), normalize, validate, write clean JSON file."""
    data, _cleaned = loads_json_tolerant(raw, source=source)
    data = normalize_data(data)
    validate_data(data)

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")

    slide_count = len(data.get("slides", []))
    chart_count = sum(1 for s in data.get("slides", []) if s.get("type") == "chart")
    print(f"Successfully wrote normalized JSON to {output_path}")
    print(f"Slides: {slide_count} content/chart pages ({chart_count} with charts)")
    return data


def prepare_json_file(input_path: str, output_path: str) -> dict:
    """Read draft/raw JSON file, then prepare_json_text."""
    with open(input_path, encoding="utf-8") as file:
        raw = file.read()
    return prepare_json_text(raw, output_path, source=input_path)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Normalize model JSON text into canonical PPTX data JSON"
    )
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument(
        "-i", "--input",
        help="Path to raw JSON text file from the model",
    )
    src.add_argument(
        "-d", "--data",
        help="Raw JSON text string from the model",
    )
    parser.add_argument(
        "-o", "--output", required=True,
        help="Output normalized JSON path (e.g. report-data.json)",
    )
    args = parser.parse_args()

    try:
        if args.input:
            prepare_json_file(args.input, args.output)
        else:
            prepare_json_text(args.data, args.output, source="-d/--data")
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(
            "Hint: fix the JSON text (fields/syntax), save again, then re-run pptx_data.py.",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
