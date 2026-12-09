import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  ArrowRight,
  BookMarked,
  CheckCircle2,
  Columns2,
  Download,
  Eye,
  FileCode2,
  FileEdit,
  Loader2,
  Paperclip,
  RectangleHorizontal,
  RectangleVertical,
  Save,
  Send,
  Sparkles,
} from 'lucide-react'
import { api, consumeSsePost, triggerDownload } from '../api/client'
import { A4Preview } from '../components/A4Preview'
import { TipTapEditor } from '../components/TipTapEditor'
import { broadcastSync, useAppStore } from '../stores/appStore'
import type { FontFamily, Orientation, SpecialSectionItem } from '../types'

type ViewMode = 'split' | 'wysiwyg' | 'markdown' | 'preview'

export function SpecialSpecEditorWindow() {
  const { sectionId } = useParams<{ sectionId: string }>()
  const navigate = useNavigate()
  const { workspace, specialSpecs, settings, refreshAll, notify, setWorkingSpecialId } = useAppStore()

  const [section, setSection] = useState<SpecialSectionItem | null>(null)
  const [contentMd, setContentMd] = useState('')
  const [viewMode, setViewMode] = useState<ViewMode>('split')
  const [orientation, setOrientation] = useState<Orientation>('portrait')
  const [fontFamily, setFontFamily] = useState<FontFamily>('맑은 고딕')
  const [saveState, setSaveState] = useState<'saved' | 'saving' | 'dirty'>('saved')

  // AI partial revision
  const [instruction, setInstruction] = useState('')
  const [revising, setRevising] = useState(false)
  const [revStage, setRevStage] = useState('')

  // Export
  const [exportingFmt, setExportingFmt] = useState<string | null>(null)
  const [bannerMsg, setBannerMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null)

  const autoSaveTimer = useRef<number | null>(null)
  const numericId = Number(sectionId)

  const showBanner = (text: string, type: 'success' | 'error' = 'success') => {
    setBannerMsg({ text, type })
    window.setTimeout(() => setBannerMsg(null), 4500)
  }

  useEffect(() => {
    refreshAll().catch(() => {})
  }, [refreshAll])

  useEffect(() => {
    if (settings) {
      setOrientation(settings.page_orientation)
      setFontFamily(settings.default_font)
    }
  }, [settings])

  useEffect(() => {
    if (!numericId) return
    setWorkingSpecialId(numericId, true)
    api
      .getSpecialSection(numericId)
      .then((sec) => {
        setSection(sec)
        setContentMd(sec.content_md || '')
        setSaveState('saved')
      })
      .catch((e) => showBanner(e.message || '특기시방서 절을 불러오지 못했습니다.', 'error'))
  }, [numericId, setWorkingSpecialId])

  const persistContent = async (nextMd: string) => {
    if (!numericId) return
    setSaveState('saving')
    try {
      const updated = await api.saveSpecialSection(numericId, nextMd)
      setSection(updated)
      setSaveState('saved')
      broadcastSync('special')
    } catch {
      setSaveState('dirty')
    }
  }

  const handleContentChange = (nextMd: string) => {
    setContentMd(nextMd)
    setSaveState('dirty')
    if (autoSaveTimer.current) window.clearTimeout(autoSaveTimer.current)
    autoSaveTimer.current = window.setTimeout(() => {
      persistContent(nextMd)
    }, 900)
  }

  const handleAiRevise = async () => {
    if (!instruction.trim() || !numericId) return
    if (autoSaveTimer.current) window.clearTimeout(autoSaveTimer.current)
    await persistContent(contentMd)

    setRevising(true)
    setRevStage('특기 시방 원문자료 대조 및 AI 부분 수정 중...')
    let streamed = ''
    try {
      await consumeSsePost(
        `/api/special-specs/sections/${numericId}/revise-stream`,
        { instruction: instruction.trim() },
        (ev, data) => {
          if (ev === 'progress') setRevStage(data.stage || '')
          else if (ev === 'chunk') {
            streamed += data.text || ''
            setContentMd(streamed)
          } else if (ev === 'error') {
            showBanner(data.message || 'AI 수정 실패', 'error')
          } else if (ev === 'done' && data.section) {
            setSection(data.section)
            setContentMd(data.section.content_md || '')
            setSaveState('saved')
            setInstruction('')
            broadcastSync('special')
            showBanner('AI 부분 수정이 특기시방서 본문에 반영되었습니다.')
          }
        }
      )
    } catch (e: any) {
      showBanner(e?.message || 'AI 수정 스트리밍 오류', 'error')
    } finally {
      setRevising(false)
      setRevStage('')
    }
  }

  const handleExport = async (fmt: 'hwpx' | 'docx' | 'pdf') => {
    if (!numericId) return
    if (saveState !== 'saved') await persistContent(contentMd)
    setExportingFmt(fmt)
    try {
      const res = await api.exportSpecialSection(numericId, fmt, fontFamily, orientation)
      broadcastSync('exports')
      triggerDownload(res.download_url, res.export.file_name)
      showBanner(`${res.export.file_name} 내보내기 완료 (./output/special/ 저장됨)`)
    } catch (e: any) {
      showBanner(e?.message || '내보내기 실패', 'error')
    } finally {
      setExportingFmt(null)
    }
  }

  const handleApprove = async () => {
    if (!numericId) return
    if (saveState !== 'saved') await persistContent(contentMd)
    try {
      const updated = await api.approveSpecialSection(numericId, true, '별도 편집 창에서 검토 완료 및 승인')
      setSection(updated)
      broadcastSync('special')
      notify(`특기시방서 제${updated.section_no}절 승인 완료!`, 'success')
      showBanner(`특기시방서 제${updated.section_no}절 검토 완료 및 승인되었습니다!`)
    } catch (e: any) {
      showBanner(e?.message || '승인 처리 실패', 'error')
    }
  }

  const allSections = specialSpecs?.sections || []
  const curIdx = allSections.findIndex((s) => s.id === numericId)
  const nextSection = curIdx >= 0 && curIdx + 1 < allSections.length ? allSections[curIdx + 1] : null
  const projectName = workspace?.overview?.project_name || '조경공사 시방서'
  const chapterTitle = section?.chapter_title || specialSpecs?.chapter_title || '특기시방서'

  return (
    <div className="flex h-screen flex-col bg-slate-100 text-slate-900">
      {/* Top Action Bar */}
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-2.5 shadow-sm">
        <div className="flex items-center gap-3">
          <button
            onClick={() => navigate('/special-specs')}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            목록
          </button>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded bg-indigo-700 px-2 py-0.5 text-xs font-bold text-white">
                {chapterTitle} · 제{section?.section_no ?? '-'}절
              </span>
              <h1 className="text-sm font-extrabold text-slate-900">{section?.title || '불러오는 중...'}</h1>
              {section?.status === 'approved' ? (
                <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-bold text-emerald-800">
                  승인완료
                </span>
              ) : section?.status === 'pending' ? (
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-bold text-slate-600">
                  작성대기
                </span>
              ) : (
                <span className="rounded-full bg-sky-100 px-2 py-0.5 text-[11px] font-bold text-sky-800">검토대기</span>
              )}
              <span className="text-[11px] text-slate-400">
                {saveState === 'saving' ? '자동저장 중...' : saveState === 'dirty' ? '● 변경됨' : '✓ 자동저장됨'}
              </span>
            </div>
          </div>
        </div>

        {/* Center Controls: View Mode, Orientation, Font */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs">
            {(
              [
                ['split', '분할', Columns2],
                ['wysiwyg', '편집', FileEdit],
                ['markdown', 'MD', FileCode2],
                ['preview', 'A4', Eye],
              ] as const
            ).map(([m, label, Icon]) => (
              <button
                key={m}
                onClick={() => setViewMode(m)}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-semibold transition ${
                  viewMode === m ? 'bg-white text-emerald-800 shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            ))}
          </div>

          {/* Portrait / Landscape Toggle */}
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs">
            <button
              onClick={() => setOrientation('portrait')}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-semibold ${
                orientation === 'portrait' ? 'bg-slate-900 text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
              title="A4 세로 인쇄"
            >
              <RectangleVertical className="h-3.5 w-3.5" />세로
            </button>
            <button
              onClick={() => setOrientation('landscape')}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-semibold ${
                orientation === 'landscape' ? 'bg-slate-900 text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
              title="A4 가로 인쇄"
            >
              <RectangleHorizontal className="h-3.5 w-3.5" />가로
            </button>
          </div>

          <select
            value={fontFamily}
            onChange={(e) => setFontFamily(e.target.value as FontFamily)}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700"
          >
            <option value="맑은 고딕">맑은 고딕</option>
            <option value="함초롬바탕">함초롬바탕</option>
          </select>
        </div>

        {/* Right Actions: Save, Export (.hwpx/.docx/.pdf), Approve */}
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            onClick={() =>
              window.open('/sample-spec-window', 'landscape-sample-spec', 'width=1360,height=900,resizable=yes,scrollbars=yes')
            }
            className="inline-flex items-center gap-1 rounded-lg border border-emerald-300 bg-emerald-50 px-2.5 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
            title="양식 시방서 참고 창 열기"
          >
            <BookMarked className="h-3.5 w-3.5" />참고 양식
          </button>

          <button
            onClick={() => persistContent(contentMd)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
          >
            <Save className="h-3.5 w-3.5" />저장
          </button>

          {(['hwpx', 'docx', 'pdf'] as const).map((fmt) => (
            <button
              key={fmt}
              onClick={() => handleExport(fmt)}
              disabled={exportingFmt !== null}
              className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-bold transition disabled:opacity-50 ${
                fmt === 'hwpx'
                  ? 'bg-sky-700 text-white hover:bg-sky-800'
                  : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
              }`}
            >
              {exportingFmt === fmt ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
              .{fmt}
            </button>
          ))}

          <button
            onClick={handleApprove}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-1.5 text-xs font-bold text-white shadow-sm hover:bg-emerald-800"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            이 절 검토 완료 및 승인
          </button>

          {nextSection && section?.status === 'approved' && (
            <button
              onClick={() => navigate(`/editor/special/${nextSection.id}`)}
              className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-bold text-white hover:bg-slate-800"
            >
              다음 절 (제{nextSection.section_no}절)
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </header>

      {/* Banner Notification */}
      {bannerMsg && (
        <div
          className={`px-5 py-2 text-xs font-semibold ${
            bannerMsg.type === 'error' ? 'bg-rose-600 text-white' : 'bg-emerald-700 text-white'
          }`}
        >
          {bannerMsg.text}
        </div>
      )}

      {/* Referenced Source Files Strip (if any) */}
      {section && ((section.mapped_files?.length || 0) > 0 || (section.reference_logs?.length || 0) > 0) && (
        <div className="flex flex-wrap items-center gap-1.5 border-b border-indigo-100 bg-indigo-50/60 px-4 py-1.5 text-[11px] text-indigo-900">
          <Paperclip className="h-3.5 w-3.5 text-indigo-600" />
          <span className="font-bold">참조 원문자료:</span>
          {(section.mapped_files?.length
            ? section.mapped_files
            : section.reference_logs.filter((l) => l.file).map((l) => l.file!)
          ).map((fname) => (
            <span key={fname} className="rounded bg-white px-2 py-0.5 font-medium text-indigo-800 ring-1 ring-indigo-200">
              {fname}
            </span>
          ))}
        </div>
      )}

      {/* AI Partial Revision Bar */}
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-emerald-50/70 px-4 py-2">
        <span className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-900">
          <Sparkles className="h-4 w-4 text-emerald-700" />
          AI 부분 수정 요청
        </span>
        <input
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && !revising && handleAiRevise()}
          placeholder='예: "원문 규격서의 도장 두께·방청 성능 및 하자보수 기간(2년) 항목을 표로 보완해줘"'
          className="min-w-[260px] flex-1 rounded-lg border border-emerald-300 bg-white px-3 py-1.5 text-xs focus:border-emerald-600 focus:outline-none"
        />
        <button
          onClick={handleAiRevise}
          disabled={revising || !instruction.trim()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-emerald-800 disabled:opacity-45"
        >
          {revising ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
          {revising ? revStage || '수정 반영 중...' : '수정 반영'}
        </button>
      </div>

      {/* Main Split Workspace */}
      <div className="flex flex-1 overflow-hidden">
        {/* Left Editor Pane */}
        {(viewMode === 'split' || viewMode === 'wysiwyg' || viewMode === 'markdown') && (
          <div
            className={`${viewMode === 'split' ? 'w-1/2 border-r border-slate-200' : 'w-full'} flex flex-col overflow-hidden p-3`}
          >
            {viewMode === 'markdown' ? (
              <textarea
                value={contentMd}
                onChange={(e) => handleContentChange(e.target.value)}
                className="h-full w-full resize-none rounded-xl border border-slate-200 bg-white p-5 font-mono text-xs leading-relaxed text-slate-800 focus:border-emerald-600 focus:outline-none"
              />
            ) : (
              <TipTapEditor markdown={contentMd} onChange={handleContentChange} />
            )}
          </div>
        )}

        {/* Right Live A4 Print Preview */}
        {(viewMode === 'split' || viewMode === 'preview') && (
          <div className={`${viewMode === 'split' ? 'w-1/2' : 'w-full'} overflow-auto bg-slate-200/80 px-4 py-2`}>
            <A4Preview
              markdown={contentMd}
              headerText={`${projectName} | ${chapterTitle} 제${section?.section_no ?? ''}절 ${section?.title ?? ''}`}
              fontFamily={fontFamily}
              orientation={orientation}
            />
          </div>
        )}
      </div>
    </div>
  )
}
