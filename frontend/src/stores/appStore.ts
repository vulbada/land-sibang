import { create } from 'zustand'
import { api } from '../api/client'
import type {
  AiChatTree,
  AppSettings,
  ChapterItem,
  CoverConfig,
  ExportRecord,
  SpecialSpecState,
  StyleTemplateState,
  TocState,
  WorkspaceState,
} from '../types'

const SYNC_CHANNEL_NAME = 'landscape-spec-sync-v1'
let syncChannel: BroadcastChannel | null = null
if (typeof window !== 'undefined' && 'BroadcastChannel' in window) {
  syncChannel = new BroadcastChannel(SYNC_CHANNEL_NAME)
}

export function broadcastSync(
  kind:
    | 'workspace'
    | 'toc'
    | 'chapters'
    | 'special'
    | 'cover'
    | 'settings'
    | 'exports'
    | 'style'
    | 'ai_chat'
    | 'working_chapter'
    | 'working_special',
  payload?: Record<string, unknown>
): void {
  try {
    syncChannel?.postMessage({ kind, ts: Date.now(), ...(payload || {}) })
  } catch {
    // ignore
  }
}

interface AppState {
  workspace: WorkspaceState | null
  toc: TocState | null
  chapters: ChapterItem[]
  specialSpecs: SpecialSpecState | null
  cover: CoverConfig | null
  styleTemplate: StyleTemplateState | null
  settings: AppSettings | null
  exports: ExportRecord[]
  chatTree: AiChatTree | null
  activeChatSessionId: number | null
  chatPanelOpen: boolean
  workingChapterId: number | null
  workingSpecialId: number | null
  loading: boolean
  toast: { type: 'success' | 'error' | 'info'; message: string } | null

  setChatPanelOpen: (open: boolean) => void
  openChatSession: (sessionId: number | null) => void
  setWorkingChapterId: (id: number | null, broadcast?: boolean) => void
  setWorkingSpecialId: (id: number | null, broadcast?: boolean) => void
  notify: (message: string, type?: 'success' | 'error' | 'info') => void
  clearToast: () => void
  refreshAll: () => Promise<void>
  refreshWorkspace: () => Promise<void>
  refreshToc: () => Promise<void>
  refreshChapters: () => Promise<void>
  refreshSpecialSpecs: () => Promise<void>
  refreshCover: () => Promise<void>
  refreshStyleTemplate: () => Promise<void>
  refreshSettings: () => Promise<void>
  refreshExports: () => Promise<void>
  refreshChatTree: () => Promise<void>
}

const _inflight = new Map<string, Promise<unknown>>()
function dedupeFetch<T>(key: string, fn: () => Promise<T>): Promise<T> {
  const existing = _inflight.get(key)
  if (existing) return existing as Promise<T>
  const p = fn().finally(() => {
    _inflight.delete(key)
  })
  _inflight.set(key, p)
  return p
}

