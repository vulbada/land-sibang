import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  BookOpen,
  Check,
  CheckCircle2,
  ClipboardList,
  Download,
  ExternalLink,
  Eye,
  FileCode2,
  FileText,
  FolderOpen,
  HardDrive,
  Link2,
  Loader2,
  Paperclip,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  Save,
  Sparkles,
  Terminal,
  Trash2,
  Unlink,
  Wand2,
  X,
} from 'lucide-react'
import { api, consumeSsePost, triggerDownload } from '../api/client'
import { FolderBrowserModal } from '../components/FolderBrowserModal'
import { broadcastSync, useAppStore } from '../stores/appStore'
import type { ReferenceLogItem, SpecialSectionItem } from '../types'

function formatBytes(bytes: number): string {
  if (!bytes) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export function SpecialSpecsPage() {
  const navigate = useNavigate()
  const {
    specialSpecs,
    settings,
    workingSpecialId,
    setWorkingSpecialId,
    refreshSpecialSpecs,
    refreshExports,
    notify,
  } = useAppStore()

  // Folder linking & chapter title
  const [chapterTitleInput, setChapterTitleInput] = useState('특기시방서')
  const [savingTitle, setSavingTitle] = useState(false)
  const [folderInput, setFolderInput] = useState('')
  const [linking, setLinking] = useState(false)
  const [folderBrowserOpen, setFolderBrowserOpen] = useState(false)
  const [filesExpanded, setFilesExpanded] = useState(true)
  const [suggesting, setSuggesting] = useState(false)

  // File preview modal
  const [previewModal, setPreviewModal] = useState<{
    file_name: string
    rel_path: string
    ext: string
    warning_msg: string
    extracted_text: string
  } | null>(null)
  const [loadingPreview, setLoadingPreview] = useState(false)

  // Quick-add new section form
  const [newTitle, setNewTitle] = useState('')
  const [newDesc, setNewDesc] = useState('')
  const [newMappedFiles, setNewMappedFiles] = useState<string[]>([])
  const [addingSection, setAddingSection] = useState(false)

  // Inline edit section metadata
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editTitle, setEditTitle] = useState('')
  const [editDesc, setEditDesc] = useState('')
  const [editMapped, setEditMapped] = useState<string[]>([])
  const [savingEdit, setSavingEdit] = useState(false)

  // File mapping picker modal (shared for new section or existing section)
  const [mappingModalTarget, setMappingModalTarget] = useState<'new' | number | null>(null)
  const [mappingDraft, setMappingDraft] = useState<string[]>([])

  // Live SSE generation state
  const [activeGenId, setActiveGenId] = useState<number | null>(null)
  const [progress, setProgress] = useState(0)
  const [stageMsg, setStageMsg] = useState('')
  const [liveLogs, setLiveLogs] = useState<ReferenceLogItem[]>([])
  const [liveText, setLiveText] = useState('')

  // Export all special specs
  const [exportingAllFmt, setExportingAllFmt] = useState<string | null>(null)

  useEffect(() => {
    refreshSpecialSpecs().catch(() => {})
  }, [refreshSpecialSpecs])

  useEffect(() => {
    if (specialSpecs) {
      setChapterTitleInput(specialSpecs.chapter_title || '특기시방서')
      setFolderInput(specialSpecs.source_dir || '')
    }
  }, [specialSpecs])

  const sections = specialSpecs?.sections || []
  const files = specialSpecs?.files || []
  const draftedCount = sections.filter((s) => (s.content_length || 0) > 0).length
  const approvedCount = sections.filter((s) => s.status === 'approved').length

  const handleSaveChapterTitle = async () => {
    const trimmed = chapterTitleInput.trim() || '특기시방서'
    setSavingTitle(true)
    try {
      await api.updateSpecialConfig({ chapter_title: trimmed, scan: false })
      await refreshSpecialSpecs()
      broadcastSync('special')
      notify(`특기시방서 장 제목이 "${trimmed}"(으)로 저장되었습니다.`, 'success')
    } catch (e: any) {
      notify(e?.message || '장 제목 저장 실패', 'error')
    } finally {
      setSavingTitle(false)
    }
  }

  const handleLinkFolder = async (targetPath?: string) => {
    const p = (targetPath ?? folderInput).trim()
    if (!p) {
      notify('연결할 특기 시방 원문자료 폴더 경로를 입력하거나 선택해 주세요.', 'error')
      return
    }
    setLinking(true)
    try {
      const updated = await api.updateSpecialConfig({
        source_dir: p,
        include_subfolders: specialSpecs?.include_subfolders ?? true,
        scan: true,
      })
      await refreshSpecialSpecs()
      broadcastSync('special')
      notify(`특기 시방 원문자료 폴더 연결 완료 (${updated.files.length}개 파일 스캔됨)`, 'success')
    } catch (e: any) {
      notify(e?.message || '특기 시방 원문자료 폴더 연결 실패', 'error')
    } finally {
      setLinking(false)
    }
  }

  const handleBrowseNative = async () => {
    try {
      const res = await api.browseSpecialFolder(folderInput || specialSpecs?.default_source_dir || undefined)
      if (!res.cancelled && res.path) {
        setFolderInput(res.path)
        await handleLinkFolder(res.path)
      }
    } catch {
      setFolderBrowserOpen(true)
    }
  }

  const handleRescan = async (force = false) => {
    if (!specialSpecs?.linked) {
      notify('먼저 특기 시방 원문자료 폴더를 연결해 주세요.', 'error')
      return
    }
    setLinking(true)
    try {
      const updated = await api.scanSpecialFolder(force)
      await refreshSpecialSpecs()
      broadcastSync('special')
      notify(`특기 시방 원문자료 폴더 새로고침 완료 (총 ${updated.files.length}개 파일)`, 'success')
    } catch (e: any) {
      notify(e?.message || '원문자료 폴더 새로고침 실패', 'error')
    } finally {
      setLinking(false)
    }
  }

  const handleToggleSubfolders = async (checked: boolean) => {
    setLinking(true)
    try {
      await api.updateSpecialConfig({ include_subfolders: checked, scan: Boolean(specialSpecs?.linked) })
      await refreshSpecialSpecs()
      broadcastSync('special')
    } catch (e: any) {
      notify(e?.message || '하위 폴더 옵션 변경 실패', 'error')
    } finally {
      setLinking(false)
    }
  }

  const handleUnlink = async () => {
    setLinking(true)
    try {
      await api.updateSpecialConfig({ source_dir: '', scan: false })
      await refreshSpecialSpecs()
      broadcastSync('special')
      notify('특기 시방 원문자료 폴더 링크를 해제했습니다.', 'info')
    } catch (e: any) {
      notify(e?.message || '폴더 링크 해제 실패', 'error')
    } finally {
      setLinking(false)
    }
  }

  const handlePreviewFile = async (fileId: number) => {
    setLoadingPreview(true)
    try {
      const data = await api.previewSpecialFile(fileId)
      setPreviewModal(data)
    } catch (e: any) {
      notify(e?.message || '원문자료 미리보기 실패', 'error')
    } finally {
      setLoadingPreview(false)
    }
  }

  const handleSuggestSections = async () => {
    if (files.length === 0) {
      notify('연결된 특기 시방 원문자료 폴더에 파일이 없습니다.', 'error')
      return
    }
    setSuggesting(true)
    try {
      const before = sections.length
      const updated = await api.suggestSpecialSections()
      await refreshSpecialSpecs()
      broadcastSync('special')
      const added = updated.sections.length - before
      notify(
        added > 0
          ? `원문자료 파일명 기반으로 특기시방서 ${added}개 절을 자동 추가했습니다.`
          : '이미 원문자료 기반 절이 모두 추가되어 있습니다.',
        added > 0 ? 'success' : 'info'
      )
    } catch (e: any) {
      notify(e?.message || '절 자동 추천 실패', 'error')
    } finally {
      setSuggesting(false)
    }
  }

  const handleAddSection = async () => {
    const title = newTitle.trim()
    if (!title) {
      notify('추가할 특기시방서 절 제목을 입력해 주세요.', 'error')
      return
    }
    setAddingSection(true)
    try {
      const created = await api.createSpecialSection({
        title,
        description: newDesc.trim(),
        mapped_files: newMappedFiles,
      })
      setNewTitle('')
      setNewDesc('')
      setNewMappedFiles([])
      await refreshSpecialSpecs()
      setWorkingSpecialId(created.id, true)
      broadcastSync('special')
      notify(`제${created.section_no}절 "${created.title}" 항목이 추가되었습니다.`, 'success')
    } catch (e: any) {
      notify(e?.message || '절 추가 실패', 'error')
    } finally {
      setAddingSection(false)
    }
  }

  const startEditing = (sec: SpecialSectionItem) => {
    setEditingId(sec.id)
    setEditTitle(sec.title)
    setEditDesc(sec.description || '')
    setEditMapped(sec.mapped_files || [])
  }

  const cancelEditing = () => {
    setEditingId(null)
    setEditTitle('')
    setEditDesc('')
    setEditMapped([])
  }

  const handleSaveEdit = async (sectionId: number) => {
    if (!editTitle.trim()) {
      notify('절 제목은 비워둘 수 없습니다.', 'error')
      return
    }
    setSavingEdit(true)
    try {
      await api.updateSpecialSectionMeta(sectionId, {
        title: editTitle.trim(),
        description: editDesc.trim(),
        mapped_files: editMapped,
      })
      await refreshSpecialSpecs()
      broadcastSync('special')
      cancelEditing()
      notify('절 항목 정보가 수정되었습니다.', 'success')
    } catch (e: any) {
      notify(e?.message || '절 수정 실패', 'error')
    } finally {
      setSavingEdit(false)
    }
  }

  const handleDeleteSection = async (sec: SpecialSectionItem) => {
    if (!window.confirm(`제${sec.section_no}절 "${sec.title}" 항목과 작성된 본문을 삭제할까요?`)) return
    try {
      await api.deleteSpecialSection(sec.id)
      if (workingSpecialId === sec.id) setWorkingSpecialId(null, true)
      await refreshSpecialSpecs()
      broadcastSync('special')
      notify(`"${sec.title}" 절이 삭제되었습니다.`, 'info')
    } catch (e: any) {
      notify(e?.message || '절 삭제 실패', 'error')
    }
  }

  const handleMoveSection = async (index: number, delta: -1 | 1) => {
    const nextIdx = index + delta
    if (nextIdx < 0 || nextIdx >= sections.length) return
    const nextOrder = [...sections]
    const [moved] = nextOrder.splice(index, 1)
    nextOrder.splice(nextIdx, 0, moved)
    try {
      await api.reorderSpecialSections(nextOrder.map((s) => s.id))
      await refreshSpecialSpecs()
      broadcastSync('special')
    } catch (e: any) {
      notify(e?.message || '순서 변경 실패', 'error')
    }
  }

  const openMappingModal = (target: 'new' | SpecialSectionItem) => {
    if (target === 'new') {
      setMappingModalTarget('new')
      setMappingDraft([...newMappedFiles])
    } else {
      setMappingModalTarget(target.id)
      setMappingDraft(editingId === target.id ? [...editMapped] : [...(target.mapped_files || [])])
    }
  }

  const toggleMappingDraft = (relPath: string) => {
    setMappingDraft((prev) => (prev.includes(relPath) ? prev.filter((p) => p !== relPath) : [...prev, relPath]))
  }

  const applyMappingModal = async () => {
    if (mappingModalTarget === 'new') {
      setNewMappedFiles(mappingDraft)
      setMappingModalTarget(null)
      return
    }
    if (typeof mappingModalTarget === 'number') {
      if (editingId === mappingModalTarget) {
        setEditMapped(mappingDraft)
        setMappingModalTarget(null)
        return
      }
      try {
        await api.updateSpecialSectionMeta(mappingModalTarget, { mapped_files: mappingDraft })
        await refreshSpecialSpecs()
        broadcastSync('special')
        notify('참조 특기 원문자료 매핑이 저장되었습니다.', 'success')
      } catch (e: any) {
        notify(e?.message || '원문자료 매핑 저장 실패', 'error')
      }
      setMappingModalTarget(null)
    }
  }

  const openEditorWindow = (sec: SpecialSectionItem) => {
    setWorkingSpecialId(sec.id, true)
    const win = window.open(
      `/editor/special/${sec.id}`,
      `landscape-special-editor-${sec.id}`,
      'width=1440,height=920,resizable=yes,scrollbars=yes'
    )
    if (!win) {
      navigate(`/editor/special/${sec.id}`)
    }
  }

  const openFullscreenEditor = (sec: SpecialSectionItem) => {
    setWorkingSpecialId(sec.id, true)
    navigate(`/editor/special/${sec.id}`)
  }

  const handleGenerateSection = async (sec: SpecialSectionItem) => {
    setWorkingSpecialId(sec.id, true)
    setActiveGenId(sec.id)
    setProgress(5)
    setStageMsg(`제${sec.section_no}절 ${sec.title} 원문자료 분석 준비 중...`)
    setLiveLogs([])
    setLiveText('')

    try {
      await consumeSsePost(`/api/special-specs/sections/${sec.id}/generate-stream`, undefined, (event, data) => {
        if (event === 'progress') {
          setProgress(data.percent ?? 0)
          setStageMsg(data.stage ?? '')
        } else if (event === 'log') {
          setLiveLogs((prev) => [...prev, data])
        } else if (event === 'chunk') {
          setLiveText((prev) => prev + (data.text || ''))
        } else if (event === 'error') {
          notify(data.message || '특기시방서 생성 중 오류 발생', 'error')
        } else if (event === 'done') {
          notify(`제${sec.section_no}절 "${sec.title}" 특기시방서 초안 작성이 완료되었습니다!`, 'success')
        }
      })
      await refreshSpecialSpecs()
      broadcastSync('special')
    } catch (e: any) {
      notify(e?.message || 'SSE 스트리밍 연결 실패', 'error')
    } finally {
      setActiveGenId(null)
    }
  }

  const handleExportAll = async (fmt: 'hwpx' | 'docx' | 'pdf') => {
    if (draftedCount === 0) {
      notify('내보낼 작성된 특기시방서 절이 없습니다.', 'error')
      return
    }
    setExportingAllFmt(fmt)
    try {
      const res = await api.exportSpecialAll(fmt, settings?.default_font, settings?.page_orientation)
      await refreshExports()
      broadcastSync('exports')
      triggerDownload(res.download_url, res.export.file_name)
      notify(
        `${res.export.file_name} 내보내기 완료 (${res.section_count}개 절 통합 · ./output/special/ 저장됨)`,
        'success'
      )
    } catch (e: any) {
      notify(e?.message || '특기시방서 전체 내보내기 실패', 'error')
    } finally {
      setExportingAllFmt(null)
    }
  }

  const statusBadge = (status: SpecialSectionItem['status'], isGenerating: boolean) => {
    if (isGenerating || status === 'generating')
      return (
        <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-600 px-2.5 py-0.5 text-xs font-bold text-white shadow-sm">
          <span className="h-2 w-2 animate-ping rounded-full bg-white" />
          작성 진행 중
        </span>
      )
    if (status === 'approved')
      return <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-bold text-emerald-800">승인완료</span>
    if (status === 'draft')
      return <span className="rounded-full bg-sky-100 px-2.5 py-0.5 text-xs font-bold text-sky-800">검토대기</span>
    return <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-600">미작성</span>
  }

  const nextPendingIdx = sections.findIndex((s) => s.status !== 'approved')

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-emerald-700">
            Step 4 · 특기 시방 원문자료 연동 및 절별 특기시방서 작성
          </span>
          <h2 className="mt-0.5 text-2xl font-extrabold text-slate-900">특기 시방서 작성</h2>
          <p className="mt-1 text-sm text-slate-500">
            관급자재 규격서·특수공법·제작설치 시설물 등{' '}
            <strong className="text-slate-700">&lsquo;특기 시방 원문자료&rsquo;</strong> 폴더를 연결하고, 항목별 절을
            추가·수정하여 원문 근거 기반의 특기시방서를 작성합니다.
          </p>
        </div>

        {/* Standalone Special Specs Export */}
        <div className="flex flex-wrap items-center gap-1.5">
          {(['hwpx', 'docx', 'pdf'] as const).map((fmt) => (
            <button
              key={fmt}
              onClick={() => handleExportAll(fmt)}
              disabled={draftedCount === 0 || exportingAllFmt !== null}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-bold shadow-sm transition disabled:opacity-40 ${
                fmt === 'hwpx'
                  ? 'bg-sky-700 text-white hover:bg-sky-800'
                  : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
              }`}
              title={`작성된 특기시방서 ${draftedCount}개 절 전체를 .${fmt} 파일로 내보내기`}
            >
              {exportingAllFmt === fmt ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Download className="h-3.5 w-3.5" />
              )}
              특기시방 전체 .{fmt}
            </button>
          ))}
        </div>
      </div>

      {/* 1. '특기 시방 원문자료' Folder Linking Card */}
      <section className="rounded-xl border border-indigo-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200">
              <Link2 className="h-4 w-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-extrabold text-slate-900">특기 시방 원문자료 폴더 링크</h3>
                {specialSpecs?.linked ? (
                  specialSpecs.exists ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-bold text-emerald-800">
                      <CheckCircle2 className="h-3 w-3" />
                      연결됨 · {files.length}개 파일
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded-full bg-rose-100 px-2 py-0.5 text-[11px] font-bold text-rose-700">
                      <AlertTriangle className="h-3 w-3" />
                      폴더 경로 확인 필요
                    </span>
                  )
                ) : (
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-500">
                    미연결
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-500">
                규격서·시방서·카탈로그·견적서 등(.hwpx, .hwp, .pdf, .docx, .xlsx, .xls, .txt)이 담긴 폴더를 링크하면 각
                절 작성 시 AI가 원문 내용을 참조합니다.
              </p>
            </div>
          </div>

          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700">
            <input
              type="checkbox"
              checked={specialSpecs?.include_subfolders ?? true}
              onChange={(e) => handleToggleSubfolders(e.target.checked)}
              disabled={linking}
              className="h-3.5 w-3.5 rounded text-indigo-600"
            />
            하위 폴더 포함
          </label>
        </div>

        {/* Folder Input & Controls */}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <input
            value={folderInput}
            onChange={(e) => setFolderInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && !linking && handleLinkFolder()}
            placeholder={specialSpecs?.default_source_dir || '예: E:\\조경공사\\특기 시방 원문자료'}
            className="min-w-[260px] flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 font-mono text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
          />
          <button
            onClick={() => handleLinkFolder()}
            disabled={linking || !folderInput.trim()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-bold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-45"
          >
            {linking ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Link2 className="h-3.5 w-3.5" />}
            폴더 연결
          </button>
          <button
            onClick={handleBrowseNative}
            disabled={linking}
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-300 bg-indigo-50 px-3 py-2 text-xs font-bold text-indigo-800 hover:bg-indigo-100 disabled:opacity-45"
            title="Windows 탐색기 폴더 선택 창 열기"
          >
            <FolderOpen className="h-3.5 w-3.5" />
            OS 폴더 선택
          </button>
          <button
            onClick={() => setFolderBrowserOpen(true)}
            disabled={linking}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-45"
            title="웹 폴더 탐색기 열기"
          >
            <HardDrive className="h-3.5 w-3.5" />
            웹 폴더 탐색
          </button>
          <button
            onClick={() => handleRescan(false)}
            disabled={linking || !specialSpecs?.linked}
            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs font-bold text-emerald-800 hover:bg-emerald-100 disabled:opacity-40"
            title="연결된 특기 시방 원문자료 폴더 새로고침"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${linking ? 'animate-spin' : ''}`} />
            원문 새로고침
          </button>
          {!specialSpecs?.linked && specialSpecs?.default_source_dir && (
            <button
              onClick={() => {
                setFolderInput(specialSpecs.default_source_dir)
                handleLinkFolder(specialSpecs.default_source_dir)
              }}
              disabled={linking}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100"
            >
              기본 폴더 연결
            </button>
          )}
          {specialSpecs?.linked && (
            <button
              onClick={handleUnlink}
              disabled={linking}
              className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100"
              title="특기 시방 원문자료 폴더 링크 해제"
            >
              <Unlink className="h-3.5 w-3.5" />
              해제
            </button>
          )}
        </div>

        {/* Scanned Source Files List */}
        {specialSpecs?.linked && (
          <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50/70">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-3.5 py-2.5">
              <button
                onClick={() => setFilesExpanded((v) => !v)}
                className="flex items-center gap-2 text-xs font-bold text-slate-700 hover:text-slate-900"
              >
                <FileText className="h-3.5 w-3.5 text-indigo-600" />
                <span>
                  스캔된 특기 시방 원문자료 ({files.length}개) — {filesExpanded ? '접기' : '펼치기'}
                </span>
              </button>

              <button
                onClick={handleSuggestSections}
                disabled={suggesting || files.length === 0}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-bold text-white shadow-sm hover:bg-emerald-800 disabled:opacity-45"
              >
                {suggesting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Wand2 className="h-3.5 w-3.5" />}
                원문 파일 기반 절 자동 추천
              </button>
            </div>

            {filesExpanded && (
              <div className="max-h-52 overflow-y-auto p-2">
                {files.length === 0 ? (
                  <p className="py-5 text-center text-xs text-slate-400">
                    연결된 폴더에 지원하는 문서 파일(.hwpx, .hwp, .pdf, .docx, .xlsx, .xls, .txt)이 없습니다.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                    {files.map((f) => (
                      <div
                        key={f.id}
                        className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5">
                            <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase text-white">
                              {f.ext.replace('.', '')}
                            </span>
                            <span className="truncate font-semibold text-slate-800" title={f.rel_path}>
                              {f.rel_path}
                            </span>
                          </div>
                          <div className="mt-0.5 flex items-center gap-2 text-[11px] text-slate-400">
                            <span>{formatBytes(f.size_bytes)}</span>
                            <span>·</span>
                            <span>추출 {(f.text_length || 0).toLocaleString()}자</span>
                            {f.parse_status === 'warning' && (
                              <span className="font-semibold text-amber-600">주의</span>
                            )}
                            {f.parse_status === 'error' && (
                              <span className="font-semibold text-rose-600">오류</span>
                            )}
                          </div>
                        </div>
                        <button
                          onClick={() => handlePreviewFile(f.id)}
                          disabled={loadingPreview}
                          className="shrink-0 rounded-md border border-slate-200 p-1.5 text-slate-500 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
                          title="원문자료 추출 텍스트 미리보기"
                        >
                          <Eye className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </section>

      {/* 2. Chapter Title & Add New Section Bar */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <div className="flex flex-wrap items-center gap-2">
            <ClipboardList className="h-4 w-4 text-emerald-700" />
            <span className="text-xs font-bold text-slate-500">특기시방서 장 제목:</span>
            <input
              value={chapterTitleInput}
              onChange={(e) => setChapterTitleInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSaveChapterTitle()}
              className="w-56 rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-bold text-slate-900 focus:border-emerald-600 focus:outline-none"
            />
            <button
              onClick={handleSaveChapterTitle}
              disabled={savingTitle}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-45"
            >
              <Save className="h-3 w-3" />
              제목 저장
            </button>
          </div>
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <span>총 {sections.length}개 절</span>
            <span>·</span>
            <span>초안 {draftedCount}개</span>
            <span>·</span>
            <span className="font-bold text-emerald-700">승인완료 {approvedCount}개</span>
          </div>
        </div>

        {/* Add Section Form */}
        <div className="mt-4">
          <div className="mb-2 text-xs font-bold text-slate-700">새 특기시방 항목(절) 추가</div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && !addingSection && handleAddSection()}
              placeholder="절 제목 입력 (예: 조합놀이대 제작·설치, 스마트 퍼걸러, 친환경 목재데크)"
              className="min-w-[230px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-emerald-600 focus:outline-none"
            />
            <input
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && !addingSection && handleAddSection()}
              placeholder="세부 요구사항 / 특기 메모 (선택)"
              className="min-w-[210px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-emerald-600 focus:outline-none"
            />
            <button
              type="button"
              onClick={() => openMappingModal('new')}
              disabled={files.length === 0}
              className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-300 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-800 hover:bg-indigo-100 disabled:opacity-40"
              title="이 절에 우선 참조할 특기 시방 원문자료 파일 지정"
            >
              <Paperclip className="h-3.5 w-3.5" />
              원문 지정 ({newMappedFiles.length})
            </button>
            <button
              type="button"
              onClick={handleAddSection}
              disabled={addingSection || !newTitle.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-bold text-white shadow-sm hover:bg-emerald-700 disabled:opacity-45"
            >
              {addingSection ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
              절 추가
            </button>
          </div>
          {newMappedFiles.length > 0 && (
            <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px]">
              <span className="font-semibold text-slate-400">지정된 원문자료:</span>
              {newMappedFiles.map((f) => (
                <span
                  key={f}
                  className="inline-flex items-center gap-1 rounded bg-indigo-50 px-2 py-0.5 font-medium text-indigo-800 ring-1 ring-indigo-200"
                >
                  {f}
                  <button
                    onClick={() => setNewMappedFiles((prev) => prev.filter((x) => x !== f))}
                    className="text-indigo-500 hover:text-indigo-900"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* 3. Live SSE Generation Stream Panel */}
      {activeGenId !== null && (
        <section className="rounded-xl border-2 border-emerald-400 bg-slate-950 p-5 text-slate-100 shadow-lg">
          <div className="flex items-center justify-between text-sm font-bold">
            <span className="flex items-center gap-2 text-emerald-400">
              <RefreshCw className="h-4 w-4 animate-spin" />
              {stageMsg}
            </span>
            <span className="font-mono text-emerald-300">{progress}%</span>
          </div>
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-800">
            <div
              className="h-full rounded-full bg-emerald-500 transition-all duration-300"
              style={{ width: `${progress}%` }}
            />
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg bg-slate-900 p-3">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-bold text-slate-400">
                <Terminal className="h-3.5 w-3.5" />
                참조 특기 시방 원문자료 실시간 로그
              </div>
              <div className="max-h-48 space-y-1 overflow-y-auto font-mono text-[11px]">
                {liveLogs.map((l, idx) => (
                  <div key={idx} className={l.type === 'warning' ? 'text-amber-300' : 'text-emerald-300'}>
                    • {l.message}
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-lg bg-slate-900 p-3">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-bold text-slate-400">
                <FileCode2 className="h-3.5 w-3.5" />
                생성 본문 스트리밍
              </div>
              <pre className="max-h-48 overflow-y-auto whitespace-pre-wrap font-mono text-[11px] text-slate-200">
                {liveText || '생성 대기 중...'}
              </pre>
            </div>
          </div>
        </section>
      )}

      {/* 4. Special Specification Section Cards */}
      {sections.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <ClipboardList className="mx-auto h-10 w-10 text-slate-300" />
          <h3 className="mt-3 text-sm font-bold text-slate-800">아직 등록된 특기시방서 절이 없습니다</h3>
          <p className="mt-1 text-xs text-slate-500">
            위에서 <strong>&lsquo;특기 시방 원문자료&rsquo;</strong> 폴더를 연결한 뒤{' '}
            <strong>[원문 파일 기반 절 자동 추천]</strong>을 누르거나, 직접 절 제목을 입력해 추가하세요.
          </p>
        </div>
      ) : (
        <div className="space-y-3.5">
          {sections.map((sec, idx) => {
            const isGenerating = activeGenId === sec.id || sec.status === 'generating'
            const isWorking = workingSpecialId === sec.id
            const isRecommendedNext = idx === nextPendingIdx
            const isHighlighted = isGenerating || isWorking || (workingSpecialId === null && isRecommendedNext)
            const hasDraft = (sec.content_length || 0) > 0
            const isEditing = editingId === sec.id

            const cardStyle = isGenerating
              ? 'border-2 border-emerald-500 border-l-[6px] border-l-emerald-600 bg-emerald-50/80 shadow-lg ring-4 ring-emerald-200/70'
              : isWorking
              ? 'border-2 border-indigo-500 border-l-[6px] border-l-indigo-600 bg-indigo-50/60 shadow-md ring-2 ring-indigo-200'
              : isHighlighted
              ? 'border border-emerald-400 border-l-[6px] border-l-emerald-500 bg-emerald-50/30 shadow-sm ring-1 ring-emerald-200'
              : sec.status === 'approved'
              ? 'border border-slate-200 border-l-[4px] border-l-emerald-400 bg-white shadow-sm'
              : 'border border-slate-200 bg-white shadow-sm hover:border-slate-300'

            return (
              <div
                key={sec.id}
                onClick={() => setWorkingSpecialId(sec.id, true)}
                className={`cursor-pointer rounded-xl p-5 transition-all duration-200 ${cardStyle}`}
              >
                {/* Top Header Row + Meta Controls */}
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 flex-1 space-y-2">
                    {isEditing ? (
                      <div onClick={(e) => e.stopPropagation()} className="space-y-2.5 rounded-lg bg-white p-3 ring-1 ring-indigo-200">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="rounded-md bg-indigo-700 px-2 py-0.5 text-xs font-bold text-white">
                            제{sec.section_no}절 수정
                          </span>
                          <input
                            value={editTitle}
                            onChange={(e) => setEditTitle(e.target.value)}
                            className="min-w-[200px] flex-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-bold text-slate-900 focus:border-indigo-500 focus:outline-none"
                            placeholder="절 제목"
                          />
                        </div>
                        <input
                          value={editDesc}
                          onChange={(e) => setEditDesc(e.target.value)}
                          className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs text-slate-700 focus:border-indigo-500 focus:outline-none"
                          placeholder="세부 요구사항 / 특기 메모"
                        />
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <button
                            type="button"
                            onClick={() => openMappingModal(sec)}
                            disabled={files.length === 0}
                            className="inline-flex items-center gap-1 rounded-lg border border-indigo-300 bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-800 hover:bg-indigo-100 disabled:opacity-40"
                          >
                            <Paperclip className="h-3 w-3" />
                            참조 원문자료 선택 ({editMapped.length}개)
                          </button>
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={cancelEditing}
                              className="rounded-lg border border-slate-300 bg-white px-3 py-1 text-xs font-semibold text-slate-600 hover:bg-slate-100"
                            >
                              취소
                            </button>
                            <button
                              type="button"
                              onClick={() => handleSaveEdit(sec.id)}
                              disabled={savingEdit}
                              className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1 text-xs font-bold text-white hover:bg-indigo-700 disabled:opacity-45"
                            >
                              <Check className="h-3.5 w-3.5" />
                              수정 저장
                            </button>
                          </div>
                        </div>
                      </div>
                    ) : (
                      <>
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`rounded-md px-2.5 py-0.5 text-xs font-bold text-white ${
                              isGenerating ? 'bg-emerald-700' : isWorking ? 'bg-indigo-700' : 'bg-slate-900'
                            }`}
                          >
                            제{sec.section_no}절
                          </span>
                          <h3 className="text-base font-extrabold text-slate-900">{sec.title}</h3>
                          {statusBadge(sec.status, isGenerating)}

                          {isGenerating && (
                            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-extrabold text-emerald-900 ring-1 ring-emerald-300">
                              <RefreshCw className="h-3 w-3 animate-spin" />
                              {progress}% · {stageMsg || '작성 중'}
                            </span>
                          )}

                          {!isGenerating && isWorking && (
                            <span className="inline-flex items-center gap-1 rounded-full bg-indigo-600 px-2.5 py-0.5 text-[11px] font-bold text-white shadow-sm">
                              <Sparkles className="h-3 w-3" />
                              현재 작업 중인 절
                            </span>
                          )}

                          {!isGenerating && !isWorking && isRecommendedNext && (
                            <span className="rounded-full bg-emerald-600 px-2 py-0.5 text-[10px] font-bold text-white">
                              다음 작성 권장
                            </span>
                          )}
                        </div>

                        {sec.description && <p className="text-xs text-slate-600">{sec.description}</p>}
                      </>
                    )}

                    {/* Inline Progress Bar on Generating Section Card */}
                    {isGenerating && (
                      <div className="pt-1">
                        <div className="h-2 overflow-hidden rounded-full bg-emerald-200">
                          <div
                            className="h-full rounded-full bg-emerald-600 transition-all duration-300"
                            style={{ width: `${progress}%` }}
                          />
                        </div>
                      </div>
                    )}

                    {/* Mapped / Referenced Source Files */}
                    <div className="flex flex-wrap items-center gap-1.5 pt-0.5 text-[11px]">
                      <span className="font-semibold text-slate-400">참조 원문자료:</span>
                      {(sec.mapped_files || []).length > 0 ? (
                        sec.mapped_files.map((mf) => (
                          <span
                            key={mf}
                            className="rounded bg-indigo-50 px-2 py-0.5 font-medium text-indigo-800 ring-1 ring-indigo-200/80"
                          >
                            {mf}
                          </span>
                        ))
                      ) : (
                        <span className="text-slate-400">
                          {files.length > 0
                            ? '자동 키워드 매칭 (연결된 원문자료 폴더 전체에서 자동 탐색)'
                            : '연결된 원문자료 없음 (공사 도서 개요 기반 작성)'}
                        </span>
                      )}
                      {hasDraft && (
                        <span className="ml-1 text-slate-400">· 본문 {(sec.content_length || 0).toLocaleString()}자</span>
                      )}
                    </div>
                  </div>

                  {/* Right Corner Reorder / Edit / Mapping / Delete */}
                  {!isEditing && (
                    <div onClick={(e) => e.stopPropagation()} className="flex shrink-0 items-center gap-1">
                      <button
                        onClick={() => openMappingModal(sec)}
                        disabled={files.length === 0}
                        className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-500 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-35"
                        title="참조 원문자료 파일 지정"
                      >
                        <Paperclip className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => startEditing(sec)}
                        className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-500 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
                        title="절 제목·설명 수정"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => handleMoveSection(idx, -1)}
                        disabled={idx === 0}
                        className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-500 hover:bg-slate-100 disabled:opacity-30"
                        title="위로 이동"
                      >
                        <ArrowUp className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => handleMoveSection(idx, 1)}
                        disabled={idx === sections.length - 1}
                        className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-500 hover:bg-slate-100 disabled:opacity-30"
                        title="아래로 이동"
                      >
                        <ArrowDown className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => handleDeleteSection(sec)}
                        disabled={isGenerating}
                        className="rounded-lg border border-slate-200 bg-white p-1.5 text-slate-500 hover:border-rose-300 hover:bg-rose-50 hover:text-rose-700 disabled:opacity-35"
                        title="이 절 삭제"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  )}
                </div>

                {/* Dedicated Action Row:
                    - 미작성(!hasDraft): 좌정렬 (justify-start)
                    - 작성됨(hasDraft): 우정렬로 위치 이동 (justify-end) */}
                <div
                  onClick={(e) => e.stopPropagation()}
                  className={`mt-4 flex flex-wrap items-center gap-2 border-t pt-3 transition-all ${
                    isGenerating ? 'border-emerald-200' : isWorking ? 'border-indigo-200' : 'border-slate-100'
                  } ${hasDraft ? 'justify-end' : 'justify-start'}`}
                >
                  <button
                    onClick={() => handleGenerateSection(sec)}
                    disabled={activeGenId !== null}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-2 text-xs font-bold text-white shadow-sm hover:bg-emerald-800 disabled:opacity-40"
                  >
                    {isGenerating ? (
                      <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Play className="h-3.5 w-3.5" />
                    )}
                    {isGenerating ? '작성 진행 중...' : hasDraft ? '절 다시 작성' : '이 절 작성 시작'}
                  </button>

                  <button
                    onClick={() => openEditorWindow(sec)}
                    disabled={!hasDraft}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-bold text-white shadow-sm hover:bg-slate-800 disabled:opacity-35"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                    별도 창 미리보기·편집
                  </button>

                  <button
                    onClick={() => openFullscreenEditor(sec)}
                    disabled={!hasDraft}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-35"
                    title="현재 탭 전체화면으로 열기"
                  >
                    <BookOpen className="h-3.5 w-3.5" />
                    전체화면
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      )}

      {/* Web Folder Browser Modal */}
      <FolderBrowserModal
        open={folderBrowserOpen}
        title="특기 시방 원문자료 폴더 선택"
        initialPath={folderInput || specialSpecs?.default_source_dir || ''}
        onClose={() => setFolderBrowserOpen(false)}
        onSelect={(selected) => {
          setFolderInput(selected)
          handleLinkFolder(selected)
        }}
      />

      {/* Source File Mapping Picker Modal */}
      {mappingModalTarget !== null && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 p-4 backdrop-blur-sm">
          <div className="flex max-h-[82vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 bg-indigo-700 px-5 py-3.5 text-white">
              <div className="flex items-center gap-2">
                <Paperclip className="h-4 w-4" />
                <h3 className="text-sm font-extrabold">이 절에 참조할 특기 시방 원문자료 선택</h3>
              </div>
              <button
                onClick={() => setMappingModalTarget(null)}
                className="rounded-lg p-1 text-indigo-100 hover:bg-indigo-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-4">
              <p className="mb-3 text-xs text-slate-500">
                선택하지 않으면 절 제목·설명 키워드로 연결된 폴더 전체에서 자동 매칭합니다. 특정 규격서 파일을 직접
                지정하면 최우선으로 반영됩니다.
              </p>
              <div className="space-y-1.5">
                {files.map((f) => {
                  const checked = mappingDraft.includes(f.rel_path)
                  return (
                    <label
                      key={f.id}
                      className={`flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs ${
                        checked ? 'border-indigo-500 bg-indigo-50/70' : 'border-slate-200 hover:bg-slate-50'
                      }`}
                    >
                      <div className="flex min-w-0 items-center gap-2.5">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleMappingDraft(f.rel_path)}
                          className="h-4 w-4 rounded text-indigo-600"
                        />
                        <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase text-white">
                          {f.ext.replace('.', '')}
                        </span>
                        <span className="truncate font-semibold text-slate-800">{f.rel_path}</span>
                      </div>
                      <span className="shrink-0 text-[11px] text-slate-400">
                        {(f.text_length || 0).toLocaleString()}자
                      </span>
                    </label>
                  )
                })}
              </div>
            </div>
            <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-5 py-3">
              <button
                type="button"
                onClick={() => setMappingDraft([])}
                className="text-xs font-semibold text-slate-500 hover:text-slate-800"
              >
                선택 초기화 ({mappingDraft.length}개 선택됨)
              </button>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setMappingModalTarget(null)}
                  className="rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                >
                  취소
                </button>
                <button
                  type="button"
                  onClick={applyMappingModal}
                  className="rounded-lg bg-indigo-600 px-4 py-1.5 text-xs font-bold text-white hover:bg-indigo-700"
                >
                  적용
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Source File Text Preview Modal */}
      {previewModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 p-4 backdrop-blur-sm">
          <div className="flex max-h-[85vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 bg-slate-900 px-5 py-3.5 text-white">
              <div className="min-w-0">
                <h3 className="truncate text-sm font-extrabold">{previewModal.file_name}</h3>
                <p className="truncate font-mono text-[11px] text-slate-300">{previewModal.rel_path}</p>
              </div>
              <button
                onClick={() => setPreviewModal(null)}
                className="rounded-lg p-1 text-slate-300 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {previewModal.warning_msg && (
              <div className="border-b border-amber-200 bg-amber-50 px-5 py-2 text-xs font-semibold text-amber-800">
                참고: {previewModal.warning_msg}
              </div>
            )}
            <pre className="flex-1 overflow-auto whitespace-pre-wrap bg-slate-50 p-5 font-mono text-xs leading-relaxed text-slate-800">
              {previewModal.extracted_text || '(추출된 텍스트가 없습니다.)'}
            </pre>
          </div>
        </div>
      )}
    </div>
  )
}
