#!/usr/bin/env python3
"""
PPTX Generator CLI
Renders structured JSON into styled .pptx presentations.

Data pipeline (parse / normalize / validate): pptx_data.py
Themes: themes.py

Requires: python-pptx (pip install python-pptx)
"""

import argparse
import os
import sys

try:
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import (
        XL_CHART_TYPE,
        XL_LEGEND_POSITION,
        XL_LABEL_POSITION,
        XL_TICK_MARK,
    )
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.oxml.ns import qn
except ImportError:
    print(
        "Error: 'python-pptx' library not found. Install it via: pip install python-pptx",
        file=sys.stderr,
    )
    sys.exit(1)

from themes import Theme, get_theme, select_template
from pptx_data import loads_json_tolerant, normalize_data, validate_data
from pptx_images import place_images_on_slide

# Layout constants (inches)
MARGIN = 0.6
HEADER_H = 1.15
ACCENT_H = 0.06
CONTENT_TOP = 1.5
FOOTER_TOP = 7.12
FOOTER_H = 0.38
CALLOUT_H = 0.85
CONTENT_BOTTOM_NO_CALLOUT = 6.9
CONTENT_BOTTOM_WITH_CALLOUT = 5.9
CALLOUT_TOP = 6.0


# --------------------------------------------------------------------------- #
# Low-level drawing helpers
# --------------------------------------------------------------------------- #
def set_slide_background(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def set_gradient_background(slide, start: RGBColor, end: RGBColor, angle: float = 45.0) -> None:
    """Apply a two-stop linear gradient; fall back to solid on any failure."""
    try:
        fill = slide.background.fill
        fill.gradient()
        stops = fill.gradient_stops
        stops[0].color.rgb = start
        stops[0].position = 0.0
        stops[1].color.rgb = end
        stops[1].position = 1.0
        try:
            fill.gradient_angle = angle
        except Exception:
            pass
    except Exception:
        set_slide_background(slide, start)


def add_rect(slide, x, y, w, h, color: RGBColor, shape=MSO_SHAPE.RECTANGLE):
    shape_obj = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    shape_obj.fill.solid()
    shape_obj.fill.fore_color.rgb = color
    shape_obj.line.fill.background()
    shape_obj.shadow.inherit = False
    return shape_obj


def _apply_bullet(paragraph, color: RGBColor, indent_pt: int = 22) -> None:
    """Add a real bullet glyph with hanging indent via OOXML."""
    pPr = paragraph._p.get_or_add_pPr()
    pPr.set("marL", str(Pt(indent_pt)))
    pPr.set("indent", str(-Pt(indent_pt)))

    buClr = pPr.makeelement(qn("a:buClr"), {})
    srgb = pPr.makeelement(qn("a:srgbClr"), {"val": str(color)})
    buClr.append(srgb)
    buFont = pPr.makeelement(qn("a:buFont"), {"typeface": "Arial"})
    buChar = pPr.makeelement(qn("a:buChar"), {"char": "\u2022"})
    for el in (buClr, buFont, buChar):
        pPr.append(el)


def _content_metrics(count: int, base: int):
    """Return (font_size, space_after_pt) tuned so few points still fill the card."""
    if count <= 0:
        return base, 10
    if count <= 3:
        return base + 5, 22
    if count <= 5:
        return base + 1, 14
    if count <= 7:
        return base - 1, 9
    return base - 2, 6


def _set_alpha(shape, alpha: int) -> None:
    """Set fill transparency (alpha in 0..100000, higher = more opaque) via XML."""
    try:
        spPr = shape._element.spPr
        solid_fill = spPr.find(qn("a:solidFill"))
        if solid_fill is None:
            return
        srgb = solid_fill.find(qn("a:srgbClr"))
        if srgb is None:
            return
        a = srgb.makeelement(qn("a:alpha"), {"val": str(alpha)})
        srgb.append(a)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Shared slide chrome (header band + footer)
# --------------------------------------------------------------------------- #
def add_slide_header(slide, title: str, theme: Theme) -> None:
    add_rect(slide, 0, 0, 10, HEADER_H, theme.primary)
    add_rect(slide, 0, HEADER_H, 10, ACCENT_H, theme.secondary)
    add_rect(slide, MARGIN, 0.36, 0.12, HEADER_H - 0.72, theme.secondary)

    title_box = slide.shapes.add_textbox(
        Inches(MARGIN + 0.28), Inches(0.18), Inches(8.6), Inches(HEADER_H - 0.36)
    )
    tf = title_box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.text = title
    p.font.size = Pt(theme.slide_title_font_size)
    p.font.bold = True
    p.font.color.rgb = theme.title_slide_text


def add_footer(slide, theme: Theme, brand: str, page_number: int) -> None:
    add_rect(slide, 0, FOOTER_TOP, 10, FOOTER_H, theme.primary)

    left = slide.shapes.add_textbox(Inches(MARGIN), Inches(FOOTER_TOP), Inches(7.0), Inches(FOOTER_H))
    left.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    lp = left.text_frame.paragraphs[0]
    lp.text = brand
    lp.font.size = Pt(10)
    lp.font.color.rgb = theme.subtitle_slide_text

    right = slide.shapes.add_textbox(Inches(8.4), Inches(FOOTER_TOP), Inches(1.0), Inches(FOOTER_H))
    right.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    rp = right.text_frame.paragraphs[0]
    rp.text = str(page_number)
    rp.font.size = Pt(10)
    rp.font.bold = True
    rp.font.color.rgb = theme.title_slide_text
    rp.alignment = PP_ALIGN.RIGHT


def add_callout(slide, text: str, theme: Theme) -> None:
    """Full-width banner above the footer. Never overlaps body content."""
    banner = add_rect(
        slide, MARGIN, CALLOUT_TOP, 10 - 2 * MARGIN, CALLOUT_H,
        theme.callout_color, MSO_SHAPE.ROUNDED_RECTANGLE,
    )
    tf = banner.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.3)
    tf.margin_right = Inches(0.3)
    p = tf.paragraphs[0]
    p.text = "\u25B8  " + text
    p.font.size = Pt(15)
    p.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    p.font.bold = True
    p.alignment = PP_ALIGN.CENTER


