import { useEffect, useRef } from 'react'
import { useEditor, EditorContent } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import Table from '@tiptap/extension-table'
import TableRow from '@tiptap/extension-table-row'
import TableHeader from '@tiptap/extension-table-header'
import TableCell from '@tiptap/extension-table-cell'
import Placeholder from '@tiptap/extension-placeholder'
import { Bold, Heading1, Heading2, Heading3, Plus, Table as TableIcon, Trash2, Undo2, Redo2 } from 'lucide-react'
import { htmlToMarkdown, markdownToHtml } from '../utils/markdownHtml'

interface Props {
  markdown: string
  onChange: (nextMd: string) => void
}

export function TipTapEditor({ markdown, onChange }: Props) {
  const lastEmittedRef = useRef<string>(markdown)

  const editor = useEditor({
    extensions: [
      StarterKit,
      Table.configure({ resizable: true }),
      TableRow,
      TableHeader,
      TableCell,
      Placeholder.configure({ placeholder: '시방서 본문을 입력하거나 편집하세요...' }),
    ],
    content: markdownToHtml(markdown, false),
    onUpdate: ({ editor: ed }) => {
      const md = htmlToMarkdown(ed.getHTML())
      lastEmittedRef.current = md
      onChange(md)
    },
  })

  // Sync external updates (e.g., AI partial revision or initial load)
  useEffect(() => {
    if (!editor) return
    if (markdown !== lastEmittedRef.current) {
      lastEmittedRef.current = markdown
      editor.commands.setContent(markdownToHtml(markdown, false), false)
    }
  }, [markdown, editor])

  if (!editor) return null

  const btn = (active: boolean) =>
    `inline-flex items-center gap-1 rounded px-2 py-1 text-xs font-medium transition ${
      active ? 'bg-emerald-700 text-white' : 'text-slate-700 hover:bg-slate-200'
    }`

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-slate-200 bg-white">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-1 border-b border-slate-200 bg-slate-50 px-3 py-2">
        <button type="button" onClick={() => editor.chain().focus().toggleHeading({ level: 1 }).run()} className={btn(editor.isActive('heading', { level: 1 }))} title="장 제목 (H1)">
          <Heading1 className="h-3.5 w-3.5" />장
        </button>
        <button type="button" onClick={() => editor.chain().focus().toggleHeading({ level: 2 }).run()} className={btn(editor.isActive('heading', { level: 2 }))} title="절 제목 (H2)">
          <Heading2 className="h-3.5 w-3.5" />절
        </button>
        <button type="button" onClick={() => editor.chain().focus().toggleHeading({ level: 3 }).run()} className={btn(editor.isActive('heading', { level: 3 }))} title="항 제목 (H3)">
          <Heading3 className="h-3.5 w-3.5" />항
        </button>
        <div className="mx-1 h-4 w-px bg-slate-300" />
        <button type="button" onClick={() => editor.chain().focus().toggleBold().run()} className={btn(editor.isActive('bold'))} title="굵게">
          <Bold className="h-3.5 w-3.5" />
        </button>
        <div className="mx-1 h-4 w-px bg-slate-300" />
        <button
          type="button"
          onClick={() => editor.chain().focus().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run()}
          className={btn(false)}
          title="새 표 삽입"
        >
          <TableIcon className="h-3.5 w-3.5" />표 삽입
        </button>
        <button type="button" onClick={() => editor.chain().focus().addRowAfter().run()} disabled={!editor.isActive('table')} className="inline-flex items-center gap-0.5 rounded px-2 py-1 text-xs text-slate-600 hover:bg-slate-200 disabled:opacity-35">
          <Plus className="h-3 w-3" />행
        </button>
        <button type="button" onClick={() => editor.chain().focus().addColumnAfter().run()} disabled={!editor.isActive('table')} className="inline-flex items-center gap-0.5 rounded px-2 py-1 text-xs text-slate-600 hover:bg-slate-200 disabled:opacity-35">
          <Plus className="h-3 w-3" />열
        </button>
        <button type="button" onClick={() => editor.chain().focus().deleteTable().run()} disabled={!editor.isActive('table')} className="inline-flex items-center gap-0.5 rounded px-2 py-1 text-xs text-rose-600 hover:bg-rose-50 disabled:opacity-35">
          <Trash2 className="h-3 w-3" />표 삭제
        </button>
        <div className="ml-auto flex items-center gap-1">
          <button type="button" onClick={() => editor.chain().focus().undo().run()} className={btn(false)} title="실행 취소">
            <Undo2 className="h-3.5 w-3.5" />
          </button>
          <button type="button" onClick={() => editor.chain().focus().redo().run()} className={btn(false)} title="다시 실행">
            <Redo2 className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto px-6 py-4">
        <EditorContent editor={editor} />
      </div>
    </div>
  )
}
