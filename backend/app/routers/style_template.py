"""API router for folder-based Style Template (양식 시방서 폴더) linking, OS/web folder browsing, and upload."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.config import ROOT_DIR, STYLE_TEMPLATE_EXTENSIONS
from app.services.style_template_service import (
    get_style_template,
    link_style_template_folder,
    rescan_style_template_folder,
    unlink_style_template,
    update_style_template_options,
)

router = APIRouter(prefix="/api/style-template", tags=["style-template"])


class LinkFolderRequest(BaseModel):
    folder_path: str
    include_subfolders: bool | None = None
    apply_to_ai: bool | None = True


class StyleOptionsRequest(BaseModel):
    apply_to_ai: bool | None = None
    include_subfolders: bool | None = None


class BrowseFolderRequest(BaseModel):
    initial_dir: str | None = None


@router.get("")
def api_get_style_template() -> dict[str, Any]:
    return get_style_template()


@router.put("/link")
def api_link_style_template_folder(body: LinkFolderRequest) -> dict[str, Any]:
    try:
        return link_style_template_folder(
            body.folder_path,
            include_subfolders=body.include_subfolders,
            apply_to_ai=body.apply_to_ai,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/rescan")
def api_rescan_style_template_folder() -> dict[str, Any]:
    try:
        return rescan_style_template_folder()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/link")
def api_unlink_style_template() -> dict[str, Any]:
    return unlink_style_template()


@router.put("/options")
def api_update_style_options(body: StyleOptionsRequest) -> dict[str, Any]:
    return update_style_template_options(
        apply_to_ai=body.apply_to_ai,
        include_subfolders=body.include_subfolders,
    )


@router.post("/upload")
async def api_upload_style_template_into_folder(file: UploadFile = File(...)) -> dict[str, Any]:
    """Upload a specification file into the linked style template folder (or ./양식 시방서/) and re-analyze."""
    fname = Path(file.filename or "양식시방서.hwpx").name
    ext = Path(fname).suffix.lower()
    if ext not in STYLE_TEMPLATE_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"지원하지 않는 양식 파일 형식입니다 ({ext}). 지원: {', '.join(sorted(STYLE_TEMPLATE_EXTENSIONS))}",
        )
    st = get_style_template()
    if not (st["linked"] and st["exists"]):
        raise HTTPException(
            status_code=400,
            detail="먼저 양식 시방서 폴더를 연결한 뒤 파일을 추가해 주세요.",
        )
    target_dir = Path(st["folder_path"])
    dst = target_dir / fname
    dst.write_bytes(await file.read())
    return link_style_template_folder(str(target_dir), apply_to_ai=True)


@router.post("/browse-folder")
def api_browse_template_folder(body: BrowseFolderRequest) -> dict[str, Any]:
    """Open OS native folder selection dialog to link a style template folder."""
    st = get_style_template()
    if body.initial_dir and Path(body.initial_dir).exists():
        initial = body.initial_dir
    elif st["linked"] and st["exists"]:
        initial = st["folder_path"]
    else:
        initial = str(ROOT_DIR)

    script = (
        "import tkinter as tk, tkinter.filedialog as fd; "
        "root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True); "
        f"p = fd.askdirectory(title='양식 시방서 폴더 선택', initialdir={initial!r}); "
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
