"""Generator for standard base templates: templates/base_spec.hwpx and templates/base_spec.docx.

Produces a KS X 6101 (OWPML) compliant HWPX package with pre-defined fonts,
borderFills, charProperties, paraProperties, A4 page settings, and valid
manifest/mimetype structure (mimetype stored uncompressed as entry #0).
"""
from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Iterable

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from app.config import BASE_DOCX_TEMPLATE, BASE_HWPX_TEMPLATE, ensure_directories
from app.utils.text_clean import sanitize_spec_text

# ---------------------------------------------------------------------------
# OWPML (KS X 6101) Constants & Coordinate Units
# 1 pt = 100 HWPUNIT, 1 mm = 283.464567 HWPUNIT
# ---------------------------------------------------------------------------
MM_TO_HWP = 283.464567
A4_WIDTH_HWP = 59528      # 210 mm
A4_HEIGHT_HWP = 84188     # 297 mm
MARGIN_LEFT_HWP = 5669    # 20 mm
MARGIN_RIGHT_HWP = 5669   # 20 mm
MARGIN_TOP_HWP = 5669     # 20 mm
MARGIN_BOTTOM_HWP = 4252  # 15 mm
MARGIN_HEADER_HWP = 4252  # 15 mm
MARGIN_FOOTER_HWP = 4252  # 15 mm

BODY_WIDTH_PORTRAIT_HWP = A4_WIDTH_HWP - MARGIN_LEFT_HWP - MARGIN_RIGHT_HWP    # 48190 (~170 mm)
BODY_WIDTH_LANDSCAPE_HWP = A4_HEIGHT_HWP - MARGIN_LEFT_HWP - MARGIN_RIGHT_HWP  # 72850 (~257 mm)
BODY_HEIGHT_PORTRAIT_HWP = (
    A4_HEIGHT_HWP - MARGIN_TOP_HWP - MARGIN_BOTTOM_HWP - MARGIN_HEADER_HWP - MARGIN_FOOTER_HWP
)  # 65763 (~232 mm)
BODY_HEIGHT_LANDSCAPE_HWP = (
    A4_WIDTH_HWP - MARGIN_TOP_HWP - MARGIN_BOTTOM_HWP - MARGIN_HEADER_HWP - MARGIN_FOOTER_HWP
)  # 41103 (~145 mm)

HWPX_MIMETYPE_BYTES = b"application/hwp+zip"

OWPML_NS_DECL = (
    'xmlns:ha="http://www.hancom.co.kr/hwpml/2011/app" '
    'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" '
    'xmlns:hp10="http://www.hancom.co.kr/hwpml/2016/paragraph" '
    'xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
    'xmlns:hc="http://www.hancom.co.kr/hwpml/2011/core" '
    'xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head" '
    'xmlns:hhs="http://www.hancom.co.kr/hwpml/2011/history" '
    'xmlns:hm="http://www.hancom.co.kr/hwpml/2011/master-page" '
    'xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/" '
    'xmlns:opf="http://www.idpf.org/2007/opf/" '
    'xmlns:ooxmlchart="http://www.hancom.co.kr/hwpml/2016/ooxmlchart" '
    'xmlns:hwpunitchar="http://www.hancom.co.kr/hwpml/2016/HwpUnitChar" '
    'xmlns:epub="http://www.idpf.org/2007/ops" '
    'xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0"'
)

# Pre-defined Style ID Registry (shared with hwpx_builder.py)
FONT_ID_MALGUN = 0
FONT_ID_BATANG = 1

BORDER_NONE = 1
BORDER_DEFAULT = 2
BORDER_TABLE_CELL = 3
BORDER_TABLE_HEADER = 4
BORDER_CALLOUT = 5
BORDER_COVER_FRAME = 6
BORDER_COVER_BAND = 7
BORDER_COVER_META = 8
BORDER_COVER_CLEAN = 9
BORDER_COVER_LEFT_BAR = 10

CHAR_BODY = 0
CHAR_BODY_BOLD = 1
CHAR_H1 = 2
CHAR_H2 = 3
CHAR_H3 = 4
CHAR_TBL_HEADER = 5
CHAR_TBL_CELL = 6
CHAR_HEADER_FOOTER = 7
CHAR_ANNOTATION = 8
CHAR_TOC_TITLE = 9
CHAR_TOC_CHAPTER = 10
CHAR_TOC_SECTION = 11
CHAR_COVER_DOCTYPE = 12
CHAR_COVER_TITLE = 13
CHAR_COVER_SUBTITLE = 14
CHAR_COVER_META = 15
CHAR_COVER_INVERSE = 16
CHAR_COVER_META_LABEL = 17

