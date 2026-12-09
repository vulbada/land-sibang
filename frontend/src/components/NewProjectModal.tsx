import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FilePlus2, FolderOpen, HardDrive, Loader2, ShieldAlert, X } from 'lucide-react'
import { api } from '../api/client'
import { broadcastSync, useAppStore } from '../stores/appStore'
import { FolderBrowserModal } from './FolderBrowserModal'

interface Props {
  open: boolean
  onClose: () => void
}

export function NewProjectModal({ open, onClose }: Props) {
  const navigate = useNavigate()
  const { workspace, chapters, specialSpecs, setWorkingChapterId, setWorkingSpecialId, refreshAll, notify } = useAppStore()

  const [projectName, setProjectName] = useState('')
  const [clientName, setClientName] = useState('')
  const [projDir, setProjDir] = useState('')
  const [keepReference, setKeepReference] = useState(true)
  const [keepStyle, setKeepStyle] = useState(true)
  const [resetCoverDesign, setResetCoverDesign] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [folderModalOpen, setFolderModalOpen] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')

  if (!open) return null

  const currentProjectName = workspace?.overview?.project_name || '현재 프로젝트'
  const draftedCount = chapters.filter((c) => (c.content_length || 0) > 0).length
  const draftedSpecialCount = (specialSpecs?.sections || []).filter((s) => (s.content_length || 0) > 0).length

  const handleBrowseNative = async () => {
    try {
      const res = await api.browseFolderNative('project', projDir || workspace?.folders?.effective_project_docs_dir)
      if (!res.cancelled && res.path) setProjDir(res.path)
    } catch {
      setFolderModalOpen(true)
    }
  }

  const handleCreateNew = async () => {
    setSubmitting(true)
    setErrorMsg('')
    try {
      await api.newProject({
        project_name: projectName.trim(),
        client: clientName.trim(),
        project_docs_dir: projDir.trim() ? projDir.trim() : null,
        keep_reference_index: keepReference,
        keep_style_template: keepStyle,
        reset_cover_design: resetCoverDesign,
      })
      setWorkingChapterId(null, true)
      setWorkingSpecialId(null, true)
      await refreshAll()
      broadcastSync('workspace')
      broadcastSync('toc')
      broadcastSync('chapters')
      broadcastSync('special')
      broadcastSync('cover')
      broadcastSync('style')
      broadcastSync('settings')

      // Reset local form
      setProjectName('')
      setClientName('')
      setProjDir('')
      onClose()
      navigate('/')
      notify(
        '새 공사시방서 프로젝트가 초기화되었습니다! 새 공사 도서를 지정하고 [폴더 새로고침]을 눌러 시작하세요.',
        'success'
      )
    } catch (e: any) {
      setErrorMsg(e?.message || '새 프로젝트 초기화 중 오류가 발생했습니다.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <>
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 p-4 backdrop-blur-sm">
        <div className="w-full max-w-lg overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
          {/* Header */}
          <div className="flex items-center justify-between border-b border-slate-200 bg-emerald-700 px-5 py-4 text-white">
            <div className="flex items-center gap-2.5">
              <FilePlus2 className="h-5 w-5" />
              <div>
                <h3 className="text-sm font-extrabold">새 조경공사 시방서 만들기 (NEW)</h3>
                <p className="text-[11px] text-emerald-100">이전 작업 상태를 비우고 새 공사를 시작합니다</p>
              </div>
            </div>
            <button onClick={onClose} className="rounded-lg p-1 text-emerald-100 hover:bg-emerald-800 hover:text-white">
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="space-y-4 p-5">
            {/* Safety Notice */}
            <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
              <div>
                <p className="font-bold">
                  현재 작업 중인 프로젝트({currentProjectName}, 작성된 장 {draftedCount}개
                  {draftedSpecialCount > 0 ? ` · 특기시방 ${draftedSpecialCount}절` : ''})의 목차·본문·특기시방·승인
                  상태가 초기화됩니다.
                </p>
                <p className="mt-0.5 text-[11px] text-amber-800">
                  이미 출력한 <code>./output/</code> 파일과 PC 원본 파일은 삭제되지 않으니 안심하세요.
                </p>
              </div>
            </div>

            {errorMsg && (
              <div className="rounded-lg bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700">{errorMsg}</div>
            )}

            {/* Optional New Project Metadata */}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">새 공사명 (선택 입력)</label>
                <input
                  value={projectName}
                  onChange={(e) => setProjectName(e.target.value)}
                  placeholder="비워두면 도서에서 자동 추출"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-emerald-600 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">새 발주처 (선택 입력)</label>
                <input
                  value={clientName}
                  onChange={(e) => setClientName(e.target.value)}
                  placeholder="예: 서울특별시 / LH"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs focus:border-emerald-600 focus:outline-none"
                />
              </div>
            </div>

            {/* Optional New Project Docs Folder */}
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                새 조경공사 도서 폴더 지정 (선택 — 비워두면 현재 폴더 경로 유지)
              </label>
              <div className="flex gap-1.5">
                <input
                  value={projDir}
                  onChange={(e) => setProjDir(e.target.value)}
                  placeholder="예: E:\2026_신규공원\조경도서"
                  className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 font-mono text-xs focus:border-emerald-600 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={handleBrowseNative}
                  className="inline-flex items-center gap-1 rounded-lg border border-emerald-300 bg-emerald-50 px-2.5 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
                  title="OS 폴더 선택"
                >
                  <FolderOpen className="h-3.5 w-3.5" />선택
                </button>
                <button
                  type="button"
                  onClick={() => setFolderModalOpen(true)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
                  title="웹 폴더 탐색"
                >
                  <HardDrive className="h-3.5 w-3.5" />탐색
                </button>
              </div>
            </div>

            {/* Preservation Options */}
            <div className="space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs">
              <div className="font-bold text-slate-700">공통 기준 · 양식 유지 옵션</div>
              <label className="flex cursor-pointer items-center gap-2 text-slate-700">
                <input
                  type="checkbox"
                  checked={keepReference}
                  onChange={(e) => setKeepReference(e.target.checked)}
                  className="h-4 w-4 rounded text-emerald-700"
                />
                <span>
                  <strong>참고 시방서(KCS/KDS) 인덱스 유지</strong> (재스캔 없이 바로 재사용)
                </span>
              </label>
              <label className="flex cursor-pointer items-center gap-2 text-slate-700">
                <input
                  type="checkbox"
                  checked={keepStyle}
                  onChange={(e) => setKeepStyle(e.target.checked)}
                  className="h-4 w-4 rounded text-emerald-700"
                />
                <span>
                  <strong>양식 시방서 폴더 링크 유지</strong> (서식·문체 기준 유지)
                </span>
              </label>
              <label className="flex cursor-pointer items-center gap-2 text-slate-600">
                <input
                  type="checkbox"
                  checked={resetCoverDesign}
                  onChange={(e) => setResetCoverDesign(e.target.checked)}
                  className="h-4 w-4 rounded text-rose-600"
                />
                <span>표지 디자인 스타일(템플릿·컬러·로고)까지 기본값으로 초기화</span>
              </label>
            </div>
          </div>

          {/* Footer */}
          <div className="flex items-center justify-end gap-2 border-t border-slate-200 bg-slate-50 px-5 py-3.5">
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            >
              취소
            </button>
            <button
              type="button"
              onClick={handleCreateNew}
              disabled={submitting}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-4 py-2 text-xs font-bold text-white shadow-sm hover:bg-emerald-800 disabled:opacity-50"
            >
              {submitting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FilePlus2 className="h-3.5 w-3.5" />}
              새 시방서 시작하기
            </button>
          </div>
        </div>
      </div>

      <FolderBrowserModal
        open={folderModalOpen}
        title="새 조경공사 도서 폴더 선택"
        initialPath={projDir || workspace?.folders?.effective_project_docs_dir || ''}
        onClose={() => setFolderModalOpen(false)}
        onSelect={(selected) => setProjDir(selected)}
      />
    </>
  )
}
