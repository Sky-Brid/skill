"""
Image insertion helpers for pptx_generator.

Supports local image paths (and http/https URLs) on image slides:
  layout = full | left | right | grid
"""

from __future__ import annotations

import os
import sys
import tempfile
import urllib.request
from typing import List, Optional, Sequence, Tuple
from urllib.parse import urlparse

from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN
from pptx.dml.color import RGBColor

VALID_IMAGE_LAYOUTS = {"full", "left", "right", "grid"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tiff", ".tif", ".webp"}

IMAGE_FIELD_ALIASES = (
    "image", "Image", "images", "Images", "picture", "Picture",
    "img", "photo", "图片", "图像", "插图",
)


def _as_path_list(raw) -> List[str]:
    """Normalize image field into a list of path/url strings."""
    if raw is None or raw == "":
        return []
    if isinstance(raw, str):
        return [raw.strip()] if raw.strip() else []
    if isinstance(raw, dict):
        path = raw.get("path") or raw.get("src") or raw.get("url") or raw.get("file")
        paths = raw.get("paths") or raw.get("images") or raw.get("files")
        if paths:
            return _as_path_list(paths)
        if path:
            return [str(path).strip()]
        return []
    if isinstance(raw, (list, tuple)):
        out = []
        for item in raw:
            if isinstance(item, str) and item.strip():
                out.append(item.strip())
            elif isinstance(item, dict):
                out.extend(_as_path_list(item))
        return out
    return [str(raw).strip()]


def normalize_image_spec(raw, layout_hint: Optional[str] = None, caption_hint: str = "") -> dict:
    """
    Canonical image object:
      {"paths": [...], "caption": "...", "layout": "full"|"left"|"right"|"grid"}
    """
    caption = caption_hint or ""
    layout = (layout_hint or "").strip().lower() or None
    paths: List[str] = []

    if isinstance(raw, dict):
        paths = _as_path_list(raw)
        caption = str(
            raw.get("caption")
            or raw.get("desc")
            or raw.get("description")
            or raw.get("说明")
            or caption
            or ""
        ).strip()
        layout_raw = raw.get("layout") or raw.get("position") or raw.get("align") or layout
        if layout_raw:
            layout = str(layout_raw).strip().lower()
    else:
        paths = _as_path_list(raw)

    layout_aliases = {
        "full": "full", "center": "full", "居中": "full", "满幅": "full",
        "left": "left", "左边": "left", "左": "left",
        "right": "right", "右边": "right", "右": "right",
        "grid": "grid", "gallery": "grid", "多图": "grid",
    }
    if layout in layout_aliases:
        layout = layout_aliases[layout]
    elif layout not in VALID_IMAGE_LAYOUTS:
        layout = None

    if layout is None:
        layout = "grid" if len(paths) > 1 else "full"

    if len(paths) > 1 and layout in {"full", "left", "right"}:
        layout = "grid"

    return {
        "paths": paths,
        "caption": caption,
        "layout": layout,
    }


def pick_image_raw(slide: dict):
    """Return first non-empty image-like field from a slide dict."""
    for key in IMAGE_FIELD_ALIASES:
        if key in slide and slide[key] not in (None, "", [], {}):
            return slide[key]
    return None


def looks_like_image_slide(slide: dict) -> bool:
    type_text = str(slide.get("type", "")).strip().lower()
    if type_text in {"image", "picture", "photo", "img", "图片", "图像"}:
        return True
    return pick_image_raw(slide) is not None


def resolve_image_path(path: str, base_dirs: Optional[Sequence[str]] = None) -> str:
    """
    Resolve local path or download remote URL to a local file.
    Search order for relatives: each base_dir, then cwd.
    """
    path = (path or "").strip().strip('"').strip("'")
    if not path:
        raise ValueError("Empty image path")

    if path.startswith(("http://", "https://")):
        return _download_image(path)

    if os.path.isabs(path) and os.path.isfile(path):
        return os.path.abspath(path)

    candidates = []
    for base in list(base_dirs or []) + [os.getcwd()]:
        if not base:
            continue
        candidates.append(os.path.normpath(os.path.join(base, path)))

    for candidate in candidates:
        if os.path.isfile(candidate):
            return os.path.abspath(candidate)

    raise FileNotFoundError(
        f"Image not found: {path}. Searched: {', '.join(candidates) or '(none)'}"
    )


def _download_image(url: str) -> str:
    parsed = urlparse(url)
    ext = os.path.splitext(parsed.path)[1].lower() or ".png"
    if ext not in IMAGE_EXTENSIONS:
        ext = ".png"
    # 保存图像到当前工作目录下下中的img文件夹
    img_dir = os.path.join(os.getcwd(), "img")
    # print(f"img_dir图像: {img_dir}")
    if not os.path.exists(img_dir):
        os.makedirs(img_dir)
    tmp_path = os.path.join(img_dir, f"pptx_img_{os.urandom(8).hex()}{ext}")

    try:
        urllib.request.urlretrieve(url, tmp_path)
    except Exception as exc:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise ValueError(f"Failed to download image: {url} ({exc})") from exc
    return tmp_path


def validate_image_spec(image: dict, slide_index: int, slide_title: str) -> None:
    if not isinstance(image, dict):
        raise ValueError(f"Slide #{slide_index} ({slide_title}): image must be an object")
    paths = image.get("paths") or []
    if not paths:
        raise ValueError(f"Slide #{slide_index} ({slide_title}): image.paths must not be empty")
    layout = str(image.get("layout", "full")).lower()
    if layout not in VALID_IMAGE_LAYOUTS:
        raise ValueError(
            f"Slide #{slide_index} ({slide_title}): invalid image.layout '{layout}'. "
            f"Must be one of: {', '.join(sorted(VALID_IMAGE_LAYOUTS))}"
        )


def _content_area(has_callout: bool) -> Tuple[float, float, float, float]:
    """Return (left, top, width, height) in inches for the main card area."""
    margin = 0.6
    content_top = 1.5
    bottom = 5.9 if has_callout else 6.9
    return margin, content_top, 10 - 2 * margin, bottom - content_top


def _fit_picture(slide, path: str, left: float, top: float, max_w: float, max_h: float):
    """Insert picture fitted inside the box, centered, preserving aspect ratio."""
    pic = slide.shapes.add_picture(path, Inches(left), Inches(top), width=Inches(max_w))
    if pic.height > Inches(max_h):
        scale = Inches(max_h) / pic.height
        pic.width = int(pic.width * scale)
        pic.height = Inches(max_h)
    # Center within box
    box_left = Inches(left)
    box_top = Inches(top)
    box_w = Inches(max_w)
    box_h = Inches(max_h)
    pic.left = int(box_left + (box_w - pic.width) / 2)
    pic.top = int(box_top + (box_h - pic.height) / 2)
    return pic


def _add_caption(slide, text: str, left: float, top: float, width: float, color: RGBColor):
    if not text:
        return
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(0.35))
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(12)
    p.font.color.rgb = color
    p.alignment = PP_ALIGN.CENTER