PARA_BODY = 0
PARA_H1 = 1
PARA_H2 = 2
PARA_H3 = 3
PARA_INDENT_L2 = 4
PARA_INDENT_L3 = 5
PARA_INDENT_L4 = 6
PARA_TBL_HEADER = 7
PARA_TBL_LEFT = 8
PARA_TBL_CENTER = 9
PARA_CENTER = 10
PARA_RIGHT = 11
PARA_LEFT = 12
PARA_TOC_CH = 13
PARA_TOC_SEC = 14

FONT_LANGS = ("HANGUL", "LATIN", "HANJA", "JAPANESE", "OTHER", "SYMBOL", "USER")


def _xml_escape(text: str) -> str:
    clean = sanitize_spec_text(text)
    return (
        clean.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def build_version_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>\n'
        '<hv:HCFVersion xmlns:hv="http://www.hancom.co.kr/hwpml/2011/version" '
        'tagetApplication="WORDPROCESSOR" major="5" minor="1" micro="1" '
        'buildNumber="0" os="1" xmlVersion="1.4" '
        'application="Hancom Office Hangul" '
        'appVersion="12, 0, 0, 1000 WIN32LEWindows_10"/>\n'
    )


def build_settings_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>\n'
        '<ha:HWPApplicationSetting xmlns:ha="http://www.hancom.co.kr/hwpml/2011/app" '
        'xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0">\n'
        '  <ha:CaretPosition listIDRef="0" paraIDRef="0" pos="0"/>\n'
        '</ha:HWPApplicationSetting>\n'
    )


def build_container_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>\n'
        '<ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container" '
        'xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf">\n'
        '  <ocf:rootfiles>\n'
        '    <ocf:rootfile full-path="Contents/content.hpf" '
        'media-type="application/hwpml-package+xml"/>\n'
        '    <ocf:rootfile full-path="Preview/PrvText.txt" '
        'media-type="text/plain"/>\n'
        '  </ocf:rootfiles>\n'
        '</ocf:container>\n'
    )


def build_manifest_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>\n'
        '<odf:manifest xmlns:odf="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>\n'
    )


def build_content_hpf(
    title: str = "조경공사 시방서",
    creator: str = "Landscape Spec Auto-Generator",
    binary_items: Iterable[tuple[str, str, str]] = (),
) -> str:
    """Build Contents/content.hpf manifest.

    binary_items: iterable of (item_id, href_relative_e_g_BinData_logo_png, media_type)
    """
    bin_lines = []
    for item_id, href, media_type in binary_items:
        bin_lines.append(
            f'    <opf:item id="{_xml_escape(item_id)}" href="{_xml_escape(href)}" '
            f'media-type="{_xml_escape(media_type)}" isEmbeded="1"/>'
        )
    bin_block = ("\n" + "\n".join(bin_lines)) if bin_lines else ""
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>\n'
        f'<opf:package {OWPML_NS_DECL} version="" unique-identifier="" id="">\n'
        '  <opf:metadata>\n'
        f'    <opf:title>{_xml_escape(title)}</opf:title>\n'
        '    <opf:language>ko</opf:language>\n'
        f'    <opf:meta name="creator" content="text">{_xml_escape(creator)}</opf:meta>\n'
        '  </opf:metadata>\n'
        '  <opf:manifest>\n'
        '    <opf:item id="header" href="Contents/header.xml" media-type="application/xml"/>\n'
        '    <opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>\n'
        '    <opf:item id="settings" href="settings.xml" media-type="application/xml"/>'
        f'{bin_block}\n'
        '  </opf:manifest>\n'
        '  <opf:spine>\n'
        '    <opf:itemref idref="header" linear="yes"/>\n'
        '    <opf:itemref idref="section0" linear="yes"/>\n'
        '  </opf:spine>\n'
        '</opf:package>\n'
    )


