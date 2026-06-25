from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.config import MissingNaverCredentialsError
from app.excel_exporter import build_xlsx
from app.naver_search import NaverSearchApiError
from app.naver_web_search import NaverWebSearchError
from app.schemas import AnalyzeResponse, SortOption, SourceOption
from app.service import analyze
from app.text_utils import safe_filename


app = FastAPI(title="Naver Blog Search Analyzer", version="0.1.0")

# 배포 시에는 실제 프론트엔드 도메인으로 제한해야 한다.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/analyze", response_model=AnalyzeResponse)
async def analyze_api(
    query: str = Query(..., min_length=1),
    display: int = Query(20, ge=1, le=20),
    sort: SortOption = Query("sim"),
    source: SourceOption = Query("api"),
    searchUrl: str | None = Query(None),
) -> AnalyzeResponse:
    try:
        return await analyze(
            query=query,
            display=display,
            sort=sort,
            source=source,
            search_url=searchUrl,
        )
    except MissingNaverCredentialsError as exc:
        raise HTTPException(
            status_code=500,
            detail="NAVER_CLIENT_ID 또는 NAVER_CLIENT_SECRET 환경변수가 설정되지 않았습니다.",
        ) from exc
    except NaverSearchApiError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except NaverWebSearchError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/export")
async def export_api(
    query: str = Query(..., min_length=1),
    display: int = Query(20, ge=1, le=20),
    sort: SortOption = Query("sim"),
    source: SourceOption = Query("api"),
    searchUrl: str | None = Query(None),
) -> StreamingResponse:
    try:
        response = await analyze(
            query=query,
            display=display,
            sort=sort,
            source=source,
            search_url=searchUrl,
        )
    except MissingNaverCredentialsError as exc:
        raise HTTPException(
            status_code=500,
            detail="NAVER_CLIENT_ID 또는 NAVER_CLIENT_SECRET 환경변수가 설정되지 않았습니다.",
        ) from exc
    except NaverSearchApiError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except NaverWebSearchError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    stream = build_xlsx(response)
    filename = f"naver_blog_analysis_{safe_filename(query)}_{source}_{sort}.xlsx"
    encoded_filename = quote(filename)
    headers = {
        "Content-Disposition": (
            f"attachment; filename=\"naver_blog_analysis.xlsx\"; filename*=UTF-8''{encoded_filename}"
        )
    }
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers,
    )
