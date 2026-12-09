"""Unified workspace scanner, KCS/LHCS/SMCS reference indexer, and project docs extractor."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Iterator

_SCAN_LOCK = threading.Lock()

from app.config import (
    DEFAULT_PROJECT_DOCS_DIR,
    DEFAULT_REFERENCE_DIR,
    PROJECT_DOC_EXTENSIONS,
    REFERENCE_EXTENSIONS,
    resolve_folder_path,
)
from app.database import (
    get_db,
    get_project_overview,
    get_settings,
    now_iso,
    rebuild_spec_fts,
    save_project_overview,
)
from app.parsers.docx_parser import parse_docx
from app.parsers.excel_parser import parse_excel_or_csv
from app.parsers.hwp_legacy import parse_legacy_hwp
from app.parsers.hwpx_parser import parse_hwpx
from app.parsers.pdf_parser import parse_pdf
from app.parsers.text_parser import parse_text
from app.utils.text_clean import sanitize_spec_text

# Regex for Korean construction specification standard codes (3 groups of 2 digits, e.g. KCS 34 40 05)
SPEC_CODE_RE = re.compile(
    r"(?P<auth>KCS|LHCS|SMCS|EXCS|KRCS|KDS)\s*(?P<nums>\d{2}(?:\s+\d{2}){2})"
    r"(?:\s*[:：\-]\s*(?P<year>(?:19|20)\d{2}))?",
    re.IGNORECASE,
)
YEAR_HINT_RE = re.compile(r"(?:20[0-3]\d|199\d)(?=\s*(?:년|개정|제정|\)|\]|\.|\s|$|[^\d]))")
SHORT_YEAR_RE = re.compile(r"[`'\u2018\u2019]\s*([12]\d)\s*(?:\.\s*\d{1,2}|년)")

TRADE_KEYWORDS: dict[str, list[str]] = {
    "총칙 및 가설공사": ["총칙", "가설", "일반사항", "공통", "현장관리"],
    "조경토공 및 정지공사": ["토공", "정지", "성토", "절토", "마운딩", "지반조성", "터파기"],
    "식재기반조성공사": ["식재기반", "객토", "토양개량", "유기질비료", "표토", "배수층", "인공지반"],
    "식재공사 (교목·관목·지피)": ["식재", "교목", "관목", "소나무", "느티나무", "이팝나무", "왕벚나무", "영산홍", "회양목", "잔디", "초화류", "지주목"],
    "조경포장공사": ["포장", "화강석", "투수블록", "투수콘크리트", "마사토", "황토포장", "탄성포장", "데크", "경계석", "점토블록", "사고석"],
    "조경시설물공사": ["시설물", "퍼걸러", "파고라", "벤치", "의자", "놀이시설", "조합놀이대", "운동기구", "안내판", "볼라드", "펜스", "휀스", "휴지통", "음수대", "정자", "족욕장", "플랜터"],
    "조경구조물 및 석축공사": ["구조물", "석축", "자연석", "경관석", "옹벽", "계단", "기초콘크리트"],
    "관수·배수 및 수경시설공사": ["관수", "배수", "스프링클러", "맹암거", "유공관", "집수정", "수경", "분수", "생태연못", "계류", "족욕장"],
    "조경조명 및 전기공사": ["조명", "공원등", "보안등", "수목투사등", "볼라드등"],
    "유지관리공사": ["유지관리", "관수관리", "병충해", "전정", "제초", "하자보수", "월동"],
}

SPECIES_TERMS = (
    "소나무", "느티나무", "이팝나무", "왕벚나무", "산벚나무", "배롱나무", "청단풍", "단풍나무",
    "산딸나무", "메타세쿼이아", "은행나무", "자작나무", "스트로브잣나무", "잣나무", "전나무",
    "주목", "향나무", "회화나무", "팽나무", "참느릅나무", "목련", "산수유", "매실나무",
    "영산홍", "자산홍", "회양목", "화살나무", "조팝나무", "철쭉", "산철쭉", "사철나무",
    "남천", "쥐똥나무", "병꽃나무", "수국", "라일락", "개나리", "진달래", "무궁화",
    "블루베리", "라벤더", "로즈마리", "허브",
    "한국잔디", "들잔디", "중지", "양잔디", "맥문동", "옥잠화", "비비추", "구절초", "수호초", "억새", "갈대",
)

FACILITY_TERMS = (
    "퍼걸러", "파고라", "사각퍼걸러", "육각정자", "정자", "등벤치", "평벤치", "벤치", "평의자",
    "야외테이블", "피크닉테이블", "조합놀이대", "그네", "시소", "흔들놀이", "야외운동기구", "운동기구",
    "종합안내판", "공간안내판", "방향안내판", "안내판", "수목표찰", "볼라드", "디자인펜스", "목재펜스", "목재휀스", "펜스", "울타리",
    "휴지통", "분리수거함", "음수대", "자전거보관대", "목재데크", "전망데크", "목교", "목재계단", "경계석",
    "족욕장", "세정·세족대", "흙먼지털이기", "미니온실", "플랜터", "파라솔", "농기구보관함", "이동식화장실",
)

PAVING_TERMS = (
    "화강석 판석", "화강석판석", "화강석 블록", "화강석블록", "투수블록", "투수성 블록",
    "투수콘크리트", "황토포장", "마사토포장", "탄성포장", "고무칩포장", "우레탄포장",
    "목재데크", "합성목재데크", "점토블록", "사고석포장", "잔디블록", "아스콘포장", "콘크리트포장",
)

DRAWING_NO_RE = re.compile(r"\b(?:LA|LS|LD|L|A|C|S)[\-]\d{2,4}(?:[\-_]\d{1,2})?\b")


def _file_sha256_fast(path: Path) -> str:
    """Fast fingerprint using head+tail chunks for huge files (>10MB), full hash for normal files."""
    size = path.stat().st_size
    h = hashlib.sha256()
    with path.open("rb") as f:
        if size <= 10 * 1024 * 1024:
            while chunk := f.read(65536):
                h.update(chunk)
        else:
            h.update(str(size).encode("ascii"))
            h.update(f.read(262144))
            f.seek(max(0, size - 262144))
            h.update(f.read(262144))
    return h.hexdigest()


def _sanitize_utf8(text: str) -> str:
    """Sanitize extracted text: strip surrogates, C0 controls, and leaked binary artifacts."""
    return sanitize_spec_text(text)


def parse_any_document(path: Path) -> dict[str, Any]:
    """Dispatch document parsing by file extension."""
    ext = path.suffix.lower()
    result: dict[str, Any] = {
        "text": "",
        "status": "parsed",
        "warning": "",
        "page_count": 0,
        "needs_vision": False,
        "summary": {},
    }
    try:
        if ext == ".hwpx":
            res = parse_hwpx(path)
            result["text"] = res.markdown
            result["page_count"] = max(1, res.section_count)
            result["summary"] = {
                "paragraphs": len(res.paragraphs),
                "tables": len(res.tables),
                "metadata": res.metadata,
            }
        elif ext == ".hwp":
            res = parse_legacy_hwp(path)
            result["text"] = res.text
            result["status"] = "warning"
            result["warning"] = res.warning
            result["summary"] = {"method": res.method}
        elif ext == ".pdf":
            res = parse_pdf(path)
            result["text"] = res.markdown
            result["page_count"] = res.page_count
            result["needs_vision"] = res.needs_vision
            if res.needs_vision:
                result["status"] = "warning"
            if res.warning:
                result["warning"] = res.warning
            result["summary"] = {"pages": res.page_count, "needs_vision": res.needs_vision}
        elif ext in (".xlsx", ".xls", ".csv"):
            res = parse_excel_or_csv(path)
            result["text"] = res.markdown
            result["page_count"] = len(res.sheet_names)
            result["summary"] = {"sheets": res.sheet_names, "rows": res.row_count}
        elif ext == ".docx":
            txt = parse_docx(path)
            result["text"] = txt
            result["page_count"] = 1
            result["summary"] = {"chars": len(txt)}
        elif ext in (".txt", ".md"):
            txt = parse_text(path)
            result["text"] = txt
            result["page_count"] = 1
            result["summary"] = {"chars": len(txt)}
        else:
            result["status"] = "warning"
            result["warning"] = f"지원하지 않는 확장자입니다: {ext}"
    except Exception as exc:
        result["status"] = "error"
        result["warning"] = f"파싱 오류: {exc}"
    result["text"] = _sanitize_utf8(result.get("text", ""))
    result["warning"] = _sanitize_utf8(result.get("warning", ""))
    return result


def normalize_spec_code(auth: str, nums: str) -> str:
    clean_nums = " ".join(nums.split())
    return f"{auth.upper()} {clean_nums}"


def _clean_title_candidate(raw: str, code: str) -> str:
    s = raw.replace(code, "")
    s = SPEC_CODE_RE.sub("", s)
    s = re.sub(r"^\s*[:：\-|·•\)\]\d\._]+\s*", "", s)
    s = re.sub(r"[_\-]+(수정|최종|원문)$", "", s)
    s = re.sub(r"\s+", " ", s).strip(" -:|_")
    # Only unwrap outer parens/brackets when they enclose the entire title as a single pair
    while len(s) >= 2 and (
        (s[0] == "(" and s[-1] == ")" and s.count("(") == 1 and s.count(")") == 1)
        or (s[0] == "[" and s[-1] == "]" and s.count("[") == 1 and s.count("]") == 1)
    ):
        s = s[1:-1].strip(" -:|_")
    # Clean genuinely dangling unmatched brackets at edges
    if s.count(")") > s.count("("):
        s = s.lstrip(") ")
    if s.count("]") > s.count("["):
        s = s.lstrip("] ")
    if s.count("(") > s.count(")"):
        s = s.rstrip("( ")
    if s.count("[") > s.count("]"):
        s = s.rstrip("[ ")
    return s[:120]


def _extract_year_hint(text_blob: str) -> int | None:
    m = YEAR_HINT_RE.search(text_blob)
    if m:
        yr = int(m.group(0))
        if 1995 <= yr <= 2035:
            return yr
    sm = SHORT_YEAR_RE.search(text_blob)
    if sm:
        yr = 2000 + int(sm.group(1))
        if 2000 <= yr <= 2035:
            return yr
    return None


def _chunk_single_standard(code: str, auth: str, year: int | None, title: str, text: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    clean_text = text.strip()
    if not clean_text:
        return [
            {
                "code": code,
                "authority": auth,
                "title": title,
                "year": year,
                "section_heading": title,
                "content": f"{code} {title}",
            }
        ]

    sub_splits = re.split(r"(?m)^(?=(?:#{1,3}\s*)?[1-3]\.\s*(?:일반사항|자재|시공))", clean_text)
    sub_splits = [s.strip() for s in sub_splits if s.strip()]
    if not sub_splits:
        sub_splits = [clean_text]

    for chunk in sub_splits:
        first_line = chunk.splitlines()[0].strip()[:80]
        if len(chunk) <= 8000:
            entries.append(
                {
                    "code": code,
                    "authority": auth,
                    "title": title,
                    "year": year,
                    "section_heading": first_line,
                    "content": chunk,
                }
            )
        else:
            for offset in range(0, len(chunk), 7500):
                entries.append(
                    {
                        "code": code,
                        "authority": auth,
                        "title": title,
                        "year": year,
                        "section_heading": f"{first_line} (part {offset // 7500 + 1})",
                        "content": chunk[offset : offset + 8000],
                    }
                )
    return entries


def extract_spec_entries(file_name: str, text: str) -> list[dict[str, Any]]:
    """Extract structured KCS/LHCS/SMCS/KDS specification code entries & section chunks."""
    fn_match = SPEC_CODE_RE.search(file_name)
    fn_year = _extract_year_hint(file_name)

    # Case 1: Filename clearly identifies a single specific standard (e.g. "KCS 34 40 05 식재공통.pdf")
    # Anchor on that primary code so cross-references inside "1.3 참고기준" don't pollute the index!
    if fn_match:
        code = normalize_spec_code(fn_match.group("auth"), fn_match.group("nums"))
        auth = fn_match.group("auth").upper()
        header_sample = text[:1200]
        # Prefer explicit "CODE : YYYY" in header, then year in filename/header
        year = int(fn_match.group("year")) if fn_match.group("year") else None
        if year is None:
            code_yr_m = re.search(rf"{re.escape(code)}\s*[:：\-]\s*((?:19|20)\d{{2}})", header_sample)
            if code_yr_m:
                year = int(code_yr_m.group(1))
        if year is None:
            year = fn_year or _extract_year_hint(header_sample)
        title = _clean_title_candidate(Path(file_name).stem, code) or code
        return _chunk_single_standard(code, auth, year, title, text)

    # Case 2: Combined/multi-code document without specific code in filename -> scan headings
    entries: list[dict[str, Any]] = []
    lines = text.splitlines()
    code_anchors: list[tuple[int, str, str, int | None, str]] = []
    seen_anchor_codes: set[str] = set()

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        m = SPEC_CODE_RE.search(stripped)
        if not m:
            continue
        code = normalize_spec_code(m.group("auth"), m.group("nums"))
        auth = m.group("auth").upper()
        year = int(m.group("year")) if m.group("year") else (_extract_year_hint(stripped[m.end() :]) or fn_year)
        is_heading_like = len(stripped) <= 100 or stripped.startswith(("#", code[:3]))
        if is_heading_like or code not in seen_anchor_codes:
            title = _clean_title_candidate(stripped, code)
            if not title and idx + 1 < len(lines):
                nxt = lines[idx + 1].strip()
                if nxt and len(nxt) <= 80 and not SPEC_CODE_RE.search(nxt):
                    title = _clean_title_candidate(nxt, code)
            if not title:
                title = _clean_title_candidate(Path(file_name).stem, code) or code
            code_anchors.append((idx, code, auth, year, title))
            seen_anchor_codes.add(code)

    if not code_anchors:
        stem = Path(file_name).stem
        chunk = text[:12000].strip()
        if chunk:
            entries.append(
                {
                    "code": f"REF {stem[:30]}",
                    "authority": "ETC",
                    "title": stem,
                    "year": fn_year,
                    "section_heading": "전문",
                    "content": chunk,
                }
            )
        return entries

    merged_anchors: list[tuple[int, str, str, int | None, str]] = []
    for anchor in code_anchors:
        if merged_anchors and merged_anchors[-1][1] == anchor[1] and (anchor[0] - merged_anchors[-1][0]) < 15:
            prev = merged_anchors[-1]
            merged_anchors[-1] = (
                prev[0],
                prev[1],
                prev[2],
                prev[3] or anchor[3],
                prev[4] if len(prev[4]) >= len(anchor[4]) else anchor[4],
            )
        else:
            merged_anchors.append(anchor)

    for i, (start_line, code, auth, year, title) in enumerate(merged_anchors):
        end_line = merged_anchors[i + 1][0] if i + 1 < len(merged_anchors) else len(lines)
        block_text = "\n".join(lines[start_line:end_line]).strip() or text[:8000].strip()
        entries.extend(_chunk_single_standard(code, auth, year, title, block_text))
    return entries


def extract_project_overview_from_texts(docs: list[dict[str, str]]) -> dict[str, Any]:
    """Deterministically extract project overview metadata from parsed project documents & filenames."""
    # Bound total text scanned for overview extraction so 100+ files remain instant (<0.2s)
    combined = "\n\n".join(f"[{d['file_name']}]\n{(d.get('text') or '')[:12000]}" for d in docs if d.get("text"))
    file_names = "\n".join(d["file_name"] for d in docs)

    def _find_field(patterns: list[str], source: str = combined) -> str:
        for pat in patterns:
            m = re.search(pat, source, re.MULTILINE)
            if m:
                val = m.group(1).strip(" :：|-★")
                val = re.sub(r"\s+", " ", val)
                if 2 <= len(val) <= 120:
                    return val
        return ""

    body_only = "\n\n".join((d.get("text") or "")[:12000] for d in docs if d.get("text"))
    project_name = _find_field(
        [
            r"(?:공\s*사\s*명|사\s*업\s*명|용\s*역\s*명)\s*[:：|]\s*([^\n|]+)",
            r"([가-힣A-Za-z0-9\s·\-]{3,60}(?:개발사업|공원\s*조성사업|조경\s*식재공사))",
            r"([가-힣A-Za-z0-9\s·\-]{3,60}조경공사)",
        ],
        source=body_only,
    )
    if not project_name or re.match(r"^\d+\s*표지", project_name):
        project_name = _find_field(
            [
                r"★?\s*([가-힣A-Za-z0-9\s·\-]{3,60}(?:개발사업|공원\s*조성사업|휴양단지[^\n_\.]*))",
            ],
            source=file_names,
        ) or project_name
    if not project_name and docs:
        stem = Path(docs[0]["file_name"]).stem
        project_name = re.sub(r"[\-_]*(내역서|수량산출서|도면|설계보고서|사업계획서)$", "", stem).strip(" ★")

    client = _find_field([r"(?:발\s*주\s*처|발\s*주\s*기\s*관|시\s*행\s*청|수\s*요\s*기\s*관)\s*[:：|]\s*([^\n|]+)"])
    designer = _find_field([r"(?:설\s*계\s*사|설\s*계\s*자|작\s*성\s*기\s*관|설계업체)\s*[:：|]\s*([^\n|]+)"])
    location = _find_field([r"(?:대\s*지\s*위\s*치|사\s*업\s*위\s*치|공\s*사\s*위\s*치|위\s*치)\s*[:：|]\s*([^\n|]+)"])
    period = _find_field([r"(?:공\s*사\s*기\s*간|사\s*업\s*기\s*간)\s*[:：|]\s*([^\n|]+)"])

    search_blob = combined + "\n" + file_names
    trades: list[str] = []
    for trade_name, keywords in TRADE_KEYWORDS.items():
        if any(kw in search_blob for kw in keywords):
            trades.append(trade_name)
    if "총칙 및 가설공사" not in trades and docs:
        trades.insert(0, "총칙 및 가설공사")

    planting: list[str] = []
    seen_plant: set[str] = set()
    for line in combined.splitlines()[:8000]:
        clean_line = line.replace("|", " ").strip()
        if not clean_line or len(clean_line) > 220:
            continue
        for sp in SPECIES_TERMS:
            if sp in clean_line:
                spec_m = re.findall(
                    r"(?:[HWRB]\s*\d+(?:\.\d+)?(?:\s*[x×X\*]\s*[HWRB]?\s*\d+(?:\.\d+)?){0,2})",
                    clean_line,
                )
                entry = f"{sp} ({', '.join(dict.fromkeys(spec_m))})" if spec_m else sp
                if entry not in seen_plant:
                    seen_plant.add(entry)
                    planting.append(entry)
                break

    facilities: list[str] = []
    seen_fac: set[str] = set()
    for term in FACILITY_TERMS:
        if term in search_blob and term not in seen_fac:
            seen_fac.add(term)
            facilities.append(term)

    paving: list[str] = []
    seen_pav: set[str] = set()
    for term in PAVING_TERMS:
        if term in search_blob and term not in seen_pav:
            seen_pav.add(term)
            paving.append(term)

    drawings = sorted(set(DRAWING_NO_RE.findall(search_blob)))[:80]

    return {
        "project_name": project_name,
        "client": client,
        "designer": designer,
        "location": location,
        "period": period,
        "trades": trades,
        "planting": planting[:60],
        "facilities": facilities[:50],
        "paving": paving[:30],
        "drawings": drawings,
    }


def _collect_files(folder: Path, extensions: set[str], recursive: bool) -> list[Path]:
    if not folder.exists() or not folder.is_dir():
        return []
    found: list[Path] = []
    if recursive:
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
            for fname in files:
                if fname.startswith("~$") or fname.startswith("."):
                    continue
                p = Path(root) / fname
                if p.suffix.lower() in extensions:
                    found.append(p)
    else:
        for p in folder.iterdir():
            if p.is_file() and not p.name.startswith(("~$", ".")) and p.suffix.lower() in extensions:
                found.append(p)
    return sorted(found, key=lambda x: str(x).lower())


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _refresh_overview_from_db(force: bool) -> None:
    with get_db() as conn:
        proj_rows = conn.execute(
            "SELECT file_name, extracted_text FROM source_files WHERE category = 'project'"
        ).fetchall()
    if not proj_rows:
        return
    extracted = extract_project_overview_from_texts(
        [{"file_name": r["file_name"], "text": r["extracted_text"]} for r in proj_rows]
    )
    current = get_project_overview()
    merged_update: dict[str, Any] = {}
    for k in ("project_name", "client", "designer", "location", "period"):
        if force or not current.get(k):
            if extracted.get(k):
                merged_update[k] = extracted[k]
    for k in ("trades", "planting", "facilities", "paving", "drawings"):
        if force or not current.get(k):
            merged_update[k] = extracted.get(k, [])
        else:
            merged_update[k] = list(dict.fromkeys([*current[k], *extracted.get(k, [])]))
    if merged_update:
        save_project_overview(merged_update)


def scan_workspace_stream(force: bool = False, refresh_overview: bool = True) -> Iterator[str]:
    """Incrementally scan & commit each file while streaming SSE progress events."""
    if not _SCAN_LOCK.acquire(timeout=15):
        yield _sse("error", {"message": "다른 폴더 스캔이 진행 중입니다. 완료 후 다시 시도해 주세요."})
        return

    try:
        settings = get_settings()
        eff_ref = settings["effective_reference_dir"]
        eff_proj = settings["effective_project_docs_dir"]
        ref_dir = Path(eff_ref) if eff_ref else None
        proj_dir = Path(eff_proj) if eff_proj else None
        recursive = bool(settings["include_subfolders"])

        ref_files = _collect_files(ref_dir, REFERENCE_EXTENSIONS, recursive) if ref_dir else []
        proj_files = _collect_files(proj_dir, PROJECT_DOC_EXTENSIONS, recursive) if proj_dir else []
        all_tasks: list[tuple[str, Path, Path]] = [
            *([("reference", ref_dir, p) for p in ref_files] if ref_dir else []),
            *([("project", proj_dir, p) for p in proj_files] if proj_dir else []),
        ]
        total = len(all_tasks)

        yield _sse(
            "start",
            {
                "total": total,
                "reference_count": len(ref_files),
                "project_count": len(proj_files),
            },
        )

        # Prune deleted / out-of-scope files first & load existing metadata map
        existing_maps: dict[str, dict[str, dict[str, Any]]] = {"reference": {}, "project": {}}
        with get_db() as conn:
            for category, file_list in (("reference", ref_files), ("project", proj_files)):
                current_paths = {str(p.resolve()) for p in file_list}
                rows = conn.execute(
                    "SELECT id, file_path, mtime, size_bytes, parse_status FROM source_files WHERE category = ?",
                    (category,),
                ).fetchall()
                for r in rows:
                    if r["file_path"] not in current_paths:
                        conn.execute("DELETE FROM source_files WHERE id = ?", (r["id"],))
                    else:
                        existing_maps[category][r["file_path"]] = dict(r)

        parsed_cnt = 0
        skipped_cnt = 0

        for idx, (category, folder, fpath) in enumerate(all_tasks, start=1):
            abs_str = str(fpath.resolve())
            try:
                rel_str = str(fpath.resolve().relative_to(folder.resolve()))
            except ValueError:
                rel_str = fpath.name

            stat = fpath.stat()
            prev = existing_maps[category].get(abs_str)
            needs_parse = (
                force
                or prev is None
                or abs(prev["mtime"] - stat.st_mtime) > 0.01
                or prev["size_bytes"] != stat.st_size
                or prev["parse_status"] == "pending"
            )

            pct = int((idx / max(1, total)) * 92)
            if not needs_parse:
                skipped_cnt += 1
                if idx % 10 == 0 or idx == total:
                    yield _sse(
                        "progress",
                        {
                            "current": idx,
                            "total": total,
                            "percent": pct,
                            "category": category,
                            "file_name": rel_str,
                            "skipped": True,
                        },
                    )
                continue

            yield _sse(
                "progress",
                {
                    "current": idx,
                    "total": total,
                    "percent": pct,
                    "category": category,
                    "file_name": rel_str,
                    "skipped": False,
                },
            )

            parsed = parse_any_document(fpath)
            sha = _file_sha256_fast(fpath)
            ts = now_iso()
            parsed_cnt += 1

            # Commit EACH file individually via UPSERT so partial progress is safe and overlapping folders never crash
            with get_db() as conn:
                conn.execute(
                    """
                    INSERT INTO source_files
                    (category, file_path, rel_path, file_name, ext, size_bytes, mtime, sha256,
                     parse_status, warning_msg, page_count, extracted_text, summary_json,
                     needs_vision, vision_analyzed, parsed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                    ON CONFLICT(file_path) DO UPDATE SET
                        category = excluded.category,
                        rel_path = excluded.rel_path,
                        file_name = excluded.file_name,
                        ext = excluded.ext,
                        size_bytes = excluded.size_bytes,
                        mtime = excluded.mtime,
                        sha256 = excluded.sha256,
                        parse_status = excluded.parse_status,
                        warning_msg = excluded.warning_msg,
                        page_count = excluded.page_count,
                        extracted_text = excluded.extracted_text,
                        summary_json = excluded.summary_json,
                        needs_vision = excluded.needs_vision,
                        parsed_at = excluded.parsed_at
                    """,
                    (
                        category,
                        abs_str,
                        rel_str,
                        fpath.name,
                        fpath.suffix.lower(),
                        stat.st_size,
                        stat.st_mtime,
                        sha,
                        parsed["status"],
                        parsed["warning"],
                        parsed["page_count"],
                        parsed["text"],
                        json.dumps(parsed["summary"], ensure_ascii=False),
                        1 if parsed["needs_vision"] else 0,
                        ts,
                    ),
                )
                row_id = conn.execute(
                    "SELECT id FROM source_files WHERE file_path = ?",
                    (abs_str,),
                ).fetchone()
                file_id = row_id["id"]

                if category == "reference":
                    conn.execute("DELETE FROM spec_index WHERE source_file_id = ?", (file_id,))
                    entries = extract_spec_entries(fpath.name, parsed["text"])
                    for ent in entries:
                        conn.execute(
                            """
                            INSERT INTO spec_index
                            (source_file_id, code, authority, title, year, section_heading, content)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                file_id,
                                ent["code"],
                                ent["authority"],
                                ent["title"],
                                ent["year"],
                                ent["section_heading"],
                                ent["content"],
                            ),
                        )

        yield _sse(
            "progress",
            {
                "current": total,
                "total": total,
                "percent": 96,
                "category": "index",
                "file_name": "FTS5 검색 인덱스 및 프로젝트 개요 갱신 중...",
                "skipped": False,
            },
        )

        with get_db() as conn:
            rebuild_spec_fts(conn)

        if refresh_overview:
            _refresh_overview_from_db(force=force)

        state = get_workspace_state()
        yield _sse(
            "done",
            {
                "parsed_count": parsed_cnt,
                "skipped_count": skipped_cnt,
                "total": total,
                "workspace": state,
            },
        )
    finally:
        _SCAN_LOCK.release()


