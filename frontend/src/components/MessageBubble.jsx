// One stored message in the Monochrome Black, White & Royal Blue workspace.
// Preserves KaTeX equation rendering, clickable inline [n] citations, expandable
// compact Sources cards, and wraps Infographic / Presentation / Data Analysis
// replies inside a clean Artifact Card header with copy & download actions.
import { useState } from 'react'
import katex from 'katex'
import 'katex/dist/katex.min.css'
import { getBaseUrl } from '../services/api.js'

const CODE_SPLIT_RE = /(```[\s\S]*?```|`[^`\n]+`)/g
const FENCE_RE = /^```([a-zA-Z0-9_-]*)\r?\n([\s\S]*?)```$/
const INLINE_TOKEN_RE = /(\*\*[^*\n]+\*\*|`[^`\n]+`)/g
const MATH_TOKEN_RE = /(?:\r?\n)?\\\[([\s\S]*?)\\\](?:\r?\n)?|\\\(([\s\S]*?)\\\)/g
const CITE_MARKER_RE = /\[(\d{1,2})\](?!\()/g

function parsePipeRow(line) {
  let trimmed = line.trim()
  if (trimmed.startsWith('|')) trimmed = trimmed.slice(1)
  if (trimmed.endsWith('|')) trimmed = trimmed.slice(0, -1)
  return trimmed.split(/(?<!\\)\|/).map((c) => c.replace(/\\\|/g, '|').trim())
}

function isSeparatorRow(line) {
  const cells = parsePipeRow(line)
  return cells.length > 0 && cells.every((c) => /^:?-{3,}:?$/.test(c))
}

function splitMarkdownBlocks(text) {
  const lines = String(text || '').split(/\r?\n/)
  const blocks = []
  let prose = []
  let i = 0

  const flushProse = () => {
    if (prose.length > 0) {
      blocks.push({ type: 'prose', text: prose.join('\n') })
      prose = []
    }
  }

  while (i < lines.length) {
    if (
      lines[i].trim().startsWith('|') &&
      i + 1 < lines.length &&
      lines[i + 1].trim().startsWith('|') &&
      isSeparatorRow(lines[i + 1])
    ) {
      flushProse()
      const headers = parsePipeRow(lines[i])
      i += 2
      const rows = []
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        rows.push(parsePipeRow(lines[i]))
        i += 1
      }
      blocks.push({ type: 'table', headers, rows })
      continue
    }
    prose.push(lines[i])
    i += 1
  }
  flushProse()
  return blocks
}

function renderFormattedInline(text, sourceByNum, onSelectSource, nextKey) {
  const parts = String(text || '').split(INLINE_TOKEN_RE)
  return parts.map((part) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={nextKey()} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      )
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={nextKey()}
          className="rounded-md border border-[#262B38] bg-[#09090B] px-1.5 py-0.5 font-mono text-xs text-[#60A5FA]"
        >
          {part.slice(1, -1)}
        </code>
      )
    }
    return renderInlineCitations(part, sourceByNum, onSelectSource, nextKey)
  })
}

function CodeFenceBlock({ lang, code, collapsible }) {
  const [open, setOpen] = useState(!collapsible)
  const [copiedCode, setCopiedCode] = useState(false)

  const copyCode = async (e) => {
    e.stopPropagation()
    try {
      await navigator.clipboard.writeText(code)
      setCopiedCode(true)
      setTimeout(() => setCopiedCode(false), 1500)
    } catch {
      // ignore clipboard errors
    }
  }

  return (
    <div className="my-2.5 overflow-hidden rounded-xl border border-[#262B38] bg-[#09090B]">
      <div
        onClick={() => collapsible && setOpen((v) => !v)}
        className={`flex items-center justify-between gap-2 border-b border-[#1F2430] bg-[#111318] px-3 py-1.5 text-[11px] ${
          collapsible ? 'cursor-pointer select-none hover:bg-[#14171F]' : ''
        }`}
      >
        <span className="font-medium text-[#9CA3AF]">
          {collapsible ? `${open ? '▾' : '▸'} Generated Python (${lang || 'pandas'})` : lang || 'code'}
        </span>
        <button
          type="button"
          onClick={copyCode}
          className="rounded border border-[#262B38] bg-[#09090B] px-2 py-0.5 text-[10px] font-medium text-[#F4F4F5] hover:border-[#3B82F6] hover:text-white cursor-pointer"
        >
          {copiedCode ? '✓ Copied' : 'Copy code'}
        </button>
      </div>
      {open && (
        <pre className="custom-scroll max-h-64 overflow-auto p-3 font-mono text-xs leading-relaxed text-[#F4F4F5]">
          <code>{code}</code>
        </pre>
      )}
    </div>
  )
}

