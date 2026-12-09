"""Step 1 API: Custom folder configuration, native/web directory browser, scan/indexing, Vision analysis."""
from __future__ import annotations

import os
import string
import subprocess
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.config import (
    DEFAULT_PROJECT_DOCS_DIR,
    DEFAULT_REFERENCE_DIR,
    DEFAULT_SPECIAL_SOURCE_DIR,
    DEFAULT_STYLE_TEMPLATE_DIR,
    ROOT_DIR,
)
from app.database import (
    get_db,
    get_project_overview,
    get_settings,
    now_iso,
    rebuild_spec_fts,
    save_project_overview,
    update_settings,
)
from app.models.schemas import (
    BrowseFolderRequest,
    FolderConfigUpdate,
    NewProjectRequest,
    ProjectOverviewUpdate,
)
from app.parsers.indexer import (
    extract_project_overview_from_texts,
    get_indexed_codes,
    get_workspace_state,
    scan_workspace,
    scan_workspace_stream,
)
from app.parsers.pdf_parser import render_pdf_pages_png
from app.services.ai_client import GeminiClient

router = APIRouter(prefix="/api/workspace", tags=["workspace"])


@router.get("/state")
def api_workspace_state() -> dict[str, Any]:
    return get_workspace_state()


@router.post("/scan")
def api_scan_workspace(
    force: bool = Query(default=False),
    refresh_overview: bool = Query(default=True),
) -> dict[str, Any]:
    return scan_workspace(force=force, refresh_overview=refresh_overview)


