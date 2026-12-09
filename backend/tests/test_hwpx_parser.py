"""Unit tests for HWPX parser (paragraphs, tables, merged cells) and KCS/LHCS/SMCS indexing."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.builders.base_template_gen import (
    OWPML_NS_DECL,
    build_content_hpf,
    build_header_xml,
    build_section_pr_xml,
    write_hwpx_package,
)
from app.builders.hwpx_validator import validate_hwpx
from app.database import init_db, set_db_path, update_settings
from app.parsers.hwpx_parser import parse_hwpx
from app.parsers.indexer import extract_spec_entries, scan_workspace


def _make_sample_kcs_hwpx(path: Path) -> Path:
    """Create a realistic sample KCS 34 40 05 HWPX file including a table with colSpan/rowSpan."""
    sec_pr = build_section_pr_xml("portrait", hide_first_hf=False)
    section_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>
<hs:sec {OWPML_NS_DECL}>
  <hp:p id="1" paraPrIDRef="1" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">
    <hp:run charPrIDRef="2">
{sec_pr}
      <hp:t>KCS 34 40 05 : 2024 조경식재공사</hp:t>
    </hp:run>
  </hp:p>
  <hp:p id="2" paraPrIDRef="2" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">
    <hp:run charPrIDRef="3"><hp:t>1. 일반사항</hp:t></hp:run>
  </hp:p>
  <hp:p id="3" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">
    <hp:run charPrIDRef="0"><hp:t>1.1 적용범위</hp:t></hp:run>
  </hp:p>
  <hp:p id="4" paraPrIDRef="4" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">
    <hp:run charPrIDRef="0"><hp:t>(1) 이 기준은 조경공사의 교목, 관목 및 지피식물 식재공사에 적용한다.</hp:t></hp:run>
  </hp:p>
  <hp:p id="5" paraPrIDRef="2" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">
    <hp:run charPrIDRef="3"><hp:t>2. 자재</hp:t></hp:run>
  </hp:p>
  <hp:p id="6" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">
    <hp:run charPrIDRef="0">
      <hp:tbl id="100" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES"
              lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="1" rowCnt="3" colCnt="3"
              cellSpacing="0" borderFillIDRef="3" noAdjust="0">
        <hp:sz width="48190" widthRelTo="ABSOLUTE" height="6000" heightRelTo="ABSOLUTE" protect="0"/>
        <hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0"
                vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>
        <hp:outMargin left="0" right="0" top="200" bottom="200"/>
        <hp:inMargin left="283" right="283" top="170" bottom="170"/>
        <hp:tr>
          <hp:tc name="" header="1" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="4">
            <hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="16000" textHeight="0" hasTextRef="0" hasNumRef="0">
              <hp:p id="10" paraPrIDRef="7" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0"><hp:run charPrIDRef="5"><hp:t>구분</hp:t></hp:run></hp:p>
            </hp:subList>
            <hp:cellAddr colAddr="0" rowAddr="0"/>
            <hp:cellSpan colSpan="1" rowSpan="1"/>
            <hp:cellSz width="16000" height="2000"/>
            <hp:cellMargin left="283" right="283" top="170" bottom="170"/>
          </hp:tc>
          <hp:tc name="" header="1" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="4">
            <hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="32190" textHeight="0" hasTextRef="0" hasNumRef="0">
              <hp:p id="11" paraPrIDRef="7" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0"><hp:run charPrIDRef="5"><hp:t>식재 품질 기준</hp:t></hp:run></hp:p>
            </hp:subList>
            <hp:cellAddr colAddr="1" rowAddr="0"/>
            <hp:cellSpan colSpan="2" rowSpan="1"/>
            <hp:cellSz width="32190" height="2000"/>
            <hp:cellMargin left="283" right="283" top="170" bottom="170"/>
          </hp:tc>
        </hp:tr>
        <hp:tr>
          <hp:tc name="" header="0" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="3">
            <hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="16000" textHeight="0" hasTextRef="0" hasNumRef="0">
              <hp:p id="12" paraPrIDRef="8" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0"><hp:run charPrIDRef="6"><hp:t>상록교목</hp:t></hp:run></hp:p>
            </hp:subList>
            <hp:cellAddr colAddr="0" rowAddr="1"/>
            <hp:cellSpan colSpan="1" rowSpan="2"/>
            <hp:cellSz width="16000" height="4000"/>
            <hp:cellMargin left="283" right="283" top="170" bottom="170"/>
          </hp:tc>
          <hp:tc name="" header="0" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="3">
            <hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="16000" textHeight="0" hasTextRef="0" hasNumRef="0">
              <hp:p id="13" paraPrIDRef="8" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0"><hp:run charPrIDRef="6"><hp:t>소나무</hp:t></hp:run></hp:p>
            </hp:subList>
            <hp:cellAddr colAddr="1" rowAddr="1"/>
            <hp:cellSpan colSpan="1" rowSpan="1"/>
            <hp:cellSz width="16000" height="2000"/>
            <hp:cellMargin left="283" right="283" top="170" bottom="170"/>
          </hp:tc>
          <hp:tc name="" header="0" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="3">
            <hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="16190" textHeight="0" hasTextRef="0" hasNumRef="0">
              <hp:p id="14" paraPrIDRef="8" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0"><hp:run charPrIDRef="6"><hp:t>근원직경 4배 이상 분뜨기</hp:t></hp:run></hp:p>
            </hp:subList>
            <hp:cellAddr colAddr="2" rowAddr="1"/>
            <hp:cellSpan colSpan="1" rowSpan="1"/>
            <hp:cellSz width="16190" height="2000"/>
            <hp:cellMargin left="283" right="283" top="170" bottom="170"/>
          </hp:tc>
        </hp:tr>
        <hp:tr>
          <hp:tc name="" header="0" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="3">
            <hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="16000" textHeight="0" hasTextRef="0" hasNumRef="0">
              <hp:p id="15" paraPrIDRef="8" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0"><hp:run charPrIDRef="6"><hp:t>스트로브잣나무</hp:t></hp:run></hp:p>
            </hp:subList>
            <hp:cellAddr colAddr="1" rowAddr="2"/>
            <hp:cellSpan colSpan="1" rowSpan="1"/>
            <hp:cellSz width="16000" height="2000"/>
            <hp:cellMargin left="283" right="283" top="170" bottom="170"/>
          </hp:tc>
          <hp:tc name="" header="0" hasMargin="1" protect="0" editable="0" dirty="0" borderFillIDRef="3">
            <hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" linkListIDRef="0" linkListNextIDRef="0" textWidth="16190" textHeight="0" hasTextRef="0" hasNumRef="0">
              <hp:p id="16" paraPrIDRef="8" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0"><hp:run charPrIDRef="6"><hp:t>수형 균형 양호, 병충해 무</hp:t></hp:run></hp:p>
            </hp:subList>
            <hp:cellAddr colAddr="2" rowAddr="2"/>
            <hp:cellSpan colSpan="1" rowSpan="1"/>
            <hp:cellSz width="16190" height="2000"/>
            <hp:cellMargin left="283" right="283" top="170" bottom="170"/>
          </hp:tc>
        </hp:tr>
      </hp:tbl>
    </hp:run>
  </hp:p>
  <hp:p id="7" paraPrIDRef="2" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">
    <hp:run charPrIDRef="3"><hp:t>3. 시공</hp:t></hp:run>
  </hp:p>
  <hp:p id="8" paraPrIDRef="4" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">
    <hp:run charPrIDRef="0"><hp:t>(1) 식재구덩이는 뿌리분 지름의 1.5배 이상으로 굴착한다.</hp:t></hp:run>
  </hp:p>
</hs:sec>
"""
    return write_hwpx_package(
        out_path=path,
        header_xml=build_header_xml("맑은 고딕"),
        section0_xml=section_xml,
        content_hpf=build_content_hpf("KCS 34 40 05 : 2024 조경식재공사"),
        preview_text="KCS 34 40 05 : 2024 조경식재공사",
    )