# --------------------------------------------------------------------------- #
# Slide builders
# --------------------------------------------------------------------------- #
def add_title_slide(prs: Presentation, data: dict, theme: Theme):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_gradient_background(slide, theme.primary, theme.primary_dark, angle=45.0)

    circle = add_rect(slide, 7.4, -1.6, 4.2, 4.2, theme.secondary, MSO_SHAPE.OVAL)
    _set_alpha(circle, 22000)
    circle2 = add_rect(slide, 8.6, 4.4, 3.0, 3.0, theme.secondary, MSO_SHAPE.OVAL)
    _set_alpha(circle2, 12000)
    add_rect(slide, MARGIN, 2.55, 0.16, 1.7, theme.secondary)

    title_box = slide.shapes.add_textbox(Inches(MARGIN + 0.4), Inches(2.4), Inches(8.4), Inches(2.0))
    tf = title_box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.text = data.get("title", "Untitled Presentation")
    p.font.size = Pt(theme.title_font_size)
    p.font.bold = True
    p.font.color.rgb = theme.title_slide_text

    subtitle = data.get("subtitle", data.get("author", ""))
    if subtitle:
        sub_box = slide.shapes.add_textbox(Inches(MARGIN + 0.4), Inches(4.35), Inches(8.4), Inches(0.7))
        sp = sub_box.text_frame.paragraphs[0]
        sp.text = subtitle
        sp.font.size = Pt(theme.subtitle_font_size)
        sp.font.color.rgb = theme.subtitle_slide_text

    add_rect(slide, 0, 7.15, 10, 0.35, theme.secondary)

    if data.get("notes"):
        slide.notes_slide.notes_text_frame.text = data["notes"]

    return slide


