import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, quote, unquote, urlparse

import httpx
from bs4 import BeautifulSoup, Tag

from app.text_utils import clean_tag, normalize_space, unique_preserve_order


KST = timezone(timedelta(hours=9))


NAVER_BLOG_TOPICS = [
    "교육·학문",
    "취미",
    "일상·생각",
    "비즈니스·경제",
    "문화·예술",
    "맛집",
    "IT·컴퓨터",
    "건강·의학",
    "여행",
    "패션·미용",
    "육아·결혼",
    "요리·레시피",
    "스포츠",
    "자동차",
    "게임",
    "만화·애니",
    "방송",
    "문학·책",
    "영화",
    "공연·전시",
    "원예·재배",
    "반려동물",
    "좋은글·이미지",
]


@dataclass
class BlogIdentity:
    blogId: str | None = None
    logNo: str | None = None
    mobileUrl: str | None = None


@dataclass
class BlogParseResult:
    blogName: str | None = None
    postDate: str | None = None
    postSummary: str | None = None
    blogTopic: str | None = None
    postCategory: str | None = None
    postTags: list[str] = field(default_factory=list)
    photoCount: int | None = None
    textLength: int | None = None
    parseStatus: str = "success"
    errorMessage: str | None = None


def extract_blog_identity(url: str | None) -> BlogIdentity:
    if not url:
        return BlogIdentity()

    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    blog_id = _first(query.get("blogId"))
    log_no = _first(query.get("logNo"))

    parts = [unquote(part) for part in parsed.path.split("/") if part]
    if not blog_id or not log_no:
        if len(parts) >= 2 and parts[0] not in {"PostView.naver", "PostList.naver"}:
            if re.fullmatch(r"\d{5,}", parts[1]):
                blog_id = blog_id or parts[0]
                log_no = log_no or parts[1]

    if not blog_id or not log_no:
        match = re.search(r"blog\.naver\.com/([^/?#]+)/(\d{5,})", url)
        if match:
            blog_id = blog_id or unquote(match.group(1))
            log_no = log_no or match.group(2)

    mobile_url = build_mobile_url(blog_id, log_no) if blog_id and log_no else None
    return BlogIdentity(blogId=blog_id, logNo=log_no, mobileUrl=mobile_url)


def build_mobile_url(blog_id: str, log_no: str) -> str:
    return f"https://m.blog.naver.com/{quote(blog_id)}/{quote(log_no)}"


async def parse_blog_post(
    client: httpx.AsyncClient,
    url: str,
    blog_id: str | None = None,
    log_no: str | None = None,
) -> BlogParseResult:
    identity = extract_blog_identity(url)
    blog_id = blog_id or identity.blogId
    log_no = log_no or identity.logNo

    if not blog_id or not log_no:
        return BlogParseResult(
            parseStatus="failed",
            errorMessage="blogId/logNo could not be extracted from URL.",
        )

    post_url = build_mobile_url(blog_id, log_no)
    try:
        post_html = await _fetch_text(client, post_url)
    except Exception as exc:
        return BlogParseResult(parseStatus="failed", errorMessage=_safe_error(exc))

    soup = BeautifulSoup(post_html, "lxml")
    content = _find_post_content(soup)

    result = BlogParseResult(
        blogName=extract_blog_name(soup, post_html),
        postDate=extract_post_date(soup, post_html),
        postSummary=extract_post_summary(content),
        blogTopic=None,
        postCategory=extract_post_category(soup, post_html),
        postTags=extract_post_tags(soup, post_html),
        photoCount=count_post_images(content),
        textLength=count_post_text(content),
        parseStatus="success",
    )

    try:
        result.blogTopic = await extract_blog_topic(client, blog_id)
    except Exception:
        result.blogTopic = None

    return result


def extract_blog_name(soup: BeautifulSoup, html: str) -> str | None:
    regex_patterns = [
        r'blogName="([^"]+)"',
        r'"blogName"\s*:\s*"([^"]+)"',
        r"'blogName'\s*:\s*'([^']+)'",
    ]
    for pattern in regex_patterns:
        match = re.search(pattern, html)
        if match:
            name = normalize_space(_decode_jsonish(match.group(1)))
            if name:
                return name

    node = soup.select_one(".blog_name, .blog_title, .ell")
    if node:
        name = normalize_space(node.get_text(" ", strip=True))
        if name:
            return name
    return None