def _border_fill_xml(
    bf_id: int,
    left: tuple[str, str, str] = ("NONE", "0.1 mm", "#000000"),
    right: tuple[str, str, str] = ("NONE", "0.1 mm", "#000000"),
    top: tuple[str, str, str] = ("NONE", "0.1 mm", "#000000"),
    bottom: tuple[str, str, str] = ("NONE", "0.1 mm", "#000000"),
    fill_color: str | None = None,
) -> str:
    fill_tag = ""
    if fill_color:
        fill_tag = (
            '\n        <hc:fillBrush>'
            f'<hc:winBrush faceColor="{fill_color}" hatchColor="#999999" alpha="0"/>'
            '</hc:fillBrush>'
        )
    return (
        f'      <hh:borderFill id="{bf_id}" threeD="0" shadow="0" centerLine="NONE" breakCellSeparateLine="0">\n'
        '        <hh:slash type="NONE" Crooked="0" isCounter="0"/>\n'
        '        <hh:backSlash type="NONE" Crooked="0" isCounter="0"/>\n'
        f'        <hh:leftBorder type="{left[0]}" width="{left[1]}" color="{left[2]}"/>\n'
        f'        <hh:rightBorder type="{right[0]}" width="{right[1]}" color="{right[2]}"/>\n'
        f'        <hh:topBorder type="{top[0]}" width="{top[1]}" color="{top[2]}"/>\n'
        f'        <hh:bottomBorder type="{bottom[0]}" width="{bottom[1]}" color="{bottom[2]}"/>\n'
        '        <hh:diagonal type="SOLID" width="0.1 mm" color="#000000"/>'
        f'{fill_tag}\n'
        '      </hh:borderFill>'
    )


def _char_pr_xml(
    cp_id: int,
    height_hwp: int,
    font_id: int,
    color: str = "#1E293B",
    bold: bool = False,
    italic: bool = False,
) -> str:
    bold_tag = "\n        <hh:bold/>" if bold else ""
    italic_tag = "\n        <hh:italic/>" if italic else ""
    return (
        f'      <hh:charPr id="{cp_id}" height="{height_hwp}" textColor="{color}" '
        'shadeColor="none" useFontSpace="0" useKerning="0" symMark="NONE" borderFillIDRef="2">\n'
        f'        <hh:fontRef hangul="{font_id}" latin="{font_id}" hanja="{font_id}" '
        f'japanese="{font_id}" other="{font_id}" symbol="{font_id}" user="{font_id}"/>\n'
        '        <hh:ratio hangul="100" latin="100" hanja="100" japanese="100" other="100" symbol="100" user="100"/>\n'
        '        <hh:spacing hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>\n'
        '        <hh:relSz hangul="100" latin="100" hanja="100" japanese="100" other="100" symbol="100" user="100"/>\n'
        '        <hh:offset hangul="0" latin="0" hanja="0" japanese="0" other="0" symbol="0" user="0"/>'
        f'{bold_tag}{italic_tag}\n'
        '        <hh:underline type="NONE" shape="SOLID" color="#000000"/>\n'
        '        <hh:strikeout shape="NONE" color="#000000"/>\n'
        '        <hh:outline type="NONE"/>\n'
        '        <hh:shadow type="NONE" color="#C0C0C0" offsetX="10" offsetY="10"/>\n'
        '      </hh:charPr>'
    )


def _para_pr_xml(
    pp_id: int,
    align: str = "JUSTIFY",
    left_hwp: int = 0,
    intent_hwp: int = 0,
    prev_hwp: int = 0,
    next_hwp: int = 300,
    line_spacing_pct: int = 160,
    keep_next: bool = False,
) -> str:
    kn = "1" if keep_next else "0"
    return (
        f'      <hh:paraPr id="{pp_id}" tabPrIDRef="0" condense="0" fontLineHeight="0" '
        'snapToGrid="1" suppressLineNumbers="0" checked="0">\n'
        f'        <hh:align horizontal="{align}" vertical="BASELINE"/>\n'
        '        <hh:heading type="NONE" idRef="0" level="0"/>\n'
        f'        <hh:breakSetting breakLatinWord="KEEP_WORD" breakNonLatinWord="KEEP_WORD" '
        f'widowOrphan="0" keepWithNext="{kn}" keepLines="0" pageBreakBefore="0" lineWrap="BREAK"/>\n'
        '        <hh:autoSpacing eAsianEng="0" eAsianNum="0"/>\n'
        '        <hh:margin>\n'
        f'          <hc:intent value="{intent_hwp}" unit="HWPUNIT"/>\n'
        f'          <hc:left value="{left_hwp}" unit="HWPUNIT"/>\n'
        '          <hc:right value="0" unit="HWPUNIT"/>\n'
        f'          <hc:prev value="{prev_hwp}" unit="HWPUNIT"/>\n'
        f'          <hc:next value="{next_hwp}" unit="HWPUNIT"/>\n'
        '        </hh:margin>\n'
        f'        <hh:lineSpacing type="PERCENT" value="{line_spacing_pct}" unit="HWPUNIT"/>\n'
        '        <hh:border borderFillIDRef="2" offsetLeft="0" offsetRight="0" '
        'offsetTop="0" offsetBottom="0" connect="0" ignoreMargin="0"/>\n'
        '      </hh:paraPr>'
    )


