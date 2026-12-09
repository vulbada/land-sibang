"""Step 4 API: Special Specifications (특기시방서) folder link, section CRUD, SSE authoring, and exports."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.builders.docx_builder import build_chapter_docx
from app.builders.hwpx_builder import build_chapter_hwpx
from app.builders.hwpx_validator import validate_hwpx
from app.builders.pdf_builder import build_chapter_pdf
from app.config import OUTPUT_SPECIAL_DIR, ROOT_DIR
from app.database import get_project_overview, get_settings, record_export
from app.services.special_spec_service import (
    build_special_spec_chapter_dict,
    create_special_section,
    delete_special_section,
    generate_special_section_stream,
    get_special_file_preview,
    get_special_section_detail,
    get_special_spec_state,
    reorder_special_sections,
    revise_special_section_stream,
    save_special_section_content,
    scan_special_source_folder,
    set_special_section_approval,
    suggest_sections_from_source_files,
    update_special_section_meta,
    update_special_spec_config,
)

router = APIRouter(prefix="/api/special-specs", tags=["special-specs"])


class SpecialConfigUpdate(BaseModel):
    chapter_title: str | None = None
    source_dir: str | None = None
    include_subfolders: bool | None = None
    scan: bool = True


class BrowseSpecialFolderRequest(BaseModel):
    initial_dir: str | None = None


class SpecialSectionCreate(BaseModel):
    title: str = Field(..., min_length=1)
    description: str = ""
    mapped_files: list[str] = Field(default_factory=list)


class SpecialSectionMetaUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    mapped_files: list[str] | None = None


class SpecialSectionBodyUpdate(BaseModel):
    content_md: str


class SpecialSectionApprove(BaseModel):
    approved: bool = True
    note: str = ""


class SpecialSectionRevise(BaseModel):
    instruction: str = Field(..., min_length=2)


class SpecialReorderRequest(BaseModel):
    ordered_ids: list[int]


class SpecialExportRequest(BaseModel):
    format: Literal["hwpx", "docx", "pdf"] = "hwpx"
    font_family: Literal["맑은 고딕", "함초롬바탕"] | None = None
    orientation: Literal["portrait", "landscape"] | None = None
    section_ids: list[int] | None = None


def _safe_name(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "_", text).strip() or "특기시방서"


@router.get("")
def api_get_special_specs() -> dict[str, Any]:
    return get_special_spec_state()


@router.put("/config")
def api_update_special_config(body: SpecialConfigUpdate) -> dict[str, Any]:
    try:
        return update_special_spec_config(
            chapter_title=body.chapter_title,
            source_dir=body.source_dir,
            include_subfolders=body.include_subfolders,
            scan=body.scan,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/scan")
def api_scan_special_folder(force: bool = Query(default=False)) -> dict[str, Any]:
    try:
        return scan_special_source_folder(force=force)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/browse-folder")
def api_browse_special_folder(body: BrowseSpecialFolderRequest) -> dict[str, Any]:
    state = get_special_spec_state()
    if body.initial_dir and Path(body.initial_dir).exists():
        initial = body.initial_dir
    elif state["linked"] and state["exists"]:
        initial = state["source_dir"]
    else:
        initial = str(ROOT_DIR)

    script = (
        "import tkinter as tk, tkinter.filedialog as fd; "
        "root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True); "
        f"p = fd.askdirectory(title='특기 시방 원문자료 폴더 선택', initialdir={initial!r}); "
        "print(p or ''); root.destroy()"
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            timeout=120,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
        )
        selected = (proc.stdout or "").strip()
        if not selected:
            return {"cancelled": True, "path": ""}
        return {"cancelled": False, "path": str(Path(selected).resolve())}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"OS 폴더 선택 창을 열 수 없습니다. 웹 폴더 탐색기를 이용해 주세요. ({exc})")


@router.get("/files/{file_id}/preview")
def api_preview_special_file(file_id: int) -> dict[str, Any]:
    item = get_special_file_preview(file_id)
    if not item:
        raise HTTPException(status_code=404, detail="원문자료 파일을 찾을 수 없습니다.")
    return item


@router.post("/sections/suggest")
def api_suggest_special_sections() -> dict[str, Any]:
    try:
        return suggest_sections_from_source_files()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/sections")
def api_create_special_section(body: SpecialSectionCreate) -> dict[str, Any]:
    return create_special_section(body.title, body.description, body.mapped_files)


@router.post("/sections/reorder")
def api_reorder_special_sections(body: SpecialReorderRequest) -> dict[str, Any]:
    return reorder_special_sections(body.ordered_ids)


@router.get("/sections/{section_id}")
def api_get_special_section(section_id: int) -> dict[str, Any]:
    sec = get_special_section_detail(section_id)
    if not sec:
        raise HTTPException(status_code=404, detail="특기시방서 절을 찾을 수 없습니다.")
    return sec


@router.put("/sections/{section_id}/meta")
def api_update_special_section_meta(section_id: int, body: SpecialSectionMetaUpdate) -> dict[str, Any]:
    try:
        return update_special_section_meta(section_id, body.title, body.description, body.mapped_files)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.put("/sections/{section_id}")
def api_save_special_section_body(section_id: int, body: SpecialSectionBodyUpdate) -> dict[str, Any]:
    try:
        return save_special_section_content(section_id, body.content_md)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/sections/{section_id}")
def api_delete_special_section(section_id: int) -> dict[str, Any]:
    return delete_special_section(section_id)


@router.post("/sections/{section_id}/approve")
def api_approve_special_section(section_id: int, body: SpecialSectionApprove) -> dict[str, Any]:
    try:
        return set_special_section_approval(section_id, body.approved, body.note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/sections/{section_id}/generate-stream")
def api_generate_special_section_stream(section_id: int) -> StreamingResponse:
    return StreamingResponse(
        generate_special_section_stream(section_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


@router.post("/sections/{section_id}/revise-stream")
def api_revise_special_section_stream(section_id: int, body: SpecialSectionRevise) -> StreamingResponse:
    return StreamingResponse(
        revise_special_section_stream(section_id, body.instruction),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


@router.post("/sections/{section_id}/export")
def api_export_special_section(section_id: int, body: SpecialExportRequest) -> dict[str, Any]:
    sec = get_special_section_detail(section_id)
    if not sec:
        raise HTTPException(status_code=404, detail="특기시방서 절을 찾을 수 없습니다.")
    if not (sec.get("content_md") or "").strip():
        raise HTTPException(status_code=400, detail="본문이 작성되지 않은 절은 내보낼 수 없습니다.")

    settings = get_settings()
    overview = get_project_overview()
    font = body.font_family or settings["default_font"]
    orient = body.orientation or settings["page_orientation"]
    orient_tag = "가로" if orient == "landscape" else "세로"
    project_name = overview.get("project_name") or "조경공사 시방서"

    pseudo_ch = {
        "chapter_no": sec["section_no"],
        "title": f"{sec['chapter_title']} - {sec['title']}",
        "content_md": f"# {sec['chapter_title']}\n\n{sec['content_md']}",
    }
    fname = _safe_name(f"특기시방_제{sec['section_no']}절_{sec['title']}_{orient_tag}") + f".{body.format}"
    out_path = OUTPUT_SPECIAL_DIR / fname

    if body.format == "hwpx":
        build_chapter_hwpx(out_path, pseudo_ch, project_name=project_name, font_family=font, orientation=orient)
    elif body.format == "docx":
        build_chapter_docx(out_path, pseudo_ch, project_name=project_name, font_family=font, orientation=orient)
    else:
        build_chapter_pdf(out_path, pseudo_ch, project_name=project_name, font_family=font, orientation=orient)

    rec = record_export("chapter", body.format, orient, font, out_path)
    return {
        "export": rec,
        "download_url": f"/api/export/download/{rec['id']}",
        "validation": validate_hwpx(out_path).__dict__ if body.format == "hwpx" else None,
    }


@router.post("/export-all")
def api_export_special_chapter_all(body: SpecialExportRequest) -> dict[str, Any]:
    """Export all drafted Special Specification sections combined as a standalone chapter."""
    ch_dict = build_special_spec_chapter_dict(chapter_no=1, section_ids=body.section_ids, only_approved=False)
    if not ch_dict:
        raise HTTPException(status_code=400, detail="작성된 특기시방서 절이 없습니다.")

    settings = get_settings()
    overview = get_project_overview()
    font = body.font_family or settings["default_font"]
    orient = body.orientation or settings["page_orientation"]
    orient_tag = "가로" if orient == "landscape" else "세로"
    project_name = overview.get("project_name") or "조경공사 시방서"

    fname = _safe_name(f"{project_name}_{ch_dict['title']}_{orient_tag}") + f".{body.format}"
    out_path = OUTPUT_SPECIAL_DIR / fname

    if body.format == "hwpx":
        build_chapter_hwpx(out_path, ch_dict, project_name=project_name, font_family=font, orientation=orient)
    elif body.format == "docx":
        build_chapter_docx(out_path, ch_dict, project_name=project_name, font_family=font, orientation=orient)
    else:
        build_chapter_pdf(out_path, ch_dict, project_name=project_name, font_family=font, orientation=orient)

    rec = record_export("chapter", body.format, orient, font, out_path)
    return {
        "export": rec,
        "download_url": f"/api/export/download/{rec['id']}",
        "section_count": len(ch_dict["sections"]),
        "validation": validate_hwpx(out_path).__dict__ if body.format == "hwpx" else None,
    }
