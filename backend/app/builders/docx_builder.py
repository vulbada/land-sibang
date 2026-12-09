"""python-docx builder for Chapters, Covers, and Final Merged Specifications (Portrait & Landscape)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from app.builders.md_ast import DocBlock, InlineSpan, parse_markdown_blocks
from app.utils.text_clean import sanitize_spec_text


def _hex_to_rgb(hex_str: str, default: tuple[int, int, int] = (30, 58, 95)) -> RGBColor:
    s = (hex_str or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return RGBColor(int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            pass
    return RGBColor(*default)


def _apply_korean_font(run, font_name: str, size_pt: float, bold: bool = False, italic: bool = False, color: RGBColor | None = None) -> None:
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), font_name)


def _set_cell_shading(cell, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex.lstrip("#"))
    tc_pr.append(shd)


def _set_cell_borders(cell, color: str = "475569", sz: str = "4", val: str = "single", sides=("top", "left", "bottom", "right")) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{side}")
        if side in sides and val != "none":
            el.set(qn("w:val"), val)
            el.set(qn("w:sz"), sz)
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), color.lstrip("#"))
        else:
            el.set(qn("w:val"), "none")
        borders.append(el)
    tc_pr.append(borders)


def _set_cell_margins(cell, top=100, bottom=100, left=140, right=140) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tc_pr.append(mar)


def _add_page_number_field(paragraph, font_name: str) -> None:
    r1 = paragraph.add_run("- ")
    _apply_korean_font(r1, font_name, 8.5, color=RGBColor(100, 116, 139))

    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")

    r_num = paragraph.add_run()
    _apply_korean_font(r_num, font_name, 8.5, color=RGBColor(100, 116, 139))
    r_num._r.append(fld_begin)
    r_num._r.append(instr)
    r_num._r.append(fld_sep)
    r_num._r.append(fld_end)

    r2 = paragraph.add_run(" -")
    _apply_korean_font(r2, font_name, 8.5, color=RGBColor(100, 116, 139))


def _configure_section(doc: Document, orientation: str, header_text: str, font_name: str, hide_first_hf: bool) -> float:
    sec = doc.sections[0]
    if orientation == "landscape":
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width = Mm(297)
        sec.page_height = Mm(210)
        body_mm = 257.0
    else:
        sec.orientation = WD_ORIENT.PORTRAIT
        sec.page_width = Mm(210)
        sec.page_height = Mm(297)
        body_mm = 170.0
    sec.top_margin = Mm(20)
    sec.bottom_margin = Mm(18)
    sec.left_margin = Mm(20)
    sec.right_margin = Mm(20)
    sec.header_distance = Mm(12)
    sec.footer_distance = Mm(12)
    sec.different_first_page_header_footer = hide_first_hf

    if header_text:
        hp = sec.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hr = hp.add_run(header_text)
        _apply_korean_font(hr, font_name, 8.5, color=RGBColor(100, 116, 139))

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _add_page_number_field(fp, font_name)
    return body_mm


def _append_spans(p, spans: list[InlineSpan], font_name: str, size_pt: float, default_bold: bool = False, color: RGBColor = RGBColor(30, 41, 59)) -> None:
    for sp in spans:
        run = p.add_run(sanitize_spec_text(sp.text))
        if sp.annotation:
            _apply_korean_font(run, font_name, max(8.5, size_pt - 1.0), italic=True, color=RGBColor(71, 85, 105))
        else:
            _apply_korean_font(run, font_name, size_pt, bold=(default_bold or sp.bold), color=color)


def _render_blocks_to_docx(doc: Document, blocks: list[DocBlock], font_name: str, body_mm: float) -> None:
    for blk in blocks:
        if blk.kind == "hr":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run("─" * 45)
            _apply_korean_font(r, font_name, 8.5, color=RGBColor(148, 163, 184))
        elif blk.kind == "h1":
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(12)
            p.paragraph_format.keep_with_next = True
            _append_spans(p, blk.spans, font_name, 16.0, default_bold=True, color=RGBColor(15, 23, 42))
        elif blk.kind == "h2":
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(12)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.keep_with_next = True
            _append_spans(p, blk.spans, font_name, 13.0, default_bold=True, color=RGBColor(30, 41, 59))
        elif blk.kind == "h3":
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.keep_with_next = True
            _append_spans(p, blk.spans, font_name, 11.0, default_bold=True, color=RGBColor(30, 41, 59))
        elif blk.kind in ("indent_l2", "indent_l3", "indent_l4", "para"):
            p = doc.add_paragraph()
            p.paragraph_format.line_spacing = 1.45
            p.paragraph_format.space_after = Pt(4)
            if blk.kind == "indent_l2":
                p.paragraph_format.left_indent = Mm(6)
                p.paragraph_format.first_line_indent = Mm(-4)
            elif blk.kind == "indent_l3":
                p.paragraph_format.left_indent = Mm(11)
                p.paragraph_format.first_line_indent = Mm(-4)
            elif blk.kind == "indent_l4":
                p.paragraph_format.left_indent = Mm(16)
                p.paragraph_format.first_line_indent = Mm(-4)
            _append_spans(p, blk.spans, font_name, 10.0)
        elif blk.kind == "table" and blk.rows:
            col_cnt = max(len(r) for r in blk.rows)
            tbl = doc.add_table(rows=len(blk.rows), cols=col_cnt)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            col_w_mm = body_mm / max(1, col_cnt)
            for r_idx, row in enumerate(blk.rows):
                is_hdr = r_idx == 0
                for c_idx in range(col_cnt):
                    cell = tbl.cell(r_idx, c_idx)
                    cell.width = Mm(col_w_mm)
                    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                    _set_cell_margins(cell, top=80, bottom=80, left=120, right=120)
                    _set_cell_borders(cell, color="334155" if is_hdr else "64748B", sz="6" if is_hdr else "4")
                    if is_hdr:
                        _set_cell_shading(cell, "E2E8F0")
                    p = cell.paragraphs[0]
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if is_hdr else WD_ALIGN_PARAGRAPH.LEFT
                    p.paragraph_format.space_before = Pt(0)
                    p.paragraph_format.space_after = Pt(0)
                    txt = sanitize_spec_text(row[c_idx] if c_idx < len(row) else "")
                    r = p.add_run(txt)
                    _apply_korean_font(r, font_name, 9.5 if is_hdr else 9.0, bold=is_hdr)
            sp = doc.add_paragraph()
            sp.paragraph_format.space_after = Pt(4)


def _render_cover_to_docx(doc: Document, cover: dict[str, Any], orientation: str) -> None:
    font_name = cover.get("font_family") or "맑은 고딕"
    accent_hex = cover.get("accent_color") or "#1E3A5F"
    accent_rgb = _hex_to_rgb(accent_hex)
    tmpl = cover.get("template_id") or "official"
    bstyle = cover.get("border_style") or "double"
    align = WD_ALIGN_PARAGRAPH.LEFT if cover.get("text_align") == "left" else WD_ALIGN_PARAGRAPH.CENTER
    title_pt = float(cover.get("title_font_size") or 28)

    body_mm = 257.0 if orientation == "landscape" else 170.0
    total_h_mm = 160.0 if orientation == "landscape" else 245.0

    tbl = doc.add_table(rows=3, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    border_val = "none" if bstyle == "none" else ("double" if bstyle == "double" else "single")
    border_sz = "4" if bstyle == "thin" else "12"

    row_heights = [total_h_mm * 0.18, total_h_mm * 0.50, total_h_mm * 0.32]

    def _add_logo(cell, path_str: str, pos: str, width_mm: int) -> None:
        if not path_str:
            return
        p_file = Path(path_str)
        if not p_file.exists():
            return
        lp = cell.add_paragraph()
        lp.alignment = (
            WD_ALIGN_PARAGRAPH.LEFT
            if pos.endswith("left")
            else (WD_ALIGN_PARAGRAPH.RIGHT if pos.endswith("right") else WD_ALIGN_PARAGRAPH.CENTER)
        )
        run = lp.add_run()
        run.add_picture(str(p_file), width=Mm(max(15, min(110, width_mm))))

    # Row 0: Doc type / accent band
    c0 = tbl.cell(0, 0)
    c0.width = Mm(body_mm)
    c0.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    tbl.rows[0].height = Mm(row_heights[0])
    _set_cell_margins(c0, top=180, bottom=180, left=300, right=300)
    if tmpl in ("modern", "eco"):
        _set_cell_shading(c0, accent_hex)
        _set_cell_borders(c0, color=accent_hex, sz=border_sz, val="single")
        r0_color = RGBColor(255, 255, 255)
    else:
        _set_cell_borders(c0, color=accent_hex, sz=border_sz, val=border_val, sides=("top", "left", "right"))
        r0_color = accent_rgb

    if cover.get("doc_number"):
        p_num = c0.paragraphs[0]
        p_num.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        rn = p_num.add_run(f"관리번호: {cover['doc_number']}")
        _apply_korean_font(rn, font_name, 10.0, color=r0_color)
        p_dt = c0.add_paragraph()
    else:
        p_dt = c0.paragraphs[0]
    p_dt.alignment = align
    rdt = p_dt.add_run(cover.get("doc_type") or "실시설계")
    _apply_korean_font(rdt, font_name, 13.0, bold=True, color=r0_color)

    for p_key, pos_key, w_key in (
        ("client_logo_path", "client_logo_pos", "client_logo_width_mm"),
        ("designer_logo_path", "designer_logo_pos", "designer_logo_width_mm"),
    ):
        if (cover.get(pos_key) or "").startswith("top"):
            _add_logo(c0, cover.get(p_key, ""), cover.get(pos_key, "top-right"), int(cover.get(w_key, 36)))

    # Row 1: Main title & Subtitle
    c1 = tbl.cell(1, 0)
    c1.width = Mm(body_mm)
    c1.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    tbl.rows[1].height = Mm(row_heights[1])
    _set_cell_margins(c1, top=240, bottom=240, left=340, right=340)
    if tmpl == "modern":
        _set_cell_borders(c1, color=accent_hex, sz="24", val="single", sides=("left",))
    else:
        _set_cell_borders(c1, color=accent_hex, sz=border_sz, val=border_val, sides=("left", "right"))

    p_title = c1.paragraphs[0]
    p_title.alignment = align
    p_title.paragraph_format.space_after = Pt(14)
    rt = p_title.add_run(cover.get("main_title") or "조경공사 시방서")
    _apply_korean_font(rt, font_name, title_pt, bold=True, color=RGBColor(15, 23, 42))

    p_sub = c1.add_paragraph()
    p_sub.alignment = align
    rs = p_sub.add_run(cover.get("sub_title") or "조경공사 시방서")
    _apply_korean_font(rs, font_name, 18.0, bold=True, color=accent_rgb)

    # Row 2: Metadata & bottom logos
    c2 = tbl.cell(2, 0)
    c2.width = Mm(body_mm)
    c2.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    tbl.rows[2].height = Mm(row_heights[2])
    _set_cell_margins(c2, top=200, bottom=200, left=340, right=340)
    if tmpl == "official":
        _set_cell_shading(c2, "F8FAFC")
        _set_cell_borders(c2, color=accent_hex, sz=border_sz, val=border_val, sides=("left", "right", "bottom"))
    elif tmpl == "modern":
        _set_cell_borders(c2, color=accent_hex, sz="24", val="single", sides=("left",))
    else:
        _set_cell_borders(c2, color=accent_hex, sz=border_sz, val=border_val, sides=("left", "right", "bottom"))

    first_meta = True
    for label, val in (
        ("", cover.get("date_text") or ""),
        ("발 주 처 : ", cover.get("client_name") or ""),
        ("설 계 사 : ", cover.get("designer_name") or ""),
    ):
        if not val:
            continue
        mp = c2.paragraphs[0] if first_meta else c2.add_paragraph()
        first_meta = False
        mp.alignment = align
        mp.paragraph_format.space_after = Pt(6)
        if label:
            rl = mp.add_run(label)
            _apply_korean_font(rl, font_name, 12.0, bold=True, color=RGBColor(51, 65, 85))
        rv = mp.add_run(val)
        _apply_korean_font(rv, font_name, 12.0, bold=(not label), color=RGBColor(15, 23, 42))

    for p_key, pos_key, w_key in (
        ("client_logo_path", "client_logo_pos", "client_logo_width_mm"),
        ("designer_logo_path", "designer_logo_pos", "designer_logo_width_mm"),
    ):
        if not (cover.get(pos_key) or "").startswith("top"):
            _add_logo(c2, cover.get(p_key, ""), cover.get(pos_key, "bottom-center"), int(cover.get(w_key, 42)))


def _render_toc_to_docx(doc: Document, chapters: list[dict[str, Any]], font_name: str) -> None:
    p_t = doc.add_paragraph()
    p_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_t.paragraph_format.space_after = Pt(18)
    rt = p_t.add_run("목    차")
    _apply_korean_font(rt, font_name, 18.0, bold=True, color=RGBColor(15, 23, 42))

    for ch in chapters:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(3)
        codes = ", ".join(ch.get("mapped_codes") or [])
        r = p.add_run(f"제{ch['chapter_no']}장  {ch['title']}")
        _apply_korean_font(r, font_name, 11.5, bold=True, color=RGBColor(15, 23, 42))
        if codes:
            rc = p.add_run(f"   [{codes}]")
            _apply_korean_font(rc, font_name, 9.0, color=RGBColor(100, 116, 139))
        for sec in ch.get("sections") or []:
            sp = doc.add_paragraph()
            sp.paragraph_format.left_indent = Mm(10)
            sp.paragraph_format.space_after = Pt(2)
            sr = sp.add_run(f"{sec['section_code']}  {sec['title']}")
            _apply_korean_font(sr, font_name, 10.0, color=RGBColor(51, 65, 85))


def build_chapter_docx(
    out_path: Path,
    chapter: dict[str, Any],
    project_name: str = "조경공사 시방서",
    font_family: str = "맑은 고딕",
    orientation: str = "portrait",
) -> Path:
    doc = Document()
    body_mm = _configure_section(
        doc,
        orientation=orientation,
        header_text=f"{project_name}  |  제{chapter['chapter_no']}장 {chapter['title']}",
        font_name=font_family,
        hide_first_hf=False,
    )
    blocks = parse_markdown_blocks(chapter.get("content_md") or f"# 제{chapter['chapter_no']}장 {chapter['title']}")
    _render_blocks_to_docx(doc, blocks, font_family, body_mm)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path


def build_cover_docx(
    out_path: Path,
    cover: dict[str, Any],
    orientation: str | None = None,
) -> Path:
    eff_orient = orientation or cover.get("page_orientation") or "portrait"
    doc = Document()
    _configure_section(doc, orientation=eff_orient, header_text="", font_name=cover.get("font_family") or "맑은 고딕", hide_first_hf=True)
    _render_cover_to_docx(doc, cover, eff_orient)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path


def build_merged_docx(
    out_path: Path,
    chapters: list[dict[str, Any]],
    cover: dict[str, Any] | None = None,
    include_cover: bool = True,
    include_toc: bool = True,
    project_name: str = "조경공사 시방서",
    font_family: str = "맑은 고딕",
    orientation: str = "portrait",
) -> Path:
    doc = Document()
    has_cover = bool(include_cover and cover)
    body_mm = _configure_section(
        doc,
        orientation=orientation,
        header_text=f"{project_name}  |  조경공사 시방서",
        font_name=font_family,
        hide_first_hf=has_cover,
    )
    need_break = False

    if has_cover and cover is not None:
        _render_cover_to_docx(doc, cover, orientation)
        need_break = True

    if include_toc and chapters:
        if need_break:
            doc.add_page_break()
        _render_toc_to_docx(doc, chapters, font_family)
        need_break = True

    for ch in chapters:
        if need_break:
            doc.add_page_break()
        blocks = parse_markdown_blocks(ch.get("content_md") or f"# 제{ch['chapter_no']}장 {ch['title']}")
        _render_blocks_to_docx(doc, blocks, font_family, body_mm)
        need_break = True

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    return out_path
