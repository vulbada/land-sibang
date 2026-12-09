"""Folder-based Style Template (양식 시방서 폴더) manager — completely isolated from KCS/KDS reference index."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from app.config import DEFAULT_STYLE_TEMPLATE_DIR, ROOT_DIR, STYLE_TEMPLATE_EXTENSIONS
from app.database import get_db, now_iso
from app.parsers.indexer import parse_any_document


def analyze_style_profile(texts: list[tuple[str, str]]) -> dict[str, Any]:
    """Extract aggregated structural & stylistic patterns (NOT project facts) from all files in a template folder."""
    combined = "\n\n".join(t for _, t in texts if t)
    lines = [ln.strip() for ln in combined.splitlines() if ln.strip()]

    chapter_headings: list[str] = []
    section_headings: list[str] = []
    for ln in lines:
        if re.match(r"^(?:#\s*)?제\s*\d+\s*장\b", ln):
            if ln[:80] not in chapter_headings:
                chapter_headings.append(ln[:80])
        elif re.match(r"^(?:##\s*)?(?:\d+\.\d+\s+[가-힣A-Za-z]|[1-3]\.\s*(?:일반사항|자재|시공))", ln):
            if ln[:80] not in section_headings:
                section_headings.append(ln[:80])

    numbering_detected: list[str] = []
    if re.search(r"(?m)^\d+\.\d+\s+", combined):
        numbering_detected.append("1.1 절·항")
    if re.search(r"\(1\)", combined):
        numbering_detected.append("(1)")
    if re.search(r"[①②③]", combined):
        numbering_detected.append("①②③")
    if re.search(r"(?m)^(?:가\.|나\.)", combined):
        numbering_detected.append("가. 나.")
    if re.search(r"(?m)^(?:1\)|2\))", combined):
        numbering_detected.append("1) 2)")

    has_three_part = (
        bool(re.search(r"1\.\s*일반사항", combined))
        and bool(re.search(r"2\.\s*자재", combined))
        and bool(re.search(r"3\.\s*시공", combined))
    )

    table_headers: list[str] = []
    for i in range(len(lines) - 1):
        if "|" in lines[i] and re.match(r"^\|?\s*:?-{2,}", lines[i + 1]):
            hdr = lines[i][:120]
            if hdr not in table_headers:
                table_headers.append(hdr)

    tone_formal = len(re.findall(r"하여야\s*한다\.", combined))
    tone_plain = len(re.findall(r"(?<!하여야\s)한다\.", combined))
    tone_summary = (
        "공공 시방서 격식체('~하여야 한다.' 중심)"
        if tone_formal >= tone_plain and tone_formal > 0
        else "표준시방서 간결 서술체('~한다.' 중심)"
    )

    # Representative excerpt sampled across up to first 3 template files
    excerpts: list[str] = []
    budget = 3200
    per_file = max(800, budget // max(1, min(3, len(texts))))
    for fname, txt in texts[:3]:
        snippet = (txt or "").strip()[:per_file]
        if snippet:
            excerpts.append(f"[{fname}]\n{snippet}")

    return {
        "file_count": len(texts),
        "char_count": len(combined),
        "line_count": len(lines),
        "chapter_headings": chapter_headings[:25],
        "section_headings": section_headings[:35],
        "numbering_detected": numbering_detected,
        "has_three_part_structure": has_three_part,
        "table_count": len(table_headers),
        "sample_table_headers": table_headers[:6],
        "tone_summary": tone_summary,
        "style_excerpt": "\n\n".join(excerpts)[:3600],
    }


def _collect_template_files(folder: Path, recursive: bool) -> list[Path]:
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
                if p.suffix.lower() in STYLE_TEMPLATE_EXTENSIONS:
                    found.append(p)
    else:
        for p in folder.iterdir():
            if p.is_file() and not p.name.startswith(("~$", ".")) and p.suffix.lower() in STYLE_TEMPLATE_EXTENSIONS:
                found.append(p)
    return sorted(found, key=lambda x: str(x).lower())


def get_style_template() -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM style_template WHERE id = 1").fetchone()
    data = dict(row) if row else {}
    folder_str = data.get("folder_path") or ""
    exists = bool(folder_str and Path(folder_str).exists() and Path(folder_str).is_dir())
    files_list = json.loads(data.get("files_json") or "[]")
    profile = json.loads(data.get("style_profile_json") or "{}")
    return {
        "linked": bool(folder_str),
        "exists": exists,
        "folder_path": folder_str,
        "folder_name": Path(folder_str).name if folder_str else "",
        "include_subfolders": bool(data.get("include_subfolders", 1)),
        "parse_status": data.get("parse_status") or "none",
        "warning_msg": data.get("warning_msg") or "",
        "files": files_list,
        "file_count": len(files_list),
        "extracted_preview": (data.get("extracted_text") or "")[:30000],
        "style_profile": profile,
        "apply_to_ai": bool(data.get("apply_to_ai", 1)),
        "parsed_at": data.get("parsed_at"),
        "default_template_dir": str(DEFAULT_STYLE_TEMPLATE_DIR) if DEFAULT_STYLE_TEMPLATE_DIR.exists() else "",
    }


def link_style_template_folder(
    raw_folder: str,
    include_subfolders: bool | None = None,
    apply_to_ai: bool | None = None,
) -> dict[str, Any]:
    """Link a local folder containing completed reference template specification(s) and analyze its style."""
    candidate = Path(raw_folder.strip()).expanduser()
    if not candidate.is_absolute():
        candidate = (ROOT_DIR / candidate).resolve()
    if not candidate.exists() or not candidate.is_dir():
        raise FileNotFoundError(f"양식 시방서 폴더를 찾을 수 없습니다: {candidate}")

    with get_db() as conn:
        cur = conn.execute("SELECT include_subfolders, apply_to_ai FROM style_template WHERE id = 1").fetchone()
    eff_sub = (
        bool(include_subfolders)
        if include_subfolders is not None
        else bool(cur["include_subfolders"] if cur else 1)
    )
    eff_apply = (
        bool(apply_to_ai)
        if apply_to_ai is not None
        else bool(cur["apply_to_ai"] if cur else 1)
    )

    doc_paths = _collect_template_files(candidate, eff_sub)
    files_meta: list[dict[str, Any]] = []
    parsed_texts: list[tuple[str, str]] = []
    warnings: list[str] = []

    for fpath in doc_paths:
        try:
            rel_str = str(fpath.resolve().relative_to(candidate.resolve()))
        except ValueError:
            rel_str = fpath.name
        parsed = parse_any_document(fpath)
        file_warning = parsed["warning"] or ""
        if parsed.get("needs_vision"):
            file_warning = "스캔/이미지 PDF로 추출 텍스트가 적어 양식 스타일 분석 반영이 제한됩니다."
        if file_warning:
            warnings.append(f"{rel_str}: {file_warning}")
        txt = parsed["text"] or ""
        if txt:
            parsed_texts.append((rel_str, txt))
        files_meta.append(
            {
                "file_name": fpath.name,
                "rel_path": rel_str,
                "file_path": str(fpath.resolve()),
                "ext": fpath.suffix.lower(),
                "size_bytes": fpath.stat().st_size,
                "parse_status": parsed["status"],
                "warning_msg": file_warning,
                "text_length": len(txt),
                "preview": txt[:12000],
            }
        )

    profile = analyze_style_profile(parsed_texts)
    combined_preview = "\n\n---\n\n".join(f"# [양식 파일] {name}\n\n{txt[:10000]}" for name, txt in parsed_texts[:6])
    status = "parsed" if parsed_texts else ("warning" if doc_paths else "empty")
    warn_summary = ""
    if not doc_paths:
        warn_summary = "폴더에 분석 가능한 시방서 파일(.hwpx, .hwp, .docx, .pdf, .md, .txt)이 없습니다. 파일을 넣고 [폴더 새로고침]을 클릭하세요."
    elif warnings:
        preview_items = " / ".join(warnings[:3])
        extra = f" 외 {len(warnings) - 3}건" if len(warnings) > 3 else ""
        warn_summary = f"일부 파일 주의({len(warnings)}건): {preview_items}{extra}"

    ts = now_iso()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO style_template
            (id, folder_path, include_subfolders, file_path, file_name, ext, parse_status,
             warning_msg, extracted_text, files_json, style_profile_json, apply_to_ai, parsed_at)
            VALUES (1, ?, ?, '', ?, '', ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                folder_path = excluded.folder_path,
                include_subfolders = excluded.include_subfolders,
                file_name = excluded.file_name,
                parse_status = excluded.parse_status,
                warning_msg = excluded.warning_msg,
                extracted_text = excluded.extracted_text,
                files_json = excluded.files_json,
                style_profile_json = excluded.style_profile_json,
                apply_to_ai = excluded.apply_to_ai,
                parsed_at = excluded.parsed_at
            """,
            (
                str(candidate.resolve()),
                1 if eff_sub else 0,
                candidate.name,
                status,
                warn_summary,
                combined_preview[:60000],
                json.dumps(files_meta, ensure_ascii=False),
                json.dumps(profile, ensure_ascii=False),
                1 if eff_apply else 0,
                ts,
            ),
        )
    return get_style_template()


