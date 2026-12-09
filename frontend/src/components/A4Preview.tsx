import { useMemo } from 'react'
import type { FontFamily, Orientation } from '../types'
import { markdownToHtml } from '../utils/markdownHtml'

interface Props {
  markdown: string
  headerText: string
  fontFamily: FontFamily
  orientation: Orientation
}

export function A4Preview({ markdown, headerText, fontFamily, orientation }: Props) {
  const html = useMemo(() => markdownToHtml(markdown, true), [markdown])
  const isLand = orientation === 'landscape'
  const fontCss =
    fontFamily === '함초롬바탕'
      ? '"HCR Batang", "함초롬바탕", Batang, serif'
      : '"Malgun Gothic", "맑은 고딕", sans-serif'

  return (
    <div className="flex flex-col items-center py-4">
      <div
        style={{
          width: isLand ? '297mm' : '210mm',
          minHeight: isLand ? '210mm' : '297mm',
          maxWidth: '100%',
          fontFamily: fontCss,
        }}
        className="flex flex-col justify-between bg-white px-[18mm] py-[16mm] shadow-lg ring-1 ring-slate-300 transition-all"
      >
        {/* Running Header */}
        <div className="mb-4 flex items-center justify-between border-b border-slate-200 pb-2 text-[11px] text-slate-500">
          <span>A4 {isLand ? '가로 (297×210mm)' : '세로 (210×297mm)'} · {fontFamily}</span>
          <span className="font-medium text-slate-600">{headerText}</span>
        </div>

        {/* Spec Body */}
        <div
          className="a4-spec-body flex-1"
          dangerouslySetInnerHTML={{ __html: html }}
        />

        {/* Running Footer */}
        <div className="mt-8 border-t border-slate-200 pt-2 text-center text-xs text-slate-500">
          - 1 -
        </div>
      </div>
    </div>
  )
}
