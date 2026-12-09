import { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import {
  BookMarked,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ClipboardList,
  ExternalLink,
  FilePlus2,
  FileStack,
  Folder,
  FolderOpen,
  FolderPlus,
  FolderSearch,
  Layers,
  ListTree,
  MessageSquare,
  MessageSquarePlus,
  Palette,
  Pencil,
  Pin,
  Power,
  Settings,
  Trash2,
  Trees,
} from 'lucide-react'
import { api } from '../api/client'
import { broadcastSync, useAppStore } from '../stores/appStore'
import { AiChatRightPanel } from './AiChatRightPanel'
import { NewProjectModal } from './NewProjectModal'

export function SidebarLayout() {
  const {
    workspace,
    toc,
    chapters,
    specialSpecs,
    cover,
    styleTemplate,
    chatTree,
    activeChatSessionId,
    chatPanelOpen,
    openChatSession,
    refreshChatTree,
    notify,
    toast,
    clearToast,
    refreshAll,
  } = useAppStore()
  const [serverStopped, setServerStopped] = useState(false)
  const [newModalOpen, setNewModalOpen] = useState(false)
  const [addingFolder, setAddingFolder] = useState(false)
  const [newFolderName, setNewFolderName] = useState('')
  const [renamingFolderId, setRenamingFolderId] = useState<number | null>(null)
  const [renameFolderDraft, setRenameFolderDraft] = useState('')

  useEffect(() => {
    refreshAll().catch(() => {})
  }, [refreshAll])

  const handleShutdown = async () => {
    if (!window.confirm('로컬 시방서 서버를 안전하게 종료할까요?\n(작성 중인 모든 내용은 SQLite에 자동 저장되어 있습니다.)')) {
      return
    }
    try {
      await fetch('/api/system/shutdown', { method: 'POST' })
      setServerStopped(true)
    } catch {
      setServerStopped(true)
    }
  }

  if (serverStopped) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
        <div className="max-w-md rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-lg">
          <Power className="mx-auto h-10 w-10 text-emerald-700" />
          <h2 className="mt-4 text-lg font-extrabold text-slate-900">서버가 안전하게 종료되었습니다</h2>
          <p className="mt-2 text-sm text-slate-500">
            모든 프로젝트 진행 상태가 저장되었습니다. 이 브라우저 탭을 닫으셔도 됩니다. 다시 사용하려면{' '}
            <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">조경시방서_실행.vbs</code> 또는{' '}
            <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">start.bat</code>을 실행하세요.
          </p>
        </div>
      </div>
    )
  }

  const approvedCount = chapters.filter((c) => c.status === 'approved').length
  const totalChapters = chapters.length
  const specialSections = specialSpecs?.sections || []
  const approvedSpecial = specialSections.filter((s) => s.status === 'approved').length
  const totalSpecial = specialSections.length
  const totalUnits = totalChapters + totalSpecial
  const approvedUnits = approvedCount + approvedSpecial
  const allApproved = totalUnits > 0 && approvedUnits === totalUnits

  const openCoverPopup = () => {
    window.open('/cover-designer', 'landscape-cover-designer', 'width=1420,height=920,resizable=yes,scrollbars=yes')
  }

  const handleCreateChatFolder = async () => {
    const clean = newFolderName.trim()
    if (!clean) {
      setAddingFolder(false)
      return
    }
    try {
      await api.createChatFolder(clean)
      setNewFolderName('')
      setAddingFolder(false)
      await refreshChatTree()
      broadcastSync('ai_chat')
    } catch (e: any) {
      notify(e?.message || '채팅 폴더 생성 실패', 'error')
    }
  }

  const handleToggleFolderCollapse = async (folderId: number, collapsed: boolean) => {
    try {
      await api.updateChatFolder(folderId, { collapsed: !collapsed })
      await refreshChatTree()
    } catch {
      // ignore
    }
  }

  const handleRenameFolder = async (folderId: number) => {
    const clean = renameFolderDraft.trim()
    setRenamingFolderId(null)
    if (!clean) return
    try {
      await api.updateChatFolder(folderId, { name: clean })
      await refreshChatTree()
      broadcastSync('ai_chat')
    } catch (e: any) {
      notify(e?.message || '폴더 이름 변경 실패', 'error')
    }
  }

  const handleDeleteFolder = async (folderId: number, name: string) => {
    if (!window.confirm(`'${name}' 채팅 폴더와 하위 대화를 모두 삭제할까요?`)) return
    try {
      await api.deleteChatFolder(folderId)
      await refreshChatTree()
      broadcastSync('ai_chat')
    } catch (e: any) {
      notify(e?.message || '폴더 삭제 실패', 'error')
    }
  }

  const handleNewChatInFolder = async (folderId?: number) => {
    try {
      const res = await api.createChatSession({ folder_id: folderId, title: '새 대화', include_in_spec: true })
      openChatSession(res.session.id)
      await refreshChatTree()
      broadcastSync('ai_chat')
    } catch (e: any) {
      notify(e?.message || '새 대화 생성 실패', 'error')
    }
  }

  const handleDeleteSession = async (sessionId: number, title: string) => {
    if (!window.confirm(`'${title}' 대화를 삭제할까요?`)) return
    try {
      await api.deleteChatSession(sessionId)
      await refreshChatTree()
      broadcastSync('ai_chat')
    } catch (e: any) {
      notify(e?.message || '대화 삭제 실패', 'error')
    }
  }

  const navClass = ({ isActive }: { isActive: boolean }) =>
    `flex items-center justify-between rounded-lg px-3 py-2.5 text-sm font-medium transition ${
      isActive
        ? 'bg-emerald-700 text-white shadow-sm'
        : 'text-slate-700 hover:bg-slate-100 hover:text-slate-900'
    }`

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Sidebar */}
      <aside className="sticky top-0 flex h-screen w-68 shrink-0 flex-col border-r border-slate-200 bg-white">
        {/* Brand */}
        <div className="border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-700 text-white shadow-sm">
              <Trees className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-sm font-extrabold leading-tight text-slate-900">조경공사 시방서</h1>
              <p className="text-[11px] font-medium text-emerald-700">KCS 34 00 00 · HWPX 1급 지원</p>
            </div>
          </div>
          {workspace?.overview?.project_name && (
            <div className="mt-3 rounded-md bg-slate-50 px-2.5 py-1.5 text-xs text-slate-600 ring-1 ring-slate-200">
              <span className="block text-[10px] font-semibold uppercase tracking-wide text-slate-400">현재 공사명</span>
              <span className="line-clamp-2 font-semibold text-slate-800">{workspace.overview.project_name}</span>
            </div>
          )}
          <button
            onClick={() => setNewModalOpen(true)}
            className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-lg bg-slate-900 px-3 py-2 text-xs font-bold text-white shadow-sm transition hover:bg-emerald-700"
          >
            <FilePlus2 className="h-3.5 w-3.5" />
            <span>NEW · 새 공사시방서</span>
          </button>
        </div>

        {/* Workflow Nav */}
        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          <div className="px-2 pb-1 text-[11px] font-bold uppercase tracking-wider text-slate-400">
            작성 워크플로우
          </div>

          <NavLink to="/" end className={navClass}>
            <span className="flex items-center gap-2.5">
              <FolderSearch className="h-4 w-4" />
              <span>① 프로젝트/자료 스캔</span>
            </span>
            {workspace && (
              <span className="rounded-full bg-slate-200/80 px-2 py-0.5 text-[10px] font-bold text-slate-700">
                {workspace.reference_files.length + workspace.project_files.length}
              </span>
            )}
          </NavLink>

          <NavLink to="/toc" className={navClass}>
            <span className="flex items-center gap-2.5">
              <ListTree className="h-4 w-4" />
              <span>② 목차 구성/승인</span>
            </span>
            {toc?.approved && <CheckCircle2 className="h-4 w-4 text-emerald-400" />}
          </NavLink>

          <NavLink to="/chapters" className={navClass}>
            <span className="flex items-center gap-2.5">
              <BookOpen className="h-4 w-4" />
              <span>③ 장별 작성/검토</span>
            </span>
            {totalChapters > 0 && (
              <span className="rounded-full bg-slate-200/80 px-2 py-0.5 text-[10px] font-bold text-slate-700">
                {approvedCount}/{totalChapters}
              </span>
            )}
          </NavLink>

          <NavLink to="/special-specs" className={navClass}>
            <span className="flex items-center gap-2.5">
              <ClipboardList className="h-4 w-4" />
              <span>④ 특기 시방서 작성</span>
            </span>
            {totalSpecial > 0 ? (
              <span className="rounded-full bg-slate-200/80 px-2 py-0.5 text-[10px] font-bold text-slate-700">
                {approvedSpecial}/{totalSpecial}
              </span>
            ) : specialSpecs?.linked ? (
              <span className="rounded-full bg-indigo-100 px-1.5 py-0.5 text-[10px] font-bold text-indigo-800">
                연결됨
              </span>
            ) : null}
          </NavLink>

          <div className="flex items-center gap-1">
            <NavLink to="/cover" className={({ isActive }) => `${navClass({ isActive })} flex-1`}>
              <span className="flex items-center gap-2.5">
                <Palette className="h-4 w-4" />
                <span>⑤ 표지 디자인</span>
              </span>
              {cover?.saved_for_merge && <CheckCircle2 className="h-4 w-4 text-emerald-400" />}
            </NavLink>
            <button
              onClick={openCoverPopup}
              title="표지 디자인 전용 별도 창 열기"
              className="rounded-lg border border-slate-200 p-2 text-slate-500 hover:border-emerald-400 hover:bg-emerald-50 hover:text-emerald-700"
            >
              <ExternalLink className="h-3.5 w-3.5" />
            </button>
          </div>

          <NavLink to="/merge" className={navClass}>
            <span className="flex items-center gap-2.5">
              <FileStack className="h-4 w-4" />
              <span>⑥ 최종 합본 및 출력</span>
            </span>
            {allApproved && (
              <span className="rounded-full bg-emerald-100 px-1.5 py-0.5 text-[10px] font-bold text-emerald-800">
                준비됨
              </span>
            )}
          </NavLink>

          <div className="pt-4">
            <div className="px-2 pb-1 text-[11px] font-bold uppercase tracking-wider text-slate-400">별도 양식 · 설정</div>
            <div className="mb-1 flex items-center gap-1">
              <NavLink to="/sample-spec" className={({ isActive }) => `${navClass({ isActive })} flex-1`}>
                <span className="flex items-center gap-2.5">
                  <BookMarked className="h-4 w-4" />
                  <span>양식 시방서 (링크)</span>
                </span>
                {styleTemplate?.linked && (
                  <span className="rounded-full bg-indigo-100 px-1.5 py-0.5 text-[10px] font-bold text-indigo-800">
                    연결됨
                  </span>
                )}
              </NavLink>
              <button
                onClick={() =>
                  window.open('/sample-spec-window', 'landscape-sample-spec', 'width=1360,height=900,resizable=yes,scrollbars=yes')
                }
                title="양식 시방서 별도 창으로 열기"
                className="rounded-lg border border-slate-200 p-2 text-slate-500 hover:border-indigo-400 hover:bg-indigo-50 hover:text-indigo-700"
              >
                <ExternalLink className="h-3.5 w-3.5" />
              </button>
            </div>
            <NavLink to="/settings" className={navClass}>
              <span className="flex items-center gap-2.5">
                <Settings className="h-4 w-4" />
                <span>⚙ 설정</span>
              </span>
            </NavLink>
          </div>

          {/* Antigravity-style AI Chat Folder Tree */}
          <div className="pt-4">
            <div className="flex items-center justify-between px-2 pb-1.5">
              <div className="flex items-center gap-1.5">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">AI 대화창</span>
                {(chatTree?.active_guidance_sessions ?? 0) > 0 && (
                  <span
                    title="시방서 작성에 자동 반영 중인 대화 수"
                    className="rounded-full bg-emerald-100 px-1.5 py-0.5 text-[9px] font-bold text-emerald-800"
                  >
                    반영 {chatTree?.active_guidance_sessions}
                  </span>
                )}
              </div>
              <div className="flex items-center gap-0.5">
                <button
                  onClick={() => setAddingFolder((v) => !v)}
                  title="새 채팅 폴더 만들기"
                  className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                >
                  <FolderPlus className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={() => handleNewChatInFolder(chatTree?.folders[0]?.id)}
                  title="새 AI 대화 시작"
                  className="rounded p-1 text-slate-400 hover:bg-emerald-50 hover:text-emerald-700"
                >
                  <MessageSquarePlus className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            {addingFolder && (
              <div className="mb-2 flex items-center gap-1 px-1">
                <input
                  autoFocus
                  value={newFolderName}
                  onChange={(e) => setNewFolderName(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') handleCreateChatFolder()
                    if (e.key === 'Escape') {
                      setAddingFolder(false)
                      setNewFolderName('')
                    }
                  }}
                  placeholder="폴더명 입력 후 Enter"
                  className="min-w-0 flex-1 rounded-md border border-emerald-400 bg-white px-2 py-1 text-xs text-slate-800 focus:outline-none"
                />
                <button
                  onClick={handleCreateChatFolder}
                  className="rounded-md bg-emerald-700 px-2 py-1 text-[11px] font-bold text-white hover:bg-emerald-800"
                >
                  추가
                </button>
              </div>
            )}

            <div className="space-y-1">
              {(chatTree?.folders || []).map((folder) => (
                <div key={folder.id} className="select-none">
                  {/* Folder Row */}
                  <div className="group flex items-center gap-1 rounded-md px-1.5 py-1 text-xs font-semibold text-slate-600 hover:bg-slate-100/90 hover:text-slate-900">
                    <button
                      onClick={() => handleToggleFolderCollapse(folder.id, folder.collapsed)}
                      className="flex min-w-0 flex-1 items-center gap-1.5 text-left"
                    >
                      {folder.collapsed ? (
                        <ChevronRight className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                      )}
                      {folder.collapsed ? (
                        <Folder className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                      ) : (
                        <FolderOpen className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
                      )}
                      {renamingFolderId === folder.id ? (
                        <input
                          autoFocus
                          value={renameFolderDraft}
                          onClick={(e) => e.stopPropagation()}
                          onChange={(e) => setRenameFolderDraft(e.target.value)}
                          onBlur={() => handleRenameFolder(folder.id)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') handleRenameFolder(folder.id)
                            if (e.key === 'Escape') setRenamingFolderId(null)
                          }}
                          className="min-w-0 flex-1 rounded border border-emerald-400 bg-white px-1 py-0.5 text-xs font-semibold text-slate-900 focus:outline-none"
                        />
                      ) : (
                        <span className="truncate">{folder.name}</span>
                      )}
                    </button>
                    <span className="text-[10px] font-normal text-slate-400 group-hover:hidden">
                      {folder.sessions.length}
                    </span>
                    <div className="hidden shrink-0 items-center gap-0.5 group-hover:flex">
                      <button
                        onClick={() => handleNewChatInFolder(folder.id)}
                        title="이 폴더에 새 대화 추가"
                        className="rounded p-0.5 text-slate-400 hover:bg-emerald-100 hover:text-emerald-700"
                      >
                        <MessageSquarePlus className="h-3 w-3" />
                      </button>
                      <button
                        onClick={() => {
                          setRenamingFolderId(folder.id)
                          setRenameFolderDraft(folder.name)
                        }}
                        title="폴더 이름 변경"
                        className="rounded p-0.5 text-slate-400 hover:bg-slate-200 hover:text-slate-700"
                      >
                        <Pencil className="h-3 w-3" />
                      </button>
                      <button
                        onClick={() => handleDeleteFolder(folder.id, folder.name)}
                        title="폴더 삭제"
                        className="rounded p-0.5 text-slate-400 hover:bg-rose-100 hover:text-rose-600"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>

                  {/* Nested Chat Sessions */}
                  {!folder.collapsed && (
                    <div className="ml-3 mt-0.5 space-y-0.5 border-l border-slate-200 pl-2">
                      {folder.sessions.length === 0 ? (
                        <button
                          onClick={() => handleNewChatInFolder(folder.id)}
                          className="w-full rounded-md px-2 py-1 text-left text-[11px] text-slate-400 hover:bg-slate-50 hover:text-emerald-700"
                        >
                          + 새 대화 시작
                        </button>
                      ) : (
                        folder.sessions.map((sess) => {
                          const isSelected = chatPanelOpen && activeChatSessionId === sess.id
                          return (
                            <div
                              key={sess.id}
                              className={`group flex items-center gap-1 rounded-md px-2 py-1.5 text-xs transition ${
                                isSelected
                                  ? 'bg-emerald-50 font-bold text-emerald-900 ring-1 ring-emerald-200/80'
                                  : 'font-medium text-slate-600 hover:bg-slate-100/80 hover:text-slate-900'
                              }`}
                            >
                              <button
                                onClick={() => openChatSession(sess.id)}
                                className="flex min-w-0 flex-1 items-center gap-1.5 text-left"
                              >
                                <MessageSquare
                                  className={`h-3 w-3 shrink-0 ${
                                    isSelected ? 'text-emerald-700' : 'text-slate-400'
                                  }`}
                                />
                                <span className="truncate">{sess.title}</span>
                              </button>
                              <div className="flex shrink-0 items-center gap-1">
                                {sess.pinned_count > 0 && (
                                  <span title={`고정 지침 ${sess.pinned_count}건`} className="text-amber-500">
                                    <Pin className="h-2.5 w-2.5" />
                                  </span>
                                )}
                                {sess.include_in_spec && (
                                  <span
                                    title="시방서 작성 자동 반영 ON"
                                    className="h-1.5 w-1.5 rounded-full bg-emerald-500"
                                  />
                                )}
                                <button
                                  onClick={() => handleDeleteSession(sess.id, sess.title)}
                                  title="대화 삭제"
                                  className="hidden rounded p-0.5 text-slate-400 hover:bg-rose-100 hover:text-rose-600 group-hover:inline-flex"
                                >
                                  <Trash2 className="h-3 w-3" />
                                </button>
                              </div>
                            </div>
                          )
                        })
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </nav>

        {/* Bottom Progress Summary */}
        <div className="border-t border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
          <div className="flex items-center justify-between font-semibold">
            <span className="flex items-center gap-1.5">
              <Layers className="h-3.5 w-3.5 text-emerald-700" />
              전체 승인 진행률
            </span>
            <span>{totalUnits ? Math.round((approvedUnits / totalUnits) * 100) : 0}%</span>
          </div>
          <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-200">
            <div
              className="h-full rounded-full bg-emerald-600 transition-all"
              style={{ width: `${totalUnits ? (approvedUnits / totalUnits) * 100 : 0}%` }}
            />
          </div>
          <div className="mt-2 flex items-center justify-between">
            <p className="text-[11px] text-slate-400">자동 저장 · SQLite</p>
            <button
              onClick={handleShutdown}
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-semibold text-slate-600 hover:border-rose-300 hover:bg-rose-50 hover:text-rose-700"
              title="백그라운드 로컬 서버 안전 종료"
            >
              <Power className="h-3 w-3" />서버 종료
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="min-w-0 flex-1 overflow-x-hidden">
        {toast && (
          <div className="fixed right-5 top-5 z-50 flex items-center gap-3 rounded-xl border px-4 py-3 text-sm font-medium shadow-lg bg-white border-slate-200">
            <span
              className={`h-2.5 w-2.5 rounded-full ${
                toast.type === 'success'
                  ? 'bg-emerald-500'
                  : toast.type === 'error'
                  ? 'bg-rose-500'
                  : 'bg-sky-500'
              }`}
            />
            <span className="text-slate-800">{toast.message}</span>
            <button onClick={clearToast} className="text-xs text-slate-400 hover:text-slate-700">
              닫기
            </button>
          </div>
        )}
        <div className="mx-auto max-w-7xl px-6 py-6">
          <Outlet />
        </div>
      </main>

      {/* Google Flow-style Right AI Chat Panel */}
      <AiChatRightPanel />

      <NewProjectModal open={newModalOpen} onClose={() => setNewModalOpen(false)} />
    </div>
  )
}
