"""Step 3 & 4 API: Chapter listing, detail, auto-save, SSE generation, AI partial revision, approval."""
from __future__ import annotations

from typing import Any
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.models.schemas import (
    ChapterApproveRequest,
    ChapterReviseRequest,
    ChapterUpdateRequest,
)
from app.services.spec_generator import (
    generate_chapter_stream,
    get_chapter_detail,
    get_chapters_summary,
    revise_chapter_stream,
    save_chapter_content,
    set_chapter_approval,
)

router = APIRouter(prefix="/api/chapters", tags=["chapters"])


@router.get("")
def api_list_chapters() -> dict[str, Any]:
    return {"chapters": get_chapters_summary()}


@router.get("/{chapter_id}")
def api_get_chapter(chapter_id: int) -> dict[str, Any]:
    ch = get_chapter_detail(chapter_id)
    if not ch:
        raise HTTPException(status_code=404, detail="장을 찾을 수 없습니다.")
    return ch


@router.put("/{chapter_id}")
def api_update_chapter(chapter_id: int, body: ChapterUpdateRequest) -> dict[str, Any]:
    if not get_chapter_detail(chapter_id):
        raise HTTPException(status_code=404, detail="장을 찾을 수 없습니다.")
    return save_chapter_content(chapter_id, body.content_md)


@router.post("/{chapter_id}/approve")
def api_approve_chapter(chapter_id: int, body: ChapterApproveRequest) -> dict[str, Any]:
    try:
        return set_chapter_approval(chapter_id, body.approved, body.note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{chapter_id}/generate-stream")
def api_generate_chapter_stream(chapter_id: int) -> StreamingResponse:
    return StreamingResponse(
        generate_chapter_stream(chapter_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{chapter_id}/revise-stream")
def api_revise_chapter_stream(chapter_id: int, body: ChapterReviseRequest) -> StreamingResponse:
    return StreamingResponse(
        revise_chapter_stream(chapter_id, body.instruction),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