def build_header_xml(
    font_family: str = "맑은 고딕",
    accent_color: str = "#1E3A5F",
    cover_border_style: str = "double",
    cover_title_pt: int = 28,
) -> str:
    """Build Contents/header.xml with full style registry."""
    active_font_id = FONT_ID_BATANG if font_family == "함초롬바탕" else FONT_ID_MALGUN
    accent = accent_color if accent_color.startswith("#") and len(accent_color) == 7 else "#1E3A5F"

    # Fontfaces (7 language slots, 2 standard fonts each)
    fontface_blocks = []
    for lang in FONT_LANGS:
        fontface_blocks.append(
            f'      <hh:fontface lang="{lang}" fontCnt="2">\n'
            '        <hh:font id="0" face="맑은 고딕" type="TTF" isEmbedded="0">\n'
            '          <hh:typeInfo familyType="FCAT_GOTHIC" weight="6" proportion="4" contrast="0" '
            'strokeVariation="1" armStyle="1" letterform="1" midline="1" xHeight="1"/>\n'
            '        </hh:font>\n'
            '        <hh:font id="1" face="함초롬바탕" type="TTF" isEmbedded="0">\n'
            '          <hh:typeInfo familyType="FCAT_MYUNGJO" weight="6" proportion="4" contrast="0" '
            'strokeVariation="1" armStyle="1" letterform="1" midline="1" xHeight="1"/>\n'
            '        </hh:font>\n'
            '      </hh:fontface>'
        )

    # Border style mapping for cover frame
    if cover_border_style == "none":
        cb_edge = ("NONE", "0.1 mm", accent)
    elif cover_border_style == "thin":
        cb_edge = ("SOLID", "0.25 mm", accent)
    elif cover_border_style == "solid":
        cb_edge = ("SOLID", "0.7 mm", accent)
    else:
        cb_edge = ("DOUBLE_SLIM", "0.7 mm", accent)

    border_fills = [
        _border_fill_xml(BORDER_NONE),
        _border_fill_xml(BORDER_DEFAULT),
        _border_fill_xml(
            BORDER_TABLE_CELL,
            left=("SOLID", "0.12 mm", "#475569"),
            right=("SOLID", "0.12 mm", "#475569"),
            top=("SOLID", "0.12 mm", "#475569"),
            bottom=("SOLID", "0.12 mm", "#475569"),
            fill_color="#FFFFFF",
        ),
        _border_fill_xml(
            BORDER_TABLE_HEADER,
            left=("SOLID", "0.12 mm", "#334155"),
            right=("SOLID", "0.12 mm", "#334155"),
            top=("SOLID", "0.25 mm", "#1E293B"),
            bottom=("SOLID", "0.25 mm", "#1E293B"),
            fill_color="#E2E8F0",
        ),
        _border_fill_xml(
            BORDER_CALLOUT,
            left=("SOLID", "0.4 mm", accent),
            right=("SOLID", "0.12 mm", "#CBD5E1"),
            top=("SOLID", "0.12 mm", "#CBD5E1"),
            bottom=("SOLID", "0.12 mm", "#CBD5E1"),
            fill_color="#F8FAFC",
        ),
        _border_fill_xml(
            BORDER_COVER_FRAME,
            left=cb_edge,
            right=cb_edge,
            top=cb_edge,
            bottom=cb_edge,
            fill_color="#FFFFFF",
        ),
        _border_fill_xml(
            BORDER_COVER_BAND,
            left=("NONE", "0.1 mm", accent),
            right=("NONE", "0.1 mm", accent),
            top=("NONE", "0.1 mm", accent),
            bottom=("NONE", "0.1 mm", accent),
            fill_color=accent,
        ),
        _border_fill_xml(
            BORDER_COVER_META,
            left=("SOLID", "0.12 mm", "#CBD5E1"),
            right=("SOLID", "0.12 mm", "#CBD5E1"),
            top=("SOLID", "0.12 mm", "#CBD5E1"),
            bottom=("SOLID", "0.12 mm", "#CBD5E1"),
            fill_color="#F8FAFC",
        ),
        _border_fill_xml(
            BORDER_COVER_CLEAN,
            fill_color="#FFFFFF",
        ),
        _border_fill_xml(
            BORDER_COVER_LEFT_BAR,
            left=("SOLID", "2.0 mm", accent),
            right=("SOLID", "0.12 mm", "#E2E8F0"),
            top=("SOLID", "0.12 mm", "#E2E8F0"),
            bottom=("SOLID", "0.12 mm", "#E2E8F0"),
            fill_color="#FFFFFF",
        ),
    ]

    cover_title_hwp = max(1600, min(4800, int(cover_title_pt) * 100))
    char_prs = [
        _char_pr_xml(CHAR_BODY, 1000, active_font_id, "#1E293B"),
        _char_pr_xml(CHAR_BODY_BOLD, 1000, active_font_id, "#0F172A", bold=True),
        _char_pr_xml(CHAR_H1, 1600, active_font_id, "#0F172A", bold=True),
        _char_pr_xml(CHAR_H2, 1300, active_font_id, "#1E293B", bold=True),
        _char_pr_xml(CHAR_H3, 1100, active_font_id, "#1E293B", bold=True),
        _char_pr_xml(CHAR_TBL_HEADER, 950, active_font_id, "#0F172A", bold=True),
        _char_pr_xml(CHAR_TBL_CELL, 900, active_font_id, "#1E293B"),
        _char_pr_xml(CHAR_HEADER_FOOTER, 850, active_font_id, "#64748B"),
        _char_pr_xml(CHAR_ANNOTATION, 900, active_font_id, "#475569", italic=True),
        _char_pr_xml(CHAR_TOC_TITLE, 1800, active_font_id, "#0F172A", bold=True),
        _char_pr_xml(CHAR_TOC_CHAPTER, 1100, active_font_id, "#0F172A", bold=True),
        _char_pr_xml(CHAR_TOC_SECTION, 1000, active_font_id, "#334155"),
        _char_pr_xml(CHAR_COVER_DOCTYPE, 1300, active_font_id, accent, bold=True),
        _char_pr_xml(CHAR_COVER_TITLE, cover_title_hwp, active_font_id, "#0F172A", bold=True),
        _char_pr_xml(CHAR_COVER_SUBTITLE, 1800, active_font_id, accent, bold=True),
        _char_pr_xml(CHAR_COVER_META, 1200, active_font_id, "#1E293B"),
        _char_pr_xml(CHAR_COVER_INVERSE, 1300, active_font_id, "#FFFFFF", bold=True),
        _char_pr_xml(CHAR_COVER_META_LABEL, 1200, active_font_id, "#334155", bold=True),
    ]

    para_prs = [
        _para_pr_xml(PARA_BODY, "JUSTIFY", left_hwp=0, intent_hwp=0, prev_hwp=0, next_hwp=280, line_spacing_pct=160),
        _para_pr_xml(PARA_H1, "LEFT", prev_hwp=200, next_hwp=700, line_spacing_pct=145, keep_next=True),
        _para_pr_xml(PARA_H2, "LEFT", prev_hwp=600, next_hwp=350, line_spacing_pct=150, keep_next=True),
        _para_pr_xml(PARA_H3, "LEFT", prev_hwp=380, next_hwp=220, line_spacing_pct=150, keep_next=True),
        _para_pr_xml(PARA_INDENT_L2, "JUSTIFY", left_hwp=1000, intent_hwp=-600, prev_hwp=80, next_hwp=200, line_spacing_pct=155),
        _para_pr_xml(PARA_INDENT_L3, "JUSTIFY", left_hwp=1800, intent_hwp=-600, prev_hwp=60, next_hwp=180, line_spacing_pct=155),
        _para_pr_xml(PARA_INDENT_L4, "JUSTIFY", left_hwp=2600, intent_hwp=-600, prev_hwp=40, next_hwp=160, line_spacing_pct=155),
        _para_pr_xml(PARA_TBL_HEADER, "CENTER", prev_hwp=0, next_hwp=0, line_spacing_pct=130),
        _para_pr_xml(PARA_TBL_LEFT, "LEFT", prev_hwp=0, next_hwp=0, line_spacing_pct=135),
        _para_pr_xml(PARA_TBL_CENTER, "CENTER", prev_hwp=0, next_hwp=0, line_spacing_pct=135),
        _para_pr_xml(PARA_CENTER, "CENTER", prev_hwp=120, next_hwp=120, line_spacing_pct=150),
        _para_pr_xml(PARA_RIGHT, "RIGHT", prev_hwp=60, next_hwp=60, line_spacing_pct=140),
        _para_pr_xml(PARA_LEFT, "LEFT", prev_hwp=120, next_hwp=120, line_spacing_pct=150),
        _para_pr_xml(PARA_TOC_CH, "LEFT", left_hwp=0, prev_hwp=300, next_hwp=140, line_spacing_pct=145),
        _para_pr_xml(PARA_TOC_SEC, "LEFT", left_hwp=1400, prev_hwp=40, next_hwp=100, line_spacing_pct=145),
    ]

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>\n'
        f'<hh:head {OWPML_NS_DECL} version="1.4" secCnt="1">\n'
        '  <hh:beginNum page="1" footnote="1" endnote="1" pic="1" tbl="1" equation="1"/>\n'
        '  <hh:refList>\n'
        f'    <hh:fontfaces itemCnt="{len(FONT_LANGS)}">\n'
        + "\n".join(fontface_blocks)
        + '\n    </hh:fontfaces>\n'
        f'    <hh:borderFills itemCnt="{len(border_fills)}">\n'
        + "\n".join(border_fills)
        + '\n    </hh:borderFills>\n'
        f'    <hh:charProperties itemCnt="{len(char_prs)}">\n'
        + "\n".join(char_prs)
        + '\n    </hh:charProperties>\n'
        '    <hh:tabProperties itemCnt="2">\n'
        '      <hh:tabPr id="0" autoTabLeft="0" autoTabRight="0"/>\n'
        '      <hh:tabPr id="1" autoTabLeft="1" autoTabRight="0"/>\n'
        '    </hh:tabProperties>\n'
        '    <hh:numberings itemCnt="1">\n'
        '      <hh:numbering id="1" start="0">\n'
        '        <hh:paraHead start="1" level="1" align="LEFT" useInstWidth="1" autoIndent="1" widthAdjust="0" textOffsetType="PERCENT" textOffset="50" numFormat="DIGIT" charPrIDRef="4294967295" checkable="0">^1.</hh:paraHead>\n'
        '      </hh:numbering>\n'
        '    </hh:numberings>\n'
        f'    <hh:paraProperties itemCnt="{len(para_prs)}">\n'
        + "\n".join(para_prs)
        + '\n    </hh:paraProperties>\n'
        '    <hh:styles itemCnt="1">\n'
        '      <hh:style id="0" type="PARA" name="바탕글" engName="Normal" paraPrIDRef="0" charPrIDRef="0" nextStyleIDRef="0" langID="1042" lockForm="0"/>\n'
        '    </hh:styles>\n'
        '  </hh:refList>\n'
        '  <hh:compatibleDocument targetProgram="HWP201X">\n'
        '    <hh:layoutCompatibility/>\n'
        '  </hh:compatibleDocument>\n'
        '  <hh:docOption>\n'
        '    <hh:linkinfo path="" pageInherit="0" footnoteInherit="0"/>\n'
        '  </hh:docOption>\n'
        '  <hh:trackchageConfig flags="56"/>\n'
        '</hh:head>\n'
    )


