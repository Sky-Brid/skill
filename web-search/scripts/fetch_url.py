#!/usr/bin/env python3
"""Fetch a URL and extract readable page content with multiple fallback strategies."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Comment, NavigableString, Tag

# Some sites (e.g. Tencent Cloud articles) return a JS-only shell when Accept is set.
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

FALLBACK_HEADER_VARIANTS = (
    DEFAULT_HEADERS,
    {
        **DEFAULT_HEADERS,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    },
)

NOISE_TAGS = {
    "script",
    "style",
    "noscript",
    "svg",
    "iframe",
    "nav",
    "footer",
    "header",
    "aside",
    "form",
    "button",
    "input",
    "select",
    "textarea",
}

NOISE_CLASS_RE = re.compile(
    r"(sidebar|comment|footer|header|nav|menu|breadcrumb|advert|ad-|share|related|"
    r"recommend|toolbar|popup|modal|cookie|banner|subscribe|social|widget|toc)",
    re.I,
)

CONTENT_SELECTORS = [
    "article",
    "main",
    "[role='main']",
    ".article-content",
    ".article-body",
    ".articleInfo",
    ".post-content",
    ".entry-content",
    ".markdown-body",
    ".com-markdown-body",
    ".rno-markdown",
    "#article-content",
    "#content",
    ".content",
    ".detail-content",
    ".rich-text",
    ".RichText",
    ".Post-RichText",
]

TEXT_FIELDS = (
    "content",
    "plain",
    "markdown",
    "html",
    "body",
    "text",
    "articleBody",
    "description",
    "summary",
    "abstract",
    "excerpt",
)

TITLE_FIELDS = ("title", "headline", "name")


def decode_html(response: requests.Response) -> str:
    """Decode response bytes using headers/meta charset when possible."""
    raw = response.content
    if not raw:
        return ""

    encoding = response.encoding
    if encoding and encoding.lower() not in {"iso-8859-1", "ascii"}:
        try:
            return raw.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            pass

    head = raw[:8192].decode("ascii", errors="ignore")
    meta_match = re.search(
        rb'<meta[^>]+charset=["\']?([a-zA-Z0-9_-]+)',
        raw[:8192],
        re.I,
    )
    if meta_match:
        try:
            return raw.decode(meta_match.group(1).decode("ascii", errors="ignore"))
        except (LookupError, UnicodeDecodeError):
            pass

    for pattern in (
        r'<meta[^>]+charset=["\']?([a-zA-Z0-9_-]+)',
        r'content=["\'][^"\']*;\s*charset=([a-zA-Z0-9_-]+)',
    ):
        match = re.search(pattern, head, re.I)
        if match:
            try:
                return raw.decode(match.group(1))
            except (LookupError, UnicodeDecodeError):
                pass

    return raw.decode(response.apparent_encoding or "utf-8", errors="replace")


def normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def html_to_text(fragment: str) -> str:
    """Convert HTML fragment to plain text while preserving basic structure."""
    if not fragment or not fragment.strip():
        return ""

    soup = BeautifulSoup(fragment, "html.parser")
    for tag in soup.find_all(NOISE_TAGS):
        tag.decompose()
    for comment in soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()

    lines: list[str] = []

    def append(line: str) -> None:
        line = html.unescape(line.strip())
        if line:
            lines.append(line)

    def walk(node: Any) -> None:
        if isinstance(node, NavigableString):
            text = str(node).strip()
            if text:
                append(text)
            return

        if not isinstance(node, Tag):
            return

        name = node.name.lower()
        if name in NOISE_TAGS:
            return
        if name in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            append(node.get_text(" ", strip=True))
            lines.append("")
            return
        if name in {"p", "blockquote", "pre", "figcaption"}:
            append(node.get_text("\n", strip=True))
            lines.append("")
            return
        if name == "br":
            lines.append("")
            return
        if name == "li":
            append(f"- {node.get_text(' ', strip=True)}")
            return
        if name in {"ul", "ol", "div", "section", "article", "main", "table", "tbody", "tr", "td"}:
            for child in node.children:
                walk(child)
            if name in {"div", "section", "article", "main", "table", "tbody", "tr"}:
                lines.append("")
            return

        for child in node.children:
            walk(child)

    walk(soup)
    return normalize_whitespace("\n".join(lines))


def pick_longest_text(*candidates: str | None) -> str:
    cleaned = [normalize_whitespace(c) for c in candidates if c and normalize_whitespace(c)]
    if not cleaned:
        return ""
    return max(cleaned, key=len)


def extract_title(soup: BeautifulSoup) -> str:
    og = soup.find("meta", property="og:title")
    if og and og.get("content"):
        return og["content"].strip()

    h1 = soup.find("h1")
    if h1:
        text = h1.get_text(" ", strip=True)
        if text:
            return text

    if soup.title and soup.title.string:
        return soup.title.string.strip()

    return "No title found"


def extract_json_ld(soup: BeautifulSoup) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(data, list):
            items.extend(x for x in data if isinstance(x, dict))
        elif isinstance(data, dict):
            items.append(data)
    return items


def extract_from_json_obj(obj: Any, depth: int = 0) -> tuple[str, str]:
    """Recursively search JSON for likely article title/content fields."""
    if depth > 8:
        return "", ""

    best_title = ""
    best_content = ""

    if isinstance(obj, dict):
        local_title = ""
        local_content = ""
        for key in TITLE_FIELDS:
            value = obj.get(key)
            if isinstance(value, str) and value.strip():
                local_title = value.strip()
                break

        content_candidates: list[str] = []
        for key in TEXT_FIELDS:
            value = obj.get(key)
            if isinstance(value, str) and value.strip():
                content_candidates.append(value)
        local_content = pick_longest_text(*content_candidates)

        if local_title and len(local_title) > len(best_title):
            best_title = local_title
        if local_content and len(local_content) > len(best_content):
            best_content = local_content

        for value in obj.values():
            title, content = extract_from_json_obj(value, depth + 1)
            if title and len(title) > len(best_title):
                best_title = title
            if content and len(content) > len(best_content):
                best_content = content

    elif isinstance(obj, list):
        for item in obj:
            title, content = extract_from_json_obj(item, depth + 1)
            if title and len(title) > len(best_title):
                best_title = title
            if content and len(content) > len(best_content):
                best_content = content

    return best_title, best_content


def extract_next_data(html_text: str) -> tuple[str, str]:
    match = re.search(
        r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',
        html_text,
        re.S,
    )
    if not match:
        return "", ""

    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError:
        return "", ""

    page_props = data.get("props", {}).get("pageProps", {})
    fallback = page_props.get("fallback")
    if isinstance(fallback, dict):
        for value in fallback.values():
            if not isinstance(value, dict):
                continue
            article_info = value.get("articleInfo")
            if not isinstance(article_info, dict):
                continue
            content = pick_longest_text(
                article_info.get("content"),
                article_info.get("plain"),
                article_info.get("html"),
                article_info.get("summary"),
            )
            if content:
                title = str(article_info.get("title") or "").strip()
                return title, content

    return extract_from_json_obj(data)


def extract_nuxt_data(html_text: str) -> tuple[str, str]:
    match = re.search(r"window\.__NUXT__\s*=\s*(\{.*?\});?\s*</script>", html_text, re.S)
    if not match:
        return "", ""
    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError:
        return "", ""
    return extract_from_json_obj(data)


def extract_json_ld_content(soup: BeautifulSoup) -> tuple[str, str]:
    best_title = ""
    best_content = ""
    article_types = {
        "Article",
        "NewsArticle",
        "BlogPosting",
        "WebPage",
        "TechArticle",
        "ScholarlyArticle",
    }

    for item in extract_json_ld(soup):
        item_type = item.get("@type")
        types = {item_type} if isinstance(item_type, str) else set(item_type or [])
        if not types & article_types and "articleBody" not in item:
            continue

        title = item.get("headline") or item.get("name") or ""
        body = item.get("articleBody") or item.get("description") or ""
        if isinstance(body, str) and body.strip().startswith("<"):
            body = html_to_text(body)

        if isinstance(title, str) and len(title) > len(best_title):
            best_title = title.strip()
        if isinstance(body, str) and len(body) > len(best_content):
            best_content = body.strip()

    return best_title, best_content


def remove_noise_nodes(root: Tag) -> None:
    for tag in list(root.find_all(NOISE_TAGS)):
        tag.decompose()

    removable: list[Tag] = []
    for tag in root.find_all(True):
        if not isinstance(tag, Tag) or tag.attrs is None:
            continue
        classes = " ".join(tag.get("class") or [])
        tag_id = tag.get("id") or ""
        if NOISE_CLASS_RE.search(classes) or NOISE_CLASS_RE.search(tag_id):
            removable.append(tag)

    for tag in removable:
        tag.decompose()


def extract_html_content(soup: BeautifulSoup) -> str:
    for selector in CONTENT_SELECTORS:
        node = soup.select_one(selector)
        if not node:
            continue
        clone = BeautifulSoup(str(node), "html.parser")
        remove_noise_nodes(clone)
        text = html_to_text(str(clone))
        if len(text) >= 120:
            return text

    body = soup.body or soup
    clone = BeautifulSoup(str(body), "html.parser")
    remove_noise_nodes(clone)
    return html_to_text(str(clone))


def extract_meta_description(soup: BeautifulSoup) -> str:
    for attrs in (
        {"property": "og:description"},
        {"name": "description"},
        {"name": "twitter:description"},
    ):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            return tag["content"].strip()
    return ""


def looks_like_markdown(text: str) -> bool:
    if not text:
        return False
    markers = ("## ", "### ", "> ", "```", "- ", "* ", "[", "](http")
    return sum(text.count(marker) for marker in markers) >= 2


def extract_page_content(html_text: str, soup: BeautifulSoup) -> tuple[str, str, str]:
    """Return (method, title, content) using the best available extractor."""
    candidates: list[tuple[str, str, str]] = []

    next_title, next_content = extract_next_data(html_text)
    if next_content:
        candidates.append(("next_data", next_title, next_content))

    nuxt_title, nuxt_content = extract_nuxt_data(html_text)
    if nuxt_content:
        candidates.append(("nuxt_data", nuxt_title, nuxt_content))

    ld_title, ld_content = extract_json_ld_content(soup)
    if ld_content:
        candidates.append(("json_ld", ld_title, ld_content))

    html_content = extract_html_content(soup)
    if html_content:
        candidates.append(("html", "", html_content))

    meta_content = extract_meta_description(soup)
    if meta_content:
        candidates.append(("meta", "", meta_content))

    title = extract_title(soup)
    if not candidates:
        return "none", title, ""

    method, candidate_title, candidate_content = max(candidates, key=lambda item: len(item[2]))
    return method, candidate_title or title, candidate_content


def fetch_url(
    url: str,
    *,
    timeout: int = 20,
    max_content: int | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """
    Fetch and parse a webpage.

    Returns a dict with url, title, content, status, and extraction metadata.
    """
    header_variants: list[dict[str, str]] = []
    if headers:
        header_variants.append(dict(headers))
    else:
        header_variants.extend(dict(variant) for variant in FALLBACK_HEADER_VARIANTS)

    last_error: str | None = None
    response: requests.Response | None = None
    html_text = ""
    soup: BeautifulSoup | None = None
    method = "none"
    title = "No title found"
    content = ""

    for request_headers in header_variants:
        try:
            response = requests.get(
                url,
                headers=request_headers,
                timeout=timeout,
                allow_redirects=True,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            last_error = str(exc)
            continue

        html_text = decode_html(response)
        soup = BeautifulSoup(html_text, "html.parser")
        method, title, content = extract_page_content(html_text, soup)
        if content:
            break

    if response is None:
        return {
            "error": f"Failed to fetch URL: {last_error or 'unknown error'}",
            "url": url,
            "status": "error",
        }

    final_url = response.url

    if looks_like_markdown(content):
        content_format = "markdown"
    elif "<" in content and ">" in content:
        content = html_to_text(content)
        content_format = "text"
    else:
        content_format = "text"

    content = normalize_whitespace(content)
    if max_content is not None and len(content) > max_content:
        content = content[:max_content].rstrip() + "\n\n[... content truncated ...]"

    if not content:
        return {
            "url": final_url,
            "title": title,
            "content": "",
            "status": "empty",
            "method": method,
            "content_format": content_format,
            "error": "No readable content extracted",
        }

    return {
        "url": final_url,
        "title": title,
        "content": content,
        "status": "success",
        "method": method,
        "content_format": content_format,
        "content_length": len(content),
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Fetch a URL and extract readable page content.")
    parser.add_argument("url", nargs="?", help="Page URL to fetch")
    parser.add_argument("--max-content", type=int, default=None, help="Limit extracted content length")
    parser.add_argument("--json", action="store_true", help="Print full result as JSON")
    args = parser.parse_args()

    url = args.url or "https://hrl.boyuai.com/chapter/"
    result = fetch_url(url, max_content=args.max_content)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result.get("status") == "success":
        print(result["content"])
    else:
        print(result.get("error") or "Failed to extract content", file=sys.stderr)
        if result.get("content"):
            print(result["content"])
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
