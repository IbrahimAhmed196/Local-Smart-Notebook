// One stored message in the Monochrome Black, White & Royal Blue workspace.
// Uses react-markdown + remark-gfm to render GFM tables, lists, bold text, and
// code blocks in both assistant bubbles and Sources cards, while preserving
// KaTeX math rendering, clickable inline [n] citations, and Artifact Cards.
import { Children, isValidElement, cloneElement, useMemo, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import katex from 'katex'
import 'katex/dist/katex.min.css'
import { getBaseUrl } from '../services/api.js'
import { displayFileName } from '../ui.js'

const CODE_SPLIT_RE = /(```[\s\S]*?```|`[^`\n]+`)/g
const MATH_TOKEN_RE = /\\\[([\s\S]*?)\\\]|\\\(([\s\S]*?)\\\)/g
const CITE_MARKER_RE = /\[(\d{1,2})\](?!\()/g
const TOKEN_SPLIT_RE = /(@@KATEX\d+@@|\[\d{1,2}\](?!\())/g
const KATEX_PLACEHOLDER_RE = /^@@KATEX(\d+)@@$/
const CITE_EXACT_RE = /^\[(\d{1,2})\]$/

const PIPE_ROW_RE = /^\s*\|.*\|\s*$/
const PIPE_SEP_RE = /^\s*\|(?:\s*:?-{2,}:?\s*\|)+\s*$/

const SOURCES_HEADING_ONLY_RE =
  /^\s*(?:#{1,6}\s*)?(?:\*\*|__)?(?:Sources?|References?)\s*:?(?:\*\*|__)?\s*:?\s*$/i
const SOURCES_INLINE_LINE_RE =
  /^\s*(?:#{1,6}\s*)?(?:\*\*|__)?(?:Sources?|References?)\s*:?(?:\*\*|__)?\s*:\s*(?:[-*•]\s*)?\[\d{1,2}\].*$/i
const ECHOED_PAREN_CITE_RE = /^\s*(?:[-*•]|\d+\.)?\s*\[\d{1,2}\]\s*\(.+\)\s*\.?\s*$/
const FILE_OR_LOC_HINT_RE =
  /\.(?:pdf|docx|txt|pptx|md|html|csv|xlsx)\b|\b(?:slide|page|p\.)\s*\d+/i

/**
 * Strips duplicate `Sources: [1] (filename.pdf, slide X, ...)` lines and echoed
 * `[1] (filename.pdf, ...)` blocks that local LLMs copy from RAG prompt headers,
 * while preserving any sections (like `**Summary:**`) that follow them.
 */
function stripEchoedSourceLines(rawContent, allCitations = []) {
  const raw = String(rawContent ?? '')
  if (!raw) return raw

  const knownFiles = (allCitations || [])
    .flatMap((c) => [c?.filename, displayFileName(c?.filename)])
    .filter(Boolean)
    .map((f) => String(f).toLowerCase())

  const isEchoedCitationEntry = (line, insideSourcesSection) => {
    const trimmed = line.trim()
    if (!trimmed) return false
    const low = trimmed.toLowerCase()
    const hasKnownFile = knownFiles.some((f) => f && low.includes(f))

    // Standalone `[1] (lecture 6 (1).pdf, slide 9, Time Estimation vs Scheduling)`
    if (ECHOED_PAREN_CITE_RE.test(trimmed) && (FILE_OR_LOC_HINT_RE.test(trimmed) || hasKnownFile)) {
      return true
    }

    // Inside an explicit `Sources:` / `**Sources:**` section, also drop `- [1] filename...` entries
    if (insideSourcesSection) {
      if (/^\s*(?:[-*•]|\d+\.)?\s*\[\d{1,2}\]\s+/.test(trimmed)) return true
      if (/^\s*(?:[-*•]|\d+\.)\s+/.test(trimmed) && (hasKnownFile || FILE_OR_LOC_HINT_RE.test(trimmed))) {
        return true
      }
    }
    return false
  }

  const lines = raw.split(/\r?\n/)
  const kept = []
  let inFence = false
  let inSourcesSection = false

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    if (/^\s*```/.test(line)) {
      inFence = !inFence
      inSourcesSection = false
      kept.push(line)
      continue
    }
    if (inFence) {
      kept.push(line)
      continue
    }

    // 1) Single-line `Sources: [1] (lecture 6 (1).pdf, slide 9, ...)`
    if (SOURCES_INLINE_LINE_RE.test(line)) {
      inSourcesSection = true
      continue
    }

    // 2) Standalone `Sources:` / `**Sources:**` / `References:` heading followed by source entries
    if (SOURCES_HEADING_ONLY_RE.test(line)) {
      let j = i + 1
      while (j < lines.length && lines[j].trim() === '') j++
      if (j >= lines.length || isEchoedCitationEntry(lines[j], true)) {
        inSourcesSection = true
        continue
      }
    }

    // 3) Echoed `[1] (filename, slide/page, section)` line (anywhere or under Sources:)
    if (isEchoedCitationEntry(line, inSourcesSection)) {
      continue
    }

    // Blank line inside a stripped Sources block: skip until normal prose (e.g. `**Summary:**`) resumes
    if (inSourcesSection && line.trim() === '') {
      continue
    }

    inSourcesSection = false
    kept.push(line)
  }

  return kept
    .join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

