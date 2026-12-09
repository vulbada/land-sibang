"""Step 2 service: Automatic TOC generation matching indexed reference specs against project trades."""
from __future__ import annotations

import json
import re
from typing import Any

from app.database import get_db, get_project_overview, now_iso, record_history
from app.parsers.indexer import get_indexed_codes
from app.services.ai_chat_service import build_chat_guidance_prompt_block
from app.services.ai_client import GeminiClient
from app.services.style_template_service import build_style_prompt_block

# Standard KCS 34 00 00 landscape chapter taxonomy for matching
STANDARD_LANDSCAPE_CHAPTERS: list[dict[str, Any]] = [
    {
        "title": "총칙",
        "description": "조경공사 일반사항, 적용범위, 제출물, 품질·안전·환경관리 및 현장운영",
        "code_prefixes": ("34 10", "10 10", "34 00"),
        "trade_hints": ("총칙", "가설", "일반"),
        "default_sections": [
            ("공사 일반사항", ["적용범위 및 공사개요", "적용규준 및 설계도서 해석", "제출물 및 시공계획서"]),
            ("현장관리 및 안전·환경관리", ["현장품질관리 및 검측", "안전보건 및 환경보전", "가설공사 및 준공정리"]),
        ],
    },
    {
        "title": "조경토공 및 정지공사",
        "description": "부지정지, 마운딩, 절·성토 및 조경배수 기반 조성",
        "code_prefixes": ("34 20", "11 20"),
        "trade_hints": ("토공", "정지", "마운딩"),
        "default_sections": [
            ("부지정지 및 조경토공", ["표토보존 및 터파기", "마운딩 및 비탈면 정지", "다짐 및 잔토처리"]),
        ],
    },
    {
        "title": "식재기반조성공사",
        "description": "식재지반 토양개량, 객토, 배수층 및 인공지반 식재기반",
        "code_prefixes": ("34 30",),
        "trade_hints": ("식재기반", "토양", "객토", "인공지반"),
        "default_sections": [
            ("식재기반 및 토양개량", ["토양검사 및 객토", "유기질비료 및 토양개량재", "지반배수층 조성"]),
        ],
    },
    {
        "title": "조경식재공사",
        "description": "교목·관목·지피초화류 및 잔디 식재, 지주목 및 활착관리",
        "code_prefixes": ("34 40",),
        "trade_hints": ("식재", "교목", "관목", "잔디", "수종"),
        "default_sections": [
            ("교목 및 관목 식재", ["수목 규격 및 반입검수", "굴취·운반·식재시공", "지주목 설치 및 물집조성"]),
            ("잔디 및 초화·지피식물 식재", ["잔디류 식재 및 롤잔디", "초화류 및 지피식물 식재", "식재 후 초기관수 및 보호"]),
        ],
    },
    {
        "title": "조경포장공사",
        "description": "화강석 판석, 투수블록, 탄성포장, 데크 및 경계석 설치",
        "code_prefixes": ("34 60", "34 50 30", "34 65"),
        "trade_hints": ("포장", "화강석", "블록", "데크", "경계석"),
        "default_sections": [
            ("조경포장 및 경계석공사", ["기층·보조기층 및 기초시공", "석재·블록·투수포장 시공", "줄눈채움 및 평탄성 검사"]),
        ],
    },
    {
        "title": "조경시설물공사",
        "description": "휴게·편익·놀이·운동·안내시설물 및 울타리 설치",
        "code_prefixes": ("34 50", "34 70"),
        "trade_hints": ("시설물", "퍼걸러", "파고라", "벤치", "놀이", "운동", "안내판", "펜스"),
        "default_sections": [
            ("휴게·편익 및 안내시설물", ["기초콘크리트 및 앵커정착", "퍼걸러·벤치·안내판 조립설치", "도장·방부처리 및 마감검수"]),
            ("놀이·운동 및 경계시설물", ["안전인증 자재 반입검수", "놀이대·운동기구·펜스 설치", "안전검사 및 준공확인"]),
        ],
    },
    {
        "title": "조경구조물 및 수경·관수·배수공사",
        "description": "자연석 쌓기, 조경석축, 관수설비, 조경배수 및 수경시설",
        "code_prefixes": ("34 55", "34 75", "34 80"),
        "trade_hints": ("구조물", "석축", "자연석", "관수", "배수", "수경", "조명"),
        "default_sections": [
            ("조경석축 및 배수·관수시설", ["자연석·경관석 배치 및 시공", "맹암거·집수정·관수배관 시공", "통수시험 및 기능검수"]),
        ],
    },
    {
        "title": "조경유지관리공사",
        "description": "준공 후 수목 관수, 병충해 방제, 전정, 제초, 월동 및 하자관리",
        "code_prefixes": ("34 99", "34 90"),
        "trade_hints": ("유지관리", "관수관리", "전정", "하자"),
        "default_sections": [
            ("식재지 및 시설물 유지관리", ["관수·시비·제초 및 전정관리", "병충해 방제 및 월동조치", "시설물 점검 및 하자보수"]),
        ],
    },
]


