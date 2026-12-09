"""Step 3 & 4 service: Guardrail-enforced sequential & section-split landscape spec generator with SSE."""
from __future__ import annotations

import json
import re
from typing import Any, Iterator

from app.database import (
    get_db,
    get_project_overview,
    get_settings,
    now_iso,
    record_history,
)
from app.parsers.indexer import SPEC_CODE_RE, get_indexed_codes, normalize_spec_code
from app.services.ai_chat_service import build_chat_guidance_prompt_block
from app.services.ai_client import GeminiClient, is_fatal_auth_error
from app.services.style_template_service import build_style_prompt_block
from app.utils.text_clean import sanitize_spec_text

SYSTEM_INSTRUCTION = """당신은 대한민국 조경공사 시방서(KCS 34 00 00 기반) 수석 기술사입니다.
대한민국 건설기준 코드(KCS) 및 전문시방서(LHCS, SMCS) 실무 작성 지침을 100% 준수하여 정확하고 시공 현장에 즉시 적용 가능한 조경공사 시방서를 작성합니다.

[절대 준수 5대 가드레일]
1. 제공된 [허용된 참고 시방서 코드 목록]에 실제로 존재하는 코드(KCS/LHCS/SMCS 등)만 인용한다. 목록에 없는 표준 코드를 절대 임의로 생성하거나 인용하지 않는다.
2. KCS 표준시방서를 기본 골격으로 삼고, 상세 시공·자재 기준이 부족한 부분은 제공된 LHCS/SMCS 등 전문시방서 발췌 내용으로 보완한다.
3. [당해 공사 도서 정보]에 포함된 실제 공사명, 식재 수종·규격, 시설물 목록, 포장재, 도면번호, 시공조건을 해당 공종 본문에 구체적으로 반영한다.
4. 설정된 기준년도보다 과거 기준(개정년도가 기준년도 미만인 참고기준)을 인용하는 경우, 반드시 해당 문장 또는 항목 끝에 `[주석: 참고기준명, 기준년도]` 형식(예: `[주석: KCS 34 40 05, 2022]`)을 명시한다.
5. 각 절은 대한민국 표준시방서 3단 구성(`1. 일반사항`, `2. 자재`, `3. 시공`) 및 표준 계층 번호체계(`1.1` → `(1)` → `①` → `가.`)를 엄격히 준수하고, 규격·품질 기준은 마크다운 표로 명확히 정리한다.
"""


def _retrieve_reference_chunks(mapped_codes: list[str], query_terms: list[str]) -> list[dict[str, Any]]:
    """Retrieve KCS primary chunks + LHCS/SMCS supplementary chunks from SQLite."""
    results: list[dict[str, Any]] = []
    seen_ids: set[int] = set()

    with get_db() as conn:
        if mapped_codes:
            placeholders = ",".join("?" for _ in mapped_codes)
            rows = conn.execute(
                f"""
                SELECT si.id, si.code, si.authority, si.title, si.year, si.section_heading,
                       si.content, sf.file_name
                FROM spec_index si
                JOIN source_files sf ON sf.id = si.source_file_id
                WHERE si.code IN ({placeholders})
                ORDER BY CASE si.authority WHEN 'KCS' THEN 0 WHEN 'LHCS' THEN 1 WHEN 'SMCS' THEN 2 ELSE 3 END,
                         si.id
                LIMIT 12
                """,
                mapped_codes,
            ).fetchall()
            for r in rows:
                seen_ids.add(r["id"])
                results.append(dict(r))

        # Supplementary FTS5 lookup for LHCS/SMCS or related detail
        fts_tokens = [re.sub(r"[^\w가-힣]", "", t) for t in query_terms if len(t.strip()) >= 2]
        if fts_tokens and len(results) < 12:
            fts_query = " OR ".join(f'"{tok}"' for tok in fts_tokens[:6])
            try:
                rows = conn.execute(
                    """
                    SELECT si.id, si.code, si.authority, si.title, si.year, si.section_heading,
                           si.content, sf.file_name
                    FROM spec_index_fts fts
                    JOIN spec_index si ON si.id = fts.rowid
                    JOIN source_files sf ON sf.id = si.source_file_id
                    WHERE spec_index_fts MATCH ?
                    ORDER BY CASE si.authority WHEN 'KCS' THEN 0 WHEN 'LHCS' THEN 1 WHEN 'SMCS' THEN 2 ELSE 3 END
                    LIMIT 8
                    """,
                    (fts_query,),
                ).fetchall()
                for r in rows:
                    if r["id"] not in seen_ids:
                        seen_ids.add(r["id"])
                        results.append(dict(r))
            except Exception:
                pass

    return results[:12]


