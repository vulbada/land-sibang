export type Orientation = 'portrait' | 'landscape'
export type FontFamily = '맑은 고딕' | '함초롬바탕'

export interface FolderConfigState {
  reference_dir: string
  effective_reference_dir: string
  reference_exists: boolean
  default_reference_dir: string
  project_docs_dir: string
  effective_project_docs_dir: string
  project_docs_exists: boolean
  default_project_docs_dir: string
  include_subfolders: boolean
}

export interface SourceFileItem {
  id: number
  category: 'reference' | 'project'
  file_path: string
  rel_path: string
  file_name: string
  ext: string
  size_bytes: number
  parse_status: 'parsed' | 'warning' | 'error' | 'pending'
  warning_msg: string
  page_count: number
  summary: Record<string, unknown>
  needs_vision: boolean
  vision_analyzed: boolean
  parsed_at: string | null
  text_length: number
}

export interface IndexedSpecCode {
  code: string
  authority: string
  title: string
  year: number | null
  chunk_count: number
  source_files: string[]
}

export interface ProjectOverview {
  project_name: string
  client: string
  designer: string
  location: string
  period: string
  trades: string[]
  planting: string[]
  facilities: string[]
  paving: string[]
  drawings: string[]
  special_notes: string
  updated_at?: string
}

export interface WorkspaceState {
  folders: FolderConfigState
  reference_files: SourceFileItem[]
  project_files: SourceFileItem[]
  indexed_codes: IndexedSpecCode[]
  overview: ProjectOverview
}

export interface TocSection {
  id?: number
  chapter_id?: number
  section_code: string
  title: string
  items: string[]
  mapped_codes: string[]
  sort_order: number
}

export interface TocChapter {
  id?: number
  chapter_no: number
  title: string
  description: string
  mapped_codes: string[]
  sort_order: number
  chapter_status?: 'pending' | 'generating' | 'draft' | 'approved'
  content_length?: number
  sections: TocSection[]
}

export interface TocState {
  approved: boolean
  approved_at: string | null
  updated_at: string | null
  chapters: TocChapter[]
}

export interface GuardrailReport {
  cited_codes?: string[]
  invalid_codes?: string[]
  valid_codes_only?: boolean
  outdated_refs_detected?: { code: string; year: number }[]
  annotations_found?: string[]
  has_standard_sections?: boolean
  section_flags?: Record<string, boolean>
  has_hierarchy_numbering?: boolean
  base_year?: number
}

export interface ReferenceLogItem {
  type: string
  code?: string
  authority?: string
  year?: number | null
  file?: string
  message: string
}

export interface ChapterItem {
  id: number
  chapter_no: number
  title: string
  description: string
  mapped_codes: string[]
  status: 'pending' | 'generating' | 'draft' | 'approved'
  content_length?: number
  content_preview?: string
  content_md?: string
  reference_logs: ReferenceLogItem[]
  guardrail_report: GuardrailReport
  approved_at: string | null
  updated_at: string | null
  sections: {
    id: number
    section_code: string
    title: string
    items: string[]
    mapped_codes: string[]
  }[]
}

export interface CoverConfig {
  template_id: 'official' | 'modern' | 'eco'
  doc_type: string
  main_title: string
  sub_title: string
  client_name: string
  designer_name: string
  date_text: string
  doc_number: string
  accent_color: string
  border_style: 'double' | 'solid' | 'thin' | 'none'
  font_family: FontFamily
  title_font_size: number
  text_align: 'center' | 'left'
  page_orientation: Orientation
  client_logo_path: string
  client_logo_url?: string
  client_logo_pos: 'top-left' | 'top-center' | 'top-right' | 'bottom-left' | 'bottom-center' | 'bottom-right'
  client_logo_width_mm: number
  designer_logo_path: string
  designer_logo_url?: string
  designer_logo_pos: 'top-left' | 'top-center' | 'top-right' | 'bottom-left' | 'bottom-center' | 'bottom-right'
  designer_logo_width_mm: number
  saved_for_merge: boolean
  updated_at?: string
}

