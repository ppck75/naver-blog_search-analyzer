import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


class MissingNaverCredentialsError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    naver_client_id: str | None
    naver_client_secret: str | None
    request_timeout: float = 10.0
    parser_concurrency: int = 5
    user_agent: str = "Mozilla/5.0 (compatible; NaverBlogAnalyzer/1.0)"

    @property
    def naver_headers(self) -> dict[str, str]:
        self.require_naver_credentials()
        return {
            "X-Naver-Client-Id": self.naver_client_id or "",
            "X-Naver-Client-Secret": self.naver_client_secret or "",
        }

    @property
    def browser_headers(self) -> dict[str, str]:
        return {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.6,en;q=0.5",
        }

    def require_naver_credentials(self) -> None:
        if not self.naver_client_id or not self.naver_client_secret:
            raise MissingNaverCredentialsError(
                "NAVER_CLIENT_ID and NAVER_CLIENT_SECRET must be set in .env."
            )


def get_settings() -> Settings:
    client_id, client_secret = get_naver_credentials(required=False)
    return Settings(
        naver_client_id=client_id,
        naver_client_secret=client_secret,
    )


def get_naver_credentials(required: bool = True) -> tuple[str | None, str | None]:
    client_id = None
    client_secret = None

    try:
        import streamlit as st

        client_id = st.secrets.get("NAVER_CLIENT_ID")
        client_secret = st.secrets.get("NAVER_CLIENT_SECRET")
    except Exception:
        client_id = None
        client_secret = None

    if not client_id or not client_secret:
        load_dotenv()
        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
        client_id = os.getenv("NAVER_CLIENT_ID")
        client_secret = os.getenv("NAVER_CLIENT_SECRET")

    if required and (not client_id or not client_secret):
        raise MissingNaverCredentialsError(
            "NAVER_CLIENT_ID 또는 NAVER_CLIENT_SECRET이 설정되지 않았습니다."
        )

    return client_id, client_secret


settings = get_settings()
