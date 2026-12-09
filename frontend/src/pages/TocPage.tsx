import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowDown,
  ArrowRight,
  ArrowUp,
  CheckCircle2,
  GripVertical,
  Lock,
  Plus,
  Save,
  Sparkles,
  Trash2,
  Unlock,
} from 'lucide-react'
import { api } from '../api/client'
import { broadcastSync, useAppStore } from '../stores/appStore'
import type { TocChapter } from '../types'

export function TocPage() {
  const navigate = useNavigate()
  const { toc, workspace, refreshToc, refreshChapters, refreshWorkspace, notify } = useAppStore()

  const [draft, setDraft] = useState<TocChapter[]>([])
  const [dirty, setDirty] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [saving, setSaving] = useState(false)
  const [dragIdx, setDragIdx] = useState<number | null>(null)
  const [codePickerTarget, setCodePickerTarget] = useState<{ chIdx: number; secIdx?: number } | null>(null)

  useEffect(() => {
    refreshToc().catch(() => {})
    if (!workspace) refreshWorkspace().catch(() => {})
  }, [refreshToc, refreshWorkspace, workspace])

  useEffect(() => {
    if (toc) {
      setDraft(toc.chapters)
      setDirty(false)
    }
  }, [toc])

  const approved = Boolean(toc?.approved)
  const indexedCodes = workspace?.indexed_codes || []

  const renumber = (list: TocChapter[]): TocChapter[] =>
    list.map((ch, idx) => ({
      ...ch,
      chapter_no: idx + 1,
      sort_order: idx + 1,
      sections: ch.sections.map((s, sIdx) => ({
        ...s,
        section_code: `${idx + 1}.${sIdx + 1}`,
        sort_order: sIdx + 1,
      })),
    }))

  const updateDraft = (next: TocChapter[]) => {
    setDraft(renumber(next))
    setDirty(true)
  }

  const handleGenerate = async () => {
    setGenerating(true)
    try {
      await api.generateToc(true)
      await Promise.all([refreshToc(), refreshChapters()])
      broadcastSync('toc')
      notify('참고 시방서와 공사 도서를 대조하여 목차를 자동 생성했습니다.', 'success')
    } catch (e: any) {
      notify(e?.message || '목차 자동 생성 실패', 'error')
    } finally {
      setGenerating(false)
    }
  }

  const handleSave = async () => {
    setSaving(true)
    try {
      await api.saveToc(draft)
      await Promise.all([refreshToc(), refreshChapters()])
      setDirty(false)
      broadcastSync('toc')
      notify('목차 변경사항이 저장되었습니다.', 'success')
    } catch (e: any) {
      notify(e?.message || '목차 저장 실패', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleApproveToggle = async (nextApproved: boolean) => {
    try {
      if (nextApproved && dirty) {
        await api.saveToc(draft)
        setDirty(false)
      }
      await api.approveToc(nextApproved, nextApproved ? '사용자 목차 최종 승인' : '목차 편집을 위한 잠금 해제')
      await Promise.all([refreshToc(), refreshChapters()])
      broadcastSync('toc')
      notify(
        nextApproved
          ? '목차가 최종 승인되었습니다! 이제 Step 3에서 1장부터 순차 작성할 수 있습니다.'
          : '목차 승인 잠금이 해제되었습니다. 편집 후 다시 승인해 주세요.',
        nextApproved ? 'success' : 'info'
      )
    } catch (e: any) {
      notify(e?.message || '승인 상태 변경 실패', 'error')
    }
  }

  const moveChapter = (from: number, to: number) => {
    if (approved || to < 0 || to >= draft.length || from === to) return
    const copy = [...draft]
    const [moved] = copy.splice(from, 1)
    copy.splice(to, 0, moved)
    updateDraft(copy)
  }

  const addChapter = () => {
    if (approved) return
    const nextNo = draft.length + 1
    updateDraft([
      ...draft,
      {
        chapter_no: nextNo,
        title: `새 공종 ${nextNo}`,
        description: '',
        mapped_codes: [],
        sort_order: nextNo,
        sections: [{ section_code: `${nextNo}.1`, title: '일반 및 시공사항', items: ['일반사항', '자재', '시공'], mapped_codes: [], sort_order: 1 }],
      },
    ])
  }

  const removeChapter = (idx: number) => {
    if (approved) return
    updateDraft(draft.filter((_, i) => i !== idx))
  }

  const addSection = (chIdx: number) => {
    if (approved) return
    const copy = [...draft]
    const ch = { ...copy[chIdx] }
    const sIdx = ch.sections.length + 1
    ch.sections = [
      ...ch.sections,
      {
        section_code: `${ch.chapter_no}.${sIdx}`,
        title: `새 세부절 ${sIdx}`,
        items: ['일반사항', '자재', '시공'],
        mapped_codes: [...ch.mapped_codes],
        sort_order: sIdx,
      },
    ]
    copy[chIdx] = ch
    updateDraft(copy)
  }

  const removeSection = (chIdx: number, secIdx: number) => {
    if (approved) return
    const copy = [...draft]
    copy[chIdx] = { ...copy[chIdx], sections: copy[chIdx].sections.filter((_, i) => i !== secIdx) }
    updateDraft(copy)
  }

  const toggleMappedCode = (code: string) => {
    if (!codePickerTarget || approved) return
    const { chIdx, secIdx } = codePickerTarget
    const copy = [...draft]
    const ch = { ...copy[chIdx] }
    if (secIdx === undefined) {
      const exists = ch.mapped_codes.includes(code)
      ch.mapped_codes = exists ? ch.mapped_codes.filter((c) => c !== code) : [...ch.mapped_codes, code]
    } else {
      const secs = [...ch.sections]
      const sec = { ...secs[secIdx] }
      const exists = sec.mapped_codes.includes(code)
      sec.mapped_codes = exists ? sec.mapped_codes.filter((c) => c !== code) : [...sec.mapped_codes, code]
      secs[secIdx] = sec
      ch.sections = secs
      if (!exists && !ch.mapped_codes.includes(code)) {
        ch.mapped_codes = [...ch.mapped_codes, code]
      }
    }
    copy[chIdx] = ch
    updateDraft(copy)
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-emerald-700">Step 2 · 목차(TOC) 구성 및 최종 승인</span>
          <h2 className="mt-0.5 text-2xl font-extrabold text-slate-900">시방서 전체 목차 편집기</h2>
          <p className="mt-1 text-sm text-slate-500">
            장·절·항 구성과 KCS/LHCS/SMCS 코드 매핑을 검토한 뒤 <strong>[목차 최종 승인]</strong>을 완료해야 본문 작성이 활성화됩니다.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!approved && (
            <>
              <button
                onClick={handleGenerate}
                disabled={generating}
                className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-300 bg-emerald-50 px-3.5 py-2 text-sm font-semibold text-emerald-800 hover:bg-emerald-100 disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" />
                {generating ? '자동 생성 중...' : '목차 자동 생성'}
              </button>
              <button
                onClick={handleSave}
                disabled={!dirty || saving}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-40"
              >
                <Save className="h-4 w-4" />
                저장
              </button>
              <button
                onClick={() => handleApproveToggle(true)}
                disabled={draft.length === 0}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-4 py-2 text-sm font-bold text-white shadow-sm hover:bg-emerald-800 disabled:opacity-40"
              >
                <CheckCircle2 className="h-4 w-4" />
                목차 최종 승인
              </button>
            </>
          )}
          {approved && (
            <>
              <button
                onClick={() => handleApproveToggle(false)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2 text-sm font-semibold text-amber-800 hover:bg-amber-100"
              >
                <Unlock className="h-4 w-4" />
                승인 잠금 해제
              </button>
              <button
                onClick={() => navigate('/chapters')}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
              >
                Step 3: 장별 작성 이동
                <ArrowRight className="h-4 w-4" />
              </button>
            </>
          )}
        </div>
      </div>

      {/* Approval Status Banner */}
      {approved ? (
        <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          <div className="flex items-center gap-2 font-semibold">
            <Lock className="h-4 w-4 text-emerald-700" />
            목차가 최종 승인되었습니다 ({toc?.approved_at?.replace('T', ' ')}). Step 3 장별 본문 작성이 활성화되어 있습니다.
          </div>
        </div>
      ) : (
        <div className="flex items-center justify-between rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          <span>
            현재 <strong>목차 편집 모드</strong>입니다. 카드를 드래그하거나 상하 버튼으로 장 순서를 변경할 수 있습니다.
            {dirty && <strong className="ml-2 text-rose-700">● 저장되지 않은 변경사항 있음</strong>}
          </span>
          <button
            onClick={addChapter}
            className="inline-flex items-center gap-1 rounded-md bg-white px-2.5 py-1 text-xs font-semibold text-slate-800 shadow-sm ring-1 ring-slate-200 hover:bg-slate-50"
          >
            <Plus className="h-3.5 w-3.5" />장 추가
          </button>
        </div>
      )}

      {/* Chapter Cards */}
      {draft.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white py-16 text-center">
          <p className="text-sm text-slate-500">아직 구성된 목차가 없습니다.</p>
          <button
            onClick={handleGenerate}
            disabled={generating}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
          >
            <Sparkles className="h-4 w-4" />
            참고 시방서·공사 도서 기반 목차 자동 생성
          </button>
        </div>
      ) : (
        <div className="space-y-4">
          {draft.map((ch, chIdx) => (
            <div
              key={`${ch.id || 'new'}-${chIdx}`}
              draggable={!approved}
              onDragStart={() => setDragIdx(chIdx)}
              onDragOver={(e) => e.preventDefault()}
              onDrop={() => {
                if (dragIdx !== null) moveChapter(dragIdx, chIdx)
                setDragIdx(null)
              }}
              className={`rounded-xl border bg-white p-4 shadow-sm transition ${
                dragIdx === chIdx ? 'border-emerald-500 opacity-75' : 'border-slate-200'
              }`}
            >
              {/* Chapter Header Row */}
              <div className="flex flex-wrap items-center gap-2">
                {!approved && <GripVertical className="h-4 w-4 cursor-grab text-slate-400" />}
                <span className="rounded-md bg-slate-900 px-2.5 py-1 text-xs font-bold text-white">
                  제{ch.chapter_no}장
                </span>
                <input
                  disabled={approved}
                  value={ch.title}
                  onChange={(e) => {
                    const copy = [...draft]
                    copy[chIdx] = { ...copy[chIdx], title: e.target.value }
                    updateDraft(copy)
                  }}
                  className="min-w-[200px] flex-1 rounded-lg border border-transparent bg-slate-50 px-2.5 py-1 text-sm font-bold text-slate-900 focus:border-emerald-500 focus:bg-white focus:outline-none disabled:bg-transparent"
                />

                {/* Mapped Codes */}
                <div className="flex flex-wrap items-center gap-1">
                  {ch.mapped_codes.map((code) => (
                    <span
                      key={code}
                      className="rounded-full bg-emerald-50 px-2 py-0.5 font-mono text-[11px] font-semibold text-emerald-800 ring-1 ring-emerald-200"
                    >
                      {code}
                    </span>
                  ))}
                  {!approved && (
                    <button
                      onClick={() => setCodePickerTarget({ chIdx })}
                      className="rounded-full border border-dashed border-slate-300 px-2 py-0.5 text-[11px] font-medium text-slate-500 hover:border-emerald-500 hover:text-emerald-700"
                    >
                      + KCS 매핑
                    </button>
                  )}
                </div>

                {/* Reorder / Delete */}
                {!approved && (
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => moveChapter(chIdx, chIdx - 1)}
                      disabled={chIdx === 0}
                      className="rounded p-1 text-slate-500 hover:bg-slate-100 disabled:opacity-30"
                      title="위로 이동"
                    >
                      <ArrowUp className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => moveChapter(chIdx, chIdx + 1)}
                      disabled={chIdx === draft.length - 1}
                      className="rounded p-1 text-slate-500 hover:bg-slate-100 disabled:opacity-30"
                      title="아래로 이동"
                    >
                      <ArrowDown className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => removeChapter(chIdx)}
                      className="rounded p-1 text-rose-500 hover:bg-rose-50"
                      title="장 삭제"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>

              {/* Sections */}
              <div className="mt-3 space-y-2 border-l-2 border-slate-200 pl-4">
                {ch.sections.map((sec, secIdx) => (
                  <div key={secIdx} className="rounded-lg bg-slate-50/80 p-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-emerald-700">{sec.section_code}</span>
                      <input
                        disabled={approved}
                        value={sec.title}
                        onChange={(e) => {
                          const copy = [...draft]
                          const secs = [...copy[chIdx].sections]
                          secs[secIdx] = { ...secs[secIdx], title: e.target.value }
                          copy[chIdx] = { ...copy[chIdx], sections: secs }
                          updateDraft(copy)
                        }}
                        className="min-w-[180px] flex-1 rounded border border-transparent bg-white px-2 py-0.5 text-xs font-semibold text-slate-800 focus:border-emerald-500 focus:outline-none disabled:bg-transparent"
                      />
                      <div className="flex flex-wrap items-center gap-1">
                        {sec.mapped_codes.map((code) => (
                          <span key={code} className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-600 ring-1 ring-slate-200">
                            {code}
                          </span>
                        ))}
                        {!approved && (
                          <>
                            <button
                              onClick={() => setCodePickerTarget({ chIdx, secIdx })}
                              className="text-[11px] font-medium text-emerald-700 hover:underline"
                            >
                              코드
                            </button>
                            <button
                              onClick={() => removeSection(chIdx, secIdx)}
                              className="rounded p-0.5 text-slate-400 hover:text-rose-600"
                            >
                              <Trash2 className="h-3 w-3" />
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                    <div className="mt-1.5 flex items-center gap-2">
                      <span className="text-[11px] text-slate-400">세부 항:</span>
                      <input
                        disabled={approved}
                        value={sec.items.join(', ')}
                        onChange={(e) => {
                          const copy = [...draft]
                          const secs = [...copy[chIdx].sections]
                          secs[secIdx] = {
                            ...secs[secIdx],
                            items: e.target.value
                              .split(',')
                              .map((s) => s.trim())
                              .filter(Boolean),
                          }
                          copy[chIdx] = { ...copy[chIdx], sections: secs }
                          updateDraft(copy)
                        }}
                        className="flex-1 rounded border border-transparent bg-transparent px-1.5 py-0.5 text-[11px] text-slate-600 focus:border-slate-300 focus:bg-white focus:outline-none"
                      />
                    </div>
                  </div>
                ))}
                {!approved && (
                  <button
                    onClick={() => addSection(chIdx)}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 hover:text-emerald-900"
                  >
                    <Plus className="h-3.5 w-3.5" />절 추가
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* KCS Code Picker Modal */}
      {codePickerTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="flex max-h-[75vh] w-full max-w-xl flex-col overflow-hidden rounded-xl bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
              <div>
                <h4 className="text-sm font-bold text-slate-900">참고 시방서 코드 매핑 선택</h4>
                <p className="text-[11px] text-slate-500">참고 문서 폴더에 실제로 인덱싱된 코드만 선택할 수 있습니다.</p>
              </div>
              <button
                onClick={() => setCodePickerTarget(null)}
                className="rounded-lg bg-slate-900 px-3 py-1 text-xs font-semibold text-white"
              >
                완료
              </button>
            </div>
            <div className="flex-1 space-y-1.5 overflow-y-auto p-4">
              {indexedCodes.length === 0 ? (
                <p className="py-8 text-center text-xs text-slate-400">
                  인덱싱된 참고 시방서 코드가 없습니다. Step 1에서 참고 시방서 폴더를 스캔하세요.
                </p>
              ) : (
                indexedCodes.map((c) => {
                  const targetCh = draft[codePickerTarget.chIdx]
                  const activeList =
                    codePickerTarget.secIdx === undefined
                      ? targetCh?.mapped_codes || []
                      : targetCh?.sections[codePickerTarget.secIdx]?.mapped_codes || []
                  const checked = activeList.includes(c.code)
                  return (
                    <label
                      key={`${c.authority}-${c.code}`}
                      className={`flex cursor-pointer items-center justify-between rounded-lg border px-3 py-2 text-xs ${
                        checked ? 'border-emerald-500 bg-emerald-50' : 'border-slate-200 hover:bg-slate-50'
                      }`}
                    >
                      <div className="flex items-center gap-2.5">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleMappedCode(c.code)}
                          className="h-4 w-4 rounded text-emerald-700"
                        />
                        <span className="font-mono font-bold text-slate-900">{c.code}</span>
                        <span className="text-slate-600">{c.title}</span>
                      </div>
                      <span className="text-[11px] text-slate-400">{c.year || '연도미상'}</span>
                    </label>
                  )
                })
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
