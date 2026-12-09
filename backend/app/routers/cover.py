"""Step 5 API: Cover Designer configuration, logo uploads, and standalone exports (.hwpx/.docx/.pdf/.png)."""
from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from app.builders.docx_builder import build_cover_docx
from app.builders.hwpx_builder import build_cover_hwpx
from app.builders.pdf_builder import build_cover_pdf, build_cover_png
from app.config import ASSETS_DIR, OUTPUT_COVER_DIR
from app.database import get_cover_config, record_export, record_history, save_cover_config
from app.models.schemas import CoverConfigUpdate, CoverExportRequest

router = APIRouter(prefix="/api/cover", tags=["cover"])

ALLOWED_LOGO_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _safe_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "_", name).strip() or "표지"


def _attach_asset_urls(cfg: dict[str, Any]) -> dict[str, Any]:
    out = dict(cfg)
    for k_path, k_url in (("client_logo_path", "client_logo_url"), ("designer_logo_path", "designer_logo_url")):
        p_str = out.get(k_path) or ""
        if p_str and Path(p_str).exists():
            out[k_url] = f"/api/cover/assets/{Path(p_str).name}"
        else:
            out[k_url] = ""
    return out


@router.get("")
def api_get_cover() -> dict[str, Any]:
    return _attach_asset_urls(get_cover_config())


@router.put("")
def api_update_cover(body: CoverConfigUpdate) -> dict[str, Any]:
    updated = save_cover_config(body.model_dump(exclude_none=True))
    if body.saved_for_merge:
        record_history("cover", None, "approved", "최종 합본 표지로 저장")
    return _attach_asset_urls(updated)


@router.post("/logo")
async def api_upload_logo(
    role: str = Query(..., pattern="^(client|designer)$"),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    ext = Path(file.filename or "logo.png").suffix.lower()
    if ext not in ALLOWED_LOGO_EXTS:
        raise HTTPException(status_code=400, detail=f"지원하지 않는 이미지 형식입니다: {ext}")
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    fname = f"logo_{role}_{uuid.uuid4().hex[:8]}{ext}"
    dst = ASSETS_DIR / fname
    content = await file.read()
    dst.write_bytes(content)

    field_name = "client_logo_path" if role == "client" else "designer_logo_path"
    updated = save_cover_config({field_name: str(dst)})
    return _attach_asset_urls(updated)


@router.delete("/logo")
def api_delete_logo(role: str = Query(..., pattern="^(client|designer)$")) -> dict[str, Any]:
    field_name = "client_logo_path" if role == "client" else "designer_logo_path"
    updated = save_cover_config({field_name: ""})
    return _attach_asset_urls(updated)


@router.get("/assets/{filename}")
def api_get_asset(filename: str) -> FileResponse:
    safe = Path(filename).name
    target = ASSETS_DIR / safe
    if not target.exists():
        raise HTTPException(status_code=404, detail="이미지 파일을 찾을 수 없습니다.")
    return FileResponse(path=str(target))


@router.post("/export")
def api_export_cover(body: CoverExportRequest) -> dict[str, Any]:
    cfg = get_cover_config()
    orient = body.orientation or cfg.get("page_orientation") or "portrait"
    orient_tag = "가로" if orient == "landscape" else "세로"
    base_name = _safe_filename(f"{cfg.get('main_title') or '조경공사시방서'}_표지_{orient_tag}")
    out_path = OUTPUT_COVER_DIR / f"{base_name}.{body.format}"

    if body.format == "hwpx":
        build_cover_hwpx(out_path, cfg, orientation=orient)
    elif body.format == "docx":
        build_cover_docx(out_path, cfg, orientation=orient)
    elif body.format == "pdf":
        build_cover_pdf(out_path, cfg, orientation=orient)
    elif body.format == "png":
        build_cover_png(out_path, cfg, orientation=orient)
    else:
        raise HTTPException(status_code=400, detail="지원하지 않는 형식입니다.")

    rec = record_export("cover", body.format, orient, cfg.get("font_family") or "맑은 고딕", out_path)
    return {
        "export": rec,
        "download_url": f"/api/export/download/{rec['id']}",
    }