export type AiAuthMode = 'api_key' | 'agy_cli' | 'gemini_cli'

export interface AppSettings {
  auth_mode: AiAuthMode
  api_key: string
  api_key_masked?: string
  has_api_key: boolean
  model_name: string
  base_year: number
  default_font: FontFamily
  page_orientation: Orientation
  reference_dir: string
  effective_reference_dir: string
  default_reference_dir: string
  project_docs_dir: string
  effective_project_docs_dir: string
  default_project_docs_dir: string
  include_subfolders: boolean
  use_com_helper: boolean
  updated_at: string
}

export interface ExportRecord {
  id: number
  export_type: 'chapter' | 'cover' | 'final'
  format: 'hwpx' | 'docx' | 'pdf' | 'png'
  orientation: Orientation
  font_family: FontFamily
  file_name: string
  file_path: string
  chapter_id: number | null
  created_at: string
  exists?: boolean
  size_bytes?: number
  download_url?: string
}

export interface DirListing {
  current_path: string
  parent_path: string
  quick_links: { name: string; path: string }[]
  directories: { name: string; path: string }[]
  file_count: number
}

export interface StyleTemplateFileItem {
  file_name: string
  rel_path: string
  file_path: string
  ext: string
  size_bytes: number
  parse_status: string
  warning_msg: string
  text_length: number
  preview: string
}

export interface StyleProfile {
  file_count?: number
  char_count?: number
  line_count?: number
  chapter_headings?: string[]
  section_headings?: string[]
  numbering_detected?: string[]
  has_three_part_structure?: boolean
  table_count?: number
  sample_table_headers?: string[]
  tone_summary?: string
  style_excerpt?: string
}

export interface StyleTemplateState {
  linked: boolean
  exists: boolean
  folder_path: string
  folder_name: string
  include_subfolders: boolean
  parse_status: 'none' | 'parsed' | 'warning' | 'empty' | 'error'
  warning_msg: string
  files: StyleTemplateFileItem[]
  file_count: number
  extracted_preview: string
  style_profile: StyleProfile
  apply_to_ai: boolean
  parsed_at: string | null
  default_template_dir: string
}

export interface SpecialSourceFile {
  id: number
  file_path: string
  rel_path: string
  file_name: string
  ext: string
  size_bytes: number
  parse_status: 'parsed' | 'warning' | 'error' | 'pending'
  warning_msg: string
  parsed_at: string | null
  text_length: number
}

export interface SpecialSectionItem {
  id: number
  section_no: number
  chapter_title?: string
  title: string
  description: string
  mapped_files: string[]
  sort_order: number
  status: 'pending' | 'generating' | 'draft' | 'approved'
  content_length?: number
  content_preview?: string
  content_md?: string
  reference_logs: ReferenceLogItem[]
  approved_at: string | null
  updated_at: string | null
}

export interface SpecialSpecState {
  chapter_title: string
  linked: boolean
  exists: boolean
  source_dir: string
  source_dir_name: string
  default_source_dir: string
  include_subfolders: boolean
  files: SpecialSourceFile[]
  sections: SpecialSectionItem[]
}

export interface AiChatMessage {
  id: number
  session_id: number
  role: 'user' | 'assistant'
  content: string
  pinned: boolean
  created_at: string
}

export interface AiChatSessionSummary {
  id: number
  folder_id: number
  title: string
  include_in_spec: boolean
  directive_summary: string
  sort_order: number
  message_count: number
  pinned_count: number
  last_message_preview: string
  created_at: string
  updated_at: string
}

export interface AiChatSessionDetail {
  id: number
  folder_id: number
  folder_name: string
  title: string
  include_in_spec: boolean
  directive_summary: string
  created_at: string
  updated_at: string
  messages: AiChatMessage[]
}

export interface AiChatFolder {
  id: number
  name: string
  collapsed: boolean
  sort_order: number
  created_at: string
  updated_at: string
  sessions: AiChatSessionSummary[]
}

export interface AiChatTree {
  folders: AiChatFolder[]
  active_guidance_sessions: number
  total_pinned_directives: number
}
