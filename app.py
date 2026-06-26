import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import streamlit as st


ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import MissingNaverCredentialsError
from app.excel_exporter import create_excel_bytes
from app.naver_search import NaverSearchApiError
from app.naver_web_search import NaverWebSearchError
from app.service import analyze_naver_blogs, response_to_table_rows
from app.text_utils import sanitize_filename


KST = timezone(timedelta(hours=9))
SORT_OPTIONS = {
    "관련도순": "sim",
    "최신순": "date",
}


st.set_page_config(
    page_title="블로그 상위글 분석기",
    page_icon="🔎",
    layout="wide",
)


def run_async(coro):
    return asyncio.run(coro)


def init_session_state() -> None:
    defaults = {
        "analysis_result": None,
        "result_df": None,
        "excel_bytes": None,
        "file_name": None,
        "last_query": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def build_download_file_name(query: str) -> str:
    date_text = datetime.now(KST).strftime("%Y%m%d")
    safe_query = sanitize_filename(query)
    return f"naver_blog_analysis_{safe_query}_{date_text}.xlsx"


def render_existing_result() -> None:
    result_df = st.session_state.get("result_df")
    excel_bytes = st.session_state.get("excel_bytes")
    file_name = st.session_state.get("file_name")
    analysis_result = st.session_state.get("analysis_result")

    if result_df is None:
        return

    if result_df.empty:
        st.info("검색 결과가 없습니다.")
        return

    st.subheader("분석 요약")
    success_count = int((result_df["수집상태"] == "success").sum()) if "수집상태" in result_df else 0
    failed_count = len(result_df) - success_count
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("수집 게시글", f"{len(result_df)}개")
    col2.metric("성공", f"{success_count}개")
    col3.metric("실패", f"{failed_count}개")
    col4.metric("정렬", analysis_result.sortLabel if analysis_result else "-")

    if analysis_result:
        st.caption(analysis_result.rankBasis)

    st.subheader("분석 결과")
    st.dataframe(result_df, use_container_width=True, hide_index=True)

    if excel_bytes and file_name:
        st.download_button(
            label="엑셀 다운로드",
            data=excel_bytes,
            file_name=file_name,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


def main() -> None:
    init_session_state()

    st.title("🔎 블로그 상위글 분석기")
    st.write(
        "네이버 블로그 검색어 기준 상위 20개 게시글의 카테고리, 블로그 주제, "
        "게시글 태그, 사진 수, 글자 수를 분석합니다."
    )
    st.info(
        "이 앱은 네이버 검색 포털의 블로그 탭 화면 기준 순서에 최대한 가깝게 수집합니다. "
        "본 분석 결과는 NAVER Search Blog API의 정확도순 결과를 기준으로 하며, "
        "실제 네이버 검색 화면의 노출 순서와 일부 다를 수 있습니다."
    )

    with st.form("analysis_form"):
        query = st.text_input(
            "검색어를 입력하세요",
            value=st.session_state.get("last_query") or "",
        )

        col1, col2 = st.columns([1, 1])
        with col1:
            display = st.number_input("분석 개수", min_value=1, max_value=20, value=20, step=1)
        with col2:
            sort_label = st.radio("정렬 방식", list(SORT_OPTIONS.keys()), horizontal=True)

        submitted = st.form_submit_button("분석 시작", type="primary")

    if submitted:
        query = query.strip()
        if not query:
            st.warning("검색어를 입력해 주세요.")
            render_existing_result()
            return

        progress_bar = st.progress(0)
        status_text = st.empty()

        def update_progress(percent: int, message: str) -> None:
            progress_bar.progress(percent)
            status_text.info(message)

        try:
            update_progress(0, "분석 준비 중입니다.")
            sort = SORT_OPTIONS[sort_label]
            response = run_async(
                analyze_naver_blogs(
                    query=query,
                    display=int(display),
                    sort=sort,
                    progress_callback=update_progress,
                )
            )

            if not response.items:
                st.session_state["analysis_result"] = response
                st.session_state["result_df"] = pd.DataFrame()
                st.session_state["excel_bytes"] = None
                st.session_state["file_name"] = None
                st.session_state["last_query"] = query
                st.info("검색 결과가 없습니다.")
                return

            update_progress(95, "결과 테이블을 생성하고 있습니다.")
            rows = response_to_table_rows(response)
            result_df = pd.DataFrame(rows)

            update_progress(98, "엑셀 다운로드 파일을 준비하고 있습니다.")
            file_name = build_download_file_name(query)
            excel_bytes = create_excel_bytes(rows, query)

            st.session_state["analysis_result"] = response
            st.session_state["result_df"] = result_df
            st.session_state["excel_bytes"] = excel_bytes
            st.session_state["file_name"] = file_name
            st.session_state["last_query"] = query

            update_progress(100, "분석이 완료되었습니다.")
            st.success("분석이 완료되었습니다.")

        except MissingNaverCredentialsError as exc:
            st.error(f"네이버 API 키 설정이 필요합니다. {exc}")
        except NaverSearchApiError as exc:
            st.error(f"네이버 API 호출에 실패했습니다. {exc}")
        except NaverWebSearchError as exc:
            st.error(f"네이버 웹 검색 결과 수집에 실패했습니다. {exc}")
        except Exception as exc:
            st.error(f"분석 중 오류가 발생했습니다. {exc}")

    render_existing_result()


if __name__ == "__main__":
    main()

