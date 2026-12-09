import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { ArrowUp, Check, Folder, FolderOpen, HardDrive, X } from 'lucide-react'
import { api } from '../api/client'
import type { DirListing } from '../types'

interface Props {
  open: boolean
  title: string
  initialPath?: string
  onClose: () => void
  onSelect: (selectedPath: string) => void
}

export function FolderBrowserModal({ open, title, initialPath = '', onClose, onSelect }: Props) {
  const [listing, setListing] = useState<DirListing | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [manualInput, setManualInput] = useState(initialPath)

  const loadDir = async (targetPath: string, fallbackToRoot = false) => {
    setLoading(true)
    setError('')
    try {
      const res = await api.listDirs(targetPath)
      setListing(res)
      setManualInput(res.current_path)
    } catch (e: any) {
      if (fallbackToRoot && targetPath) {
        try {
          const res = await api.listDirs('')
          setListing(res)
          setManualInput(res.current_path)
          return
        } catch {
          // fall through
        }
      }
      setError(e?.message || '폴더를 열 수 없습니다.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (open) {
      loadDir(initialPath || '', true)
    }
  }, [open, initialPath])

  if (!open) return null

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
      <div className="flex max-h-[82vh] w-full max-w-2xl flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-5 py-3.5">
          <div className="flex items-center gap-2 font-bold text-slate-800">
            <FolderOpen className="h-5 w-5 text-emerald-700" />
            <span>{title}</span>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-200 hover:text-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Quick Links & Address Bar */}
        <div className="space-y-2 border-b border-slate-200 bg-white px-5 py-3">
          {listing?.quick_links && (
            <div className="flex flex-wrap gap-1.5">
              {listing.quick_links.map((ql) => (
                <button
                  key={ql.name}
                  onClick={() => loadDir(ql.path)}
                  className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-emerald-400 hover:bg-emerald-50 hover:text-emerald-800"
                >
                  <HardDrive className="h-3 w-3" />
                  {ql.name}
                </button>
              ))}
            </div>
          )}

          <div className="flex gap-2">
            <button
              onClick={() => loadDir(listing?.parent_path || '')}
              disabled={!listing?.current_path}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-40"
              title="상위 폴더"
            >
              <ArrowUp className="h-3.5 w-3.5" />
              상위
            </button>
            <input
              value={manualInput}
              onChange={(e) => setManualInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') loadDir(manualInput)
              }}
              placeholder="폴더 경로 입력 후 Enter (예: D:\표준시방서\조경)"
              className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-emerald-600 focus:outline-none"
            />
            <button
              onClick={() => loadDir(manualInput)}
              className="rounded-lg bg-slate-800 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-slate-700"
            >
              이동
            </button>
          </div>
          {error && <p className="text-xs text-rose-600">{error}</p>}
        </div>

        {/* Directory List */}
        <div className="flex-1 overflow-y-auto px-5 py-3">
          {loading ? (
            <div className="py-12 text-center text-sm text-slate-400">폴더 목록 불러오는 중...</div>
          ) : !listing || listing.directories.length === 0 ? (
            <div className="py-12 text-center text-sm text-slate-400">
              하위 폴더가 없습니다. (현재 폴더 내 파일 {listing?.file_count ?? 0}개)
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
              {listing.directories.map((d) => (
                <button
                  key={d.path}
                  onClick={() => loadDir(d.path)}
                  className="flex items-center gap-2.5 rounded-lg border border-transparent px-3 py-2 text-left text-sm text-slate-700 hover:border-emerald-200 hover:bg-emerald-50/70"
                >
                  <Folder className="h-4 w-4 shrink-0 text-amber-500" />
                  <span className="truncate font-medium">{d.name}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-5 py-3">
          <div className="truncate pr-3 text-xs text-slate-500">
            {listing?.current_path ? (
              <>
                선택 대상: <strong className="text-slate-800">{listing.current_path}</strong> (파일 {listing.file_count}개)
              </>
            ) : (
              '드라이브 또는 폴더를 선택하세요.'
            )}
          </div>
          <div className="flex shrink-0 gap-2">
            <button
              onClick={onClose}
              className="rounded-lg border border-slate-300 bg-white px-4 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100"
            >
              취소
            </button>
            <button
              disabled={!listing?.current_path}
              onClick={() => {
                if (listing?.current_path) {
                  onSelect(listing.current_path)
                  onClose()
                }
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-4 py-1.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-40"
            >
              <Check className="h-4 w-4" />이 폴더 선택
            </button>
          </div>
        </div>
      </div>
    </div>,
    document.body
  )
}
