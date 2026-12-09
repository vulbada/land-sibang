"""Special Specifications (특기시방서) service: source folder scanner, section CRUD, and SSE AI generator."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Iterator

from app.config import DEFAULT_SPECIAL_SOURCE_DIR, ROOT_DIR, SPECIAL_SOURCE_EXTENSIONS
from app.database import get_db, get_project_overview, get_settings, now_iso, record_history
from app.parsers.indexer import parse_any_document
from app.services.ai_chat_service import build_chat_guidance_prompt_block
from app.services.ai_client import GeminiClient
from app.services.style_template_service import build_style_prompt_block
from app.utils.text_clean import sanitize_spec_text

SPECIAL_SYSTEM_INSTRUCTION = """당신은 대한민국 조경공사 특기시방서(관급자재·사급자재·특수공법·제작설치 시설물 규격서) 수석 기술사입니다.
제공된 [특기 시방 원문자료]에 명시된 실제 제품 규격, 치수, 재질, 성능 기준, 시험·인증 조건(KS/KC/물품식별번호 등), 제작·설치·검수 및 하자보수 기준을 누락 없이 반영하여 현장 적용 가능한 특기시방서를 작성합니다.

[필수 작성 원칙]
1. 반드시 [특기 시방 원문자료]의 실제 치수·재질·성능·모델·시험기준을 근거로 구체적으로 서술하고, 원문에 없는 임의 규격이나 존재하지 않는 KCS 코드를 지어내지 마세요.
2. 표준 3단 구성(`### 1. 일반사항`, `### 2. 자재 및 규격`, `### 3. 시공 및 검수`)과 계층 번호체계(`1.1` → `(1)` → `①` → `가.`)를 엄격히 준수하세요.
3. 주요 제원·재질·성능·시험기준은 반드시 깔끔한 마크다운 표로 정리하세요.
4. 당해 공사명·발주처·도면번호 등 현장 정보를 본문에 자연스럽게 반영하세요.
"""


def _collect_special_files(folder: Path, recursive: bool) -> list[Path]:
    if not folder.exists() or not folder.is_dir():
        return []
    found: list[Path] = []
    if recursive:
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
            for fname in files:
                if fname.startswith(("~$", ".")):
                    continue
                p = Path(root) / fname
                if p.suffix.lower() in SPECIAL_SOURCE_EXTENSIONS:
                    found.append(p)
    else:
        for p in folder.iterdir():
            if p.is_file() and not p.name.startswith(("~$", ".")) and p.suffix.lower() in SPECIAL_SOURCE_EXTENSIONS:
                found.append(p)
    return sorted(found, key=lambda x: str(x).lower())


def get_special_spec_state() -> dict[str, Any]:
    with get_db() as conn:
        st_row = conn.execute("SELECT * FROM special_spec_state WHERE id = 1").fetchone()
        file_rows = conn.execute(
            """
            SELECT id, file_path, rel_path, file_name, ext, size_bytes,
                   parse_status, warning_msg, parsed_at, LENGTH(extracted_text) AS text_length
            FROM special_spec_files
            ORDER BY rel_path
            """
        ).fetchall()
        sec_rows = conn.execute(
            """
            SELECT id, section_no, title, description, mapped_files_json, sort_order,
                   status, content_md, reference_logs_json, approved_at, updated_at
            FROM special_spec_sections
            ORDER BY sort_order, section_no, id
            """
        ).fetchall()

    st = dict(st_row) if st_row else {"chapter_title": "특기시방서", "source_dir": "", "include_subfolders": 1}
    src_dir = st.get("source_dir") or ""
    exists = bool(src_dir and Path(src_dir).exists() and Path(src_dir).is_dir())

    sections: list[dict[str, Any]] = []
    for r in sec_rows:
        md = r["content_md"] or ""
        sections.append(
            {
                "id": r["id"],
                "section_no": r["section_no"],
                "title": r["title"],
                "description": r["description"],
                "mapped_files": json.loads(r["mapped_files_json"] or "[]"),
                "sort_order": r["sort_order"],
                "status": r["status"],
                "content_length": len(md),
                "content_preview": md[:260],
                "reference_logs": json.loads(r["reference_logs_json"] or "[]"),
                "approved_at": r["approved_at"],
                "updated_at": r["updated_at"],
            }
        )

    return {
        "chapter_title": st.get("chapter_title") or "특기시방서",
        "linked": bool(src_dir),
        "exists": exists,
        "source_dir": src_dir,
        "source_dir_name": Path(src_dir).name if src_dir else "",
        "default_source_dir": str(DEFAULT_SPECIAL_SOURCE_DIR) if DEFAULT_SPECIAL_SOURCE_DIR.exists() else "",
        "include_subfolders": bool(st.get("include_subfolders", 1)),
        "files": [dict(f) for f in file_rows],
        "sections": sections,
    }


def update_special_spec_config(
    chapter_title: str | None = None,
    source_dir: str | None = None,
    include_subfolders: bool | None = None,
    scan: bool = True,
) -> dict[str, Any]:
    ts = now_iso()
    resolved_dir: str | None = None
    if source_dir is not None:
        raw = source_dir.strip()
        if raw:
            p = Path(raw).expanduser()
            if not p.is_absolute():
                p = (ROOT_DIR / p).resolve()
            if not p.exists() or not p.is_dir():
                raise FileNotFoundError(f"특기 시방 원문자료 폴더를 찾을 수 없습니다: {p}")
            resolved_dir = str(p)
        else:
            resolved_dir = ""

    with get_db() as conn:
        if chapter_title is not None:
            conn.execute(
                "UPDATE special_spec_state SET chapter_title = ?, updated_at = ? WHERE id = 1",
                (chapter_title.strip() or "특기시방서", ts),
            )
        if resolved_dir is not None:
            conn.execute(
                "UPDATE special_spec_state SET source_dir = ?, updated_at = ? WHERE id = 1",
                (resolved_dir, ts),
            )
            if not resolved_dir:
                conn.execute("DELETE FROM special_spec_files")
        if include_subfolders is not None:
            conn.execute(
                "UPDATE special_spec_state SET include_subfolders = ?, updated_at = ? WHERE id = 1",
                (1 if include_subfolders else 0, ts),
            )

    if scan and (resolved_dir or (resolved_dir is None and include_subfolders is not None)):
        return scan_special_source_folder(force=False)
    return get_special_spec_state()


def scan_special_source_folder(force: bool = False) -> dict[str, Any]:
    """Scan all spec/규격서 documents inside the linked '특기 시방 원문자료' folder."""
    state = get_special_spec_state()
    src_str = state["source_dir"]
    if not src_str:
        return state
    folder = Path(src_str)
    if not folder.exists() or not folder.is_dir():
        raise FileNotFoundError(f"특기 시방 원문자료 폴더를 찾을 수 없습니다: {folder}")

    files = _collect_special_files(folder, state["include_subfolders"])
    current_paths = {str(p.resolve()) for p in files}

    with get_db() as conn:
        existing_rows = conn.execute("SELECT id, file_path, mtime, size_bytes, parse_status FROM special_spec_files").fetchall()
        existing_map = {r["file_path"]: dict(r) for r in existing_rows}
        for old_path, old_row in existing_map.items():
            if old_path not in current_paths:
                conn.execute("DELETE FROM special_spec_files WHERE id = ?", (old_row["id"],))

    for fpath in files:
        abs_str = str(fpath.resolve())
        try:
            rel_str = str(fpath.resolve().relative_to(folder.resolve()))
        except ValueError:
            rel_str = fpath.name
        stat = fpath.stat()
        prev = existing_map.get(abs_str)
        needs_parse = (
            force
            or prev is None
            or abs(prev["mtime"] - stat.st_mtime) > 0.01
            or prev["size_bytes"] != stat.st_size
            or prev["parse_status"] == "pending"
        )
        if not needs_parse:
            continue

        parsed = parse_any_document(fpath)
        ts = now_iso()
        with get_db() as conn:
            if prev is None:
                conn.execute(
                    """
                    INSERT INTO special_spec_files
                    (file_path, rel_path, file_name, ext, size_bytes, mtime,
                     parse_status, warning_msg, extracted_text, parsed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        abs_str,
                        rel_str,
                        fpath.name,
                        fpath.suffix.lower(),
                        stat.st_size,
                        stat.st_mtime,
                        parsed["status"],
                        parsed["warning"],
                        parsed["text"][:120000],
                        ts,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE special_spec_files SET
                        rel_path=?, file_name=?, ext=?, size_bytes=?, mtime=?,
                        parse_status=?, warning_msg=?, extracted_text=?, parsed_at=?
                    WHERE id=?
                    """,
                    (
                        rel_str,
                        fpath.name,
                        fpath.suffix.lower(),
                        stat.st_size,
                        stat.st_mtime,
                        parsed["status"],
                        parsed["warning"],
                        parsed["text"][:120000],
                        ts,
                        prev["id"],
                    ),
                )

    return get_special_spec_state()


def get_special_file_preview(file_id: int) -> dict[str, Any] | None:
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, file_name, rel_path, ext, parse_status, warning_msg, extracted_text FROM special_spec_files WHERE id = ?",
            (file_id,),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["extracted_text"] = (d["extracted_text"] or "")[:20000]
    return d


def _renumber_sections(conn) -> None:
    rows = conn.execute("SELECT id FROM special_spec_sections ORDER BY sort_order, id").fetchall()
    for idx, r in enumerate(rows, start=1):
        conn.execute("UPDATE special_spec_sections SET section_no = ?, sort_order = ? WHERE id = ?", (idx, idx, r["id"]))


def create_special_section(title: str, description: str = "", mapped_files: list[str] | None = None) -> dict[str, Any]:
    ts = now_iso()
    with get_db() as conn:
        max_order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) AS m FROM special_spec_sections").fetchone()["m"]
        next_no = max_order + 1
        cur = conn.execute(
            """
            INSERT INTO special_spec_sections
            (section_no, title, description, mapped_files_json, sort_order, status, content_md, updated_at)
            VALUES (?, ?, ?, ?, ?, 'pending', '', ?)
            """,
            (next_no, title.strip(), description.strip(), json.dumps(mapped_files or [], ensure_ascii=False), next_no, ts),
        )
        new_id = cur.lastrowid
        _renumber_sections(conn)
    return get_special_section_detail(new_id)  # type: ignore


def update_special_section_meta(
    section_id: int,
    title: str | None = None,
    description: str | None = None,
    mapped_files: list[str] | None = None,
) -> dict[str, Any]:
    ts = now_iso()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM special_spec_sections WHERE id = ?", (section_id,)).fetchone()
        if not row:
            raise ValueError("존재하지 않는 특기시방서 절입니다.")
        conn.execute(
            """
            UPDATE special_spec_sections SET
                title = ?,
                description = ?,
                mapped_files_json = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                title.strip() if title is not None else row["title"],
                description.strip() if description is not None else row["description"],
                json.dumps(mapped_files, ensure_ascii=False) if mapped_files is not None else row["mapped_files_json"],
                ts,
                section_id,
            ),
        )
    return get_special_section_detail(section_id)  # type: ignore


