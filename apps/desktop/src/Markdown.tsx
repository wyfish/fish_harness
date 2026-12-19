import { memo, useMemo, useState, type ReactNode } from 'react'
import { parseMarkdown, parseInline, sanitizeUrl, type Block, type Inline } from './markdown-core'

function openExternalLink(href: string) {
  const safe = sanitizeUrl(href)
  if (!safe) return
  if (window.fishDesktop?.openExternal) { void window.fishDesktop.openExternal(safe); return }
  window.open(safe, '_blank', 'noopener,noreferrer')
}

function renderInline(nodes: Inline[], keyPrefix: string): ReactNode[] {
  return nodes.map((node, index) => {
    const key = `${keyPrefix}-i${index}`
    if (node.type === 'text') return <span key={key}>{node.text}</span>
    if (node.type === 'br') return <br key={key} />
    if (node.type === 'code') return <code key={key}>{node.text}</code>
    if (node.type === 'strong') return <strong key={key}>{renderInline(node.children, key)}</strong>
    if (node.type === 'em') return <em key={key}>{renderInline(node.children, key)}</em>
    if (node.type === 'del') return <del key={key}>{renderInline(node.children, key)}</del>
    if (node.type === 'link') {
      return (
        <a key={key} href={node.href} target="_blank" rel="noopener noreferrer" title={node.href}
          onClick={(event) => { event.preventDefault(); openExternalLink(node.href) }}>
          {renderInline(node.children, key)}
        </a>
      )
    }
    if (node.type === 'image') {
      const src = sanitizeUrl(node.src)
      if (!src) return <span key={key}>{node.alt}</span>
      return <img key={key} src={src} alt={node.alt} loading="lazy" />
    }
    return null
  })
}

function CodeBlock({ lang, code }: { lang: string; code: string }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch { /* clipboard unavailable */ }
  }
  return (
    <div className="md-code">
      <div className="md-code-head">
        <span>{lang || 'text'}</span>
        <button type="button" className="md-copy" aria-label="复制代码" onClick={() => void copy()}>{copied ? '已复制' : '复制'}</button>
      </div>
      <pre><code>{code}</code></pre>
    </div>
  )
}

function renderBlocks(blocks: Block[], prefix = 'b'): ReactNode[] {
  return blocks.map((block, index) => {
    const key = `${prefix}-${index}`
    if (block.type === 'heading') {
      const level = Math.min(6, Math.max(1, block.level))
      const Tag = (`h${level}`) as 'h1' | 'h2' | 'h3' | 'h4' | 'h5' | 'h6'
      return <Tag key={key}>{renderInline(parseInline(block.text), key)}</Tag>
    }
    if (block.type === 'paragraph') {
      return <p key={key}>{renderInline(parseInline(block.text), key)}</p>
    }
    if (block.type === 'code') return <CodeBlock key={key} lang={block.lang} code={block.code} />
    if (block.type === 'hr') return <hr key={key} />
    if (block.type === 'blockquote') {
      return <blockquote key={key}>{renderBlocks(block.blocks, `${key}-q`)}</blockquote>
    }
    if (block.type === 'list') {
      const items = block.items.map((item, itemIndex) => (
        <li key={`${key}-l${itemIndex}`} className={item.checked !== undefined ? 'md-task' : undefined}>
          {item.checked !== undefined && <span className="md-task-box" aria-hidden="true">{item.checked ? '☑' : '☐'}</span>}
          <span>{renderInline(parseInline(item.text), `${key}-l${itemIndex}`)}</span>
        </li>
      ))
      return block.ordered
        ? <ol key={key}>{items}</ol>
        : <ul key={key}>{items}</ul>
    }
    if (block.type === 'table') {
      return (
        <div className="md-table-wrap" key={key}>
          <table className="md-table">
            <thead>
              <tr>
                {block.headers.map((header, headerIndex) => (
                  <th key={`${key}-h${headerIndex}`} style={{ textAlign: block.aligns[headerIndex] || 'left' }}>
                    {renderInline(parseInline(header), `${key}-h${headerIndex}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row, rowIndex) => (
                <tr key={`${key}-r${rowIndex}`}>
                  {row.map((cell, cellIndex) => (
                    <td key={`${key}-r${rowIndex}c${cellIndex}`} style={{ textAlign: block.aligns[cellIndex] || 'left' }}>
                      {renderInline(parseInline(cell), `${key}-r${rowIndex}c${cellIndex}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )
    }
    return null
  })
}

export const Markdown = memo(function Markdown({ text }: { text: string }) {
  const blocks = useMemo(() => parseMarkdown(text || ''), [text])
  return <div className="markdown">{renderBlocks(blocks)}</div>
})

export default Markdown
