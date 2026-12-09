import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useLocation } from 'react-router-dom'
import {
  ArrowUp,
  Check,
  Copy,
  Eye,
  Folder,
  Loader2,
  Maximize2,
  MessageSquarePlus,
  Minimize2,
  PanelRightClose,
  PanelRightOpen,
  Pencil,
  Pin,
  Sparkles,
  X,
} from 'lucide-react'
import { api, consumeSsePost } from '../api/client'
import { broadcastSync, useAppStore } from '../stores/appStore'
import type { AiChatMessage, AiChatSessionDetail } from '../types'

const PAGE_LABELS: Record<string, string> = {
  '/': '① 프로젝트/자료 스캔',
  '/toc': '② 목차 구성/승인',
  '/chapters': '③ 장별 작성/검토',
  '/special-specs': '④ 특기 시방서 작성',
  '/cover': '⑤ 표지 디자인',
  '/merge': '⑥ 최종 합본 및 출력',
  '/sample-spec': '양식 시방서 (링크)',
  '/settings': '⚙ 설정',
}

const STARTER_PROMPTS = [
  '당해 조경공사 시방서 전체 작성 방향과 핵심 강조 포인트를 정리해 줘',
  '식재공사 하자보수 기간 2년, 관수 관리 및 지주목 시공 기준을 강화해서 작성해 줘',
  '조경포장 및 시설물 공종에 현장 품질관리·시험 기준표를 상세히 반영해 줘',
  '현재 목차와 인덱싱된 KCS 코드를 검토해서 보완할 공종이 있는지 알려 줘',
]

function renderFormattedText(text: string) {
  const lines = text.split('\n')
  return (
    <div className="space-y-1.5 text-[13px] leading-relaxed">
      {lines.map((line, i) => {
        const trimmed = line.trim()
        if (!trimmed) return <div key={i} className="h-1" />
        if (trimmed.startsWith('### ')) {
          return (
            <div key={i} className="pt-1 font-bold text-slate-900">
              {trimmed.slice(4)}
            </div>
          )
        }
        if (trimmed.startsWith('## ')) {
          return (
            <div key={i} className="pt-1 text-sm font-extrabold text-slate-900">
              {trimmed.slice(3)}
            </div>
          )
        }
        if (trimmed === '---') {
          return <hr key={i} className="my-1.5 border-slate-200" />
        }
        const isBullet = /^[-•*]\s+/.test(trimmed)
        const content = isBullet ? trimmed.replace(/^[-•*]\s+/, '') : line
        const parts = content.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
        const rendered = parts.map((p, idx) => {
          if (p.startsWith('**') && p.endsWith('**')) {
            return (
              <strong key={idx} className="font-bold">
                {p.slice(2, -2)}
              </strong>
            )
          }
          if (p.startsWith('`') && p.endsWith('`')) {
            return (
              <code key={idx} className="rounded bg-black/5 px-1 py-0.5 font-mono text-[11px]">
                {p.slice(1, -1)}
              </code>
            )
          }
          return <span key={idx}>{p}</span>
        })
        if (isBullet) {
          return (
            <div key={i} className="flex items-start gap-1.5 pl-1">
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-current opacity-60" />
              <div className="min-w-0 flex-1 break-words">{rendered}</div>
            </div>
          )
        }
        return (
          <p key={i} className="break-words whitespace-pre-wrap">
            {rendered}
          </p>
        )
      })}
    </div>
  )
}

