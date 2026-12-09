"""Pydantic v2 request and response schemas."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class SettingsUpdate(BaseModel):
    auth_mode: Literal["api_key", "agy_cli", "gemini_cli"] | None = None
    api_key: str | None = None
    model_name: str | None = None
    base_year: int | None = Field(default=None, ge=1990, le=2100)
    default_font: Literal["맑은 고딕", "함초롬바탕"] | None = None
    page_orientation: Literal["portrait", "landscape"] | None = None
    reference_dir: str | None = None
    project_docs_dir: str | None = None
    include_subfolders: bool | None = None
    use_com_helper: bool | None = None


class FolderConfigUpdate(BaseModel):
    reference_dir: str | None = None
    project_docs_dir: str | None = None
    include_subfolders: bool | None = None


class BrowseFolderRequest(BaseModel):
    target: Literal["reference", "project"]
    initial_dir: str | None = None


class ProjectOverviewUpdate(BaseModel):
    project_name: str | None = None
    client: str | None = None
    designer: str | None = None
    location: str | None = None
    period: str | None = None
    trades: list[str] | None = None
    planting: list[str] | None = None
    facilities: list[str] | None = None
    paving: list[str] | None = None
    drawings: list[str] | None = None
    special_notes: str | None = None


class NewProjectRequest(BaseModel):
    project_name: str = ""
    client: str = ""
    project_docs_dir: str | None = None
    keep_reference_index: bool = True
    keep_style_template: bool = True
    reset_cover_design: bool = False


class TocSectionIn(BaseModel):
    id: int | None = None
    section_code: str
    title: str
    items: list[str] = Field(default_factory=list)
    mapped_codes: list[str] = Field(default_factory=list)
    sort_order: int = 0


class TocChapterIn(BaseModel):
    id: int | None = None
    chapter_no: int
    title: str
    description: str = ""
    mapped_codes: list[str] = Field(default_factory=list)
    sort_order: int = 0
    sections: list[TocSectionIn] = Field(default_factory=list)


class TocSaveRequest(BaseModel):
    chapters: list[TocChapterIn]


class TocApproveRequest(BaseModel):
    approved: bool
    note: str = ""


class ChapterUpdateRequest(BaseModel):
    content_md: str


class ChapterApproveRequest(BaseModel):
    approved: bool = True
    note: str = ""


class ChapterReviseRequest(BaseModel):
    instruction: str = Field(..., min_length=2)


class CoverConfigUpdate(BaseModel):
    template_id: Literal["official", "modern", "eco"] | None = None
    doc_type: str | None = None
    main_title: str | None = None
    sub_title: str | None = None
    client_name: str | None = None
    designer_name: str | None = None
    date_text: str | None = None
    doc_number: str | None = None
    accent_color: str | None = None
    border_style: Literal["double", "solid", "thin", "none"] | None = None
    font_family: Literal["맑은 고딕", "함초롬바탕"] | None = None
    title_font_size: int | None = Field(default=None, ge=16, le=48)
    text_align: Literal["center", "left"] | None = None
    page_orientation: Literal["portrait", "landscape"] | None = None
    client_logo_path: str | None = None
    client_logo_pos: Literal[
        "top-left", "top-center", "top-right", "bottom-left", "bottom-center", "bottom-right"
    ] | None = None
    client_logo_width_mm: int | None = Field(default=None, ge=15, le=120)
    designer_logo_path: str | None = None
    designer_logo_pos: Literal[
        "top-left", "top-center", "top-right", "bottom-left", "bottom-center", "bottom-right"
    ] | None = None
    designer_logo_width_mm: int | None = Field(default=None, ge=15, le=120)
    saved_for_merge: bool | None = None


class ChapterExportRequest(BaseModel):
    format: Literal["hwpx", "docx", "pdf"] = "hwpx"
    font_family: Literal["맑은 고딕", "함초롬바탕"] | None = None
    orientation: Literal["portrait", "landscape"] | None = None


class CoverExportRequest(BaseModel):
    format: Literal["hwpx", "docx", "pdf", "png"] = "hwpx"
    orientation: Literal["portrait", "landscape"] | None = None


class FinalMergeRequest(BaseModel):
    format: Literal["hwpx", "docx", "pdf"] = "hwpx"
    chapter_ids: list[int] | None = None
    include_special_specs: bool = True
    special_section_ids: list[int] | None = None
    include_cover: bool = True
    include_toc: bool = True
    font_family: Literal["맑은 고딕", "함초롬바탕"] | None = None
    orientation: Literal["portrait", "landscape"] | None = None
    output_name: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)
