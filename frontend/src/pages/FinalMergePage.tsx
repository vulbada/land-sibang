import { useEffect, useState } from 'react'
import {
  CheckCircle2,
  ClipboardList,
  Download,
  ExternalLink,
  FileStack,
  Loader2,
  RectangleHorizontal,
  RectangleVertical,
  ShieldCheck,
} from 'lucide-react'
import { api, triggerDownload } from '../api/client'
import { CoverCanvas } from '../components/CoverCanvas'
import { broadcastSync, useAppStore } from '../stores/appStore'
import type { FontFamily, Orientation } from '../types'

export function FinalMergePage() {
  const {
    chapters,
    specialSpecs,
    cover,
    settings,
    exports: exportList,
    workspace,
    refreshAll,
    refreshExports,
    notify,
  } = useAppStore()

  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const [includeSpecial, setIncludeSpecial] = useState(true)
  const [selectedSpecialIds, setSelectedSpecialIds] = useState<number[]>([])
  const [includeCover, setIncludeCover] = useState(true)
  const [includeToc, setIncludeToc] = useState(true)
  const [fontFamily, setFontFamily] = useState<FontFamily>('맑은 고딕')
  const [orientation, setOrientation] = useState<Orientation>('portrait')
  const [outputName, setOutputName] = useState('')
  const [mergingFmt, setMergingFmt] = useState<string | null>(null)
  const [lastValidInfo, setLastValidInfo] = useState<string>('')

  useEffect(() => {
    refreshAll().catch(() => {})
  }, [refreshAll])

  useEffect(() => {
    if (settings) {
      setFontFamily(settings.default_font)
      setOrientation(settings.page_orientation)
    }
  }, [settings])

  useEffect(() => {
    const approvedIds = chapters.filter((c) => c.status === 'approved').map((c) => c.id)
    setSelectedIds(approvedIds)
  }, [chapters])

  useEffect(() => {
    const spSections = specialSpecs?.sections || []
    const approvedSp = spSections.filter((s) => s.status === 'approved').map((s) => s.id)
    const draftedSp = spSections.filter((s) => (s.content_length || 0) > 0).map((s) => s.id)
    setSelectedSpecialIds(approvedSp.length > 0 ? approvedSp : draftedSp)
  }, [specialSpecs])

  const specialSections = specialSpecs?.sections || []
  const draftedSpecialCount = specialSections.filter((s) => (s.content_length || 0) > 0).length
  const approvedSpecialCount = specialSections.filter((s) => s.status === 'approved').length

  const approvedCount = chapters.filter((c) => c.status === 'approved').length
  const allApproved = chapters.length > 0 && approvedCount === chapters.length

  const toggleId = (id: number) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]))
  }

  const toggleSpecialId = (id: number) => {
    setSelectedSpecialIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]))
  }

  const canMerge = selectedIds.length > 0 || (includeSpecial && selectedSpecialIds.length > 0)

  const handleMerge = async (fmt: 'hwpx' | 'docx' | 'pdf') => {
    if (!canMerge) {
      notify('병합할 일반시방서 장 또는 특기시방서 절을 최소 1개 이상 선택해 주세요.', 'error')
      return
    }
    setMergingFmt(fmt)
    setLastValidInfo('')
    try {
      const res = await api.mergeFinal({
        format: fmt,
        chapter_ids: selectedIds,
        include_special_specs: includeSpecial && selectedSpecialIds.length > 0,
        special_section_ids: includeSpecial ? selectedSpecialIds : [],
        include_cover: includeCover,
        include_toc: includeToc,
        font_family: fontFamily,
        orientation,
        output_name: outputName.trim() || undefined,
      })
      await refreshExports()
      broadcastSync('exports')
      triggerDownload(res.download_url, res.export.file_name)
      if (fmt === 'hwpx' && res.validation?.valid) {
        setLastValidInfo(`HWPX 무결성 검증 통과 (mimetype ZIP_STORED · OWPML XML 정상) → ${res.export.file_name}`)
      }
      notify(`통합 시방서 ${fmt.toUpperCase()} 생성 완료 (${res.chapter_count}개 장 병합)`, 'success')
    } catch (e: any) {
      notify(e?.message || '통합 병합 실패', 'error')
    } finally {
      setMergingFmt(null)
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <span className="text-xs font-bold uppercase tracking-wider text-emerald-700">Step 6 · 최종 통합 병합 및 출력</span>
        <h2 className="mt-0.5 text-2xl font-extrabold text-slate-900">전체 조경공사 시방서 하나로 합치기</h2>
        <p className="mt-1 text-sm text-slate-500">
          디자인된 표지(쪽번호 감추기) + 자동 생성 목차 + 승인된 일반시방서 제1장~제N장 및 특기시방서 본문을 통일된 A4
          서식으로 통합 출력합니다.
        </p>
      </div>

      {/* Main Grid */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Chapter Selection & Unified Format Options */}
        <div className="space-y-5 lg:col-span-7">
          {/* Chapter Selector */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-slate-900">
                  병합 대상 장 선택 ({selectedIds.length} / {chapters.length}개 선택됨)
                </h3>
                <p className="text-xs text-slate-500">
                  {allApproved
                    ? '모든 장이 승인 완료 상태입니다.'
                    : `승인완료 ${approvedCount}개 장 (미승인 장은 Step 3에서 검토 후 승인하세요.)`}
                </p>
              </div>
              <button
                onClick={() => setSelectedIds(chapters.filter((c) => (c.content_length || 0) > 0).map((c) => c.id))}
                className="text-xs font-semibold text-emerald-700 hover:underline"
              >
                작성된 장 전체 선택
              </button>
            </div>

            <div className="space-y-2">
              {chapters.map((ch) => {
                const hasText = (ch.content_length || 0) > 0
                const checked = selectedIds.includes(ch.id)
                return (
                  <label
                    key={ch.id}
                    className={`flex cursor-pointer items-center justify-between rounded-lg border px-3.5 py-2.5 text-xs ${
                      checked ? 'border-emerald-500 bg-emerald-50/70' : 'border-slate-200 hover:bg-slate-50'
                    } ${!hasText ? 'opacity-50' : ''}`}
                  >
                    <div className="flex items-center gap-2.5">
                      <input
                        type="checkbox"
                        disabled={!hasText}
                        checked={checked}
                        onChange={() => toggleId(ch.id)}
                        className="h-4 w-4 rounded text-emerald-700"
                      />
                      <span className="rounded bg-slate-900 px-1.5 py-0.5 text-[10px] font-bold text-white">
                        제{ch.chapter_no}장
                      </span>
                      <span className="font-bold text-slate-800">{ch.title}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      {ch.status === 'approved' ? (
                        <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                          <CheckCircle2 className="h-3.5 w-3.5" />승인완료
                        </span>
                      ) : (
                        <span className="text-slate-400">{hasText ? '검토대기' : '미작성'}</span>
                      )}
                    </div>
                  </label>
                )
              })}
            </div>
          </section>

          {/* Special Specifications Section Selector */}
          <section className="rounded-xl border border-indigo-200 bg-white p-5 shadow-sm">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <label className="flex cursor-pointer items-center gap-2.5">
                <input
                  type="checkbox"
                  checked={includeSpecial}
                  onChange={(e) => setIncludeSpecial(e.target.checked)}
                  disabled={draftedSpecialCount === 0}
                  className="h-4 w-4 rounded text-indigo-600"
                />
                <div>
                  <h3 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
                    <ClipboardList className="h-4 w-4 text-indigo-600" />
                    특기시방서 포함 ({specialSpecs?.chapter_title || '특기시방서'} · {selectedSpecialIds.length} /{' '}
                    {specialSections.length}개 절 선택됨)
                  </h3>
                  <p className="text-xs text-slate-500">
                    {specialSections.length === 0
                      ? 'Step 4에서 특기시방서 절을 추가·작성하면 합본 시 마지막 장으로 자동 병합됩니다.'
                      : `작성됨 ${draftedSpecialCount}개 절 · 승인완료 ${approvedSpecialCount}개 절`}
                  </p>
                </div>
              </label>

              {draftedSpecialCount > 0 && includeSpecial && (
                <button
                  onClick={() =>
                    setSelectedSpecialIds(specialSections.filter((s) => (s.content_length || 0) > 0).map((s) => s.id))
                  }
                  className="text-xs font-semibold text-indigo-700 hover:underline"
                >
                  작성된 절 전체 선택
                </button>
              )}
            </div>

            {specialSections.length > 0 && includeSpecial && (
              <div className="space-y-2">
                {specialSections.map((sec) => {
                  const hasText = (sec.content_length || 0) > 0
                  const checked = selectedSpecialIds.includes(sec.id)
                  return (
                    <label
                      key={sec.id}
                      className={`flex cursor-pointer items-center justify-between rounded-lg border px-3.5 py-2 text-xs ${
                        checked ? 'border-indigo-500 bg-indigo-50/70' : 'border-slate-200 hover:bg-slate-50'
                      } ${!hasText ? 'opacity-50' : ''}`}
                    >
                      <div className="flex items-center gap-2.5">
                        <input
                          type="checkbox"
                          disabled={!hasText}
                          checked={checked}
                          onChange={() => toggleSpecialId(sec.id)}
                          className="h-4 w-4 rounded text-indigo-600"
                        />
                        <span className="rounded bg-indigo-700 px-1.5 py-0.5 text-[10px] font-bold text-white">
                          제{sec.section_no}절
                        </span>
                        <span className="font-bold text-slate-800">{sec.title}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        {sec.status === 'approved' ? (
                          <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                            <CheckCircle2 className="h-3.5 w-3.5" />승인완료
                          </span>
                        ) : (
                          <span className="text-slate-400">{hasText ? '검토대기' : '미작성'}</span>
                        )}
                      </div>
                    </label>
                  )
                })}
              </div>
            )}
          </section>

          {/* Format & Print Orientation Settings */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="mb-3 text-sm font-bold text-slate-900">통합 문서 구성 및 인쇄 서식 설정</h3>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <label className="flex cursor-pointer items-center gap-2.5 rounded-lg border border-slate-200 p-3 text-xs font-semibold text-slate-700">
                <input
                  type="checkbox"
                  checked={includeCover}
                  onChange={(e) => setIncludeCover(e.target.checked)}
                  className="h-4 w-4 rounded text-emerald-700"
                />
                1. 디자인된 표지 포함 (1쪽 쪽번호 감추기)
              </label>
              <label className="flex cursor-pointer items-center gap-2.5 rounded-lg border border-slate-200 p-3 text-xs font-semibold text-slate-700">
                <input
                  type="checkbox"
                  checked={includeToc}
                  onChange={(e) => setIncludeToc(e.target.checked)}
                  className="h-4 w-4 rounded text-emerald-700"
                />
                2. 자동 생성 전체 목차 페이지 포함
              </label>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-600">인쇄 용지 방향 (세로 / 가로)</label>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    onClick={() => setOrientation('portrait')}
                    className={`flex items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-bold transition ${
                      orientation === 'portrait'
                        ? 'border-slate-900 bg-slate-900 text-white'
                        : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    <RectangleVertical className="h-4 w-4" />A4 세로 (210×297)
                  </button>
                  <button
                    onClick={() => setOrientation('landscape')}
                    className={`flex items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-bold transition ${
                      orientation === 'landscape'
                        ? 'border-slate-900 bg-slate-900 text-white'
                        : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    <RectangleHorizontal className="h-4 w-4" />A4 가로 (297×210)
                  </button>
                </div>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-600">공통 한글 서체</label>
                <select
                  value={fontFamily}
                  onChange={(e) => setFontFamily(e.target.value as FontFamily)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-800"
                >
                  <option value="맑은 고딕">맑은 고딕 (현대적 엔지니어링 표준)</option>
                  <option value="함초롬바탕">함초롬바탕 (관공서·한글 전통 표준)</option>
                </select>
              </div>
            </div>

            <div className="mt-4">
              <label className="mb-1 block text-xs font-semibold text-slate-600">출력 파일명 (선택 입력, 확장자 제외)</label>
              <input
                value={outputName}
                onChange={(e) => setOutputName(e.target.value)}
                placeholder={`${workspace?.overview?.project_name || '조경공사'}_조경공사시방서`}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>

            {/* Merge Action Buttons */}
            <div className="mt-5 flex flex-wrap gap-2.5">
              <button
                onClick={() => handleMerge('hwpx')}
                disabled={!canMerge || mergingFmt !== null}
                className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-sky-700 px-4 py-3 text-sm font-extrabold text-white shadow-sm hover:bg-sky-800 disabled:opacity-40"
              >
                {mergingFmt === 'hwpx' ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileStack className="h-4 w-4" />}
                전체 시방서 하나로 합치기 (.HWPX)
              </button>
              <button
                onClick={() => handleMerge('docx')}
                disabled={!canMerge || mergingFmt !== null}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-slate-900 px-4 py-3 text-sm font-bold text-white hover:bg-slate-800 disabled:opacity-40"
              >
                {mergingFmt === 'docx' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
                .DOCX
              </button>
              <button
                onClick={() => handleMerge('pdf')}
                disabled={!canMerge || mergingFmt !== null}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-emerald-700 px-4 py-3 text-sm font-bold text-white hover:bg-emerald-800 disabled:opacity-40"
              >
                {mergingFmt === 'pdf' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
                .PDF
              </button>
            </div>

            {lastValidInfo && (
              <div className="mt-3 flex items-center gap-2 rounded-lg bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800 ring-1 ring-emerald-200">
                <ShieldCheck className="h-4 w-4 shrink-0" />
                {lastValidInfo}
              </div>
            )}
          </section>
        </div>

        {/* Right: Cover Thumbnail Preview */}
        <div className="lg:col-span-5">
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">적용 예정 표지 미리보기</h3>
              <button
                onClick={() => window.open('/cover-designer', 'landscape-cover-designer', 'width=1420,height=920,resizable=yes')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 hover:underline"
              >
                <ExternalLink className="h-3.5 w-3.5" />표지 수정
              </button>
            </div>
            <div className="flex justify-center overflow-hidden rounded-lg bg-slate-100 p-4">
              {cover && (
                <CoverCanvas
                  config={cover}
                  orientation={orientation}
                  scale={orientation === 'landscape' ? 0.44 : 0.54}
                />
              )}
            </div>
          </section>
        </div>
      </div>

      {/* Export History */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="mb-3 text-sm font-bold text-slate-900">출력 및 합본 생성 이력 (./output/)</h3>
        {exportList.length === 0 ? (
          <p className="py-6 text-center text-xs text-slate-400">아직 생성된 출력 파일이 없습니다.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-100 text-slate-600">
                <tr>
                  <th className="px-3 py-2 font-bold">구분</th>
                  <th className="px-3 py-2 font-bold">형식</th>
                  <th className="px-3 py-2 font-bold">방향</th>
                  <th className="px-3 py-2 font-bold">서체</th>
                  <th className="px-3 py-2 font-bold">파일명</th>
                  <th className="px-3 py-2 font-bold">생성시각</th>
                  <th className="px-3 py-2 text-right font-bold">다운로드</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {exportList.map((ex) => (
                  <tr key={ex.id} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-semibold">
                      {ex.export_type === 'final' ? '최종합본' : ex.export_type === 'cover' ? '표지' : '개별장'}
                    </td>
                    <td className="px-3 py-2 uppercase">
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-bold text-white">{ex.format}</span>
                    </td>
                    <td className="px-3 py-2">{ex.orientation === 'landscape' ? '가로 A4' : '세로 A4'}</td>
                    <td className="px-3 py-2">{ex.font_family}</td>
                    <td className="px-3 py-2 font-medium text-slate-800">{ex.file_name}</td>
                    <td className="px-3 py-2 text-slate-500">{ex.created_at.replace('T', ' ')}</td>
                    <td className="px-3 py-2 text-right">
                      {ex.download_url && (
                        <button
                          onClick={() => triggerDownload(ex.download_url!, ex.file_name)}
                          className="inline-flex items-center gap-1 rounded bg-emerald-50 px-2.5 py-1 font-semibold text-emerald-800 hover:bg-emerald-100"
                        >
                          <Download className="h-3 w-3" />받기
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
