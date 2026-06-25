from typing import Literal

from pydantic import BaseModel, Field


SortOption = Literal["sim", "date"]
SourceOption = Literal["api", "web"]
ResponseSource = Literal["NAVER_SEARCH_BLOG_API", "NAVER_WEB_SEARCH"]


class BlogAnalyzeItem(BaseModel):
    rank: int
    title: str
    description: str
    url: str
    blogName: str
    blogUrl: str
    postDate: str | None = None
    blogId: str | None = None
    logNo: str | None = None
    mobileUrl: str | None = None
    blogTopic: str | None = None
    postCategory: str | None = None
    postTags: list[str] = Field(default_factory=list)
    photoCount: int | None = None
    textLength: int | None = None
    parseStatus: Literal["success", "failed"] = "success"
    errorMessage: str | None = None


class AnalyzeResponse(BaseModel):
    query: str
    collectedAt: str
    source: ResponseSource
    rankBasis: str
    sort: SortOption
    sortLabel: str
    display: int
    items: list[BlogAnalyzeItem]
