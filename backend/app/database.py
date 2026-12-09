"""SQLite persistence layer with FTS5 indexing and full auto-save support."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from app.config import (
    DB_PATH,
    DEFAULT_PROJECT_DOCS_DIR,
    DEFAULT_REFERENCE_DIR,
    ENV_API_KEY,
    ENV_AUTH_MODE,
    ENV_BASE_YEAR,
    ENV_DEFAULT_FONT,
    ENV_DEFAULT_ORIENTATION,
    ENV_MODEL_NAME,
    ENV_PROJECT_DOCS_DIR,
    ENV_REFERENCE_DIR,
    resolve_folder_path,
)

_DB_PATH_OVERRIDE: Path | None = None


def set_db_path(path: Path | None) -> None:
    """Override DB path (used in tests)."""
    global _DB_PATH_OVERRIDE
    _DB_PATH_OVERRIDE = path


def get_db_path() -> Path:
    return _DB_PATH_OVERRIDE or DB_PATH


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    path = get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS app_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    auth_mode TEXT NOT NULL DEFAULT 'api_key',
    api_key TEXT NOT NULL DEFAULT '',
    model_name TEXT NOT NULL DEFAULT 'gemini-2.5-flash',
    base_year INTEGER NOT NULL DEFAULT 2026,
    default_font TEXT NOT NULL DEFAULT '맑은 고딕',
    page_orientation TEXT NOT NULL DEFAULT 'portrait',
    reference_dir TEXT NOT NULL DEFAULT '',
    project_docs_dir TEXT NOT NULL DEFAULT '',
    include_subfolders INTEGER NOT NULL DEFAULT 1,
    use_com_helper INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_overview (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    project_name TEXT NOT NULL DEFAULT '',
    client TEXT NOT NULL DEFAULT '',
    designer TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    period TEXT NOT NULL DEFAULT '',
    trades_json TEXT NOT NULL DEFAULT '[]',
    planting_json TEXT NOT NULL DEFAULT '[]',
    facilities_json TEXT NOT NULL DEFAULT '[]',
    paving_json TEXT NOT NULL DEFAULT '[]',
    drawings_json TEXT NOT NULL DEFAULT '[]',
    special_notes TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,
    file_path TEXT NOT NULL UNIQUE,
    rel_path TEXT NOT NULL,
    file_name TEXT NOT NULL,
    ext TEXT NOT NULL,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    mtime REAL NOT NULL DEFAULT 0,
    sha256 TEXT NOT NULL DEFAULT '',
    parse_status TEXT NOT NULL DEFAULT 'pending',
    warning_msg TEXT NOT NULL DEFAULT '',
    page_count INTEGER NOT NULL DEFAULT 0,
    extracted_text TEXT NOT NULL DEFAULT '',
    summary_json TEXT NOT NULL DEFAULT '{}',
    needs_vision INTEGER NOT NULL DEFAULT 0,
    vision_analyzed INTEGER NOT NULL DEFAULT 0,
    parsed_at TEXT
);

CREATE TABLE IF NOT EXISTS spec_index (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_file_id INTEGER NOT NULL REFERENCES source_files(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    authority TEXT NOT NULL,
    title TEXT NOT NULL,
    year INTEGER,
    section_heading TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_spec_index_code ON spec_index(code);
CREATE INDEX IF NOT EXISTS idx_spec_index_authority ON spec_index(authority);

CREATE VIRTUAL TABLE IF NOT EXISTS spec_index_fts USING fts5(
    code,
    title,
    section_heading,
    content,
    content='spec_index',
    content_rowid='id'
);

CREATE TABLE IF NOT EXISTS toc_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    approved INTEGER NOT NULL DEFAULT 0,
    approved_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS toc_chapters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chapter_no INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    mapped_codes_json TEXT NOT NULL DEFAULT '[]',
    sort_order INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS toc_sections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chapter_id INTEGER NOT NULL REFERENCES toc_chapters(id) ON DELETE CASCADE,
    section_code TEXT NOT NULL,
    title TEXT NOT NULL,
    items_json TEXT NOT NULL DEFAULT '[]',
    mapped_codes_json TEXT NOT NULL DEFAULT '[]',
    sort_order INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS chapters (
    chapter_id INTEGER PRIMARY KEY REFERENCES toc_chapters(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'pending',
    content_md TEXT NOT NULL DEFAULT '',
    reference_logs_json TEXT NOT NULL DEFAULT '[]',
    guardrail_report_json TEXT NOT NULL DEFAULT '{}',
    approved_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approval_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_type TEXT NOT NULL,
    target_id INTEGER,
    action TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cover_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    template_id TEXT NOT NULL DEFAULT 'official',
    doc_type TEXT NOT NULL DEFAULT '실시설계',
    main_title TEXT NOT NULL DEFAULT '',
    sub_title TEXT NOT NULL DEFAULT '조경공사 시방서',
    client_name TEXT NOT NULL DEFAULT '',
    designer_name TEXT NOT NULL DEFAULT '',
    date_text TEXT NOT NULL DEFAULT '2026. 12.',
    doc_number TEXT NOT NULL DEFAULT '',
    accent_color TEXT NOT NULL DEFAULT '#1E3A5F',
    border_style TEXT NOT NULL DEFAULT 'double',
    font_family TEXT NOT NULL DEFAULT '맑은 고딕',
    title_font_size INTEGER NOT NULL DEFAULT 28,
    text_align TEXT NOT NULL DEFAULT 'center',
    page_orientation TEXT NOT NULL DEFAULT 'portrait',
    client_logo_path TEXT NOT NULL DEFAULT '',
    client_logo_pos TEXT NOT NULL DEFAULT 'bottom-center',
    client_logo_width_mm INTEGER NOT NULL DEFAULT 42,
    designer_logo_path TEXT NOT NULL DEFAULT '',
    designer_logo_pos TEXT NOT NULL DEFAULT 'top-right',
    designer_logo_width_mm INTEGER NOT NULL DEFAULT 36,
    saved_for_merge INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS export_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    export_type TEXT NOT NULL,
    format TEXT NOT NULL,
    orientation TEXT NOT NULL DEFAULT 'portrait',
    font_family TEXT NOT NULL DEFAULT '맑은 고딕',
    file_name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    chapter_id INTEGER,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS style_template (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    folder_path TEXT NOT NULL DEFAULT '',
    include_subfolders INTEGER NOT NULL DEFAULT 1,
    file_path TEXT NOT NULL DEFAULT '',
    file_name TEXT NOT NULL DEFAULT '',
    ext TEXT NOT NULL DEFAULT '',
    parse_status TEXT NOT NULL DEFAULT 'none',
    warning_msg TEXT NOT NULL DEFAULT '',
    extracted_text TEXT NOT NULL DEFAULT '',
    files_json TEXT NOT NULL DEFAULT '[]',
    style_profile_json TEXT NOT NULL DEFAULT '{}',
    apply_to_ai INTEGER NOT NULL DEFAULT 1,
    parsed_at TEXT
);

CREATE TABLE IF NOT EXISTS special_spec_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    chapter_title TEXT NOT NULL DEFAULT '특기시방서',
    source_dir TEXT NOT NULL DEFAULT '',
    include_subfolders INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS special_spec_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_path TEXT NOT NULL UNIQUE,
    rel_path TEXT NOT NULL,
    file_name TEXT NOT NULL,
    ext TEXT NOT NULL,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    mtime REAL NOT NULL DEFAULT 0,
    parse_status TEXT NOT NULL DEFAULT 'pending',
    warning_msg TEXT NOT NULL DEFAULT '',
    extracted_text TEXT NOT NULL DEFAULT '',
    parsed_at TEXT
);

CREATE TABLE IF NOT EXISTS special_spec_sections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    section_no INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    mapped_files_json TEXT NOT NULL DEFAULT '[]',
    sort_order INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    content_md TEXT NOT NULL DEFAULT '',
    reference_logs_json TEXT NOT NULL DEFAULT '[]',
    approved_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_chat_folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    collapsed INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_chat_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    folder_id INTEGER NOT NULL REFERENCES ai_chat_folders(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    include_in_spec INTEGER NOT NULL DEFAULT 1,
    directive_summary TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES ai_chat_sessions(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    pinned INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ai_chat_sessions_folder ON ai_chat_sessions(folder_id);
CREATE INDEX IF NOT EXISTS idx_ai_chat_messages_session ON ai_chat_messages(session_id);
"""


