"""Verification tests for DOCX and Playwright PDF/PNG builders (Portrait & Landscape)."""
from __future__ import annotations

import sys
from pathlib import Path
import pymupdf
from docx import Document
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.builders.docx_builder import build_chapter_docx, build_cover_docx, build_merged_docx
from app.builders.pdf_builder import build_chapter_pdf, build_cover_pdf, build_cover_png, build_merged_pdf
from tests.test_hwpx_builder import SAMPLE_CHAPTER_1, SAMPLE_CHAPTER_2


def test_docx_portrait_landscape_and_merge(tmp_path: Path) -> None:
    cover = {
        "template_id": "eco",
        "doc_type": "실시설계",
        "main_title": "한강생태공원 조경공사",
        "sub_title": "조경공사 시방서",
        "client_name": "서울특별시",
        "designer_name": "(주)한국조경",
        "date_text": "2026. 12.",
        "accent_color": "#166534",
        "border_style": "double",
        "font_family": "맑은 고딕",
        "title_font_size": 28,
        "text_align": "center",
        "page_orientation": "landscape",
    }
    ch_out = tmp_path / "ch1_land.docx"
    build_chapter_docx(ch_out, SAMPLE_CHAPTER_1, orientation="landscape")
    d1 = Document(str(ch_out))
    assert d1.sections[0].page_width > d1.sections[0].page_height

    cov_out = tmp_path / "cov_port.docx"
    build_cover_docx(cov_out, cover, orientation="portrait")
    d2 = Document(str(cov_out))
    assert d2.sections[0].page_height > d2.sections[0].page_width

    m_out = tmp_path / "merged_land.docx"
    build_merged_docx(
        m_out,
        [SAMPLE_CHAPTER_1, SAMPLE_CHAPTER_2],
        cover=cover,
        orientation="landscape",
        font_family="함초롬바탕",
    )
    dm = Document(str(m_out))
    assert dm.sections[0].page_width > dm.sections[0].page_height
    assert dm.sections[0].different_first_page_header_footer is True


def test_pdf_and_png_portrait_landscape_and_merge(tmp_path: Path) -> None:
    cover = {
        "template_id": "modern",
        "doc_type": "실시설계",
        "main_title": "한강생태공원 조경공사",
        "sub_title": "조경공사 시방서",
        "client_name": "서울특별시",
        "designer_name": "(주)한국조경",
        "date_text": "2026. 12.",
        "accent_color": "#1E3A5F",
        "border_style": "solid",
        "font_family": "맑은 고딕",
        "title_font_size": 28,
        "text_align": "left",
        "page_orientation": "portrait",
    }

    # Chapter PDF (Landscape)
    ch_pdf = tmp_path / "ch1_land.pdf"
    build_chapter_pdf(ch_pdf, SAMPLE_CHAPTER_1, orientation="landscape")
    with pymupdf.open(str(ch_pdf)) as doc:
        assert len(doc) >= 1
        rect = doc[0].rect
        assert rect.width > rect.height

    # Cover PNG (Portrait & Landscape)
    png_p = tmp_path / "cover_p.png"
    build_cover_png(png_p, cover, orientation="portrait")
    with Image.open(png_p) as im:
        assert im.height > im.width

    png_l = tmp_path / "cover_l.png"
    build_cover_png(png_l, cover, orientation="landscape")
    with Image.open(png_l) as im:
        assert im.width > im.height

    # Cover PDF + Merged PDF
    cov_pdf = tmp_path / "cover.pdf"
    build_cover_pdf(cov_pdf, cover, orientation="portrait")
    assert cov_pdf.stat().st_size > 1000

    merged_pdf = tmp_path / "merged.pdf"
    build_merged_pdf(
        merged_pdf,
        [SAMPLE_CHAPTER_1, SAMPLE_CHAPTER_2],
        cover=cover,
        include_cover=True,
        include_toc=True,
        orientation="portrait",
    )
    with pymupdf.open(str(merged_pdf)) as doc:
        # Cover + TOC + Ch1 + Ch2 -> at least 4 pages
        assert len(doc) >= 4
        assert doc[0].rect.height > doc[0].rect.width