def extract_post_date(soup: BeautifulSoup, html: str) -> str | None:
    timestamp_patterns = [
        r'addDate="(\d{12,14})"',
        r"postWriteDate\s*=\s*'(\d{12,14})'",
        r"postWriteDate\s*:\s*'(\d{12,14})'",
        r'"postWriteDate"\s*:\s*"(\d{12,14})"',
    ]
    for pattern in timestamp_patterns:
        match = re.search(pattern, html)
        if match:
            return _date_from_millis(match.group(1))

    date_selectors = [".blog_date", ".se_publishDate", ".date", ".post_date"]
    for selector in date_selectors:
        node = soup.select_one(selector)
        if not node:
            continue
        text = normalize_space(node.get_text(" ", strip=True))
        absolute = _date_from_text(text)
        if absolute:
            return absolute
        if text:
            return text
    return None


async def extract_blog_topic(client: httpx.AsyncClient, blog_id: str) -> str | None:
    candidates = [
        f"https://m.blog.naver.com/{quote(blog_id)}",
        f"https://m.blog.naver.com/PostList.naver?blogId={quote(blog_id)}",
        f"https://blog.naver.com/{quote(blog_id)}",
    ]

    for url in candidates:
        try:
            html = await _fetch_text(client, url)
        except Exception:
            continue
        topic = _extract_topic_from_html(html)
        if topic:
            return topic
    return None


def extract_post_category(soup: BeautifulSoup, html: str) -> str | None:
    regex_patterns = [
        r'"categoryName"\s*:\s*"([^"]+)"',
        r"'categoryName'\s*:\s*'([^']+)'",
        r'"postCategoryName"\s*:\s*"([^"]+)"',
    ]
    for pattern in regex_patterns:
        match = re.search(pattern, html)
        if match:
            candidate = _clean_category(match.group(1))
            if candidate:
                return candidate

    selectors = [
        ".se-title-category",
        ".se_title_category",
        ".blog2_series a",
        ".wrap_category a",
        ".post_category a",
        ".post_category",
        ".category_name",
        ".category a",
        "a[href*='categoryNo=']",
        "a[href*='parentCategoryNo=']",
    ]
    for selector in selectors:
        for node in soup.select(selector):
            candidate = _clean_category(node.get_text(" ", strip=True))
            if candidate:
                return candidate
    return None


def extract_post_tags(soup: BeautifulSoup, html: str | None = None) -> list[str]:
    tags: list[str] = []

    if html:
        script_patterns = [
            r"var\s+gsTagName\s*=\s*\"([^\"]*)\"",
            r"var\s+gsTagName\s*=\s*'([^']*)'",
            r'"tagNames"\s*:\s*"([^"]*)"',
            r"'tagNames'\s*:\s*'([^']*)'",
        ]
        for pattern in script_patterns:
            for match in re.finditer(pattern, html):
                tags.extend(_tags_from_csv(match.group(1)))

    for link in soup.select("a[href*='tagName='], a[href*='/tag/']"):
        href = link.get("href") or ""
        query_tag = _tag_from_href(href)
        if query_tag:
            tags.append(query_tag)
        text_tag = clean_tag(link.get_text(" ", strip=True))
        if text_tag and (link.get_text(strip=True).startswith("#") or "tag" in href.lower()):
            tags.append(text_tag)

    container_selectors = [
        ".post_tag",
        ".wrap_tag",
        ".tag_area",
        ".tag_list",
        ".se_tag",
        "div[class*='tag']",
        "section[class*='tag']",
        "ul[class*='tag']",
    ]
    for selector in container_selectors:
        for container in soup.select(selector):
            for node in container.select("a, span, em"):
                text = node.get_text(" ", strip=True)
                if "#" in text or _looks_like_tag_node(node):
                    tag = clean_tag(text)
                    if tag:
                        tags.append(tag)

    return unique_preserve_order(tags)


def count_post_images(content: Tag | BeautifulSoup | None) -> int | None:
    if content is None:
        return None

    sources: list[str] = []
    for img in content.select("img"):
        src = img.get("src") or img.get("data-src") or img.get("data-lazy-src") or ""
        src = src.strip()
        if not src or _is_non_content_image(src, img):
            continue
        sources.append(src.split("?")[0])
    return len(unique_preserve_order(sources))


def count_post_text(content: Tag | BeautifulSoup | None) -> int | None:
    if content is None:
        return None

    clone = BeautifulSoup(str(content), "lxml")
    for node in clone.select("script, style, noscript, svg, .post_tag, .wrap_tag, .tag_area"):
        node.decompose()
    text = normalize_space(clone.get_text(" ", strip=True))
    return len(text) if text else None