export function AiChatRightPanel() {
  const location = useLocation()
  const {
    workspace,
    styleTemplate,
    specialSpecs,
    settings,
    chatTree,
    activeChatSessionId,
    chatPanelOpen,
    setChatPanelOpen,
    openChatSession,
    refreshChatTree,
    refreshWorkspace,
    notify,
  } = useAppStore()

  const [session, setSession] = useState<AiChatSessionDetail | null>(null)
  const [loadingSession, setLoadingSession] = useState(false)
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [streamBuf, setStreamBuf] = useState('')
  const [wide, setWide] = useState(false)
  const [editingTitle, setEditingTitle] = useState(false)
  const [titleDraft, setTitleDraft] = useState('')
  const [copiedId, setCopiedId] = useState<number | null>(null)
  const [guidanceModal, setGuidanceModal] = useState<{
    open: boolean
    loading: boolean
    sessions: string[]
    block: string
  }>({ open: false, loading: false, sessions: [], block: '' })

  const scrollEndRef = useRef<HTMLDivElement | null>(null)
  const textareaRef = useRef<HTMLTextAreaElement | null>(null)

  const activePageLabel = PAGE_LABELS[location.pathname] || location.pathname

  // Load selected session whenever activeChatSessionId changes
  useEffect(() => {
    if (!chatPanelOpen) return
    if (!activeChatSessionId) {
      setSession(null)
      return
    }
    let cancelled = false
    setLoadingSession(true)
    api
      .getChatSession(activeChatSessionId)
      .then((detail) => {
        if (!cancelled) {
          setSession(detail)
          setTitleDraft(detail.title)
        }
      })
      .catch(() => {
        if (!cancelled) setSession(null)
      })
      .finally(() => {
        if (!cancelled) setLoadingSession(false)
      })
    return () => {
      cancelled = true
    }
  }, [activeChatSessionId, chatPanelOpen])

  // Auto-scroll on messages / streaming
  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [session?.messages.length, streamBuf])

  const ensureSession = async (): Promise<number | null> => {
    if (activeChatSessionId && session) return activeChatSessionId
    const defaultFolderId = chatTree?.folders[0]?.id
    const created = await api.createChatSession({
      folder_id: defaultFolderId,
      title: '새 대화',
      include_in_spec: true,
    })
    openChatSession(created.session.id)
    setSession(created.session)
    setTitleDraft(created.session.title)
    await refreshChatTree()
    broadcastSync('ai_chat')
    return created.session.id
  }

  const handleSend = async (customText?: string) => {
    const text = (customText ?? input).trim()
    if (!text || streaming) return
    setInput('')
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }

    setStreaming(true)
    setStreamBuf('')
    try {
      const sid = await ensureSession()
      if (!sid) return

      let sawVisionUpdate = false
      await consumeSsePost(
        `/api/ai-chat/sessions/${sid}/message-stream`,
        { message: text, active_page: activePageLabel },
        (ev, data) => {
          if (ev === 'user_message') {
            const umsg: AiChatMessage = {
              id: data.id,
              session_id: data.session_id,
              role: 'user',
              content: data.content,
              pinned: Boolean(data.pinned),
              created_at: data.created_at,
            }
            setSession((prev) =>
              prev
                ? {
                    ...prev,
                    title: data.session_title || prev.title,
                    messages: [...prev.messages, umsg],
                  }
                : prev
            )
            if (data.session_title) setTitleDraft(data.session_title)
          } else if (ev === 'chunk') {
            const txt = data.text || ''
            if (txt.includes('Vision 자동 판독 완료')) sawVisionUpdate = true
            setStreamBuf((prev) => prev + txt)
          } else if (ev === 'done') {
            if (data.session) {
              setSession(data.session)
              setTitleDraft(data.session.title)
            }
            setStreamBuf('')
          } else if (ev === 'error') {
            notify(data.message || 'AI 응답 오류', 'error')
          }
        }
      )
      await refreshChatTree()
      broadcastSync('ai_chat')
      if (sawVisionUpdate) {
        await refreshWorkspace()
        broadcastSync('workspace')
      }
    } catch (e: any) {
      notify(e?.message || '메시지 전송 중 오류가 발생했습니다.', 'error')
    } finally {
      setStreaming(false)
      setStreamBuf('')
    }
  }

  const handleToggleIncludeInSpec = async () => {
    if (!session) return
    try {
      const res = await api.updateChatSession(session.id, { include_in_spec: !session.include_in_spec })
      setSession(res.session)
      await refreshChatTree()
      broadcastSync('ai_chat')
      notify(
        res.session.include_in_spec
          ? '이 대화 내용이 시방서 AI 작성에 자동 반영됩니다.'
          : '이 대화의 시방서 자동 반영을 잠시 해제했습니다.',
        'info'
      )
    } catch (e: any) {
      notify(e?.message || '설정 변경 실패', 'error')
    }
  }

  const handleSaveTitle = async () => {
    setEditingTitle(false)
    if (!session || !titleDraft.trim() || titleDraft.trim() === session.title) return
    try {
      const res = await api.updateChatSession(session.id, { title: titleDraft.trim() })
      setSession(res.session)
      await refreshChatTree()
      broadcastSync('ai_chat')
    } catch (e: any) {
      notify(e?.message || '대화 제목 변경 실패', 'error')
    }
  }

  const handleMoveFolder = async (newFolderId: number) => {
    if (!session || newFolderId === session.folder_id) return
    try {
      const res = await api.updateChatSession(session.id, { folder_id: newFolderId })
      setSession(res.session)
      await refreshChatTree()
      broadcastSync('ai_chat')
      notify(`'${res.session.folder_name}' 폴더로 이동했습니다.`, 'info')
    } catch (e: any) {
      notify(e?.message || '폴더 이동 실패', 'error')
    }
  }

  const handlePinToggle = async (msg: AiChatMessage) => {
    try {
      const res = await api.pinChatMessage(msg.id, !msg.pinned)
      setSession(res.session)
      await refreshChatTree()
      broadcastSync('ai_chat')
      notify(
        !msg.pinned
          ? '핵심 작성 지침으로 고정(📌)했습니다. 시방서 작성 시 최우선 반영됩니다.'
          : '지침 고정을 해제했습니다.',
        'success'
      )
    } catch (e: any) {
      notify(e?.message || '고정 처리 실패', 'error')
    }
  }

  const handleCreateQuickSession = async () => {
    try {
      const targetFolder = session?.folder_id ?? chatTree?.folders[0]?.id
      const res = await api.createChatSession({ folder_id: targetFolder, title: '새 대화', include_in_spec: true })
      openChatSession(res.session.id)
      setSession(res.session)
      setTitleDraft(res.session.title)
      await refreshChatTree()
      broadcastSync('ai_chat')
    } catch (e: any) {
      notify(e?.message || '새 대화 생성 실패', 'error')
    }
  }

  const handleOpenGuidancePreview = async () => {
    setGuidanceModal({ open: true, loading: true, sessions: [], block: '' })
    try {
      const res = await api.getChatGuidancePreview()
      setGuidanceModal({
        open: true,
        loading: false,
        sessions: res.included_sessions,
        block: res.prompt_block,
      })
    } catch {
      setGuidanceModal({ open: true, loading: false, sessions: [], block: '' })
    }
  }

  const activeGuidanceCount = chatTree?.active_guidance_sessions ?? 0

  // Collapsed Floating Trigger Button (Google Flow style)
  if (!chatPanelOpen) {
    return (
      <button
        onClick={() => setChatPanelOpen(true)}
        title="우측 AI 대화창 열기"
        className="fixed bottom-5 right-5 z-40 inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-white/95 px-4 py-2.5 text-xs font-extrabold text-slate-800 shadow-lg backdrop-blur transition hover:-translate-y-0.5 hover:border-emerald-400 hover:bg-emerald-50"
      >
        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-gradient-to-br from-emerald-600 to-teal-500 text-white shadow-sm">
          <Sparkles className="h-3.5 w-3.5" />
        </span>
        <span>AI 대화창</span>
        {activeGuidanceCount > 0 && (
          <span className="rounded-full bg-emerald-100 px-1.5 py-0.5 text-[10px] font-bold text-emerald-800">
            반영 {activeGuidanceCount}
          </span>
        )}
        <PanelRightOpen className="h-3.5 w-3.5 text-slate-400" />
      </button>
    )
  }

  return (
    <>
      <aside
        className={`sticky top-0 flex h-screen shrink-0 flex-col border-l border-slate-200 bg-white shadow-[-4px_0_24px_rgba(15,23,42,0.04)] transition-all duration-200 ${
          wide ? 'w-[500px]' : 'w-[390px]'
        }`}
      >
        {/* Top Google Flow-inspired Header */}
        <div className="border-b border-slate-200 bg-gradient-to-r from-emerald-50/80 via-white to-teal-50/60 px-4 py-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2">
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-emerald-600 to-teal-600 text-white shadow-sm">
                <Sparkles className="h-3.5 w-3.5" />
              </div>
              <div className="min-w-0 flex-1">
                {editingTitle ? (
                  <input
                    autoFocus
                    value={titleDraft}
                    onChange={(e) => setTitleDraft(e.target.value)}
                    onBlur={handleSaveTitle}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') handleSaveTitle()
                      if (e.key === 'Escape') {
                        setEditingTitle(false)
                        setTitleDraft(session?.title || '')
                      }
                    }}
                    className="w-full rounded border border-emerald-400 bg-white px-1.5 py-0.5 text-xs font-bold text-slate-900 focus:outline-none"
                  />
                ) : (
                  <button
                    onClick={() => session && setEditingTitle(true)}
                    className="group flex max-w-full items-center gap-1 text-left"
                    title="클릭하여 대화 제목 수정"
                  >
                    <span className="truncate text-xs font-extrabold text-slate-900">
                      {session?.title || 'AI 시방서 어시스턴트'}
                    </span>
                    {session && <Pencil className="h-3 w-3 shrink-0 text-slate-400 opacity-0 group-hover:opacity-100" />}
                  </button>
                )}
                <p className="truncate text-[10px] font-medium text-slate-500">
                  대화 내용이 시방서 작성 방향에 자동 반영됩니다
                </p>
              </div>
            </div>

            <div className="flex shrink-0 items-center gap-1">
              <button
                onClick={handleCreateQuickSession}
                title="새 대화 시작"
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-emerald-700"
              >
                <MessageSquarePlus className="h-4 w-4" />
              </button>
              <button
                onClick={() => setWide(!wide)}
                title={wide ? '패널 기본 너비' : '패널 넓게 보기'}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
              >
                {wide ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
              </button>
              <button
                onClick={() => setChatPanelOpen(false)}
                title="AI 대화창 접기"
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
              >
                <PanelRightClose className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Spec Guidance Toggle & Folder Strip */}
          {session && (
            <div className="mt-2.5 flex flex-wrap items-center justify-between gap-1.5">
              <div className="flex items-center gap-1.5">
                <button
                  onClick={handleToggleIncludeInSpec}
                  className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-bold transition ${
                    session.include_in_spec
                      ? 'bg-emerald-600 text-white shadow-sm hover:bg-emerald-700'
                      : 'border border-slate-300 bg-white text-slate-500 hover:bg-slate-100'
                  }`}
                  title="켜져 있으면 목차·장별·특기시방서 생성 시 이 대화 내용을 AI가 자동 참고합니다"
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      session.include_in_spec ? 'bg-emerald-200' : 'bg-slate-300'
                    }`}
                  />
                  시방서 자동 반영 {session.include_in_spec ? 'ON' : 'OFF'}
                </button>

                <button
                  onClick={handleOpenGuidancePreview}
                  title="현재 시방서 작성에 주입되는 대화 지침 미리보기"
                  className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-white px-2 py-1 text-[10px] font-semibold text-slate-600 hover:border-emerald-300 hover:text-emerald-700"
                >
                  <Eye className="h-3 w-3" />
                  반영 지침({activeGuidanceCount})
                </button>
              </div>

              {chatTree && chatTree.folders.length > 0 && (
                <div className="flex items-center gap-1 text-[11px] text-slate-500">
                  <Folder className="h-3 w-3 text-slate-400" />
                  <select
                    value={session.folder_id}
                    onChange={(e) => handleMoveFolder(Number(e.target.value))}
                    title="대화 폴더 변경"
                    className="max-w-[110px] truncate rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[11px] font-medium text-slate-700 focus:border-emerald-500 focus:outline-none"
                  >
                    {chatTree.folders.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>
          )}

          {/* 4-Folder Live Context Status Strip */}
          <div className="mt-2 flex flex-wrap items-center gap-1 text-[10px]">
            <span className="font-bold text-slate-400">AI 열람 자료:</span>
            <span
              className={`rounded px-1.5 py-0.5 font-semibold ${
                (workspace?.project_files.length ?? 0) > 0
                  ? 'bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200/80'
                  : 'bg-slate-100 text-slate-400'
              }`}
              title="연결된 공사 도서 폴더 파일 수"
            >
              공사도서 {workspace?.project_files.length ?? 0}
            </span>
            <span
              className={`rounded px-1.5 py-0.5 font-semibold ${
                (workspace?.reference_files.length ?? 0) > 0
                  ? 'bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200/80'
                  : 'bg-slate-100 text-slate-400'
              }`}
              title="연결된 참고 시방서 폴더 파일 수"
            >
              참고시방 {workspace?.reference_files.length ?? 0}
            </span>
            <span
              className={`rounded px-1.5 py-0.5 font-semibold ${
                (styleTemplate?.file_count ?? 0) > 0
                  ? 'bg-indigo-50 text-indigo-800 ring-1 ring-indigo-200/80'
                  : 'bg-slate-100 text-slate-400'
              }`}
              title="연결된 양식 시방서 폴더 파일 수"
            >
              양식시방 {styleTemplate?.file_count ?? 0}
            </span>
            <span
              className={`rounded px-1.5 py-0.5 font-semibold ${
                (specialSpecs?.files.length ?? 0) > 0
                  ? 'bg-amber-50 text-amber-800 ring-1 ring-amber-200/80'
                  : 'bg-slate-100 text-slate-400'
              }`}
              title="연결된 특기 시방 원문자료 폴더 파일 수"
            >
              특기원문 {specialSpecs?.files.length ?? 0}
            </span>
          </div>
        </div>

        {/* Messages Stream */}
        <div className="flex-1 overflow-y-auto px-4 py-4">
          {loadingSession ? (
            <div className="flex h-full items-center justify-center text-xs text-slate-400">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              대화 불러오는 중...
            </div>
          ) : !session || session.messages.length === 0 ? (
            <div className="flex h-full flex-col justify-between py-2">
              <div className="rounded-2xl border border-emerald-100 bg-gradient-to-b from-emerald-50/70 to-white p-4">
                <div className="flex items-center gap-2 text-xs font-extrabold text-emerald-900">
                  <Sparkles className="h-4 w-4 text-emerald-600" />
                  시방서 AI 협의 파트너
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                  시방서 작성 중 궁금한 점을 질문하거나 원하는 시공·품질·자재 방향을 대화로 정리해 보세요.
                  <strong className="text-emerald-800"> 시방서 자동 반영 ON</strong> 상태인 대화와{' '}
                  <strong className="text-amber-700">📌 고정 지침</strong>은 목차·장별·특기시방서 생성 시 AI가 자동으로 참고해 작성합니다.
                </p>
              </div>

              <div className="mt-4 space-y-2">
                <p className="px-1 text-[11px] font-bold text-slate-400">빠른 질문 / 작성 방향 예시</p>
                {STARTER_PROMPTS.map((q) => (
                  <button
                    key={q}
                    onClick={() => handleSend(q)}
                    disabled={streaming}
                    className="block w-full rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2.5 text-left text-xs font-medium text-slate-700 transition hover:border-emerald-300 hover:bg-emerald-50/60 hover:text-emerald-900"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="space-y-3.5">
              {session.messages.map((msg) => {
                const isUser = msg.role === 'user'
                return (
                  <div key={msg.id} className={`group flex flex-col ${isUser ? 'items-end' : 'items-start'}`}>
                    <div
                      className={`max-w-[92%] rounded-2xl px-3.5 py-2.5 shadow-sm ${
                        isUser
                          ? 'rounded-br-sm bg-emerald-700 text-white'
                          : 'rounded-bl-sm border border-slate-200/90 bg-slate-50/90 text-slate-800'
                      } ${msg.pinned ? 'ring-2 ring-amber-400/80' : ''}`}
                    >
                      {msg.pinned && (
                        <div
                          className={`mb-1 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ${
                            isUser ? 'bg-amber-300/25 text-amber-100' : 'bg-amber-100 text-amber-800'
                          }`}
                        >
                          <Pin className="h-2.5 w-2.5" />
                          시방서 최우선 반영 지침
                        </div>
                      )}
                      {renderFormattedText(msg.content)}
                    </div>

                    {/* Message quick actions */}
                    <div
                      className={`mt-1 flex items-center gap-1.5 px-1 text-[10px] text-slate-400 transition ${
                        msg.pinned ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'
                      }`}
                    >
                      <button
                        onClick={() => handlePinToggle(msg)}
                        className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 font-semibold transition ${
                          msg.pinned
                            ? 'bg-amber-50 text-amber-700 hover:bg-amber-100'
                            : 'hover:bg-slate-100 hover:text-slate-700'
                        }`}
                        title="핵심 작성 지침으로 고정하여 시방서 생성 시 최우선 반영"
                      >
                        <Pin className="h-2.5 w-2.5" />
                        {msg.pinned ? '지침 고정됨' : '지침 고정'}
                      </button>
                      {!isUser && (
                        <button
                          onClick={() => {
                            navigator.clipboard?.writeText(msg.content).catch(() => {})
                            setCopiedId(msg.id)
                            window.setTimeout(() => setCopiedId(null), 1500)
                          }}
                          className="inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 font-semibold hover:bg-slate-100 hover:text-slate-700"
                        >
                          {copiedId === msg.id ? <Check className="h-2.5 w-2.5 text-emerald-600" /> : <Copy className="h-2.5 w-2.5" />}
                          {copiedId === msg.id ? '복사됨' : '복사'}
                        </button>
                      )}
                    </div>
                  </div>
                )
              })}

              {streaming && (
                <div className="flex flex-col items-start">
                  <div className="max-w-[92%] rounded-2xl rounded-bl-sm border border-emerald-200 bg-emerald-50/40 px-3.5 py-2.5 text-slate-800 shadow-sm">
                    {streamBuf ? (
                      renderFormattedText(streamBuf)
                    ) : (
                      <div className="flex items-center gap-2 text-xs text-emerald-700">
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        <span>프로젝트 자료 및 시방서 기준을 검토하고 있습니다...</span>
                      </div>
                    )}
                  </div>
                </div>
              )}

              <div ref={scrollEndRef} />
            </div>
          )}
        </div>

        {/* Google Flow-style Bottom Composer */}
        <div className="border-t border-slate-200 bg-white p-3">
          <div className="rounded-2xl border border-slate-300 bg-slate-50/60 p-2 shadow-sm transition focus-within:border-emerald-600 focus-within:bg-white focus-within:ring-2 focus-within:ring-emerald-500/15">
            <textarea
              ref={textareaRef}
              rows={2}
              value={input}
              disabled={streaming}
              onChange={(e) => {
                setInput(e.target.value)
                e.target.style.height = 'auto'
                e.target.style.height = `${Math.min(e.target.scrollHeight, 140)}px`
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  handleSend()
                }
              }}
              placeholder="AI에게 질문하거나 시방서 작성·수정 방향을 입력하세요... (Enter 전송)"
              className="max-h-[140px] w-full resize-none bg-transparent px-1.5 py-1 text-xs leading-relaxed text-slate-800 placeholder:text-slate-400 focus:outline-none"
            />
            <div className="mt-1 flex items-center justify-between gap-2 px-1">
              <div className="flex min-w-0 items-center gap-2 text-[10px] font-medium text-slate-400">
                <span className="truncate">
                  화면: <strong className="text-slate-600">{activePageLabel}</strong>
                </span>
                <span className="shrink-0 rounded-full bg-emerald-50 px-1.5 py-0.5 text-[9px] font-bold text-emerald-700 ring-1 ring-emerald-200/80">
                  {settings?.auth_mode === 'agy_cli'
                    ? '구글 계정 (CLI)'
                    : settings?.auth_mode === 'gemini_cli'
                    ? 'Gemini CLI'
                    : settings?.has_api_key
                    ? 'API Key'
                    : '미연결'}
                </span>
              </div>
              <button
                onClick={() => handleSend()}
                disabled={streaming || !input.trim()}
                title="전송 (Enter)"
                className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-emerald-700 text-white shadow-sm transition hover:bg-emerald-800 disabled:bg-slate-300"
              >
                {streaming ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ArrowUp className="h-4 w-4" />}
              </button>
            </div>
          </div>
        </div>
      </aside>

      {/* Active Guidance Preview Modal */}
      {guidanceModal.open &&
        createPortal(
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
            <div className="flex max-h-[82vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
              <div className="flex items-center justify-between border-b border-slate-200 bg-emerald-50/70 px-5 py-3.5">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-emerald-700" />
                  <h4 className="text-sm font-extrabold text-slate-900">시방서 AI 작성에 자동 반영되는 대화 지침</h4>
                </div>
                <button
                  onClick={() => setGuidanceModal({ ...guidanceModal, open: false })}
                  className="rounded-lg p-1 text-slate-500 hover:bg-slate-200/70"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto p-5">
                {guidanceModal.loading ? (
                  <div className="py-10 text-center text-xs text-slate-400">지침 불러오는 중...</div>
                ) : !guidanceModal.block ? (
                  <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-xs text-slate-500">
                    아직 시방서 작성에 반영될 대화 내용이 없습니다.
                    <br />
                    우측 AI 대화창에서 작성 방향을 대화하고 <strong>시방서 자동 반영 ON</strong>을 유지하면 자동으로 여기에 누적됩니다.
                  </div>
                ) : (
                  <div className="space-y-3">
                    <div className="flex flex-wrap gap-1.5">
                      {guidanceModal.sessions.map((s) => (
                        <span
                          key={s}
                          className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-bold text-emerald-800"
                        >
                          {s}
                        </span>
                      ))}
                    </div>
                    <pre className="whitespace-pre-wrap rounded-xl bg-slate-50 p-4 font-mono text-xs leading-relaxed text-slate-700 ring-1 ring-slate-200">
                      {guidanceModal.block}
                    </pre>
                  </div>
                )}
              </div>
            </div>
          </div>,
          document.body
        )}
    </>
  )
}
