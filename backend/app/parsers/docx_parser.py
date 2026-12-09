"""DOCX parser preserving exact paragraph & table order as Markdown."""
from __future__ import annotations

from pathlib import Path
from docx import Document
from docx.document import Document as _Doc
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.parsers.hwpx_parser import grid_to_markdown


def _iter_block_items(parent: _Doc):
    body = parent.element.body
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, parent)
        elif isinstance(child, CT_Tbl):
            yield Table(child, parent)


def parse_docx(path: str | Path) -> str:
    """Extract paragraphs (with heading levels) and tables in reading order."""
    doc = Document(str(path))
    blocks: list[str] = []
    for item in _iter_block_items(doc):
        if isinstance(item, Paragraph):
            txt = item.text.strip()
            if not txt:
                continue
            style_name = (item.style.name or "") if item.style else ""
            if style_name.startswith("Heading 1"):
                blocks.append(f"# {txt}")
            elif style_name.startswith("Heading 2"):
                blocks.append(f"## {txt}")
            elif style_name.startswith("Heading 3"):
                blocks.append(f"### {txt}")
            else:
                blocks.append(txt)
        elif isinstance(item, Table):
            grid: list[list[str]] = []
            for row in item.rows:
                grid.append([cell.text.replace("\n", "<br>").replace("|", "\\|").strip() for cell in row.cells])
            md_tbl = grid_to_markdown(grid)
            if md_tbl:
                blocks.append(md_tbl)
    return "\n\n".join(blocks).strip()
