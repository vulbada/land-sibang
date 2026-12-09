"""Step 2 API: TOC auto-generation, editing, reordering, and approval gate."""
from __future__ import annotations

from typing import Any
from fastapi import APIRouter, HTTPException, Query

from app.models.schemas import TocApproveRequest, TocSaveRequest
from app.services.toc_service import generate_toc_auto, get_toc, save_toc, set_toc_approval

router = APIRouter(prefix="/api/toc", tags=["toc"])


@router.get("")
def api_get_toc() -> dict[str, Any]:
    return get_toc()


@router.post("/generate")
def api_generate_toc(use_ai: bool = Query(default=True)) -> dict[str, Any]:
    return generate_toc_auto(use_ai=use_ai)


@router.put("")
def api_save_toc(body: TocSaveRequest) -> dict[str, Any]:
    current = get_toc()
    if current["approved"]:
        raise HTTPException(
            status_code=400,
            detail="목차가 승인 잠금 상태입니다. 수정하려면 먼저 [승인 잠금 해제]를 클릭해 주세요.",
        )
    return save_toc([ch.model_dump() for ch in body.chapters])


@router.post("/approve")
def api_approve_toc(body: TocApproveRequest) -> dict[str, Any]:
    try:
        return set_toc_approval(body.approved, body.note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