function renderInlineCitations(text, sourceByNum, onSelectSource, nextKey) {
  if (!sourceByNum || sourceByNum.size === 0 || !text.includes('[')) {
    return text
  }
  const parts = []
  let last = 0
  CITE_MARKER_RE.lastIndex = 0
  let m
  while ((m = CITE_MARKER_RE.exec(text)) !== null) {
    const num = Number(m[1])
    const src = sourceByNum.get(num)
    if (!src) continue
    if (m.index > last) {
      parts.push(text.slice(last, m.index))
    }
    const tooltip = [
      src.filename,
      src.page != null ? `p. ${src.page}` : null,
      src.section || null,
    ]
      .filter(Boolean)
      .join(' · ')
    parts.push(
      <button
        key={nextKey()}
        type="button"
        onClick={() => onSelectSource(num)}
        title={tooltip}
        className="mx-0.5 inline-flex items-center rounded bg-[#2563EB] px-1.5 py-0.5 align-baseline text-[11px] font-semibold leading-none text-white transition hover:bg-[#1D4ED8] cursor-pointer"
      >
        [{num}]
      </button>
    )
    last = CITE_MARKER_RE.lastIndex
  }
  if (parts.length === 0) return text
  if (last < text.length) parts.push(text.slice(last))
  return parts
}

