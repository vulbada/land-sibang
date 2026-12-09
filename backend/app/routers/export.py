"""Step 4 & Step 6 API: Individual chapter export, Final Integrated Merge, Download, and COM helper."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.builders.com_helper import convert_hwpx_via_com
from app.builders.docx_builder import build_chapter_docx, build_merged_docx
from app.builders.hwpx_builder import build_chapter_hwpx, build_merged_hwpx
from app.builders.hwpx_validator import validate_hwpx
from app.builders.pdf_builder import build_chapter_pdf, build_merged_pdf
from app.config import OUTPUT_CHAPTERS_DIR, OUTPUT_FINAL_DIR
from app.database import (
    get_cover_config,
    get_db,
    get_project_overview,
    get_settings,
    record_export,
    record_history,
)
from app.models.schemas import ChapterExportRequest, FinalMergeRequest
from app.services.special_spec_service import build_special_spec_chapter_dict
from app.services.spec_generator import get_chapter_detail, get_chapters_summary

router = APIRouter(prefix="/api/export", tags=["export"])


def _safe_name(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "_", text).strip() or "시방서"


@router.post("/chapter/{chapter_id}")
def api_export_chapter(chapter_id: int, body: ChapterExportRequest) -> dict[str, Any]:
    chapter = get_chapter_detail(chapter_id)
    if not chapter:
        raise HTTPException(status_code=404, detail="장을 찾을 수 없습니다.")
    if not (chapter.get("content_md") or "").strip():
        raise HTTPException(status_code=400, detail="본문이 비어 있는 장은 내보낼 수 없습니다.")

    settings = get_settings()
    overview = get_project_overview()
    font = body.font_family or settings["default_font"]
    orient = body.orientation or settings["page_orientation"]
    orient_tag = "가로" if orient == "landscape" else "세로"
    project_name = overview.get("project_name") or "조경공사 시방서"

    fname = _safe_name(f"제{chapter['chapter_no']}장_{chapter['title']}_{orient_tag}") + f".{body.format}"
    out_path = OUTPUT_CHAPTERS_DIR / fname

    if body.format == "hwpx":
        build_chapter_hwpx(out_path, chapter, project_name=project_name, font_family=font, orientation=orient)
    elif body.format == "docx":
        build_chapter_docx(out_path, chapter, project_name=project_name, font_family=font, orientation=orient)
    elif body.format == "pdf":
        build_chapter_pdf(out_path, chapter, project_name=project_name, font_family=font, orientation=orient)
    else:
        raise HTTPException(status_code=400, detail="지원하지 않는 형식입니다.")

    rec = record_export("chapter", body.format, orient, font, out_path, chapter_id=chapter_id)
    return {
        "export": rec,
        "download_url": f"/api/export/download/{rec['id']}",
        "validation": validate_hwpx(out_path).__dict__ if body.format == "hwpx" else None,
    }


@router.post("/merge")
def api_final_merge(body: FinalMergeRequest) -> dict[str, Any]:
    all_chapters = get_chapters_summary()

    if body.chapter_ids is not None:
        id_set = set(body.chapter_ids)
        selected_ids = [c["id"] for c in all_chapters if c["id"] in id_set]
    else:
        selected_ids = [c["id"] for c in all_chapters if c["status"] == "approved"]

    chapters_full = []
    for cid in selected_ids:
        detail = get_chapter_detail(cid)
        if detail and (detail.get("content_md") or "").strip():
            chapters_full.append(detail)

    # Append Special Specifications chapter (특기시방서) when requested & drafted
    if body.include_special_specs:
        next_ch_no = (max((c["chapter_no"] for c in chapters_full), default=0)) + 1
        sp_chapter = build_special_spec_chapter_dict(
            chapter_no=next_ch_no,
            section_ids=body.special_section_ids,
            only_approved=(body.special_section_ids is None),
        )
        if sp_chapter:
            chapters_full.append(sp_chapter)

    if not chapters_full:
        raise HTTPException(
            status_code=400,
            detail="병합할 승인·작성된 장 또는 특기시방서 절이 없습니다. 먼저 본문을 작성·선택해 주세요.",
        )

    settings = get_settings()
    overview = get_project_overview()
    cover = get_cover_config() if body.include_cover else None
    font = body.font_family or settings["default_font"]
    orient = body.orientation or settings["page_orientation"]
    orient_tag = "가로" if orient == "landscape" else "세로"
    project_name = overview.get("project_name") or (cover.get("main_title") if cover else "") or "조경공사_시방서"
    date_tag = datetime.now().strftime("%Y%m%d_%H%M")

    base_stem = _safe_name(body.output_name or f"{project_name}_조경공사시방서_{orient_tag}_{date_tag}")
    out_path = OUTPUT_FINAL_DIR / f"{base_stem}.{body.format}"

    if body.format == "hwpx":
        build_merged_hwpx(
            out_path,
            chapters=chapters_full,
            cover=cover,
            include_cover=body.include_cover,
            include_toc=body.include_toc,
            project_name=project_name,
            font_family=font,
            orientation=orient,
        )
    elif body.format == "docx":
        build_merged_docx(
            out_path,
            chapters=chapters_full,
            cover=cover,
            include_cover=body.include_cover,
            include_toc=body.include_toc,
            project_name=project_name,
            font_family=font,
            orientation=orient,
        )
    elif body.format == "pdf":
        build_merged_pdf(
            out_path,
            chapters=chapters_full,
            cover=cover,
            include_cover=body.include_cover,
            include_toc=body.include_toc,
            project_name=project_name,
            font_family=font,
            orientation=orient,
        )
    else:
        raise HTTPException(status_code=400, detail="지원하지 않는 형식입니다.")

    rec = record_export("final", body.format, orient, font, out_path)
    record_history("final", rec["id"], "exported", f"{body.format.upper()} ({orient_tag}, {len(chapters_full)}개 장 통합)")
    return {
        "export": rec,
        "download_url": f"/api/export/download/{rec['id']}",
        "chapter_count": len(chapters_full),
        "validation": validate_hwpx(out_path).__dict__ if body.format == "hwpx" else None,
    }


@router.get("/history")
def api_export_history() -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM export_history ORDER BY id DESC LIMIT 100").fetchall()
    items = []
    for r in rows:
        d = dict(r)
        p = Path(d["file_path"])
        d["exists"] = p.exists()
        d["size_bytes"] = p.stat().st_size if p.exists() else 0
        d["download_url"] = f"/api/export/download/{d['id']}"
        items.append(d)
    return {"exports": items}


@router.get("/download/{export_id}")
def api_download_export(export_id: int) -> FileResponse:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM export_history WHERE id = ?", (export_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="내보내기 이력을 찾을 수 없습니다.")
    p = Path(row["file_path"])
    if not p.exists():
        raise HTTPException(status_code=404, detail="출력 파일이 디스크에서 삭제되었습니다.")
    return FileResponse(path=str(p), filename=row["file_name"])


@router.post("/com-convert/{export_id}")
def api_com_convert(export_id: int, target_fmt: str = "HWPX") -> dict[str, Any]:
    """Optional COM helper re-save/conversion when Windows + Hancom Office is installed."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM export_history WHERE id = ?", (export_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="원본 내보내기 이력을 찾을 수 없습니다.")
    src = Path(row["file_path"])
    if src.suffix.lower() != ".hwpx" or not src.exists():
        raise HTTPException(status_code=400, detail="유효한 HWPX 파일만 COM 변환할 수 있습니다.")
    ext = target_fmt.lower()
    dst = src.with_name(f"{src.stem}_com.{ext}")
    res = convert_hwpx_via_com(src, dst, fmt=target_fmt.upper())
    if not res["ok"]:
        raise HTTPException(status_code=400, detail=res["message"])
    rec = record_export(row["export_type"], ext, row["orientation"], row["font_family"], dst, row["chapter_id"])
    return {"export": rec, "download_url": f"/api/export/download/{rec['id']}"}
