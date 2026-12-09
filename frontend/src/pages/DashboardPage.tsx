import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowRight,
  BookMarked,
  CheckCircle2,
  Eye,
  FileSpreadsheet,
  FileText,
  FolderOpen,
  HardDrive,
  Link2,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
  Sparkles,
  Unlink,
  Upload,
  X,
} from 'lucide-react'
import { api, consumeSsePost } from '../api/client'
import { FolderBrowserModal } from '../components/FolderBrowserModal'
import { broadcastSync, useAppStore } from '../stores/appStore'
import type { ProjectOverview, SourceFileItem } from '../types'

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function DashboardPage() {
  const navigate = useNavigate()
  const { workspace, styleTemplate, refreshWorkspace, refreshStyleTemplate, notify } = useAppStore()

  const [scanning, setScanning] = useState(false)
  const scanInFlightRef = useRef(false)
  const [scanProgress, setScanProgress] = useState<{ percent: number; current: number; total: number; file: string } | null>(null)
  const [refInput, setRefInput] = useState('')
  const [projInput, setProjInput] = useState('')
  const [styleInput, setStyleInput] = useState('')
  const [includeSub, setIncludeSub] = useState(true)
  const [browserModal, setBrowserModal] = useState<{ open: boolean; target: 'reference' | 'project' | 'style' }>({
    open: false,
    target: 'reference',
  })
  const [linkingStyle, setLinkingStyle] = useState(false)

  const [codeQuery, setCodeQuery] = useState('')
  const [overviewDraft, setOverviewDraft] = useState<ProjectOverview | null>(null)
  const [savingOverview, setSavingOverview] = useState(false)
  const [previewDoc, setPreviewDoc] = useState<{ title: string; text: string; warning?: string } | null>(null)
  const [visionLoadingId, setVisionLoadingId] = useState<number | null>(null)

  useEffect(() => {
    refreshWorkspace().catch(() => {})
    refreshStyleTemplate().catch(() => {})
  }, [refreshWorkspace, refreshStyleTemplate])

  useEffect(() => {
    if (styleTemplate) {
      setStyleInput(styleTemplate.folder_path || '')
    }
  }, [styleTemplate])

  useEffect(() => {
    if (workspace) {
      setRefInput(workspace.folders.effective_reference_dir)
      setProjInput(workspace.folders.effective_project_docs_dir)
      setIncludeSub(workspace.folders.include_subfolders)
      setOverviewDraft(workspace.overview)
    }
  }, [workspace])

  const handleScan = async (force = false) => {
    if (scanInFlightRef.current) {
      notify('이미 폴더 스캔이 진행 중입니다. 완료 후 다시 시도해 주세요.', 'info')
      return
    }
    scanInFlightRef.current = true
    setScanning(true)
    setScanProgress({ percent: 2, current: 0, total: 0, file: '폴더 파일 목록 탐색 중...' })
    try {
      let parsedCnt = 0
      let totalCnt = 0
      let sseError = ''
      await consumeSsePost(`/api/workspace/scan-stream?force=${force}&refresh_overview=true`, undefined, (ev, data) => {
        if (ev === 'start') {
          totalCnt = data.total ?? 0
          setScanProgress({ percent: 4, current: 0, total: totalCnt, file: `총 ${totalCnt}개 파일 파싱 시작...` })
        } else if (ev === 'progress') {
          setScanProgress({
            percent: data.percent ?? 0,
            current: data.current ?? 0,
            total: data.total ?? totalCnt,
            file: data.file_name || '',
          })
        } else if (ev === 'error') {
          sseError = data.message || '스캔 중 오류가 발생했습니다.'
        } else if (ev === 'done') {
          parsedCnt = data.parsed_count ?? 0
          totalCnt = data.total ?? totalCnt
        }
      })
      if (sseError) {
        notify(sseError, 'error')
        return
      }
      await refreshWorkspace()
      broadcastSync('workspace')
      notify(
        force
          ? `전체 ${totalCnt}개 문서를 강제 재파싱하고 인덱싱했습니다.`
          : `폴더 새로고침 완료 (총 ${totalCnt}개 중 신규/변경 ${parsedCnt}개 파싱)`,
        'success'
      )
    } catch (e: any) {
      notify(e?.message || '스캔 중 오류가 발생했습니다.', 'error')
    } finally {
      scanInFlightRef.current = false
      setScanning(false)
      setScanProgress(null)
    }
  }

  const handleApplyFolders = async (override?: { reference_dir?: string; project_docs_dir?: string; include_subfolders?: boolean }) => {
    if (scanInFlightRef.current) {
      notify('현재 폴더 스캔이 진행 중입니다. 잠시 후 다시 적용해 주세요.', 'info')
      return
    }
    setScanning(true)
    try {
      await fetch('/api/workspace/folders?scan=false', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          reference_dir: override?.reference_dir ?? refInput,
          project_docs_dir: override?.project_docs_dir ?? projInput,
          include_subfolders: override?.include_subfolders ?? includeSub,
        }),
      }).then(async (r) => {
        if (!r.ok) {
          const d = await r.json().catch(() => ({}))
          throw new Error(d.detail || '폴더 경로 적용 실패')
        }
      })
      broadcastSync('settings')
      await handleScan(false)
    } catch (e: any) {
      notify(e?.message || '폴더 적용 실패', 'error')
      setScanning(false)
    }
  }

  const handleBrowseNative = async (target: 'reference' | 'project') => {
    try {
      const initial = target === 'reference' ? refInput : projInput
      const res = await api.browseFolderNative(target, initial)
      if (!res.cancelled && res.path) {
        if (target === 'reference') {
          setRefInput(res.path)
          await handleApplyFolders({ reference_dir: res.path })
        } else {
          setProjInput(res.path)
          await handleApplyFolders({ project_docs_dir: res.path })
        }
      }
    } catch {
      // Fallback seamlessly to in-app directory browser modal
      setBrowserModal({ open: true, target })
    }
  }

  const handleResetFolder = async (target: 'reference' | 'project') => {
    setScanning(true)
    try {
      await api.resetFolders(target)
      await refreshWorkspace()
      notify('폴더 연결을 해제했습니다.', 'info')
    } catch (e: any) {
      notify(e?.message || '연결 해제 실패', 'error')
    } finally {
      setScanning(false)
    }
  }

  const handleLinkStyle = async (targetFolder?: string) => {
    const p = (targetFolder ?? styleInput).trim()
    if (!p) return
    setLinkingStyle(true)
    try {
      await api.linkStyleTemplateFolder(p, styleTemplate?.include_subfolders ?? true, styleTemplate?.apply_to_ai ?? true)
      await refreshStyleTemplate()
      broadcastSync('style')
      notify('양식 시방서 폴더 연결 및 스타일 분석이 완료되었습니다.', 'success')
    } catch (e: any) {
      notify(e?.message || '양식 시방서 폴더 연결 실패', 'error')
    } finally {
      setLinkingStyle(false)
    }
  }

  const handleBrowseStyleNative = async () => {
    try {
      const res = await api.browseStyleTemplateFolder(styleInput || undefined)
      if (!res.cancelled && res.path) {
        setStyleInput(res.path)
        await handleLinkStyle(res.path)
      }
    } catch {
      setBrowserModal({ open: true, target: 'style' })
    }
  }

  const handleRescanStyle = async () => {
    setLinkingStyle(true)
    try {
      await api.rescanStyleTemplate()
      await refreshStyleTemplate()
      broadcastSync('style')
      notify('양식 시방서 폴더를 새로고침했습니다.', 'success')
    } catch (e: any) {
      notify(e?.message || '양식 폴더 새로고침 실패', 'error')
    } finally {
      setLinkingStyle(false)
    }
  }

  const handleUploadStyle = async (file: File | null) => {
    if (!file) return
    setLinkingStyle(true)
    try {
      await api.uploadStyleTemplate(file)
      await refreshStyleTemplate()
      broadcastSync('style')
      notify(`${file.name} 파일을 양식 시방서 폴더에 추가하고 다시 분석했습니다.`, 'success')
    } catch (e: any) {
      notify(e?.message || '양식 파일 업로드 실패', 'error')
    } finally {
      setLinkingStyle(false)
    }
  }

  const handleUnlinkStyle = async () => {
    await api.unlinkStyleTemplate()
    await refreshStyleTemplate()
    broadcastSync('style')
    notify('양식 시방서 폴더 링크를 해제했습니다. (기본 KCS 34 표준 양식 사용)', 'info')
  }

  const handlePreviewFile = async (f: SourceFileItem) => {
    try {
      const res = await api.previewFile(f.id)
      setPreviewDoc({ title: res.rel_path, text: res.extracted_text || '(추출된 텍스트 없음)', warning: res.warning_msg })
    } catch (e: any) {
      notify(e?.message || '미리보기 로드 실패', 'error')
    }
  }

  const handleRunVision = async (fileId: number) => {
    setVisionLoadingId(fileId)
    try {
      await api.runVisionPdf(fileId)
      await refreshWorkspace()
      notify('Vision 도면 분석 결과를 반영하고 프로젝트 개요를 업데이트했습니다.', 'success')
    } catch (e: any) {
      notify(e?.message || 'Vision 분석 실패', 'error')
    } finally {
      setVisionLoadingId(null)
    }
  }

  const handleSaveOverview = async () => {
    if (!overviewDraft) return
    setSavingOverview(true)
    try {
      await api.updateOverview(overviewDraft)
      await refreshWorkspace()
      broadcastSync('workspace')
      broadcastSync('cover')
      notify('프로젝트 개요 정보가 저장되었습니다.', 'success')
    } catch (e: any) {
      notify(e?.message || '개요 저장 실패', 'error')
    } finally {
      setSavingOverview(false)
    }
  }

  const filteredCodes = (workspace?.indexed_codes || []).filter((c) => {
    if (!codeQuery.trim()) return true
    const q = codeQuery.toLowerCase()
    return c.code.toLowerCase().includes(q) || c.title.toLowerCase().includes(q) || c.authority.toLowerCase().includes(q)
  })

  const renderFileBadge = (f: SourceFileItem) => {
    if (f.parse_status === 'error')
      return <span className="rounded bg-rose-100 px-1.5 py-0.5 text-[11px] font-semibold text-rose-700">오류</span>
    if (f.parse_status === 'warning')
      return <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-semibold text-amber-800">주의</span>
    return <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[11px] font-semibold text-emerald-800">완료</span>
  }

  const splitCsvList = (val: string) =>
    val
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-emerald-700">Step 1 · 소스 자료 스캔 및 인덱싱</span>
          <h2 className="mt-0.5 text-2xl font-extrabold text-slate-900">프로젝트 대시보드 및 자료 폴더 지정</h2>
          <p className="mt-1 text-sm text-slate-500">
            참고 시방서(KCS·LHCS·SMCS)와 조경공사 도서 폴더를 지정하고 스캔하여 지능형 인덱스를 구축합니다.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => handleScan(false)}
            disabled={scanning}
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-emerald-800 disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${scanning ? 'animate-spin' : ''}`} />
            폴더 새로고침
          </button>
          <button
            onClick={() => handleScan(true)}
            disabled={scanning}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
          >
            강제 재파싱
          </button>
          <button
            onClick={() => navigate('/sample-spec')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-3.5 py-2 text-sm font-semibold text-emerald-800 hover:bg-emerald-100"
          >
            <BookMarked className="h-4 w-4" />
            참고 시방서 샘플
          </button>
          <button
            onClick={() => navigate('/toc')}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
          >
            다음: 목차 구성
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Live SSE Scan Progress Bar */}
      {scanProgress && (
        <div className="rounded-xl border border-emerald-300 bg-emerald-50/90 p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-bold text-emerald-900">
            <span className="flex items-center gap-2 truncate pr-4">
              <RefreshCw className="h-4 w-4 shrink-0 animate-spin text-emerald-700" />
              <span className="truncate">
                [{scanProgress.current} / {scanProgress.total}] {scanProgress.file}
              </span>
            </span>
            <span className="shrink-0 font-mono text-emerald-800">{scanProgress.percent}%</span>
          </div>
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-emerald-200">
            <div
              className="h-full rounded-full bg-emerald-600 transition-all duration-150"
              style={{ width: `${scanProgress.percent}%` }}
            />
          </div>
        </div>
      )}

      {/* Custom Source Folder Selector Panel */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <FolderOpen className="h-4 w-4 text-emerald-700" />
            소스 자료 폴더 지정 (로컬 임의 폴더 연결 지원)
          </h3>
          <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-600">
            <input
              type="checkbox"
              checked={includeSub}
              onChange={(e) => {
                setIncludeSub(e.target.checked)
                handleApplyFolders({ include_subfolders: e.target.checked })
              }}
              className="h-4 w-4 rounded border-slate-300 text-emerald-700 focus:ring-emerald-600"
            />
            하위 폴더 포함 재귀 스캔
          </label>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {/* Reference Specs Folder */}
          <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-xs font-bold text-slate-800">참고 문서 폴더 (KCS · LHCS · SMCS · 설계기준)</span>
              {workspace?.folders.reference_dir && (
                <button
                  onClick={() => handleResetFolder('reference')}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 hover:text-rose-700"
                >
                  <RotateCcw className="h-3 w-3" />연결 해제
                </button>
              )}
            </div>
            <div className="flex gap-1.5">
              <input
                value={refInput}
                onChange={(e) => setRefInput(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleApplyFolders()}
                className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-mono text-slate-800 focus:border-emerald-600 focus:outline-none"
                placeholder="예: D:\표준시방서\조경"
              />
              <button
                onClick={() => handleApplyFolders()}
                className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-700"
              >
                적용
              </button>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <button
                onClick={() => handleBrowseNative('reference')}
                className="inline-flex items-center gap-1 rounded-md border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
              >
                <FolderOpen className="h-3.5 w-3.5" />OS 폴더 선택
              </button>
              <button
                onClick={() => setBrowserModal({ open: true, target: 'reference' })}
                className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                <HardDrive className="h-3.5 w-3.5" />웹 폴더 탐색
              </button>
              <span className="ml-auto text-[11px] text-slate-500">
                파일 <strong>{workspace?.reference_files.length ?? 0}</strong>개 · 코드{' '}
                <strong>{workspace?.indexed_codes.length ?? 0}</strong>건
              </span>
            </div>
          </div>

          {/* Project Docs Folder */}
          <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5">
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-xs font-bold text-slate-800">조경공사 도서 폴더 (도면 · 내역서 · 수량산출서 · 보고서)</span>
              {workspace?.folders.project_docs_dir && (
                <button
                  onClick={() => handleResetFolder('project')}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 hover:text-rose-700"
                >
                  <RotateCcw className="h-3 w-3" />연결 해제
                </button>
              )}
            </div>
            <div className="flex gap-1.5">
              <input
                value={projInput}
                onChange={(e) => setProjInput(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleApplyFolders()}
                className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-mono text-slate-800 focus:border-emerald-600 focus:outline-none"
                placeholder="예: E:\2026_OO공원\조경도서"
              />
              <button
                onClick={() => handleApplyFolders()}
                className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-700"
              >
                적용
              </button>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <button
                onClick={() => handleBrowseNative('project')}
                className="inline-flex items-center gap-1 rounded-md border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
              >
                <FolderOpen className="h-3.5 w-3.5" />OS 폴더 선택
              </button>
              <button
                onClick={() => setBrowserModal({ open: true, target: 'project' })}
                className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                <HardDrive className="h-3.5 w-3.5" />웹 폴더 탐색
              </button>
              <span className="ml-auto text-[11px] text-slate-500">
                파일 <strong>{workspace?.project_files.length ?? 0}</strong>개
              </span>
            </div>
          </div>
        </div>

        {/* Separated 3rd Slot: Style Template Folder Link (양식 시방서 폴더 — 별도 분리) */}
        <div className="mt-4 rounded-lg border border-indigo-200 bg-indigo-50/50 p-3.5">
          <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Link2 className="h-4 w-4 text-indigo-700" />
              <span className="text-xs font-bold text-indigo-950">
                양식 시방서 폴더 링크 (별도 분리 · 서식/구성/문체 참고 전용)
              </span>
              {styleTemplate?.linked ? (
                <span className="rounded-full bg-indigo-700 px-2 py-0.5 text-[10px] font-bold text-white">
                  연결됨: {styleTemplate.folder_name} ({styleTemplate.file_count}개 파일)
                </span>
              ) : (
                <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-500 ring-1 ring-slate-200">
                  미연결 (기본 KCS 34 표준 양식 사용)
                </span>
              )}
            </div>
            <label className="flex cursor-pointer items-center gap-1.5 text-[11px] font-semibold text-indigo-900">
              <input
                type="checkbox"
                checked={Boolean(styleTemplate?.apply_to_ai ?? true)}
                onChange={async (e) => {
                  await api.updateStyleTemplateOptions({ apply_to_ai: e.target.checked })
                  await refreshStyleTemplate()
                  broadcastSync('style')
                }}
                className="h-3.5 w-3.5 rounded border-indigo-300 text-indigo-700"
              />
              AI 작성 시 양식 문체·구성 반영
            </label>
          </div>
          <p className="mb-2 text-[11px] text-indigo-900/75">
            참고 시방서(KCS/KDS 기준 인덱스)와 완전히 분리된 <strong>폴더 단위 링크</strong>입니다. 완료된 참고 시방서들이 들어있는 폴더를 링크하면 타 현장 내용은 복사하지 않고 <strong>목차 구성·번호체계·표 양식·문체</strong>만 본뜹니다.
          </p>
          <div className="flex flex-wrap gap-1.5">
            <input
              value={styleInput}
              onChange={(e) => setStyleInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleLinkStyle()}
              placeholder="완료된 양식 시방서 폴더 경로 입력 (예: D:\양식시방서\2025_공원조경)"
              className="min-w-[260px] flex-1 rounded-lg border border-indigo-200 bg-white px-3 py-1.5 font-mono text-xs text-slate-800 focus:border-indigo-600 focus:outline-none"
            />
            <button
              onClick={() => handleLinkStyle()}
              disabled={linkingStyle || !styleInput.trim()}
              className="rounded-lg bg-indigo-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-800 disabled:opacity-40"
            >
              {linkingStyle ? '분석중...' : '폴더 링크'}
            </button>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <button
              onClick={handleBrowseStyleNative}
              className="inline-flex items-center gap-1 rounded-md border border-indigo-300 bg-white px-2.5 py-1 text-xs font-semibold text-indigo-800 hover:bg-indigo-100"
            >
              <FolderOpen className="h-3.5 w-3.5" />OS 폴더 선택
            </button>
            <button
              onClick={() => setBrowserModal({ open: true, target: 'style' })}
              className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              <HardDrive className="h-3.5 w-3.5" />웹 폴더 탐색
            </button>
            {styleTemplate?.linked && (
              <button
                onClick={handleRescanStyle}
                disabled={linkingStyle}
                className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${linkingStyle ? 'animate-spin' : ''}`} />양식 폴더 새로고침
              </button>
            )}
            <label className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100">
              <Upload className="h-3.5 w-3.5" />폴더에 파일 추가
              <input
                type="file"
                accept=".hwpx,.hwp,.docx,.pdf,.md,.txt"
                className="hidden"
                onChange={(e) => handleUploadStyle(e.target.files?.[0] || null)}
              />
            </label>
            <button
              onClick={() => navigate('/sample-spec')}
              className="inline-flex items-center gap-1 rounded-md bg-white px-2.5 py-1 text-xs font-semibold text-emerald-800 ring-1 ring-emerald-300 hover:bg-emerald-50"
            >
              <BookMarked className="h-3.5 w-3.5" />양식 미리보기 · 상세관리
            </button>
            {styleTemplate?.linked && (
              <button
                onClick={handleUnlinkStyle}
                className="ml-auto inline-flex items-center gap-1 text-xs font-semibold text-rose-600 hover:underline"
              >
                <Unlink className="h-3.5 w-3.5" />링크 해제
              </button>
            )}
          </div>
        </div>
      </section>

      {/* Project Overview Card (Editable) */}
      {overviewDraft && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h3 className="text-base font-bold text-slate-900">프로젝트 개요 요약 카드 (직접 수정 가능)</h3>
              <p className="text-xs text-slate-500">공사 도서에서 자동 추출된 현장 정보이며, 시방서 본문 및 표지 생성에 직접 반영됩니다.</p>
            </div>
            <button
              onClick={handleSaveOverview}
              disabled={savingOverview}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {savingOverview ? '저장 중...' : '개요 저장'}
            </button>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">공사명</label>
              <input
                value={overviewDraft.project_name}
                onChange={(e) => setOverviewDraft({ ...overviewDraft, project_name: e.target.value })}
                placeholder="예: 한강생태공원 조성 조경공사"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">발주처</label>
              <input
                value={overviewDraft.client}
                onChange={(e) => setOverviewDraft({ ...overviewDraft, client: e.target.value })}
                placeholder="예: 서울특별시 / 한국토지주택공사"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">설계사 / 작성기관</label>
              <input
                value={overviewDraft.designer}
                onChange={(e) => setOverviewDraft({ ...overviewDraft, designer: e.target.value })}
                placeholder="예: (주)한국조경엔지니어링"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">대지위치</label>
              <input
                value={overviewDraft.location}
                onChange={(e) => setOverviewDraft({ ...overviewDraft, location: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">공사기간</label>
              <input
                value={overviewDraft.period}
                onChange={(e) => setOverviewDraft({ ...overviewDraft, period: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">도면번호 (쉼표 구분)</label>
              <input
                value={overviewDraft.drawings.join(', ')}
                onChange={(e) => setOverviewDraft({ ...overviewDraft, drawings: splitCsvList(e.target.value) })}
                placeholder="LA-001, LA-101, LA-201"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>
          </div>

          <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">주요 공종 (쉼표 구분)</label>
              <input
                value={overviewDraft.trades.join(', ')}
                onChange={(e) => setOverviewDraft({ ...overviewDraft, trades: splitCsvList(e.target.value) })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">포장재 종류 (쉼표 구분)</label>
              <input
                value={overviewDraft.paving.join(', ')}
                onChange={(e) => setOverviewDraft({ ...overviewDraft, paving: splitCsvList(e.target.value) })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">식재 수종 및 규격 (쉼표 구분)</label>
              <textarea
                rows={2}
                value={overviewDraft.planting.join(', ')}
                onChange={(e) => setOverviewDraft({ ...overviewDraft, planting: splitCsvList(e.target.value) })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">조경 시설물 목록 (쉼표 구분)</label>
              <textarea
                rows={2}
                value={overviewDraft.facilities.join(', ')}
                onChange={(e) => setOverviewDraft({ ...overviewDraft, facilities: splitCsvList(e.target.value) })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>
          </div>
          <div className="mt-3">
            <label className="mb-1 block text-xs font-semibold text-slate-600">현장 특기사항 / 시공 조건</label>
            <textarea
              rows={2}
              value={overviewDraft.special_notes}
              onChange={(e) => setOverviewDraft({ ...overviewDraft, special_notes: e.target.value })}
              placeholder="예: 인공지반(옥상조경) 경량토 적용, 야간 작업 제한, 동절기 식재 금지 등"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
            />
          </div>
        </section>
      )}

      {/* Two-Column File Lists */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Reference Files */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <FileText className="h-4 w-4 text-emerald-700" />
              참고 시방서 파일 ({workspace?.reference_files.length ?? 0})
            </h3>
            <span className="text-[11px] text-slate-400">HWPX · PDF · DOCX · TXT · MD · HWP(보조)</span>
          </div>
          {!workspace?.reference_files.length ? (
            <div className="rounded-lg border border-dashed border-slate-300 py-8 text-center text-xs text-slate-500">
              참고 시방서 파일이 없습니다. 상단에서 폴더를 지정하거나 파일을 넣고 <strong>[폴더 새로고침]</strong>을 클릭하세요.
            </div>
          ) : (
            <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
              {workspace.reference_files.map((f) => (
                <div key={f.id} className="rounded-lg border border-slate-200 p-2.5 hover:bg-slate-50">
                  <div className="flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-bold uppercase text-white">
                          {f.ext.replace('.', '')}
                        </span>
                        <span className="truncate text-xs font-semibold text-slate-800" title={f.rel_path}>
                          {f.rel_path}
                        </span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-slate-500">
                        {formatSize(f.size_bytes)} · 추출 {f.text_length.toLocaleString()}자
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      {renderFileBadge(f)}
                      <button
                        onClick={() => handlePreviewFile(f)}
                        className="rounded p-1 text-slate-500 hover:bg-slate-200 hover:text-slate-900"
                        title="파싱 텍스트 보기"
                      >
                        <Eye className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  {f.warning_msg && (
                    <p className="mt-1.5 flex items-start gap-1 text-[11px] text-amber-700">
                      <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                      <span>{f.warning_msg}</span>
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Project Docs Files */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <FileSpreadsheet className="h-4 w-4 text-sky-700" />
              조경공사 도서 파일 ({workspace?.project_files.length ?? 0})
            </h3>
            <span className="text-[11px] text-slate-400">PDF(도면/Vision) · XLSX · HWPX · DOCX</span>
          </div>
          {!workspace?.project_files.length ? (
            <div className="rounded-lg border border-dashed border-slate-300 py-8 text-center text-xs text-slate-500">
              공사 도서 파일이 없습니다. 내역서·도면·설계보고서가 들어있는 폴더를 지정하고 스캔하세요.
            </div>
          ) : (
            <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
              {workspace.project_files.map((f) => (
                <div key={f.id} className="rounded-lg border border-slate-200 p-2.5 hover:bg-slate-50">
                  <div className="flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="rounded bg-sky-800 px-1.5 py-0.5 text-[10px] font-bold uppercase text-white">
                          {f.ext.replace('.', '')}
                        </span>
                        <span className="truncate text-xs font-semibold text-slate-800" title={f.rel_path}>
                          {f.rel_path}
                        </span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-slate-500">
                        {formatSize(f.size_bytes)} · 추출 {f.text_length.toLocaleString()}자
                        {f.vision_analyzed && ' · Vision 분석 완료'}
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      {f.ext === '.pdf' && (
                        <button
                          onClick={() => handleRunVision(f.id)}
                          disabled={visionLoadingId === f.id}
                          className="inline-flex items-center gap-1 rounded bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
                          title="Gemini Vision으로 스캔 도면 판독"
                        >
                          <Sparkles className="h-3 w-3" />
                          {visionLoadingId === f.id ? '분석중' : 'Vision'}
                        </button>
                      )}
                      {renderFileBadge(f)}
                      <button
                        onClick={() => handlePreviewFile(f)}
                        className="rounded p-1 text-slate-500 hover:bg-slate-200 hover:text-slate-900"
                        title="파싱 텍스트 보기"
                      >
                        <Eye className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  {f.warning_msg && (
                    <p className="mt-1.5 flex items-start gap-1 text-[11px] text-amber-700">
                      <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                      <span>{f.warning_msg}</span>
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Indexed Reference Spec Codes Table */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-slate-900">
              인덱싱된 참고 시방서 코드 목록 ({workspace?.indexed_codes.length ?? 0}건)
            </h3>
            <p className="text-xs text-slate-500">AI 시방서 작성 시 아래 화이트리스트에 존재하는 코드만 엄격히 인용됩니다.</p>
          </div>
          <div className="relative w-64">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-4 w-4 text-slate-400" />
            <input
              value={codeQuery}
              onChange={(e) => setCodeQuery(e.target.value)}
              placeholder="코드 또는 공종명 검색..."
              className="w-full rounded-lg border border-slate-300 py-1.5 pl-8 pr-3 text-xs focus:border-emerald-600 focus:outline-none"
            />
          </div>
        </div>

        {filteredCodes.length === 0 ? (
          <div className="py-6 text-center text-xs text-slate-400">인덱싱된 시방서 코드가 없습니다.</div>
        ) : (
          <div className="max-h-72 overflow-y-auto rounded-lg border border-slate-200">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-slate-100 text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-bold">구분</th>
                  <th className="px-3 py-2 font-bold">코드번호</th>
                  <th className="px-3 py-2 font-bold">공종명</th>
                  <th className="px-3 py-2 font-bold">개정년도</th>
                  <th className="px-3 py-2 font-bold">출처 파일</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredCodes.map((c) => (
                  <tr key={`${c.authority}-${c.code}`} className="hover:bg-slate-50">
                    <td className="px-3 py-2">
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                          c.authority === 'KCS'
                            ? 'bg-emerald-100 text-emerald-800'
                            : c.authority === 'LHCS' || c.authority === 'SMCS'
                            ? 'bg-sky-100 text-sky-800'
                            : 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {c.authority}
                      </span>
                    </td>
                    <td className="px-3 py-2 font-mono font-semibold text-slate-900">{c.code}</td>
                    <td className="px-3 py-2 text-slate-700">{c.title}</td>
                    <td className="px-3 py-2">
                      {c.year ? (
                        <span className="inline-flex items-center gap-1 font-medium text-slate-700">
                          <CheckCircle2 className="h-3 w-3 text-emerald-600" />
                          {c.year}
                        </span>
                      ) : (
                        <span className="text-slate-400">미상</span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-slate-500">{c.source_files.join(', ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Unified Folder Browser Modal (참고 문서 / 공사 도서 / 양식 시방서) */}
      <FolderBrowserModal
        open={browserModal.open}
        title={
          browserModal.target === 'reference'
            ? '참고 문서 폴더 선택'
            : browserModal.target === 'project'
            ? '조경공사 도서 폴더 선택'
            : '양식 시방서 폴더 선택'
        }
        initialPath={
          browserModal.target === 'reference'
            ? refInput
            : browserModal.target === 'project'
            ? projInput
            : styleInput || styleTemplate?.default_template_dir || ''
        }
        onClose={() => setBrowserModal({ ...browserModal, open: false })}
        onSelect={(selected) => {
          if (browserModal.target === 'reference') {
            setRefInput(selected)
            handleApplyFolders({ reference_dir: selected })
          } else if (browserModal.target === 'project') {
            setProjInput(selected)
            handleApplyFolders({ project_docs_dir: selected })
          } else {
            setStyleInput(selected)
            handleLinkStyle(selected)
          }
        }}
      />

      {/* Extracted Text Preview Modal */}
      {previewDoc &&
        createPortal(
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
            <div className="flex max-h-[82vh] w-full max-w-3xl flex-col overflow-hidden rounded-xl bg-white shadow-2xl">
              <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
                <h4 className="truncate font-bold text-slate-900">{previewDoc.title}</h4>
                <button onClick={() => setPreviewDoc(null)} className="rounded p-1 hover:bg-slate-100">
                  <X className="h-4 w-4" />
                </button>
              </div>
              {previewDoc.warning && (
                <div className="bg-amber-50 px-5 py-2 text-xs text-amber-800">{previewDoc.warning}</div>
              )}
              <pre className="flex-1 overflow-y-auto whitespace-pre-wrap bg-slate-50 p-5 font-mono text-xs leading-relaxed text-slate-700">
                {previewDoc.text.replace(/<!--\s*Page\s+(\d+)\s*-->/g, '[Page $1]')}
              </pre>
            </div>
          </div>,
          document.body
        )}
    </div>
  )
}