def _match_codes_for_chapter(
    template: dict[str, Any],
    indexed_codes: list[dict[str, Any]],
) -> list[str]:
    matched: list[str] = []
    for c in indexed_codes:
        code_str = c["code"]
        title_str = c["title"]
        prefix_hit = any(pref in code_str for pref in template["code_prefixes"])
        kw_hit = any(kw in title_str for kw in template["trade_hints"])
        if prefix_hit or kw_hit:
            if code_str not in matched:
                matched.append(code_str)
    return matched


def get_toc() -> dict[str, Any]:
    with get_db() as conn:
        state_row = conn.execute("SELECT * FROM toc_state WHERE id = 1").fetchone()
        ch_rows = conn.execute("SELECT * FROM toc_chapters ORDER BY sort_order, chapter_no").fetchall()
        chapters: list[dict[str, Any]] = []
        for ch in ch_rows:
            sec_rows = conn.execute(
                "SELECT * FROM toc_sections WHERE chapter_id = ? ORDER BY sort_order, id",
                (ch["id"],),
            ).fetchall()
            ch_state = conn.execute(
                "SELECT status, updated_at, approved_at, LENGTH(content_md) AS content_length FROM chapters WHERE chapter_id = ?",
                (ch["id"],),
            ).fetchone()
            chapters.append(
                {
                    "id": ch["id"],
                    "chapter_no": ch["chapter_no"],
                    "title": ch["title"],
                    "description": ch["description"],
                    "mapped_codes": json.loads(ch["mapped_codes_json"] or "[]"),
                    "sort_order": ch["sort_order"],
                    "chapter_status": ch_state["status"] if ch_state else "pending",
                    "content_length": (ch_state["content_length"] or 0) if ch_state else 0,
                    "sections": [
                        {
                            "id": s["id"],
                            "chapter_id": s["chapter_id"],
                            "section_code": s["section_code"],
                            "title": s["title"],
                            "items": json.loads(s["items_json"] or "[]"),
                            "mapped_codes": json.loads(s["mapped_codes_json"] or "[]"),
                            "sort_order": s["sort_order"],
                        }
                        for s in sec_rows
                    ],
                }
            )
    return {
        "approved": bool(state_row["approved"]) if state_row else False,
        "approved_at": state_row["approved_at"] if state_row else None,
        "updated_at": state_row["updated_at"] if state_row else None,
        "chapters": chapters,
    }