def _retrieve_project_doc_snippets(keywords: list[str]) -> list[dict[str, str]]:
    """Pull relevant excerpts from parsed project docs (내역서, 도면, 보고서) matching chapter keywords."""
    snippets: list[dict[str, str]] = []
    with get_db() as conn:
        rows = conn.execute(
            "SELECT file_name, extracted_text FROM source_files WHERE category = 'project' AND extracted_text != ''"
        ).fetchall()

    clean_kws = [k for k in keywords if len(k) >= 2]
    for r in rows:
        text = r["extracted_text"] or ""
        if not text:
            continue
        lines = text.splitlines()
        matched_lines: list[str] = []
        for idx, line in enumerate(lines):
            if any(kw in line for kw in clean_kws):
                start = max(0, idx - 1)
                end = min(len(lines), idx + 3)
                matched_lines.extend(lines[start:end])
        excerpt = "\n".join(dict.fromkeys(matched_lines))[:3500] if matched_lines else text[:1800]
        if excerpt.strip():
            snippets.append({"file_name": r["file_name"], "excerpt": excerpt.strip()})
    return snippets[:6]


def audit_guardrails(
    content_md: str,
    indexed_codes: list[dict[str, Any]],
    base_year: int,
) -> dict[str, Any]:
    """Post-generation automated audit for the 5 mandatory landscape spec rules."""
    valid_map = {c["code"]: c for c in indexed_codes}
    found_codes: set[str] = set()
    invalid_codes: list[str] = []
    outdated_refs: list[dict[str, Any]] = []

    for m in SPEC_CODE_RE.finditer(content_md):
        code = normalize_spec_code(m.group("auth"), m.group("nums"))
        found_codes.add(code)
        if valid_map and code not in valid_map:
            if code not in invalid_codes:
                invalid_codes.append(code)
        elif code in valid_map:
            yr = valid_map[code].get("year")
            if yr and yr < base_year:
                outdated_refs.append({"code": code, "year": yr})

    has_general = bool(re.search(r"(?:^|\n)(?:#{1,4}\s*)?1\.\s*일반사항", content_md))
    has_material = bool(re.search(r"(?:^|\n)(?:#{1,4}\s*)?2\.\s*자재", content_md))
    has_exec = bool(re.search(r"(?:^|\n)(?:#{1,4}\s*)?3\.\s*시공", content_md))
    has_numbering = bool(re.search(r"\(1\)", content_md)) and bool(re.search(r"\d+\.\d+", content_md))
    annotation_matches = re.findall(r"\[주석:\s*[^\]]+\]", content_md)

    return {
        "cited_codes": sorted(found_codes),
        "invalid_codes": invalid_codes,
        "valid_codes_only": len(invalid_codes) == 0,
        "outdated_refs_detected": outdated_refs,
        "annotations_found": annotation_matches,
        "has_standard_sections": has_general and has_material and has_exec,
        "section_flags": {
            "일반사항": has_general,
            "자재": has_material,
            "시공": has_exec,
        },
        "has_hierarchy_numbering": has_numbering,
        "base_year": base_year,
    }


def _append_missing_outdated_annotations(
    text: str,
    ref_chunks: list[dict[str, Any]],
    base_year: int,
) -> str:
    """Guarantee `[주석: 참고기준명, 기준년도]` appears whenever an outdated reference is cited."""
    outdated_notes: list[str] = []
    seen: set[str] = set()
    for ch in ref_chunks:
        yr = ch.get("year")
        code = ch.get("code", "")
        if yr and yr < base_year and code and code not in seen:
            seen.add(code)
            note = f"[주석: {code}, {yr}]"
            if code in text and note not in text:
                outdated_notes.append(note)
    if outdated_notes:
        text = text.rstrip() + "\n\n" + " ".join(outdated_notes)
    return text