@router.post("/scan-stream")
def api_scan_workspace_stream(
    force: bool = Query(default=False),
    refresh_overview: bool = Query(default=True),
) -> StreamingResponse:
    return StreamingResponse(
        scan_workspace_stream(force=force, refresh_overview=refresh_overview),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/new-project")
def api_new_project(body: NewProjectRequest) -> dict[str, Any]:
    """Start a fresh Landscape Specification project cleanly without deleting any user files on disk."""
    new_proj_dir: str | None = None
    if body.project_docs_dir is not None:
        raw = body.project_docs_dir.strip()
        if raw:
            p = Path(raw).expanduser()
            if not p.is_absolute():
                p = (ROOT_DIR / p).resolve()
            if not p.exists() or not p.is_dir():
                raise HTTPException(status_code=400, detail=f"지정한 조경공사 도서 폴더를 찾을 수 없습니다: {p}")
            new_proj_dir = str(p)
        else:
            new_proj_dir = ""

    ts = now_iso()
    with get_db() as conn:
        # 1. Clear TOC, chapters, special spec sections, and approval history
        conn.execute("DELETE FROM chapters")
        conn.execute("DELETE FROM toc_sections")
        conn.execute("DELETE FROM toc_chapters")
        conn.execute("DELETE FROM special_spec_sections")
        conn.execute("DELETE FROM special_spec_files")
        conn.execute("UPDATE special_spec_state SET source_dir = '', chapter_title = '특기시방서', updated_at = ? WHERE id = 1", (ts,))
        conn.execute("DELETE FROM approval_history")
        conn.execute("UPDATE toc_state SET approved = 0, approved_at = NULL, updated_at = ? WHERE id = 1", (ts,))

        # 2. Reset project overview (seeding optional new project name / client)
        conn.execute(
            """
            UPDATE project_overview SET
                project_name = ?,
                client = ?,
                designer = '',
                location = '',
                period = '',
                trades_json = '[]',
                planting_json = '[]',
                facilities_json = '[]',
                paving_json = '[]',
                drawings_json = '[]',
                special_notes = '',
                updated_at = ?
            WHERE id = 1
            """,
            (body.project_name.strip(), body.client.strip(), ts),
        )

        # 3. Clear cached project docs (and optionally reference specs index)
        conn.execute("DELETE FROM source_files WHERE category = 'project'")
        if not body.keep_reference_index:
            conn.execute("DELETE FROM spec_index")
            conn.execute("DELETE FROM source_files WHERE category = 'reference'")
            rebuild_spec_fts(conn)

        # 4. Optionally unlink style template folder
        if not body.keep_style_template:
            conn.execute(
                """
                UPDATE style_template SET
                    folder_path = '', file_path = '', file_name = '', ext = '',
                    parse_status = 'none', warning_msg = '', extracted_text = '',
                    files_json = '[]', style_profile_json = '{}', parsed_at = NULL
                WHERE id = 1
                """
            )

        # 5. Reset cover project-specific fields (and optionally design styling)
        if body.reset_cover_design:
            conn.execute(
                """
                UPDATE cover_config SET
                    template_id = 'official',
                    doc_type = '실시설계',
                    main_title = ?,
                    sub_title = '조경공사 시방서',
                    client_name = ?,
                    designer_name = '',
                    doc_number = '',
                    accent_color = '#1E3A5F',
                    border_style = 'double',
                    title_font_size = 28,
                    text_align = 'center',
                    client_logo_path = '',
                    designer_logo_path = '',
                    saved_for_merge = 0,
                    updated_at = ?
                WHERE id = 1
                """,
                (body.project_name.strip(), body.client.strip(), ts),
            )
        else:
            conn.execute(
                """
                UPDATE cover_config SET
                    main_title = ?,
                    client_name = ?,
                    designer_name = '',
                    doc_number = '',
                    saved_for_merge = 0,
                    updated_at = ?
                WHERE id = 1
                """,
                (body.project_name.strip(), body.client.strip(), ts),
            )

        # 6. Update project_docs_dir if specified
        if new_proj_dir is not None:
            conn.execute("UPDATE app_settings SET project_docs_dir = ?, updated_at = ? WHERE id = 1", (new_proj_dir, ts))

    return {
        "ok": True,
        "workspace": get_workspace_state(),
    }


@router.put("/folders")
def api_update_folders(body: FolderConfigUpdate, scan: bool = Query(default=True)) -> dict[str, Any]:
    updates: dict[str, Any] = {}
    if body.reference_dir is not None:
        raw = body.reference_dir.strip()
        if raw:
            p = Path(raw).expanduser()
            if not p.is_absolute():
                p = (ROOT_DIR / p).resolve()
            if not p.exists() or not p.is_dir():
                raise HTTPException(status_code=400, detail=f"참고 문서 폴더를 찾을 수 없습니다: {p}")
            updates["reference_dir"] = str(p)
        else:
            updates["reference_dir"] = ""
    if body.project_docs_dir is not None:
        raw = body.project_docs_dir.strip()
        if raw:
            p = Path(raw).expanduser()
            if not p.is_absolute():
                p = (ROOT_DIR / p).resolve()
            if not p.exists() or not p.is_dir():
                raise HTTPException(status_code=400, detail=f"조경공사 도서 폴더를 찾을 수 없습니다: {p}")
            updates["project_docs_dir"] = str(p)
        else:
            updates["project_docs_dir"] = ""
    if body.include_subfolders is not None:
        updates["include_subfolders"] = body.include_subfolders

    update_settings(updates)
    return scan_workspace(force=False, refresh_overview=True) if scan else get_workspace_state()


@router.post("/folders/reset")
def api_reset_folders(target: str = Query(default="all", pattern="^(all|reference|project)$")) -> dict[str, Any]:
    updates: dict[str, Any] = {}
    if target in ("all", "reference"):
        updates["reference_dir"] = ""
    if target in ("all", "project"):
        updates["project_docs_dir"] = ""
    update_settings(updates)
    return scan_workspace(force=False, refresh_overview=True)


@router.post("/browse-folder")
def api_browse_folder(body: BrowseFolderRequest) -> dict[str, Any]:
    """Open OS native folder selection dialog in an isolated subprocess."""
    settings = get_settings()
    if body.initial_dir and Path(body.initial_dir).exists():
        initial = body.initial_dir
    elif body.target == "reference" and settings["effective_reference_dir"] and Path(settings["effective_reference_dir"]).exists():
        initial = settings["effective_reference_dir"]
    elif body.target != "reference" and settings["effective_project_docs_dir"] and Path(settings["effective_project_docs_dir"]).exists():
        initial = settings["effective_project_docs_dir"]
    else:
        initial = str(ROOT_DIR)

    title = "참고 문서 폴더 선택" if body.target == "reference" else "조경공사 도서 폴더 선택"
    script = (
        "import tkinter as tk, tkinter.filedialog as fd, sys; "
        "root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True); "
        f"p = fd.askdirectory(title={title!r}, initialdir={initial!r}); "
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
        raise HTTPException(
            status_code=500,
            detail=f"OS 폴더 선택 창을 열 수 없습니다. 웹 폴더 탐색기를 이용해 주세요. ({exc})",
        )


def _build_quick_links(include_drives: bool) -> list[dict[str, str]]:
    links: list[dict[str, str]] = []
    if include_drives:
        links.append({"name": "드라이브 목록", "path": ""})
    links.append({"name": "프로젝트 루트", "path": str(ROOT_DIR)})
    settings = get_settings()
    candidates = [
        ("연결된 참고 시방서", settings["effective_reference_dir"]),
        ("연결된 공사 도서", settings["effective_project_docs_dir"]),
    ]
    seen = {str(ROOT_DIR)}
    for label, raw_p in candidates:
        if raw_p and raw_p not in seen and Path(raw_p).exists() and Path(raw_p).is_dir():
            links.append({"name": label, "path": raw_p})
            seen.add(raw_p)
    return links


@router.get("/list-dirs")
def api_list_dirs(path: str = Query(default="")) -> dict[str, Any]:
    """In-app local directory browser API (works without OS dialog popups)."""
    raw = path.strip()
    if not raw:
        # List available drives on Windows, or root on POSIX
        if os.name == "nt":
            drives = []
            for letter in string.ascii_uppercase:
                drive = Path(f"{letter}:\\")
                if drive.exists():
                    drives.append({"name": f"{letter}:\\", "path": str(drive)})
            return {
                "current_path": "",
                "parent_path": "",
                "quick_links": _build_quick_links(include_drives=False),
                "directories": drives,
                "file_count": 0,
            }
        raw = "/"

    target = Path(raw).expanduser()
    if not target.exists() or not target.is_dir():
        raise HTTPException(status_code=404, detail=f"폴더를 찾을 수 없습니다: {raw}")

    dirs: list[dict[str, str]] = []
    file_count = 0
    try:
        for entry in sorted(target.iterdir(), key=lambda p: p.name.lower()):
            if entry.name.startswith("."):
                continue
            try:
                if entry.is_dir():
                    dirs.append({"name": entry.name, "path": str(entry.resolve())})
                elif entry.is_file():
                    file_count += 1
            except PermissionError:
                continue
    except PermissionError:
        raise HTTPException(status_code=403, detail=f"접근 권한이 없는 폴더입니다: {target}")

    parent = str(target.parent.resolve()) if target.parent != target else ""
    return {
        "current_path": str(target.resolve()),
        "parent_path": parent,
        "quick_links": _build_quick_links(include_drives=True),
        "directories": dirs,
        "file_count": file_count,
    }


@router.get("/codes")
def api_get_indexed_codes(q: str = Query(default="")) -> dict[str, Any]:
    codes = get_indexed_codes()
    if q.strip():
        ql = q.strip().lower()
        codes = [
            c
            for c in codes
            if ql in c["code"].lower() or ql in c["title"].lower() or ql in c["authority"].lower()
        ]
    return {"codes": codes}


@router.get("/files/{file_id}/preview")
def api_preview_file(file_id: int) -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, file_name, rel_path, ext, parse_status, warning_msg, extracted_text FROM source_files WHERE id = ?",
            (file_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="파일을 찾을 수 없습니다.")
    data = dict(row)
    data["extracted_text"] = (data["extracted_text"] or "")[:20000]
    return data


@router.get("/overview")
def api_get_overview() -> dict[str, Any]:
    return get_project_overview()


@router.put("/overview")
def api_update_overview(body: ProjectOverviewUpdate) -> dict[str, Any]:
    return save_project_overview(body.model_dump(exclude_none=True))


@router.post("/files/{file_id}/vision")
def api_vision_analyze_pdf(file_id: int, max_pages: int = Query(default=4, ge=1, le=10)) -> dict[str, Any]:
    """Run Gemini Vision OCR/analysis on scanned landscape drawing PDFs."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM source_files WHERE id = ?", (file_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="파일을 찾을 수 없습니다.")
    if row["ext"].lower() != ".pdf":
        raise HTTPException(status_code=400, detail="Vision 분석은 PDF 도면 파일만 지원합니다.")

    ai = GeminiClient()
    if not ai.vision_available:
        raise HTTPException(status_code=400, detail="Vision 도면 분석은 ⚙ 설정에서 구글 계정 로그인(Antigravity CLI) 또는 Gemini API Key를 연결해야 사용할 수 있습니다.")

    images = render_pdf_pages_png(row["file_path"], max_pages=max_pages)
    prompt = (
        "당신은 대한민국 조경설계 도면 판독 전문가입니다. 첨부된 조경 도면 이미지에서 다음 정보를 구조화해 추출하세요:\n"
        "1. 공사명, 발주처, 설계사, 도면번호(예: LA-001)\n"
        "2. 식재 수종 및 규격표(수종명, H/W/R/B 규격, 수량)\n"
        "3. 조경시설물 목록 및 규격(퍼걸러, 벤치, 안내판, 놀이시설 등)\n"
        "4. 포장재 종류 및 단면 구성(두께, 기초 콘크리트/모르타르 등)\n"
        "5. 도면 주기(NOTES) 및 특기 시공조건\n"
        "마크다운 텍스트와 표로 명확하게 정리하세요."
    )
    vision_text = ai.analyze_images(images, prompt)
    combined = ((row["extracted_text"] or "") + "\n\n### [Vision 도면 분석 결과]\n" + vision_text).strip()

    with get_db() as conn:
        conn.execute(
            "UPDATE source_files SET extracted_text=?, vision_analyzed=1, parse_status='parsed', warning_msg='', parsed_at=? WHERE id=?",
            (combined, now_iso(), file_id),
        )
        proj_rows = conn.execute(
            "SELECT file_name, extracted_text FROM source_files WHERE category = 'project' AND extracted_text != ''"
        ).fetchall()

    extracted = extract_project_overview_from_texts(
        [{"file_name": r["file_name"], "text": r["extracted_text"]} for r in proj_rows]
    )
    current = get_project_overview()
    merged: dict[str, Any] = {}
    for k in ("trades", "planting", "facilities", "paving", "drawings"):
        merged[k] = list(dict.fromkeys([*current.get(k, []), *extracted.get(k, [])]))
    for k in ("project_name", "client", "designer", "location", "period"):
        if not current.get(k) and extracted.get(k):
            merged[k] = extracted[k]
    save_project_overview(merged)

    return {
        "file_id": file_id,
        "vision_text": vision_text,
        "workspace": get_workspace_state(),
    }
