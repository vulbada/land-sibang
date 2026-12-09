"""Playwright (Edge/Chrome Headless) HTML-to-PDF & Cover PNG builder with A4 Portrait/Landscape support."""
from __future__ import annotations

import base64
import html
import mimetypes
from pathlib import Path
from typing import Any

import pymupdf
from playwright.sync_api import sync_playwright

from app.builders.md_ast import DocBlock, InlineSpan, parse_markdown_blocks
from app.utils.text_clean import sanitize_spec_text


def _font_css(font_family: str) -> str:
    if font_family == "함초롬바탕":
        return "'HCR Batang', '함초롬바탕', 'Batang', 'Malgun Gothic', serif"
    return "'Malgun Gothic', '맑은 고딕', 'Apple SD Gothic Neo', sans-serif"


def _logo_data_uri(path_str: str) -> str:
    if not path_str:
        return ""
    p = Path(path_str)
    if not p.exists() or not p.is_file():
        return ""
    mime = mimetypes.guess_type(str(p))[0] or "image/png"
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _spans_to_html(spans: list[InlineSpan]) -> str:
    parts: list[str] = []
    for sp in spans:
        esc = html.escape(sanitize_spec_text(sp.text))
        if sp.annotation:
            parts.append(f'<span class="spec-note">{esc}</span>')
        elif sp.bold:
            parts.append(f"<strong>{esc}</strong>")
        else:
            parts.append(esc)
    return "".join(parts)


def _blocks_to_html(blocks: list[DocBlock]) -> str:
    parts: list[str] = []
    for blk in blocks:
        if blk.kind == "hr":
            parts.append('<hr class="spec-hr"/>')
        elif blk.kind == "h1":
            parts.append(f'<h1 class="spec-h1">{_spans_to_html(blk.spans)}</h1>')
        elif blk.kind == "h2":
            parts.append(f'<h2 class="spec-h2">{_spans_to_html(blk.spans)}</h2>')
        elif blk.kind == "h3":
            parts.append(f'<h3 class="spec-h3">{_spans_to_html(blk.spans)}</h3>')
        elif blk.kind == "indent_l2":
            parts.append(f'<p class="indent-l2">{_spans_to_html(blk.spans)}</p>')
        elif blk.kind == "indent_l3":
            parts.append(f'<p class="indent-l3">{_spans_to_html(blk.spans)}</p>')
        elif blk.kind == "indent_l4":
            parts.append(f'<p class="indent-l4">{_spans_to_html(blk.spans)}</p>')
        elif blk.kind == "table" and blk.rows:
            head = blk.rows[0]
            body = blk.rows[1:]
            th_html = "".join(f"<th>{html.escape(sanitize_spec_text(c)).replace(chr(10), '<br/>')}</th>" for c in head)
            tr_html = "".join(
                "<tr>" + "".join(f"<td>{html.escape(sanitize_spec_text(c)).replace(chr(10), '<br/>')}</td>" for c in row) + "</tr>"
                for row in body
            )
            parts.append(f'<table class="spec-table"><thead><tr>{th_html}</tr></thead><tbody>{tr_html}</tbody></table>')
        else:
            parts.append(f'<p class="spec-p">{_spans_to_html(blk.spans)}</p>')
    return "\n".join(parts)