export const useAppStore = create<AppState>((set, get) => ({
  workspace: null,
  toc: null,
  chapters: [],
  specialSpecs: null,
  cover: null,
  styleTemplate: null,
  settings: null,
  exports: [],
  chatTree: null,
  activeChatSessionId: (() => {
    try {
      const raw = localStorage.getItem('landscape-active-chat-session-id')
      return raw ? Number(raw) : null
    } catch {
      return null
    }
  })(),
  chatPanelOpen: (() => {
    try {
      const saved = localStorage.getItem('landscape-chat-panel-open')
      if (saved !== null) return saved === '1'
      return typeof window !== 'undefined' ? window.innerWidth >= 1200 : true
    } catch {
      return true
    }
  })(),
  workingChapterId: (() => {
    try {
      const raw = localStorage.getItem('landscape-working-chapter-id')
      return raw ? Number(raw) : null
    } catch {
      return null
    }
  })(),
  workingSpecialId: (() => {
    try {
      const raw = localStorage.getItem('landscape-working-special-id')
      return raw ? Number(raw) : null
    } catch {
      return null
    }
  })(),
  loading: false,
  toast: null,

  setChatPanelOpen: (open) => {
    set({ chatPanelOpen: open })
    try {
      localStorage.setItem('landscape-chat-panel-open', open ? '1' : '0')
    } catch {
      // ignore
    }
  },
  openChatSession: (sessionId) => {
    set({ activeChatSessionId: sessionId, chatPanelOpen: true })
    try {
      if (sessionId === null) localStorage.removeItem('landscape-active-chat-session-id')
      else localStorage.setItem('landscape-active-chat-session-id', String(sessionId))
      localStorage.setItem('landscape-chat-panel-open', '1')
    } catch {
      // ignore
    }
  },
  setWorkingChapterId: (id, shouldBroadcast = true) => {
    set({ workingChapterId: id })
    try {
      if (id === null) localStorage.removeItem('landscape-working-chapter-id')
      else localStorage.setItem('landscape-working-chapter-id', String(id))
    } catch {
      // ignore
    }
    if (shouldBroadcast) broadcastSync('working_chapter', { chapterId: id })
  },

  setWorkingSpecialId: (id, shouldBroadcast = true) => {
    set({ workingSpecialId: id })
    try {
      if (id === null) localStorage.removeItem('landscape-working-special-id')
      else localStorage.setItem('landscape-working-special-id', String(id))
    } catch {
      // ignore
    }
    if (shouldBroadcast) broadcastSync('working_special', { sectionId: id })
  },

  notify: (message, type = 'info') => {
    set({ toast: { message, type } })
    window.setTimeout(() => {
      if (get().toast?.message === message) set({ toast: null })
    }, 4000)
  },
  clearToast: () => set({ toast: null }),

  refreshWorkspace: async () => {
    const workspace = await dedupeFetch('workspace', () => api.getWorkspace())
    set({ workspace })
  },
  refreshToc: async () => {
    const toc = await dedupeFetch('toc', () => api.getToc())
    set({ toc })
  },
  refreshChapters: async () => {
    const { chapters } = await dedupeFetch('chapters', () => api.listChapters())
    set({ chapters })
  },
  refreshSpecialSpecs: async () => {
    const specialSpecs = await dedupeFetch('specialSpecs', () => api.getSpecialSpecs())
    set({ specialSpecs })
  },
  refreshCover: async () => {
    const cover = await dedupeFetch('cover', () => api.getCover())
    set({ cover })
  },
  refreshStyleTemplate: async () => {
    const styleTemplate = await dedupeFetch('styleTemplate', () => api.getStyleTemplate())
    set({ styleTemplate })
  },
  refreshSettings: async () => {
    const settings = await dedupeFetch('settings', () => api.getSettings())
    set({ settings })
  },
  refreshExports: async () => {
    const { exports } = await dedupeFetch('exports', () => api.getExportHistory())
    set({ exports })
  },
  refreshChatTree: async () => {
    const chatTree = await dedupeFetch('chatTree', () => api.getChatTree())
    const curId = get().activeChatSessionId
    const allIds = chatTree.folders.flatMap((f) => f.sessions.map((s) => s.id))
    const nextActive = curId && allIds.includes(curId) ? curId : (allIds[0] ?? null)
    set({ chatTree, activeChatSessionId: nextActive })
  },
  refreshAll: async () => {
    if (get().loading) return
    set({ loading: true })
    try {
      const [workspace, toc, chRes, specialSpecs, cover, styleTemplate, settings, expRes, chatTree] = await Promise.all([
        dedupeFetch('workspace', () => api.getWorkspace()),
        dedupeFetch('toc', () => api.getToc()),
        dedupeFetch('chapters', () => api.listChapters()),
        dedupeFetch('specialSpecs', () => api.getSpecialSpecs()),
        dedupeFetch('cover', () => api.getCover()),
        dedupeFetch('styleTemplate', () => api.getStyleTemplate()),
        dedupeFetch('settings', () => api.getSettings()),
        dedupeFetch('exports', () => api.getExportHistory()),
        dedupeFetch('chatTree', () => api.getChatTree()),
      ])
      const curId = get().activeChatSessionId
      const allIds = chatTree.folders.flatMap((f) => f.sessions.map((s) => s.id))
      const nextActive = curId && allIds.includes(curId) ? curId : (allIds[0] ?? null)
      set({
        workspace,
        toc,
        chapters: chRes.chapters,
        specialSpecs,
        cover,
        styleTemplate,
        settings,
        exports: expRes.exports,
        chatTree,
        activeChatSessionId: nextActive,
      })
    } finally {
      set({ loading: false })
    }
  },
}))

// Wire cross-window BroadcastChannel updates
if (syncChannel) {
  syncChannel.onmessage = (ev) => {
    const kind = ev.data?.kind
    const st = useAppStore.getState()
    if (kind === 'workspace') st.refreshWorkspace().catch(() => {})
    else if (kind === 'toc') {
      st.refreshToc().catch(() => {})
      st.refreshChapters().catch(() => {})
    } else if (kind === 'chapters') {
      st.refreshChapters().catch(() => {})
      st.refreshToc().catch(() => {})
    } else if (kind === 'special') st.refreshSpecialSpecs().catch(() => {})
    else if (kind === 'cover') st.refreshCover().catch(() => {})
    else if (kind === 'style') st.refreshStyleTemplate().catch(() => {})
    else if (kind === 'ai_chat') st.refreshChatTree().catch(() => {})
    else if (kind === 'working_chapter') st.setWorkingChapterId(ev.data?.chapterId ?? null, false)
    else if (kind === 'working_special') st.setWorkingSpecialId(ev.data?.sectionId ?? null, false)
    else if (kind === 'settings') st.refreshSettings().catch(() => {})
    else if (kind === 'exports') st.refreshExports().catch(() => {})
  }
}