def rescan_style_template_folder() -> dict[str, Any]:
    st = get_style_template()
    if not st["linked"]:
        return st
    return link_style_template_folder(
        st["folder_path"],
        include_subfolders=st["include_subfolders"],
        apply_to_ai=st["apply_to_ai"],
    )


def unlink_style_template() -> dict[str, Any]:
    with get_db() as conn:
        conn.execute(
            """
            UPDATE style_template SET
                folder_path = '',
                file_path = '',
                file_name = '',
                ext = '',
                parse_status = 'none',
                warning_msg = '',
                extracted_text = '',
                files_json = '[]',
                style_profile_json = '{}',
                parsed_at = NULL
            WHERE id = 1
            """
        )
    return get_style_template()


def update_style_template_options(
    apply_to_ai: bool | None = None,
    include_subfolders: bool | None = None,
) -> dict[str, Any]:
    with get_db() as conn:
        if apply_to_ai is not None:
            conn.execute("UPDATE style_template SET apply_to_ai = ? WHERE id = 1", (1 if apply_to_ai else 0,))
        if include_subfolders is not None:
            conn.execute(
                "UPDATE style_template SET include_subfolders = ? WHERE id = 1",
                (1 if include_subfolders else 0,),
            )
    if include_subfolders is not None:
        return rescan_style_template_folder()
    return get_style_template()


