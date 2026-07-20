"""Built-in presentation themes for pptx_generator."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Tuple

from pptx.dml.color import RGBColor


@dataclass(frozen=True)
class Theme:
    name: str
    label: str
    # Core palette
    primary: RGBColor          # cover gradient start / header band / footer
    primary_dark: RGBColor     # cover gradient end
    secondary: RGBColor        # accent line / decorative shapes
    background: RGBColor        # slide background
    card_color: RGBColor        # content panel behind bullets
    title_color: RGBColor       # legacy title color (dark-on-light fallback)
    body_color: RGBColor        # bullet text color
    callout_color: RGBColor
    accent_bar: RGBColor
    bullet_color: RGBColor      # bullet glyph color
    title_slide_text: RGBColor  # also used for header-band title text
    subtitle_slide_text: RGBColor
    chart_colors: Tuple[RGBColor, ...]
    chart_text_color: RGBColor  # axis / label / legend text
    gridline_color: RGBColor
    title_font_size: int = 40
    slide_title_font_size: int = 26
    body_font_size: int = 18
    subtitle_font_size: int = 20


def _rgb(hex_color: str) -> RGBColor:
    hex_color = hex_color.lstrip("#")
    return RGBColor(int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16))


THEMES: dict[str, Theme] = {
    "business": Theme(
        name="business",
        label="商务汇报",
        primary=_rgb("#1F4E79"),
        primary_dark=_rgb("#12314D"),
        secondary=_rgb("#2E75B6"),
        background=_rgb("#EEF3F9"),
        card_color=_rgb("#FFFFFF"),
        title_color=_rgb("#1F4E79"),
        body_color=_rgb("#333333"),
        callout_color=_rgb("#C00000"),
        accent_bar=_rgb("#2E75B6"),
        bullet_color=_rgb("#2E75B6"),
        title_slide_text=_rgb("#FFFFFF"),
        subtitle_slide_text=_rgb("#D9E8F5"),
        chart_colors=(_rgb("#2E75B6"), _rgb("#5B9BD5"), _rgb("#1F4E79"), _rgb("#70AD47"), _rgb("#ED7D31")),
        chart_text_color=_rgb("#3A4A5A"),
        gridline_color=_rgb("#D9E1EA"),
    ),
    "creative": Theme(
        name="creative",
        label="创意发布",
        primary=_rgb("#6B2D8B"),
        primary_dark=_rgb("#431A58"),
        secondary=_rgb("#E67E22"),
        background=_rgb("#F7EEFB"),
        card_color=_rgb("#FFFFFF"),
        title_color=_rgb("#6B2D8B"),
        body_color=_rgb("#3D2C4D"),
        callout_color=_rgb("#E67E22"),
        accent_bar=_rgb("#E67E22"),
        bullet_color=_rgb("#E67E22"),
        title_slide_text=_rgb("#FFFFFF"),
        subtitle_slide_text=_rgb("#F5E6FF"),
        chart_colors=(_rgb("#8E44AD"), _rgb("#E67E22"), _rgb("#9B59B6"), _rgb("#F39C12"), _rgb("#16A085")),
        chart_text_color=_rgb("#4A3A57"),
        gridline_color=_rgb("#E8DCF0"),
    ),
    "academic": Theme(
        name="academic",
        label="培训教学",
        primary=_rgb("#1B6B5A"),
        primary_dark=_rgb("#0F4235"),
        secondary=_rgb("#2A9D8F"),
        background=_rgb("#EDF7F3"),
        card_color=_rgb("#FFFFFF"),
        title_color=_rgb("#1B6B5A"),
        body_color=_rgb("#2C3E3A"),
        callout_color=_rgb("#E76F51"),
        accent_bar=_rgb("#2A9D8F"),
        bullet_color=_rgb("#2A9D8F"),
        title_slide_text=_rgb("#FFFFFF"),
        subtitle_slide_text=_rgb("#D4F0EA"),
        chart_colors=(_rgb("#2A9D8F"), _rgb("#52B788"), _rgb("#1B6B5A"), _rgb("#E9C46A"), _rgb("#E76F51")),
        chart_text_color=_rgb("#33463F"),
        gridline_color=_rgb("#D6EBE3"),
    ),
    "data": Theme(
        name="data",
        label="数据分析",
        primary=_rgb("#0B3A5B"),
        primary_dark=_rgb("#061F31"),
        secondary=_rgb("#00B4D8"),
        background=_rgb("#0E2233"),
        card_color=_rgb("#17324A"),
        title_color=_rgb("#CAF0F8"),
        body_color=_rgb("#E3ECF3"),
        callout_color=_rgb("#FF6B35"),
        accent_bar=_rgb("#00B4D8"),
        bullet_color=_rgb("#00B4D8"),
        title_slide_text=_rgb("#FFFFFF"),
        subtitle_slide_text=_rgb("#CAF0F8"),
        chart_colors=(_rgb("#00B4D8"), _rgb("#48CAE4"), _rgb("#FF6B35"), _rgb("#90E0EF"), _rgb("#FFB703")),
        chart_text_color=_rgb("#CBD9E4"),
        gridline_color=_rgb("#26445E"),
    ),
    "minimal": Theme(
        name="minimal",
        label="简约清新",
        primary=_rgb("#2D3436"),
        primary_dark=_rgb("#1A1F20"),
        secondary=_rgb("#0984E3"),
        background=_rgb("#FFFFFF"),
        card_color=_rgb("#F4F6F8"),
        title_color=_rgb("#2D3436"),
        body_color=_rgb("#4A4A4A"),
        callout_color=_rgb("#E17055"),
        accent_bar=_rgb("#0984E3"),
        bullet_color=_rgb("#0984E3"),
        title_slide_text=_rgb("#FFFFFF"),
        subtitle_slide_text=_rgb("#DFE6E9"),
        chart_colors=(_rgb("#0984E3"), _rgb("#74B9FF"), _rgb("#2D3436"), _rgb("#00B894"), _rgb("#E17055")),
        chart_text_color=_rgb("#555555"),
        gridline_color=_rgb("#E4E8EB"),
    ),
}

VALID_TEMPLATES = set(THEMES.keys())

ACADEMIC_KEYWORDS = (
    "培训", "教学", "课程", "学习", "教育", "讲师", "学员", "教案",
    "training", "course", "education", "tutorial", "workshop",
)
BUSINESS_KEYWORDS = (
    "汇报", "财报", "季度", "年度", "战略", "业务", "营收", "市场分析", "报告",
    "report", "quarterly", "annual", "business", "revenue", "strategy",
)
CREATIVE_KEYWORDS = (
    "产品发布", "发布会", "新品", "创新", "营销", "品牌", "创意", "推广",
    "launch", "creative", "marketing", "brand", "campaign",
)


DATA_KEYWORDS = (
    "数据分析", "数据报告", "趋势", "统计", "指标", "可视化", "dashboard",
    "analysis", "analytics", "metrics", "statistics", "trend",
)


def select_template(data: dict) -> str:
    """Pick a theme from explicit field or presentation content."""
    explicit = data.get("template") or data.get("theme")
    if explicit:
        key = str(explicit).lower().strip()
        if key not in VALID_TEMPLATES:
            raise ValueError(
                f"Invalid template '{explicit}'. Must be one of: {', '.join(sorted(VALID_TEMPLATES))}"
            )
        return key

    slides = data.get("slides", [])
    chart_count = sum(1 for slide in slides if slide.get("type") == "chart")
    slide_count = len(slides)

    corpus = " ".join(
        [
            str(data.get("title", "")),
            str(data.get("subtitle", "")),
            " ".join(str(slide.get("title", "")) for slide in slides),
            " ".join(
                item if isinstance(item, str) else " ".join(item)
                for slide in slides
                for item in (
                    slide.get("content", [])
                    if isinstance(slide.get("content", []), list)
                    else [slide.get("content", "")]
                )
            ),
        ]
    ).lower()

    if any(keyword in corpus for keyword in ACADEMIC_KEYWORDS):
        return "academic"
    if any(keyword in corpus for keyword in BUSINESS_KEYWORDS):
        return "business"
    if any(keyword in corpus for keyword in CREATIVE_KEYWORDS):
        return "creative"
    if chart_count >= 2 or (
        chart_count >= 1 and any(keyword in corpus for keyword in DATA_KEYWORDS)
    ):
        return "data"
    if slide_count <= 3 and not any(keyword in corpus for keyword in BUSINESS_KEYWORDS):
        return "minimal"

    return "business"


def get_theme(name: str) -> Theme:
    return THEMES[name]
