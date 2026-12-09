"""AI Chat API router: foldered chat tree CRUD, SSE streaming conversation, and spec-guidance preview."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.services.ai_chat_service import (
    build_chat_guidance_prompt_block,
    create_folder,
    create_session,
    delete_folder,
    delete_session,
    get_chat_tree,
    get_session_detail,
    send_chat_message_stream,
    toggle_message_pin,
    update_folder,
    update_session,
)

router = APIRouter(prefix="/api/ai-chat", tags=["ai-chat"])


class ChatFolderCreate(BaseModel):
    name: str = Field(..., min_length=1)


class ChatFolderUpdate(BaseModel):
    name: str | None = None
    collapsed: bool | None = None


class ChatSessionCreate(BaseModel):
    folder_id: int | None = None
    title: str = "새 대화"
    include_in_spec: bool = True


class ChatSessionUpdate(BaseModel):
    title: str | None = None
    folder_id: int | None = None
    include_in_spec: bool | None = None
    directive_summary: str | None = None


class ChatMessageSend(BaseModel):
    message: str = Field(..., min_length=1)
    active_page: str = ""


class ChatMessagePin(BaseModel):
    pinned: bool


@router.get("/tree")
def api_get_chat_tree() -> dict[str, Any]:
    return get_chat_tree()


@router.get("/guidance-preview")
def api_get_chat_guidance_preview() -> dict[str, Any]:
    block, labels = build_chat_guidance_prompt_block()
    return {
        "has_guidance": bool(block),
        "included_sessions": labels,
        "prompt_block": block,
    }


@router.post("/folders")
def api_create_chat_folder(body: ChatFolderCreate) -> dict[str, Any]:
    try:
        return create_folder(body.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/folders/{folder_id}")
def api_update_chat_folder(folder_id: int, body: ChatFolderUpdate) -> dict[str, Any]:
    try:
        return update_folder(folder_id, name=body.name, collapsed=body.collapsed)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/folders/{folder_id}")
def api_delete_chat_folder(folder_id: int) -> dict[str, Any]:
    return delete_folder(folder_id)


@router.post("/sessions")
def api_create_chat_session(body: ChatSessionCreate) -> dict[str, Any]:
    return create_session(
        folder_id=body.folder_id,
        title=body.title,
        include_in_spec=body.include_in_spec,
    )


@router.get("/sessions/{session_id}")
def api_get_chat_session(session_id: int) -> dict[str, Any]:
    detail = get_session_detail(session_id)
    if not detail:
        raise HTTPException(status_code=404, detail="대화방을 찾을 수 없습니다.")
    return detail


@router.put("/sessions/{session_id}")
def api_update_chat_session(session_id: int, body: ChatSessionUpdate) -> dict[str, Any]:
    try:
        return update_session(
            session_id,
            title=body.title,
            folder_id=body.folder_id,
            include_in_spec=body.include_in_spec,
            directive_summary=body.directive_summary,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/sessions/{session_id}")
def api_delete_chat_session(session_id: int) -> dict[str, Any]:
    return delete_session(session_id)


@router.post("/sessions/{session_id}/message-stream")
def api_send_chat_message_stream(session_id: int, body: ChatMessageSend) -> StreamingResponse:
    return StreamingResponse(
        send_chat_message_stream(session_id, body.message, active_page=body.active_page),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/messages/{message_id}/pin")
def api_pin_chat_message(message_id: int, body: ChatMessagePin) -> dict[str, Any]:
    try:
        return toggle_message_pin(message_id, body.pinned)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
