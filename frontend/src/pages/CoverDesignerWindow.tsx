import { useEffect, useState } from 'react'
import {
  AlignCenter,
  AlignLeft,
  CheckCircle2,
  Download,
  ExternalLink,
  ImagePlus,
  Loader2,
  RectangleHorizontal,
  RectangleVertical,
  Save,
  Trash2,
} from 'lucide-react'
import { api, triggerDownload } from '../api/client'
import { CoverCanvas } from '../components/CoverCanvas'
import { broadcastSync, useAppStore } from '../stores/appStore'
import type { CoverConfig, FontFamily, Orientation } from '../types'

const COLOR_PRESETS = [
  { name: '공공 네이비', hex: '#1E3A5F' },
  { name: '조경 포레스트', hex: '#166534' },
  { name: '모던 슬레이트', hex: '#0F172A' },
  { name: '에코 에메랄드', hex: '#047857' },
  { name: '어스 브라운', hex: '#78350F' },
  { name: '스틸 블루', hex: '#0369A1' },
]

const TEMPLATES: { id: CoverConfig['template_id']; name: string; desc: string }[] = [
  { id: 'official', name: '관공서 표준형', desc: '이중 외곽 프레임 · 격식 있는 중앙 정렬 · 하단 결재/메타 박스' },
  { id: 'modern', name: '모던 엔지니어링형', desc: '상단 포인트 밴드 · 좌측 굵은 컬러 바 · 현대적 설계도서 스타일' },
  { id: 'eco', name: '조경 친환경형', desc: '은은한 자연 그라데이션 · 상단 필 배지 · 조경 특화 균형 레이아웃' },
]

const LOGO_POSITIONS: { val: CoverConfig['client_logo_pos']; label: string }[] = [
  { val: 'top-left', label: '상단 좌측' },
  { val: 'top-center', label: '상단 중앙' },
  { val: 'top-right', label: '상단 우측' },
  { val: 'bottom-left', label: '하단 좌측' },
  { val: 'bottom-center', label: '하단 중앙' },
  { val: 'bottom-right', label: '하단 우측' },
]

interface Props {
  standalone?: boolean
}