/**
 * Ensures GFM pipe tables parse reliably even when the LLM or Docling omits a
 * blank line before the table header row or indents pipe rows slightly.
 * Also extracts `\[ ... \]` and `\( ... \)` outside code spans into safe tokens
 * so `_`, `*`, or `|` inside LaTeX formulas never collide with Markdown syntax.
 */
function prepareMarkdown(rawText) {
  const raw = String(rawText ?? '')
  const mathItems = []

  // 1) Protect KaTeX expressions outside fenced/inline code spans
  const protectedSegs = raw.split(CODE_SPLIT_RE).map((seg, idx) => {
    if (idx % 2 === 1) return seg
    return seg.replace(MATH_TOKEN_RE, (_m, displayExpr, inlineExpr) => {
      const isDisplay = displayExpr !== undefined
      const expr = (isDisplay ? displayExpr : inlineExpr).trim()
      const id = mathItems.length
      mathItems.push({ expr, isDisplay })
      return isDisplay ? `\n\n@@KATEX${id}@@\n\n` : `@@KATEX${id}@@`
    })
  })

  // 2) Ensure pipe tables outside fenced code blocks have clean boundaries
  const lines = protectedSegs.join('').split(/\r?\n/)
  const normalized = []
  let inFence = false

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i]
    if (/^\s*```/.test(line)) {
      inFence = !inFence
      normalized.push(line)
      continue
    }
    if (inFence) {
      normalized.push(line)
      continue
    }

    const nextLine = i + 1 < lines.length ? lines[i + 1] : ''
    const isTableStart = PIPE_ROW_RE.test(line) && PIPE_SEP_RE.test(nextLine)
    if (isTableStart && normalized.length > 0) {
      const prev = normalized[normalized.length - 1]
      if (prev.trim() !== '' && !PIPE_ROW_RE.test(prev)) {
        normalized.push('')
      }
    }

    if (PIPE_ROW_RE.test(line)) {
      normalized.push(line.trim())
    } else {
      normalized.push(line)
    }
  }

  return { markdown: normalized.join('\n'), mathItems }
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
    <div
      onClick={(e) => e.stopPropagation()}
      className="my-2.5 overflow-hidden rounded-xl border border-[#262B38] bg-[#09090B]"
    >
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

function decorateString(text, mathItems, sourceByNum, onSelectSource) {
  if (!text) return text
  const hasKatex = mathItems.length > 0 && text.includes('@@KATEX')
  const hasCite = Boolean(sourceByNum && sourceByNum.size > 0 && text.includes('['))
  if (!hasKatex && !hasCite) return text

  const parts = text.split(TOKEN_SPLIT_RE)
  if (parts.length === 1) return text

  return parts.map((part, idx) => {
    if (!part) return null

    const km = hasKatex ? KATEX_PLACEHOLDER_RE.exec(part) : null
    if (km) {
      const item = mathItems[Number(km[1])]
      if (!item) return part
      const html = katex.renderToString(item.expr, {
        displayMode: item.isDisplay,
        throwOnError: false,
        strict: false,
      })
      return item.isDisplay ? (
        <span
          key={`k-${idx}`}
          className="block overflow-x-auto py-1"
          dangerouslySetInnerHTML={{ __html: html }}
        />
      ) : (
        <span key={`k-${idx}`} dangerouslySetInnerHTML={{ __html: html }} />
      )
    }

    const cm = hasCite ? CITE_EXACT_RE.exec(part) : null
    if (cm) {
      const num = Number(cm[1])
      const src = sourceByNum.get(num)
      if (!src) return part
      const tooltip = [
        displayFileName(src.filename),
        src.page != null ? `p. ${src.page}` : null,
        src.section || null,
      ]
        .filter(Boolean)
        .join(' · ')
      return (
        <button
          key={`c-${idx}`}
          type="button"
          onClick={(e) => {
            e.stopPropagation()
            onSelectSource?.(num)
          }}
          title={tooltip}
          className="mx-0.5 inline-flex items-center rounded bg-[#2563EB] px-1.5 py-0.5 align-baseline text-[11px] font-semibold leading-none text-white transition hover:bg-[#1D4ED8] cursor-pointer"
        >
          [{num}]
        </button>
      )
    }

    return part
  })
}

function decorateChildren(children, mathItems, sourceByNum, onSelectSource) {
  return Children.map(children, (child) => {
    if (typeof child === 'string') {
      return decorateString(child, mathItems, sourceByNum, onSelectSource)
    }
    if (isValidElement(child) && child.props && child.props.children && child.type !== 'code') {
      return cloneElement(child, {
        ...child.props,
        children: decorateChildren(child.props.children, mathItems, sourceByNum, onSelectSource),
      })
    }
    return child
  })
}

function MarkdownContent({
  content,
  sourceByNum = null,
  onSelectSource = null,
  isAnalysis = false,
  compact = false,
}) {
  const { markdown, mathItems } = useMemo(() => prepareMarkdown(content), [content])

  const components = useMemo(() => {
    const dec = (children) => decorateChildren(children, mathItems, sourceByNum, onSelectSource)
    const cellTextCls = compact ? 'text-xs px-2.5 py-1.5' : 'text-sm px-3 py-2'

    return {
      p: ({ children }) => (
        <p className={`${compact ? 'my-1' : 'my-2'} first:mt-0 last:mb-0 leading-relaxed`}>
          {dec(children)}
        </p>
      ),
      h1: ({ children }) => (
        <h1 className="mt-3 mb-1.5 first:mt-0 text-base font-bold text-white">
          {dec(children)}
        </h1>
      ),
      h2: ({ children }) => (
        <h2 className="mt-3 mb-1.5 first:mt-0 text-sm font-bold text-white">
          {dec(children)}
        </h2>
      ),
      h3: ({ children }) => (
        <h3 className="mt-2.5 mb-1 first:mt-0 text-sm font-semibold text-white">
          {dec(children)}
        </h3>
      ),
      h4: ({ children }) => (
        <h4 className="mt-2 mb-1 first:mt-0 text-xs font-semibold uppercase tracking-wide text-[#F4F4F5]">
          {dec(children)}
        </h4>
      ),
      ul: ({ children }) => (
        <ul className={`${compact ? 'my-1' : 'my-2'} list-disc pl-5 space-y-1`}>
          {children}
        </ul>
      ),
      ol: ({ children }) => (
        <ol className={`${compact ? 'my-1' : 'my-2'} list-decimal pl-5 space-y-1`}>
          {children}
        </ol>
      ),
      li: ({ children }) => <li className="leading-relaxed">{dec(children)}</li>,
      strong: ({ children }) => (
        <strong className="font-semibold text-white">{dec(children)}</strong>
      ),
      em: ({ children }) => <em className="italic text-[#E4E4E7]">{dec(children)}</em>,
      blockquote: ({ children }) => (
        <blockquote className="my-2 border-l-2 border-[#3B82F6] bg-[#111318]/80 pl-3 py-1 text-[#D4D4D8]">
          {dec(children)}
        </blockquote>
      ),
      hr: () => <hr className="my-3 border-[#262B38]" />,
      a: ({ href, children }) => (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          onClick={(e) => e.stopPropagation()}
          className="text-[#60A5FA] underline hover:text-white"
        >
          {dec(children)}
        </a>
      ),
      table: ({ children }) => (
        <div
          onClick={(e) => !compact && e.stopPropagation()}
          className={`custom-scroll overflow-x-auto border border-[#262B38] rounded-lg ${
            compact ? 'my-1.5' : 'my-3'
          } bg-[#0D1017]`}
        >
          <table className="min-w-full border-collapse text-left">{children}</table>
        </div>
      ),
      thead: ({ children }) => (
        <thead className="bg-[#1A2030] text-white font-semibold text-left border-b border-[#2E364A]">
          {children}
        </thead>
      ),
      tbody: ({ children }) => <tbody className="bg-[#0D1017]">{children}</tbody>,
      tr: ({ children }) => (
        <tr className="hover:bg-[#1E2433]/60 transition-colors">{children}</tr>
      ),
      th: ({ children }) => (
        <th
          className={`${cellTextCls} font-semibold text-white border-b border-[#2E364A] whitespace-nowrap align-top`}
        >
          {dec(children)}
        </th>
      ),
      td: ({ children }) => (
        <td
          className={`${cellTextCls} text-[#E4E4E7] border-b border-[#1F2430] align-top break-words`}
        >
          {dec(children)}
        </td>
      ),
      pre: ({ children }) => <>{children}</>,
      code: ({ className, children }) => {
        const rawCode = String(children ?? '').replace(/\n$/, '')
        const langMatch = /language-([a-zA-Z0-9_-]+)/.exec(className || '')
        const isBlock = Boolean(langMatch) || rawCode.includes('\n')

        if (isBlock) {
          return (
            <CodeFenceBlock
              lang={langMatch ? langMatch[1] : ''}
              code={rawCode}
              collapsible={isAnalysis}
            />
          )
        }

        return (
          <code className="rounded-md border border-[#262B38] bg-[#09090B] px-1.5 py-0.5 font-mono text-xs text-[#60A5FA]">
            {rawCode}
          </code>
        )
      },
    }
  }, [mathItems, sourceByNum, onSelectSource, isAnalysis, compact])

  return (
    <div className="markdown-body break-words">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {markdown}
      </ReactMarkdown>
    </div>
  )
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
  const subtitle = [
    citation.page != null ? `Page ${citation.page}` : null,
    citation.section || null,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <div id={domId}>
      <div
        role="button"
        tabIndex={0}
        onClick={onToggle}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            onToggle()
          }
        }}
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
              {displayFileName(citation.filename)}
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
            <div className="mt-2.5 rounded-lg border-l-2 border-[#3B82F6] bg-[#111318] px-3 py-2 text-xs text-[#F4F4F5] leading-relaxed">
              <MarkdownContent content={fullText} compact />
            </div>
          ) : (
            <div className="relative mt-2 max-h-24 overflow-hidden rounded-lg border-l-2 border-[#262B38] bg-[#111318]/70 px-2.5 py-1.5 text-xs text-[#9CA3AF] leading-relaxed">
              <MarkdownContent content={fullText} compact />
              {fullText.length > 140 && (
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-x-0 bottom-0 h-6 bg-gradient-to-t from-[#111318] to-transparent"
                />
              )}
            </div>
          ))}
      </div>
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

  const displayContent = useMemo(
    () => (mine ? message.content : stripEchoedSourceLines(message.content, allCitations)),
    [mine, message.content, allCitations]
  )

  const copyContent = async () => {
    try {
      await navigator.clipboard.writeText(displayContent || '')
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
                  {displayFileName(sourceFilename)}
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

          {mine ? (
            <div className="whitespace-pre-wrap break-words leading-relaxed">
              {message.content}
            </div>
          ) : (
            <MarkdownContent
              content={displayContent}
              sourceByNum={sourceByNum}
              onSelectSource={jumpToSource}
              isAnalysis={message.feature === 'analysis'}
            />
          )}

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
