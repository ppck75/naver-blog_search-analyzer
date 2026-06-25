# 블로그 상위글 분석기 백엔드

네이버 블로그 검색어 기준 상위 게시글을 NAVER Search Blog API로 조회하고, 각 네이버 블로그 글에서 공개 HTML에 노출된 블로그 주제, 글 카테고리, 게시글 태그, 사진 수, 글자 수를 수집하는 FastAPI 백엔드입니다.

이번 1차 구현은 백엔드 API만 포함합니다. React, Vite, Tailwind 등 프론트엔드는 포함하지 않습니다. Gemini, OpenAI, Claude 등 LLM 기반 분석도 사용하지 않습니다.

## 설치

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
```

Linux 서버에서 Chromium 실행 라이브러리가 없으면 아래 명령이 추가로 필요할 수 있습니다.

```bash
python -m playwright install-deps chromium
```

## 환경변수

`.env.example`을 참고해 `backend/.env` 파일을 생성합니다.

```env
NAVER_CLIENT_ID=your_naver_client_id
NAVER_CLIENT_SECRET=your_naver_client_secret
```

`.env`는 `.gitignore`에 포함되어 있으며 저장소에 올리면 안 됩니다.

## 실행

```bash
uvicorn app.main:app --reload
```

기본 주소는 `http://127.0.0.1:8000`입니다.

## API

### Health Check

```bash
curl "http://127.0.0.1:8000/health"
```

응답:

```json
{"status":"ok"}
```

### 분석 API

```bash
curl "http://127.0.0.1:8000/api/analyze?query=캘리그라피%20특강"
```

쿼리 파라미터:

- `query`: 검색어, 필수
- `display`: 반환 개수, 기본 20, 1~20
- `sort`: `sim` 또는 `date`, 기본 `sim`
  - `sim`: 관련도순
  - `date`: 최신순
- `source`: `api` 또는 `web`, 기본 `api`
  - `api`: NAVER Search Blog API 기준
  - `web`: 네이버 검색 포털 블로그 탭 화면 기준 링크를 수집한 뒤 상세 분석
- `searchUrl`: 선택값. `source=web`일 때 사용자가 네이버에서 직접 정렬한 검색 결과 URL을 넣으면 그 URL을 우선 사용

`source=api`의 `상위 20개`는 네이버 검색 화면의 개인화 순위가 아니라 NAVER Search Blog API의 정렬 기준 결과입니다. `sort=sim`은 정확도순, `sort=date`는 날짜순입니다.

`source=web`은 네이버 검색 포털의 블로그 탭 HTML/렌더링 결과에서 실제 노출 순서에 가까운 블로그 게시글 링크를 추출합니다. 단, 로그인 여부, 쿠키, 위치, 기기, 네이버 A/B 테스트, 검색 시점에 따라 사용자의 실제 브라우저 화면과 달라질 수 있습니다.

관련도순:

```bash
curl "http://127.0.0.1:8000/api/analyze?query=캘리그라피%20특강&sort=sim"
```

최신순:

```bash
curl "http://127.0.0.1:8000/api/analyze?query=캘리그라피%20특강&sort=date"
```

네이버 웹 검색 화면 기준:

```bash
curl "http://127.0.0.1:8000/api/analyze?query=캘리그라피%20특강&source=web&sort=sim"
curl "http://127.0.0.1:8000/api/analyze?query=캘리그라피%20특강&source=web&sort=date"
```

사용자가 네이버에서 직접 검색/정렬한 URL 기준:

```bash
curl "http://127.0.0.1:8000/api/analyze?query=캘리그라피%20특강&source=web&searchUrl=네이버검색결과URL"
```

### XLSX 다운로드 API

```bash
curl -o result_sim.xlsx "http://127.0.0.1:8000/api/export?query=캘리그라피%20특강&sort=sim"
curl -o result_date.xlsx "http://127.0.0.1:8000/api/export?query=캘리그라피%20특강&sort=date"
curl -o result_web_sim.xlsx "http://127.0.0.1:8000/api/export?query=캘리그라피%20특강&source=web&sort=sim"
curl -o result_web_date.xlsx "http://127.0.0.1:8000/api/export?query=캘리그라피%20특강&source=web&sort=date"
```

엑셀에는 순위, 제목, 블로그명, 작성일, 블로그 주제, 블로그 내 카테고리, 게시글 태그, 사진수, 글자수, 게시글 URL, 요약문, 수집상태, 실패사유가 포함됩니다.

## 수집 항목

- 순위
- 제목
- 블로그명
- 게시글 URL
- 작성일
- 요약문
- 모바일 게시글 URL
- 블로그 주제
- 블로그 내 카테고리
- 게시글 태그
- 사진 수
- 글자 수
- 수집 상태
- 수집 실패 사유

## 게시글 태그 수집 방식

`postTags`는 제목이나 본문에서 임의 추출한 키워드가 아닙니다. 모바일 네이버 블로그 게시글 HTML에서 태그 링크, `tagName` 파라미터, 태그 영역으로 보이는 컨테이너를 찾아 작성자가 실제로 붙인 태그만 수집합니다.

태그 저장 규칙:

- `#` 제거
- 앞뒤 공백 제거
- 빈 문자열 제거
- 중복 제거
- 태그가 없거나 찾지 못하면 `[]` 반환

## 주의사항

- 네이버 블로그 HTML 구조가 바뀌면 블로그 주제, 카테고리, 태그, 사진 수, 글자 수 일부가 `null` 또는 `[]`로 반환될 수 있습니다.
- 개별 글 파싱 실패는 전체 분석 실패로 처리하지 않습니다. 해당 item의 `parseStatus`를 `failed`로 두고 `errorMessage`에 실패 사유를 넣습니다.
- 사진 수는 본문 영역의 이미지 수에 가깝게 계산하며, 프로필 이미지, 아이콘, 광고 이미지는 가능한 범위에서 제외합니다.
- 블로그 주제와 카테고리는 LLM으로 추론하지 않고 공개 HTML에서 발견한 값만 반환합니다.
- `source=web`은 네이버 검색 포털 화면 구조에 의존하므로 DOM 변경 시 selector 보강이 필요할 수 있습니다.
- 현재 구현은 Playwright 렌더링을 먼저 시도하고, 브라우저 실행 환경이 준비되지 않았거나 렌더링 결과가 비어 있으면 정적 HTML 파싱으로 fallback합니다.
