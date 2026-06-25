# 블로그 상위글 분석기

네이버 블로그 검색어 기준 상위 20개 게시글을 수집하고, 각 글의 블로그 주제, 블로그 내 카테고리, 게시글 태그, 사진 수, 글자 수를 분석하는 Streamlit 앱입니다.

이 프로젝트는 Streamlit Community Cloud 배포를 기준으로 구성되어 있으며, 실행 진입점은 루트의 `app.py`입니다.

## 주요 기능

- 검색어 입력
- 관련도순 또는 최신순 선택
- 네이버 검색 포털 블로그 탭 화면 기준 상위 게시글 수집
- 게시글 상세 페이지에서 카테고리, 태그, 사진 수, 글자 수 수집
- 진행률 게이지와 현재 작업 단계 표시
- 결과 테이블 표시
- XLSX 다운로드

## 설치

```bash
pip install -r requirements.txt
```

Playwright 렌더링 수집을 사용하려면 로컬 또는 서버에서 아래 명령을 추가로 실행합니다.

```bash
python -m playwright install chromium
```

Linux 서버에서 Chromium 실행 라이브러리가 부족하면 아래 명령도 필요할 수 있습니다.

```bash
python -m playwright install-deps chromium
```

브라우저 실행 환경이 준비되지 않은 경우 앱은 정적 HTML 파싱으로 fallback합니다.

## 네이버 API 키 설정

Streamlit Community Cloud에서는 앱 설정의 Secrets에 아래 값을 등록합니다.

```toml
NAVER_CLIENT_ID="your_naver_client_id"
NAVER_CLIENT_SECRET="your_naver_client_secret"
```

로컬에서는 `.streamlit/secrets.toml` 또는 `backend/.env`를 사용할 수 있습니다.

`.streamlit/secrets.toml` 예시:

```toml
NAVER_CLIENT_ID="your_naver_client_id"
NAVER_CLIENT_SECRET="your_naver_client_secret"
```

`.streamlit/secrets.toml`과 `.env`는 GitHub에 올리면 안 됩니다.

## 로컬 실행

```bash
streamlit run app.py
```

## Streamlit Community Cloud 배포

1. GitHub 저장소에 프로젝트를 push합니다.
2. Streamlit Community Cloud에서 새 앱을 생성합니다.
3. Main file path를 `app.py`로 설정합니다.
4. Secrets에 `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`을 등록합니다.
5. 배포를 실행합니다.

## 주의사항

본 앱은 네이버 검색 포털의 블로그 탭 화면 기준 순서에 최대한 가깝게 수집합니다. 다만 로그인 여부, 쿠키, 위치, 기기, 네이버 A/B 테스트, 검색 시점에 따라 사용자의 실제 브라우저 화면과 일부 다를 수 있습니다.

본 분석 결과는 NAVER Search Blog API의 정확도순 결과를 기준으로 하며, 실제 네이버 검색 화면의 노출 순서와 일부 다를 수 있습니다.

게시글 태그는 제목이나 본문에서 임의 추론하지 않고, 네이버 블로그 HTML에 작성자가 실제 설정한 태그로 노출되는 값만 수집합니다.
