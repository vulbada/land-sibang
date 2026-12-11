"""Settings & system capabilities API."""
from __future__ import annotations

from typing import Any, Literal
from fastapi import APIRouter
from pydantic import BaseModel

from app.builders.com_helper import detect_hancom_com_capability
from app.database import get_db, get_settings, update_settings
from app.models.schemas import SettingsUpdate
from app.services.ai_client import (
    GeminiClient,
    detect_cli_capabilities,
    launch_cli_login_terminal,
    list_api_models,
)

router = APIRouter(prefix="/api/settings", tags=["settings"])


class GeminiTestRequest(BaseModel):
    auth_mode: Literal["api_key", "agy_cli", "gemini_cli"] | None = None
    api_key: str | None = None
    model_name: str | None = None


class ApiModelsRequest(BaseModel):
    api_key: str | None = None
    force_refresh: bool = False


class CliLoginRequest(BaseModel):
    mode: Literal["agy_cli", "gemini_cli"] = "agy_cli"


@router.get("")
def api_get_settings() -> dict[str, Any]:
    data = get_settings()
    # Mask API key slightly in display helper while returning usable flag
    raw_key = data.get("api_key", "")
    data["api_key_masked"] = (raw_key[:6] + "..." + raw_key[-4:]) if len(raw_key) > 12 else ("설정됨" if raw_key else "")
    return data


@router.put("")
def api_update_settings(body: SettingsUpdate) -> dict[str, Any]:
    payload = body.model_dump(exclude_none=True)
    # Keep existing API key if UI sends empty mask sentinel
    if payload.get("api_key") == "__KEEP__":
        payload.pop("api_key")
    updated = update_settings(payload)
    raw_key = updated.get("api_key", "")
    updated["api_key_masked"] = (raw_key[:6] + "..." + raw_key[-4:]) if len(raw_key) > 12 else ("설정됨" if raw_key else "")
    return updated


@router.get("/capabilities")
def api_system_capabilities() -> dict[str, Any]:
    com = detect_hancom_com_capability()
    cli_engines = detect_cli_capabilities()
    api_models_info = list_api_models(force_refresh=False)
    return {
        "hwpx_native_engine": True,
        "docx_engine": True,
        "pdf_playwright_engine": True,
        "hancom_com": com,
        "cli_engines": cli_engines,
        "api_models": api_models_info["models"],
        "api_models_source": api_models_info["source"],
        "fonts": ["맑은 고딕", "함초롬바탕"],
        "orientations": ["portrait", "landscape"],
        "recommended_models": [m["id"] for m in api_models_info["models"]],
    }


@router.post("/api-models")
def api_list_gemini_models(body: ApiModelsRequest | None = None) -> dict[str, Any]:
    """Fetch ALL live Gemini API models available for the supplied (or saved) API key."""
    raw_key = body.api_key if body and body.api_key and body.api_key != "__KEEP__" else None
    force = bool(body.force_refresh) if body else False
    return list_api_models(api_key=raw_key, force_refresh=force)


@router.post("/test-gemini")
def api_test_gemini(body: GeminiTestRequest | None = None) -> dict[str, Any]:
    raw_key = body.api_key if body and body.api_key and body.api_key != "__KEEP__" else None
    model = body.model_name if body and body.model_name else None
    mode = body.auth_mode if body and body.auth_mode else None
    client = GeminiClient(api_key=raw_key, model_name=model, auth_mode=mode)
    return client.test_connection()


@router.post("/cli-login")
def api_cli_login(body: CliLoginRequest | None = None) -> dict[str, Any]:
    mode = body.mode if body else "agy_cli"
    return launch_cli_login_terminal(mode)


@router.get("/history")
def api_approval_history() -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM approval_history ORDER BY id DESC LIMIT 100").fetchall()
    return {"history": [dict(r) for r in rows]}
