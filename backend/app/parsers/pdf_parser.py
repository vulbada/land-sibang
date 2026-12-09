"""Ultra-fast PDF parser using PyMuPDF (C-speed text extraction, ~0.04s per spec PDF) with Vision rendering."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
import pymupdf

CAD_NAME_RE = re.compile(r"(도면|평면도|상세도|단면도|배치도|종단면|횡단면|\bL-\d{2,3}\b)", re.IGNORECASE)


@dataclass
class PdfParseResult:
    markdown: str
    page_count: int
    needs_vision: bool
    warning: str = ""


def _is_cad_drawing_pdf(pdf_path: Path, first_page_rect: pymupdf.Rect, file_size: int) -> bool:
    if file_size > 3 * 1024 * 1024:
        return True
    if max(first_page_rect.width, first_page_rect.height) > 900:
        return True
    if CAD_NAME_RE.search(pdf_path.name):
        return True
    return False


def parse_pdf(path: str | Path, max_text_pages: int = 100) -> PdfParseResult:
    """Extract text rapidly via PyMuPDF C engine (~40ms/PDF) and detect scanned drawings needing Vision."""
    pdf_path = Path(path)
    file_size = pdf_path.stat().st_size if pdf_path.exists() else 0
    page_blocks: list[str] = []
    total_chars = 0
    page_count = 0
    is_cad = False

    with pymupdf.open(str(pdf_path)) as doc:
        page_count = len(doc)
        if page_count > 0:
            is_cad = _is_cad_drawing_pdf(pdf_path, doc[0].rect, file_size)

        pages_to_read = min(page_count, max_text_pages)
        for idx in range(pages_to_read):
            txt = doc[idx].get_text("text").strip()
            total_chars += len(txt)
            if txt:
                page_blocks.append(f"[Page {idx + 1}]\n{txt}")

    checked_pages = max(1, min(page_count, max_text_pages))
    avg_chars = total_chars / checked_pages if page_count else 0
    needs_vision = page_count > 0 and avg_chars < 40
    warning = ""
    if needs_vision:
        warning = (
            "스캔 도면/이미지 PDF로 감지되었습니다. [Vision] 버튼을 눌러 도면번호·수종·시설물 정보를 판독할 수 있습니다."
        )
    elif is_cad:
        warning = f"CAD 도면 PDF ({page_count}쪽) — 고속 텍스트 추출 완료"

    return PdfParseResult(
        markdown="\n\n".join(page_blocks).strip()[:120000],
        page_count=page_count,
        needs_vision=needs_vision,
        warning=warning,
    )


def render_pdf_pages_png(path: str | Path, max_pages: int = 5, dpi: int = 150) -> list[bytes]:
    """Render first N PDF pages to PNG bytes for Gemini Vision analysis."""
    images: list[bytes] = []
    with pymupdf.open(str(path)) as doc:
        for page in doc[:max_pages]:
            pix = page.get_pixmap(dpi=dpi)
            images.append(pix.tobytes("png"))
    return images