def delete_special_section(section_id: int) -> dict[str, Any]:
    with get_db() as conn:
        conn.execute("DELETE FROM special_spec_sections WHERE id = ?", (section_id,))
        _renumber_sections(conn)
    return get_special_spec_state()


def reorder_special_sections(ordered_ids: list[int]) -> dict[str, Any]:
    with get_db() as conn:
        for idx, sid in enumerate(ordered_ids, start=1):
            conn.execute("UPDATE special_spec_sections SET section_no = ?, sort_order = ? WHERE id = ?", (idx, idx, sid))
    return get_special_spec_state()


def suggest_sections_from_source_files() -> dict[str, Any]:
    """Auto-suggest special-spec sections grouped from linked '특기 시방 원문자료' filenames."""
    state = get_special_spec_state()
    files = state["files"]
    if not files:
        raise ValueError("연결된 '특기 시방 원문자료' 폴더에 파일이 없습니다. 먼저 원문자료 폴더를 연결해 주세요.")

    existing_titles = {s["title"] for s in state["sections"]}
    grouped: dict[str, list[str]] = {}
    for f in files:
        stem = Path(f["file_name"]).stem
        # Clean leading numbering/suffixes like "01_", "_견적서", "_규격서", "(수정)"
        clean = re.sub(r"^\d+[\.\-_\s]+", "", stem)
        clean = re.sub(r"[\s_\-]*(견적서|규격서|시방서|특기시방서|카탈로그|도면|상세도|물품식별번호|최종|수정)$", "", clean).strip(" _-()")
        if not clean:
            clean = stem
        grouped.setdefault(clean, []).append(f["rel_path"])

    for title, rels in grouped.items():
        if title in existing_titles:
            continue
        create_special_section(
            title=title,
            description=f"원문자료({', '.join(rels[:3])}) 기반 특기시방",
            mapped_files=rels,
        )
    return get_special_spec_state()


