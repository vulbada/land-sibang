"""AI Chat workspace service: Antigravity-style foldered chats + automatic spec-writing guidance injection."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterator

from app.database import get_db, get_project_overview, get_settings, now_iso, save_project_overview
from app.parsers.indexer import (
    SPEC_CODE_RE,
    extract_project_overview_from_texts,
    get_indexed_codes,
    normalize_spec_code,
)
from app.parsers.pdf_parser import render_pdf_pages_png
from app.services.ai_client import GeminiClient, is_fatal_auth_error
from app.utils.text_clean import sanitize_spec_text

CHAT_SYSTEM_INSTRUCTION = """당신은 대한민국 조경공사 시방서(KCS 34 00 00 기반) 전담 AI 설계 어시스턴트입니다.
사용자가 오른쪽 AI 대화창에서 시방서 작성 방향, 공종별 시공 기준, 품질·자재 강화 사항, 특기 조건, 문체·구성 요구사항 등을 논의하면:
1. 아래 프롬프트에 직접 제공되는 **[연결된 4대 자료 폴더 현황 및 발췌 내용]** (① 공사 도서, ② 참고 시방서, ③ 양식 시방서, ④ 특기 시방 원문자료)과 프로젝트 개요·목차·장별 현황을 **직접 읽고 근거를 인용해** 실무적으로 답변하세요.
2. 프롬프트에 파일 목록과 추출·판독된 텍스트가 제공되므로, 절대 "PC 파일이나 PDF를 열람할 수 없다"고 단정하지 마세요. 단, 특정 폴더가 아직 미연결(0개)이거나 스캔 PDF의 일부 페이지 외 추가 페이지가 필요한 경우에만 그 사실을 정확히 안내하세요.
3. 존재하지 않는 KCS/LHCS/SMCS 표준코드를 임의로 지어내지 말고, [인덱싱된 참고 시방서 코드]에 있는 코드만 인용하세요.
4. 사용자가 특정 작성 방향이나 수정 지침을 지시하면, 핵심 반영 사항을 간결한 불릿으로 정리해 확인해 주고 "이후 목차·장별·특기시방서 AI 작성 시 자동으로 반영됩니다."라고 명확히 안내하세요.
5. 답변은 간결하고 구조화된 한국어 마크다운으로 작성하세요.
"""


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def get_chat_tree() -> dict[str, Any]:
    """Return foldered chat tree (Antigravity sidebar style) and active spec-guidance counts."""
    with get_db() as conn:
        folder_rows = conn.execute(
            "SELECT * FROM ai_chat_folders ORDER BY sort_order, id"
        ).fetchall()
        session_rows = conn.execute(
            """
            SELECT s.*,
                   (SELECT COUNT(*) FROM ai_chat_messages m WHERE m.session_id = s.id) AS message_count,
                   (SELECT COUNT(*) FROM ai_chat_messages m WHERE m.session_id = s.id AND m.pinned = 1) AS pinned_count,
                   (SELECT content FROM ai_chat_messages m WHERE m.session_id = s.id ORDER BY m.id DESC LIMIT 1) AS last_message
            FROM ai_chat_sessions s
            ORDER BY s.sort_order, s.updated_at DESC, s.id DESC
            """
        ).fetchall()

    sessions_by_folder: dict[int, list[dict[str, Any]]] = {}
    active_sessions_count = 0
    total_pinned_count = 0

    for r in session_rows:
        item = {
            "id": r["id"],
            "folder_id": r["folder_id"],
            "title": r["title"],
            "include_in_spec": bool(r["include_in_spec"]),
            "directive_summary": r["directive_summary"] or "",
            "sort_order": r["sort_order"],
            "message_count": int(r["message_count"] or 0),
            "pinned_count": int(r["pinned_count"] or 0),
            "last_message_preview": ((r["last_message"] or "").replace("\n", " "))[:90],
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }
        if item["include_in_spec"] and (item["message_count"] > 0 or item["directive_summary"].strip()):
            active_sessions_count += 1
            total_pinned_count += item["pinned_count"]
        sessions_by_folder.setdefault(r["folder_id"], []).append(item)

    folders: list[dict[str, Any]] = []
    for f in folder_rows:
        folders.append(
            {
                "id": f["id"],
                "name": f["name"],
                "collapsed": bool(f["collapsed"]),
                "sort_order": f["sort_order"],
                "created_at": f["created_at"],
                "updated_at": f["updated_at"],
                "sessions": sessions_by_folder.get(f["id"], []),
            }
        )

    return {
        "folders": folders,
        "active_guidance_sessions": active_sessions_count,
        "total_pinned_directives": total_pinned_count,
    }


def create_folder(name: str) -> dict[str, Any]:
    clean = name.strip()
    if not clean:
        raise ValueError("폴더 이름을 입력해 주세요.")
    ts = now_iso()
    with get_db() as conn:
        max_ord = conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM ai_chat_folders").fetchone()[0]
        cur = conn.execute(
            """
            INSERT INTO ai_chat_folders (name, collapsed, sort_order, created_at, updated_at)
            VALUES (?, 0, ?, ?, ?)
            """,
            (clean, max_ord + 1, ts, ts),
        )
        folder_id = cur.lastrowid
    return {"id": folder_id, "tree": get_chat_tree()}


def update_folder(folder_id: int, name: str | None = None, collapsed: bool | None = None) -> dict[str, Any]:
    ts = now_iso()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM ai_chat_folders WHERE id = ?", (folder_id,)).fetchone()
        if not row:
            raise ValueError("존재하지 않는 채팅 폴더입니다.")
        new_name = name.strip() if (name is not None and name.strip()) else row["name"]
        new_collapsed = (1 if collapsed else 0) if collapsed is not None else row["collapsed"]
        conn.execute(
            "UPDATE ai_chat_folders SET name = ?, collapsed = ?, updated_at = ? WHERE id = ?",
            (new_name, new_collapsed, ts, folder_id),
        )
    return get_chat_tree()


def delete_folder(folder_id: int) -> dict[str, Any]:
    with get_db() as conn:
        conn.execute("DELETE FROM ai_chat_folders WHERE id = ?", (folder_id,))
    return get_chat_tree()


def create_session(
    folder_id: int | None = None,
    title: str = "새 대화",
    include_in_spec: bool = True,
) -> dict[str, Any]:
    ts = now_iso()
    clean_title = title.strip() or "새 대화"
    with get_db() as conn:
        target_folder_id = folder_id
        if target_folder_id is not None:
            exists = conn.execute("SELECT id FROM ai_chat_folders WHERE id = ?", (target_folder_id,)).fetchone()
            if not exists:
                target_folder_id = None
        if target_folder_id is None:
            first = conn.execute("SELECT id FROM ai_chat_folders ORDER BY sort_order, id LIMIT 1").fetchone()
            if first:
                target_folder_id = first["id"]
            else:
                cur_f = conn.execute(
                    """
                    INSERT INTO ai_chat_folders (name, collapsed, sort_order, created_at, updated_at)
                    VALUES ('시방서 작성 방향', 0, 1, ?, ?)
                    """,
                    (ts, ts),
                )
                target_folder_id = cur_f.lastrowid

        max_ord = conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) FROM ai_chat_sessions WHERE folder_id = ?",
            (target_folder_id,),
        ).fetchone()[0]
        cur = conn.execute(
            """
            INSERT INTO ai_chat_sessions
            (folder_id, title, include_in_spec, directive_summary, sort_order, created_at, updated_at)
            VALUES (?, ?, ?, '', ?, ?, ?)
            """,
            (target_folder_id, clean_title, 1 if include_in_spec else 0, max_ord + 1, ts, ts),
        )
        session_id = cur.lastrowid
    detail = get_session_detail(session_id)
    assert detail is not None
    return {"session": detail, "tree": get_chat_tree()}


def get_session_detail(session_id: int) -> dict[str, Any] | None:
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT s.*, f.name AS folder_name
            FROM ai_chat_sessions s
            JOIN ai_chat_folders f ON f.id = s.folder_id
            WHERE s.id = ?
            """,
            (session_id,),
        ).fetchone()
        if not row:
            return None
        msgs = conn.execute(
            "SELECT * FROM ai_chat_messages WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
    return {
        "id": row["id"],
        "folder_id": row["folder_id"],
        "folder_name": row["folder_name"],
        "title": row["title"],
        "include_in_spec": bool(row["include_in_spec"]),
        "directive_summary": row["directive_summary"] or "",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "messages": [
            {
                "id": m["id"],
                "session_id": m["session_id"],
                "role": m["role"],
                "content": m["content"],
                "pinned": bool(m["pinned"]),
                "created_at": m["created_at"],
            }
            for m in msgs
        ],
    }


def update_session(
    session_id: int,
    title: str | None = None,
    folder_id: int | None = None,
    include_in_spec: bool | None = None,
    directive_summary: str | None = None,
) -> dict[str, Any]:
    ts = now_iso()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM ai_chat_sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            raise ValueError("존재하지 않는 대화입니다.")
        new_title = title.strip() if (title is not None and title.strip()) else row["title"]
        new_folder = row["folder_id"]
        if folder_id is not None:
            f_row = conn.execute("SELECT id FROM ai_chat_folders WHERE id = ?", (folder_id,)).fetchone()
            if not f_row:
                raise ValueError("이동 대상 폴더를 찾을 수 없습니다.")
            new_folder = folder_id
        new_inc = (1 if include_in_spec else 0) if include_in_spec is not None else row["include_in_spec"]
        new_summary = directive_summary.strip() if directive_summary is not None else (row["directive_summary"] or "")
        conn.execute(
            """
            UPDATE ai_chat_sessions
            SET title = ?, folder_id = ?, include_in_spec = ?, directive_summary = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_title, new_folder, new_inc, new_summary, ts, session_id),
        )
    detail = get_session_detail(session_id)
    assert detail is not None
    return {"session": detail, "tree": get_chat_tree()}


def delete_session(session_id: int) -> dict[str, Any]:
    with get_db() as conn:
        conn.execute("DELETE FROM ai_chat_sessions WHERE id = ?", (session_id,))
    return get_chat_tree()


def toggle_message_pin(message_id: int, pinned: bool) -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT session_id FROM ai_chat_messages WHERE id = ?", (message_id,)).fetchone()
        if not row:
            raise ValueError("존재하지 않는 메시지입니다.")
        conn.execute("UPDATE ai_chat_messages SET pinned = ? WHERE id = ?", (1 if pinned else 0, message_id))
        sid = row["session_id"]
    detail = get_session_detail(sid)
    assert detail is not None
    return {"session": detail, "tree": get_chat_tree()}


_QUERY_STOPWORDS = {
    "에서", "으로", "하고", "있는", "있어", "없어", "알려", "확인", "파일", "폴더",
    "시방서", "작성", "내용", "문서", "어떻게", "무엇", "관련", "대해", "해주", "해줘",
    "그거", "이거", "저거", "현재", "전체", "부분", "기준", "자료",
}


def _extract_query_tokens(user_message: str) -> tuple[list[str], list[str]]:
    """Return (explicit_codes, keyword_tokens) from a user chat question."""
    explicit_codes: list[str] = []
    for m in SPEC_CODE_RE.finditer(user_message):
        code = normalize_spec_code(m.group("auth"), m.group("nums"))
        if code not in explicit_codes:
            explicit_codes.append(code)

    raw_words = re.findall(r"[가-힣A-Za-z0-9]{2,}", user_message)
    tokens: list[str] = []
    for w in raw_words:
        wl = w.lower()
        if wl in _QUERY_STOPWORDS or len(w) < 2:
            continue
        if w not in tokens:
            tokens.append(w)
    return explicit_codes, tokens[:10]


def _extract_matching_excerpt(text: str, tokens: list[str], max_chars: int = 1200) -> str:
    """Pull keyword-relevant lines from a document, falling back to its opening summary."""
    clean = (text or "").strip()
    if not clean:
        return ""
    if tokens:
        lines = clean.splitlines()
        matched: list[str] = []
        for idx, line in enumerate(lines):
            if any(tok.lower() in line.lower() for tok in tokens):
                start = max(0, idx - 1)
                end = min(len(lines), idx + 3)
                matched.extend(lines[start:end])
                if sum(len(x) for x in matched) >= max_chars:
                    break
        if matched:
            return "\n".join(dict.fromkeys(matched))[:max_chars]
    return clean[:max_chars]


def _should_auto_vision(user_message: str) -> bool:
    msg = user_message.lower()
    triggers = (
        "도서", "도면", "pdf", "수종", "식재", "시설물", "포장", "내역", "현장",
        "파일", "읽어", "확인", "내용", "분석", "판독", "검토", "공종", "옥상",
    )
    return any(t in msg for t in triggers)


def _auto_vision_analyze_project_pdfs(ai: GeminiClient, max_files: int = 2, max_pages: int = 4) -> list[str]:
    """Run Vision OCR automatically on unanalyzed scanned project PDFs and persist to SQLite."""
    if not ai.vision_available:
        return []
    with get_db() as conn:
        pending = conn.execute(
            """
            SELECT id, file_name, file_path, extracted_text
            FROM source_files
            WHERE category = 'project' AND LOWER(ext) = '.pdf'
              AND needs_vision = 1 AND vision_analyzed = 0
            ORDER BY id ASC
            LIMIT ?
            """,
            (max_files,),
        ).fetchall()
    if not pending:
        return []

    analyzed_names: list[str] = []
    vision_prompt = (
        "당신은 대한민국 조경설계 도면 판독 전문가입니다. 첨부된 조경 도면 이미지에서 다음 정보를 구조화해 추출하세요:\n"
        "1. 공사명, 발주처, 설계사, 대지위치, 도면번호(예: LA-001)\n"
        "2. 식재 수종 및 규격표(수종명, H/W/R/B 규격, 수량)\n"
        "3. 조경시설물 목록 및 규격(퍼걸러, 벤치, 놀이시설, 안내판 등)\n"
        "4. 포장재 종류 및 단면 구성(두께, 기초, 옥상녹화 방수·배수층 등)\n"
        "5. 도면 주기(NOTES) 및 특기 시공조건\n"
        "마크다운 텍스트와 표로 명확하게 정리하세요."
    )
    for row in pending:
        fpath = Path(row["file_path"])
        if not fpath.exists():
            continue
        try:
            images = render_pdf_pages_png(fpath, max_pages=max_pages, dpi=150)
            if not images:
                continue
            vision_text = ai.analyze_images(images, vision_prompt)
            if not vision_text.strip():
                continue
            combined = ((row["extracted_text"] or "") + "\n\n### [Vision 도면 분석 결과]\n" + vision_text).strip()
            with get_db() as conn:
                conn.execute(
                    """
                    UPDATE source_files
                    SET extracted_text = ?, vision_analyzed = 1, parse_status = 'parsed', warning_msg = '', parsed_at = ?
                    WHERE id = ?
                    """,
                    (combined, now_iso(), row["id"]),
                )
            analyzed_names.append(row["file_name"])
        except Exception:
            continue

    if analyzed_names:
        with get_db() as conn:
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
        if merged:
            save_project_overview(merged)

    return analyzed_names


def _build_project_context_for_chat(user_message: str = "", active_page: str = "") -> str:
    """Build full 4-folder RAG context (공사 도서, 참고 시방서, 양식 시방서, 특기 시방 원문자료) for AI chat."""
    settings = get_settings()
    overview = get_project_overview()
    codes = get_indexed_codes()
    explicit_codes, query_tokens = _extract_query_tokens(user_message)

    with get_db() as conn:
        # 1. Project docs (공사 도서)
        proj_rows = conn.execute(
            """
            SELECT file_name, rel_path, ext, page_count, parse_status, warning_msg,
                   needs_vision, vision_analyzed, extracted_text
            FROM source_files
            WHERE category = 'project'
            ORDER BY rel_path
            """
        ).fetchall()

        # 2. Reference specs (참고 시방서) file list + relevant spec_index chunks
        ref_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM source_files WHERE category = 'reference'"
        ).fetchone()["cnt"]
        ref_chunks: list[dict[str, Any]] = []
        seen_chunk_ids: set[int] = set()

        if explicit_codes:
            placeholders = ",".join("?" for _ in explicit_codes)
            rows = conn.execute(
                f"""
                SELECT si.id, si.code, si.authority, si.title, si.year, si.section_heading, si.content, sf.file_name
                FROM spec_index si
                JOIN source_files sf ON sf.id = si.source_file_id
                WHERE si.code IN ({placeholders})
                ORDER BY si.id
                LIMIT 5
                """,
                explicit_codes,
            ).fetchall()
            for r in rows:
                seen_chunk_ids.add(r["id"])
                ref_chunks.append(dict(r))

        if query_tokens and len(ref_chunks) < 4:
            fts_tokens = [re.sub(r"[^\w가-힣]", "", t) for t in query_tokens if len(t) >= 2]
            if fts_tokens:
                fts_q = " OR ".join(f'"{tok}"' for tok in fts_tokens[:6])
                try:
                    rows = conn.execute(
                        """
                        SELECT si.id, si.code, si.authority, si.title, si.year, si.section_heading, si.content, sf.file_name
                        FROM spec_index_fts fts
                        JOIN spec_index si ON si.id = fts.rowid
                        JOIN source_files sf ON sf.id = si.source_file_id
                        WHERE spec_index_fts MATCH ?
                        ORDER BY CASE si.authority WHEN 'KCS' THEN 0 WHEN 'LHCS' THEN 1 WHEN 'SMCS' THEN 2 ELSE 3 END
                        LIMIT 4
                        """,
                        (fts_q,),
                    ).fetchall()
                    for r in rows:
                        if r["id"] not in seen_chunk_ids:
                            seen_chunk_ids.add(r["id"])
                            ref_chunks.append(dict(r))
                except Exception:
                    pass

        # 3. Style template (양식 시방서)
        style_row = conn.execute("SELECT * FROM style_template WHERE id = 1").fetchone()

        # 4. Special spec sources (특기 시방 원문자료)
        sp_state_row = conn.execute("SELECT * FROM special_spec_state WHERE id = 1").fetchone()
        sp_file_rows = conn.execute(
            "SELECT rel_path, file_name, parse_status, warning_msg, extracted_text FROM special_spec_files ORDER BY rel_path"
        ).fetchall()

        # TOC & drafted chapters
        toc_rows = conn.execute(
            """
            SELECT tc.chapter_no, tc.title, COALESCE(c.status, 'pending') AS status,
                   LENGTH(COALESCE(c.content_md, '')) AS content_len
            FROM toc_chapters tc
            LEFT JOIN chapters c ON c.chapter_id = tc.id
            ORDER BY tc.sort_order, tc.chapter_no
            """
        ).fetchall()
        sp_sec_rows = conn.execute(
            "SELECT section_no, title, status FROM special_spec_sections ORDER BY sort_order, section_no"
        ).fetchall()

    # Format ① 공사 도서
    proj_dir_label = settings.get("effective_project_docs_dir") or "미지정"
    proj_file_lines: list[str] = []
    proj_excerpts: list[str] = []
    proj_budget = 3200
    for r in proj_rows:
        tlen = len(r["extracted_text"] or "")
        status_note = (
            "Vision 판독 완료"
            if r["vision_analyzed"]
            else ("스캔/이미지 PDF — 텍스트 미추출" if r["needs_vision"] and tlen == 0 else f"추출 {tlen:,}자")
        )
        proj_file_lines.append(f"  - {r['rel_path']} ({r['page_count']}쪽 · {status_note})")
        if tlen > 0 and proj_budget > 200:
            snip = _extract_matching_excerpt(r["extracted_text"], query_tokens, max_chars=min(1600, proj_budget))
            if snip:
                proj_excerpts.append(f"[공사도서: {r['rel_path']}]\n{snip}")
                proj_budget -= len(snip)

    proj_section = (
        f"① 공사 도서 폴더: {proj_dir_label} (총 {len(proj_rows)}개 파일)\n"
        + ("\n".join(proj_file_lines[:20]) if proj_file_lines else "  (스캔된 파일 없음)")
        + ("\n\n" + "\n\n".join(proj_excerpts) if proj_excerpts else "")
    )

    # Format ② 참고 시방서
    ref_dir_label = settings.get("effective_reference_dir") or "미지정"
    codes_preview = ", ".join(f"{c['code']}({c['title'][:18]})" for c in codes[:35]) or "인덱싱된 코드 없음"
    ref_excerpts: list[str] = []
    ref_budget = 3000
    for rc in ref_chunks[:4]:
        if ref_budget <= 200:
            break
        snip = _extract_matching_excerpt(rc["content"], query_tokens, max_chars=min(900, ref_budget))
        if snip:
            ref_excerpts.append(f"[참고시방: {rc['code']} ({rc.get('year') or '연도미상'}, {rc['file_name']})]\n{snip}")
            ref_budget -= len(snip)
    ref_section = (
        f"② 참고 시방서 폴더: {ref_dir_label} (총 {ref_count}개 파일 / {len(codes)}개 코드 인덱싱)\n"
        f"  - 주요 코드: {codes_preview}"
        + ("\n\n" + "\n\n".join(ref_excerpts) if ref_excerpts else "")
    )

    # Format ③ 양식 시방서
    st_folder = (style_row["folder_path"] if style_row else "") or ""
    st_files = json.loads((style_row["files_json"] if style_row else "") or "[]")
    st_prof = json.loads((style_row["style_profile_json"] if style_row else "") or "{}")
    if st_folder:
        st_names = ", ".join(f.get("rel_path") or f.get("file_name", "") for f in st_files[:15])
        if len(st_files) > 15:
            st_names += f" 외 {len(st_files) - 15}개"
        st_excerpts: list[str] = []
        st_budget = 2000
        # Rank style files matching user query tokens first
        ranked_st = sorted(
            st_files,
            key=lambda f: sum(
                2 if t.lower() in (f.get("rel_path", "") + " " + f.get("preview", "")[:1200]).lower() else 0
                for t in query_tokens
            ),
            reverse=True,
        )
        for sf in ranked_st[:3]:
            if st_budget <= 200:
                break
            snip = _extract_matching_excerpt(sf.get("preview", ""), query_tokens, max_chars=min(800, st_budget))
            if snip:
                st_excerpts.append(f"[양식시방: {sf.get('rel_path') or sf.get('file_name')}]\n{snip}")
                st_budget -= len(snip)
        style_section = (
            f"③ 양식 시방서 폴더: {st_folder} (총 {len(st_files)}개 파일)\n"
            f"  - 파일 목록: {st_names or '없음'}\n"
            f"  - 스타일 분석: 문체={st_prof.get('tone_summary') or '분석됨'}, "
            f"번호체계={', '.join(st_prof.get('numbering_detected') or []) or '표준'}, "
            f"장 패턴={', '.join((st_prof.get('chapter_headings') or [])[:6]) or '없음'}"
            + ("\n\n" + "\n\n".join(st_excerpts) if st_excerpts else "")
        )
    else:
        style_section = "③ 양식 시방서 폴더: 미연결 (0개 파일)"

    # Format ④ 특기 시방 원문자료
    sp_dir = (sp_state_row["source_dir"] if sp_state_row else "") or ""
    if sp_dir:
        sp_names = ", ".join(r["rel_path"] for r in sp_file_rows[:15])
        if len(sp_file_rows) > 15:
            sp_names += f" 외 {len(sp_file_rows) - 15}개"
        sp_excerpts: list[str] = []
        sp_budget = 2200
        ranked_sp = sorted(
            sp_file_rows,
            key=lambda r: sum(
                2 if t.lower() in (r["rel_path"] + " " + (r["extracted_text"] or "")[:1500]).lower() else 0
                for t in query_tokens
            ),
            reverse=True,
        )
        for r in ranked_sp[:3]:
            if sp_budget <= 200:
                break
            snip = _extract_matching_excerpt(r["extracted_text"], query_tokens, max_chars=min(900, sp_budget))
            if snip:
                sp_excerpts.append(f"[특기원문: {r['rel_path']}]\n{snip}")
                sp_budget -= len(snip)
        special_section = (
            f"④ 특기 시방 원문자료 폴더: {sp_dir} (총 {len(sp_file_rows)}개 파일)\n"
            f"  - 파일 목록: {sp_names or '없음'}"
            + ("\n\n" + "\n\n".join(sp_excerpts) if sp_excerpts else "")
        )
    else:
        special_section = "④ 특기 시방 원문자료 폴더: 미연결 (0개 파일)"

    toc_preview = "\n".join(
        f"  - 제{r['chapter_no']}장 {r['title']} [{r['status']}, {r['content_len']:,}자]" for r in toc_rows
    ) or "  (아직 목차 미생성)"
    sp_preview = ", ".join(f"제{r['section_no']}절 {r['title']}[{r['status']}]" for r in sp_sec_rows[:12]) or "없음"

    page_line = f"- 사용자 현재 화면: {active_page}\n" if active_page else ""
    return (
        f"[현재 조경공사 프로젝트 개요]\n"
        f"{page_line}"
        f"- 공사명: {overview.get('project_name') or '미지정'}\n"
        f"- 발주처: {overview.get('client') or '미지정'} / 설계사: {overview.get('designer') or '미지정'}\n"
        f"- 대지위치: {overview.get('location') or '미지정'}\n"
        f"- 주요 공종: {', '.join(overview.get('trades', [])[:15]) or '미지정'}\n"
        f"- 식재 수종: {', '.join(overview.get('planting', [])[:18]) or '없음'}\n"
        f"- 조경시설물: {', '.join(overview.get('facilities', [])[:18]) or '없음'}\n"
        f"- 포장재: {', '.join(overview.get('paving', [])[:15]) or '없음'}\n"
        f"- 도면번호: {', '.join(overview.get('drawings', [])[:15]) or '없음'}\n"
        f"- 특기사항: {overview.get('special_notes') or '없음'}\n"
        f"- 현재 목차({len(toc_rows)}개 장):\n{toc_preview}\n"
        f"- 특기시방서 절: {sp_preview}\n\n"
        f"[연결된 4대 자료 폴더 현황 및 발췌 내용]\n"
        f"{proj_section}\n\n"
        f"{ref_section}\n\n"
        f"{style_section}\n\n"
        f"{special_section}"
    )


def build_chat_guidance_prompt_block(target_hint: str = "", max_chars: int = 3400) -> tuple[str, list[str]]:
    """Build a structured prompt block from all spec-linked AI chat sessions for TOC/Chapter/Special generation.

    Returns (prompt_block, included_session_labels).
    """
    with get_db() as conn:
        sessions = conn.execute(
            """
            SELECT s.id, s.title, s.directive_summary, f.name AS folder_name
            FROM ai_chat_sessions s
            JOIN ai_chat_folders f ON f.id = s.folder_id
            WHERE s.include_in_spec = 1
            ORDER BY s.updated_at DESC, s.id DESC
            """
        ).fetchall()

        if not sessions:
            return "", []

        pinned_lines: list[str] = []
        session_blocks: list[str] = []
        included_labels: list[str] = []
        hint_tokens = [tok for tok in target_hint.split() if len(tok) >= 2]

        # Rank sessions: ones matching target_hint keywords first, then most recently updated
        scored_sessions: list[tuple[int, Any, list[Any]]] = []
        for s in sessions:
            msgs = conn.execute(
                "SELECT role, content, pinned FROM ai_chat_messages WHERE session_id = ? ORDER BY id ASC",
                (s["id"],),
            ).fetchall()
            summary = (s["directive_summary"] or "").strip()
            if not msgs and not summary:
                continue
            blob = f"{s['folder_name']} {s['title']} {summary} " + " ".join(m["content"][:300] for m in msgs[-6:])
            score = sum(2 for tok in hint_tokens if tok in blob)
            if any(m["pinned"] for m in msgs):
                score += 3
            scored_sessions.append((score, s, msgs))

        scored_sessions.sort(key=lambda x: x[0], reverse=True)

        for _, s, msgs in scored_sessions[:6]:
            label = f"{s['folder_name']} / {s['title']}"
            included_labels.append(label)

            # Collect pinned messages globally at highest priority
            for m in msgs:
                if m["pinned"]:
                    role_tag = "사용자 지시" if m["role"] == "user" else "AI 합의안"
                    pinned_lines.append(f"- [{label} · {role_tag}] {m['content'].strip()[:420]}")

            parts: list[str] = []
            if (s["directive_summary"] or "").strip():
                parts.append(f"• 핵심 지침 요약: {s['directive_summary'].strip()[:500]}")

            # Extract user directives & final AI conclusions (last 6 messages)
            for m in msgs[-6:]:
                if m["pinned"]:
                    continue
                if m["role"] == "user":
                    parts.append(f"• 사용자 요청/방향: {m['content'].strip()[:380]}")
                else:
                    # Keep concise AI agreement/summary snippet
                    parts.append(f"• AI 검토/정리: {m['content'].strip()[:280]}")

            if parts:
                session_blocks.append(f"[{label}]\n" + "\n".join(parts))

    if not pinned_lines and not session_blocks:
        return "", []

    sections: list[str] = [
        "[사용자 AI 대화 협의 내용 및 최우선 작성 지침]",
        "※ 아래 내용은 사용자가 우측 AI 대화창에서 협의·지시한 당해 공사 시방서 작성 방향입니다.",
        "※ 5대 가드레일(존재하지 않는 KCS 코드 금지 등)을 위반하지 않는 범위 내에서 아래 지시사항을 시방서 본문·표·시공기준에 반드시 최우선으로 반영하세요.",
    ]
    if pinned_lines:
        sections.append("\n[고정(📌) 최우선 지침]\n" + "\n".join(pinned_lines[:8]))
    if session_blocks:
        sections.append("\n[활성 대화방 협의 내용]\n" + "\n\n".join(session_blocks))

    block = "\n".join(sections).strip()
    if len(block) > max_chars:
        block = block[: max_chars - 30].rstrip() + "\n... (이하 생략)"
    return block, included_labels


def send_chat_message_stream(
    session_id: int,
    user_message: str,
    active_page: str = "",
) -> Iterator[str]:
    """Save user chat message and stream AI response via SSE (using configured API key or Google CLI)."""
    clean_msg = user_message.strip()
    if not clean_msg:
        yield _sse("error", {"message": "메시지를 입력해 주세요."})
        return

    session = get_session_detail(session_id)
    if not session:
        yield _sse("error", {"message": "대화방을 찾을 수 없습니다."})
        return

    ts = now_iso()
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO ai_chat_messages (session_id, role, content, pinned, created_at) VALUES (?, 'user', ?, 0, ?)",
            (session_id, clean_msg, ts),
        )
        user_msg_id = cur.lastrowid

        # Auto-title brand new default sessions from the first user prompt
        new_title = session["title"]
        if len(session["messages"]) == 0 and session["title"] in ("새 대화", "전체 작성 방향 협의"):
            short = clean_msg.splitlines()[0].strip()
            new_title = (short[:24] + "…") if len(short) > 24 else short
        conn.execute(
            "UPDATE ai_chat_sessions SET title = ?, updated_at = ? WHERE id = ?",
            (new_title, ts, session_id),
        )

    yield _sse(
        "user_message",
        {
            "id": user_msg_id,
            "session_id": session_id,
            "role": "user",
            "content": clean_msg,
            "pinned": False,
            "created_at": ts,
            "session_title": new_title,
        },
    )

    # Reload history for prompt context (last 10 messages)
    refreshed = get_session_detail(session_id)
    history_msgs = (refreshed["messages"] if refreshed else [])[-10:]
    history_text = "\n\n".join(
        f"{'사용자' if m['role'] == 'user' else 'AI 어시스턴트'}: {m['content'][:1200]}"
        for m in history_msgs[:-1]
    ) or "(첫 메시지)"

    ai = GeminiClient()
    vision_prefix = ""
    if ai.available and ai.vision_available and _should_auto_vision(clean_msg):
        with get_db() as conn:
            has_pending_vision = (
                conn.execute(
                    """
                    SELECT COUNT(*) AS cnt FROM source_files
                    WHERE category = 'project' AND LOWER(ext) = '.pdf'
                      AND needs_vision = 1 AND vision_analyzed = 0
                    """
                ).fetchone()["cnt"]
                > 0
            )
        if has_pending_vision:
            notice = "🔍 스캔/CAD 도면 PDF를 감지하여 AI Vision으로 도면 내용을 자동 판독하고 있습니다... (잠시만 기다려 주세요)\n\n"
            yield _sse("chunk", {"text": notice})
            analyzed = _auto_vision_analyze_project_pdfs(ai, max_files=2, max_pages=4)
            if analyzed:
                vision_prefix = f"✅ **도면 PDF Vision 자동 판독 완료**: {', '.join(analyzed)}\n\n"
                yield _sse("chunk", {"text": vision_prefix})

    project_ctx = _build_project_context_for_chat(user_message=clean_msg, active_page=active_page)
    include_note = (
        "현재 이 대화방은 [시방서 작성 자동 반영: ON] 상태입니다."
        if session["include_in_spec"]
        else "현재 이 대화방은 [시방서 작성 자동 반영: OFF] 상태입니다."
    )

    full_prompt = f"""{project_ctx}

[대화방 정보]
- 폴더: {session['folder_name']} / 대화명: {new_title}
- {include_note}

[이전 대화 내용]
{history_text}

[사용자의 새 질문 / 시방서 작성 지시]
{clean_msg}

위 [연결된 4대 자료 폴더 현황 및 발췌 내용]을 직접 참고하여 조경공사 시방서 실무 전문가로서 답변해 주세요.
사용자가 시방서 작성 방향이나 수정 요구사항을 제시한 경우, 시방서 생성 시 반영할 핵심 항목을 마지막에 `📌 시방서 반영 포인트`로 2~4줄 요약해 주세요."""

    assistant_text = ""

    if ai.available:
        buf: list[str] = [vision_prefix] if vision_prefix else []
        try:
            for token in ai.stream_text(full_prompt, system_instruction=CHAT_SYSTEM_INSTRUCTION, temperature=0.35):
                buf.append(token)
                yield _sse("chunk", {"text": token})
            assistant_text = "".join(buf).strip()
        except Exception as exc:
            err_prefix = (
                "AI 인증/연결 오류가 발생했습니다. ⚙ 설정에서 구글 계정 로그인(Antigravity CLI) 또는 API Key 연결 테스트를 확인해 주세요."
                if is_fatal_auth_error(exc)
                else "AI 응답 생성 중 오류가 발생했습니다."
            )
            assistant_text = (
                f"⚠️ {err_prefix}\n\n"
                f"오류 상세: `{exc}`\n\n"
                "---\n"
                "💡 **입력하신 작성 방향 메모는 이 대화방에 정상 저장되었습니다.** "
                "연결 복구 후 시방서를 생성하면 자동으로 반영됩니다."
            )
            yield _sse("chunk", {"text": assistant_text})
    else:
        settings = get_settings()
        assistant_text = (
            "현재 AI 엔진이 연결되어 있지 않아 오프라인 메모 모드로 동작 중입니다.\n\n"
            f"- 입력하신 작성 지침이 **[{session['folder_name']} / {new_title}]** 대화방에 저장되었습니다.\n"
            "- 좌측 **⚙ 설정**에서 **구글 계정 로그인 (Antigravity CLI)** 또는 **Gemini API Key**를 연결하고 저장하면 실시간 AI 대화 및 시방서 자동 반영이 활성화됩니다.\n"
            f"- (현재 설정 모드: `{settings.get('auth_mode', 'api_key')}`)"
        )
        yield _sse("chunk", {"text": assistant_text})

    clean_reply = sanitize_spec_text(assistant_text)
    reply_ts = now_iso()
    with get_db() as conn:
        cur_a = conn.execute(
            "INSERT INTO ai_chat_messages (session_id, role, content, pinned, created_at) VALUES (?, 'assistant', ?, 0, ?)",
            (session_id, clean_reply, reply_ts),
        )
        asst_msg_id = cur_a.lastrowid
        conn.execute("UPDATE ai_chat_sessions SET updated_at = ? WHERE id = ?", (reply_ts, session_id))

    yield _sse(
        "done",
        {
            "assistant_message": {
                "id": asst_msg_id,
                "session_id": session_id,
                "role": "assistant",
                "content": clean_reply,
                "pinned": False,
                "created_at": reply_ts,
            },
            "session": get_session_detail(session_id),
            "tree": get_chat_tree(),
        },
    )
