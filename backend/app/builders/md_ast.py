"""Markdown-to-AST parser tailored for Korean Landscape Construction Specifications."""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class InlineSpan:
    text: str
    bold: bool = False
    annotation: bool = False


@dataclass
class DocBlock:
    kind: str  # 'h1' | 'h2' | 'h3' | 'para' | 'indent_l2' | 'indent_l3' | 'indent_l4' | 'table' | 'hr'
    text: str = ""
    spans: list[InlineSpan] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)


INLINE_TOKEN_RE = re.compile(r"(\*\*[^*]+\*\*|\[주석:\s*[^\]]+\])")
L2_RE = re.compile(r"^\(\d+\)\s*")
L3_RE = re.compile(r"^[①-⑳]\s*")
L4_RE = re.compile(r"^(?:[가-하]\.|[a-z]\)|-\s+|•\s+)\s*")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")


def parse_inline_spans(text: str) -> list[InlineSpan]:
    spans: list[InlineSpan] = []
    pos = 0
    for m in INLINE_TOKEN_RE.finditer(text):
        if m.start() > pos:
            spans.append(InlineSpan(text=text[pos : m.start()]))
        tok = m.group(0)
        if tok.startswith("**") and tok.endswith("**"):
            spans.append(InlineSpan(text=tok[2:-2], bold=True))
        elif tok.startswith("[주석:"):
            spans.append(InlineSpan(text=tok, annotation=True))
        pos = m.end()
    if pos < len(text):
        spans.append(InlineSpan(text=text[pos:]))
    return spans or [InlineSpan(text=text)]


def _split_table_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [cell.replace("\\|", "|").replace("<br>", "\n").strip() for cell in s.split("|")]


def parse_markdown_blocks(md_text: str) -> list[DocBlock]:
    """Parse landscape specification Markdown into structured blocks."""
    lines = md_text.replace("\r\n", "\n").splitlines()
    blocks: list[DocBlock] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i].rstrip()
        stripped = line.strip()
        if not stripped:
            i += 1
            continue

        # Horizontal rule
        if stripped in ("---", "***", "___"):
            blocks.append(DocBlock(kind="hr"))
            i += 1
            continue

        # Headings
        if stripped.startswith("# "):
            txt = stripped[2:].strip()
            blocks.append(DocBlock(kind="h1", text=txt, spans=parse_inline_spans(txt)))
            i += 1
            continue
        if stripped.startswith("## "):
            txt = stripped[3:].strip()
            blocks.append(DocBlock(kind="h2", text=txt, spans=parse_inline_spans(txt)))
            i += 1
            continue
        if stripped.startswith("### ") or stripped.startswith("#### "):
            txt = re.sub(r"^#{3,4}\s+", "", stripped)
            blocks.append(DocBlock(kind="h3", text=txt, spans=parse_inline_spans(txt)))
            i += 1
            continue

        # Markdown Table
        if "|" in stripped and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1].strip()):
            rows = [_split_table_row(stripped)]
            i += 2
            while i < n:
                row_s = lines[i].strip()
                if not row_s or "|" not in row_s:
                    break
                rows.append(_split_table_row(row_s))
                i += 1
            col_cnt = max(len(r) for r in rows)
            norm_rows = [r + [""] * (col_cnt - len(r)) for r in rows]
            blocks.append(DocBlock(kind="table", rows=norm_rows))
            continue

        # Standard Korean spec indentation hierarchy
        if L2_RE.match(stripped):
            blocks.append(DocBlock(kind="indent_l2", text=stripped, spans=parse_inline_spans(stripped)))
        elif L3_RE.match(stripped):
            blocks.append(DocBlock(kind="indent_l3", text=stripped, spans=parse_inline_spans(stripped)))
        elif L4_RE.match(stripped):
            clean = re.sub(r"^-\s+", "• ", stripped)
            blocks.append(DocBlock(kind="indent_l4", text=clean, spans=parse_inline_spans(clean)))
        else:
            blocks.append(DocBlock(kind="para", text=stripped, spans=parse_inline_spans(stripped)))
        i += 1

    return blocks