def _build_offline_section_draft(
    chapter: dict[str, Any],
    section: dict[str, Any],
    ref_chunks: list[dict[str, Any]],
    overview: dict[str, Any],
    base_year: int,
) -> str:
    """Structured fallback draft grounded in actual indexed references & project docs when API key is unset."""
    project_name = overview.get("project_name") or "당해 조경공사"
    client = overview.get("client") or "발주기관"
    planting_str = ", ".join(overview.get("planting", [])[:8]) or "설계도면 및 내역서 명시 수종"
    facilities_str = ", ".join(overview.get("facilities", [])[:8]) or "설계도면 명시 시설물"
    paving_str = ", ".join(overview.get("paving", [])[:6]) or "설계도면 명시 포장재"
    drawings_str = ", ".join(overview.get("drawings", [])[:8]) or "해당 공종 설계도면"

    kcs_refs = [r for r in ref_chunks if r["authority"] == "KCS"]
    supp_refs = [r for r in ref_chunks if r["authority"] in ("LHCS", "SMCS", "EXCS", "KRCS", "KDS")]

    ref_lines: list[str] = []
    seen_codes: set[str] = set()
    for r in kcs_refs + supp_refs:
        if r["code"] in seen_codes:
            continue
        seen_codes.add(r["code"])
        yr = r.get("year")
        note = f" [주석: {r['code']}, {yr}]" if (yr and yr < base_year) else ""
        role = "표준 골격" if r["authority"] == "KCS" else "보완 전문시방"
        ref_lines.append(f"① {r['code']} ({r['title']}, {role}){note}")

    if not ref_lines:
        ref_lines.append("① 당해 공사 설계도서 및 관련 법령·설계기준")

    items_desc = ", ".join(section.get("items") or ["일반사항", "자재", "시공"])
    ref_excerpt = ""
    if ref_chunks:
        snippet = ref_chunks[0]["content"][:500].replace("\n", " ")
        ref_excerpt = f"\n① 참고시방 핵심기준 발췌({ref_chunks[0]['code']}): {snippet}"

    sec_title = f"{section['section_code']} {section['title']}"
    return f"""## {sec_title}

### 1. 일반사항

1.1 적용범위
(1) 이 시방서는 **{project_name}**({client} 발주)의 **{chapter['title']} — {section['title']}**({items_desc})에 적용한다.
(2) 관련 도면은 {drawings_str}을 기준으로 하며, 설계도서 상호 간 상이한 사항은 감독자(감리원)와 협의하여 결정한다.

1.2 참고기준
(1) 본 절의 작성 및 시공 품질관리는 참고 시방서 폴더에 수록된 아래 기준을 적용한다.
{chr(10).join(ref_lines)}

1.3 제출물
(1) 수급인은 착공 전 시공계획서, 자재공급원 승인요청서 및 품질시험성적서를 제출하여 감독자의 승인을 받아야 한다.
① 자재 반입 전 견본품 및 규격 확인서를 제출한다.
가. 주요 공정별 검측 체크리스트 및 시공사진 대장을 비치한다.

### 2. 자재

2.1 현장 적용 자재 및 규격
(1) 당해 공사 도서에서 지정한 자재·수종·시설물 규격은 아래와 같으며, KS 표시품 또는 동등 이상의 인증 자재를 사용한다.

| 구분 | 당해 현장 적용 항목 | 품질 및 검수 기준 |
| --- | --- | --- |
| 식재 수종·규격 | {planting_str} | 수형 양호, 병충해 무, 뿌리분 규격 준수 |
| 조경 시설물 | {facilities_str} | KS/KC 인증, 도면 기초·치수 일치 |
| 조경 포장재 | {paving_str} | 강도·투수성·미끄럼저항 기준 충족 |

2.2 자재 보관 및 반입검수
(1) 현장에 반입된 모든 자재는 변형·파손·변색이 없도록 보호 조치하고, 감독자의 입회하에 검수를 완료한 후 시공에 사용한다.{ref_excerpt}

### 3. 시공

3.1 시공준비 및 바탕정리
(1) 시공 전 설계도면({drawings_str})에 따라 위치·레벨·기울기를 측량하고 지장물 유무를 확인한다.
① 지하매설물 및 기존 수목·구조물 보호 조치를 완료한 후 착수한다.
가. 우천·동절기 등 기상 불량 시에는 감독자와 협의하여 보양 대책을 수립한다.

3.2 본 시공 및 현장 품질관리
(1) 시공은 KCS 표준시방서를 기본 골격으로 하며, 세부 시공 상세는 보완 전문시방서(LHCS/SMCS) 및 당해 설계도면을 따른다.
① 시공 중 단계별 검측을 실시하고, 허용오차 초과 시 즉시 재시공한다.
가. 시공 완료 후 주변 정리정돈 및 보양을 철저히 시행하여 준공검사를 받는다.
"""