def build_section_pr_xml(
    orientation: str = "portrait",
    hide_first_hf: bool = False,
) -> str:
    """Build <hp:secPr> with A4 portrait (WIDELY) or landscape (NARROWLY) per KS X 6101 / Hancom Office."""
    # NOTE: In Hancom Office OWPML (KS X 6101), landscape="WIDELY" is Portrait (세로)
    # and landscape="NARROWLY" is Landscape (가로). Verified directly against Hancom Hangul.
    landscape_attr = "NARROWLY" if orientation == "landscape" else "WIDELY"
    hide_flag = "1" if hide_first_hf else "0"
    return (
        '      <hp:secPr id="" textDirection="HORIZONTAL" spaceColumns="1134" tabStop="8000" '
        'outlineShapeIDRef="1" memoShapeIDRef="0" textVerticalWidthHead="0" masterPageCnt="0">\n'
        '        <hp:grid lineGrid="0" charGrid="0" wonggojiFormat="0"/>\n'
        '        <hp:startNum pageStartsOn="BOTH" page="0" pic="0" tbl="0" equation="0"/>\n'
        f'        <hp:visibility hideFirstHeader="{hide_flag}" hideFirstFooter="{hide_flag}" '
        f'hideFirstMasterPage="0" border="SHOW_ALL" fill="SHOW_ALL" hideFirstPageNum="{hide_flag}" '
        'hideFirstEmptyLine="0" showLineNumber="0"/>\n'
        '        <hp:lineNumberShape restartType="0" countBy="0" distance="0" startNumber="0"/>\n'
        f'        <hp:pagePr landscape="{landscape_attr}" width="{A4_WIDTH_HWP}" height="{A4_HEIGHT_HWP}" gutterType="LEFT_ONLY">\n'
        f'          <hp:margin header="{MARGIN_HEADER_HWP}" footer="{MARGIN_FOOTER_HWP}" gutter="0" '
        f'left="{MARGIN_LEFT_HWP}" right="{MARGIN_RIGHT_HWP}" top="{MARGIN_TOP_HWP}" bottom="{MARGIN_BOTTOM_HWP}"/>\n'
        '        </hp:pagePr>\n'
        '        <hp:footNotePr>\n'
        '          <hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar=")" supscript="0"/>\n'
        '          <hp:noteLine length="-1" type="SOLID" width="0.12 mm" color="#000000"/>\n'
        '          <hp:noteSpacing betweenNotes="283" belowLine="567" aboveLine="850"/>\n'
        '          <hp:numbering type="CONTINUOUS" newNum="1"/>\n'
        '          <hp:placement place="EACH_COLUMN" beneathText="0"/>\n'
        '        </hp:footNotePr>\n'
        '        <hp:endNotePr>\n'
        '          <hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar=")" supscript="0"/>\n'
        '          <hp:noteLine length="14692344" type="SOLID" width="0.12 mm" color="#000000"/>\n'
        '          <hp:noteSpacing betweenNotes="0" belowLine="567" aboveLine="850"/>\n'
        '          <hp:numbering type="CONTINUOUS" newNum="1"/>\n'
        '          <hp:placement place="END_OF_DOCUMENT" beneathText="0"/>\n'
        '        </hp:endNotePr>\n'
        '        <hp:pageBorderFill type="BOTH" borderFillIDRef="1" textBorder="PAPER" headerInside="0" footerInside="0" fillArea="PAPER">\n'
        '          <hp:offset left="1417" right="1417" top="1417" bottom="1417"/>\n'
        '        </hp:pageBorderFill>\n'
        '        <hp:pageBorderFill type="EVEN" borderFillIDRef="1" textBorder="PAPER" headerInside="0" footerInside="0" fillArea="PAPER">\n'
        '          <hp:offset left="1417" right="1417" top="1417" bottom="1417"/>\n'
        '        </hp:pageBorderFill>\n'
        '        <hp:pageBorderFill type="ODD" borderFillIDRef="1" textBorder="PAPER" headerInside="0" footerInside="0" fillArea="PAPER">\n'
        '          <hp:offset left="1417" right="1417" top="1417" bottom="1417"/>\n'
        '        </hp:pageBorderFill>\n'
        '      </hp:secPr>'
    )