def save_toc(chapters_in: list[dict[str, Any]]) -> dict[str, Any]:
    """Persist full TOC structure while preserving existing chapter contents when chapter IDs match."""
    ts = now_iso()
    valid_codes = {c["code"] for c in get_indexed_codes()}

    with get_db() as conn:
        # Preserve existing chapter drafts by ID or title
        old_chapters = {
            row["chapter_id"]: dict(row)
            for row in conn.execute("SELECT * FROM chapters").fetchall()
        }
        old_titles = {
            row["title"]: old_chapters.get(row["id"])
            for row in conn.execute("SELECT id, title FROM toc_chapters").fetchall()
            if row["id"] in old_chapters
        }

        conn.execute("DELETE FROM toc_sections")
        conn.execute("DELETE FROM toc_chapters")

        for idx, ch in enumerate(chapters_in, start=1):
            # Only keep valid indexed codes if index exists; allow manual tags if index is empty
            raw_codes = ch.get("mapped_codes") or []
            filtered_codes = [c for c in raw_codes if (not valid_codes or c in valid_codes)]

            cur = conn.execute(
                """
                INSERT INTO toc_chapters (chapter_no, title, description, mapped_codes_json, sort_order)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    idx,
                    ch["title"].strip(),
                    (ch.get("description") or "").strip(),
                    json.dumps(filtered_codes, ensure_ascii=False),
                    idx,
                ),
            )
            new_ch_id = cur.lastrowid

            sections = ch.get("sections") or []
            for s_idx, sec in enumerate(sections, start=1):
                s_codes = sec.get("mapped_codes") or []
                s_filtered = [c for c in s_codes if (not valid_codes or c in valid_codes)]
                conn.execute(
                    """
                    INSERT INTO toc_sections (chapter_id, section_code, title, items_json, mapped_codes_json, sort_order)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_ch_id,
                        sec.get("section_code") or f"{idx}.{s_idx}",
                        sec["title"].strip(),
                        json.dumps(sec.get("items") or [], ensure_ascii=False),
                        json.dumps(s_filtered, ensure_ascii=False),
                        s_idx,
                    ),
                )

            # Restore preserved content if available
            preserved = None
            if ch.get("id") and ch["id"] in old_chapters:
                preserved = old_chapters[ch["id"]]
            elif ch["title"].strip() in old_titles:
                preserved = old_titles[ch["title"].strip()]

            if preserved:
                conn.execute(
                    """
                    INSERT INTO chapters (chapter_id, status, content_md, reference_logs_json, guardrail_report_json, approved_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_ch_id,
                        preserved["status"],
                        preserved["content_md"],
                        preserved["reference_logs_json"],
                        preserved["guardrail_report_json"],
                        preserved["approved_at"],
                        preserved["updated_at"],
                    ),
                )
            else:
                conn.execute(
                    "INSERT INTO chapters (chapter_id, status, content_md, updated_at) VALUES (?, 'pending', '', ?)",
                    (new_ch_id, ts),
                )

        conn.execute("UPDATE toc_state SET updated_at = ? WHERE id = 1", (ts,))

    return get_toc()


def set_toc_approval(approved: bool, note: str = "") -> dict[str, Any]:
    ts = now_iso()
    with get_db() as conn:
        cnt = conn.execute("SELECT COUNT(*) AS c FROM toc_chapters").fetchone()["c"]
        if approved and cnt == 0:
            raise ValueError("승인할 목차 항목이 없습니다. 먼저 목차를 생성하거나 추가해 주세요.")
        conn.execute(
            "UPDATE toc_state SET approved = ?, approved_at = ?, updated_at = ? WHERE id = 1",
            (1 if approved else 0, ts if approved else None, ts),
        )
    record_history("toc", None, "approved" if approved else "unlocked", note)
    return get_toc()


def _deterministic_toc(indexed_codes: list[dict[str, Any]], overview: dict[str, Any]) -> list[dict[str, Any]]:
    """Build deterministic landscape TOC tailored to actual project trades and indexed reference codes."""
    trades_blob = " ".join(
        overview.get("trades", [])
        + overview.get("planting", [])
        + overview.get("facilities", [])
        + overview.get("paving", [])
    )
    has_project_signals = bool(trades_blob.strip())

    selected: list[dict[str, Any]] = []
    used_codes: set[str] = set()

    for tmpl in STANDARD_LANDSCAPE_CHAPTERS:
        matched_codes = _match_codes_for_chapter(tmpl, indexed_codes)
        trade_hit = any(kw in trades_blob for kw in tmpl["trade_hints"])
        # Always include 제1장 총칙; include other chapters if present in project docs or indexed refs (or fallback core)
        is_core_default = tmpl["title"] in ("총칙", "조경식재공사", "조경포장공사", "조경시설물공사", "조경유지관리공사")
        if tmpl["title"] == "총칙" or trade_hit or matched_codes or (not has_project_signals and is_core_default):
            used_codes.update(matched_codes)
            sections = []
            # If we have multiple distinct indexed codes for this chapter, create dedicated sections or attach codes
            if len(matched_codes) >= 2:
                code_meta = {c["code"]: c for c in indexed_codes}
                for s_idx, code_str in enumerate(matched_codes, start=1):
                    meta = code_meta.get(code_str, {})
                    sec_title = meta.get("title") or code_str
                    sections.append(
                        {
                            "section_code": f"{len(selected) + 1}.{s_idx}",
                            "title": sec_title,
                            "items": ["일반사항", "자재", "시공"],
                            "mapped_codes": [code_str],
                            "sort_order": s_idx,
                        }
                    )
            else:
                for s_idx, (sec_title, items) in enumerate(tmpl["default_sections"], start=1):
                    sections.append(
                        {
                            "section_code": f"{len(selected) + 1}.{s_idx}",
                            "title": sec_title,
                            "items": list(items),
                            "mapped_codes": list(matched_codes),
                            "sort_order": s_idx,
                        }
                    )
            selected.append(
                {
                    "chapter_no": len(selected) + 1,
                    "title": tmpl["title"],
                    "description": tmpl["description"],
                    "mapped_codes": matched_codes,
                    "sort_order": len(selected) + 1,
                    "sections": sections,
                }
            )

    # Include any leftover indexed codes as an extra chapter so nothing in 참고 시방서 is missed
    leftover = [c for c in indexed_codes if c["code"] not in used_codes and c["authority"] != "ETC"]
    if leftover:
        ch_no = len(selected) + 1
        selected.append(
            {
                "chapter_no": ch_no,
                "title": "기타 특수공종",
                "description": "참고 시방서에 포함된 추가 공종 기준",
                "mapped_codes": [c["code"] for c in leftover],
                "sort_order": ch_no,
                "sections": [
                    {
                        "section_code": f"{ch_no}.{i}",
                        "title": c["title"],
                        "items": ["일반사항", "자재", "시공"],
                        "mapped_codes": [c["code"]],
                        "sort_order": i,
                    }
                    for i, c in enumerate(leftover, start=1)
                ],
            }
        )

    return selected


def generate_toc_auto(use_ai: bool = True) -> dict[str, Any]:
    """Generate project-tailored landscape specification TOC using Gemini (with deterministic fallback)."""
    indexed_codes = get_indexed_codes()
    overview = get_project_overview()
    valid_code_set = {c["code"] for c in indexed_codes}

    chapters_payload: list[dict[str, Any]] | None = None
    ai = GeminiClient()

    if use_ai and ai.available and (indexed_codes or overview.get("trades") or overview.get("project_name")):
        style_block, _ = build_style_prompt_block()
        chat_block, _ = build_chat_guidance_prompt_block("목차 공종 구성")
        codes_text = "\n".join(
            f"- {c['code']} ({c['year'] or '연도미상'}) : {c['title']} [출처: {', '.join(c['source_files'])}]"
            for c in indexed_codes
        ) or "(인덱싱된 참고 시방서 코드 없음)"

        prompt = f"""당신은 대한민국 조경공사 시방서(KCS 34 00 00) 총괄 설계자입니다.
아래 [참고 시방서 인덱스]와 [당해 공사 도서 개요]를 대조하여, 당해 조경공사에 실제로 필요한 시방서 전체 목차(제1장 총칙 ~ 제N장 세부공종)를 JSON으로 생성하세요.

{style_block}

{chat_block}

[필수 규칙]
1. mapped_codes에는 반드시 아래 [참고 시방서 인덱스]에 실제로 존재하는 코드만 정확히 기입하세요. 존재하지 않는 KCS/LHCS/SMCS 코드를 임의로 만들어 넣지 마세요.
2. 제1장은 반드시 '총칙'으로 구성하고, 이후 장은 당해 공사의 실제 공종(식재, 포장, 시설물, 토공, 유지관리 등)에 맞게 논리적으로 배열하세요.
3. 각 장은 1~4개의 절(sections)을 가지며, 각 절에는 핵심 항(items) 2~4개를 포함하세요.
4. 오직 순수 JSON 배열만 출력하세요(마크다운 코드블록 없이).

[참고 시방서 인덱스]
{codes_text}

[당해 공사 도서 개요]
- 공사명: {overview.get('project_name') or '미지정'}
- 발주처: {overview.get('client') or '미지정'}
- 주요 공종: {', '.join(overview.get('trades', [])) or '미지정'}
- 식재 수종: {', '.join(overview.get('planting', [])[:20]) or '없음'}
- 시설물: {', '.join(overview.get('facilities', [])[:20]) or '없음'}
- 포장재: {', '.join(overview.get('paving', [])[:15]) or '없음'}

출력 JSON 스키마:
[
  {{
    "chapter_no": 1,
    "title": "총칙",
    "description": "장 요약",
    "mapped_codes": ["KCS 34 10 10"],
    "sections": [
      {{
        "section_code": "1.1",
        "title": "공사 일반사항",
        "items": ["적용범위", "제출물"],
        "mapped_codes": ["KCS 34 10 10"]
      }}
    ]
  }}
]"""
        try:
            raw = ai.generate_text(prompt, temperature=0.2)
            # Extract JSON array cleanly
            m = re.search(r"\[[\s\S]*\]", raw)
            if m:
                parsed = json.loads(m.group(0))
                if isinstance(parsed, list) and parsed:
                    cleaned: list[dict[str, Any]] = []
                    for idx, ch in enumerate(parsed, start=1):
                        ch_codes = [c for c in ch.get("mapped_codes", []) if c in valid_code_set]
                        secs = []
                        for s_idx, sec in enumerate(ch.get("sections", []), start=1):
                            s_codes = [c for c in sec.get("mapped_codes", []) if c in valid_code_set]
                            secs.append(
                                {
                                    "section_code": f"{idx}.{s_idx}",
                                    "title": str(sec.get("title", f"절 {s_idx}")).strip(),
                                    "items": [str(it).strip() for it in sec.get("items", []) if str(it).strip()],
                                    "mapped_codes": s_codes or ch_codes,
                                    "sort_order": s_idx,
                                }
                            )
                        cleaned.append(
                            {
                                "chapter_no": idx,
                                "title": str(ch.get("title", f"제{idx}장")).strip(),
                                "description": str(ch.get("description", "")).strip(),
                                "mapped_codes": ch_codes,
                                "sort_order": idx,
                                "sections": secs,
                            }
                        )
                    chapters_payload = cleaned
        except Exception:
            chapters_payload = None

    if not chapters_payload:
        chapters_payload = _deterministic_toc(indexed_codes, overview)

    # Reset TOC approval when regenerating fresh TOC
    with get_db() as conn:
        conn.execute("UPDATE toc_state SET approved = 0, approved_at = NULL WHERE id = 1")
    return save_toc(chapters_payload)
