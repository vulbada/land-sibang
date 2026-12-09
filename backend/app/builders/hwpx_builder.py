"""First-class OWPML (KS X 6101) HWPX builder for Chapters, Covers (with BinData logos), and Final Merge.

Supports both Portrait (A4 세로, WIDELY) and Landscape (A4 가로, NARROWLY) orientations,
consistent Korean typography (맑은 고딕 / 함초롬바탕), tables, page breaks, running
headers/footers, first-page cover visibility hiding, and automated integrity validation.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any
from PIL import Image

from app.builders.base_template_gen import (
    BODY_HEIGHT_LANDSCAPE_HWP,
    BODY_HEIGHT_PORTRAIT_HWP,
    BODY_WIDTH_LANDSCAPE_HWP,
    BODY_WIDTH_PORTRAIT_HWP,
    BORDER_COVER_BAND,
    BORDER_COVER_CLEAN,
    BORDER_COVER_FRAME,
    BORDER_COVER_LEFT_BAR,
    BORDER_COVER_META,
    BORDER_TABLE_CELL,
    BORDER_TABLE_HEADER,
    CHAR_ANNOTATION,
    CHAR_BODY,
    CHAR_BODY_BOLD,
    CHAR_COVER_DOCTYPE,
    CHAR_COVER_INVERSE,
    CHAR_COVER_META,
    CHAR_COVER_META_LABEL,
    CHAR_COVER_SUBTITLE,
    CHAR_COVER_TITLE,
    CHAR_H1,
    CHAR_H2,
    CHAR_H3,
    CHAR_HEADER_FOOTER,
    CHAR_TBL_CELL,
    CHAR_TBL_HEADER,
    CHAR_TOC_CHAPTER,
    CHAR_TOC_SECTION,
    CHAR_TOC_TITLE,
    MM_TO_HWP,
    OWPML_NS_DECL,
    PARA_BODY,
    PARA_CENTER,
    PARA_H1,
    PARA_H2,
    PARA_H3,
    PARA_INDENT_L2,
    PARA_INDENT_L3,
    PARA_INDENT_L4,
    PARA_LEFT,
    PARA_RIGHT,
    PARA_TBL_CENTER,
    PARA_TBL_HEADER,
    PARA_TBL_LEFT,
    PARA_TOC_CH,
    PARA_TOC_SEC,
    _xml_escape,
    build_content_hpf,
    build_header_xml,
    build_section_pr_xml,
    write_hwpx_package,
)
from app.builders.hwpx_validator import validate_hwpx
from app.builders.md_ast import DocBlock, InlineSpan, parse_markdown_blocks


class _IdCounter:
    def __init__(self, start: int = 100):
        self._val = start

    def next(self) -> int:
        self._val += 1
        return self._val


def _body_dims(orientation: str) -> tuple[int, int]:
    if orientation == "landscape":
        return BODY_WIDTH_LANDSCAPE_HWP, BODY_HEIGHT_LANDSCAPE_HWP
    return BODY_WIDTH_PORTRAIT_HWP, BODY_HEIGHT_PORTRAIT_HWP


def _runs_xml(spans: list[InlineSpan], base_char_id: int) -> str:
    out: list[str] = []
    for sp in spans:
        if sp.annotation:
            cid = CHAR_ANNOTATION
        elif sp.bold and base_char_id == CHAR_BODY:
            cid = CHAR_BODY_BOLD
        else:
            cid = base_char_id
        out.append(f'<hp:run charPrIDRef="{cid}"><hp:t>{_xml_escape(sp.text)}</hp:t></hp:run>')
    return "".join(out) or f'<hp:run charPrIDRef="{base_char_id}"><hp:t/></hp:run>'


def _para_xml(
    ids: _IdCounter,
    text_or_spans: str | list[InlineSpan],
    para_id: int = PARA_BODY,
    char_id: int = CHAR_BODY,
    page_break: bool = False,
    leading_run_inner: str = "",
) -> str:
    pb = "1" if page_break else "0"
    pid = ids.next()
    if isinstance(text_or_spans, str):
        runs = f'<hp:run charPrIDRef="{char_id}">{leading_run_inner}<hp:t>{_xml_escape(text_or_spans)}</hp:t></hp:run>'
    else:
        if leading_run_inner:
            first = text_or_spans[0] if text_or_spans else InlineSpan("")
            rest = text_or_spans[1:] if len(text_or_spans) > 1 else []
            first_cid = CHAR_ANNOTATION if first.annotation else (CHAR_BODY_BOLD if first.bold and char_id == CHAR_BODY else char_id)
            runs = (
                f'<hp:run charPrIDRef="{first_cid}">{leading_run_inner}<hp:t>{_xml_escape(first.text)}</hp:t></hp:run>'
                + (_runs_xml(rest, char_id) if rest else "")
            )
        else:
            runs = _runs_xml(text_or_spans, char_id)

    return (
        f'  <hp:p id="{pid}" paraPrIDRef="{para_id}" styleIDRef="0" pageBreak="{pb}" columnBreak="0" merged="0">\n'
        f'    {runs}\n'
        f'  </hp:p>'
    )


def _header_footer_ctrls_xml(ids: _IdCounter, header_text: str, body_width: int) -> str:
    hdr_pid = ids.next()
    ftr_pid = ids.next()
    return (
        '<hp:ctrl><hp:colPr id="" type="NEWSPAPER" layout="LEFT" colCount="1" sameSz="1" sameGap="0"/></hp:ctrl>'
        '<hp:ctrl>'
        '<hp:header id="1" applyPageType="BOTH">'
        f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="TOP" '
        f'linkListIDRef="0" linkListNextIDRef="0" textWidth="{body_width}" textHeight="0" hasTextRef="0" hasNumRef="0">'
        f'<hp:p id="{hdr_pid}" paraPrIDRef="{PARA_RIGHT}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
        f'<hp:run charPrIDRef="{CHAR_HEADER_FOOTER}"><hp:t>{_xml_escape(header_text)}</hp:t></hp:run>'
        '</hp:p>'
        '</hp:subList>'
        '</hp:header>'
        '</hp:ctrl>'
        '<hp:ctrl>'
        '<hp:footer id="2" applyPageType="BOTH">'
        f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="BOTTOM" '
        f'linkListIDRef="0" linkListNextIDRef="0" textWidth="{body_width}" textHeight="0" hasTextRef="0" hasNumRef="0">'
        f'<hp:p id="{ftr_pid}" paraPrIDRef="{PARA_CENTER}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
        f'<hp:run charPrIDRef="{CHAR_HEADER_FOOTER}"><hp:t>- </hp:t></hp:run>'
        f'<hp:run charPrIDRef="{CHAR_HEADER_FOOTER}"><hp:ctrl><hp:autoNum num="1" numType="PAGE">'
        '<hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar="" supscript="0"/>'
        '</hp:autoNum></hp:ctrl></hp:run>'
        f'<hp:run charPrIDRef="{CHAR_HEADER_FOOTER}"><hp:t> -</hp:t></hp:run>'
        '</hp:p>'
        '</hp:subList>'
        '</hp:footer>'
        '</hp:ctrl>'
    )


def _table_xml(ids: _IdCounter, rows: list[list[str]], body_width: int) -> str:
    if not rows:
        return ""
    row_cnt = len(rows)
    col_cnt = max(len(r) for r in rows)
    if col_cnt == 0:
        return ""

    # Distribute column widths proportionally by average content length (bounded nicely)
    weights = []
    for c in range(col_cnt):
        lens = [max(4, min(40, len(r[c]))) for r in rows if c < len(r)]
        weights.append(sum(lens) / max(1, len(lens)))
    total_w = sum(weights) or col_cnt
    col_widths = [max(4000, int(body_width * (w / total_w))) for w in weights]
    # Adjust final column to match exact body_width
    diff = body_width - sum(col_widths)
    col_widths[-1] = max(3000, col_widths[-1] + diff)

    row_height = 1800
    tbl_height = row_height * row_cnt
    tbl_id = ids.next()

    tr_parts: list[str] = []
    for r_idx, row in enumerate(rows):
        is_hdr = r_idx == 0
        bf = BORDER_TABLE_HEADER if is_hdr else BORDER_TABLE_CELL
        cp = CHAR_TBL_HEADER if is_hdr else CHAR_TBL_CELL
        pp = PARA_TBL_HEADER if is_hdr else PARA_TBL_LEFT
        tc_parts: list[str] = []
        for c_idx in range(col_cnt):
            cell_txt = row[c_idx] if c_idx < len(row) else ""
            cw = col_widths[c_idx]
            cell_lines = cell_txt.split("\n") if cell_txt else [""]
            p_xmls = []
            for ln in cell_lines:
                p_xmls.append(
                    f'<hp:p id="{ids.next()}" paraPrIDRef="{pp}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                    f'<hp:run charPrIDRef="{cp}"><hp:t>{_xml_escape(ln)}</hp:t></hp:run></hp:p>'
                )
            tc_parts.append(
                f'<hp:tc name="" header="{"1" if is_hdr else "0"}" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="{bf}">'
                f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" '
                f'linkListIDRef="0" linkListNextIDRef="0" textWidth="{max(1000, cw - 566)}" textHeight="0" hasTextRef="0" hasNumRef="0">'
                + "".join(p_xmls)
                + '</hp:subList>'
                f'<hp:cellAddr colAddr="{c_idx}" rowAddr="{r_idx}"/>'
                '<hp:cellSpan colSpan="1" rowSpan="1"/>'
                f'<hp:cellSz width="{cw}" height="{row_height}"/>'
                '<hp:cellMargin left="283" right="283" top="150" bottom="150"/>'
                '</hp:tc>'
            )
        tr_parts.append("<hp:tr>" + "".join(tc_parts) + "</hp:tr>")

    tbl_inner = (
        f'<hp:tbl id="{tbl_id}" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" '
        f'lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="1" rowCnt="{row_cnt}" colCnt="{col_cnt}" '
        f'cellSpacing="0" borderFillIDRef="{BORDER_TABLE_CELL}" noAdjust="0">'
        f'<hp:sz width="{body_width}" widthRelTo="ABSOLUTE" height="{tbl_height}" heightRelTo="ABSOLUTE" protect="0"/>'
        '<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" '
        'vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
        '<hp:outMargin left="0" right="0" top="180" bottom="220"/>'
        '<hp:inMargin left="283" right="283" top="150" bottom="150"/>'
        + "".join(tr_parts)
        + "</hp:tbl>"
    )
    return (
        f'  <hp:p id="{ids.next()}" paraPrIDRef="{PARA_BODY}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">\n'
        f'    <hp:run charPrIDRef="{CHAR_BODY}">{tbl_inner}</hp:run>\n'
        f'  </hp:p>'
    )


def _prepare_logo_binary(
    logo_path_str: str,
    item_id: str,
    width_mm: int,
) -> tuple[tuple[str, str, str], tuple[str, bytes], tuple[int, int]] | None:
    """Convert logo image to PNG bytes, compute HWPUNIT size, and return manifest/binary info."""
    if not logo_path_str:
        return None
    p = Path(logo_path_str)
    if not p.exists() or not p.is_file():
        return None
    try:
        with Image.open(p) as im:
            im = im.convert("RGBA")
            w_px, h_px = im.size
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            png_bytes = buf.getvalue()
        target_w_hwp = int(max(15, min(120, width_mm)) * MM_TO_HWP)
        target_h_hwp = max(1200, int(target_w_hwp * (h_px / max(1, w_px))))
        href = f"BinData/{item_id}.png"
        return (
            (item_id, href, "image/png"),
            (href, png_bytes),
            (target_w_hwp, target_h_hwp),
        )
    except Exception:
        return None


def _pic_xml(ids: _IdCounter, item_id: str, w_hwp: int, h_hwp: int) -> str:
    pic_id = ids.next()
    inst_id = ids.next() + 100000
    return (
        f'<hp:pic id="{pic_id}" zOrder="0" numberingType="PICTURE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" '
        f'lock="0" dropcapstyle="None" href="" groupLevel="0" instid="{inst_id}" reverse="0">'
        '<hp:offset x="0" y="0"/>'
        f'<hp:orgSz width="{w_hwp}" height="{h_hwp}"/>'
        f'<hp:curSz width="{w_hwp}" height="{h_hwp}"/>'
        '<hp:flip horizontal="0" vertical="0"/>'
        f'<hp:rotationInfo angle="0" centerX="{w_hwp // 2}" centerY="{h_hwp // 2}" rotateimage="1"/>'
        '<hp:renderingInfo>'
        '<hc:transMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
        '<hc:scaMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
        '<hc:rotMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
        '</hp:renderingInfo>'
        f'<hc:img binaryItemIDRef="{item_id}" bright="0" contrast="0" effect="REAL_PIC" alpha="0"/>'
        f'<hp:imgRect><hc:pt0 x="0" y="0"/><hc:pt1 x="{w_hwp}" y="0"/><hc:pt2 x="{w_hwp}" y="{h_hwp}"/><hc:pt3 x="0" y="{h_hwp}"/></hp:imgRect>'
        f'<hp:imgClip left="0" right="{w_hwp}" top="0" bottom="{h_hwp}"/>'
        '<hp:inMargin left="0" right="0" top="0" bottom="0"/>'
        f'<hp:imgDim dimwidth="{w_hwp}" dimheight="{h_hwp}"/>'
        '<hp:effects/>'
        f'<hp:sz width="{w_hwp}" widthRelTo="ABSOLUTE" height="{h_hwp}" heightRelTo="ABSOLUTE" protect="0"/>'
        '<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" '
        'vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="CENTER" vertOffset="0" horzOffset="0"/>'
        '<hp:outMargin left="0" right="0" top="120" bottom="120"/>'
        '</hp:pic>'
    )


def _pos_to_para_align(pos: str) -> int:
    if pos.endswith("left"):
        return PARA_LEFT
    if pos.endswith("right"):
        return PARA_RIGHT
    return PARA_CENTER


def _build_cover_paragraphs_xml(
    ids: _IdCounter,
    cover: dict[str, Any],
    orientation: str,
    leading_sec_ctrl: str,
) -> tuple[list[str], list[tuple[str, str, str]], dict[str, bytes]]:
    """Build editable OWPML cover layout table + embedded BinData logos."""
    body_w, body_h = _body_dims(orientation)
    tmpl = cover.get("template_id", "official")
    align_para = PARA_LEFT if cover.get("text_align") == "left" else PARA_CENTER

    binary_manifest: list[tuple[str, str, str]] = []
    binary_files: dict[str, bytes] = {}
    top_logos: list[str] = []
    bottom_logos: list[str] = []

    for key_prefix, path_key, pos_key, w_key in (
        ("logo_client", "client_logo_path", "client_logo_pos", "client_logo_width_mm"),
        ("logo_designer", "designer_logo_path", "designer_logo_pos", "designer_logo_width_mm"),
    ):
        prep = _prepare_logo_binary(cover.get(path_key, ""), key_prefix, int(cover.get(w_key, 40)))
        if prep:
            m_item, b_item, (lw, lh) = prep
            binary_manifest.append(m_item)
            binary_files[b_item[0]] = b_item[1]
            pos = cover.get(pos_key, "bottom-center")
            pic_p = (
                f'<hp:p id="{ids.next()}" paraPrIDRef="{_pos_to_para_align(pos)}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
                f'<hp:run charPrIDRef="{CHAR_BODY}">{_pic_xml(ids, key_prefix, lw, lh)}</hp:run>'
                '</hp:p>'
            )
            if pos.startswith("top"):
                top_logos.append(pic_p)
            else:
                bottom_logos.append(pic_p)

    doc_type = cover.get("doc_type") or "실시설계"
    main_title = cover.get("main_title") or "조경공사 시방서"
    sub_title = cover.get("sub_title") or "조경공사 시방서"
    client_name = cover.get("client_name") or ""
    designer_name = cover.get("designer_name") or ""
    date_text = cover.get("date_text") or ""
    doc_number = cover.get("doc_number") or ""

    # Choose outer frame borderFill per template
    if tmpl == "modern":
        outer_bf = BORDER_COVER_LEFT_BAR
    else:
        outer_bf = BORDER_COVER_FRAME

    # Build 3-row cover grid inside the outer frame: Top Band/DocType | Center Title Block | Bottom Metadata Block
    row1_h = int(body_h * 0.16)
    row2_h = int(body_h * 0.48)
    row3_h = max(12000, body_h - row1_h - row2_h - 1500)

    # Row 1 cell (Header band for modern/eco, clean formal header for official)
    r1_bf = BORDER_COVER_BAND if tmpl in ("modern", "eco") else BORDER_COVER_CLEAN
    r1_char = CHAR_COVER_INVERSE if tmpl in ("modern", "eco") else CHAR_COVER_DOCTYPE
    r1_paras: list[str] = []
    if doc_number:
        r1_paras.append(
            f'<hp:p id="{ids.next()}" paraPrIDRef="{PARA_RIGHT}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
            f'<hp:run charPrIDRef="{r1_char}"><hp:t>관리번호: {_xml_escape(doc_number)}</hp:t></hp:run></hp:p>'
        )
    r1_paras.append(
        f'<hp:p id="{ids.next()}" paraPrIDRef="{align_para}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
        f'<hp:run charPrIDRef="{r1_char}"><hp:t>{_xml_escape(doc_type)}</hp:t></hp:run></hp:p>'
    )
    r1_paras.extend(top_logos)

    # Row 2 cell (Main Title + Sub Title)
    r2_paras = [
        f'<hp:p id="{ids.next()}" paraPrIDRef="{align_para}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
        f'<hp:run charPrIDRef="{CHAR_COVER_TITLE}"><hp:t>{_xml_escape(main_title)}</hp:t></hp:run></hp:p>',
        f'<hp:p id="{ids.next()}" paraPrIDRef="{align_para}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
        f'<hp:run charPrIDRef="{CHAR_BODY}"><hp:t> </hp:t></hp:run></hp:p>',
        f'<hp:p id="{ids.next()}" paraPrIDRef="{align_para}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
        f'<hp:run charPrIDRef="{CHAR_COVER_SUBTITLE}"><hp:t>{_xml_escape(sub_title)}</hp:t></hp:run></hp:p>',
    ]

    # Row 3 cell (Date, Client, Designer, Bottom Logos)
    r3_paras: list[str] = []
    if date_text:
        r3_paras.append(
            f'<hp:p id="{ids.next()}" paraPrIDRef="{align_para}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
            f'<hp:run charPrIDRef="{CHAR_COVER_META}"><hp:t>{_xml_escape(date_text)}</hp:t></hp:run></hp:p>'
        )
    if client_name:
        r3_paras.append(
            f'<hp:p id="{ids.next()}" paraPrIDRef="{align_para}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
            f'<hp:run charPrIDRef="{CHAR_COVER_META_LABEL}"><hp:t>발 주 처 : </hp:t></hp:run>'
            f'<hp:run charPrIDRef="{CHAR_COVER_META}"><hp:t>{_xml_escape(client_name)}</hp:t></hp:run></hp:p>'
        )
    if designer_name:
        r3_paras.append(
            f'<hp:p id="{ids.next()}" paraPrIDRef="{align_para}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
            f'<hp:run charPrIDRef="{CHAR_COVER_META_LABEL}"><hp:t>설 계 사 : </hp:t></hp:run>'
            f'<hp:run charPrIDRef="{CHAR_COVER_META}"><hp:t>{_xml_escape(designer_name)}</hp:t></hp:run></hp:p>'
        )
    r3_paras.extend(bottom_logos)
    if not r3_paras:
        r3_paras.append(
            f'<hp:p id="{ids.next()}" paraPrIDRef="{align_para}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">'
            f'<hp:run charPrIDRef="{CHAR_COVER_META}"><hp:t> </hp:t></hp:run></hp:p>'
        )

    inner_w = max(10000, body_w - 2200)
    r3_bf = BORDER_COVER_META if tmpl == "official" else BORDER_COVER_CLEAN

    def _cover_row(r_idx: int, h: int, bf: int, v_align: str, paras: list[str]) -> str:
        return (
            '<hp:tr>'
            f'<hp:tc name="" header="0" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="{bf}">'
            f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="{v_align}" '
            f'linkListIDRef="0" linkListNextIDRef="0" textWidth="{inner_w}" textHeight="0" hasTextRef="0" hasNumRef="0">'
            + "".join(paras)
            + '</hp:subList>'
            f'<hp:cellAddr colAddr="0" rowAddr="{r_idx}"/>'
            '<hp:cellSpan colSpan="1" rowSpan="1"/>'
            f'<hp:cellSz width="{body_w}" height="{h}"/>'
            '<hp:cellMargin left="1100" right="1100" top="700" bottom="700"/>'
            '</hp:tc>'
            '</hp:tr>'
        )

    tbl_xml = (
        f'<hp:tbl id="{ids.next()}" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" '
        f'lock="0" dropcapstyle="None" pageBreak="NONE" repeatHeader="0" rowCnt="3" colCnt="1" '
        f'cellSpacing="0" borderFillIDRef="{outer_bf}" noAdjust="0">'
        f'<hp:sz width="{body_w}" widthRelTo="ABSOLUTE" height="{row1_h + row2_h + row3_h}" heightRelTo="ABSOLUTE" protect="0"/>'
        '<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" '
        'vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="CENTER" vertOffset="0" horzOffset="0"/>'
        '<hp:outMargin left="0" right="0" top="0" bottom="0"/>'
        '<hp:inMargin left="800" right="800" top="600" bottom="600"/>'
        + _cover_row(0, row1_h, r1_bf, "CENTER", r1_paras)
        + _cover_row(1, row2_h, outer_bf, "CENTER", r2_paras)
        + _cover_row(2, row3_h, r3_bf, "CENTER", r3_paras)
        + '</hp:tbl>'
    )

    cover_p = (
        f'  <hp:p id="{ids.next()}" paraPrIDRef="{PARA_CENTER}" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">\n'
        f'    <hp:run charPrIDRef="{CHAR_BODY}">{leading_sec_ctrl}{tbl_xml}</hp:run>\n'
        f'  </hp:p>'
    )
    return [cover_p], binary_manifest, binary_files


def _blocks_to_hwpx_paragraphs(
    ids: _IdCounter,
    blocks: list[DocBlock],
    body_width: int,
    first_page_break: bool = False,
    leading_sec_ctrl: str = "",
) -> list[str]:
    paras: list[str] = []
    consumed_leading = not bool(leading_sec_ctrl)
    consumed_pb = not first_page_break

    for blk in blocks:
        pb = not consumed_pb
        lead = leading_sec_ctrl if not consumed_leading else ""

        if blk.kind == "table":
            # Attach leading_sec_ctrl or page_break on a tiny spacer paragraph if table is first
            if not consumed_leading or not consumed_pb:
                paras.append(_para_xml(ids, "", PARA_BODY, CHAR_BODY, page_break=pb, leading_run_inner=lead))
                consumed_leading = True
                consumed_pb = True
            paras.append(_table_xml(ids, blk.rows, body_width))
            continue

        consumed_leading = True
        consumed_pb = True
        if blk.kind == "hr":
            paras.append(_para_xml(ids, "─" * 40, PARA_CENTER, CHAR_HEADER_FOOTER, page_break=pb, leading_run_inner=lead))
        elif blk.kind == "h1":
            paras.append(_para_xml(ids, blk.spans, PARA_H1, CHAR_H1, page_break=pb, leading_run_inner=lead))
        elif blk.kind == "h2":
            paras.append(_para_xml(ids, blk.spans, PARA_H2, CHAR_H2, page_break=pb, leading_run_inner=lead))
        elif blk.kind == "h3":
            paras.append(_para_xml(ids, blk.spans, PARA_H3, CHAR_H3, page_break=pb, leading_run_inner=lead))
        elif blk.kind == "indent_l2":
            paras.append(_para_xml(ids, blk.spans, PARA_INDENT_L2, CHAR_BODY, page_break=pb, leading_run_inner=lead))
        elif blk.kind == "indent_l3":
            paras.append(_para_xml(ids, blk.spans, PARA_INDENT_L3, CHAR_BODY, page_break=pb, leading_run_inner=lead))
        elif blk.kind == "indent_l4":
            paras.append(_para_xml(ids, blk.spans, PARA_INDENT_L4, CHAR_BODY, page_break=pb, leading_run_inner=lead))
        else:
            paras.append(_para_xml(ids, blk.spans, PARA_BODY, CHAR_BODY, page_break=pb, leading_run_inner=lead))

    if not paras:
        paras.append(_para_xml(ids, " ", PARA_BODY, CHAR_BODY, page_break=first_page_break, leading_run_inner=leading_sec_ctrl))
    return paras


def _build_toc_paragraphs(ids: _IdCounter, chapters: list[dict[str, Any]], page_break: bool) -> list[str]:
    paras: list[str] = [
        _para_xml(ids, "목    차", PARA_CENTER, CHAR_TOC_TITLE, page_break=page_break),
        _para_xml(ids, " ", PARA_BODY, CHAR_BODY),
    ]
    for ch in chapters:
        codes = ", ".join(ch.get("mapped_codes") or [])
        code_suffix = f"   [{codes}]" if codes else ""
        paras.append(
            _para_xml(
                ids,
                f"제{ch['chapter_no']}장  {ch['title']}{code_suffix}",
                PARA_TOC_CH,
                CHAR_TOC_CHAPTER,
            )
        )
        for sec in ch.get("sections") or []:
            sec_codes = ", ".join(sec.get("mapped_codes") or [])
            s_suf = f" ({sec_codes})" if sec_codes else ""
            paras.append(
                _para_xml(
                    ids,
                    f"{sec['section_code']}  {sec['title']}{s_suf}",
                    PARA_TOC_SEC,
                    CHAR_TOC_SECTION,
                )
            )
    return paras


def _assemble_and_validate(
    out_path: Path,
    title: str,
    header_xml: str,
    body_paragraphs: list[str],
    preview_text: str,
    binary_manifest: list[tuple[str, str, str]] = (),
    binary_files: dict[str, bytes] | None = None,
) -> Path:
    section0_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>\n'
        f'<hs:sec {OWPML_NS_DECL}>\n'
        + "\n".join(body_paragraphs)
        + "\n</hs:sec>\n"
    )
    content_hpf = build_content_hpf(title=title, binary_items=binary_manifest)
    write_hwpx_package(
        out_path=out_path,
        header_xml=header_xml,
        section0_xml=section0_xml,
        content_hpf=content_hpf,
        preview_text=preview_text,
        binary_files=binary_files,
    )
    res = validate_hwpx(out_path)
    if not res.valid:
        raise RuntimeError(f"생성된 HWPX 검증 실패: {'; '.join(res.errors)}")
    return out_path


def build_chapter_hwpx(
    out_path: Path,
    chapter: dict[str, Any],
    project_name: str = "조경공사 시방서",
    font_family: str = "맑은 고딕",
    orientation: str = "portrait",
) -> Path:
    """Export a single chapter to a validated HWPX file."""
    ids = _IdCounter()
    body_w, _ = _body_dims(orientation)
    sec_pr = build_section_pr_xml(orientation=orientation, hide_first_hf=False)
    header_label = f"{project_name}  |  제{chapter['chapter_no']}장 {chapter['title']}"
    leading = sec_pr + _header_footer_ctrls_xml(ids, header_label, body_w)

    blocks = parse_markdown_blocks(chapter.get("content_md") or f"# 제{chapter['chapter_no']}장 {chapter['title']}")
    paras = _blocks_to_hwpx_paragraphs(ids, blocks, body_w, first_page_break=False, leading_sec_ctrl=leading)

    return _assemble_and_validate(
        out_path=out_path,
        title=f"제{chapter['chapter_no']}장 {chapter['title']}",
        header_xml=build_header_xml(font_family=font_family),
        body_paragraphs=paras,
        preview_text=f"제{chapter['chapter_no']}장 {chapter['title']}\n{(chapter.get('content_md') or '')[:400]}",
    )


def build_cover_hwpx(
    out_path: Path,
    cover: dict[str, Any],
    orientation: str | None = None,
) -> Path:
    """Export standalone cover design as an editable OWPML HWPX file."""
    eff_orient = orientation or cover.get("page_orientation") or "portrait"
    ids = _IdCounter()
    sec_pr = build_section_pr_xml(orientation=eff_orient, hide_first_hf=True)
    leading = (
        sec_pr
        + '<hp:ctrl><hp:colPr id="" type="NEWSPAPER" layout="LEFT" colCount="1" sameSz="1" sameGap="0"/></hp:ctrl>'
    )
    cover_paras, bin_manifest, bin_files = _build_cover_paragraphs_xml(ids, cover, eff_orient, leading)
    header_xml = build_header_xml(
        font_family=cover.get("font_family") or "맑은 고딕",
        accent_color=cover.get("accent_color") or "#1E3A5F",
        cover_border_style=cover.get("border_style") or "double",
        cover_title_pt=int(cover.get("title_font_size") or 28),
    )
    return _assemble_and_validate(
        out_path=out_path,
        title=cover.get("main_title") or "조경공사 시방서 표지",
        header_xml=header_xml,
        body_paragraphs=cover_paras,
        preview_text=f"{cover.get('main_title', '')} - {cover.get('sub_title', '')}",
        binary_manifest=bin_manifest,
        binary_files=bin_files,
    )


def build_merged_hwpx(
    out_path: Path,
    chapters: list[dict[str, Any]],
    cover: dict[str, Any] | None = None,
    include_cover: bool = True,
    include_toc: bool = True,
    project_name: str = "조경공사 시방서",
    font_family: str = "맑은 고딕",
    orientation: str = "portrait",
) -> Path:
    """Build final integrated HWPX: Cover (hidden page#) + Auto TOC + Chapters (pageBreak each)."""
    ids = _IdCounter()
    body_w, _ = _body_dims(orientation)
    has_cover = bool(include_cover and cover)
    sec_pr = build_section_pr_xml(orientation=orientation, hide_first_hf=has_cover)
    header_label = f"{project_name}  |  조경공사 시방서"
    leading = sec_pr + _header_footer_ctrls_xml(ids, header_label, body_w)

    all_paras: list[str] = []
    bin_manifest: list[tuple[str, str, str]] = []
    bin_files: dict[str, bytes] = {}
    leading_used = False

    if has_cover and cover is not None:
        c_paras, bin_manifest, bin_files = _build_cover_paragraphs_xml(ids, cover, orientation, leading)
        all_paras.extend(c_paras)
        leading_used = True

    if include_toc and chapters:
        toc_paras = _build_toc_paragraphs(ids, chapters, page_break=leading_used)
        if not leading_used:
            # Inject leading section control into first TOC paragraph
            toc_paras[0] = _para_xml(ids, "목    차", PARA_CENTER, CHAR_TOC_TITLE, page_break=False, leading_run_inner=leading)
            leading_used = True
        all_paras.extend(toc_paras)

    for ch in chapters:
        blocks = parse_markdown_blocks(ch.get("content_md") or f"# 제{ch['chapter_no']}장 {ch['title']}")
        ch_paras = _blocks_to_hwpx_paragraphs(
            ids,
            blocks,
            body_w,
            first_page_break=leading_used,
            leading_sec_ctrl=("" if leading_used else leading),
        )
        all_paras.extend(ch_paras)
        leading_used = True

    header_xml = build_header_xml(
        font_family=font_family,
        accent_color=(cover.get("accent_color") if cover else "#1E3A5F") or "#1E3A5F",
        cover_border_style=(cover.get("border_style") if cover else "double") or "double",
        cover_title_pt=int((cover.get("title_font_size") if cover else 28) or 28),
    )
    return _assemble_and_validate(
        out_path=out_path,
        title=project_name,
        header_xml=header_xml,
        body_paragraphs=all_paras,
        preview_text=f"{project_name} 통합 조경공사 시방서 ({len(chapters)}개 장)",
        binary_manifest=bin_manifest,
        binary_files=bin_files,
    )
