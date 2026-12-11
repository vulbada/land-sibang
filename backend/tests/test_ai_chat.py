"""Tests for Antigravity-style AI chat folders, SSE messaging, message pinning, and spec-guidance injection."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.database import init_db, set_db_path, update_settings
from app.main import app
from app.services.ai_chat_service import build_chat_guidance_prompt_block


def test_ai_chat_folders_sessions_pinning_and_spec_guidance(tmp_path: Path) -> None:
    set_db_path(tmp_path / "chat_test.db")
    init_db()
    # Keep offline mode deterministic (empty API key)
    update_settings({"auth_mode": "api_key", "api_key": ""})

    with TestClient(app) as client:
        # 1. Seeded default folders exist
        r_tree = client.get("/api/ai-chat/tree")
        assert r_tree.status_code == 200
        tree = r_tree.json()
        assert len(tree["folders"]) == 2
        assert tree["folders"][0]["name"] == "시방서 작성 방향"

        # 2. Create custom folder & rename it
        r_cf = client.post("/api/ai-chat/folders", json={"name": "식재 기준 논의"})
        assert r_cf.status_code == 200
        folder_id = r_cf.json()["id"]

        r_uf = client.put(f"/api/ai-chat/folders/{folder_id}", json={"name": "식재·포장 협의", "collapsed": False})
        assert r_uf.status_code == 200
        assert any(f["name"] == "식재·포장 협의" for f in r_uf.json()["folders"])

        # 3. Create a chat session inside custom folder
        r_cs = client.post(
            "/api/ai-chat/sessions",
            json={"folder_id": folder_id, "title": "새 대화", "include_in_spec": True},
        )
        assert r_cs.status_code == 200
        sid = r_cs.json()["session"]["id"]

        # 4. Send message via SSE stream
        directive = "식재공사 하자보수 기간은 2년으로 명시하고 주 2회 관수를 강조해 주세요."
        r_msg = client.post(
            f"/api/ai-chat/sessions/{sid}/message-stream",
            json={"message": directive, "active_page": "③ 장별 작성/검토"},
        )
        assert r_msg.status_code == 200
        assert "event: user_message" in r_msg.text
        assert "event: done" in r_msg.text

        # Auto-titled from first message & persisted
        r_detail = client.get(f"/api/ai-chat/sessions/{sid}")
        assert r_detail.status_code == 200
        detail = r_detail.json()
        assert len(detail["messages"]) == 2
        assert detail["title"].startswith("식재공사 하자보수")

        # 5. Pin user directive message & verify guidance prompt block
        user_msg_id = detail["messages"][0]["id"]
        r_pin = client.post(f"/api/ai-chat/messages/{user_msg_id}/pin", json={"pinned": True})
        assert r_pin.status_code == 200
        assert r_pin.json()["session"]["messages"][0]["pinned"] is True

        block, labels = build_chat_guidance_prompt_block(target_hint="식재공사")
        assert "하자보수 기간은 2년" in block
        assert "고정(📌) 최우선 지침" in block
        assert len(labels) == 1

        r_prev = client.get("/api/ai-chat/guidance-preview")
        assert r_prev.status_code == 200
        assert r_prev.json()["has_guidance"] is True
        assert "하자보수 기간은 2년" in r_prev.json()["prompt_block"]

        # 6. Turning include_in_spec OFF removes it from guidance prompt block
        r_off = client.put(f"/api/ai-chat/sessions/{sid}", json={"include_in_spec": False})
        assert r_off.status_code == 200
        block_after, labels_after = build_chat_guidance_prompt_block(target_hint="식재공사")
        assert block_after == ""
        assert labels_after == []

    set_db_path(None)


def test_ai_chat_reads_all_four_linked_folders(tmp_path: Path) -> None:
    from app.parsers.indexer import scan_workspace
    from app.services.ai_chat_service import _build_project_context_for_chat
    from app.services.special_spec_service import update_special_spec_config
    from app.services.style_template_service import link_style_template_folder

    set_db_path(tmp_path / "chat_4folder.db")
    init_db()

    ref_dir = tmp_path / "ref"
    proj_dir = tmp_path / "proj"
    style_dir = tmp_path / "style"
    special_dir = tmp_path / "special"
    for d in (ref_dir, proj_dir, style_dir, special_dir):
        d.mkdir()

    (ref_dir / "KCS 34 40 05 식재공통.txt").write_text(
        "KCS 34 40 05 : 2024 식재공통\n1. 일반사항\n소나무 식재 시 근원직경 4배 이상 분뜨기를 적용한다.",
        encoding="utf-8",
    )
    (proj_dir / "잠실공원_옥상녹화_내역.txt").write_text(
        "공사명: 잠실공원 옥상녹화\n주요 식재: 소나무 R15, 배수판 t=30mm, 인공토양 t=300mm",
        encoding="utf-8",
    )
    (style_dir / "완료_양식시방서.md").write_text(
        "# 제1장 총칙\n### 1. 일반사항\n(1) 수급인은 감독자의 승인을 받아야 한다.\n### 2. 자재\n### 3. 시공\n",
        encoding="utf-8",
    )
    (special_dir / "조합놀이대_규격서.txt").write_text(
        "친환경 목재 조합놀이대 KC 안전인증 필수, 하자보수 2년",
        encoding="utf-8",
    )

    update_settings({"reference_dir": str(ref_dir), "project_docs_dir": str(proj_dir)})
    scan_workspace(force=True, refresh_overview=True)
    link_style_template_folder(str(style_dir))
    update_special_spec_config(source_dir=str(special_dir), scan=True)

    ctx = _build_project_context_for_chat("잠실공원 옥상녹화 소나무 조합놀이대 KCS 34 40 05 양식 확인해줘")
    assert "잠실공원_옥상녹화_내역.txt" in ctx
    assert "인공토양 t=300mm" in ctx
    assert "KCS 34 40 05" in ctx
    assert "근원직경 4배" in ctx
    assert "완료_양식시방서.md" in ctx
    assert "조합놀이대_규격서.txt" in ctx
    assert "KC 안전인증" in ctx

    set_db_path(None)


def test_api_models_listing_and_auto_model_resolution(tmp_path: Path) -> None:
    from app.services.ai_client import _resolve_agy_model, list_api_models, resolve_api_model

    set_db_path(tmp_path / "models_test.db")
    init_db()
    update_settings({"api_key": "", "auth_mode": "api_key", "model_name": "auto"})

    # Without API key, fallback catalog returns full modern Gemini lineup (3.x, 2.5, 2.0)
    info = list_api_models(api_key="", force_refresh=True)
    ids = [m["id"] for m in info["models"]]
    assert info["source"] == "fallback"
    assert any(mid.startswith("gemini-3") for mid in ids)
    assert "gemini-2.5-pro" in ids
    assert "gemini-2.5-flash" in ids
    assert "gemini-2.0-flash" in ids

    # Auto selection resolves cleanly for both API key and Antigravity CLI modes
    resolved_api = resolve_api_model("", "auto")
    assert resolved_api.startswith("gemini-")
    assert resolve_api_model("", "gemini-3-pro-preview") == "gemini-3-pro-preview"
    assert _resolve_agy_model("auto") != "auto"
    assert _resolve_agy_model("gemini-3-pro-preview") != "gemini-3-pro-preview"

    with TestClient(app) as client:
        r_caps = client.get("/api/settings/capabilities")
        assert r_caps.status_code == 200
        assert len(r_caps.json()["api_models"]) >= 6

        r_models = client.post("/api/settings/api-models", json={"api_key": "", "force_refresh": True})
        assert r_models.status_code == 200
        assert len(r_models.json()["models"]) >= 6

    set_db_path(None)