def get_chapters_summary() -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT tc.id, tc.chapter_no, tc.title, tc.description, tc.mapped_codes_json,
                   c.status, c.content_md, c.reference_logs_json, c.guardrail_report_json,
                   c.approved_at, c.updated_at
            FROM toc_chapters tc
            LEFT JOIN chapters c ON c.chapter_id = tc.id
            ORDER BY tc.sort_order, tc.chapter_no
            """
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            secs = conn.execute(
                "SELECT id, section_code, title, items_json, mapped_codes_json FROM toc_sections WHERE chapter_id = ? ORDER BY sort_order",
                (r["id"],),
            ).fetchall()
            out.append(
                {
                    "id": r["id"],
                    "chapter_no": r["chapter_no"],
                    "title": r["title"],
                    "description": r["description"],
                    "mapped_codes": json.loads(r["mapped_codes_json"] or "[]"),
                    "status": r["status"] or "pending",
                    "content_length": len(r["content_md"] or ""),
                    "content_preview": (r["content_md"] or "")[:300],
                    "reference_logs": json.loads(r["reference_logs_json"] or "[]"),
                    "guardrail_report": json.loads(r["guardrail_report_json"] or "{}"),
                    "approved_at": r["approved_at"],
                    "updated_at": r["updated_at"],
                    "sections": [
                        {
                            "id": s["id"],
                            "section_code": s["section_code"],
                            "title": s["title"],
                            "items": json.loads(s["items_json"] or "[]"),
                            "mapped_codes": json.loads(s["mapped_codes_json"] or "[]"),
                        }
                        for s in secs
                    ],
                }
            )
    return out


def get_chapter_detail(chapter_id: int) -> dict[str, Any] | None:
    with get_db() as conn:
        r = conn.execute(
            """
            SELECT tc.id, tc.chapter_no, tc.title, tc.description, tc.mapped_codes_json,
                   c.status, c.content_md, c.reference_logs_json, c.guardrail_report_json,
                   c.approved_at, c.updated_at
            FROM toc_chapters tc
            LEFT JOIN chapters c ON c.chapter_id = tc.id
            WHERE tc.id = ?
            """,
            (chapter_id,),
        ).fetchone()
        if not r:
            return None
        secs = conn.execute(
            "SELECT id, section_code, title, items_json, mapped_codes_json FROM toc_sections WHERE chapter_id = ? ORDER BY sort_order",
            (chapter_id,),
        ).fetchall()
    return {
        "id": r["id"],
        "chapter_no": r["chapter_no"],
        "title": r["title"],
        "description": r["description"],
        "mapped_codes": json.loads(r["mapped_codes_json"] or "[]"),
        "status": r["status"] or "pending",
        "content_md": r["content_md"] or "",
        "reference_logs": json.loads(r["reference_logs_json"] or "[]"),
        "guardrail_report": json.loads(r["guardrail_report_json"] or "{}"),
        "approved_at": r["approved_at"],
        "updated_at": r["updated_at"],
        "sections": [
            {
                "id": s["id"],
                "section_code": s["section_code"],
                "title": s["title"],
                "items": json.loads(s["items_json"] or "[]"),
                "mapped_codes": json.loads(s["mapped_codes_json"] or "[]"),
            }
            for s in secs
        ],
    }


def save_chapter_content(chapter_id: int, content_md: str) -> dict[str, Any]:
    content_md = sanitize_spec_text(content_md)
    indexed_codes = get_indexed_codes()
    base_year = get_settings()["base_year"]
    report = audit_guardrails(content_md, indexed_codes, base_year)
    ts = now_iso()
    with get_db() as conn:
        cur_row = conn.execute("SELECT status FROM chapters WHERE chapter_id = ?", (chapter_id,)).fetchone()
        new_status = cur_row["status"] if (cur_row and cur_row["status"] == "approved") else "draft"
        conn.execute(
            """
            INSERT INTO chapters (chapter_id, status, content_md, guardrail_report_json, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(chapter_id) DO UPDATE SET
                content_md = excluded.content_md,
                status = ?,
                guardrail_report_json = excluded.guardrail_report_json,
                updated_at = excluded.updated_at
            """,
            (chapter_id, new_status, content_md, json.dumps(report, ensure_ascii=False), ts, new_status),
        )
    detail = get_chapter_detail(chapter_id)
    assert detail is not None
    return detail


def set_chapter_approval(chapter_id: int, approved: bool, note: str = "") -> dict[str, Any]:
    ts = now_iso()
    detail = get_chapter_detail(chapter_id)
    if not detail:
        raise ValueError("존재하지 않는 장입니다.")
    if approved and not detail["content_md"].strip():
        raise ValueError("본문이 작성되지 않은 장은 승인할 수 없습니다.")
    new_status = "approved" if approved else "draft"
    with get_db() as conn:
        conn.execute(
            "UPDATE chapters SET status = ?, approved_at = ?, updated_at = ? WHERE chapter_id = ?",
            (new_status, ts if approved else None, ts, chapter_id),
        )
    record_history("chapter", chapter_id, "approved" if approved else "unlocked", note)
    updated = get_chapter_detail(chapter_id)
    assert updated is not None
    return updated


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def generate_chapter_stream(chapter_id: int, use_ai: bool = True) -> Iterator[str]:
    """Stream section-by-section chapter generation via SSE with real-time progress and reference logs."""
    # Check TOC approval gate
    with get_db() as conn:
        toc_row = conn.execute("SELECT approved FROM toc_state WHERE id = 1").fetchone()
    if not toc_row or not toc_row["approved"]:
        yield _sse("error", {"message": "목차가 최종 승인되지 않았습니다. Step 2에서 먼저 [목차 최종 승인]을 진행해 주세요."})
        return

    chapter = get_chapter_detail(chapter_id)
    if not chapter:
        yield _sse("error", {"message": f"장 ID {chapter_id}을 찾을 수 없습니다."})
        return

    settings = get_settings()
    base_year = int(settings["base_year"])
    overview = get_project_overview()
    indexed_codes = get_indexed_codes()
    ai = GeminiClient()
    ai_enabled = use_ai and ai.available

    sections = chapter["sections"] or [
        {
            "section_code": f"{chapter['chapter_no']}.1",
            "title": chapter["title"],
            "items": ["일반사항", "자재", "시공"],
            "mapped_codes": chapter["mapped_codes"],
        }
    ]

    with get_db() as conn:
        conn.execute("UPDATE chapters SET status = 'generating', updated_at = ? WHERE chapter_id = ?", (now_iso(), chapter_id))

    logs: list[dict[str, Any]] = []
    chapter_header = f"# 제{chapter['chapter_no']}장 {chapter['title']}\n\n"
    assembled_parts: list[str] = [chapter_header]

    yield _sse("progress", {"percent": 5, "stage": f"제{chapter['chapter_no']}장 {chapter['title']} 참조 자료 검색 중..."})
    yield _sse("chunk", {"text": chapter_header})

    whitelist_text = "\n".join(
        f"- {c['code']} (개정년도: {c['year'] or '미상'}, 구분: {c['authority']}) : {c['title']}"
        for c in indexed_codes
    ) or "(참고 시방서 폴더에 인덱싱된 코드 없음 — 임의 KCS/LHCS/SMCS 코드 인용 절대 금지)"

    project_snippets = _retrieve_project_doc_snippets(
        [chapter["title"], *[s["title"] for s in sections], *overview.get("trades", [])]
    )
    proj_snippet_text = "\n\n".join(
        f"[{sn['file_name']}]\n{sn['excerpt']}" for sn in project_snippets
    ) or "(공사 도서 세부 발췌 없음)"

    if project_snippets:
        for sn in project_snippets:
            entry = {"type": "project_doc", "file": sn["file_name"], "message": f"공사도서 참조: {sn['file_name']}"}
            logs.append(entry)
            yield _sse("log", entry)

    style_block, style_file_name = build_style_prompt_block()
    if style_file_name:
        st_entry = {
            "type": "style_template",
            "file": style_file_name,
            "message": f"양식 시방서 스타일 참고(서식·문체 전용): {style_file_name}",
        }
        logs.append(st_entry)
        yield _sse("log", st_entry)

    chat_block, chat_labels = build_chat_guidance_prompt_block(
        target_hint=f"{chapter['title']} " + " ".join(s["title"] for s in sections)
    )
    if chat_labels:
        ch_entry = {
            "type": "chat_guidance",
            "file": ", ".join(chat_labels[:3]),
            "message": f"AI 대화 지침 자동 반영({len(chat_labels)}개 대화): {', '.join(chat_labels[:3])}",
        }
        logs.append(ch_entry)
        yield _sse("log", ch_entry)

    total_secs = len(sections)
    for idx, sec in enumerate(sections, start=1):
        pct_start = 10 + int(((idx - 1) / total_secs) * 80)
        yield _sse(
            "progress",
            {
                "percent": pct_start,
                "stage": f"[{idx}/{total_secs}] {sec['section_code']} {sec['title']} 작성 중...",
            },
        )
        sec_codes = list(dict.fromkeys([*(sec.get("mapped_codes") or []), *(chapter.get("mapped_codes") or [])]))
        ref_chunks = _retrieve_reference_chunks(sec_codes, [chapter["title"], sec["title"], *(sec.get("items") or [])])

        for rc in ref_chunks:
            yr_label = f"{rc['year']}년" if rc.get("year") else "연도미상"
            outdated_tag = f" ⚠ 기준년도({base_year}) 이전 → 주석 필수" if (rc.get("year") and rc["year"] < base_year) else ""
            entry = {
                "type": "reference_spec",
                "code": rc["code"],
                "authority": rc["authority"],
                "year": rc.get("year"),
                "file": rc["file_name"],
                "message": f"참고시방 참조: {rc['code']} ({yr_label}, {rc['file_name']}){outdated_tag}",
            }
            if entry not in logs:
                logs.append(entry)
                yield _sse("log", entry)

        kcs_context = "\n\n".join(
            f"[{r['code']} | 개정년도: {r.get('year') or '미상'} | 파일: {r['file_name']}]\n{r['content'][:2500]}"
            for r in ref_chunks
            if r["authority"] == "KCS"
        ) or "(해당 절 직접 매칭 KCS 청크 없음)"

        supp_context = "\n\n".join(
            f"[{r['code']} ({r['authority']}) | 개정년도: {r.get('year') or '미상'} | 파일: {r['file_name']}]\n{r['content'][:2000]}"
            for r in ref_chunks
            if r["authority"] != "KCS"
        ) or "(보완 전문시방서 없음)"

        if ai_enabled:
            sec_prompt = f"""다음 조건에 따라 대한민국 조경공사 시방서의 **{sec['section_code']} {sec['title']}** 절 전체 본문을 상세하고 실무적으로 작성하세요.

[작성 대상]
- 장: 제{chapter['chapter_no']}장 {chapter['title']}
- 절: {sec['section_code']} {sec['title']}
- 포함 세부 항목: {', '.join(sec.get('items') or ['일반사항', '자재', '시공'])}
- 기준년도: {base_year}년

[허용된 참고 시방서 코드 목록 (이 목록 외의 KCS/LHCS/SMCS 코드 절대 인용 금지)]
{whitelist_text}

[기본 골격: KCS 표준시방서 원문 발췌]
{kcs_context}

[보완 참조: LHCS/SMCS 등 전문시방서 발췌]
{supp_context}

[당해 공사 도서 정보 (본문에 반드시 구체적으로 반영)]
- 공사명: {overview.get('project_name') or '미지정'}
- 발주처: {overview.get('client') or '미지정'}
- 대지위치: {overview.get('location') or '미지정'}
- 식재 수종·규격: {', '.join(overview.get('planting', [])[:25]) or '없음'}
- 시설물 목록: {', '.join(overview.get('facilities', [])[:25]) or '없음'}
- 포장재 종류: {', '.join(overview.get('paving', [])[:20]) or '없음'}
- 도면번호: {', '.join(overview.get('drawings', [])[:20]) or '없음'}
- 특기사항: {overview.get('special_notes') or '없음'}

[공사 도서 세부 발췌]
{proj_snippet_text}

{style_block}

{chat_block}

[출력 형식]
- 반드시 `## {sec['section_code']} {sec['title']}` 로 시작하세요.
- 반드시 아래 3단 구조를 포함하세요:
  - `### 1. 일반사항` (1.1 적용범위, 1.2 참고기준, 1.3 제출물 등)
  - `### 2. 자재` (자재 규격, 품질 기준 표 포함)
  - `### 3. 시공` (시공준비, 시공방법, 품질관리 및 검사)
- 계층 번호체계 `1.1` → `(1)` → `①` → `가.` 를 엄격히 준수하세요.
- 개정년도가 {base_year}년 미만인 참고기준 인용 시 반드시 `[주석: 참고기준명, 기준년도]`를 표기하세요.
"""
            sec_buf: list[str] = []
            try:
                for token in ai.stream_text(sec_prompt, system_instruction=SYSTEM_INSTRUCTION):
                    sec_buf.append(token)
                    yield _sse("chunk", {"text": token})
                sec_md = "".join(sec_buf).strip()
            except Exception as exc:
                if is_fatal_auth_error(exc):
                    ai_enabled = False
                    err_log = {
                        "type": "warning",
                        "message": f"Gemini API 인증/설정 오류로 이후 절부터 참고자료 기반 초안으로 전환합니다 (설정 화면에서 API Key 확인 필요): {exc}",
                    }
                else:
                    err_log = {"type": "warning", "message": f"Gemini 호출 오류로 참고자료 기반 초안으로 대체합니다: {exc}"}
                logs.append(err_log)
                yield _sse("log", err_log)
                sec_md = _build_offline_section_draft(chapter, sec, ref_chunks, overview, base_year)
                yield _sse("chunk", {"text": sec_md})
        else:
            mode_log = {
                "type": "info",
                "message": "Gemini API Key 미설정 — 인덱싱된 참고시방서 및 공사도서 기반 표준 초안 모드로 작성합니다.",
            }
            if mode_log not in logs:
                logs.append(mode_log)
                yield _sse("log", mode_log)
            sec_md = _build_offline_section_draft(chapter, sec, ref_chunks, overview, base_year)
            yield _sse("chunk", {"text": sec_md})

        sec_md = _append_missing_outdated_annotations(sec_md, ref_chunks, base_year)
        assembled_parts.append(sec_md + "\n\n")
        yield _sse("chunk", {"text": "\n\n"})

    full_md = sanitize_spec_text("".join(assembled_parts).strip())
    report = audit_guardrails(full_md, indexed_codes, base_year)
    ts = now_iso()

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO chapters (chapter_id, status, content_md, reference_logs_json, guardrail_report_json, updated_at)
            VALUES (?, 'draft', ?, ?, ?, ?)
            ON CONFLICT(chapter_id) DO UPDATE SET
                status = 'draft',
                content_md = excluded.content_md,
                reference_logs_json = excluded.reference_logs_json,
                guardrail_report_json = excluded.guardrail_report_json,
                updated_at = excluded.updated_at
            """,
            (
                chapter_id,
                full_md,
                json.dumps(logs, ensure_ascii=False),
                json.dumps(report, ensure_ascii=False),
                ts,
            ),
        )

    yield _sse("guardrail", report)
    yield _sse("progress", {"percent": 100, "stage": f"제{chapter['chapter_no']}장 작성 완료"})
    yield _sse("done", {"chapter": get_chapter_detail(chapter_id)})