def build_style_prompt_block() -> tuple[str, str]:
    """Return (prompt_block, label) for AI TOC/chapter generation when a style template folder is linked & enabled."""
    st = get_style_template()
    if not st["linked"] or not st["apply_to_ai"] or st["file_count"] == 0:
        return "", ""

    prof = st["style_profile"]
    ch_list = ", ".join(prof.get("chapter_headings", [])[:15]) or "제1장 총칙 ~ 제N장 세부공종"
    num_list = ", ".join(prof.get("numbering_detected", [])) or "1.1 → (1) → ① → 가."
    tbl_hdrs = "\n".join(f"  - {h}" for h in prof.get("sample_table_headers", [])[:5]) or "  - 일반 자재/품질 기준 표 형식"
    excerpt = (prof.get("style_excerpt") or "")[:2000]
    label = f"{st['folder_name']} ({st['file_count']}개 양식 파일)"

    block = f"""[별도 링크된 양식 시방서 폴더 — 서식·문체·구성 참고 전용: {label}]
※ 중요 가드레일: 아래 양식 시방서 폴더 내 문서들은 오직 '장/절 구성 패턴, 계층 번호 표기, 문체/어미, 표 양식'만 본뜨는 용도입니다.
   양식 문서 안에 등장하는 타 현장의 공사명·위치·발주처·수종·규격·미등록 KCS 코드는 절대 당해 시방서에 복사하지 마세요!
- 감지된 장 구성 예시: {ch_list}
- 감지된 번호 체계: {num_list}
- 문체 특성: {prof.get('tone_summary', '표준시방서 서술체')}
- 대표 표 머리글 패턴:
{tbl_hdrs}
- 양식 원문 발췌 (문체·서식 참고용):
{excerpt}
"""
    return block, label
