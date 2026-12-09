/**
 * Bidirectional Markdown <-> HTML converter tailored for Korean Landscape Specifications
 * (Headings, Hierarchy Numbering, Bold, [주석: ...] annotations, and GFM Tables).
 */

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function inlineMdToHtml(text: string, forPreview = false): string {
  let out = escapeHtml(text)
  out = out.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
  if (forPreview) {
    out = out.replace(/(\[주석:\s*[^\]]+\])/g, '<span class="spec-note">$1</span>')
  }
  return out
}

const TABLE_SEP_RE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$/

function splitTableRow(line: string): string[] {
  let s = line.trim()
  if (s.startsWith('|')) s = s.slice(1)
  if (s.endsWith('|')) s = s.slice(0, -1)
  return s.split('|').map((c) => c.replace(/\\\|/g, '|').trim())
}

export function markdownToHtml(md: string, forPreview = false): string {
  const lines = (md || '').replace(/\r\n/g, '\n').split('\n')
  const parts: string[] = []
  let i = 0

  while (i < lines.length) {
    const stripped = lines[i].trim()
    if (!stripped) {
      i++
      continue
    }
    if (stripped === '---' || stripped === '***') {
      parts.push('<hr/>')
      i++
      continue
    }
    if (stripped.startsWith('# ')) {
      parts.push(`<h1>${inlineMdToHtml(stripped.slice(2).trim(), forPreview)}</h1>`)
      i++
      continue
    }
    if (stripped.startsWith('## ')) {
      parts.push(`<h2>${inlineMdToHtml(stripped.slice(3).trim(), forPreview)}</h2>`)
      i++
      continue
    }
    if (stripped.startsWith('### ') || stripped.startsWith('#### ')) {
      parts.push(`<h3>${inlineMdToHtml(stripped.replace(/^#{3,4}\s+/, ''), forPreview)}</h3>`)
      i++
      continue
    }
    if (stripped.includes('|') && i + 1 < lines.length && TABLE_SEP_RE.test(lines[i + 1].trim())) {
      const rows: string[][] = [splitTableRow(stripped)]
      i += 2
      while (i < lines.length && lines[i].trim() && lines[i].includes('|')) {
        rows.push(splitTableRow(lines[i]))
        i++
      }
      const cols = Math.max(...rows.map((r) => r.length))
      const head = rows[0]
      const body = rows.slice(1)
      const th = Array.from({ length: cols }, (_, c) => `<th><p>${inlineMdToHtml(head[c] || '', forPreview)}</p></th>`).join('')
      const trs = body
        .map(
          (r) =>
            '<tr>' +
            Array.from({ length: cols }, (_, c) => `<td><p>${inlineMdToHtml(r[c] || '', forPreview)}</p></td>`).join('') +
            '</tr>'
        )
        .join('')
      parts.push(`<table><thead><tr>${th}</tr></thead><tbody>${trs}</tbody></table>`)
      continue
    }

    let cls = ''
    if (forPreview) {
      if (/^\(\d+\)\s*/.test(stripped)) cls = ' class="indent-l2"'
      else if (/^[①-⑳]\s*/.test(stripped)) cls = ' class="indent-l3"'
      else if (/^(?:[가-하]\.|[a-z]\)|-\s+|•\s+)/.test(stripped)) cls = ' class="indent-l4"'
    }
    parts.push(`<p${cls}>${inlineMdToHtml(stripped, forPreview)}</p>`)
    i++
  }

  return parts.join('\n') || '<p></p>'
}

function serializeInline(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) {
    return node.textContent || ''
  }
  if (node.nodeType !== Node.ELEMENT_NODE) return ''
  const el = node as HTMLElement
  const tag = el.tagName.toLowerCase()
  const inner = Array.from(el.childNodes).map(serializeInline).join('')
  if (tag === 'strong' || tag === 'b') return inner ? `**${inner}**` : ''
  if (tag === 'br') return '<br>'
  return inner
}

export function htmlToMarkdown(htmlStr: string): string {
  const parser = new DOMParser()
  const doc = parser.parseFromString(htmlStr, 'text/html')
  const blocks: string[] = []

  const walk = (parent: HTMLElement) => {
    for (const child of Array.from(parent.children)) {
      const tag = child.tagName.toLowerCase()
      if (tag === 'h1') {
        const txt = serializeInline(child).trim()
        if (txt) blocks.push(`# ${txt}`)
      } else if (tag === 'h2') {
        const txt = serializeInline(child).trim()
        if (txt) blocks.push(`## ${txt}`)
      } else if (tag === 'h3' || tag === 'h4') {
        const txt = serializeInline(child).trim()
        if (txt) blocks.push(`### ${txt}`)
      } else if (tag === 'hr') {
        blocks.push('---')
      } else if (tag === 'p') {
        const txt = serializeInline(child).trim()
        if (txt) blocks.push(txt)
      } else if (tag === 'ul' || tag === 'ol') {
        const items = Array.from(child.querySelectorAll(':scope > li'))
          .map((li) => `- ${serializeInline(li).trim()}`)
          .filter(Boolean)
        if (items.length) blocks.push(items.join('\n'))
      } else if (tag === 'table') {
        const trs = Array.from(child.querySelectorAll('tr'))
        if (trs.length > 0) {
          const grid = trs.map((tr) =>
            Array.from(tr.children).map((cell) => {
              const cellParas = Array.from(cell.children)
              const raw =
                cellParas.length > 0
                  ? cellParas.map((p) => serializeInline(p).trim()).filter(Boolean).join('<br>')
                  : serializeInline(cell).trim()
              return raw.replace(/\|/g, '\\|').trim()
            })
          )
          const colCnt = Math.max(...grid.map((r) => r.length), 1)
          const norm = grid.map((r) => [...r, ...Array(Math.max(0, colCnt - r.length)).fill('')])
          const header = `| ${norm[0].join(' | ')} |`
          const sep = `| ${Array(colCnt).fill('---').join(' | ')} |`
          const body = norm.slice(1).map((r) => `| ${r.join(' | ')} |`)
          blocks.push([header, sep, ...body].join('\n'))
        }
      } else {
        walk(child as HTMLElement)
      }
    }
  }

  walk(doc.body)
  return blocks.join('\n\n').trim()
}