def init_db() -> None:
    """Initialize SQLite schema and ensure singleton rows exist."""
    ts = now_iso()
    with get_db() as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.executescript(SCHEMA_SQL)
        # Run online schema migrations BEFORE seeding singleton rows so existing DBs upgrade cleanly
        settings_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(app_settings)").fetchall()
        }
        if "auth_mode" not in settings_cols:
            conn.execute("ALTER TABLE app_settings ADD COLUMN auth_mode TEXT NOT NULL DEFAULT 'api_key'")
        existing_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(style_template)").fetchall()
        }
        if "folder_path" not in existing_cols:
            conn.execute("ALTER TABLE style_template ADD COLUMN folder_path TEXT NOT NULL DEFAULT ''")
        if "include_subfolders" not in existing_cols:
            conn.execute("ALTER TABLE style_template ADD COLUMN include_subfolders INTEGER NOT NULL DEFAULT 1")
        if "files_json" not in existing_cols:
            conn.execute("ALTER TABLE style_template ADD COLUMN files_json TEXT NOT NULL DEFAULT '[]'")

        conn.execute(
            """
            INSERT OR IGNORE INTO app_settings
            (id, auth_mode, api_key, model_name, base_year, default_font, page_orientation,
             reference_dir, project_docs_dir, include_subfolders, use_com_helper, updated_at)
            VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, ?)
            """,
            (
                ENV_AUTH_MODE,
                ENV_API_KEY,
                ENV_MODEL_NAME,
                ENV_BASE_YEAR,
                ENV_DEFAULT_FONT,
                ENV_DEFAULT_ORIENTATION,
                ENV_REFERENCE_DIR,
                ENV_PROJECT_DOCS_DIR,
                ts,
            ),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO project_overview (id, updated_at)
            VALUES (1, ?)
            """,
            (ts,),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO toc_state (id, approved, updated_at)
            VALUES (1, 0, ?)
            """,
            (ts,),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO cover_config (id, font_family, page_orientation, updated_at)
            VALUES (1, ?, ?, ?)
            """,
            (ENV_DEFAULT_FONT, ENV_DEFAULT_ORIENTATION, ts),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO style_template (id, apply_to_ai)
            VALUES (1, 1)
            """
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO special_spec_state (id, chapter_title, source_dir, include_subfolders, updated_at)
            VALUES (1, '특기시방서', '', 1, ?)
            """,
            (ts,),
        )
        # Seed default AI chat folders once so the Antigravity-style chat sidebar is ready immediately
        folder_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM ai_chat_folders").fetchone()["cnt"]
        if folder_cnt == 0:
            cur1 = conn.execute(
                """
                INSERT INTO ai_chat_folders (name, collapsed, sort_order, created_at, updated_at)
                VALUES ('시방서 작성 방향', 0, 1, ?, ?)
                """,
                (ts, ts),
            )
            f1_id = cur1.lastrowid
            conn.execute(
                """
                INSERT INTO ai_chat_folders (name, collapsed, sort_order, created_at, updated_at)
                VALUES ('공종별 질의 · 수정', 0, 2, ?, ?)
                """,
                (ts, ts),
            )
            conn.execute(
                """
                INSERT INTO ai_chat_sessions (folder_id, title, include_in_spec, directive_summary, sort_order, created_at, updated_at)
                VALUES (?, '전체 작성 방향 협의', 1, '', 1, ?, ?)
                """,
                (f1_id, ts, ts),
            )


def rebuild_spec_fts(conn: sqlite3.Connection) -> None:
    """Rebuild FTS5 index from spec_index table."""
    conn.execute("INSERT INTO spec_index_fts(spec_index_fts) VALUES('rebuild');")


def get_settings() -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM app_settings WHERE id = 1").fetchone()
        data = dict(row) if row else {}
    raw_ref = (data.get("reference_dir") or "").strip()
    raw_proj = (data.get("project_docs_dir") or "").strip()
    effective_ref = (
        str(resolve_folder_path(raw_ref, DEFAULT_REFERENCE_DIR))
        if raw_ref
        else (str(DEFAULT_REFERENCE_DIR) if DEFAULT_REFERENCE_DIR.exists() else "")
    )
    effective_proj = (
        str(resolve_folder_path(raw_proj, DEFAULT_PROJECT_DOCS_DIR))
        if raw_proj
        else (str(DEFAULT_PROJECT_DOCS_DIR) if DEFAULT_PROJECT_DOCS_DIR.exists() else "")
    )
    effective_api_key = (data.get("api_key") or "").strip() or ENV_API_KEY
    auth_mode = (data.get("auth_mode") or ENV_AUTH_MODE or "api_key").strip()
    if auth_mode not in ("api_key", "agy_cli", "gemini_cli"):
        auth_mode = "api_key"
    return {
        "auth_mode": auth_mode,
        "api_key": effective_api_key,
        "has_api_key": bool(effective_api_key),
        "model_name": data.get("model_name") or ENV_MODEL_NAME,
        "base_year": int(data.get("base_year") or ENV_BASE_YEAR),
        "default_font": data.get("default_font") or ENV_DEFAULT_FONT,
        "page_orientation": data.get("page_orientation") or ENV_DEFAULT_ORIENTATION,
        "reference_dir": raw_ref,
        "effective_reference_dir": effective_ref,
        "default_reference_dir": str(DEFAULT_REFERENCE_DIR) if DEFAULT_REFERENCE_DIR.exists() else "",
        "project_docs_dir": raw_proj,
        "effective_project_docs_dir": effective_proj,
        "default_project_docs_dir": str(DEFAULT_PROJECT_DOCS_DIR) if DEFAULT_PROJECT_DOCS_DIR.exists() else "",
        "include_subfolders": bool(data.get("include_subfolders", 1)),
        "use_com_helper": bool(data.get("use_com_helper", 0)),
        "updated_at": data.get("updated_at") or "",
    }


def update_settings(updates: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "auth_mode",
        "api_key",
        "model_name",
        "base_year",
        "default_font",
        "page_orientation",
        "reference_dir",
        "project_docs_dir",
        "include_subfolders",
        "use_com_helper",
    }
    filtered = {k: v for k, v in updates.items() if k in allowed and v is not None}
    if "include_subfolders" in filtered:
        filtered["include_subfolders"] = 1 if filtered["include_subfolders"] else 0
    if "use_com_helper" in filtered:
        filtered["use_com_helper"] = 1 if filtered["use_com_helper"] else 0
    if filtered:
        filtered["updated_at"] = now_iso()
        cols = ", ".join(f"{k} = ?" for k in filtered.keys())
        vals = list(filtered.values())
        with get_db() as conn:
            conn.execute(f"UPDATE app_settings SET {cols} WHERE id = 1", vals)
    return get_settings()


def get_project_overview() -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM project_overview WHERE id = 1").fetchone()
        data = dict(row) if row else {}
    return {
        "project_name": data.get("project_name", ""),
        "client": data.get("client", ""),
        "designer": data.get("designer", ""),
        "location": data.get("location", ""),
        "period": data.get("period", ""),
        "trades": json.loads(data.get("trades_json") or "[]"),
        "planting": json.loads(data.get("planting_json") or "[]"),
        "facilities": json.loads(data.get("facilities_json") or "[]"),
        "paving": json.loads(data.get("paving_json") or "[]"),
        "drawings": json.loads(data.get("drawings_json") or "[]"),
        "special_notes": data.get("special_notes", ""),
        "updated_at": data.get("updated_at", ""),
    }


def save_project_overview(payload: dict[str, Any]) -> dict[str, Any]:
    current = get_project_overview()
    merged = {**current, **{k: v for k, v in payload.items() if v is not None}}
    ts = now_iso()
    with get_db() as conn:
        conn.execute(
            """
            UPDATE project_overview SET
                project_name = ?,
                client = ?,
                designer = ?,
                location = ?,
                period = ?,
                trades_json = ?,
                planting_json = ?,
                facilities_json = ?,
                paving_json = ?,
                drawings_json = ?,
                special_notes = ?,
                updated_at = ?
            WHERE id = 1
            """,
            (
                merged["project_name"],
                merged["client"],
                merged["designer"],
                merged["location"],
                merged["period"],
                json.dumps(merged["trades"], ensure_ascii=False),
                json.dumps(merged["planting"], ensure_ascii=False),
                json.dumps(merged["facilities"], ensure_ascii=False),
                json.dumps(merged["paving"], ensure_ascii=False),
                json.dumps(merged["drawings"], ensure_ascii=False),
                merged["special_notes"],
                ts,
            ),
        )
        # Also auto-seed cover fields if they are still blank
        cover = conn.execute("SELECT main_title, client_name, designer_name FROM cover_config WHERE id = 1").fetchone()
        if cover:
            new_title = cover["main_title"] or merged["project_name"]
            new_client = cover["client_name"] or merged["client"]
            new_designer = cover["designer_name"] or merged["designer"]
            conn.execute(
                "UPDATE cover_config SET main_title=?, client_name=?, designer_name=? WHERE id=1",
                (new_title, new_client, new_designer),
            )
    return get_project_overview()


def record_history(target_type: str, target_id: int | None, action: str, note: str = "") -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO approval_history (target_type, target_id, action, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (target_type, target_id, action, note, now_iso()),
        )


def get_cover_config() -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM cover_config WHERE id = 1").fetchone()
        data = dict(row) if row else {}
    data["saved_for_merge"] = bool(data.get("saved_for_merge", 0))
    return data


def save_cover_config(updates: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "template_id",
        "doc_type",
        "main_title",
        "sub_title",
        "client_name",
        "designer_name",
        "date_text",
        "doc_number",
        "accent_color",
        "border_style",
        "font_family",
        "title_font_size",
        "text_align",
        "page_orientation",
        "client_logo_path",
        "client_logo_pos",
        "client_logo_width_mm",
        "designer_logo_path",
        "designer_logo_pos",
        "designer_logo_width_mm",
        "saved_for_merge",
    }
    filtered = {k: v for k, v in updates.items() if k in allowed and v is not None}
    if "saved_for_merge" in filtered:
        filtered["saved_for_merge"] = 1 if filtered["saved_for_merge"] else 0
    if filtered:
        filtered["updated_at"] = now_iso()
        cols = ", ".join(f"{k} = ?" for k in filtered.keys())
        vals = list(filtered.values())
        with get_db() as conn:
            conn.execute(f"UPDATE cover_config SET {cols} WHERE id = 1", vals)
    return get_cover_config()


def record_export(
    export_type: str,
    fmt: str,
    orientation: str,
    font_family: str,
    file_path: Path,
    chapter_id: int | None = None,
) -> dict[str, Any]:
    ts = now_iso()
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO export_history
            (export_type, format, orientation, font_family, file_name, file_path, chapter_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (export_type, fmt, orientation, font_family, file_path.name, str(file_path), chapter_id, ts),
        )
        row = conn.execute("SELECT * FROM export_history WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)
