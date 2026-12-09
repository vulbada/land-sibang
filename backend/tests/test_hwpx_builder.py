"""Automated verification tests for OWPML HWPX Builder (ZIP, mimetype ZIP_STORED, XML, Logos, Orientation, Merge)."""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path
from lxml import etree
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.builders.base_template_gen import HWPX_MIMETYPE_BYTES
from app.builders.hwpx_builder import (
    build_chapter_hwpx,
    build_cover_hwpx,
    build_merged_hwpx,
)
from app.builders.hwpx_validator import NS, validate_hwpx
from app.parsers.hwpx_parser import parse_hwpx


SAMPLE_CHAPTER_1 = {
    "id": 1,
    "chapter_no": 1,
    "title": "총칙",
    "mapped_codes": ["KCS 34 10 10"],
    "sections": [{"section_code": "1.1", "title": "공사 일반사항", "mapped_codes": ["KCS 34 10 10"]}],
    "content_md": """# 제1장 총칙

## 1.1 공사 일반사항

### 1. 일반사항

1.1 적용범위
(1) 이 시방서는 **한강생태공원 조경공사**에 적용한다. [주석: KCS 34 10 10, 2022]
① 설계도면(LA-101)과 일치하도록 시공한다.
가. 현장안전 및 환경관리 기준을 준수한다.

### 2. 자재

| 구분 | 적용 규격 | 비고 |
| --- | --- | --- |
| 소나무 | H3.5×W2.5, R15 | 분뜨기 4배 이상 |
| 화강석 판석 | 600×600×50T | 버너구이 마감 |

### 3. 시공

(1) 모든 공정은 감독자 검측 후 진행한다.
""",
}

SAMPLE_CHAPTER_2 = {
    "id": 2,
    "chapter_no": 2,
    "title": "조경식재공사",
    "mapped_codes": ["KCS 34 40 05"],
    "sections": [{"section_code": "2.1", "title": "교목 및 관목 식재", "mapped_codes": ["KCS 34 40 05"]}],
    "content_md": """# 제2장 조경식재공사

## 2.1 교목 및 관목 식재

### 1. 일반사항
(1) KCS 34 40 05 기준에 따른다.

### 2. 자재
(1) 이팝나무 B10 및 영산홍 H0.4×W0.4를 반입한다.

### 3. 시공
(1) 지주목 설치 및 물집을 조성한다.
""",
}


def _make_dummy_logo(path: Path, color: tuple[int, int, int]) -> Path:
    img = Image.new("RGBA", (240, 100), (*color, 255))
    img.save(path, format="PNG")
    return path


def test_chapter_hwpx_portrait_and_landscape_and_roundtrip(tmp_path: Path) -> None:
    for orient, expected_attr in (("portrait", "WIDELY"), ("landscape", "NARROWLY")):
        out = tmp_path / f"ch1_{orient}.hwpx"
        build_chapter_hwpx(
            out,
            SAMPLE_CHAPTER_1,
            project_name="한강생태공원 조경공사",
            font_family="함초롬바탕" if orient == "landscape" else "맑은 고딕",
            orientation=orient,
        )
        res = validate_hwpx(out)
        assert res.valid, f"HWPX validation failed ({orient}): {res.errors}"
        assert res.stats["landscape"] == expected_attr
        assert res.stats["tables"] == 1

        # Explicit ZIP mimetype check
        with zipfile.ZipFile(out, "r") as zf:
            first = zf.infolist()[0]
            assert first.filename == "mimetype"
            assert first.compress_type == zipfile.ZIP_STORED
            assert zf.read("mimetype") == HWPX_MIMETYPE_BYTES

        # Round-trip read with HWPX parser
        parsed = parse_hwpx(out)
        assert any("제1장 총칙" in p for p in parsed.paragraphs)
        assert len(parsed.tables) == 1
        assert parsed.tables[0][1][0] == "소나무"