def scan_workspace(force: bool = False, refresh_overview: bool = True) -> dict[str, Any]:
    """Synchronous scan wrapper reusing the fast incremental per-file scanner."""
    for _ in scan_workspace_stream(force=force, refresh_overview=refresh_overview):
        pass
    return get_workspace_state()


def get_indexed_codes() -> list[dict[str, Any]]:
    """Return deduplicated list of KCS/LHCS/SMCS/KDS codes present in reference specs."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT
                si.code,
                si.authority,
                MAX(si.title) AS title,
                MAX(si.year) AS year,
                COUNT(si.id) AS chunk_count,
                GROUP_CONCAT(DISTINCT sf.file_name) AS source_files
            FROM spec_index si
            JOIN source_files sf ON sf.id = si.source_file_id
            GROUP BY si.code, si.authority
            ORDER BY si.authority, si.code
            """
        ).fetchall()
    return [
        {
            "code": r["code"],
            "authority": r["authority"],
            "title": r["title"],
            "year": r["year"],
            "chunk_count": r["chunk_count"],
            "source_files": (r["source_files"] or "").split(",") if r["source_files"] else [],
        }
        for r in rows
    ]


def get_workspace_state() -> dict[str, Any]:
    """Return complete Step 1 dashboard payload."""
    settings = get_settings()
    ref_str = settings["effective_reference_dir"]
    proj_str = settings["effective_project_docs_dir"]
    ref_exists = bool(ref_str and Path(ref_str).exists() and Path(ref_str).is_dir())
    proj_exists = bool(proj_str and Path(proj_str).exists() and Path(proj_str).is_dir())
    with get_db() as conn:
        file_rows = conn.execute(
            """
            SELECT id, category, file_path, rel_path, file_name, ext, size_bytes,
                   parse_status, warning_msg, page_count, summary_json,
                   needs_vision, vision_analyzed, parsed_at,
                   LENGTH(extracted_text) AS text_length
            FROM source_files
            ORDER BY category, rel_path
            """
        ).fetchall()

    ref_files = []
    proj_files = []
    for r in file_rows:
        item = dict(r)
        item["summary"] = json.loads(item.pop("summary_json") or "{}")
        item["needs_vision"] = bool(item["needs_vision"])
        item["vision_analyzed"] = bool(item["vision_analyzed"])
        if item["category"] == "reference":
            ref_files.append(item)
        else:
            proj_files.append(item)

    return {
        "folders": {
            "reference_dir": settings["reference_dir"],
            "effective_reference_dir": ref_str,
            "reference_exists": ref_exists,
            "default_reference_dir": settings["default_reference_dir"],
            "project_docs_dir": settings["project_docs_dir"],
            "effective_project_docs_dir": proj_str,
            "project_docs_exists": proj_exists,
            "default_project_docs_dir": settings["default_project_docs_dir"],
            "include_subfolders": settings["include_subfolders"],
        },
        "reference_files": ref_files,
        "project_files": proj_files,
        "indexed_codes": get_indexed_codes(),
        "overview": get_project_overview(),
    }