def extract_post_summary(content: Tag | BeautifulSoup | None, max_length: int = 220) -> str | None:
    if content is None:
        return None

    clone = BeautifulSoup(str(content), "lxml")
    for node in clone.select(
        "script, style, noscript, svg, .post_tag, .wrap_tag, .tag_area, "
        ".se-module-oglink, .se-oglink, iframe"
    ):
        node.decompose()

    text = normalize_space(clone.get_text(" ", strip=True))
    if not text:
        return None
    return text[:max_length]


def _extract_topic_from_html(html: str) -> str | None:
    soup = BeautifulSoup(html, "lxml")

    regex_patterns = [
        r'"blogDirectoryName"\s*:\s*"([^"]+)"',
        r'"blogCategoryName"\s*:\s*"([^"]+)"',
        r'"directoryName"\s*:\s*"([^"]+)"',
    ]
    for pattern in regex_patterns:
        match = re.search(pattern, html)
        if match:
            topic = _clean_topic(match.group(1))
            if topic:
                return topic

    selectors = [
        ".blog_category",
        ".blog_theme",
        "[class*='blogDirectory']",
        "[class*='blogTheme']",
    ]
    for selector in selectors:
        for node in soup.select(selector):
            text = node.get_text(" ", strip=True)
            topic = _clean_topic(text)
            if topic:
                return topic

    return None


def _clean_topic(value: str | None) -> str | None:
    if not value:
        return None
    text = _decode_jsonish(value)
    if text.lower() in {"null", "none", "undefined"}:
        return None
    if len(text) > 40:
        return None
    return text


def _clean_category(value: str | None) -> str | None:
    if not value:
        return None
    text = normalize_space(_decode_jsonish(value)).strip()
    if not text:
        return None
    rejects = ["카테고리 이동", "전체보기", "목록", "이전", "다음", "본문 기타 기능"]
    if any(reject in text for reject in rejects):
        return None
    if len(text) > 50:
        return None
    return text


def _find_post_content(soup: BeautifulSoup) -> Tag | BeautifulSoup | None:
    selectors = [
        "#postViewArea",
        ".se-main-container",
        ".se_component_wrap",
        ".post_ct",
        ".post_view",
        ".se_doc_viewer",
        ".blog_post",
        "article",
    ]
    for selector in selectors:
        node = soup.select_one(selector)
        if node:
            return node
    return soup.body or soup


async def _fetch_text(client: httpx.AsyncClient, url: str) -> str:
    response = await client.get(url)
    response.raise_for_status()
    return response.text


def _safe_error(exc: Exception) -> str:
    message = str(exc)
    return message[:300] if message else exc.__class__.__name__


def _first(values: list[str] | None) -> str | None:
    return values[0] if values else None


def _tag_from_href(href: str) -> str | None:
    parsed = urlparse(href)
    query = parse_qs(parsed.query)
    tag = _first(query.get("tagName")) or _first(query.get("tag"))
    if tag:
        return clean_tag(tag)
    parts = [part for part in parsed.path.split("/") if part]
    if "tag" in parts and parts[-1] != "tag":
        return clean_tag(parts[-1])
    return None


def _tags_from_csv(value: str | None) -> list[str]:
    if not value:
        return []
    decoded = _decode_jsonish(value)
    tags: list[str] = []
    for part in decoded.split(","):
        tag = clean_tag(part)
        if tag:
            tags.append(tag)
    return tags


def _looks_like_tag_node(node: Tag) -> bool:
    class_text = " ".join(node.get("class") or []).lower()
    href = (node.get("href") or "").lower()
    return "tag" in class_text or "tag" in href


def _is_non_content_image(src: str, img: Tag) -> bool:
    lowered = src.lower()
    class_text = " ".join(img.get("class") or []).lower()
    reject_tokens = [
        "profile",
        "emoji",
        "emoticon",
        "sticker",
        "icon",
        "banner",
        "adpost",
        "splugin",
        "btn_",
    ]
    return any(token in lowered or token in class_text for token in reject_tokens)


def _decode_jsonish(value: str) -> str:
    value = normalize_space(value)
    try:
        return normalize_space(json.loads(f'"{value}"'))
    except Exception:
        return value


def _date_from_millis(value: str) -> str | None:
    try:
        timestamp = int(value) / 1000
        return datetime.fromtimestamp(timestamp, KST).date().isoformat()
    except Exception:
        return None


def _date_from_text(value: str) -> str | None:
    match = re.search(r"(20\d{2})[.\-/년]\s*(\d{1,2})[.\-/월]\s*(\d{1,2})", value)
    if not match:
        return None
    return f"{match.group(1)}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"