def render_cover_html(cover: dict[str, Any], orientation: str) -> str:
    font_stack = _font_css(cover.get("font_family") or "맑은 고딕")
    accent = cover.get("accent_color") or "#1E3A5F"
    tmpl = cover.get("template_id") or "official"
    bstyle = cover.get("border_style") or "double"
    align = cover.get("text_align") or "center"
    title_pt = int(cover.get("title_font_size") or 28)

    page_w = "297mm" if orientation == "landscape" else "210mm"
    page_h = "210mm" if orientation == "landscape" else "297mm"

    border_css = "none"
    if bstyle == "double":
        border_css = f"4px double {accent}"
    elif bstyle == "solid":
        border_css = f"3px solid {accent}"
    elif bstyle == "thin":
        border_css = f"1.2px solid {accent}"

    def _logo_tag(path_key: str, pos_key: str, w_key: str, slot_prefix: str) -> str:
        pos = cover.get(pos_key) or ""
        if not pos.startswith(slot_prefix):
            return ""
        uri = _logo_data_uri(cover.get(path_key, ""))
        if not uri:
            return ""
        w_mm = max(15, min(110, int(cover.get(w_key, 40))))
        justify = "flex-start" if pos.endswith("left") else ("flex-end" if pos.endswith("right") else "center")
        return f'<div style="display:flex;justify-content:{justify};margin:6px 0;"><img src="{uri}" style="width:{w_mm}mm;max-height:26mm;object-fit:contain;"/></div>'

    top_logos = _logo_tag("client_logo_path", "client_logo_pos", "client_logo_width_mm", "top") + _logo_tag(
        "designer_logo_path", "designer_logo_pos", "designer_logo_width_mm", "top"
    )
    bottom_logos = _logo_tag("client_logo_path", "client_logo_pos", "client_logo_width_mm", "bottom") + _logo_tag(
        "designer_logo_path", "designer_logo_pos", "designer_logo_width_mm", "bottom"
    )

    doc_type = html.escape(cover.get("doc_type") or "실시설계")
    main_title = html.escape(cover.get("main_title") or "조경공사 시방서")
    sub_title = html.escape(cover.get("sub_title") or "조경공사 시방서")
    client_name = html.escape(cover.get("client_name") or "")
    designer_name = html.escape(cover.get("designer_name") or "")
    date_text = html.escape(cover.get("date_text") or "")
    doc_number = html.escape(cover.get("doc_number") or "")

    meta_rows = []
    if date_text:
        meta_rows.append(f'<div class="meta-date">{date_text}</div>')
    if client_name:
        meta_rows.append(f'<div class="meta-row"><span class="meta-label">발 주 처</span><span class="meta-val">{client_name}</span></div>')
    if designer_name:
        meta_rows.append(f'<div class="meta-row"><span class="meta-label">설 계 사</span><span class="meta-val">{designer_name}</span></div>')
    meta_html = "\n".join(meta_rows)

    doc_num_html = f'<div class="doc-num">관리번호: {doc_number}</div>' if doc_number else ""

    if tmpl == "modern":
        inner_body = f"""
        <div class="frame modern-frame">
          <div class="modern-band">
            {doc_num_html}
            <div class="doc-type inverse">{doc_type}</div>
          </div>
          <div class="modern-content">
            {top_logos}
            <div class="title-block">
              <h1 class="main-title">{main_title}</h1>
              <div class="accent-rule"></div>
              <div class="sub-title">{sub_title}</div>
            </div>
            <div class="meta-block">
              {meta_html}
              {bottom_logos}
            </div>
          </div>
        </div>"""
    elif tmpl == "eco":
        inner_body = f"""
        <div class="frame eco-frame">
          <div class="eco-top">
            {doc_num_html}
            <div class="eco-pill">{doc_type}</div>
            {top_logos}
          </div>
          <div class="title-block">
            <h1 class="main-title">{main_title}</h1>
            <div class="eco-divider"><span>◆</span></div>
            <div class="sub-title">{sub_title}</div>
          </div>
          <div class="eco-footer">
            {meta_html}
            {bottom_logos}
          </div>
        </div>"""
    else:
        inner_body = f"""
        <div class="frame official-frame">
          <div class="official-top">
            {doc_num_html}
            <div class="doc-type">{doc_type}</div>
            {top_logos}
          </div>
          <div class="title-block">
            <h1 class="main-title">{main_title}</h1>
            <div class="sub-title">{sub_title}</div>
          </div>
          <div class="official-meta">
            {meta_html}
            {bottom_logos}
          </div>
        </div>"""

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8"/>
<style>
@page {{ size: A4 {orientation}; margin: 0; }}
* {{ box-sizing: border-box; }}
html, body {{
  margin: 0; padding: 0;
  width: {page_w}; height: {page_h};
  font-family: {font_stack};
  color: #0F172A;
  background: #FFFFFF;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}}
.page-wrap {{
  width: {page_w}; height: {page_h};
  padding: 16mm;
  display: flex;
}}
.frame {{
  width: 100%; height: 100%;
  display: flex; flex-direction: column; justify-content: space-between;
  text-align: {align};
}}
.official-frame {{
  border: {border_css};
  padding: 14mm 16mm;
}}
.modern-frame {{
  border: 1px solid #E2E8F0;
  border-left: 7mm solid {accent};
  padding: 0;
}}
.modern-band {{
  background: {accent};
  color: #FFFFFF;
  padding: 8mm 14mm;
}}
.modern-content {{
  flex: 1;
  padding: 12mm 14mm;
  display: flex; flex-direction: column; justify-content: space-between;
}}
.eco-frame {{
  border: {border_css};
  padding: 14mm 16mm;
  background: linear-gradient(180deg, #F8FAF8 0%, #FFFFFF 22%, #FFFFFF 82%, #F3F8F4 100%);
}}
.doc-num {{
  font-size: 9.5pt; opacity: 0.85; text-align: right; margin-bottom: 4mm;
}}
.doc-type {{
  font-size: 13pt; font-weight: 700; color: {accent}; letter-spacing: 0.14em;
}}
.doc-type.inverse {{ color: #FFFFFF; }}
.eco-pill {{
  display: inline-block;
  padding: 2.5mm 8mm;
  border-radius: 999px;
  background: {accent};
  color: #FFFFFF;
  font-size: 11.5pt; font-weight: 700; letter-spacing: 0.1em;
}}
.title-block {{ margin: auto 0; padding: 6mm 0; }}
.main-title {{
  font-size: {title_pt}pt;
  font-weight: 800;
  line-height: 1.32;
  margin: 0 0 6mm 0;
  word-break: keep-all;
}}
.sub-title {{
  font-size: 18pt;
  font-weight: 700;
  color: {accent};
  letter-spacing: 0.08em;
}}
.accent-rule {{
  width: 28mm; height: 1.5mm; background: {accent};
  margin: {"0 0 6mm 0" if align == "left" else "0 auto 6mm auto"};
}}
.eco-divider {{
  color: {accent}; font-size: 11pt; margin: 4mm 0 5mm 0; opacity: 0.85;
}}
.official-meta {{
  border-top: 1.5px solid {accent};
  background: #F8FAFC;
  padding: 6mm 8mm;
}}
.meta-date {{ font-size: 13pt; font-weight: 700; margin-bottom: 4mm; color: #1E293B; }}
.meta-row {{ font-size: 12pt; margin: 2mm 0; }}
.meta-label {{ font-weight: 700; color: #334155; margin-right: 4mm; }}
.meta-val {{ font-weight: 600; color: #0F172A; }}
</style>
</head>
<body>
  <div class="page-wrap">{inner_body}</div>
</body>
</html>"""


def _render_body_html(
    body_sections_html: list[str],
    font_family: str,
    orientation: str,
) -> str:
    font_stack = _font_css(font_family)
    joined = '\n<div class="page-break"></div>\n'.join(body_sections_html)
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8"/>
<style>
@page {{
  size: A4 {orientation};
  margin: 22mm 18mm 20mm 18mm;
}}
* {{ box-sizing: border-box; }}
body {{
  font-family: {font_stack};
  font-size: 10pt;
  line-height: 1.62;
  color: #1E293B;
  margin: 0;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}}
.page-break {{ page-break-before: always; break-before: page; }}
.spec-h1 {{
  font-size: 16pt; font-weight: 800; color: #0F172A;
  border-bottom: 2px solid #1E293B; padding-bottom: 3mm; margin: 0 0 6mm 0;
  page-break-after: avoid;
}}
.spec-h2 {{
  font-size: 13pt; font-weight: 700; color: #0F172A;
  margin: 6mm 0 3mm 0; page-break-after: avoid;
}}
.spec-h3 {{
  font-size: 11pt; font-weight: 700; color: #1E293B;
  margin: 4mm 0 2mm 0; page-break-after: avoid;
}}
.spec-p {{ margin: 0 0 2.5mm 0; text-align: justify; }}
.indent-l2 {{ margin: 0 0 2mm 0; padding-left: 6mm; text-indent: -4.5mm; text-align: justify; }}
.indent-l3 {{ margin: 0 0 1.8mm 0; padding-left: 11mm; text-indent: -4.5mm; text-align: justify; }}
.indent-l4 {{ margin: 0 0 1.6mm 0; padding-left: 16mm; text-indent: -4.5mm; text-align: justify; }}
.spec-note {{ font-size: 9pt; color: #475569; font-style: italic; }}
.spec-hr {{ border: none; border-top: 1px solid #CBD5E1; margin: 5mm 0; }}
.spec-table {{
  width: 100%; border-collapse: collapse; margin: 3.5mm 0 5mm 0;
  font-size: 9pt; page-break-inside: auto;
}}
.spec-table thead {{ display: table-header-group; }}
.spec-table tr {{ page-break-inside: avoid; }}
.spec-table th {{
  background: #E2E8F0; color: #0F172A; font-weight: 700;
  border: 1px solid #334155; padding: 2.2mm 2.5mm; text-align: center;
}}
.spec-table td {{
  border: 1px solid #64748B; padding: 2mm 2.5mm; vertical-align: middle;
}}
.toc-title {{
  font-size: 18pt; font-weight: 800; text-align: center; letter-spacing: 0.4em;
  margin: 4mm 0 10mm 0; color: #0F172A;
}}
.toc-ch {{
  font-size: 11.5pt; font-weight: 700; color: #0F172A;
  margin: 4mm 0 1.5mm 0; padding-bottom: 1mm; border-bottom: 1px dotted #CBD5E1;
  display: flex; justify-content: space-between;
}}
.toc-code {{ font-size: 9pt; font-weight: 500; color: #64748B; }}
.toc-sec {{
  font-size: 10pt; color: #334155; padding-left: 8mm; margin: 1mm 0;
}}
</style>
</head>
<body>
{joined}
</body>
</html>"""


def _render_toc_html(chapters: list[dict[str, Any]]) -> str:
    lines = ['<div class="toc-title">목 차</div>']
    for ch in chapters:
        codes = ", ".join(ch.get("mapped_codes") or [])
        code_span = f'<span class="toc-code">[{html.escape(codes)}]</span>' if codes else ""
        lines.append(
            f'<div class="toc-ch"><span>제{ch["chapter_no"]}장 {html.escape(ch["title"])}</span>{code_span}</div>'
        )
        for sec in ch.get("sections") or []:
            lines.append(
                f'<div class="toc-sec">{html.escape(sec["section_code"])} {html.escape(sec["title"])}</div>'
            )
    return "\n".join(lines)


def _launch_browser(p):
    """Launch headless Chromium using system Edge or Chrome first, falling back to Playwright chromium."""
    launch_args = ["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"]
    for channel in ("msedge", "chrome", None):
        try:
            if channel:
                return p.chromium.launch(channel=channel, headless=True, args=launch_args, timeout=15000)
            return p.chromium.launch(headless=True, args=launch_args, timeout=15000)
        except Exception:
            continue
    raise RuntimeError("PDF/PNG 생성을 위한 Chromium/Edge/Chrome 브라우저를 실행할 수 없습니다.")


def _html_to_pdf_bytes(
    html_str: str,
    orientation: str,
    show_header_footer: bool,
    header_text: str = "",
    font_family: str = "맑은 고딕",
) -> bytes:
    font_css = _font_css(font_family)
    with sync_playwright() as p:
        browser = _launch_browser(p)
        try:
            page = browser.new_page()
            page.set_content(html_str, wait_until="load")
            pdf_kwargs: dict[str, Any] = {
                "format": "A4",
                "landscape": orientation == "landscape",
                "print_background": True,
                "prefer_css_page_size": True,
            }
            if show_header_footer:
                pdf_kwargs["display_header_footer"] = True
                pdf_kwargs["margin"] = {
                    "top": "22mm",
                    "bottom": "20mm",
                    "left": "18mm",
                    "right": "18mm",
                }
                pdf_kwargs["header_template"] = (
                    f'<div style="width:100%;font-family:{font_css};font-size:8pt;color:#64748B;'
                    f'text-align:right;padding:0 18mm;">{html.escape(header_text)}</div>'
                )
                pdf_kwargs["footer_template"] = (
                    f'<div style="width:100%;font-family:{font_css};font-size:8.5pt;color:#475569;'
                    'text-align:center;">- <span class="pageNumber"></span> -</div>'
                )
            else:
                pdf_kwargs["display_header_footer"] = False
                pdf_kwargs["margin"] = {"top": "0", "bottom": "0", "left": "0", "right": "0"}
            return page.pdf(**pdf_kwargs)
        finally:
            browser.close()


def build_chapter_pdf(
    out_path: Path,
    chapter: dict[str, Any],
    project_name: str = "조경공사 시방서",
    font_family: str = "맑은 고딕",
    orientation: str = "portrait",
) -> Path:
    blocks = parse_markdown_blocks(chapter.get("content_md") or f"# 제{chapter['chapter_no']}장 {chapter['title']}")
    html_doc = _render_body_html([_blocks_to_html(blocks)], font_family, orientation)
    pdf_bytes = _html_to_pdf_bytes(
        html_doc,
        orientation=orientation,
        show_header_footer=True,
        header_text=f"{project_name} | 제{chapter['chapter_no']}장 {chapter['title']}",
        font_family=font_family,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(pdf_bytes)
    return out_path


def build_cover_pdf(out_path: Path, cover: dict[str, Any], orientation: str | None = None) -> Path:
    eff_orient = orientation or cover.get("page_orientation") or "portrait"
    html_doc = render_cover_html(cover, eff_orient)
    pdf_bytes = _html_to_pdf_bytes(html_doc, orientation=eff_orient, show_header_footer=False)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(pdf_bytes)
    return out_path


def build_cover_png(out_path: Path, cover: dict[str, Any], orientation: str | None = None) -> Path:
    eff_orient = orientation or cover.get("page_orientation") or "portrait"
    html_doc = render_cover_html(cover, eff_orient)
    # 96dpi A4 = 794 x 1123 px (portrait) or 1123 x 794 px (landscape) at device_scale_factor=2
    vp = {"width": 1123, "height": 794} if eff_orient == "landscape" else {"width": 794, "height": 1123}
    with sync_playwright() as p:
        browser = _launch_browser(p)
        try:
            page = browser.new_page(viewport=vp, device_scale_factor=2)
            page.set_content(html_doc, wait_until="load")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(out_path), full_page=False)
        finally:
            browser.close()
    return out_path


def build_merged_pdf(
    out_path: Path,
    chapters: list[dict[str, Any]],
    cover: dict[str, Any] | None = None,
    include_cover: bool = True,
    include_toc: bool = True,
    project_name: str = "조경공사 시방서",
    font_family: str = "맑은 고딕",
    orientation: str = "portrait",
) -> Path:
    """Build merged PDF: full-bleed cover (no page#) + continuous numbered TOC & chapters."""
    body_sections: list[str] = []
    if include_toc and chapters:
        body_sections.append(_render_toc_html(chapters))
    for ch in chapters:
        blocks = parse_markdown_blocks(ch.get("content_md") or f"# 제{ch['chapter_no']}장 {ch['title']}")
        body_sections.append(_blocks_to_html(blocks))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    merged_doc = pymupdf.open()

    if include_cover and cover:
        cover_bytes = _html_to_pdf_bytes(render_cover_html(cover, orientation), orientation=orientation, show_header_footer=False)
        with pymupdf.open(stream=cover_bytes, filetype="pdf") as cdoc:
            merged_doc.insert_pdf(cdoc)

    if body_sections:
        body_html = _render_body_html(body_sections, font_family, orientation)
        body_bytes = _html_to_pdf_bytes(
            body_html,
            orientation=orientation,
            show_header_footer=True,
            header_text=f"{project_name} | 조경공사 시방서",
            font_family=font_family,
        )
        with pymupdf.open(stream=body_bytes, filetype="pdf") as bdoc:
            merged_doc.insert_pdf(bdoc)

    merged_doc.save(str(out_path))
    merged_doc.close()
    return out_path
