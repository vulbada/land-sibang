"""Unit tests for TOC approval gate, 5 landscape spec guardrails, and SSE generation."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import init_db, set_db_path, update_settings
from app.parsers.indexer import scan_workspace
from app.services.spec_generator import (
    audit_guardrails,
    generate_chapter_stream,
    revise_chapter_stream,
    set_chapter_approval,
)
from app.services.toc_service import generate_toc_auto, set_toc_approval


def test_toc_gate_and_sse_spec_guardrails(tmp_path: Path) -> None:
    set_db_path(tmp_path / "spec_test.db")
    init_db()

    ref_dir = tmp_path / "refs"
    proj_dir = tmp_path / "proj"
    ref_dir.mkdir()
    proj_dir.mkdir()

    (ref_dir / "KCS 34 40 05_2022_조경식재공사.txt").write_text(
        "KCS 34 40 05 : 2022 조경식재공사\n1. 일반사항\n교목 및 관목 식재 기준\n2. 자재\n소나무 뿌리분 기준\n3. 시공\n식재구덩이 규격",
        encoding="utf-8",
    )
    (ref_dir / "LHCS 34 40 05_2023_LH식재보완.txt").write_text(
        "LHCS 34 40 05 : 2023 LH조경식재 전문시방서\n2. 자재\n지주목 방부처리 세부기준",
        encoding="utf-8",
    )
    (proj_dir / "공사개요.txt").write_text(
        "공사명: 보라매공원 리모델링 조경공사\n발주처: 서울특별시\n"
        "식재: 소나무 R15 H3.5×W2.5, 왕벚나무 B12\n시설물: 사각퍼걸러, 평의자\n포장: 화강석 판석\n도면번호: LA-101",
        encoding="utf-8",
    )

    update_settings(
        {
            "api_key": "",
            "base_year": 2026,
            "reference_dir": str(ref_dir),
            "project_docs_dir": str(proj_dir),
        }
    )
    scan_workspace(force=True)

    toc = generate_toc_auto(use_ai=False)
    assert not toc["approved"]
    assert len(toc["chapters"]) >= 2

    ch_id = toc["chapters"][0]["id"]
    # Before TOC approval, generation stream must emit an error event
    events_before = list(generate_chapter_stream(ch_id))
    assert any("event: error" in ev for ev in events_before)

    # Approve TOC -> generation succeeds
    approved_toc = set_toc_approval(True, "검토 완료")
    assert approved_toc["approved"]

    # Find planting chapter
    plant_ch = next(c for c in approved_toc["chapters"] if "식재" in c["title"])
    events = list(generate_chapter_stream(plant_ch["id"], use_ai=False))
    assert any("event: progress" in ev for ev in events)
    assert any("event: log" in ev for ev in events)
    assert any("event: done" in ev for ev in events)

    done_payload = None
    for ev in events:
        if ev.startswith("event: done"):
            data_line = ev.splitlines()[1].replace("data: ", "", 1)
            done_payload = json.loads(data_line)
    assert done_payload is not None
    ch = done_payload["chapter"]
    md = ch["content_md"]

    # Guardrail verification:
    # 1. Only valid indexed codes cited
    report = ch["guardrail_report"]
    assert report["valid_codes_only"] is True
    assert "KCS 34 40 05" in report["cited_codes"]
    # 2. Project facts reflected
    assert "보라매공원 리모델링 조경공사" in md
    assert "소나무" in md
    # 3. Outdated year annotation inserted (2022 < 2026)
    assert "[주석: KCS 34 40 05, 2022]" in md
    # 4. Standard 1/2/3 structure & hierarchy numbering
    assert report["has_standard_sections"] is True
    assert report["has_hierarchy_numbering"] is True

    # Verify audit catches hallucinated KCS code
    bad_audit = audit_guardrails("KCS 99 99 99 기준에 따른다.", [{"code": "KCS 34 40 05", "year": 2022}], 2026)
    assert bad_audit["valid_codes_only"] is False
    assert "KCS 99 99 99" in bad_audit["invalid_codes"]

    # Partial AI revision + Chapter approval
    rev_events = list(revise_chapter_stream(plant_ch["id"], "소나무 뿌리분 보호 포장을 보완해줘", use_ai=False))
    assert any("event: done" in ev for ev in rev_events)
    approved_ch = set_chapter_approval(plant_ch["id"], True, "1차 검토 승인")
    assert approved_ch["status"] == "approved"

    set_db_path(None)