def test_hwpx_parse_paragraphs_and_merged_table(tmp_path: Path) -> None:
    sample = _make_sample_kcs_hwpx(tmp_path / "KCS_34_40_05_2024.hwpx")
    val = validate_hwpx(sample)
    assert val.valid, f"Sample HWPX invalid: {val.errors}"

    res = parse_hwpx(sample)
    assert res.section_count == 1
    assert any("KCS 34 40 05 : 2024 조경식재공사" in p for p in res.paragraphs)
    assert len(res.tables) == 1

    # Verify merged-cell grid preserved 3x3 alignment without column shift
    grid = res.tables[0]
    assert len(grid) == 3
    assert all(len(row) == 3 for row in grid)
    assert grid[0] == ["구분", "식재 품질 기준", ""]
    assert grid[1] == ["상록교목", "소나무", "근원직경 4배 이상 분뜨기"]
    assert grid[2] == ["", "스트로브잣나무", "수형 균형 양호, 병충해 무"]

    # Verify Markdown table output
    assert "| 구분 | 식재 품질 기준 |  |" in res.markdown
    assert "| 상록교목 | 소나무 | 근원직경 4배 이상 분뜨기 |" in res.markdown
    assert "|  | 스트로브잣나무 | 수형 균형 양호, 병충해 무 |" in res.markdown


