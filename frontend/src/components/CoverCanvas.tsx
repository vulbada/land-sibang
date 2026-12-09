import type { CoverConfig, Orientation } from '../types'

interface Props {
  config: CoverConfig
  orientation?: Orientation
  scale?: number
}

export function CoverCanvas({ config, orientation, scale = 1 }: Props) {
  const orient = orientation || config.page_orientation || 'portrait'
  const isLand = orient === 'landscape'
  const baseW = isLand ? 842 : 595
  const baseH = isLand ? 595 : 842

  const accent = config.accent_color || '#1E3A5F'
  const tmpl = config.template_id || 'official'
  const align = config.text_align || 'center'
  const fontFamily =
    config.font_family === '함초롬바탕'
      ? '"HCR Batang", "함초롬바탕", Batang, serif'
      : '"Malgun Gothic", "맑은 고딕", sans-serif'

  const borderCss =
    config.border_style === 'none'
      ? 'none'
      : config.border_style === 'thin'
      ? `1.5px solid ${accent}`
      : config.border_style === 'solid'
      ? `3px solid ${accent}`
      : `5px double ${accent}`

  const renderLogos = (slot: 'top' | 'bottom') => {
    const items = [
      { url: config.client_logo_url, pos: config.client_logo_pos, w: config.client_logo_width_mm, alt: '발주처 로고' },
      { url: config.designer_logo_url, pos: config.designer_logo_pos, w: config.designer_logo_width_mm, alt: '설계사 로고' },
    ].filter((it) => it.url && it.pos?.startsWith(slot))

    if (items.length === 0) return null
    return (
      <div className="my-2 space-y-2">
        {items.map((it, idx) => {
          const justify = it.pos.endsWith('left')
            ? 'justify-start'
            : it.pos.endsWith('right')
            ? 'justify-end'
            : 'justify-center'
          // 1mm ~= 2.83px at 595px A4 preview width
          const pxWidth = Math.round((it.w || 40) * 2.83)
          return (
            <div key={idx} className={`flex ${justify}`}>
              <img src={it.url} alt={it.alt} style={{ width: `${pxWidth}px`, maxHeight: '72px', objectFit: 'contain' }} />
            </div>
          )
        })}
      </div>
    )
  }

  const metaBlock = (
    <div className="space-y-1.5">
      {config.date_text && <div className="mb-3 text-[15px] font-bold text-slate-800">{config.date_text}</div>}
      {config.client_name && (
        <div className="text-[14px]">
          <span className="mr-3 font-bold text-slate-600">발 주 처</span>
          <span className="font-semibold text-slate-900">{config.client_name}</span>
        </div>
      )}
      {config.designer_name && (
        <div className="text-[14px]">
          <span className="mr-3 font-bold text-slate-600">설 계 사</span>
          <span className="font-semibold text-slate-900">{config.designer_name}</span>
        </div>
      )}
    </div>
  )

  return (
    <div
      style={{
        width: `${baseW * scale}px`,
        height: `${baseH * scale}px`,
      }}
      className="relative mx-auto overflow-hidden rounded-sm bg-white shadow-xl ring-1 ring-slate-300"
    >
      <div
        style={{
          width: `${baseW}px`,
          height: `${baseH}px`,
          transform: `scale(${scale})`,
          transformOrigin: 'top left',
          fontFamily,
          padding: '42px',
          textAlign: align,
        }}
        className="flex h-full w-full flex-col bg-white text-slate-900"
      >
        {tmpl === 'modern' ? (
          <div
            className="flex h-full w-full flex-col border border-slate-200"
            style={{ borderLeft: `20px solid ${accent}` }}
          >
            <div className="px-10 py-6 text-white" style={{ backgroundColor: accent }}>
              {config.doc_number && <div className="mb-1 text-right text-xs opacity-85">관리번호: {config.doc_number}</div>}
              <div className="text-base font-bold tracking-[0.16em]">{config.doc_type || '실시설계'}</div>
            </div>
            <div className="flex flex-1 flex-col justify-between px-10 py-8">
              <div>{renderLogos('top')}</div>
              <div className="my-auto py-4">
                <h1
                  className="font-extrabold leading-snug tracking-tight text-slate-900 break-keep"
                  style={{ fontSize: `${Math.round((config.title_font_size || 28) * 1.1)}px` }}
                >
                  {config.main_title || '공사명을 입력하세요'}
                </h1>
                <div
                  className="my-5 h-1.5 w-20"
                  style={{
                    backgroundColor: accent,
                    marginLeft: align === 'left' ? 0 : 'auto',
                    marginRight: align === 'left' ? 'auto' : 'auto',
                  }}
                />
                <div className="text-xl font-bold tracking-[0.08em]" style={{ color: accent }}>
                  {config.sub_title || '조경공사 시방서'}
                </div>
              </div>
              <div>
                {metaBlock}
                {renderLogos('bottom')}
              </div>
            </div>
          </div>
        ) : tmpl === 'eco' ? (
          <div
            className="flex h-full w-full flex-col justify-between px-12 py-10"
            style={{
              border: borderCss,
              background: 'linear-gradient(180deg, #F4FAF6 0%, #FFFFFF 24%, #FFFFFF 78%, #F1F8F3 100%)',
            }}
          >
            <div>
              {config.doc_number && <div className="mb-2 text-right text-xs text-slate-500">관리번호: {config.doc_number}</div>}
              <div>
                <span
                  className="inline-block rounded-full px-6 py-1.5 text-sm font-bold tracking-[0.12em] text-white"
                  style={{ backgroundColor: accent }}
                >
                  {config.doc_type || '실시설계'}
                </span>
              </div>
              {renderLogos('top')}
            </div>

            <div className="my-auto py-4">
              <h1
                className="font-extrabold leading-snug text-slate-900 break-keep"
                style={{ fontSize: `${Math.round((config.title_font_size || 28) * 1.1)}px` }}
              >
                {config.main_title || '공사명을 입력하세요'}
              </h1>
              <div className="my-4 text-sm opacity-80" style={{ color: accent }}>
                ──── ◆ ────
              </div>
              <div className="text-xl font-bold tracking-[0.08em]" style={{ color: accent }}>
                {config.sub_title || '조경공사 시방서'}
              </div>
            </div>

            <div>
              {metaBlock}
              {renderLogos('bottom')}
            </div>
          </div>
        ) : (
          <div
            className="flex h-full w-full flex-col justify-between px-12 py-10"
            style={{ border: borderCss }}
          >
            <div>
              {config.doc_number && <div className="mb-2 text-right text-xs text-slate-500">관리번호: {config.doc_number}</div>}
              <div className="text-base font-bold tracking-[0.18em]" style={{ color: accent }}>
                {config.doc_type || '실시설계'}
              </div>
              {renderLogos('top')}
            </div>

            <div className="my-auto py-4">
              <h1
                className="font-extrabold leading-snug text-slate-900 break-keep"
                style={{ fontSize: `${Math.round((config.title_font_size || 28) * 1.1)}px` }}
              >
                {config.main_title || '공사명을 입력하세요'}
              </h1>
              <div className="mt-5 text-xl font-bold tracking-[0.1em]" style={{ color: accent }}>
                {config.sub_title || '조경공사 시방서'}
              </div>
            </div>

            <div
              className="rounded-sm bg-slate-50/90 px-6 py-5"
              style={{ borderTop: `2px solid ${accent}` }}
            >
              {metaBlock}
              {renderLogos('bottom')}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