def build_empty_section0_xml(header_text: str = "조경공사 시방서") -> str:
    sec_pr = build_section_pr_xml(orientation="portrait", hide_first_hf=False)
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>\n'
        f'<hs:sec {OWPML_NS_DECL}>\n'
        '  <hp:p id="1" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">\n'
        '    <hp:run charPrIDRef="0">\n'
        f'{sec_pr}\n'
        '      <hp:ctrl>\n'
        '        <hp:colPr id="" type="NEWSPAPER" layout="LEFT" colCount="1" sameSz="1" sameGap="0"/>\n'
        '      </hp:ctrl>\n'
        '      <hp:ctrl>\n'
        '        <hp:header id="1" applyPageType="BOTH">\n'
        '          <hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="TOP" '
        'linkListIDRef="0" linkListNextIDRef="0" textWidth="48190" textHeight="0" hasTextRef="0" hasNumRef="0">\n'
        '            <hp:p id="2" paraPrIDRef="11" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">\n'
        f'              <hp:run charPrIDRef="7"><hp:t>{_xml_escape(header_text)}</hp:t></hp:run>\n'
        '            </hp:p>\n'
        '          </hp:subList>\n'
        '        </hp:header>\n'
        '      </hp:ctrl>\n'
        '      <hp:ctrl>\n'
        '        <hp:footer id="2" applyPageType="BOTH">\n'
        '          <hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="BOTTOM" '
        'linkListIDRef="0" linkListNextIDRef="0" textWidth="48190" textHeight="0" hasTextRef="0" hasNumRef="0">\n'
        '            <hp:p id="3" paraPrIDRef="10" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">\n'
        '              <hp:run charPrIDRef="7"><hp:t>- </hp:t></hp:run>\n'
        '              <hp:run charPrIDRef="7"><hp:ctrl><hp:autoNum num="1" numType="PAGE">'
        '<hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar="" supscript="0"/>'
        '</hp:autoNum></hp:ctrl></hp:run>\n'
        '              <hp:run charPrIDRef="7"><hp:t> -</hp:t></hp:run>\n'
        '            </hp:p>\n'
        '          </hp:subList>\n'
        '        </hp:footer>\n'
        '      </hp:ctrl>\n'
        '      <hp:t>조경공사 시방서 표준 템플릿</hp:t>\n'
        '    </hp:run>\n'
        '  </hp:p>\n'
        '</hs:sec>\n'
    )