def place_images_on_slide(
    slide,
    image_spec: dict,
    theme,
    base_dirs: Optional[Sequence[str]] = None,
    has_callout: bool = False,
    content_bullets: Optional[Sequence[str]] = None,
    body_drawer=None,
) -> int:
    """
    Place one or more images on an already-created slide (header already drawn).
    Returns number of images successfully placed.
    body_drawer(slide, bullets, left, top, width, height) optional for left/right text.
    """
    paths = list(image_spec.get("paths") or [])
    layout = str(image_spec.get("layout", "full")).lower()
    caption = str(image_spec.get("caption") or "").strip()
    bullets = [str(b) for b in (content_bullets or []) if str(b).strip()]

    resolved = []
    for p in paths:
        resolved.append(resolve_image_path(p, base_dirs=base_dirs))

    if not resolved:
        raise ValueError("No valid image paths to place")

    left, top, width, height = _content_area(has_callout)
    caption_h = 0.35 if caption else 0.0
    img_area_h = height - caption_h - (0.1 if caption else 0)
    caption_top = top + img_area_h + 0.05
    placed = 0

    if layout in {"left", "right"} and bullets and body_drawer is not None:
        gap = 0.25
        half_w = (width - gap) / 2
        if layout == "left":
            img_left, text_left = left, left + half_w + gap
        else:
            text_left, img_left = left, left + half_w + gap
        _fit_picture(slide, resolved[0], img_left, top, half_w, img_area_h)
        placed = 1
        body_drawer(slide, bullets, text_left, top, half_w, img_area_h)
        if caption:
            _add_caption(slide, caption, img_left, caption_top, half_w, theme.body_color)
        return placed

    if layout == "grid" or len(resolved) > 1:
        n = min(len(resolved), 4)
        cols = 2 if n > 1 else 1
        rows = (n + cols - 1) // cols
        gap = 0.2
        cell_w = (width - gap * (cols - 1)) / cols
        cell_h = (img_area_h - gap * (rows - 1)) / rows
        for i, path in enumerate(resolved[:n]):
            r, c = divmod(i, cols)
            cell_left = left + c * (cell_w + gap)
            cell_top = top + r * (cell_h + gap)
            _fit_picture(slide, path, cell_left, cell_top, cell_w, cell_h)
            placed += 1
        if caption:
            _add_caption(slide, caption, left, caption_top, width, theme.body_color)
        return placed

    # full single image
    _fit_picture(slide, resolved[0], left, top, width, img_area_h)
    placed = 1
    if caption:
        _add_caption(slide, caption, left, caption_top, width, theme.body_color)
    return placed


def describe_support() -> str:
    return (
        "Image slides: type=image, image.path or image.paths, "
        f"layout in {sorted(VALID_IMAGE_LAYOUTS)}; "
        f"formats {sorted(IMAGE_EXTENSIONS)}; local path or http(s) URL."
    )


if __name__ == "__main__":
    print(describe_support(), file=sys.stderr)
    sys.exit(0)
