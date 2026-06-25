import asyncio
from datetime import datetime, timedelta, timezone

import httpx

from app.config import settings
from app.naver_blog_parser import extract_blog_identity, parse_blog_post
from app.naver_search import search_blog_posts
from app.naver_web_search import collect_web_search_posts
from app.schemas import AnalyzeResponse, BlogAnalyzeItem


KST = timezone(timedelta(hours=9))


SORT_LABELS = {
    "sim": "관련도순",
    "date": "최신순",
}


SOURCE_LABELS = {
    "api": "NAVER_SEARCH_BLOG_API",
    "web": "NAVER_WEB_SEARCH",
}


async def analyze(
    query: str,
    display: int = 20,
    sort: str = "sim",
    source: str = "api",
    search_url: str | None = None,
    progress_callback=None,
) -> AnalyzeResponse:
    _emit_progress(progress_callback, 0, "분석 준비 중입니다.")
    if source == "web":
        _emit_progress(progress_callback, 10, "네이버 웹 검색 결과를 수집하고 있습니다.")
        search_items = await collect_web_search_posts(
            query=query,
            display=display,
            sort=sort,
            settings=settings,
            search_url=search_url,
        )
        rank_basis = (
            f"Naver web search rendered page order sort={sort}({SORT_LABELS.get(sort, sort)}) 기준. "
            "사용자 로그인, 쿠키, 위치, 기기, A/B 테스트에 따라 실제 브라우저 화면과 다를 수 있음"
        )
    else:
        _emit_progress(progress_callback, 10, "네이버 검색 API를 호출하고 있습니다.")
        search_items = await search_blog_posts(query=query, display=display, sort=sort, settings=settings)
        rank_basis = f"NAVER Search Blog API sort={sort}({SORT_LABELS.get(sort, sort)}) 기준"

    _emit_progress(progress_callback, 20, f"검색 결과 {len(search_items)}개를 정리했습니다.")
    semaphore = asyncio.Semaphore(settings.parser_concurrency)

    async with httpx.AsyncClient(
        timeout=settings.request_timeout,
        headers=settings.browser_headers,
        follow_redirects=True,
    ) as client:
        items = []
        total = len(search_items)
        for rank, item in enumerate(search_items, start=1):
            _emit_progress(progress_callback, _detail_percent(rank - 1, total), f"{rank}/{total}번째 게시글을 분석하고 있습니다.")
            analyzed_item = await _build_item(rank, item, client, semaphore)
            items.append(analyzed_item)
            _emit_progress(progress_callback, _detail_percent(rank, total), f"{rank}/{total}번째 게시글 분석을 완료했습니다.")

    _emit_progress(progress_callback, 95, "결과 테이블을 생성하고 있습니다.")
    return AnalyzeResponse(
        query=query,
        collectedAt=datetime.now(KST).isoformat(timespec="seconds"),
        source=SOURCE_LABELS.get(source, "NAVER_SEARCH_BLOG_API"),
        rankBasis=rank_basis,
        sort=sort,
        sortLabel=SORT_LABELS.get(sort, sort),
        display=display,
        items=items,
    )


async def analyze_naver_blogs(
    query: str,
    display: int = 20,
    sort: str = "sim",
    progress_callback=None,
) -> AnalyzeResponse:
    response = await analyze(
        query=query,
        display=display,
        sort=sort,
        source="web",
        progress_callback=progress_callback,
    )
    _emit_progress(progress_callback, 100, "분석이 완료되었습니다.")
    return response


async def _build_item(
    rank: int,
    item: dict,
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
) -> BlogAnalyzeItem:
    identity = extract_blog_identity(item.get("url"))

    async with semaphore:
        parsed = await parse_blog_post(
            client=client,
            url=item.get("url") or "",
            blog_id=identity.blogId,
            log_no=identity.logNo,
        )

    return BlogAnalyzeItem(
        rank=rank,
        title=item.get("title") or "",
        description=item.get("description") or parsed.postSummary or "",
        url=item.get("url") or "",
        blogName=parsed.blogName or item.get("blogName") or "",
        blogUrl=item.get("blogUrl") or "",
        postDate=parsed.postDate or item.get("postDate"),
        blogId=identity.blogId,
        logNo=identity.logNo,
        mobileUrl=identity.mobileUrl,
        blogTopic=parsed.blogTopic,
        postCategory=parsed.postCategory,
        postTags=parsed.postTags,
        photoCount=parsed.photoCount,
        textLength=parsed.textLength,
        parseStatus=parsed.parseStatus,
        errorMessage=parsed.errorMessage,
    )


def response_to_table_rows(response: AnalyzeResponse) -> list[dict]:
    return [
        {
            "순위": item.rank,
            "제목": item.title,
            "블로그명": item.blogName,
            "작성일": item.postDate,
            "블로그 주제": item.blogTopic,
            "블로그 내 카테고리": item.postCategory,
            "게시글 태그": ", ".join(item.postTags),
            "사진수": item.photoCount,
            "글자수": item.textLength,
            "게시글 URL": item.url,
            "요약문": item.description,
            "수집상태": item.parseStatus,
            "실패사유": item.errorMessage,
        }
        for item in response.items
    ]


def _emit_progress(progress_callback, percent: int, message: str) -> None:
    if progress_callback:
        progress_callback(max(0, min(100, percent)), message)


def _detail_percent(completed_count: int, total_count: int) -> int:
    if total_count <= 0:
        return 90
    return 20 + int((completed_count / total_count) * 70)
