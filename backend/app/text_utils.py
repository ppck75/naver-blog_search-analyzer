import html
import re
from urllib.parse import unquote

from bs4 import BeautifulSoup


def strip_html(value: str | None) -> str:
    if not value:
        return ""
    text = BeautifulSoup(value, "lxml").get_text(" ")
    return normalize_space(html.unescape(text))


def normalize_space(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def format_naver_date(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    if re.fullmatch(r"\d{8}", value):
        return f"{value[:4]}-{value[4:6]}-{value[6:]}"
    return value or None


def clean_tag(value: str | None) -> str | None:
    if not value:
        return None
    value = unquote(value)
    value = normalize_space(value).lstrip("#").strip()
    if not value:
        return None
    if value.lower() in {"tag", "tags", "태그", "관련태그"}:
        return None
    return value


def unique_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        normalized = value.strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result


def safe_filename(value: str, fallback: str = "naver_blog_analysis") -> str:
    cleaned = normalize_space(value).replace(" ", "_")
    cleaned = re.sub(r"[\\/:*?\"<>|]+", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip("._")
    return cleaned[:80] or fallback


def sanitize_filename(text: str) -> str:
    cleaned = normalize_space(text).replace(" ", "_")
    cleaned = re.sub(r"[\\/:*?\"<>|]+", "", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip("._")
    return cleaned[:80] or "query"
