"""Full End-to-End FastAPI integration test covering Steps 1 -> 6 including custom folders & Portrait/Landscape."""
from __future__ import annotations

import io
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import Workbook
from PIL import Image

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
from app.database import init_db, set_db_path
from app.main import app
from app.parsers.hwpx_parser import parse_hwpx


def _create_ref_hwpx(path: Path) -> None:
    sec_pr = build_section_pr_xml("portrait", False)
    sec_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>
<hs:sec {OWPML_NS_DECL}>
  <hp:p id="1" paraPrIDRef="1" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">
    <hp:run charPrIDRef="2">{sec_pr}<hp:t>KCS 34 40 05 : 2022 조경식재공사</hp:t></hp:run>
  </hp:p>
  <hp:p id="2" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">
    <hp:run charPrIDRef="0"><hp:t>1. 일반사항 교목 및 관목 식재 표준시방서 기준</hp:t></hp:run>
  </hp:p>
  <hp:p id="3" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0">
    <hp:run charPrIDRef="0"><hp:t>2. 자재 뿌리분은 근원직경의 4배 이상으로 한다.</hp:t></hp:run>
  </hp:p>
</hs:sec>"""
    write_hwpx_package(
        path,
        header_xml=build_header_xml("맑은 고딕"),
        section0_xml=sec_xml,
        content_hpf=build_content_hpf("KCS 34 40 05"),
    )


def _create_project_boq_xlsx(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "식재내역서"
    ws.append(["공사명", "남산근린공원 조성 조경공사", "발주처", "서울특별시"])
    ws.append(["공종", "품명", "규격", "단위", "수량"])
    ws.append(["식재공사", "소나무", "H3.5×W2.5, R15", "주", 18])
    ws.append(["식재공사", "이팝나무", "H4.0×B12", "주", 24])
    ws.append(["시설물공사", "사각퍼걸러", "4000×4000×2800", "개소", 2])
    ws.append(["포장공사", "화강석 판석", "600×600×50T", "m2", 320])
    wb.save(str(path))


def test_full_six_step_workflow_e2e(tmp_path: Path, monkeypatch) -> None:
    # Isolate DB, output dirs, assets, and disable external AI call for deterministic fast E2E
    set_db_path(tmp_path / "e2e.db")
    init_db()
    monkeypatch.setattr("app.services.ai_client.GeminiClient.available", property(lambda self: False))
    monkeypatch.setattr("app.routers.export.OUTPUT_CHAPTERS_DIR", tmp_path / "out_ch")
    monkeypatch.setattr("app.routers.export.OUTPUT_FINAL_DIR", tmp_path / "out_final")
    monkeypatch.setattr("app.routers.special_specs.OUTPUT_SPECIAL_DIR", tmp_path / "out_special")
    monkeypatch.setattr("app.routers.cover.OUTPUT_COVER_DIR", tmp_path / "out_cover")
    monkeypatch.setattr("app.routers.cover.ASSETS_DIR", tmp_path / "assets")
    (tmp_path / "out_special").mkdir(parents=True, exist_ok=True)

    custom_ref = tmp_path / "custom_ref_specs"
    custom_proj = tmp_path / "custom_proj_docs"
    custom_ref.mkdir()
    custom_proj.mkdir()

    _create_ref_hwpx(custom_ref / "KCS 34 40 05_2022_조경식재공사.hwpx")
    (custom_ref / "LHCS 34 50 10_2023_조경시설물.txt").write_text(
        "LHCS 34 50 10 : 2023 조경시설물공사\n1. 일반사항\n퍼걸러 및 벤치 시공기준",
        encoding="utf-8",
    )
    _create_project_boq_xlsx(custom_proj / "남산공원_내역서.xlsx")

    with TestClient(app) as client:
        # 0. Health & directory browser API
        assert client.get("/api/health").status_code == 200
        dir_res = client.get(f"/api/workspace/list-dirs?path={tmp_path}")
        assert dir_res.status_code == 200
        dir_names = [d["name"] for d in dir_res.json()["directories"]]
        assert "custom_ref_specs" in dir_names
        assert "custom_proj_docs" in dir_names

        # 1. Configure custom folders -> triggers scan & indexing
        r_fold = client.put(
            "/api/workspace/folders",
            json={
                "reference_dir": str(custom_ref),
                "project_docs_dir": str(custom_proj),
                "include_subfolders": True,
            },
        )
        assert r_fold.status_code == 200
        ws = r_fold.json()
        assert len(ws["reference_files"]) == 2
        assert len(ws["project_files"]) == 1
        assert any(c["code"] == "KCS 34 40 05" for c in ws["indexed_codes"])
        assert "남산근린공원 조성 조경공사" in ws["overview"]["project_name"]

        # Update project overview manually
        r_ov = client.put(
            "/api/workspace/overview",
            json={"designer": "(주)에코조경기술사사무소", "drawings": ["LA-101", "LA-201"]},
        )
        assert r_ov.status_code == 200
        assert r_ov.json()["designer"] == "(주)에코조경기술사사무소"

        # 2. Generate & Approve TOC
        r_toc = client.post("/api/toc/generate?use_ai=false")
        assert r_toc.status_code == 200
        toc = r_toc.json()
        assert len(toc["chapters"]) >= 2

        # Keep first 2 chapters for snappy E2E merge test
        two_chapters = toc["chapters"][:2]
        r_save_toc = client.put("/api/toc", json={"chapters": two_chapters})
        assert r_save_toc.status_code == 200
        r_app_toc = client.post("/api/toc/approve", json={"approved": True, "note": "E2E 승인"})
        assert r_app_toc.status_code == 200
        assert r_app_toc.json()["approved"] is True
        ch_ids = [c["id"] for c in r_app_toc.json()["chapters"]]

        # 3 & 4. Generate chapters sequentially, edit, export individual HWPX (landscape), approve
        for cid in ch_ids:
            r_gen = client.post(f"/api/chapters/{cid}/generate-stream")
            assert r_gen.status_code == 200
            assert "event: done" in r_gen.text

            r_rev = client.post(
                f"/api/chapters/{cid}/revise-stream",
                json={"instruction": "도면번호 LA-101 기준 현장 검측 사항 보완"},
            )
            assert r_rev.status_code == 200
            assert "event: done" in r_rev.text

            r_exp = client.post(
                f"/api/export/chapter/{cid}",
                json={"format": "hwpx", "orientation": "landscape", "font_family": "맑은 고딕"},
            )
            assert r_exp.status_code == 200
            exp_data = r_exp.json()
            assert exp_data["validation"]["valid"] is True
            assert exp_data["validation"]["stats"]["landscape"] == "NARROWLY"

            r_dl = client.get(exp_data["download_url"])
            assert r_dl.status_code == 200
            assert len(r_dl.content) > 1000

            r_app = client.post(f"/api/chapters/{cid}/approve", json={"approved": True})
            assert r_app.status_code == 200
            assert r_app.json()["status"] == "approved"

        # 4. Special Specifications (특기 시방서 작성): folder link, suggest, CRUD, SSE generate/revise, export, approve
        sp_dir = tmp_path / "special_source_docs"
        (sp_dir / "놀이시설").mkdir(parents=True)
        (sp_dir / "놀이시설" / "01_조합놀이대_규격서.txt").write_text(
            "조합놀이대 규격서\n규격: 8500x6200x4100mm\n기둥: 알루미늄 합금 압출재(A6063S-T5) 분체도장\n안전인증: KC 어린이놀이시설 안전인증 필수",
            encoding="utf-8",
        )
        (sp_dir / "02_스마트퍼걸러_규격서.txt").write_text(
            "스마트 퍼걸러 규격서\n규격: 4000x4000x2850mm\n지붕: 태양광 BIPV 모듈 및 LED 경관조명 내장",
            encoding="utf-8",
        )

        r_sp_cfg = client.put(
            "/api/special-specs/config",
            json={"chapter_title": "특기시방서", "source_dir": str(sp_dir), "include_subfolders": True, "scan": True},
        )
        assert r_sp_cfg.status_code == 200
        sp_state = r_sp_cfg.json()
        assert sp_state["linked"] is True
        assert sp_state["exists"] is True
        assert len(sp_state["files"]) == 2

        # File preview
        r_sp_prev = client.get(f"/api/special-specs/files/{sp_state['files'][0]['id']}/preview")
        assert r_sp_prev.status_code == 200
        assert len(r_sp_prev.json()["extracted_text"]) > 10

        # Auto-suggest sections from source filenames
        r_sp_sug = client.post("/api/special-specs/sections/suggest")
        assert r_sp_sug.status_code == 200
        sp_secs = r_sp_sug.json()["sections"]
        assert len(sp_secs) == 2
        assert any("조합놀이대" in s["title"] for s in sp_secs)

        # Manual add, edit meta, reorder, delete
        r_sp_add = client.post(
            "/api/special-specs/sections",
            json={"title": "임시 시설물", "description": "삭제 테스트용", "mapped_files": []},
        )
        assert r_sp_add.status_code == 200
        extra_id = r_sp_add.json()["id"]
        r_sp_meta = client.put(
            f"/api/special-specs/sections/{extra_id}/meta",
            json={"title": "수정된 임시 시설물", "description": "수정 메모"},
        )
        assert r_sp_meta.status_code == 200
        assert r_sp_meta.json()["title"] == "수정된 임시 시설물"

        r_sp_reord = client.post(
            "/api/special-specs/sections/reorder",
            json={"ordered_ids": [extra_id, sp_secs[0]["id"], sp_secs[1]["id"]]},
        )
        assert r_sp_reord.status_code == 200
        assert r_sp_reord.json()["sections"][0]["id"] == extra_id

        r_sp_del = client.delete(f"/api/special-specs/sections/{extra_id}")
        assert r_sp_del.status_code == 200
        assert len(r_sp_del.json()["sections"]) == 2

        # SSE generate, partial revise, export individual & all, approve first special section
        target_sp_id = r_sp_del.json()["sections"][0]["id"]
        r_sp_gen = client.post(f"/api/special-specs/sections/{target_sp_id}/generate-stream")
        assert r_sp_gen.status_code == 200
        assert "event: done" in r_sp_gen.text

        r_sp_rev = client.post(
            f"/api/special-specs/sections/{target_sp_id}/revise-stream",
            json={"instruction": "하자보수 보증기간 2년 명시"},
        )
        assert r_sp_rev.status_code == 200
        assert "event: done" in r_sp_rev.text

        r_sp_exp = client.post(
            f"/api/special-specs/sections/{target_sp_id}/export",
            json={"format": "hwpx", "orientation": "portrait", "font_family": "맑은 고딕"},
        )
        assert r_sp_exp.status_code == 200
        assert r_sp_exp.json()["validation"]["valid"] is True
        assert r_sp_exp.json()["validation"]["stats"]["landscape"] == "WIDELY"

        r_sp_app = client.post(f"/api/special-specs/sections/{target_sp_id}/approve", json={"approved": True})
        assert r_sp_app.status_code == 200
        assert r_sp_app.json()["status"] == "approved"

        r_sp_all = client.post(
            "/api/special-specs/export-all",
            json={"format": "hwpx", "orientation": "portrait", "font_family": "맑은 고딕"},
        )
        assert r_sp_all.status_code == 200
        assert r_sp_all.json()["section_count"] == 1
        assert r_sp_all.json()["validation"]["valid"] is True

        # 5. Cover Designer: upload logo + configure landscape eco cover + export HWPX
        buf = io.BytesIO()
        Image.new("RGBA", (180, 60), (22, 101, 52, 255)).save(buf, format="PNG")
        r_logo = client.post(
            "/api/cover/logo?role=client",
            files={"file": ("client_logo.png", buf.getvalue(), "image/png")},
        )
        assert r_logo.status_code == 200
        assert r_logo.json()["client_logo_url"].startswith("/api/cover/assets/")

        r_cov = client.put(
            "/api/cover",
            json={
                "template_id": "eco",
                "main_title": "남산근린공원 조성 조경공사",
                "page_orientation": "landscape",
                "saved_for_merge": True,
            },
        )
        assert r_cov.status_code == 200
        assert r_cov.json()["saved_for_merge"] is True

        r_cov_exp = client.post("/api/cover/export", json={"format": "hwpx", "orientation": "landscape"})
        assert r_cov_exp.status_code == 200
        cov_file = Path(r_cov_exp.json()["export"]["file_path"])
        assert validate_hwpx(cov_file).valid is True

        # 6. Final Integrated Merge (.hwpx portrait & landscape, .docx) including Special Specs chapter
        for fmt, orient in (("hwpx", "portrait"), ("hwpx", "landscape"), ("docx", "portrait")):
            r_merge = client.post(
                "/api/export/merge",
                json={
                    "format": fmt,
                    "include_special_specs": True,
                    "include_cover": True,
                    "include_toc": True,
                    "font_family": "함초롬바탕",
                    "orientation": orient,
                },
            )
            assert r_merge.status_code == 200
            m_data = r_merge.json()
            assert m_data["chapter_count"] == 3
            merged_path = Path(m_data["export"]["file_path"])
            assert merged_path.exists()
            if fmt == "hwpx":
                v = validate_hwpx(merged_path)
                assert v.valid is True
                assert v.stats["landscape"] == ("NARROWLY" if orient == "landscape" else "WIDELY")
                parsed_merged = parse_hwpx(merged_path)
                assert "특기시방서" in parsed_merged.markdown
                assert "하자보수 보증기간 2년" in parsed_merged.markdown

            dl = client.get(m_data["download_url"])
            assert dl.status_code == 200
            assert len(dl.content) > 2000

        # Export history check
        hist = client.get("/api/export/history")
        assert hist.status_code == 200
        assert len(hist.json()["exports"]) >= 6

        # SSE folder scan-stream + Sample Spec API check
        r_stream = client.post("/api/workspace/scan-stream?force=false")
        assert r_stream.status_code == 200
        assert "event: done" in r_stream.text

        r_sample = client.get("/api/sample-spec")
        assert r_sample.status_code == 200
        sdata = r_sample.json()
        assert len(sdata["chapters"]) >= 4
        assert len(sdata["official_links"]) >= 3

        r_sample_hwpx = client.post(
            "/api/sample-spec/export",
            json={"format": "hwpx", "orientation": "portrait", "font_family": "맑은 고딕"},
        )
        assert r_sample_hwpx.status_code == 200
        sample_tmp = tmp_path / "sample_out.hwpx"
        sample_tmp.write_bytes(r_sample_hwpx.content)
        assert validate_hwpx(sample_tmp).valid is True

        # Separate Style Template FOLDER linking & isolation from KCS reference index
        style_dir = tmp_path / "style_template_folder"
        style_dir.mkdir()
        (style_dir / "01_샘플시방서.hwpx").write_bytes(r_sample_hwpx.content)
        (style_dir / "02_추가양식.md").write_text(
            "# 제5장 유지관리\n### 1. 일반사항\n(1) 수급인은 준공 후 관수 관리를 하여야 한다.\n### 2. 자재\n### 3. 시공\n",
            encoding="utf-8",
        )

        codes_before = len(client.get("/api/workspace/codes").json()["codes"])
        r_link = client.put(
            "/api/style-template/link",
            json={"folder_path": str(style_dir), "include_subfolders": True, "apply_to_ai": True},
        )
        assert r_link.status_code == 200
        st_data = r_link.json()
        assert st_data["linked"] is True
        assert st_data["file_count"] == 2
        assert st_data["style_profile"]["has_three_part_structure"] is True
        assert st_data["style_profile"]["table_count"] >= 1
        # Linking a style template folder must NOT pollute reference KCS index
        codes_after = len(client.get("/api/workspace/codes").json()["codes"])
        assert codes_after == codes_before

        r_rescan = client.post("/api/style-template/rescan")
        assert r_rescan.status_code == 200
        assert r_rescan.json()["file_count"] == 2

        r_unlink = client.delete("/api/style-template/link")
        assert r_unlink.status_code == 200
        assert r_unlink.json()["linked"] is False

        # NEW Project flow: clears TOC/chapters/project docs while preserving KCS reference index
        r_new = client.post(
            "/api/workspace/new-project",
            json={
                "project_name": "신규 생태공원 조성 조경공사",
                "client": "부산광역시",
                "keep_reference_index": True,
                "keep_style_template": True,
                "reset_cover_design": False,
            },
        )
        assert r_new.status_code == 200
        new_ws = r_new.json()["workspace"]
        assert new_ws["overview"]["project_name"] == "신규 생태공원 조성 조경공사"
        assert new_ws["overview"]["client"] == "부산광역시"
        assert len(new_ws["project_files"]) == 0
        assert len(new_ws["indexed_codes"]) == codes_before  # KCS index preserved!
        assert len(client.get("/api/toc").json()["chapters"]) == 0
        assert client.get("/api/toc").json()["approved"] is False
        assert len(client.get("/api/special-specs").json()["sections"]) == 0
        assert client.get("/api/special-specs").json()["linked"] is False
        assert client.get("/api/cover").json()["main_title"] == "신규 생태공원 조성 조경공사"

    set_db_path(None)