def test_kcs_code_extraction_and_custom_folder_scan(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"
    set_db_path(db_file)
    init_db()

    custom_ref = tmp_path / "내_표준시방서"
    custom_ref_sub = custom_ref / "하위_전문시방"
    custom_proj = tmp_path / "현장_조경도서"
    custom_ref_sub.mkdir(parents=True)
    custom_proj.mkdir(parents=True)

    _make_sample_kcs_hwpx(custom_ref / "KCS 34 40 05_2024_조경식재공사.hwpx")
    (custom_ref_sub / "LHCS 34 50 10_2022_조경시설물.txt").write_text(
        "LHCS 34 50 10 : 2022 조경시설물공사\n1. 일반사항\n퍼걸러 및 벤치 설치 기준을 규정한다.",
        encoding="utf-8",
    )
    (custom_proj / "사업계획서.txt").write_text(
        "공사명: 한강생태공원 조경공사\n발주처: 서울특별시\n대지위치: 서울특별시 영등포구\n"
        "주요 식재: 소나무 R15 H3.5×W2.5, 이팝나무 B10, 영산홍 H0.4×W0.4\n"
        "시설물: 사각퍼걸러, 등벤치, 종합안내판\n포장: 화강석 판석, 투수블록\n도면번호: LA-101, LA-201",
        encoding="utf-8",
    )

    update_settings(
        {
            "reference_dir": str(custom_ref),
            "project_docs_dir": str(custom_proj),
            "include_subfolders": True,
        }
    )

    state = scan_workspace(force=True, refresh_overview=True)
    assert len(state["reference_files"]) == 2
    assert len(state["project_files"]) == 1
    codes = {c["code"]: c for c in state["indexed_codes"]}
    assert "KCS 34 40 05" in codes
    assert codes["KCS 34 40 05"]["year"] == 2024
    assert "LHCS 34 50 10" in codes
    assert codes["LHCS 34 50 10"]["year"] == 2022

    ov = state["overview"]
    assert "한강생태공원 조경공사" in ov["project_name"]
    assert "서울특별시" in ov["client"]
    assert any("소나무" in sp for sp in ov["planting"])
    assert any("퍼걸러" in fac for fac in ov["facilities"])
    assert "화강석 판석" in ov["paving"]
    assert "LA-101" in ov["drawings"]

    set_db_path(None)


def test_spec_code_regex_and_title_parentheses_and_auth_error() -> None:
    from app.parsers.indexer import SPEC_CODE_RE, _clean_title_candidate, normalize_spec_code
    from app.services.ai_client import is_fatal_auth_error

    # Standard 3-group codes should never capture a 4th digit pair
    m = SPEC_CODE_RE.search("KCS 34 00 00 00 조경공사 일반")
    assert m is not None
    assert normalize_spec_code(m.group("auth"), m.group("nums")) == "KCS 34 00 00"

    # Balanced trailing parentheses in titles must be preserved
    assert _clean_title_candidate("KDS 34 00 00 조경설계기준(`23.3)", "KDS 34 00 00") == "조경설계기준(`23.3)"
    assert _clean_title_candidate("KCS 34 50 10 비탈면녹화 및 복원(조경)", "KCS 34 50 10") == "비탈면녹화 및 복원(조경)"
    assert _clean_title_candidate("KCS 34 90 10 시설물 관리(제정)", "KCS 34 90 10") == "시설물 관리(제정)"
    assert _clean_title_candidate("KCS 34 40 05 (조경식재공사)", "KCS 34 40 05") == "조경식재공사"

    # Fatal auth errors must be detected to short-circuit section loops
    assert is_fatal_auth_error(RuntimeError("401 UNAUTHENTICATED: API key not valid")) is True
    assert is_fatal_auth_error(RuntimeError("503 temporarily unavailable")) is False