def get_special_section_detail(section_id: int) -> dict[str, Any] | None:
    with get_db() as conn:
        r = conn.execute("SELECT * FROM special_spec_sections WHERE id = ?", (section_id,)).fetchone()
        st = conn.execute("SELECT chapter_title FROM special_spec_state WHERE id = 1").fetchone()
    if not r:
        return None
    return {
        "id": r["id"],
        "section_no": r["section_no"],
        "chapter_title": st["chapter_title"] if st else "특기시방서",
        "title": r["title"],
        "description": r["description"],
        "mapped_files": json.loads(r["mapped_files_json"] or "[]"),
        "sort_order": r["sort_order"],
        "status": r["status"],
        "content_md": r["content_md"] or "",
        "reference_logs": json.loads(r["reference_logs_json"] or "[]"),
        "approved_at": r["approved_at"],
        "updated_at": r["updated_at"],
    }


def save_special_section_content(section_id: int, content_md: str) -> dict[str, Any]:
    clean_md = sanitize_spec_text(content_md)
    ts = now_iso()
    with get_db() as conn:
        cur = conn.execute("SELECT status FROM special_spec_sections WHERE id = ?", (section_id,)).fetchone()
        if not cur:
            raise ValueError("존재하지 않는 특기시방서 절입니다.")
        new_status = cur["status"] if cur["status"] == "approved" else "draft"
        conn.execute(
            "UPDATE special_spec_sections SET content_md = ?, status = ?, updated_at = ? WHERE id = ?",
            (clean_md, new_status, ts, section_id),
        )
    return get_special_section_detail(section_id)  # type: ignore