def add_content_slide(prs: Presentation, slide_data: dict, theme: Theme, brand: str, page_number: int):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_background(slide, theme.background)
    add_slide_header(slide, slide_data.get("title", ""), theme)

    has_callout = bool(slide_data.get("callout"))
    card_bottom = CONTENT_BOTTOM_WITH_CALLOUT if has_callout else CONTENT_BOTTOM_NO_CALLOUT
    card_h = card_bottom - CONTENT_TOP

    add_rect(
        slide, MARGIN, CONTENT_TOP, 10 - 2 * MARGIN, card_h, theme.card_color,
        MSO_SHAPE.ROUNDED_RECTANGLE,
    )

    body_box = slide.shapes.add_textbox(
        Inches(MARGIN + 0.35), Inches(CONTENT_TOP + 0.25),
        Inches(10 - 2 * MARGIN - 0.7), Inches(card_h - 0.5),
    )
    tf = body_box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE

    content = slide_data.get("content", [])
    if isinstance(content, str):
        content = [content]

    font_size, space_after = _content_metrics(len(content), theme.body_font_size)

    for i, item in enumerate(content):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = str(item)
        p.font.size = Pt(font_size)
        p.font.color.rgb = theme.body_color
        p.space_after = Pt(space_after)
        p.space_before = Pt(0)
        p.line_spacing = 1.15
        _apply_bullet(p, theme.bullet_color)

    if has_callout:
        add_callout(slide, slide_data["callout"], theme)
    add_footer(slide, theme, brand, page_number)
    return slide


def add_chart_slide(prs: Presentation, slide_data: dict, theme: Theme, brand: str, page_number: int):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_background(slide, theme.background)
    add_slide_header(slide, slide_data.get("title", ""), theme)

    has_callout = bool(slide_data.get("callout"))
    chart_bottom = CONTENT_BOTTOM_WITH_CALLOUT if has_callout else CONTENT_BOTTOM_NO_CALLOUT
    chart_h = chart_bottom - CONTENT_TOP

    add_rect(
        slide, MARGIN, CONTENT_TOP, 10 - 2 * MARGIN, chart_h, theme.card_color,
        MSO_SHAPE.ROUNDED_RECTANGLE,
    )

    chart_info = slide_data.get("chart_data", {})
    chart_type = chart_info.get("type", "bar").lower()
    if chart_type == "bar":
        chart_type_enum = XL_CHART_TYPE.COLUMN_CLUSTERED
    elif chart_type == "line":
        chart_type_enum = XL_CHART_TYPE.LINE_MARKERS
    else:
        chart_type_enum = XL_CHART_TYPE.PIE

    chart_data = CategoryChartData()
    chart_data.categories = chart_info.get("categories", [])
    for series in chart_info.get("series", []):
        chart_data.add_series(series["name"], series["values"])

    inset = 0.3
    chart_frame = slide.shapes.add_chart(
        chart_type_enum,
        Inches(MARGIN + inset), Inches(CONTENT_TOP + inset),
        Inches(10 - 2 * MARGIN - 2 * inset), Inches(chart_h - 2 * inset),
        chart_data,
    )
    style_chart(
        chart_frame.chart, chart_type, theme,
        single_series=len(chart_info.get("series", [])) <= 1,
    )

    if has_callout:
        add_callout(slide, slide_data["callout"], theme)
    add_footer(slide, theme, brand, page_number)
    return slide


def _draw_side_bullets(slide, bullets, left, top, width, height, theme: Theme):
    """Bullet list for image left/right layouts."""
    add_rect(
        slide, left, top, width, height, theme.card_color, MSO_SHAPE.ROUNDED_RECTANGLE,
    )
    body_box = slide.shapes.add_textbox(
        Inches(left + 0.25), Inches(top + 0.2),
        Inches(width - 0.5), Inches(height - 0.4),
    )
    tf = body_box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    font_size, space_after = _content_metrics(len(bullets), theme.body_font_size)
    for i, item in enumerate(bullets):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = str(item)
        p.font.size = Pt(font_size)
        p.font.color.rgb = theme.body_color
        p.space_after = Pt(space_after)
        p.space_before = Pt(0)
        p.line_spacing = 1.15
        _apply_bullet(p, theme.bullet_color)