function renderProseSegment(segment, hasMath, sourceByNum, onSelectSource, nextKey) {
  const blocks = splitMarkdownBlocks(segment)
  return blocks.map((blk) => {
    if (blk.type === 'table') {
      return (
        <div
          key={nextKey()}
          className="custom-scroll my-2.5 overflow-x-auto rounded-xl border border-[#262B38] bg-[#09090B]"
        >
          <table className="min-w-full border-collapse text-left text-xs">
            <thead className="border-b border-[#262B38] bg-[#111318] text-[#F4F4F5]">
              <tr>
                {blk.headers.map((h, hi) => (
                  <th key={hi} className="whitespace-nowrap px-3 py-2 font-semibold">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1F2430] text-[#F4F4F5]">
              {blk.rows.map((r, ri) => (
                <tr key={ri} className="hover:bg-[#14171F]/80">
                  {blk.headers.map((_, ci) => (
                    <td key={ci} className="whitespace-nowrap px-3 py-1.5 text-[#E4E4E7]">
                      {r[ci] ?? ''}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )
    }

    const text = blk.text
    if (!hasMath) {
      return (
        <span key={nextKey()}>
          {renderFormattedInline(text, sourceByNum, onSelectSource, nextKey)}
        </span>
      )
    }

    const mathNodes = []
    let lastIndex = 0
    MATH_TOKEN_RE.lastIndex = 0
    let match
    while ((match = MATH_TOKEN_RE.exec(text)) !== null) {
      if (match.index > lastIndex) {
        mathNodes.push(
          renderFormattedInline(
            text.slice(lastIndex, match.index),
            sourceByNum,
            onSelectSource,
            nextKey
          )
        )
      }
      const isDisplay = match[1] !== undefined
      const expr = (isDisplay ? match[1] : match[2]).trim()
      const html = katex.renderToString(expr, {
        displayMode: isDisplay,
        throwOnError: false,
        strict: false,
      })
      mathNodes.push(
        isDisplay ? (
          <span
            key={nextKey()}
            className="block overflow-x-auto py-0.5"
            dangerouslySetInnerHTML={{ __html: html }}
          />
        ) : (
          <span
            key={nextKey()}
            dangerouslySetInnerHTML={{ __html: html }}
          />
        )
      )
      lastIndex = MATH_TOKEN_RE.lastIndex
    }
    if (lastIndex < text.length) {
      mathNodes.push(
        renderFormattedInline(
          text.slice(lastIndex),
          sourceByNum,
          onSelectSource,
          nextKey
        )
      )
    }
    return <span key={nextKey()}>{mathNodes}</span>
  })
}

function renderWithKatex(content, sourceByNum, onSelectSource, isAnalysis = false) {
  const raw = String(content ?? '')
  const hasMath = raw.includes('\\[') || raw.includes('\\(')
  const nodes = []
  let key = 0
  const nextKey = () => `n-${key++}`
  const segments = raw.split(CODE_SPLIT_RE)

  segments.forEach((segment, idx) => {
    if (idx % 2 === 1) {
      const fence = FENCE_RE.exec(segment)
      if (fence) {
        nodes.push(
          <CodeFenceBlock
            key={nextKey()}
            lang={fence[1]}
            code={fence[2].trim()}
            collapsible={isAnalysis}
          />
        )
        return
      }
      nodes.push(
        <code
          key={nextKey()}
          className="rounded-md border border-[#262B38] bg-[#09090B] px-1.5 py-0.5 font-mono text-xs text-[#60A5FA]"
        >
          {segment.slice(1, -1)}
        </code>
      )
      return
    }

    if (segment) {
      nodes.push(...renderProseSegment(segment, hasMath, sourceByNum, onSelectSource, nextKey))
    }
  })

  return nodes
}

function FileIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      className="h-4 w-4 shrink-0 text-[#9CA3AF]"
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M6 2.75h5.5L15.25 6.5v10A1.75 1.75 0 0 1 13.5 18.25h-7.5A1.75 1.75 0 0 1 4.25 16.5v-12A1.75 1.75 0 0 1 6 2.75Z"
      />
      <path strokeLinecap="round" strokeLinejoin="round" d="M11.25 2.75V6.5H15" />
    </svg>
  )
}

function CitationCard({ citation, domId, expanded, highlighted, onToggle }) {
  const fullText = (citation.text || '').trim()
  const previewText = fullText.replace(/\s+/g, ' ')
  const subtitle = [
    citation.page != null ? `Page ${citation.page}` : null,
    citation.section || null,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <div id={domId}>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        className={`group block w-full rounded-xl border p-3 text-left transition-all cursor-pointer ${
          highlighted
            ? 'border-[#3B82F6] bg-[#2563EB]/15 ring-1 ring-[#3B82F6]/40'
            : 'border-[#262B38] bg-[#09090B]/70 hover:border-[#3B82F6]/60 hover:bg-[#09090B]'
        }`}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <span className="inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-md bg-[#2563EB] px-1.5 text-[11px] font-semibold leading-none text-white">
              [{citation.n}]
            </span>
            <FileIcon />
            <span className="truncate text-xs font-semibold text-white">
              {citation.filename}
            </span>
          </div>

          <span
            aria-hidden="true"
            className="shrink-0 text-xs text-[#9CA3AF] transition-colors group-hover:text-white"
          >
            {expanded ? '▾' : '▸'}
          </span>
        </div>

        {subtitle && (
          <p className="mt-1 pl-7 truncate text-[11px] text-[#9CA3AF]">
            {subtitle}
          </p>
        )}

        {fullText &&
          (expanded ? (
            <div className="mt-2.5 rounded-lg border-l-2 border-[#3B82F6] bg-[#111318] px-3 py-2 text-xs text-[#F4F4F5] whitespace-pre-wrap break-words leading-relaxed">
              {fullText}
            </div>
          ) : (
            <p className="mt-2 rounded-lg border-l-2 border-[#262B38] bg-[#111318]/70 px-2.5 py-1.5 text-xs text-[#9CA3AF] line-clamp-2 leading-relaxed">
              {previewText}
            </p>
          ))}
      </button>
    </div>
  )
}

const ARTIFACT_META = {
  infographic: { icon: '🎨', label: 'Infographic' },
  presentation: { icon: '📊', label: 'Presentation' },
  analysis: { icon: '📈', label: 'Data Analysis' },
}

export default function MessageBubble({ message, onDownloadPresentation }) {
  const mine = message.sender === 'user'
  const [copied, setCopied] = useState(false)

  const rawImageUrl = message.image_url || message.imageUrl || null
  const imageUrl =
    rawImageUrl && rawImageUrl.startsWith('/') && !rawImageUrl.startsWith('//')
      ? `${getBaseUrl()}${rawImageUrl}`
      : rawImageUrl

  const isArtifact =
    !mine && Boolean(message.feature && ARTIFACT_META[message.feature])
  const artifactInfo = isArtifact ? ARTIFACT_META[message.feature] : null
  const parsedAnalysisFile =
    message.feature === 'analysis'
      ? /^Analysis of \*\*(.+?)\*\*/.exec(String(message.content || ''))?.[1] || null
      : null
  const sourceFilename =
    message.source_filename ||
    (Array.isArray(message.sources) && message.sources[0]) ||
    parsedAnalysisFile ||
    null

  const [sourcesOpen, setSourcesOpen] = useState(false)
  const [expandedMap, setExpandedMap] = useState({})
  const [highlightedNum, setHighlightedNum] = useState(null)

  const allCitations = Array.isArray(message.citations) ? message.citations : []
  const sourceByNum = new Map(allCitations.map((c) => [Number(c.n), c]))

  const referencedNums = new Set()
  if (!mine && allCitations.length > 0) {
    String(message.content ?? '')
      .split(CODE_SPLIT_RE)
      .forEach((seg, idx) => {
        if (idx % 2 === 1) return
        CITE_MARKER_RE.lastIndex = 0
        let m
        while ((m = CITE_MARKER_RE.exec(seg)) !== null) {
          const n = Number(m[1])
          if (sourceByNum.has(n)) referencedNums.add(n)
        }
      })
  }

  const citations =
    referencedNums.size > 0
      ? allCitations.filter((c) => referencedNums.has(Number(c.n)))
      : allCitations.filter((c) => c.referenced !== false)

  const toggleSource = (n) => {
    setExpandedMap((prev) => ({ ...prev, [n]: !prev[n] }))
  }

  const jumpToSource = (n) => {
    setSourcesOpen(true)
    setExpandedMap((prev) => ({ ...prev, [n]: true }))
    setHighlightedNum(n)
    requestAnimationFrame(() => {
      const el = document.getElementById(`msg-${message.id}-src-${n}`)
      el?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    })
    setTimeout(() => {
      setHighlightedNum((cur) => (cur === n ? null : cur))
    }, 1800)
  }

  const copyContent = async () => {
    try {
      await navigator.clipboard.writeText(message.content || '')
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      // ignore clipboard errors
    }
  }

  return (
    <div id={`chat-msg-${message.id}`} className={`flex ${mine ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[85%] rounded-2xl text-sm overflow-hidden ${
          mine
            ? 'bg-[#2563EB] px-4 py-2.5 text-white rounded-br-sm shadow-md shadow-black/30'
            : isArtifact
              ? 'border border-[#262B38] border-l-4 border-l-[#2563EB] bg-[#161922] text-[#F4F4F5] rounded-bl-sm w-full sm:w-auto'
              : 'border border-[#262B38] bg-[#161922] px-4 py-3 text-[#F4F4F5] rounded-bl-sm'
        }`}
      >
        {/* Artifact Card Header for Infographic / Presentation / Data Analysis */}
        {isArtifact && artifactInfo && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#262B38] bg-[#14171F] px-4 py-2.5">
            <div className="flex min-w-0 items-center gap-2 text-xs">
              <span className="text-sm" aria-hidden="true">{artifactInfo.icon}</span>
              <span className="font-semibold text-white">{artifactInfo.label}</span>
              {sourceFilename && (
                <span className="truncate rounded-md border border-[#262B38] bg-[#09090B] px-2 py-0.5 text-[11px] text-[#9CA3AF]">
                  {sourceFilename}
                </span>
              )}
            </div>

            <div className="flex items-center gap-1.5 text-xs">
              <button
                type="button"
                onClick={copyContent}
                className="rounded-md border border-[#262B38] bg-[#09090B] px-2.5 py-1 text-[11px] font-medium text-[#F4F4F5] hover:border-[#3B82F6] hover:text-white cursor-pointer"
              >
                {copied ? '✓ Copied' : 'Copy'}
              </button>

              {imageUrl && (
                <a
                  href={imageUrl}
                  download={message.feature === 'analysis' ? 'analysis-chart.png' : 'infographic.png'}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="rounded-md bg-[#2563EB] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#1D4ED8]"
                >
                  ↓ Download .png
                </a>
              )}

              {message.presentation && message.presentation.status === 'COMPLETED' && (
                <button
                  type="button"
                  onClick={() => onDownloadPresentation?.(message.presentation)}
                  className="rounded-md bg-[#2563EB] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#1D4ED8] cursor-pointer"
                >
                  ↓ Download .pptx
                </button>
              )}
            </div>
          </div>
        )}

        <div className={isArtifact ? 'px-4 py-3' : ''}>
          {/* User mode badge if user sent non-chat prompt */}
          {mine && message.feature && message.feature !== 'chat' && ARTIFACT_META[message.feature] && (
            <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold text-blue-100">
              <span>{ARTIFACT_META[message.feature].icon}</span>
              <span>{ARTIFACT_META[message.feature].label}</span>
            </div>
          )}

          <div className="whitespace-pre-wrap break-words leading-relaxed">
            {mine
              ? message.content
              : renderWithKatex(
                  message.content,
                  sourceByNum,
                  jumpToSource,
                  message.feature === 'analysis'
                )}
          </div>

          {imageUrl && (
            <div className="mt-3">
              <a href={imageUrl} target="_blank" rel="noopener noreferrer" className="block">
                <img
                  src={imageUrl}
                  alt={message.feature === 'analysis' ? 'Generated analysis chart' : 'Generated infographic'}
                  loading="lazy"
                  className="max-h-[420px] max-w-full rounded-xl border border-[#262B38] bg-white/5 object-contain"
                />
              </a>
            </div>
          )}

          {!mine && citations.length > 0 && (
            <div className="mt-3.5 border-t border-[#262B38] pt-2.5">
              <button
                type="button"
                onClick={() => setSourcesOpen((open) => !open)}
                aria-expanded={sourcesOpen}
                className="group inline-flex items-center gap-1.5 rounded-lg px-2 py-1 -ml-2 text-[11px] font-semibold uppercase tracking-wider text-[#9CA3AF] transition hover:bg-[#111318] hover:text-white cursor-pointer"
              >
                <svg
                  aria-hidden="true"
                  viewBox="0 0 16 16"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  className={`h-3.5 w-3.5 shrink-0 text-[#3B82F6] transition-transform duration-150 ${
                    sourcesOpen ? 'rotate-90' : ''
                  }`}
                >
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 3.5L10.5 8 6 12.5" />
                </svg>
                <span>Sources ({citations.length})</span>
              </button>

              {sourcesOpen && (
                <div className="mt-2 space-y-2">
                  {citations.map((c) => {
                    const n = Number(c.n)
                    return (
                      <CitationCard
                        key={`${c.n}-${c.chunk_id || c.filename}`}
                        domId={`msg-${message.id}-src-${n}`}
                        citation={c}
                        expanded={Boolean(expandedMap[n])}
                        highlighted={highlightedNum === n}
                        onToggle={() => toggleSource(n)}
                      />
                    )
                  })}
                </div>
              )}
            </div>
          )}

          <p className={`mt-1.5 text-[11px] ${mine ? 'text-blue-200' : 'text-[#9CA3AF]'}`}>
            {new Date(message.timestamp).toLocaleTimeString([], {
              hour: '2-digit',
              minute: '2-digit',
            })}
          </p>
        </div>
      </div>
    </div>
  )
}
