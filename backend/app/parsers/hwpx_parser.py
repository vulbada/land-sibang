"""Pure-Python HWPX (OWPML KS X 6101) parser using zipfile + lxml.

Extracts paragraphs and tables (including colSpan/rowSpan merged cells) into
clean Markdown preserving exact reading order without Hancom Office installed.
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from lxml import etree

HP_NS = "http://www.hancom.co.kr/hwpml/2011/paragraph"
HS_NS = "http://www.hancom.co.kr/hwpml/2011/section"
OPF_NS = "http://www.idpf.org/2007/opf/"

NS = {
    "hp": HP_NS,
    "hs": HS_NS,
    "opf": OPF_NS,
}


@dataclass
class HwpxParseResult:
    markdown: str
    paragraphs: list[str] = field(default_factory=list)
    tables: list[list[list[str]]] = field(default_factory=list)
    section_count: int = 0
    metadata: dict[str, str] = field(default_factory=dict)


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _natural_sort_key(name: str) -> list[int | str]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", name)]


def _extract_section_paths(zf: zipfile.ZipFile) -> list[str]:
    """Determine ordered section XML paths from content.hpf spine or fallback sort."""
    names = set(zf.namelist())
    ordered: list[str] = []
    if "Contents/content.hpf" in names:
        try:
            hpf = etree.fromstring(zf.read("Contents/content.hpf"))
            manifest: dict[str, str] = {}
            for item in hpf.findall(".//opf:manifest/opf:item", NS):
                iid = item.get("id")
                href = item.get("href")
                if iid and href:
                    manifest[iid] = href
            for ref in hpf.findall(".//opf:spine/opf:itemref", NS):
                href = manifest.get(ref.get("idref", ""))
                if href and "section" in href.lower() and href in names:
                    ordered.append(href)
        except Exception:
            ordered = []
    if not ordered:
        ordered = sorted(
            [n for n in names if re.match(r"^Contents/section\d+\.xml$", n, re.IGNORECASE)],
            key=_natural_sort_key,
        )
    return ordered


def _extract_metadata(zf: zipfile.ZipFile) -> dict[str, str]:
    meta: dict[str, str] = {}
    if "Contents/content.hpf" not in zf.namelist():
        return meta
    try:
        hpf = etree.fromstring(zf.read("Contents/content.hpf"))
        title_el = hpf.find(".//opf:metadata/opf:title", NS)
        if title_el is not None and title_el.text:
            meta["title"] = title_el.text.strip()
        for m in hpf.findall(".//opf:metadata/opf:meta", NS):
            k = m.get("name")
            if k and m.text:
                meta[k] = m.text.strip()
    except Exception:
        pass
    return meta


def _extract_text_from_t(t_el: etree._Element) -> str:
    """Extract text inside <hp:t>, handling inline lineBreak/tab/fwSpace/nbSpace."""
    parts: list[str] = []
    if t_el.text:
        parts.append(t_el.text)
    for child in t_el:
        lname = _local_name(child.tag)
        if lname == "lineBreak":
            parts.append("\n")
        elif lname == "tab":
            parts.append("\t")
        elif lname in ("fwSpace", "nbSpace"):
            parts.append(" ")
        elif lname == "hyphen":
            parts.append("-")
        else:
            if child.text:
                parts.append(child.text)
        if child.tail:
            parts.append(child.tail)
    return "".join(parts)


def _extract_cell_text(tc_el: etree._Element) -> str:
    """Extract concatenated text (and any nested tables) inside a single <hp:tc>."""
    lines: list[str] = []
    sublist = tc_el.find(f"{{{HP_NS}}}subList")
    p_container = sublist if sublist is not None else tc_el
    for p in p_container.findall(f"{{{HP_NS}}}p"):
        p_chunks: list[str] = []
        for run in p.findall(f"{{{HP_NS}}}run"):
            for child in run:
                lname = _local_name(child.tag)
                if lname == "t":
                    p_chunks.append(_extract_text_from_t(child))
                elif lname == "tbl":
                    nested_grid = _parse_table_grid(child)
                    nested_flat = " / ".join(
                        " | ".join(c for c in row if c) for row in nested_grid if any(row)
                    )
                    if nested_flat:
                        p_chunks.append(nested_flat)
        line = "".join(p_chunks).strip()
        if line:
            lines.append(line)
    # Collapse internal newlines cleanly for Markdown cell safety
    joined = "<br>".join(lines)
    return joined.replace("|", "\\|").replace("\r", "").replace("\n", "<br>").strip()


def _parse_table_grid(tbl_el: etree._Element) -> list[list[str]]:
    """Reconstruct an exact 2D matrix from <hp:tbl>, respecting cellAddr and cellSpan."""
    tr_list = tbl_el.findall(f"{{{HP_NS}}}tr")
    if not tr_list:
        return []

    declared_rows = int(tbl_el.get("rowCnt") or len(tr_list))
    declared_cols = int(tbl_el.get("colCnt") or 0)

    # First pass: determine true grid extents from cellAddr + cellSpan
    placed_cells: list[tuple[int, int, int, int, str]] = []
    max_r = declared_rows
    max_c = declared_cols

    for r_fallback, tr in enumerate(tr_list):
        c_fallback = 0
        for tc in tr.findall(f"{{{HP_NS}}}tc"):
            addr = tc.find(f"{{{HP_NS}}}cellAddr")
            span = tc.find(f"{{{HP_NS}}}cellSpan")
            col_addr = int(addr.get("colAddr")) if addr is not None and addr.get("colAddr") is not None else c_fallback
            row_addr = int(addr.get("rowAddr")) if addr is not None and addr.get("rowAddr") is not None else r_fallback
            col_span = max(1, int(span.get("colSpan", "1")) if span is not None else 1)
            row_span = max(1, int(span.get("rowSpan", "1")) if span is not None else 1)
            text = _extract_cell_text(tc)
            placed_cells.append((row_addr, col_addr, row_span, col_span, text))
            max_r = max(max_r, row_addr + row_span)
            max_c = max(max_c, col_addr + col_span)
            c_fallback = col_addr + col_span

    if max_r == 0 or max_c == 0:
        return []

    grid: list[list[str | None]] = [[None for _ in range(max_c)] for _ in range(max_r)]
    for r0, c0, rspan, cspan, text in placed_cells:
        for dr in range(rspan):
            for dc in range(cspan):
                rr, cc = r0 + dr, c0 + dc
                if 0 <= rr < max_r and 0 <= cc < max_c:
                    if dr == 0 and dc == 0:
                        grid[rr][cc] = text
                    elif grid[rr][cc] is None:
                        # Fill merged companion cells with empty string (or keep header continuity)
                        grid[rr][cc] = ""

    return [[cell if cell is not None else "" for cell in row] for row in grid]


def grid_to_markdown(grid: list[list[str]]) -> str:
    """Convert a 2D table grid into a clean GFM Markdown table."""
    if not grid:
        return ""
    col_cnt = max(len(row) for row in grid)
    if col_cnt == 0:
        return ""
    norm = [row + [""] * (col_cnt - len(row)) for row in grid]
    header = norm[0]
    sep = ["---"] * col_cnt
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(sep) + " |",
    ]
    for row in norm[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def parse_hwpx(path: str | Path) -> HwpxParseResult:
    """Parse an HWPX file into Markdown, preserving reading order and table structure."""
    hwpx_path = Path(path)
    if not zipfile.is_zipfile(hwpx_path):
        raise ValueError(f"유효한 HWPX(ZIP) 파일이 아닙니다: {hwpx_path.name}")

    blocks: list[str] = []
    paragraphs: list[str] = []
    tables: list[list[list[str]]] = []

    with zipfile.ZipFile(hwpx_path, "r") as zf:
        metadata = _extract_metadata(zf)
        section_paths = _extract_section_paths(zf)

        for sec_path in section_paths:
            root = etree.fromstring(zf.read(sec_path))
            # Iterate direct paragraphs inside <hs:sec>
            for p in root.findall(f"{{{HP_NS}}}p"):
                text_parts: list[str] = []
                p_tables: list[list[list[str]]] = []

                for run in p.findall(f"{{{HP_NS}}}run"):
                    for child in run:
                        lname = _local_name(child.tag)
                        if lname == "t":
                            text_parts.append(_extract_text_from_t(child))
                        elif lname == "tbl":
                            grid = _parse_table_grid(child)
                            if grid:
                                p_tables.append(grid)
                        elif lname == "ctrl":
                            # Skip header/footer controls in body stream to prevent noise
                            continue

                para_text = "".join(text_parts).strip()
                if para_text:
                    paragraphs.append(para_text)
                    blocks.append(para_text)

                for grid in p_tables:
                    tables.append(grid)
                    md_tbl = grid_to_markdown(grid)
                    if md_tbl:
                        blocks.append(md_tbl)

    markdown = "\n\n".join(blocks).strip()
    return HwpxParseResult(
        markdown=markdown,
        paragraphs=paragraphs,
        tables=tables,
        section_count=len(section_paths),
        metadata=metadata,
    )
