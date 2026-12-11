import type {
  AiChatSessionDetail,
  AiChatTree,
  AppSettings,
  ChapterItem,
  CoverConfig,
  DirListing,
  ExportRecord,
  FontFamily,
  Orientation,
  ProjectOverview,
  SpecialSectionItem,
  SpecialSpecState,
  StyleTemplateState,
  TocChapter,
  TocState,
  WorkspaceState,
} from '../types'

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: init?.body instanceof FormData ? undefined : { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    let msg = `요청 실패 (${res.status})`
    try {
      const data = await res.json()
      if (data?.detail) msg = String(data.detail)
    } catch {
      // ignore
    }
    throw new Error(msg)
  }
  return res.json() as Promise<T>
}

export const api = {
  // Workspace & Custom Folders
  getWorkspace: () => req<WorkspaceState>('/api/workspace/state'),
  scanWorkspace: (force = false) =>
    req<WorkspaceState>(`/api/workspace/scan?force=${force}&refresh_overview=true`, { method: 'POST' }),
  updateFolders: (payload: { reference_dir?: string; project_docs_dir?: string; include_subfolders?: boolean }) =>
    req<WorkspaceState>('/api/workspace/folders', { method: 'PUT', body: JSON.stringify(payload) }),
  resetFolders: (target: 'all' | 'reference' | 'project' = 'all') =>
    req<WorkspaceState>(`/api/workspace/folders/reset?target=${target}`, { method: 'POST' }),
  browseFolderNative: (target: 'reference' | 'project', initial_dir?: string) =>
    req<{ cancelled: boolean; path: string }>('/api/workspace/browse-folder', {
      method: 'POST',
      body: JSON.stringify({ target, initial_dir }),
    }),
  listDirs: (path = '') => req<DirListing>(`/api/workspace/list-dirs?path=${encodeURIComponent(path)}`),
  previewFile: (fileId: number) =>
    req<{ id: number; file_name: string; rel_path: string; ext: string; extracted_text: string; warning_msg: string }>(
      `/api/workspace/files/${fileId}/preview`
    ),
  runVisionPdf: (fileId: number) =>
    req<{ file_id: number; vision_text: string; workspace: WorkspaceState }>(
      `/api/workspace/files/${fileId}/vision`,
      { method: 'POST' }
    ),
  updateOverview: (overview: Partial<ProjectOverview>) =>
    req<ProjectOverview>('/api/workspace/overview', { method: 'PUT', body: JSON.stringify(overview) }),
  newProject: (payload: {
    project_name?: string
    client?: string
    project_docs_dir?: string | null
    keep_reference_index: boolean
    keep_style_template: boolean
    reset_cover_design: boolean
  }) =>
    req<{ ok: boolean; workspace: WorkspaceState }>('/api/workspace/new-project', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // TOC
  getToc: () => req<TocState>('/api/toc'),
  generateToc: (useAi = true) => req<TocState>(`/api/toc/generate?use_ai=${useAi}`, { method: 'POST' }),
  saveToc: (chapters: TocChapter[]) =>
    req<TocState>('/api/toc', { method: 'PUT', body: JSON.stringify({ chapters }) }),
  approveToc: (approved: boolean, note = '') =>
    req<TocState>('/api/toc/approve', { method: 'POST', body: JSON.stringify({ approved, note }) }),

  // Chapters
  listChapters: () => req<{ chapters: ChapterItem[] }>('/api/chapters'),
  getChapter: (id: number) => req<ChapterItem>(`/api/chapters/${id}`),
  saveChapter: (id: number, content_md: string) =>
    req<ChapterItem>(`/api/chapters/${id}`, { method: 'PUT', body: JSON.stringify({ content_md }) }),
  approveChapter: (id: number, approved = true, note = '') =>
    req<ChapterItem>(`/api/chapters/${id}/approve`, { method: 'POST', body: JSON.stringify({ approved, note }) }),

  // Cover
  getCover: () => req<CoverConfig>('/api/cover'),
  saveCover: (cfg: Partial<CoverConfig>) =>
    req<CoverConfig>('/api/cover', { method: 'PUT', body: JSON.stringify(cfg) }),
  uploadCoverLogo: (role: 'client' | 'designer', file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return req<CoverConfig>(`/api/cover/logo?role=${role}`, { method: 'POST', body: fd })
  },
  deleteCoverLogo: (role: 'client' | 'designer') =>
    req<CoverConfig>(`/api/cover/logo?role=${role}`, { method: 'DELETE' }),
  exportCover: (format: 'hwpx' | 'docx' | 'pdf' | 'png', orientation?: Orientation) =>
    req<{ export: ExportRecord; download_url: string }>('/api/cover/export', {
      method: 'POST',
      body: JSON.stringify({ format, orientation }),
    }),

  // Export & Merge
  exportChapter: (
    chapterId: number,
    format: 'hwpx' | 'docx' | 'pdf',
    font_family?: FontFamily,
    orientation?: Orientation
  ) =>
    req<{ export: ExportRecord; download_url: string; validation?: { valid: boolean; errors: string[] } }>(
      `/api/export/chapter/${chapterId}`,
      { method: 'POST', body: JSON.stringify({ format, font_family, orientation }) }
    ),
  mergeFinal: (payload: {
    format: 'hwpx' | 'docx' | 'pdf'
    chapter_ids?: number[]
    include_special_specs?: boolean
    special_section_ids?: number[]
    include_cover: boolean
    include_toc: boolean
    font_family?: FontFamily
    orientation?: Orientation
    output_name?: string
  }) =>
    req<{ export: ExportRecord; download_url: string; chapter_count: number; validation?: { valid: boolean } }>(
      '/api/export/merge',
      { method: 'POST', body: JSON.stringify(payload) }
    ),
  getExportHistory: () => req<{ exports: ExportRecord[] }>('/api/export/history'),
  comConvert: (exportId: number, targetFmt = 'HWPX') =>
    req<{ export: ExportRecord; download_url: string }>(`/api/export/com-convert/${exportId}?target_fmt=${targetFmt}`, {
      method: 'POST',
    }),

  // Style Template Folder (별도 분리 양식 시방서 폴더)
  getStyleTemplate: () => req<StyleTemplateState>('/api/style-template'),
  linkStyleTemplateFolder: (folder_path: string, include_subfolders?: boolean, apply_to_ai = true) =>
    req<StyleTemplateState>('/api/style-template/link', {
      method: 'PUT',
      body: JSON.stringify({ folder_path, include_subfolders, apply_to_ai }),
    }),
  rescanStyleTemplate: () => req<StyleTemplateState>('/api/style-template/rescan', { method: 'POST' }),
  unlinkStyleTemplate: () => req<StyleTemplateState>('/api/style-template/link', { method: 'DELETE' }),
  updateStyleTemplateOptions: (payload: { apply_to_ai?: boolean; include_subfolders?: boolean }) =>
    req<StyleTemplateState>('/api/style-template/options', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  uploadStyleTemplate: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return req<StyleTemplateState>('/api/style-template/upload', { method: 'POST', body: fd })
  },
  browseStyleTemplateFolder: (initial_dir?: string) =>
    req<{ cancelled: boolean; path: string }>('/api/style-template/browse-folder', {
      method: 'POST',
      body: JSON.stringify({ initial_dir }),
    }),

  // Special Specifications (특기 시방서 작성 & '특기 시방 원문자료' 폴더 링크)
  getSpecialSpecs: () => req<SpecialSpecState>('/api/special-specs'),
  updateSpecialConfig: (payload: {
    chapter_title?: string
    source_dir?: string
    include_subfolders?: boolean
    scan?: boolean
  }) =>
    req<SpecialSpecState>('/api/special-specs/config', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  scanSpecialFolder: (force = false) =>
    req<SpecialSpecState>(`/api/special-specs/scan?force=${force}`, { method: 'POST' }),
  browseSpecialFolder: (initial_dir?: string) =>
    req<{ cancelled: boolean; path: string }>('/api/special-specs/browse-folder', {
      method: 'POST',
      body: JSON.stringify({ initial_dir }),
    }),
  previewSpecialFile: (fileId: number) =>
    req<{
      id: number
      file_name: string
      rel_path: string
      ext: string
      parse_status: string
      warning_msg: string
      extracted_text: string
    }>(`/api/special-specs/files/${fileId}/preview`),
  suggestSpecialSections: () =>
    req<SpecialSpecState>('/api/special-specs/sections/suggest', { method: 'POST' }),
  createSpecialSection: (payload: { title: string; description?: string; mapped_files?: string[] }) =>
    req<SpecialSectionItem>('/api/special-specs/sections', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateSpecialSectionMeta: (
    sectionId: number,
    payload: { title?: string; description?: string; mapped_files?: string[] }
  ) =>
    req<SpecialSectionItem>(`/api/special-specs/sections/${sectionId}/meta`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteSpecialSection: (sectionId: number) =>
    req<SpecialSpecState>(`/api/special-specs/sections/${sectionId}`, { method: 'DELETE' }),
  reorderSpecialSections: (ordered_ids: number[]) =>
    req<SpecialSpecState>('/api/special-specs/sections/reorder', {
      method: 'POST',
      body: JSON.stringify({ ordered_ids }),
    }),
  getSpecialSection: (sectionId: number) =>
    req<SpecialSectionItem>(`/api/special-specs/sections/${sectionId}`),
  saveSpecialSection: (sectionId: number, content_md: string) =>
    req<SpecialSectionItem>(`/api/special-specs/sections/${sectionId}`, {
      method: 'PUT',
      body: JSON.stringify({ content_md }),
    }),
  approveSpecialSection: (sectionId: number, approved = true, note = '') =>
    req<SpecialSectionItem>(`/api/special-specs/sections/${sectionId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ approved, note }),
    }),
  exportSpecialSection: (
    sectionId: number,
    format: 'hwpx' | 'docx' | 'pdf',
    font_family?: FontFamily,
    orientation?: Orientation
  ) =>
    req<{ export: ExportRecord; download_url: string; validation?: { valid: boolean; errors: string[] } }>(
      `/api/special-specs/sections/${sectionId}/export`,
      { method: 'POST', body: JSON.stringify({ format, font_family, orientation }) }
    ),
  exportSpecialAll: (
    format: 'hwpx' | 'docx' | 'pdf',
    font_family?: FontFamily,
    orientation?: Orientation,
    section_ids?: number[]
  ) =>
    req<{
      export: ExportRecord
      download_url: string
      section_count: number
      validation?: { valid: boolean; errors: string[] }
    }>('/api/special-specs/export-all', {
      method: 'POST',
      body: JSON.stringify({ format, font_family, orientation, section_ids }),
    }),

  // Settings
  getSettings: () => req<AppSettings>('/api/settings'),
  saveSettings: (payload: Partial<AppSettings>) =>
    req<AppSettings>('/api/settings', { method: 'PUT', body: JSON.stringify(payload) }),
  testGemini: (payload: { auth_mode?: 'api_key' | 'agy_cli' | 'gemini_cli'; api_key?: string; model_name?: string }) =>
    req<{
      ok: boolean
      model: string
      resolved_model?: string
      available_models?: { id: string; label: string; description?: string }[]
      message: string
    }>('/api/settings/test-gemini', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listApiModels: (payload?: { api_key?: string; force_refresh?: boolean }) =>
    req<{
      models: { id: string; label: string; description?: string }[]
      source: 'live' | 'fallback'
      error: string
    }>('/api/settings/api-models', {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    }),
  launchCliLogin: (mode: 'agy_cli' | 'gemini_cli' = 'agy_cli') =>
    req<{ ok: boolean; message: string }>('/api/settings/cli-login', {
      method: 'POST',
      body: JSON.stringify({ mode }),
    }),
  getCapabilities: () =>
    req<{
      hwpx_native_engine: boolean
      docx_engine: boolean
      pdf_playwright_engine: boolean
      hancom_com: { available: boolean; reason: string; has_pyhwpx?: boolean; has_hancom_office?: boolean }
      cli_engines?: {
        agy_cli: {
          installed: boolean
          path: string
          models: { id: string; label: string }[]
          recommended: boolean
          note: string
        }
        gemini_cli: {
          installed: boolean
          path: string
          recommended: boolean
          note: string
        }
      }
      api_models?: { id: string; label: string; description?: string }[]
      api_models_source?: 'live' | 'fallback'
      fonts: FontFamily[]
      orientations: Orientation[]
      recommended_models: string[]
    }>('/api/settings/capabilities'),

  // AI Chat (Antigravity foldered sidebar + Google Flow right panel)
  getChatTree: () => req<AiChatTree>('/api/ai-chat/tree'),
  getChatGuidancePreview: () =>
    req<{ has_guidance: boolean; included_sessions: string[]; prompt_block: string }>('/api/ai-chat/guidance-preview'),
  createChatFolder: (name: string) =>
    req<{ id: number; tree: AiChatTree }>('/api/ai-chat/folders', {
      method: 'POST',
      body: JSON.stringify({ name }),
    }),
  updateChatFolder: (folderId: number, payload: { name?: string; collapsed?: boolean }) =>
    req<AiChatTree>(`/api/ai-chat/folders/${folderId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteChatFolder: (folderId: number) =>
    req<AiChatTree>(`/api/ai-chat/folders/${folderId}`, { method: 'DELETE' }),
  createChatSession: (payload: { folder_id?: number; title?: string; include_in_spec?: boolean }) =>
    req<{ session: AiChatSessionDetail; tree: AiChatTree }>('/api/ai-chat/sessions', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getChatSession: (sessionId: number) => req<AiChatSessionDetail>(`/api/ai-chat/sessions/${sessionId}`),
  updateChatSession: (
    sessionId: number,
    payload: { title?: string; folder_id?: number; include_in_spec?: boolean; directive_summary?: string }
  ) =>
    req<{ session: AiChatSessionDetail; tree: AiChatTree }>(`/api/ai-chat/sessions/${sessionId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  deleteChatSession: (sessionId: number) =>
    req<AiChatTree>(`/api/ai-chat/sessions/${sessionId}`, { method: 'DELETE' }),
  pinChatMessage: (messageId: number, pinned: boolean) =>
    req<{ session: AiChatSessionDetail; tree: AiChatTree }>(`/api/ai-chat/messages/${messageId}/pin`, {
      method: 'POST',
      body: JSON.stringify({ pinned }),
    }),
}

export async function consumeSsePost(
  url: string,
  body: Record<string, unknown> | undefined,
  onEvent: (event: string, data: any) => void
): Promise<void> {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok || !res.body) {
    throw new Error(`스트리밍 연결 실패 (${res.status})`)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const packets = buffer.split('\n\n')
    buffer = packets.pop() || ''
    for (const pkt of packets) {
      let evName = 'message'
      const dataLines: string[] = []
      for (const line of pkt.split('\n')) {
        if (line.startsWith('event:')) evName = line.slice(6).trim()
        else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
      }
      if (dataLines.length > 0) {
        try {
          onEvent(evName, JSON.parse(dataLines.join('\n')))
        } catch {
          onEvent(evName, { raw: dataLines.join('\n') })
        }
      }
    }
  }
}

export function triggerDownload(url: string, filename?: string): void {
  const a = document.createElement('a')
  a.href = url
  if (filename) a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
}
