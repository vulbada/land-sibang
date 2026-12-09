"""Application configuration and workspace directory management."""
from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

# Project root: e:\99.AI\12.Anti_조경 공사 시방서
ROOT_DIR: Path = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")

# Default required workspace directories
DEFAULT_REFERENCE_DIR: Path = ROOT_DIR / "참고 시방서"
DEFAULT_PROJECT_DOCS_DIR: Path = ROOT_DIR / "공사 도서"
DEFAULT_STYLE_TEMPLATE_DIR: Path = ROOT_DIR / "양식 시방서"
DEFAULT_SPECIAL_SOURCE_DIR: Path = ROOT_DIR / "특기 시방 원문자료"
TEMPLATES_DIR: Path = ROOT_DIR / "templates"
OUTPUT_DIR: Path = ROOT_DIR / "output"
OUTPUT_CHAPTERS_DIR: Path = OUTPUT_DIR / "chapters"
OUTPUT_SPECIAL_DIR: Path = OUTPUT_DIR / "special"
OUTPUT_COVER_DIR: Path = OUTPUT_DIR / "cover"
OUTPUT_FINAL_DIR: Path = OUTPUT_DIR / "final"
DATA_DIR: Path = ROOT_DIR / "data"
ASSETS_DIR: Path = DATA_DIR / "assets"
DB_PATH: Path = DATA_DIR / "landscape_spec.db"

BASE_HWPX_TEMPLATE: Path = TEMPLATES_DIR / "base_spec.hwpx"
BASE_DOCX_TEMPLATE: Path = TEMPLATES_DIR / "base_spec.docx"

# Supported extensions by folder category
REFERENCE_EXTENSIONS = {".hwpx", ".hwp", ".pdf", ".docx", ".txt", ".md"}
PROJECT_DOC_EXTENSIONS = {".hwpx", ".hwp", ".pdf", ".docx", ".xlsx", ".xls", ".csv", ".txt", ".md"}
STYLE_TEMPLATE_EXTENSIONS = {".hwpx", ".hwp", ".pdf", ".docx", ".txt", ".md"}
SPECIAL_SOURCE_EXTENSIONS = {".hwpx", ".hwp", ".pdf", ".docx", ".xlsx", ".xls", ".csv", ".txt", ".md"}

ENV_AUTH_MODE: str = os.getenv("AI_AUTH_MODE", "api_key").strip() or "api_key"
ENV_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
ENV_MODEL_NAME: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
ENV_BASE_YEAR: int = int(os.getenv("BASE_YEAR", "2026"))
ENV_DEFAULT_FONT: str = os.getenv("DEFAULT_FONT", "맑은 고딕").strip() or "맑은 고딕"
ENV_DEFAULT_ORIENTATION: str = os.getenv("DEFAULT_ORIENTATION", "portrait").strip() or "portrait"
ENV_REFERENCE_DIR: str = os.getenv("REFERENCE_DIR", "").strip()
ENV_PROJECT_DOCS_DIR: str = os.getenv("PROJECT_DOCS_DIR", "").strip()


def ensure_directories() -> None:
    """Create only internal runtime folders (templates/output/data). User document folders are linked by path."""
    for folder in (
        TEMPLATES_DIR,
        OUTPUT_DIR,
        OUTPUT_CHAPTERS_DIR,
        OUTPUT_SPECIAL_DIR,
        OUTPUT_COVER_DIR,
        OUTPUT_FINAL_DIR,
        DATA_DIR,
        ASSETS_DIR,
    ):
        folder.mkdir(parents=True, exist_ok=True)


def resolve_folder_path(raw_path: str | None, default_dir: Path) -> Path:
    """Resolve user-configured folder path, falling back to default_dir."""
    if not raw_path or not raw_path.strip():
        return default_dir
    candidate = Path(raw_path.strip()).expanduser()
    if not candidate.is_absolute():
        candidate = (ROOT_DIR / candidate).resolve()
    return candidate