export function CoverDesignerWindow({ standalone = false }: Props) {
  const { cover, refreshCover, notify } = useAppStore()
  const [draft, setDraft] = useState<CoverConfig | null>(null)
  const [saving, setSaving] = useState(false)
  const [exportingFmt, setExportingFmt] = useState<string | null>(null)
  const [statusMsg, setStatusMsg] = useState('')

  useEffect(() => {
    refreshCover().catch(() => {})
  }, [refreshCover])

  useEffect(() => {
    if (cover) setDraft(cover)
  }, [cover])

  if (!draft) {
    return <div className="p-12 text-center text-sm text-slate-400">표지 설정 불러오는 중...</div>
  }

  const patch = (p: Partial<CoverConfig>) => setDraft({ ...draft, ...p })

  const handleSave = async (forMerge = false) => {
    setSaving(true)
    try {
      const updated = await api.saveCover({ ...draft, saved_for_merge: forMerge ? true : draft.saved_for_merge })
      setDraft(updated)
      await refreshCover()
      broadcastSync('cover')
      const msg = forMerge ? '최종 합본 표지로 저장되었습니다!' : '표지 디자인 설정이 저장되었습니다.'
      setStatusMsg(msg)
      notify(msg, 'success')
    } catch (e: any) {
      notify(e?.message || '표지 저장 실패', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleLogoUpload = async (role: 'client' | 'designer', file: File | null) => {
    if (!file) return
    try {
      const updated = await api.uploadCoverLogo(role, file)
      setDraft(updated)
      broadcastSync('cover')
      notify(`${role === 'client' ? '발주처' : '설계사'} 로고가 업로드되었습니다.`, 'success')
    } catch (e: any) {
      notify(e?.message || '로고 업로드 실패', 'error')
    }
  }

  const handleLogoDelete = async (role: 'client' | 'designer') => {
    const updated = await api.deleteCoverLogo(role)
    setDraft(updated)
    broadcastSync('cover')
  }

  const handleExport = async (fmt: 'hwpx' | 'docx' | 'pdf' | 'png') => {
    setExportingFmt(fmt)
    try {
      await api.saveCover(draft)
      const res = await api.exportCover(fmt, draft.page_orientation)
      broadcastSync('exports')
      triggerDownload(res.download_url, res.export.file_name)
      const msg = `표지 ${fmt.toUpperCase()} 출력 완료 (${res.export.file_name})`
      setStatusMsg(msg)
      notify(msg, 'success')
    } catch (e: any) {
      notify(e?.message || '표지 내보내기 실패', 'error')
    } finally {
      setExportingFmt(null)
    }
  }

  const isLand = draft.page_orientation === 'landscape'

  return (
    <div className={standalone ? 'flex min-h-screen flex-col bg-slate-100' : 'space-y-4'}>
      {/* Header */}
      <div
        className={`flex flex-wrap items-center justify-between gap-3 ${
          standalone ? 'border-b border-slate-200 bg-white px-6 py-3 shadow-sm' : ''
        }`}
      >
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-emerald-700">Step 5 · 표지 디자인 스튜디오</span>
          <h2 className="text-xl font-extrabold text-slate-900">조경공사 시방서 표지 디자이너</h2>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!standalone && (
            <button
              onClick={() => window.open('/cover-designer', 'landscape-cover-designer', 'width=1420,height=920,resizable=yes')}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            >
              <ExternalLink className="h-3.5 w-3.5" />별도 창으로 열기
            </button>
          )}

          {/* Orientation Toggle */}
          <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5 text-xs">
            <button
              onClick={() => patch({ page_orientation: 'portrait' as Orientation })}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 font-semibold ${
                !isLand ? 'bg-slate-900 text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <RectangleVertical className="h-3.5 w-3.5" />세로 A4
            </button>
            <button
              onClick={() => patch({ page_orientation: 'landscape' as Orientation })}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 font-semibold ${
                isLand ? 'bg-slate-900 text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <RectangleHorizontal className="h-3.5 w-3.5" />가로 A4
            </button>
          </div>

          <button
            onClick={() => handleSave(false)}
            disabled={saving}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
          >
            <Save className="h-3.5 w-3.5" />임시 저장
          </button>

          <button
            onClick={() => handleSave(true)}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-4 py-2 text-xs font-bold text-white shadow-sm hover:bg-emerald-800"
          >
            <CheckCircle2 className="h-4 w-4" />최종 합본 표지로 저장
          </button>
        </div>
      </div>

      {statusMsg && (
        <div className="rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white">{statusMsg}</div>
      )}

      {/* Main Grid: Controls + Live A4 Cover Preview */}
      <div className={`grid grid-cols-1 gap-6 xl:grid-cols-12 ${standalone ? 'flex-1 p-6' : ''}`}>
        {/* Left Controls */}
        <div className="space-y-4 xl:col-span-5">
          {/* Templates */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-slate-500">1. 전문 템플릿 선택</h3>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {TEMPLATES.map((t) => (
                <button
                  key={t.id}
                  onClick={() =>
                    patch({
                      template_id: t.id,
                      accent_color: t.id === 'eco' ? '#166534' : t.id === 'modern' ? '#0F172A' : '#1E3A5F',
                      text_align: t.id === 'modern' ? 'left' : 'center',
                    })
                  }
                  className={`rounded-lg border p-2.5 text-left transition ${
                    draft.template_id === t.id
                      ? 'border-emerald-600 bg-emerald-50 ring-1 ring-emerald-300'
                      : 'border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  <div className="text-xs font-bold text-slate-900">{t.name}</div>
                  <div className="mt-1 text-[10px] leading-snug text-slate-500">{t.desc}</div>
                </button>
              ))}
            </div>
          </div>

          {/* 7 Text Fields */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-slate-500">2. 표지 문구 편집</h3>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">상단 문서구분</label>
                <input
                  value={draft.doc_type}
                  onChange={(e) => patch({ doc_type: e.target.value })}
                  placeholder="예: 실시설계 / 기본설계"
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">관리번호</label>
                <input
                  value={draft.doc_number}
                  onChange={(e) => patch({ doc_number: e.target.value })}
                  placeholder="예: LA-SPEC-2026-01"
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">메인 타이틀 (공사명)</label>
                <input
                  value={draft.main_title}
                  onChange={(e) => patch({ main_title: e.target.value })}
                  placeholder="예: OO근린공원 조성 조경공사"
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-semibold"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">서브 타이틀</label>
                <input
                  value={draft.sub_title}
                  onChange={(e) => patch({ sub_title: e.target.value })}
                  placeholder="예: 조경공사 시방서"
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">발주처명</label>
                <input
                  value={draft.client_name}
                  onChange={(e) => patch({ client_name: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">설계사 / 작성기관명</label>
                <input
                  value={draft.designer_name}
                  onChange={(e) => patch({ designer_name: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">작성년월</label>
                <input
                  value={draft.date_text}
                  onChange={(e) => patch({ date_text: e.target.value })}
                  placeholder="예: 2026. 12."
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
            </div>
          </div>

          {/* Styling */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-slate-500">3. 컬러 · 테두리 · 타이포그래피</h3>
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">포인트 컬러</label>
                <div className="flex flex-wrap items-center gap-2">
                  {COLOR_PRESETS.map((c) => (
                    <button
                      key={c.hex}
                      onClick={() => patch({ accent_color: c.hex })}
                      style={{ backgroundColor: c.hex }}
                      title={c.name}
                      className={`h-6 w-6 rounded-full ring-offset-2 ${
                        draft.accent_color.toUpperCase() === c.hex ? 'ring-2 ring-slate-900' : ''
                      }`}
                    />
                  ))}
                  <input
                    type="color"
                    value={draft.accent_color}
                    onChange={(e) => patch({ accent_color: e.target.value })}
                    className="h-7 w-9 cursor-pointer rounded border border-slate-300"
                  />
                  <span className="font-mono text-[11px] text-slate-500">{draft.accent_color}</span>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">테두리 스타일</label>
                  <select
                    value={draft.border_style}
                    onChange={(e) => patch({ border_style: e.target.value as CoverConfig['border_style'] })}
                    className="w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
                  >
                    <option value="double">이중선 (Double)</option>
                    <option value="solid">굵은 실선</option>
                    <option value="thin">얇은 실선</option>
                    <option value="none">없음</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">서체</label>
                  <select
                    value={draft.font_family}
                    onChange={(e) => patch({ font_family: e.target.value as FontFamily })}
                    className="w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
                  >
                    <option value="맑은 고딕">맑은 고딕</option>
                    <option value="함초롬바탕">함초롬바탕</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">정렬</label>
                  <div className="flex rounded-lg border border-slate-300 p-0.5">
                    <button
                      onClick={() => patch({ text_align: 'center' })}
                      className={`flex flex-1 justify-center rounded py-1 ${
                        draft.text_align === 'center' ? 'bg-slate-900 text-white' : 'text-slate-600'
                      }`}
                    >
                      <AlignCenter className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => patch({ text_align: 'left' })}
                      className={`flex flex-1 justify-center rounded py-1 ${
                        draft.text_align === 'left' ? 'bg-slate-900 text-white' : 'text-slate-600'
                      }`}
                    >
                      <AlignLeft className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </div>

              <div>
                <div className="mb-1 flex justify-between text-[11px] font-semibold text-slate-600">
                  <span>메인 타이틀 글자 크기</span>
                  <span>{draft.title_font_size} pt</span>
                </div>
                <input
                  type="range"
                  min={18}
                  max={42}
                  value={draft.title_font_size}
                  onChange={(e) => patch({ title_font_size: Number(e.target.value) })}
                  className="w-full accent-emerald-700"
                />
              </div>
            </div>
          </div>

          {/* Logos */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-slate-500">4. 발주처 · 설계사 로고 (HWPX BinData 자동 삽입)</h3>
            <div className="space-y-3">
              {(
                [
                  ['client', '발주처 로고', draft.client_logo_url, draft.client_logo_pos, draft.client_logo_width_mm],
                  ['designer', '설계사 로고', draft.designer_logo_url, draft.designer_logo_pos, draft.designer_logo_width_mm],
                ] as const
              ).map(([role, label, url, pos, widthMm]) => (
                <div key={role} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-700">{label}</span>
                    <div className="flex items-center gap-1.5">
                      <label className="inline-flex cursor-pointer items-center gap-1 rounded bg-white px-2.5 py-1 text-[11px] font-semibold text-emerald-800 ring-1 ring-emerald-300 hover:bg-emerald-50">
                        <ImagePlus className="h-3.5 w-3.5" />업로드
                        <input
                          type="file"
                          accept="image/png,image/jpeg,image/webp"
                          className="hidden"
                          onChange={(e) => handleLogoUpload(role, e.target.files?.[0] || null)}
                        />
                      </label>
                      {url && (
                        <button
                          onClick={() => handleLogoDelete(role)}
                          className="rounded p-1 text-rose-500 hover:bg-rose-50"
                          title="로고 삭제"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-2">
                    <select
                      value={pos}
                      onChange={(e) =>
                        patch(
                          role === 'client'
                            ? { client_logo_pos: e.target.value as CoverConfig['client_logo_pos'] }
                            : { designer_logo_pos: e.target.value as CoverConfig['designer_logo_pos'] }
                        )
                      }
                      className="rounded border border-slate-300 bg-white px-2 py-1 text-[11px]"
                    >
                      {LOGO_POSITIONS.map((p) => (
                        <option key={p.val} value={p.val}>
                          {p.label}
                        </option>
                      ))}
                    </select>
                    <div className="flex items-center gap-1.5 text-[11px] text-slate-600">
                      <span className="shrink-0">{widthMm}mm</span>
                      <input
                        type="range"
                        min={18}
                        max={95}
                        value={widthMm}
                        onChange={(e) =>
                          patch(
                            role === 'client'
                              ? { client_logo_width_mm: Number(e.target.value) }
                              : { designer_logo_width_mm: Number(e.target.value) }
                          )
                        }
                        className="w-full accent-emerald-700"
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right Live A4 Preview + Export Bar */}
        <div className="flex flex-col space-y-4 xl:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
            <span className="text-xs font-bold text-slate-700">
              표지 단독 내보내기 ({isLand ? 'A4 가로' : 'A4 세로'} · ./output/cover/)
            </span>
            <div className="flex flex-wrap gap-1.5">
              {(['hwpx', 'docx', 'pdf', 'png'] as const).map((fmt) => (
                <button
                  key={fmt}
                  onClick={() => handleExport(fmt)}
                  disabled={exportingFmt !== null}
                  className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-bold transition disabled:opacity-50 ${
                    fmt === 'hwpx'
                      ? 'bg-sky-700 text-white hover:bg-sky-800'
                      : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  {exportingFmt === fmt ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
                  .{fmt.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-1 items-center justify-center overflow-auto rounded-xl border border-slate-200 bg-slate-200/80 p-6">
            <CoverCanvas config={draft} orientation={draft.page_orientation} scale={isLand ? 0.78 : 0.88} />
          </div>
        </div>
      </div>
    </div>
  )
}