def set_special_section_approval(section_id: int, approved: bool, note: str = "") -> dict[str, Any]:
    detail = get_special_section_detail(section_id)
    if not detail:
        raise ValueError("존재하지 않는 특기시방서 절입니다.")
    if approved and not detail["content_md"].strip():
        raise ValueError("본문이 작성되지 않은 절은 승인할 수 없습니다.")
    ts = now_iso()
    with get_db() as conn:
        conn.execute(
            "UPDATE special_spec_sections SET status = ?, approved_at = ?, updated_at = ? WHERE id = ?",
            ("approved" if approved else "draft", ts if approved else None, ts, section_id),
        )
    record_history("special_section", section_id, "approved" if approved else "unlocked", note)
    return get_special_section_detail(section_id)  # type: ignore


def _retrieve_special_source_docs(section: dict[str, Any]) -> list[dict[str, str]]:
    """Retrieve mapped files from '특기 시방 원문자료' first, then keyword-matched files from the folder."""
    mapped = set(section.get("mapped_files") or [])
    tokens = [t for t in re.split(r"[\s,/·\(\)\-_]+", f"{section['title']} {section.get('description', '')}") if len(t) >= 2]

    with get_db() as conn:
        rows = conn.execute(
            "SELECT rel_path, file_name, extracted_text FROM special_spec_files WHERE extracted_text != '' ORDER BY rel_path"
        ).fetchall()

    selected: list[dict[str, str]] = []
    seen: set[str] = set()

    # 1. Explicitly mapped files for this section
    for r in rows:
        if r["rel_path"] in mapped or r["file_name"] in mapped:
            seen.add(r["rel_path"])
            selected.append({"rel_path": r["rel_path"], "text": (r["extracted_text"] or "")[:7000]})

    # 2. Keyword matching across remaining files in the linked special-spec folder
    if len(selected) < 5:
        scored: list[tuple[int, dict[str, str]]] = []
        for r in rows:
            if r["rel_path"] in seen:
                continue
            blob = f"{r['rel_path']}\n{(r['extracted_text'] or '')[:4000]}"
            score = sum(3 if tok in r["rel_path"] else (1 if tok in blob else 0) for tok in tokens)
            if score > 0:
                scored.append((score, {"rel_path": r["rel_path"], "text": (r["extracted_text"] or "")[:5000]}))
        scored.sort(key=lambda x: x[0], reverse=True)
        for _, item in scored[: 5 - len(selected)]:
            seen.add(item["rel_path"])
            selected.append(item)

    # 3. Fallback: if nothing matched by keyword, include first 2 files from linked folder as general reference
    if not selected and rows:
        for r in rows[:2]:
            selected.append({"rel_path": r["rel_path"], "text": (r["extracted_text"] or "")[:4500]})

    return selected


