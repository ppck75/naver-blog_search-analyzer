from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from app.schemas import AnalyzeResponse


HEADERS = [
    "순위",
    "제목",
    "블로그명",
    "작성일",
    "블로그 주제",
    "블로그 내 카테고리",
    "게시글 태그",
    "사진수",
    "글자수",
    "게시글 URL",
    "요약문",
    "수집상태",
    "실패사유",
]


def build_xlsx(response: AnalyzeResponse) -> BytesIO:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Naver Blog Analysis"
    sheet.append(HEADERS)

    header_fill = PatternFill("solid", fgColor="D9EAF7")
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill

    for item in response.items:
        sheet.append(
            [
                item.rank,
                item.title,
                item.blogName,
                item.postDate,
                item.blogTopic,
                item.postCategory,
                ", ".join(item.postTags),
                item.photoCount,
                item.textLength,
                item.url,
                item.description,
                item.parseStatus,
                item.errorMessage,
            ]
        )

    _adjust_column_widths(sheet)

    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return stream


def create_excel_bytes(items: list[dict], query: str) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Naver Blog Analysis"
    sheet.append(HEADERS)

    header_fill = PatternFill("solid", fgColor="D9EAF7")
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill

    for item in items:
        sheet.append(
            [
                item.get("순위"),
                item.get("제목"),
                item.get("블로그명"),
                item.get("작성일"),
                item.get("블로그 주제"),
                item.get("블로그 내 카테고리"),
                item.get("게시글 태그"),
                item.get("사진수"),
                item.get("글자수"),
                item.get("게시글 URL"),
                item.get("요약문"),
                item.get("수집상태"),
                item.get("실패사유"),
            ]
        )

    _adjust_column_widths(sheet)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _adjust_column_widths(sheet) -> None:
    max_widths = {
        "A": 8,
        "B": 40,
        "C": 24,
        "D": 14,
        "E": 18,
        "F": 22,
        "G": 36,
        "H": 10,
        "I": 10,
        "J": 48,
        "K": 48,
        "L": 12,
        "M": 36,
    }
    for index, _ in enumerate(HEADERS, start=1):
        letter = get_column_letter(index)
        sheet.column_dimensions[letter].width = max_widths.get(letter, 16)