def test_cover_hwpx_with_bindata_logos_and_templates(tmp_path: Path) -> None:
    c_logo = _make_dummy_logo(tmp_path / "client.png", (30, 58, 95))
    d_logo = _make_dummy_logo(tmp_path / "designer.png", (22, 101, 52))

    for tmpl, orient in (("official", "portrait"), ("modern", "landscape"), ("eco", "portrait")):
        cover_cfg = {
            "template_id": tmpl,
            "doc_type": "실시설계",
            "main_title": "한강생태공원 조성사업",
            "sub_title": "조경공사 시방서",
            "client_name": "서울특별시",
            "designer_name": "(주)한국조경엔지니어링",
            "date_text": "2026. 12.",
            "doc_number": "LA-SPEC-2026-01",
            "accent_color": "#166534" if tmpl == "eco" else "#1E3A5F",
            "border_style": "double",
            "font_family": "맑은 고딕",
            "title_font_size": 30,
            "text_align": "left" if tmpl == "modern" else "center",
            "page_orientation": orient,
            "client_logo_path": str(c_logo),
            "client_logo_pos": "bottom-center",
            "client_logo_width_mm": 45,
            "designer_logo_path": str(d_logo),
            "designer_logo_pos": "top-right",
            "designer_logo_width_mm": 35,
        }
        out = tmp_path / f"cover_{tmpl}_{orient}.hwpx"
        build_cover_hwpx(out, cover_cfg, orientation=orient)
        res = validate_hwpx(out)
        assert res.valid, f"Cover HWPX invalid ({tmpl}): {res.errors}"
        assert res.stats["images"] == 2
        with zipfile.ZipFile(out, "r") as zf:
            names = zf.namelist()
            assert "BinData/logo_client.png" in names
            assert "BinData/logo_designer.png" in names
            hpf = zf.read("Contents/content.hpf").decode("utf-8")
            assert 'id="logo_client"' in hpf
            assert 'isEmbeded="1"' in hpf


def test_merged_hwpx_cover_toc_chapters_and_page_breaks(tmp_path: Path) -> None:
    c_logo = _make_dummy_logo(tmp_path / "client2.png", (15, 23, 42))
    cover_cfg = {
        "template_id": "official",
        "doc_type": "실시설계",
        "main_title": "한강생태공원 조경공사",
        "sub_title": "조경공사 시방서",
        "client_name": "서울특별시",
        "designer_name": "(주)한국조경엔지니어링",
        "date_text": "2026. 12.",
        "accent_color": "#1E3A5F",
        "border_style": "double",
        "font_family": "함초롬바탕",
        "title_font_size": 28,
        "text_align": "center",
        "page_orientation": "portrait",
        "client_logo_path": str(c_logo),
        "client_logo_pos": "bottom-center",
        "client_logo_width_mm": 40,
    }
    out = tmp_path / "merged_spec.hwpx"
    build_merged_hwpx(
        out,
        chapters=[SAMPLE_CHAPTER_1, SAMPLE_CHAPTER_2],
        cover=cover_cfg,
        include_cover=True,
        include_toc=True,
        project_name="한강생태공원 조경공사",
        font_family="함초롬바탕",
        orientation="portrait",
    )
    res = validate_hwpx(out)
    assert res.valid, f"Merged HWPX invalid: {res.errors}"
    assert res.stats["images"] == 1
    assert res.stats["tables"] >= 2  # Cover table + Chapter 1 spec table

    with zipfile.ZipFile(out, "r") as zf:
        sec0 = etree.fromstring(zf.read("Contents/section0.xml"))
        vis = sec0.find(".//hp:visibility", NS)
        assert vis is not None
        assert vis.get("hideFirstPageNum") == "1"
        assert vis.get("hideFirstHeader") == "1"
        assert vis.get("hideFirstFooter") == "1"

        pb_paras = [p for p in sec0.findall(".//hp:p", NS) if p.get("pageBreak") == "1"]
        # At least 3 page breaks: TOC + Chapter 1 + Chapter 2
        assert len(pb_paras) >= 3


def test_hwpx_strips_garbled_hwp_artifacts_while_preserving_engineering_symbols(tmp_path: Path) -> None:
    dirty_ch = {
        "id": 99,
        "chapter_no": 1,
        "title": "총칙",
        "content_md": (
            "# 제1장 총칙\n\n"
            "(1) http://www.kcsc.re.kr  \u0fa0 \u0100  조경공사기준 체계\x01\uf0b7항목\n"
            "① 규격: H3.5×W2.5, Ø150㎜, 320㎡, ±5%, 25℃, α=0.5, 화강석·판석\n"
        ),
    }
    out = tmp_path / "sanitized.hwpx"
    build_chapter_hwpx(out, dirty_ch, orientation="portrait")
    res = validate_hwpx(out)
    assert res.valid, f"Sanitized HWPX invalid: {res.errors}"
    parsed = parse_hwpx(out)
    joined = "\n".join(parsed.paragraphs)
    assert "\u0fa0" not in joined
    assert "\u0100" not in joined
    assert "\x01" not in joined
    assert "\uf0b7" not in joined
    for sym in ("조경공사기준 체계", "①", "×", "Ø150㎜", "320㎡", "±5%", "25℃", "α=0.5", "화강석·판석"):
        assert sym in joined, f"Missing preserved symbol: {sym}"