def add_image_slide(
    prs: Presentation,
    slide_data: dict,
    theme: Theme,
    brand: str,
    page_number: int,
    base_dirs=None,
):
    """Content page with one or more images (full / left / right / grid)."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_slide_background(slide, theme.background)
    add_slide_header(slide, slide_data.get("title", ""), theme)

    has_callout = bool(slide_data.get("callout"))
    card_bottom = CONTENT_BOTTOM_WITH_CALLOUT if has_callout else CONTENT_BOTTOM_NO_CALLOUT
    card_h = card_bottom - CONTENT_TOP

    # Background card for full/grid; left/right draws its own text card
    image_spec = slide_data.get("image") or {}
    layout = str(image_spec.get("layout", "full")).lower()
    bullets = slide_data.get("content") or []
    if isinstance(bullets, str):
        bullets = [bullets]

    if layout not in {"left", "right"}:
        add_rect(
            slide, MARGIN, CONTENT_TOP, 10 - 2 * MARGIN, card_h, theme.card_color,
            MSO_SHAPE.ROUNDED_RECTANGLE,
        )

    def body_drawer(s, blts, left, top, width, height):
        _draw_side_bullets(s, blts, left, top, width, height, theme)

    place_images_on_slide(
        slide,
        image_spec,
        theme,
        base_dirs=base_dirs,
        has_callout=has_callout,
        content_bullets=bullets,
        body_drawer=body_drawer if bullets else None,
    )

    if has_callout:
        add_callout(slide, slide_data["callout"], theme)
    add_footer(slide, theme, brand, page_number)
    return slide


# --------------------------------------------------------------------------- #
# Chart styling
# --------------------------------------------------------------------------- #
def style_chart(chart, chart_type: str, theme: Theme, single_series: bool) -> None:
    if chart_type == "pie" or not single_series:
        chart.has_legend = True
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(12)
        chart.legend.font.color.rgb = theme.chart_text_color
    else:
        chart.has_legend = False

    plot = chart.plots[0]

    if chart_type == "pie":
        _color_pie_points(chart, theme)
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.show_percentage = True
        dl.show_value = False
        dl.show_category_name = False
        dl.number_format = "0%"
        dl.number_format_is_linked = False
        dl.font.size = Pt(12)
        dl.font.bold = True
        dl.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        try:
            dl.position = XL_LABEL_POSITION.INSIDE_END
        except Exception:
            pass
        return

    _color_series(chart, theme)

    plot.has_data_labels = True
    dl = plot.data_labels
    dl.font.size = Pt(11)
    dl.font.color.rgb = theme.chart_text_color
    dl.number_format = "General"
    dl.number_format_is_linked = False
    try:
        dl.position = (
            XL_LABEL_POSITION.OUTSIDE_END if chart_type == "bar" else XL_LABEL_POSITION.ABOVE
        )
    except Exception:
        pass

    if chart_type == "bar":
        try:
            plot.gap_width = 90
        except Exception:
            pass

    try:
        cat_ax = chart.category_axis
        cat_ax.tick_labels.font.size = Pt(11)
        cat_ax.tick_labels.font.color.rgb = theme.chart_text_color
        cat_ax.has_major_gridlines = False
        cat_ax.major_tick_mark = XL_TICK_MARK.NONE
        cat_ax.format.line.color.rgb = theme.gridline_color
    except Exception:
        pass

    try:
        val_ax = chart.value_axis
        val_ax.tick_labels.font.size = Pt(11)
        val_ax.tick_labels.font.color.rgb = theme.chart_text_color
        val_ax.has_major_gridlines = True
        gl = val_ax.major_gridlines.format.line
        gl.color.rgb = theme.gridline_color
        gl.width = Pt(0.5)
        val_ax.format.line.fill.background()
        val_ax.major_tick_mark = XL_TICK_MARK.NONE
    except Exception:
        pass


def _color_series(chart, theme: Theme) -> None:
    for plot in chart.plots:
        for index, series in enumerate(plot.series):
            color = theme.chart_colors[index % len(theme.chart_colors)]
            fill = series.format.fill
            fill.solid()
            fill.fore_color.rgb = color
            try:
                series.format.line.color.rgb = color
                series.format.line.width = Pt(2.5)
            except Exception:
                pass
            if getattr(series, "marker", None) is not None:
                try:
                    series.marker.format.fill.solid()
                    series.marker.format.fill.fore_color.rgb = color
                    series.marker.format.line.color.rgb = color
                except Exception:
                    pass


def _color_pie_points(chart, theme: Theme) -> None:
    try:
        points = chart.plots[0].series[0].points
        for index, point in enumerate(points):
            point.format.fill.solid()
            point.format.fill.fore_color.rgb = theme.chart_colors[index % len(theme.chart_colors)]
            point.format.line.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            point.format.line.width = Pt(1.5)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Build & CLI
# --------------------------------------------------------------------------- #
def create_pptx(data: dict, output_path: str, base_dir: str = None) -> dict:
    """Build presentation from JSON data and save to output_path."""
    data = normalize_data(data)
    validate_data(data)
    template_name = select_template(data)
    theme = get_theme(template_name)
    brand = str(data.get("title", "")).strip()

    search_dirs = []
    if base_dir:
        search_dirs.append(base_dir)
    search_dirs.append(os.getcwd())

    prs = Presentation()
    chart_count = 0
    image_count = 0

    add_title_slide(prs, data, theme)

    for offset, slide_data in enumerate(data.get("slides", []), start=1):
        slide_type = slide_data.get("type", "content")
        page_number = offset + 1

        if slide_type == "chart":
            slide = add_chart_slide(prs, slide_data, theme, brand, page_number)
            chart_count += 1
        elif slide_type == "image":
            slide = add_image_slide(
                prs, slide_data, theme, brand, page_number, base_dirs=search_dirs,
            )
            image_count += 1
        else:
            slide = add_content_slide(prs, slide_data, theme, brand, page_number)

        if slide_data.get("notes"):
            slide.notes_slide.notes_text_frame.text = slide_data["notes"]

    prs.save(output_path)

    if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError(f"Output file was not created or is empty: {output_path}")

    return {
        "output_path": output_path,
        "template": template_name,
        "template_label": theme.label,
        "total_slides": len(prs.slides),
        "content_slides": len(data.get("slides", [])),
        "chart_slides": chart_count,
        "image_slides": image_count,
    }


def load_data(args: argparse.Namespace) -> dict:
    if args.data:
        try:
            data, _ = loads_json_tolerant(args.data, source="-d/--data")
            return data
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            sys.exit(1)

    path = args.file
    try:
        with open(path, encoding="utf-8") as file:
            raw = file.read()
    except Exception as exc:
        print(f"Error reading file: {exc}", file=sys.stderr)
        sys.exit(1)

    try:
        data, cleaned = loads_json_tolerant(raw, source=path)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(
            "Hint: rewrite the file with Python json.dump (see SKILL.md), then retry.",
            file=sys.stderr,
        )
        sys.exit(1)

    if cleaned is not None:
        try:
            with open(path, "w", encoding="utf-8") as file:
                file.write(cleaned)
            print(f"Note: wrote normalized JSON back to {path}", file=sys.stderr)
        except Exception as exc:
            print(f"Warning: could not rewrite cleaned JSON: {exc}", file=sys.stderr)

    return data


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate styled PPTX from JSON")
    parser.add_argument("-o", "--output", required=True, help="Output .pptx file path")

    data_group = parser.add_mutually_exclusive_group(required=True)
    data_group.add_argument("-d", "--data", help="JSON string data")
    data_group.add_argument("-f", "--file", help="Path to JSON file")

    args = parser.parse_args()
    data = load_data(args)
    base_dir = os.path.dirname(os.path.abspath(args.file)) if args.file else os.getcwd()

    try:
        summary = create_pptx(data, args.output, base_dir=base_dir)
    except (ValueError, RuntimeError, FileNotFoundError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(
            "Hint: fix fields / image paths per SKILL whitelist, then re-run.",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"Successfully saved to {summary['output_path']}")
    print(f"Template: {summary['template']} ({summary['template_label']})")
    print(
        f"Slides: {summary['total_slides']} total "
        f"(1 title + {summary['content_slides']} content/chart/image slides, "
        f"{summary['chart_slides']} with charts, "
        f"{summary.get('image_slides', 0)} with images)"
    )


if __name__ == "__main__":
    main()