def _offline_special_section_draft(
    section: dict[str, Any],
    source_docs: list[dict[str, str]],
    overview: dict[str, Any],
) -> str:
    project_name = overview.get("project_name") or "당해 조경공사"
    client = overview.get("client") or "발주기관"
    drawings = ", ".join(overview.get("drawings", [])[:8]) or "해당 시설물 설계도면"
    src_list = "\n".join(f"① {d['rel_path']}" for d in source_docs) or "① 당해 공사 설계도면 및 자재 규격서"

    excerpt_lines = []
    for d in source_docs[:2]:
        snip = sanitize_spec_text(d["text"])[:450].replace("\n", " ")
        excerpt_lines.append(f"① 원문자료 발췌({d['rel_path']}): {snip}")
    excerpt_block = ("\n" + "\n".join(excerpt_lines)) if excerpt_lines else ""

    sec_title = f"제{section['section_no']}절 {section['title']}"
    desc_line = f"\n(2) 특기 요구사항: {section['description']}" if section.get("description") else ""
    return f"""## {sec_title}

### 1. 일반사항

1.1 적용범위
(1) 이 특기시방서는 **{project_name}**({client} 발주)에 적용되는 **{section['title']}**의 제작, 자재 반입, 현장 설치, 시험 및 검수에 적용한다.{desc_line}
(2) 일반시방서와 본 특기시방서 내용이 상이한 경우 본 특기시방서 및 설계도면({drawings})을 우선 적용한다.

1.2 참조 특기 시방 원문자료
(1) 본 절은 연결된 특기 시방 원문자료 폴더의 아래 규격서·자료를 근거로 작성한다.
{src_list}

1.3 제출물
(1) 수급인은 제작 착수 전 제작도면(Shop Drawing), 자재공급원 승인서, 공인시험성적서 및 품질보증서를 제출하여 공사감독자의 승인을 받아야 한다.
① 관급·사급 자재 반입 전 물품식별번호, KS/KC 인증서 및 견본품을 확인한다.

### 2. 자재 및 규격

2.1 주요 제원 및 품질 기준
(1) 자재 및 제품의 치수·재질·성능은 연결된 특기 시방 원문자료 및 설계도면 기준을 충족하는 신품을 사용한다.

| 항목 | 적용 기준 | 검수 및 확인 방법 |
| --- | --- | --- |
| 품명 및 규격 | {section['title']} (원문 규격서 및 도면 치수 일치) | 납품서·규격서 대조 및 치수 실측 |
| 주요 재질·마감 | 원문 규격서 지정 재질, 방청·방부·분체도장 기준 준수 | 재질증명서 및 공인시험성적서 확인 |
| 안전·성능 인증 | KS/KC 또는 동등 이상 공인 인증 충족 | 인증서 원본 대조 및 현장 육안검수 |

2.2 원문자료 핵심 규격 참조{excerpt_block}

### 3. 시공 및 검수

3.1 시공준비 및 기초설치
(1) 설치 위치 및 레벨을 설계도면({drawings})에 따라 정밀 측량하고 지장물 유무를 확인한다.
① 기초콘크리트 및 앵커 정착은 도면 규격에 맞춰 수직·수평을 확보하고 충분히 양생한다.

3.2 조립설치, 시운전 및 준공검수
(1) 모든 체결부·접합부·마감부는 풀림, 날카로운 모서리, 도장 손상이 없도록 정밀 시공한다.
① 설비·기능성 시설물은 시운전 및 기능시험을 완료하고, 유지관리 매뉴얼과 하자보증서를 발주처에 인계한다.
가. 시공 완료 후 주변 정리정돈 및 보양 조치를 마친 뒤 공사감독자의 준공검사를 받는다.
"""


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def generate_special_section_stream(section_id: int, use_ai: bool = True) -> Iterator[str]:
    """Stream SSE generation for a single Special Specification section grounded in '특기 시방 원문자료'."""
    section = get_special_section_detail(section_id)
    if not section:
        yield _sse("error", {"message": f"특기시방서 절(ID {section_id})을 찾을 수 없습니다."})
        return

    overview = get_project_overview()
    ai = GeminiClient()
    ai_enabled = use_ai and ai.available

    with get_db() as conn:
        conn.execute(
            "UPDATE special_spec_sections SET status = 'generating', updated_at = ? WHERE id = ?",
            (now_iso(), section_id),
        )

    logs: list[dict[str, Any]] = []
    yield _sse("progress", {"percent": 10, "stage": f"제{section['section_no']}절 {section['title']} 원문자료 검색 중..."})

    source_docs = _retrieve_special_source_docs(section)
    for d in source_docs:
        entry = {"type": "special_source", "file": d["rel_path"], "message": f"특기 시방 원문자료 참조: {d['rel_path']}"}
        logs.append(entry)
        yield _sse("log", entry)

    style_block, style_label = build_style_prompt_block()
    if style_label:
        st_entry = {"type": "style_template", "file": style_label, "message": f"양식 시방서 스타일 참고: {style_label}"}
        logs.append(st_entry)
        yield _sse("log", st_entry)

    chat_block, chat_labels = build_chat_guidance_prompt_block(target_hint=f"특기시방서 {section['title']}")
    if chat_labels:
        cg_entry = {
            "type": "chat_guidance",
            "file": ", ".join(chat_labels[:3]),
            "message": f"AI 대화 지침 자동 반영({len(chat_labels)}개 대화): {', '.join(chat_labels[:3])}",
        }
        logs.append(cg_entry)
        yield _sse("log", cg_entry)

    source_context = "\n\n".join(
        f"[특기 원문자료: {d['rel_path']}]\n{d['text'][:4500]}" for d in source_docs
    ) or "(연결된 특기 시방 원문자료 없음 — 당해 공사 도서 개요를 바탕으로 표준 특기시방 초안 작성)"

    yield _sse("progress", {"percent": 30, "stage": f"제{section['section_no']}절 {section['title']} 특기시방서 본문 작성 중..."})

    md_text = ""
    if ai_enabled:
        prompt = f"""다음 [특기 시방 원문자료]를 참조하여 당해 조경공사의 **제{section['section_no']}절 {section['title']}** 특기시방서를 상세하고 실무적으로 작성하세요.

[작성 대상 절]
- 장명: {section['chapter_title']}
- 절명: 제{section['section_no']}절 {section['title']}
- 사용자 세부 지시/메모: {section.get('description') or '없음'}

[당해 공사 개요]
- 공사명: {overview.get('project_name') or '미지정'}
- 발주처: {overview.get('client') or '미지정'}
- 도면번호: {', '.join(overview.get('drawings', [])[:20]) or '없음'}
- 관련 시설물: {', '.join(overview.get('facilities', [])[:20]) or '없음'}
- 관련 포장재: {', '.join(overview.get('paving', [])[:15]) or '없음'}

[특기 시방 원문자료 발췌 (가장 중요 — 규격·재질·치수·성능·인증·시공기준을 정확히 반영)]
{source_context}

{style_block}

{chat_block}

[출력 형식]
- 반드시 `## 제{section['section_no']}절 {section['title']}`로 시작하세요.
- 반드시 `### 1. 일반사항`, `### 2. 자재 및 규격`, `### 3. 시공 및 검수` 3단 구성을 포함하세요.
- 주요 제원·재질·성능·시험기준은 마크다운 표로 정리하고, 계층번호 `1.1` → `(1)` → `①` → `가.`를 엄격히 준수하세요.
"""
        buf: list[str] = []
        try:
            for token in ai.stream_text(prompt, system_instruction=SPECIAL_SYSTEM_INSTRUCTION):
                buf.append(token)
                yield _sse("chunk", {"text": token})
            md_text = "".join(buf).strip()
        except Exception as exc:
            warn_log = {"type": "warning", "message": f"Gemini 호출 오류로 원문자료 기반 초안 모드로 대체합니다: {exc}"}
            logs.append(warn_log)
            yield _sse("log", warn_log)
            md_text = ""

    if not md_text:
        if not ai_enabled:
            info_log = {"type": "info", "message": "오프라인 모드 — 연결된 특기 시방 원문자료 기반 표준 초안을 작성합니다."}
            logs.append(info_log)
            yield _sse("log", info_log)
        md_text = _offline_special_section_draft(section, source_docs, overview)
        yield _sse("chunk", {"text": md_text})

    clean_md = sanitize_spec_text(md_text)
    ts = now_iso()
    with get_db() as conn:
        conn.execute(
            """
            UPDATE special_spec_sections SET
                status = 'draft',
                content_md = ?,
                reference_logs_json = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (clean_md, json.dumps(logs, ensure_ascii=False), ts, section_id),
        )

    yield _sse("progress", {"percent": 100, "stage": f"제{section['section_no']}절 작성 완료"})
    yield _sse("done", {"section": get_special_section_detail(section_id)})


def revise_special_section_stream(section_id: int, instruction: str, use_ai: bool = True) -> Iterator[str]:
    """AI partial revision for a Special Specification section from its dedicated editor window."""
    section = get_special_section_detail(section_id)
    if not section:
        yield _sse("error", {"message": f"특기시방서 절(ID {section_id})을 찾을 수 없습니다."})
        return

    overview = get_project_overview()
    ai = GeminiClient()
    ai_enabled = use_ai and ai.available

    yield _sse("progress", {"percent": 15, "stage": "특기 시방 원문자료 및 수정 지시사항 대조 중..."})
    source_docs = _retrieve_special_source_docs(section)
    source_context = "\n\n".join(f"[{d['rel_path']}]\n{d['text'][:2500]}" for d in source_docs[:4])
    chat_block, _ = build_chat_guidance_prompt_block(target_hint=f"특기시방서 {section['title']} {instruction}")

    revised_md = ""
    if ai_enabled:
        prompt = f"""아래 기존 특기시방서 절 본문에 사용자의 [부분 수정 요청]을 정확히 반영하여 수정된 전체 절 본문(마크다운)을 출력하세요.

[사용자 수정 요청]
{instruction}

{chat_block}

[당해 공사 개요]
- 공사명: {overview.get('project_name') or '미지정'}
- 도면번호: {', '.join(overview.get('drawings', [])[:15]) or '없음'}

[참조 특기 시방 원문자료]
{source_context}

[기존 특기시방서 절 본문]
{section['content_md']}

[주의사항]
- 요청과 무관한 기존 규격표와 조항은 누락 없이 유지하세요.
- `1. 일반사항 / 2. 자재 및 규격 / 3. 시공 및 검수` 3단 구성 및 계층번호를 유지하세요.
"""
        buf: list[str] = []
        yield _sse("progress", {"percent": 40, "stage": "AI 부분 수정 반영 중..."})
        try:
            for token in ai.stream_text(prompt, system_instruction=SPECIAL_SYSTEM_INSTRUCTION):
                buf.append(token)
                yield _sse("chunk", {"text": token})
            revised_md = "".join(buf).strip()
        except Exception as exc:
            yield _sse("log", {"type": "warning", "message": f"Gemini 호출 오류({exc}) — 오프라인 보완 모드로 반영합니다."})
            revised_md = ""

    if not revised_md:
        addon = (
            f"\n\n### 보완 사항 (사용자 수정 요청 반영)\n\n"
            f"(1) 수정 지시사항 반영: {instruction}\n"
            f"① 연결된 특기 시방 원문자료 및 현장 설계도면을 기준으로 시공 전 감독자 검측을 완료한 후 적용한다.\n"
        )
        revised_md = (section["content_md"].rstrip() + addon).strip()
        yield _sse("chunk", {"text": revised_md})

    updated = save_special_section_content(section_id, revised_md)
    record_history("special_section", section_id, "revised", instruction[:200])
    yield _sse("progress", {"percent": 100, "stage": "부분 수정 완료"})
    yield _sse("done", {"section": updated})


def build_special_spec_chapter_dict(
    chapter_no: int,
    section_ids: list[int] | None = None,
    only_approved: bool = False,
) -> dict[str, Any] | None:
    """Assemble Special Specification sections into a unified chapter dict compatible with HWPX/DOCX/PDF builders."""
    state = get_special_spec_state()
    secs_out = []
    md_parts = [f"# 제{chapter_no}장 {state['chapter_title']}\n"]

    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM special_spec_sections ORDER BY sort_order, section_no, id"
        ).fetchall()

    id_filter = set(section_ids) if section_ids else None
    for r in rows:
        if id_filter is not None and r["id"] not in id_filter:
            continue
        if only_approved and r["status"] != "approved":
            continue
        md = (r["content_md"] or "").strip()
        if not md:
            continue
        secs_out.append(
            {
                "id": r["id"],
                "section_code": f"{chapter_no}.{r['section_no']}",
                "title": r["title"],
                "mapped_codes": ["특기시방"],
            }
        )
        md_parts.append(md)

    if not secs_out:
        return None

    return {
        "id": -1,
        "chapter_no": chapter_no,
        "title": state["chapter_title"],
        "mapped_codes": ["특기시방"],
        "sections": secs_out,
        "content_md": "\n\n".join(md_parts).strip(),
    }
