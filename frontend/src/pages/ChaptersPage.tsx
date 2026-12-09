import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  ExternalLink,
  FileCode2,
  Lock,
  Play,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Terminal,
} from 'lucide-react'
import { consumeSsePost } from '../api/client'
import { broadcastSync, useAppStore } from '../stores/appStore'
import type { ChapterItem, ReferenceLogItem } from '../types'

export function ChaptersPage() {
  const navigate = useNavigate()
  const { toc, chapters, workingChapterId, setWorkingChapterId, refreshToc, refreshChapters, notify } = useAppStore()

  const [activeGenId, setActiveGenId] = useState<number | null>(null)
  const [progress, setProgress] = useState(0)
  const [stageMsg, setStageMsg] = useState('')
  const [liveLogs, setLiveLogs] = useState<ReferenceLogItem[]>([])
  const [liveText, setLiveText] = useState('')

  useEffect(() => {
    refreshToc().catch(() => {})
    refreshChapters().catch(() => {})
  }, [refreshToc, refreshChapters])

  const tocApproved = Boolean(toc?.approved)

  const openEditorWindow = (ch: ChapterItem) => {
    setWorkingChapterId(ch.id, true)
    const win = window.open(
      `/editor/chapter/${ch.id}`,
      `landscape-editor-${ch.id}`,
      'width=1440,height=920,resizable=yes,scrollbars=yes'
    )
    if (!win) {
      navigate(`/editor/chapter/${ch.id}`)
    }
  }

  const openFullscreenEditor = (ch: ChapterItem) => {
    setWorkingChapterId(ch.id, true)
    navigate(`/editor/chapter/${ch.id}`)
  }

  const handleGenerateChapter = async (ch: ChapterItem) => {
    if (!tocApproved) {
      notify('먼저 Step 2에서 [목차 최종 승인]을 완료해 주세요.', 'error')
      return
    }
    setWorkingChapterId(ch.id, true)
    setActiveGenId(ch.id)
    setProgress(3)
    setStageMsg(`제${ch.chapter_no}장 ${ch.title} 생성 준비 중...`)
    setLiveLogs([])
    setLiveText('')

    try {
      await consumeSsePost(`/api/chapters/${ch.id}/generate-stream`, undefined, (event, data) => {
        if (event === 'progress') {
          setProgress(data.percent ?? 0)
          setStageMsg(data.stage ?? '')
        } else if (event === 'log') {
          setLiveLogs((prev) => [...prev, data])
        } else if (event === 'chunk') {
          setLiveText((prev) => prev + (data.text || ''))
        } else if (event === 'error') {
          notify(data.message || '생성 중 오류 발생', 'error')
        } else if (event === 'done') {
          notify(`제${ch.chapter_no}장 ${ch.title} 초안 작성이 완료되었습니다! 별도 창에서 검토·편집하세요.`, 'success')
        }
      })
      await refreshChapters()
      broadcastSync('chapters')
    } catch (e: any) {
      notify(e?.message || 'SSE 스트리밍 연결 실패', 'error')
    } finally {
      setActiveGenId(null)
    }
  }

  const statusBadge = (status: ChapterItem['status'], isGenerating: boolean) => {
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

  // First unapproved chapter index for sequential guidance
  const nextPendingIdx = chapters.findIndex((c) => c.status !== 'approved')

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-emerald-700">Step 3 · 장별 순차 작성 및 별도 창 검토</span>
          <h2 className="mt-0.5 text-2xl font-extrabold text-slate-900">장(Chapter)별 시방서 작성</h2>
          <p className="mt-1 text-sm text-slate-500">
            제1장부터 순차적으로 절 단위 분할 작성 후, 별도 미리보기·편집 창에서 검토·개별 내보내기 및 승인을 진행합니다.
          </p>
        </div>
      </div>

      {!tocApproved && (
        <div className="flex items-center justify-between rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
          <div className="flex items-center gap-2 font-semibold">
            <Lock className="h-4 w-4" />
            목차가 아직 최종 승인되지 않아 본문 작성이 잠겨 있습니다.
          </div>
          <button
            onClick={() => navigate('/toc')}
            className="rounded-lg bg-amber-700 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-amber-800"
          >
            Step 2 목차 승인하러 가기
          </button>
        </div>
      )}

      {/* Live SSE Generation Stream Panel */}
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
            <div className="h-full rounded-full bg-emerald-500 transition-all duration-300" style={{ width: `${progress}%` }} />
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg bg-slate-900 p-3">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-bold text-slate-400">
                <Terminal className="h-3.5 w-3.5" />
                AI 참조 파일 및 KCS 코드 실시간 로그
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

      {/* Chapter Cards */}
      <div className="space-y-3.5">
        {chapters.map((ch, idx) => {
          const isGenerating = activeGenId === ch.id || ch.status === 'generating'
          const isWorking = workingChapterId === ch.id
          const isRecommendedNext = idx === nextPendingIdx
          const isHighlighted = isGenerating || isWorking || (workingChapterId === null && isRecommendedNext && tocApproved)
          const gr = ch.guardrail_report || {}
          const hasDraft = (ch.content_length || 0) > 0

          // Prominent visual emphasis for the chapter currently being worked on
          const cardStyle = isGenerating
            ? 'border-2 border-emerald-500 border-l-[6px] border-l-emerald-600 bg-emerald-50/80 shadow-lg ring-4 ring-emerald-200/70'
            : isWorking
            ? 'border-2 border-indigo-500 border-l-[6px] border-l-indigo-600 bg-indigo-50/60 shadow-md ring-2 ring-indigo-200'
            : isHighlighted
            ? 'border border-emerald-400 border-l-[6px] border-l-emerald-500 bg-emerald-50/30 shadow-sm ring-1 ring-emerald-200'
            : ch.status === 'approved'
            ? 'border border-slate-200 border-l-[4px] border-l-emerald-400 bg-white shadow-sm'
            : 'border border-slate-200 bg-white shadow-sm hover:border-slate-300'

          return (
            <div
              key={ch.id}
              onClick={() => setWorkingChapterId(ch.id, true)}
              className={`cursor-pointer rounded-xl p-5 transition-all duration-200 ${cardStyle}`}
            >
              {/* Top Info Section */}
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-md px-2.5 py-0.5 text-xs font-bold text-white ${
                      isGenerating ? 'bg-emerald-700' : isWorking ? 'bg-indigo-700' : 'bg-slate-900'
                    }`}
                  >
                    제{ch.chapter_no}장
                  </span>
                  <h3 className="text-base font-extrabold text-slate-900">{ch.title}</h3>
                  {statusBadge(ch.status, isGenerating)}

                  {isGenerating && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-extrabold text-emerald-900 ring-1 ring-emerald-300">
                      <RefreshCw className="h-3 w-3 animate-spin" />
                      {progress}% · {stageMsg || '작성 중'}
                    </span>
                  )}

                  {!isGenerating && isWorking && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-indigo-600 px-2.5 py-0.5 text-[11px] font-bold text-white shadow-sm">
                      <Sparkles className="h-3 w-3" />
                      현재 작업 중인 장
                    </span>
                  )}

                  {!isGenerating && !isWorking && isRecommendedNext && tocApproved && (
                    <span className="rounded-full bg-emerald-600 px-2 py-0.5 text-[10px] font-bold text-white">
                      다음 순차 작성 권장
                    </span>
                  )}
                </div>

                {/* Inline Progress Bar on the Generating Chapter Card */}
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

                <div className="flex flex-wrap items-center gap-1.5 text-xs text-slate-600">
                  {ch.sections.map((s) => (
                    <span key={s.id} className="rounded bg-white/80 px-2 py-0.5 ring-1 ring-slate-200/80">
                      {s.section_code} {s.title}
                    </span>
                  ))}
                </div>

                {ch.mapped_codes.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1 pt-0.5">
                    <span className="text-[11px] font-semibold text-slate-400">매핑 기준:</span>
                    {ch.mapped_codes.map((code) => (
                      <span key={code} className="rounded bg-emerald-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-emerald-800 ring-1 ring-emerald-200/70">
                        {code}
                      </span>
                    ))}
                  </div>
                )}

                {/* Guardrail Indicators */}
                {hasDraft && (
                  <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px]">
                    <span
                      className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-semibold ${
                        gr.valid_codes_only !== false ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'
                      }`}
                    >
                      <ShieldCheck className="h-3 w-3" />
                      {gr.valid_codes_only !== false
                        ? '허용 코드 검증 통과'
                        : `미등록 코드 감지: ${(gr.invalid_codes || []).join(', ')}`}
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-semibold ${
                        gr.has_standard_sections ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'
                      }`}
                    >
                      {gr.has_standard_sections ? <CheckCircle2 className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
                      1.일반사항 / 2.자재 / 3.시공
                    </span>
                    {(gr.annotations_found?.length || 0) > 0 && (
                      <span className="rounded bg-slate-100 px-2 py-0.5 font-medium text-slate-600">
                        구버전 주석 {gr.annotations_found?.length}건
                      </span>
                    )}
                    <span className="text-slate-400">본문 {(ch.content_length || 0).toLocaleString()}자</span>
                  </div>
                )}
              </div>

              {/* Dedicated Action Row:
                  - 미작성(!hasDraft): 일관된 좌정렬 (justify-start)
                  - 작성됨(hasDraft): 우정렬로 위치 이동 (justify-end) */}
              <div
                onClick={(e) => e.stopPropagation()}
                className={`mt-4 flex flex-wrap items-center gap-2 border-t pt-3 transition-all ${
                  isGenerating
                    ? 'border-emerald-200'
                    : isWorking
                    ? 'border-indigo-200'
                    : 'border-slate-100'
                } ${hasDraft ? 'justify-end' : 'justify-start'}`}
              >
                <button
                  onClick={() => handleGenerateChapter(ch)}
                  disabled={!tocApproved || activeGenId !== null}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-2 text-xs font-bold text-white shadow-sm hover:bg-emerald-800 disabled:opacity-40"
                >
                  {isGenerating ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                  {isGenerating ? '작성 진행 중...' : hasDraft ? '장 다시 작성' : '이 장 작성 시작'}
                </button>

                <button
                  onClick={() => openEditorWindow(ch)}
                  disabled={!hasDraft}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-bold text-white shadow-sm hover:bg-slate-800 disabled:opacity-35"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  별도 창 미리보기·편집
                </button>

                <button
                  onClick={() => openFullscreenEditor(ch)}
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
    </div>
  )
}