def revise_chapter_stream(chapter_id: int, instruction: str, use_ai: bool = True) -> Iterator[str]:
    """AI partial revision for a chapter from the dedicated editor window (SSE streaming)."""
    chapter = get_chapter_detail(chapter_id)
    if not chapter:
        yield _sse("error", {"message": f"장 ID {chapter_id}을 찾을 수 없습니다."})
        return

    settings = get_settings()
    base_year = int(settings["base_year"])
    overview = get_project_overview()
    indexed_codes = get_indexed_codes()
    ai = GeminiClient()
    ai_enabled = use_ai and ai.available

    yield _sse("progress", {"percent": 15, "stage": "수정 지시사항 및 관련 공사도서/참고시방서 대조 중..."})

    ref_chunks = _retrieve_reference_chunks(chapter["mapped_codes"], [chapter["title"], instruction])
    proj_snippets = _retrieve_project_doc_snippets([chapter["title"], instruction])

    whitelist_text = "\n".join(
        f"- {c['code']} ({c['year'] or '미상'}) : {c['title']}" for c in indexed_codes
    ) or "(인덱싱된 코드 없음)"
    chat_block, _ = build_chat_guidance_prompt_block(target_hint=f"{chapter['title']} {instruction}")

    revised_md = ""
    if ai_enabled:
        prompt = f"""아래 기존 조경공사 시방서 본문에 대해 사용자의 [부분 수정 요청]을 정확히 반영하여 수정된 전체 장 본문(마크다운)을 출력하세요.

[사용자 수정 요청]
{instruction}

{chat_block}

[허용된 참고 시방서 코드 목록 (외부 코드 임의 생성 금지)]
{whitelist_text}

[당해 공사 도서 정보]
- 공사명: {overview.get('project_name')}
- 식재: {', '.join(overview.get('planting', [])[:20])}
- 시설물: {', '.join(overview.get('facilities', [])[:20])}
- 포장: {', '.join(overview.get('paving', [])[:15])}
- 도면번호: {', '.join(overview.get('drawings', [])[:20])}

[공사 도서 관련 발췌]
{chr(10).join(f"[{s['file_name']}] {s['excerpt'][:1200]}" for s in proj_snippets)}

[참고 시방서 관련 발췌]
{chr(10).join(f"[{r['code']}, {r.get('year')}] {r['content'][:1200]}" for r in ref_chunks[:4])}

[기존 장 본문]
{chapter['content_md']}

[주의사항]
- 요청과 무관한 기존 장/절/표 내용은 누락 없이 유지하세요.
- 표준시방서 3단 구성(`1. 일반사항`, `2. 자재`, `3. 시공`) 및 계층번호(`1.1`, `(1)`, `①`, `가.`)를 유지하세요.
- 기준년도({base_year}년) 이전 참고기준 인용 시 `[주석: 참고기준명, 기준년도]`를 유지·기재하세요.
"""
        buf: list[str] = []
        yield _sse("progress", {"percent": 35, "stage": "AI 부분 수정 반영 중..."})
        try:
            for token in ai.stream_text(prompt, system_instruction=SYSTEM_INSTRUCTION):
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
            f"① 당해 공사 도면({', '.join(overview.get('drawings', [])[:5]) or '설계도면'}) 및 현장 여건을 기준으로 시공 전 감독자 검측을 완료한 후 적용한다.\n"
        )
        revised_md = (chapter["content_md"].rstrip() + addon).strip()
        yield _sse("chunk", {"text": revised_md})

    updated = save_chapter_content(chapter_id, revised_md)
    record_history("chapter", chapter_id, "revised", instruction[:200])
    yield _sse("progress", {"percent": 100, "stage": "부분 수정 완료"})
    yield _sse("done", {"chapter": updated})
