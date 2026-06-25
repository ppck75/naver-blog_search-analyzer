import asyncio
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, quote, unquote, urlparse

import httpx
from bs4 import BeautifulSoup, Tag

from app.config import Settings
from app.naver_blog_parser import extract_blog_identity
from app.text_utils import normalize_space, strip_html


class NaverWebSearchError(RuntimeError):
    pass


@dataclass
class WebSearchItem:
    title: str
    description: str
    url: str
    blogName: str
    blogUrl: str
    postDate: str | None = None


def build_naver_web_search_url(query: str, sort: str) -> str:
    sort_code = "dd" if sort == "date" else "r"
    return (
        "https://search.naver.com/search.naver"
        f"?ssc=tab.blog.all&sm=tab_jum&query={quote(query)}&nso=so:{sort_code},p:all"
    )


async def collect_web_search_posts(
    query: str,
    display: int,
    sort: str,
    settings: Settings,
    search_url: str | None = None,
) -> list[dict]:
    url = search_url or build_naver_web_search_url(query, sort)
    render_error: Exception | None = None
    try:
        html = await _fetch_rendered_search_html(url, display, settings)
        items = extract_web_search_items(html, display)
    except Exception as exc:
        render_error = exc
        items = []

    if not items:
        html = await _fetch_static_search_html(url, settings)
        items = extract_web_search_items(html, display)

    if not items:
        if render_error:
            raise NaverWebSearchError(
                f"No Naver blog post links were found in the web search page. "
                f"Playwright render error: {_safe_error(render_error)}"
            ) from render_error
        raise NaverWebSearchError("No Naver blog post links were found in the web search page.")

    return [
        {
            "title": item.title,
            "description": item.description,
            "url": item.url,
            "blogName": item.blogName,
            "blogUrl": item.blogUrl,
            "postDate": item.postDate,
        }
        for item in items[:display]
    ]


def extract_web_search_items(html: str, display: int) -> list[WebSearchItem]:
    soup = BeautifulSoup(html, "lxml")
    by_key: dict[tuple[str, str], WebSearchItem] = {}
    order: list[tuple[str, str]] = []

    for anchor in soup.select("a[href]"):
        href = _normalize_search_href(anchor.get("href"))
        identity = extract_blog_identity(href)
        if not identity.blogId or not identity.logNo:
            continue

        key = (identity.blogId, identity.logNo)
        text = _clean_search_text(anchor.get_text(" ", strip=True))
        context = _extract_context(anchor)

        if key not in by_key:
            item = WebSearchItem(
                title=text if _looks_like_title(text) else "",
                description="",
                url=identity.mobileUrl or href,
                blogName=context.get("blogName", ""),
                blogUrl=f"https://blog.naver.com/{identity.blogId}",
                postDate=context.get("postDate"),
            )
            by_key[key] = item
            order.append(key)
        else:
            item = by_key[key]

        if text:
            if not item.title and _looks_like_title(text):
                item.title = text
            elif text != item.title and len(text) > len(item.description):
                item.description = text

        if not item.blogName and context.get("blogName"):
            item.blogName = context["blogName"]
        if not item.postDate and context.get("postDate"):
            item.postDate = context["postDate"]

        if len(order) >= display and all(by_key[key].title for key in order[:display]):
            break

    return [by_key[key] for key in order[:display]]


async def _fetch_rendered_search_html(url: str, display: int, settings: Settings) -> str:
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise NaverWebSearchError(
            "Playwright is not installed. Run `pip install -r requirements.txt`."
        ) from exc

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page(
                locale="ko-KR",
                user_agent=(
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
                ),
                viewport={"width": 1365, "height": 1600},
            )
            await page.goto(url, wait_until="domcontentloaded", timeout=int(settings.request_timeout * 1000))
            await page.wait_for_timeout(1200)

            for _ in range(8):
                html = await page.content()
                if len(extract_web_search_items(html, display)) >= display:
                    return html
                await page.mouse.wheel(0, 1800)
                await page.wait_for_timeout(700)

            return await page.content()
        finally:
            await browser.close()


async def _fetch_static_search_html(url: str, settings: Settings) -> str:
    headers = {
        **settings.browser_headers,
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
        ),
    }
    async with httpx.AsyncClient(
        timeout=settings.request_timeout,
        headers=headers,
        follow_redirects=True,
    ) as client:
        response = await client.get(url)
        response.raise_for_status()
        return response.text


def _normalize_search_href(href: str | None) -> str:
    if not href:
        return ""
    href = unquote(href.strip())
    parsed = urlparse(href)
    query = parse_qs(parsed.query)
    for key in ("u", "url", "target"):
        value = query.get(key)
        if value and "blog.naver.com" in value[0]:
            return unquote(value[0])
    if "blog.naver.com" not in href:
        return ""
    return href.split("#")[0]


def _extract_context(anchor: Tag) -> dict[str, str | None]:
    container = _find_result_container(anchor)
    if not container:
        return {}

    text = normalize_space(container.get_text(" ", strip=True))
    return {
        "blogName": _extract_blog_name(container),
        "postDate": _extract_post_date(text),
    }


def _find_result_container(anchor: Tag) -> Tag | None:
    node: Tag | None = anchor
    best: Tag | None = None
    for _ in range(8):
        if node is None or not isinstance(node, Tag):
            break
        if len(node.select("a[href*='blog.naver.com']")) >= 2:
            best = node
        text_len = len(node.get_text(" ", strip=True))
        if best and text_len > 120:
            return best
        node = node.parent if isinstance(node.parent, Tag) else None
    return best


def _extract_blog_name(container: Tag) -> str:
    selectors = [
        "[class*='profile-info-title-text']",
        "[class*='profile'] [class*='title']",
        "a[href^='https://blog.naver.com/']:not([href*='/22'])",
    ]
    for selector in selectors:
        node = container.select_one(selector)
        if node:
            text = _clean_search_text(node.get_text(" ", strip=True))
            if text and len(text) <= 40:
                return text
    return ""


def _extract_post_date(text: str) -> str | None:
    match = re.search(r"(20\d{2})\.(\d{1,2})\.(\d{1,2})\.?", text)
    if match:
        return f"{match.group(1)}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"

    match = re.search(r"(\d+\s*(?:분|시간|일|주|개월|년)\s*전)", text)
    if match:
        return normalize_space(match.group(1))

    return None


def _clean_search_text(value: str | None) -> str:
    text = strip_html(value)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _looks_like_title(text: str) -> bool:
    if not text:
        return False
    if len(text) < 4:
        return False
    if re.fullmatch(r"\d+", text):
        return False
    if "blog.naver.com" in text:
        return False
    return True


def _safe_error(exc: Exception) -> str:
    message = str(exc) or exc.__class__.__name__
    return message[:500]