def write_hwpx_package(
    out_path: Path,
    header_xml: str,
    section0_xml: str,
    content_hpf: str,
    preview_text: str = "조경공사 시방서",
    binary_files: dict[str, bytes] | None = None,
) -> Path:
    """Package a valid HWPX ZIP archive with uncompressed mimetype as entry #0."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w") as zf:
        # Mandatory rule: mimetype MUST be entry #0 with ZIP_STORED (no compression)
        zi = zipfile.ZipInfo("mimetype")
        zi.compress_type = zipfile.ZIP_STORED
        zf.writestr(zi, HWPX_MIMETYPE_BYTES)

        zf.writestr("version.xml", build_version_xml().encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("settings.xml", build_settings_xml().encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("META-INF/container.xml", build_container_xml().encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("META-INF/manifest.xml", build_manifest_xml().encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("Contents/content.hpf", content_hpf.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("Contents/header.xml", header_xml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("Contents/section0.xml", section0_xml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("Preview/PrvText.txt", preview_text[:1000].encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)

        if binary_files:
            for rel_href, data in binary_files.items():
                zf.writestr(rel_href, data, compress_type=zipfile.ZIP_DEFLATED)
    return out_path


def generate_base_hwpx_template(path: Path = BASE_HWPX_TEMPLATE, force: bool = False) -> Path:
    """Create templates/base_spec.hwpx if missing or when force=True."""
    ensure_directories()
    if path.exists() and not force:
        return path
    return write_hwpx_package(
        out_path=path,
        header_xml=build_header_xml("맑은 고딕"),
        section0_xml=build_empty_section0_xml(),
        content_hpf=build_content_hpf("조경공사 시방서 표준 템플릿"),
        preview_text="조경공사 시방서 표준 템플릿",
    )


def _set_style_korean_font(style, font_name: str, size_pt: float, bold: bool = False, color: tuple[int, int, int] = (30, 41, 59)) -> None:
    style.font.name = font_name
    style.font.size = Pt(size_pt)
    style.font.bold = bold
    style.font.color.rgb = RGBColor(*color)
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), font_name)


def generate_base_docx_template(path: Path = BASE_DOCX_TEMPLATE, force: bool = False) -> Path:
    """Create templates/base_spec.docx with standard A4 Korean engineering styles."""
    ensure_directories()
    if path.exists() and not force:
        return path
    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.PORTRAIT
    sec.page_width = Mm(210)
    sec.page_height = Mm(297)
    sec.top_margin = Mm(20)
    sec.bottom_margin = Mm(20)
    sec.left_margin = Mm(20)
    sec.right_margin = Mm(20)
    sec.header_distance = Mm(12)
    sec.footer_distance = Mm(12)

    _set_style_korean_font(doc.styles["Normal"], "맑은 고딕", 10.0, bold=False)
    for lvl, sz in ((1, 16.0), (2, 13.0), (3, 11.0)):
        _set_style_korean_font(doc.styles[f"Heading {lvl}"], "맑은 고딕", sz, bold=True, color=(15, 23, 42))

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    return path


def ensure_base_templates(force: bool = False) -> tuple[Path, Path]:
    ensure_directories()
    return (
        generate_base_hwpx_template(force=force),
        generate_base_docx_template(force=force),
    )
