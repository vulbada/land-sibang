import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  BookMarked,
  CheckCircle2,
  Download,
  ExternalLink,
  FileCode2,
  FileText,
  FolderOpen,
  Globe,
  HardDrive,
  Link2,
  Loader2,
  RectangleHorizontal,
  RectangleVertical,
  RefreshCw,
  ShieldCheck,
  Unlink,
  Upload,
} from 'lucide-react'
import { api } from '../api/client'
import { A4Preview } from '../components/A4Preview'
import { CoverCanvas } from '../components/CoverCanvas'
import { FolderBrowserModal } from '../components/FolderBrowserModal'
import { broadcastSync, useAppStore } from '../stores/appStore'
import type { CoverConfig, FontFamily, Orientation } from '../types'

interface SampleChapter {
  id: number
  chapter_no: number
  title: string
  description: string
  mapped_codes: string[]
  sections: { section_code: string; title: string; mapped_codes: string[] }[]
  content_md: string
}

interface SampleSpecData {
  cover: CoverConfig
  chapters: SampleChapter[]
  writing_guide: { step: string; title: string; summary: string }[]
  official_links: { name: string; category: string; code_scope: string; url: string; description: string }[]
}

interface Props {
  standalone?: boolean
}

export function SampleSpecPage({ standalone = false }: Props) {
  const { styleTemplate, refreshStyleTemplate, notify } = useAppStore()

  const [sectionMode, setSectionMode] = useState<'linked' | 'builtin'>('linked')
  const [data, setData] = useState<SampleSpecData | null>(null)
  const [activeTab, setActiveTab] = useState<'cover' | 'toc' | number>('cover')
  const [selectedLinkedFile, setSelectedLinkedFile] = useState<string>('')
  const [viewRawMd, setViewRawMd] = useState(false)
  const [linkedRawMd, setLinkedRawMd] = useState(false)
  const [orientation, setOrientation] = useState<Orientation>('portrait')
  const [fontFamily, setFontFamily] = useState<FontFamily>('맑은 고딕')
  const [downloadingFmt, setDownloadingFmt] = useState<string | null>(null)

  const [folderInput, setFolderInput] = useState('')
  const [linking, setLinking] = useState(false)
  const [folderBrowserOpen, setFolderBrowserOpen] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')

  useEffect(() => {
    refreshStyleTemplate().catch(() => {})
    fetch('/api/sample-spec')
      .then((r) => r.json())
      .then((d: SampleSpecData) => {
        setData(d)
        if (d.chapters.length > 0) setActiveTab(d.chapters[0].id)
      })
      .catch((e) => setErrorMsg(e?.message || '샘플 시방서를 불러오지 못했습니다.'))
  }, [refreshStyleTemplate])

  useEffect(() => {
    if (styleTemplate) {
      setFolderInput(styleTemplate.folder_path || '')
      if (styleTemplate.files.length > 0 && !styleTemplate.files.some((f) => f.file_path === selectedLinkedFile)) {
        setSelectedLinkedFile(styleTemplate.files[0].file_path)
      }
    }
  }, [styleTemplate, selectedLinkedFile])

  const handleLinkFolder = async (targetFolder?: string) => {
    const p = (targetFolder ?? folderInput).trim()
    if (!p) return
    setLinking(true)
    setErrorMsg('')
    try {
      await api.linkStyleTemplateFolder(p, styleTemplate?.include_subfolders ?? true, styleTemplate?.apply_to_ai ?? true)
      await refreshStyleTemplate()
      broadcastSync('style')
      setSectionMode('linked')
      notify('양식 시방서 폴더가 연결되고 스타일 패턴이 분석되었습니다.', 'success')
    } catch (e: any) {
      setErrorMsg(e?.message || '양식 시방서 폴더 연결 실패')
    } finally {
      setLinking(false)
    }
  }

  const handleBrowseNative = async () => {
    try {
      const res = await api.browseStyleTemplateFolder(folderInput || undefined)
      if (!res.cancelled && res.path) {
        setFolderInput(res.path)
        await handleLinkFolder(res.path)
      }
    } catch {
      setFolderBrowserOpen(true)
    }
  }

  const handleRescan = async () => {
    setLinking(true)
    setErrorMsg('')
    try {
      await api.rescanStyleTemplate()
      await refreshStyleTemplate()
      broadcastSync('style')
      notify('양식 시방서 폴더를 새로고침하고 스타일을 재분석했습니다.', 'success')
    } catch (e: any) {
      setErrorMsg(e?.message || '양식 폴더 새로고침 실패')
    } finally {
      setLinking(false)
    }
  }

  const handleUpload = async (file: File | null) => {
    if (!file) return
    setLinking(true)
    setErrorMsg('')
    try {
      await api.uploadStyleTemplate(file)
      await refreshStyleTemplate()
      broadcastSync('style')
      setSectionMode('linked')
      notify(`${file.name} 파일을 양식 시방서 폴더에 추가하고 다시 분석했습니다.`, 'success')
    } catch (e: any) {
      setErrorMsg(e?.message || '양식 파일 업로드 실패')
    } finally {
      setLinking(false)
    }
  }

  const handleUnlink = async () => {
    await api.unlinkStyleTemplate()
    await refreshStyleTemplate()
    broadcastSync('style')
    setSelectedLinkedFile('')
    notify('양식 시방서 폴더 링크를 해제했습니다.', 'info')
  }

  const handleDownloadSample = async (fmt: 'hwpx' | 'docx' | 'pdf') => {
    setDownloadingFmt(fmt)
    setErrorMsg('')
    try {
      const res = await fetch('/api/sample-spec/export', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ format: fmt, font_family: fontFamily, orientation }),
      })
      if (!res.ok) throw new Error(`샘플 다운로드 실패 (${res.status})`)
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      const orientTag = orientation === 'landscape' ? '가로' : '세로'
      a.download = `샘플_조경공사_시방서_표준양식_${orientTag}.${fmt}`
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
    } catch (e: any) {
      setErrorMsg(e?.message || '샘플 다운로드 중 오류가 발생했습니다.')
    } finally {
      setDownloadingFmt(null)
    }
  }

  const activeChapter = data && typeof activeTab === 'number' ? data.chapters.find((c) => c.id === activeTab) : null
  const activeLinkedFileObj = styleTemplate?.files.find((f) => f.file_path === selectedLinkedFile) || styleTemplate?.files[0]
  const prof = styleTemplate?.style_profile || {}

  return (
    <div className={standalone ? 'min-h-screen bg-slate-50 p-6' : 'space-y-6'}>
      <div className={standalone ? 'mx-auto max-w-7xl space-y-6' : 'space-y-6'}>
        {/* Header */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-indigo-700">
              <BookMarked className="h-3.5 w-3.5" />
              별도 분리 · 양식 시방서 폴더 링크 및 표준 샘플
            </span>
            <h2 className="mt-0.5 text-2xl font-extrabold text-slate-900">양식 시방서 (폴더 링크 · 문체 참고)</h2>
            <p className="mt-1 text-sm text-slate-500">
              참고 시방서(KCS/KDS 기준 인덱스)와 완전히 분리된 <strong>양식 시방서 폴더</strong>를 링크하여 완료된 시방서의 구성·번호체계·표 양식·문체를 참고하고 AI 작성에 반영합니다.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {!standalone && (
              <button
                onClick={() => window.open('/sample-spec-window', 'landscape-sample-spec', 'width=1360,height=900,resizable=yes,scrollbars=yes')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
              >
                <ExternalLink className="h-3.5 w-3.5" />별도 창으로 띄워두기
              </button>
            )}

            <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5 text-xs">
              <button
                onClick={() => setOrientation('portrait')}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 font-semibold ${
                  orientation === 'portrait' ? 'bg-slate-900 text-white' : 'text-slate-600'
                }`}
              >
                <RectangleVertical className="h-3.5 w-3.5" />세로
              </button>
              <button
                onClick={() => setOrientation('landscape')}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 font-semibold ${
                  orientation === 'landscape' ? 'bg-slate-900 text-white' : 'text-slate-600'
                }`}
              >
                <RectangleHorizontal className="h-3.5 w-3.5" />가로
              </button>
            </div>

            <select
              value={fontFamily}
              onChange={(e) => setFontFamily(e.target.value as FontFamily)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs font-semibold text-slate-700"
            >
              <option value="맑은 고딕">맑은 고딕</option>
              <option value="함초롬바탕">함초롬바탕</option>
            </select>
          </div>
        </div>

        {errorMsg && <div className="rounded-lg bg-rose-50 px-4 py-2 text-xs font-semibold text-rose-700">{errorMsg}</div>}

        {/* Mode Switcher */}
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-3">
          <button
            onClick={() => setSectionMode('linked')}
            className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-bold transition ${
              sectionMode === 'linked'
                ? 'bg-indigo-700 text-white shadow-sm'
                : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100'
            }`}
          >
            <Link2 className="h-4 w-4" />
            양식 시방서 폴더 링크 관리
            {styleTemplate?.linked && (
              <span className="rounded-full bg-white/20 px-2 py-0.5 text-[10px]">
                {styleTemplate.file_count}개 파일
              </span>
            )}
          </button>
          <button
            onClick={() => setSectionMode('builtin')}
            className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-bold transition ${
              sectionMode === 'builtin'
                ? 'bg-emerald-700 text-white shadow-sm'
                : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100'
            }`}
          >
            <BookMarked className="h-4 w-4" />
            기본 내장 KCS 34 완성 샘플 & 공식 링크
          </button>
        </div>

        {/* SECTION A: User Linked Style Template Folder */}
        {sectionMode === 'linked' && (
          <div className="space-y-5">
            <section className="rounded-xl border border-indigo-200 bg-white p-5 shadow-sm">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
                    <Link2 className="h-4 w-4 text-indigo-700" />
                    양식 시방서 폴더 연결 (PC 내 완료된 참고 시방서 폴더 지정)
                  </h3>
                  <p className="mt-0.5 text-xs text-slate-500">
                    폴더 내 모든 시방서 문서(.hwpx, .hwp, .docx, .pdf, .md, .txt)의 양식·문체를 통합 분석합니다. (KCS 기준 인덱스와 완전 격리)
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-3">
                  <label className="flex cursor-pointer items-center gap-1.5 text-xs font-medium text-slate-700">
                    <input
                      type="checkbox"
                      checked={Boolean(styleTemplate?.include_subfolders ?? true)}
                      onChange={async (e) => {
                        await api.updateStyleTemplateOptions({ include_subfolders: e.target.checked })
                        await refreshStyleTemplate()
                        broadcastSync('style')
                      }}
                      className="h-4 w-4 rounded border-slate-300 text-indigo-700"
                    />
                    하위 폴더 포함
                  </label>
                  <label className="flex cursor-pointer items-center gap-2 rounded-lg bg-indigo-50 px-3 py-1.5 text-xs font-bold text-indigo-900">
                    <input
                      type="checkbox"
                      checked={Boolean(styleTemplate?.apply_to_ai ?? true)}
                      onChange={async (e) => {
                        await api.updateStyleTemplateOptions({ apply_to_ai: e.target.checked })
                        await refreshStyleTemplate()
                        broadcastSync('style')
                      }}
                      className="h-4 w-4 rounded border-indigo-300 text-indigo-700"
                    />
                    AI 작성 시 양식 서식·문체 반영
                  </label>
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                <input
                  value={folderInput}
                  onChange={(e) => setFolderInput(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleLinkFolder()}
                  placeholder="예: D:\양식시방서\완료_조경공사_시방서"
                  className="min-w-[260px] flex-1 rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs focus:border-indigo-600 focus:outline-none"
                />
                <button
                  onClick={() => handleLinkFolder()}
                  disabled={linking || !folderInput.trim()}
                  className="rounded-lg bg-indigo-700 px-4 py-2 text-xs font-bold text-white hover:bg-indigo-800 disabled:opacity-40"
                >
                  {linking ? '스캔·분석 중...' : '폴더 연결'}
                </button>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-2">
                <button
                  onClick={handleBrowseNative}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-300 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-800 hover:bg-indigo-100"
                >
                  <FolderOpen className="h-3.5 w-3.5" />OS 폴더 선택
                </button>
                <button
                  onClick={() => setFolderBrowserOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                >
                  <HardDrive className="h-3.5 w-3.5" />웹 폴더 탐색
                </button>
                {styleTemplate?.default_template_dir && (
                  <button
                    onClick={() => {
                      setFolderInput(styleTemplate.default_template_dir)
                      handleLinkFolder(styleTemplate.default_template_dir)
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                  >
                    기본 ./양식 시방서 연결
                  </button>
                )}
                {styleTemplate?.linked && (
                  <button
                    onClick={handleRescan}
                    disabled={linking}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${linking ? 'animate-spin' : ''}`} />폴더 새로고침
                  </button>
                )}
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100">
                  <Upload className="h-3.5 w-3.5" />폴더에 양식 파일 추가
                  <input
                    type="file"
                    accept=".hwpx,.hwp,.docx,.pdf,.md,.txt"
                    className="hidden"
                    onChange={(e) => handleUpload(e.target.files?.[0] || null)}
                  />
                </label>
                {styleTemplate?.linked && (
                  <button
                    onClick={handleUnlink}
                    className="ml-auto inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                  >
                    <Unlink className="h-3.5 w-3.5" />링크 해제
                  </button>
                )}
              </div>
            </section>

            {/* Linked Folder Style Profile & File-by-File Preview */}
            {styleTemplate?.linked ? (
              <>
                <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <ShieldCheck className="h-4 w-4 text-indigo-700" />
                      <h3 className="text-sm font-bold text-slate-900">
                        연결된 양식 폴더 통합 스타일 분석: {styleTemplate.folder_name} ({styleTemplate.file_count}개 파일)
                      </h3>
                    </div>
                    <span className="text-[11px] text-slate-400">
                      총 {(prof.char_count || 0).toLocaleString()}자 · 표 {prof.table_count ?? 0}개 · 분석시각 {styleTemplate.parsed_at?.replace('T', ' ')}
                    </span>
                  </div>

                  {styleTemplate.warning_msg && (
                    <div className="mb-3 flex items-center gap-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
                      <AlertTriangle className="h-4 w-4 shrink-0" />
                      {styleTemplate.warning_msg}
                    </div>
                  )}

                  <div className="grid grid-cols-1 gap-3 md:grid-cols-4 text-xs">
                    <div className="rounded-lg bg-slate-50 p-3 ring-1 ring-slate-200">
                      <div className="font-bold text-slate-500">문체 / 어조</div>
                      <div className="mt-1 font-bold text-slate-900">{prof.tone_summary || '분석됨'}</div>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-3 ring-1 ring-slate-200">
                      <div className="font-bold text-slate-500">감지된 계층 번호체계</div>
                      <div className="mt-1 font-semibold text-indigo-800">
                        {(prof.numbering_detected || []).join(' · ') || '기본 계층'}
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-3 ring-1 ring-slate-200">
                      <div className="font-bold text-slate-500">3단 표준 구성</div>
                      <div className="mt-1 font-bold text-emerald-700">
                        {prof.has_three_part_structure ? '✓ 1.일반사항 / 2.자재 / 3.시공 확인' : '사용자 정의 구성'}
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-3 ring-1 ring-slate-200">
                      <div className="font-bold text-slate-500">추출된 장(Chapter) 패턴</div>
                      <div className="mt-1 truncate font-semibold text-slate-800" title={(prof.chapter_headings || []).join(', ')}>
                        {(prof.chapter_headings || []).length > 0
                          ? `${prof.chapter_headings!.length}개 장 (${prof.chapter_headings![0]} 등)`
                          : '절 단위 구성'}
                      </div>
                    </div>
                  </div>
                </section>

                {/* File Tabs & Preview */}
                {styleTemplate.files.length > 0 && (
                  <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-4 py-2.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {styleTemplate.files.map((f) => {
                          const active = activeLinkedFileObj?.file_path === f.file_path
                          return (
                            <button
                              key={f.file_path}
                              onClick={() => setSelectedLinkedFile(f.file_path)}
                              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                                active
                                  ? 'bg-indigo-700 text-white'
                                  : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100'
                              }`}
                            >
                              <FileText className="h-3.5 w-3.5" />
                              {f.rel_path}
                            </button>
                          )
                        })}
                      </div>
                      <button
                        onClick={() => setLinkedRawMd(!linkedRawMd)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                      >
                        {linkedRawMd ? <FileText className="h-3.5 w-3.5" /> : <FileCode2 className="h-3.5 w-3.5" />}
                        {linkedRawMd ? 'A4 양식 미리보기' : '추출 원문 보기'}
                      </button>
                    </div>
                    <div className="max-h-[72vh] overflow-auto bg-slate-200/80 p-6">
                      {linkedRawMd ? (
                        <pre className="mx-auto max-w-4xl whitespace-pre-wrap rounded-xl bg-slate-950 p-6 font-mono text-xs leading-relaxed text-slate-100">
                          {(activeLinkedFileObj?.preview || '(추출된 내용 없음)').replace(/<!--\s*Page\s+(\d+)\s*-->/g, '[Page $1]')}
                        </pre>
                      ) : (
                        <A4Preview
                          markdown={(activeLinkedFileObj?.preview || '(추출된 내용 없음)').replace(/<!--\s*Page\s+(\d+)\s*-->/g, '[Page $1]')}
                          headerText={`[양식 시방서] ${activeLinkedFileObj?.rel_path || ''}`}
                          fontFamily={fontFamily}
                          orientation={orientation}
                        />
                      )}
                    </div>
                  </section>
                )}
              </>
            ) : (
              <div className="rounded-xl border border-dashed border-indigo-300 bg-white py-14 text-center">
                <FolderOpen className="mx-auto h-8 w-8 text-indigo-400" />
                <p className="mt-3 text-sm font-bold text-slate-800">아직 연결된 양식 시방서 폴더가 없습니다.</p>
                <p className="mt-1 text-xs text-slate-500">
                  상단에서 완료된 참고 시방서 폴더를 선택하거나, <strong>[기본 내장 KCS 34 완성 샘플]</strong> 탭에서 표준 양식을 바로 확인하세요.
                </p>
              </div>
            )}
          </div>
        )}

        {/* SECTION B: Built-in Completed KCS 34 Sample & Official Links */}
        {sectionMode === 'builtin' && data && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
              <span className="text-xs font-bold text-slate-700">
                기본 내장 완료 샘플 시방서 다운로드 ({orientation === 'landscape' ? 'A4 가로' : 'A4 세로'} · {fontFamily})
              </span>
              <div className="flex flex-wrap gap-1.5">
                {(['hwpx', 'docx', 'pdf'] as const).map((fmt) => (
                  <button
                    key={fmt}
                    onClick={() => handleDownloadSample(fmt)}
                    disabled={downloadingFmt !== null}
                    className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-bold transition disabled:opacity-50 ${
                      fmt === 'hwpx'
                        ? 'bg-sky-700 text-white hover:bg-sky-800'
                        : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
                    }`}
                  >
                    {downloadingFmt === fmt ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
                    샘플 .{fmt.toUpperCase()}
                  </button>
                ))}
              </div>
            </div>

            <section className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4">
              {data.writing_guide.map((g) => (
                <div key={g.step} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="text-[11px] font-bold text-emerald-700">{g.step}</div>
                  <div className="mt-0.5 text-sm font-extrabold text-slate-900">{g.title}</div>
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{g.summary}</p>
                </div>
              ))}
            </section>

            <section className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-4 py-2.5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <button
                    onClick={() => setActiveTab('cover')}
                    className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                      activeTab === 'cover' ? 'bg-emerald-700 text-white' : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100'
                    }`}
                  >
                    표지 양식
                  </button>
                  <button
                    onClick={() => setActiveTab('toc')}
                    className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                      activeTab === 'toc' ? 'bg-emerald-700 text-white' : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100'
                    }`}
                  >
                    전체 목차 양식
                  </button>
                  {data.chapters.map((ch) => (
                    <button
                      key={ch.id}
                      onClick={() => setActiveTab(ch.id)}
                      className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                        activeTab === ch.id ? 'bg-emerald-700 text-white' : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100'
                      }`}
                    >
                      제{ch.chapter_no}장 {ch.title}
                    </button>
                  ))}
                </div>
                {activeChapter && (
                  <button
                    onClick={() => setViewRawMd(!viewRawMd)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                  >
                    {viewRawMd ? <FileText className="h-3.5 w-3.5" /> : <FileCode2 className="h-3.5 w-3.5" />}
                    {viewRawMd ? 'A4 실물 양식 보기' : '마크다운 원문 보기'}
                  </button>
                )}
              </div>

              <div className="max-h-[72vh] overflow-auto bg-slate-200/80 p-6">
                {activeTab === 'cover' && (
                  <CoverCanvas
                    config={{ ...data.cover, font_family: fontFamily, page_orientation: orientation }}
                    orientation={orientation}
                    scale={orientation === 'landscape' ? 0.85 : 0.9}
                  />
                )}
                {activeTab === 'toc' && (
                  <div
                    style={{
                      width: orientation === 'landscape' ? '297mm' : '210mm',
                      minHeight: orientation === 'landscape' ? '180mm' : '240mm',
                      maxWidth: '100%',
                      fontFamily:
                        fontFamily === '함초롬바탕'
                          ? '"HCR Batang", "함초롬바탕", serif'
                          : '"Malgun Gothic", "맑은 고딕", sans-serif',
                    }}
                    className="mx-auto bg-white px-[18mm] py-[18mm] shadow-lg ring-1 ring-slate-300"
                  >
                    <h3 className="mb-8 text-center text-2xl font-extrabold tracking-[0.4em] text-slate-900">목 차</h3>
                    <div className="space-y-4">
                      {data.chapters.map((ch) => (
                        <div key={ch.id}>
                          <div className="flex items-center justify-between border-b border-dotted border-slate-300 pb-1 text-sm font-extrabold text-slate-900">
                            <span>제{ch.chapter_no}장 {ch.title}</span>
                            <span className="font-mono text-xs font-medium text-emerald-700">[{ch.mapped_codes.join(', ')}]</span>
                          </div>
                          <div className="mt-1.5 space-y-1 pl-6">
                            {ch.sections.map((s) => (
                              <div key={s.section_code} className="text-xs text-slate-700">
                                {s.section_code} {s.title}
                              </div>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                {activeChapter &&
                  (viewRawMd ? (
                    <pre className="mx-auto max-w-4xl whitespace-pre-wrap rounded-xl bg-slate-950 p-6 font-mono text-xs leading-relaxed text-slate-100">
                      {activeChapter.content_md}
                    </pre>
                  ) : (
                    <A4Preview
                      markdown={activeChapter.content_md}
                      headerText={`한강수변 근린공원 조성사업 (샘플) | 제${activeChapter.chapter_no}장 ${activeChapter.title}`}
                      fontFamily={fontFamily}
                      orientation={orientation}
                    />
                  ))}
              </div>
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-3 flex items-center gap-2">
                <Globe className="h-4 w-4 text-emerald-700" />
                <h3 className="text-sm font-bold text-slate-900">대한민국 공식 건설기준·참고 시방서 열람 링크</h3>
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {data.official_links.map((lk) => (
                  <a
                    key={lk.url}
                    href={lk.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="group flex flex-col justify-between rounded-lg border border-slate-200 p-4 transition hover:border-emerald-500 hover:bg-emerald-50/40"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="rounded bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800">{lk.category}</span>
                        <ExternalLink className="h-3.5 w-3.5 text-slate-400 group-hover:text-emerald-700" />
                      </div>
                      <div className="mt-1.5 text-sm font-extrabold text-slate-900 group-hover:text-emerald-800">{lk.name}</div>
                      <div className="mt-0.5 font-mono text-[11px] font-semibold text-slate-600">{lk.code_scope}</div>
                      <p className="mt-1.5 text-xs text-slate-500">{lk.description}</p>
                    </div>
                    <div className="mt-2 flex items-center gap-1 text-[11px] font-semibold text-emerald-700">
                      <CheckCircle2 className="h-3 w-3" />
                      {lk.url}
                    </div>
                  </a>
                ))}
              </div>
            </section>
          </div>
        )}

        {/* Unified Folder Browser Modal */}
        <FolderBrowserModal
          open={folderBrowserOpen}
          title="양식 시방서 폴더 선택"
          initialPath={folderInput || styleTemplate?.default_template_dir || ''}
          onClose={() => setFolderBrowserOpen(false)}
          onSelect={(selectedFolder) => {
            setFolderInput(selectedFolder)
            handleLinkFolder(selectedFolder)
          }}
        />
      </div>
    </div>
  )
}
