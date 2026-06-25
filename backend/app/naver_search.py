from typing import Any

import httpx

from app.config import Settings
from app.text_utils import format_naver_date, strip_html


class NaverSearchApiError(RuntimeError):
    pass


NAVER_BLOG_SEARCH_URL = "https://openapi.naver.com/v1/search/blog.json"


async def search_blog_posts(
    query: str,
    display: int,
    sort: str,
    settings: Settings,
) -> list[dict[str, Any]]:
    settings.require_naver_credentials()
    params = {
        "query": query,
        "display": display,
        "start": 1,
        "sort": sort,
    }
    headers = {
        **settings.naver_headers,
        "User-Agent": settings.user_agent,
    }

    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout) as client:
            response = await client.get(NAVER_BLOG_SEARCH_URL, params=params, headers=headers)
    except httpx.TimeoutException as exc:
        raise NaverSearchApiError("NAVER Search Blog API request timed out.") from exc
    except httpx.HTTPError as exc:
        raise NaverSearchApiError(f"NAVER Search Blog API request failed: {exc}") from exc

    if response.status_code >= 400:
        message = _extract_error_message(response)
        raise NaverSearchApiError(
            f"NAVER Search Blog API returned {response.status_code}: {message}"
        )

    payload = response.json()
    items = payload.get("items", [])
    return [_normalize_item(item) for item in items]


def _extract_error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text[:300]
    return payload.get("errorMessage") or payload.get("message") or str(payload)


def _normalize_item(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": strip_html(item.get("title")),
        "description": strip_html(item.get("description")),
        "url": item.get("link") or "",
        "blogName": strip_html(item.get("bloggername")),
        "blogUrl": item.get("bloggerlink") or "",
        "postDate": format_naver_date(item.get("postdate")),
    }

