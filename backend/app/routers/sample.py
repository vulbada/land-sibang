"""API router for completed sample specification viewer & downloadable reference templates."""
from __future__ import annotations

from typing import Any, Literal
from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.builders.docx_builder import build_merged_docx
from app.builders.hwpx_builder import build_merged_hwpx
from app.builders.pdf_builder import build_merged_pdf
from app.config import TEMPLATES_DIR
from app.services.sample_spec import SAMPLE_CHAPTERS, SAMPLE_COVER, get_sample_spec_payload

router = APIRouter(prefix="/api/sample-spec", tags=["sample-spec"])


class SampleExportRequest(BaseModel):
    format: Literal["hwpx", "docx", "pdf"] = "hwpx"
    font_family: Literal["맑은 고딕", "함초롬바탕"] = "맑은 고딕"
    orientation: Literal["portrait", "landscape"] = "portrait"


@router.get("")
def api_get_sample_spec() -> dict[str, Any]:
    return get_sample_spec_payload()


@router.post("/export")
def api_export_sample_spec(body: SampleExportRequest) -> FileResponse:
    """Build and download the completed sample Landscape Specification (.hwpx/.docx/.pdf)."""
    sample_dir = TEMPLATES_DIR / "sample_exports"
    sample_dir.mkdir(parents=True, exist_ok=True)
    orient_tag = "가로" if body.orientation == "landscape" else "세로"
    fname = f"샘플_조경공사_시방서_표준양식_{orient_tag}.{body.format}"
    out_path = sample_dir / fname

    cover = {**SAMPLE_COVER, "font_family": body.font_family, "page_orientation": body.orientation}
    if body.format == "hwpx":
        build_merged_hwpx(
            out_path,
            chapters=SAMPLE_CHAPTERS,
            cover=cover,
            include_cover=True,
            include_toc=True,
            project_name="한강수변 근린공원 조성사업 (샘플 양식)",
            font_family=body.font_family,
            orientation=body.orientation,
        )
    elif body.format == "docx":
        build_merged_docx(
            out_path,
            chapters=SAMPLE_CHAPTERS,
            cover=cover,
            include_cover=True,
            include_toc=True,
            project_name="한강수변 근린공원 조성사업 (샘플 양식)",
            font_family=body.font_family,
            orientation=body.orientation,
        )
    else:
        build_merged_pdf(
            out_path,
            chapters=SAMPLE_CHAPTERS,
            cover=cover,
            include_cover=True,
            include_toc=True,
            project_name="한강수변 근린공원 조성사업 (샘플 양식)",
            font_family=body.font_family,
            orientation=body.orientation,
        )

    return FileResponse(path=str(out_path), filename=fname)
