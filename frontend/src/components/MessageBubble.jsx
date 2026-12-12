// Renders user and assistant messages in the Local Smart Notebook workspace.
// Uses react-markdown + remark-gfm for rich Markdown & tables in both assistant
// responses and RAG source excerpts, while preserving KaTeX math rendering,
// clickable inline [n] citations, echoed-source cleanup, and Studio Artifact Cards.
import { Children, isValidElement, cloneElement, useCallback, useMemo, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import katex from 'katex'
import 'katex/dist/katex.min.css'
import { getBaseUrl } from '../services/api.js'
import {
  ARTIFACT_THEME,
  displayFileName,
  extractInfographicTitleFromContent,
  extractMarkdownTableAsCsv,
  extractPresentationTitleFromContent,
  resolveAnalysisGeneratedTitle,
} from '../ui.js'
import PresentationCard, { getCachedDeckTitle } from './PresentationCard.jsx'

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

const LANG_LABELS = {
  py: 'Python',
  python: 'Python',
  js: 'JavaScript',
  javascript: 'JavaScript',
  jsx: 'JSX',
  ts: 'TypeScript',
  typescript: 'TypeScript',
  tsx: 'TSX',
  sql: 'SQL',
  json: 'JSON',
  bash: 'Bash',
  sh: 'Shell',
  shell: 'Shell',
  powershell: 'PowerShell',
  ps1: 'PowerShell',
  html: 'HTML',
  css: 'CSS',
  csv: 'CSV',
  yaml: 'YAML',
  yml: 'YAML',
  md: 'Markdown',
  markdown: 'Markdown',
  xml: 'XML',
  java: 'Java',
  c: 'C',
  cpp: 'C++',
  csharp: 'C#',
  cs: 'C#',
  go: 'Go',
  rust: 'Rust',
  rs: 'Rust',
}

function formatCodeLang(lang) {
  const clean = String(lang || '').trim().toLowerCase()
  if (!clean) return 'Code'
  return LANG_LABELS[clean] || clean.toUpperCase()
}

function hasMarkdownTable(rawText) {
  if (!rawText || !rawText.includes('|')) return false
  const lines = String(rawText).split(/\r?\n/)
  let inFence = false
  for (let i = 0; i < lines.length - 1; i++) {
    const line = lines[i]
    if (/^\s*```/.test(line)) {
      inFence = !inFence
      continue
    }
    if (inFence) continue
    if (PIPE_ROW_RE.test(line) && PIPE_SEP_RE.test(lines[i + 1])) {
      return true
    }
  }
  return false
}

function isLongMarkdownResponse(rawText) {
  const text = String(rawText ?? '').trim()
  if (!text) return false
  if (text.length >= 750) return true
  const nonEmptyBlocks = text.split(/\n\s*\n/).filter((b) => b.trim().length > 0)
  if (nonEmptyBlocks.length >= 4) return true
  const headings = (text.match(/^\s*#{1,4}\s+/gm) || []).length
  const listItems = (text.match(/^\s*(?:[-*•]|\d+\.)\s+/gm) || []).length
  return headings >= 2 || listItems >= 6
}

function extractPlainText(node) {
  if (node == null || typeof node === 'boolean') return ''
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (Array.isArray(node)) return node.map(extractPlainText).join('')
  if (isValidElement(node) && node.props) return extractPlainText(node.props.children)
  return ''
}

const NUMERIC_CELL_RE = /^[+-]?[$€£¥]?\s*\d[\d,.\s]*%?$/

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

    if (ECHOED_PAREN_CITE_RE.test(trimmed) && (FILE_OR_LOC_HINT_RE.test(trimmed) || hasKnownFile)) {
      return true
    }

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

    if (SOURCES_INLINE_LINE_RE.test(line)) {
      inSourcesSection = true
      continue
    }

    if (SOURCES_HEADING_ONLY_RE.test(line)) {
      let j = i + 1
      while (j < lines.length && lines[j].trim() === '') j++
      if (j >= lines.length || isEchoedCitationEntry(lines[j], true)) {
        inSourcesSection = true
        continue
      }
    }

    if (isEchoedCitationEntry(line, inSourcesSection)) {
      continue
    }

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
 * Ensures GFM pipe tables parse reliably and extracts KaTeX `\[ ... \]` and
 * `\( ... \)` outside code spans into safe tokens before Markdown parsing.
 */
function prepareMarkdown(rawText) {
  const raw = String(rawText ?? '')
  const mathItems = []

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

function CopyFeedbackIcon({ copied }) {
  if (copied) {
    return (
      <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.9" className="h-3.5 w-3.5 text-emerald-400">
        <path strokeLinecap="round" strokeLinejoin="round" d="m3.25 8.5 3 3 6.5-6.75" />
      </svg>
    )
  }
  return (
    <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
      <rect x="5.25" y="5.25" width="7.5" height="8" rx="1.5" />
      <path strokeLinecap="round" strokeLinejoin="round" d="M3.25 10.75v-6.5a1.5 1.5 0 0 1 1.5-1.5h5.5" />
    </svg>
  )
}

function CodeFenceBlock({ lang, code, collapsible }) {
  const [open, setOpen] = useState(!collapsible)
  const [copiedCode, setCopiedCode] = useState(false)

  const lineCount = useMemo(() => {
    if (!code) return 0
    return String(code).split(/\r?\n/).length
  }, [code])

  const langLabel = collapsible
    ? `Generated Python (${lang || 'pandas'})`
    : formatCodeLang(lang)

  const copyCode = async (e) => {
    e.stopPropagation()
    try {
      await navigator.clipboard.writeText(code)
      setCopiedCode(true)
      setTimeout(() => setCopiedCode(false), 1600)
    } catch {
      // ignore clipboard errors
    }
  }

  return (
    <div
      onClick={(e) => e.stopPropagation()}
      className="my-3.5 overflow-hidden rounded-xl border border-[#263449] bg-[#070B11] shadow-inner shadow-black/35"
    >
      <div
        onClick={() => collapsible && setOpen((v) => !v)}
        className={`flex items-center justify-between gap-2 border-b border-[#263449]/85 bg-[#0F1623] px-3.5 py-2 text-[11px] transition-colors duration-150 ${
          collapsible ? 'cursor-pointer select-none hover:bg-[#162032]' : ''
        }`}
      >
        <div className="flex min-w-0 items-center gap-2">
          {collapsible ? (
            <svg
              aria-hidden="true"
              viewBox="0 0 16 16"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              className={`h-3.5 w-3.5 shrink-0 text-[#60A5FA] transition-transform duration-150 ${
                open ? 'rotate-90' : ''
              }`}
            >
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 3.75 10.25 8 6 12.25" />
            </svg>
          ) : (
            <svg
              aria-hidden="true"
              viewBox="0 0 16 16"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              className="h-3.5 w-3.5 shrink-0 text-[#60A5FA]"
            >
              <path strokeLinecap="round" strokeLinejoin="round" d="m5.25 5-3 3 3 3m5.5-6 3 3-3 3" />
            </svg>
          )}
          <span className="truncate font-mono text-[11.5px] font-medium text-[#CBD5E1]">
            {langLabel}
          </span>
          {lineCount > 1 && (
            <span className="rounded bg-[#1B2432] px-1.5 py-0.2 font-mono text-[10px] text-[#94A3B8] tabular-nums">
              {lineCount} lines
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={copyCode}
          title="Copy code to clipboard"
          aria-label="Copy code to clipboard"
          className={`inline-flex shrink-0 items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-medium transition duration-150 cursor-pointer ${
            copiedCode
              ? 'border-emerald-500/35 bg-emerald-500/12 text-emerald-300'
              : 'border-[#263449] bg-[#162032] text-[#CBD5E1] hover:border-[#3B82F6]/60 hover:bg-[#1B2432] hover:text-white'
          }`}
        >
          <CopyFeedbackIcon copied={copiedCode} />
          <span>{copiedCode ? 'Copied' : 'Copy'}</span>
        </button>
      </div>

      {open && (
        <pre
          className={`custom-scroll w-full overflow-x-auto px-4 py-3.5 font-mono text-[12.5px] leading-[1.65] text-[#E2E8F0] ${
            collapsible ? 'max-h-80 overflow-y-auto' : ''
          }`}
        >
          <code className="block min-w-max font-mono whitespace-pre">{code}</code>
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
          className="block overflow-x-auto py-1.5"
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
        src.page != null ? `Page ${src.page}` : null,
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
          className="mx-0.5 inline-flex items-center rounded-md border border-[#3B82F6]/45 bg-[#3B82F6]/18 px-1.5 py-0.5 align-baseline font-mono text-[11px] font-semibold leading-none text-[#93C5FD] transition duration-150 hover:bg-[#3B82F6] hover:text-white cursor-pointer"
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
    const cellTextCls = compact ? 'text-xs px-3 py-2' : 'text-[13px] px-4 py-2.5'

    return {
      p: ({ children }) => (
        <p
          className={`${
            compact
              ? 'my-1.5 text-xs leading-[1.65]'
              : 'my-3 max-w-[90ch] text-[14px] leading-[1.75]'
          } first:mt-0 last:mb-0 text-[#E2E8F0]/95`}
        >
          {dec(children)}
        </p>
      ),
      h1: ({ children }) => (
        <h1 className="mt-5 mb-2.5 first:mt-0 border-b border-[#263449]/60 pb-1.5 text-[17px] font-semibold tracking-tight text-white">
          {dec(children)}
        </h1>
      ),
      h2: ({ children }) => (
        <h2 className="mt-4.5 mb-2 first:mt-0 text-[15.5px] font-semibold tracking-tight text-[#F8FAFC]">
          {dec(children)}
        </h2>
      ),
      h3: ({ children }) => (
        <h3 className="mt-3.5 mb-1.5 first:mt-0 text-[14px] font-semibold text-[#E2E8F0]">
          {dec(children)}
        </h3>
      ),
      h4: ({ children }) => (
        <h4 className="mt-3 mb-1 first:mt-0 text-[12px] font-semibold uppercase tracking-wider text-[#94A3B8]">
          {dec(children)}
        </h4>
      ),
      ul: ({ children }) => (
        <ul
          className={`${
            compact
              ? 'my-1.5 space-y-1 pl-4.5'
              : 'my-3 max-w-[90ch] space-y-1.5 pl-5.5 [&_ul]:my-1.5 [&_ol]:my-1.5'
          } list-disc marker:text-[#60A5FA]`}
        >
          {children}
        </ul>
      ),
      ol: ({ children }) => (
        <ol
          className={`${
            compact
              ? 'my-1.5 space-y-1 pl-4.5'
              : 'my-3 max-w-[90ch] space-y-1.5 pl-5.5 [&_ul]:my-1.5 [&_ol]:my-1.5'
          } list-decimal marker:font-semibold marker:text-[#94A3B8]`}
        >
          {children}
        </ol>
      ),
      li: ({ children }) => (
        <li
          className={
            compact
              ? 'pl-0.5 text-xs leading-[1.62] text-[#E2E8F0]/90'
              : 'pl-0.5 text-[14px] leading-[1.72] text-[#E2E8F0]/95'
          }
        >
          {dec(children)}
        </li>
      ),
      strong: ({ children }) => (
        <strong className="font-semibold text-white">{dec(children)}</strong>
      ),
      em: ({ children }) => <em className="italic text-[#E2E8F0]">{dec(children)}</em>,
      blockquote: ({ children }) => (
        <blockquote className="my-3 max-w-[90ch] rounded-r-xl border-l-[3px] border-[#3B82F6] bg-[#0F172A]/85 pl-4 pr-3.5 py-2 text-[#CBD5E1]">
          {dec(children)}
        </blockquote>
      ),
      hr: () => <hr className="my-4 border-[#263449]/80" />,
      a: ({ href, children }) => (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          onClick={(e) => e.stopPropagation()}
          className="font-medium text-[#60A5FA] underline decoration-[#3B82F6]/50 decoration-1 underline-offset-[3px] transition-colors duration-150 hover:text-[#93C5FD] hover:decoration-[#93C5FD]"
        >
          {dec(children)}
        </a>
      ),
      table: ({ children }) => (
        <div
          onClick={(e) => !compact && e.stopPropagation()}
          className={`custom-scroll w-full overflow-x-auto rounded-xl border border-[#263449] ${
            compact ? 'my-2' : 'my-4'
          } bg-[#0B101B] shadow-xs`}
        >
          <table className="w-full table-auto border-collapse text-left">{children}</table>
        </div>
      ),
      thead: ({ children }) => (
        <thead className="border-b border-[#2E3E58] bg-[#0F172A] text-left font-semibold text-[#F1F5F9]">
          {children}
        </thead>
      ),
      tbody: ({ children }) => (
        <tbody className="divide-y divide-[#263449]/55">{children}</tbody>
      ),
      tr: ({ children }) => (
        <tr className="even:bg-[#111827]/35 hover:bg-[#1E293B]/65 transition-colors duration-150">
          {children}
        </tr>
      ),
      th: ({ style, align, children }) => {
        const textAlign = style?.textAlign || align || undefined
        return (
          <th
            style={textAlign ? { textAlign } : undefined}
            className={`${cellTextCls} border-b border-[#2E3E58] font-semibold tracking-wide text-[#F1F5F9] whitespace-nowrap align-top`}
          >
            {dec(children)}
          </th>
        )
      },
      td: ({ style, align, children }) => {
        const plain = extractPlainText(children).trim()
        const len = plain.length
        const isNumeric = len > 0 && len <= 18 && NUMERIC_CELL_RE.test(plain)
        const textAlign = style?.textAlign || align || undefined

        const widthCls =
          len === 0
            ? ''
            : len <= 7 || isNumeric
              ? 'whitespace-nowrap'
              : len <= 28
                ? compact
                  ? 'min-w-[6.5rem]'
                  : 'min-w-[8.5rem]'
                : compact
                  ? 'min-w-[10.5rem]'
                  : 'min-w-[13rem] sm:min-w-[15rem]'

        return (
          <td
            style={textAlign ? { textAlign } : undefined}
            className={`${cellTextCls} ${widthCls} ${
              isNumeric ? 'tabular-nums' : ''
            } text-[#E2E8F0]/95 align-top leading-relaxed break-normal [overflow-wrap:break-word] first:font-medium first:text-white`}
          >
            {dec(children)}
          </td>
        )
      },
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
          <code className="rounded-md border border-[#2E3E58]/80 bg-[#0B111D] px-1.5 py-0.5 font-mono text-[0.86em] font-medium text-[#93C5FD] break-words">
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
      className="h-3.5 w-3.5 shrink-0 text-[#94A3B8]"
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

function StudioFeatureIcon({ feature }) {
  if (feature === 'infographic') {
    return (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-4 w-4">
        <rect x="3" y="3.5" width="14" height="13" rx="2.25" />
        <circle cx="7.5" cy="8" r="1.4" />
        <path strokeLinecap="round" strokeLinejoin="round" d="m4.5 14 3.5-3.25 2.75 2.5 2.5-2.25 2.25 3" />
      </svg>
    )
  }
  if (feature === 'presentation') {
    return (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-4 w-4">
        <rect x="3" y="3.5" width="14" height="10" rx="1.75" />
        <path strokeLinecap="round" strokeLinejoin="round" d="M10 13.5v3M7 16.5h6M6.75 9.5V8M10 9.5V6.75M13.25 9.5v-2" />
      </svg>
    )
  }
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-4 w-4">
      <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 15.75h12.5M5.5 13l3-3.25 2.5 2.25 3.75-4.75" />
    </svg>
  )
}

function parseSimilarityPct(score) {
  if (score == null || Number.isNaN(Number(score))) return null
  const num = Number(score)
  if (num > 0 && num <= 1) return Math.round(num * 100)
  if (num > 1 && num <= 100) return Math.round(num)
  return null
}

function CitationCard({ citation, domId, expanded, highlighted, onToggle }) {
  const fullText = (citation.text || '').trim()
  const simPct = parseSimilarityPct(citation.score ?? citation.similarity)
  const snippetHasTable = useMemo(() => hasMarkdownTable(fullText), [fullText])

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
        className={`group block w-full rounded-xl border p-3 text-left transition-all duration-150 cursor-pointer ${
          highlighted
            ? 'border-[#3B82F6] bg-[#3B82F6]/12 ring-1 ring-[#3B82F6]/35'
            : expanded
              ? 'border-[#3B82F6]/45 bg-[#0F1623]'
              : 'border-[#263449]/90 bg-[#0F1623]/80 hover:border-[#3B82F6]/45 hover:bg-[#0F1623]'
        }`}
      >
        {/* Source Card Header */}
        <div className="flex items-center justify-between gap-3">
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
            <span className="inline-flex h-5.5 min-w-6 shrink-0 items-center justify-center rounded-md border border-[#3B82F6]/45 bg-[#3B82F6]/15 px-1.5 font-mono text-[11px] font-semibold leading-none text-[#93C5FD]">
              [{citation.n}]
            </span>

            <span className="flex min-w-0 items-center gap-1.5">
              <FileIcon />
              <span
                title={citation.filename}
                className="truncate text-[12.5px] font-semibold text-[#E2E8F0]"
              >
                {displayFileName(citation.filename)}
              </span>
            </span>

            {citation.page != null && (
              <span className="inline-flex shrink-0 items-center rounded-md border border-[#263449] bg-[#1B2432] px-2 py-0.5 text-[10.5px] font-medium tabular-nums text-[#CBD5E1]">
                Page {citation.page}
              </span>
            )}

            {citation.section && (
              <span
                title={citation.section}
                className="max-w-[240px] sm:max-w-md truncate rounded-md border border-[#263449]/60 bg-[#1B2432]/55 px-2 py-0.5 text-[10.5px] text-[#94A3B8]"
              >
                {citation.section}
              </span>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {simPct != null && (
              <span
                title="Retrieval similarity score (indicates semantic closeness, not guaranteed accuracy)"
                className="inline-flex items-center gap-1.5 rounded-md border border-[#263449] bg-[#090D14]/90 px-2 py-0.5 text-[10.5px] font-medium tabular-nums text-[#94A3B8]"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-[#60A5FA]/80" />
                <span>{simPct}% match</span>
              </span>
            )}

            <span
              aria-hidden="true"
              title={expanded ? 'Collapse excerpt' : 'Expand excerpt'}
              className={`inline-flex h-6 w-6 items-center justify-center rounded-md border transition-colors duration-150 ${
                expanded
                  ? 'border-[#3B82F6]/40 bg-[#3B82F6]/15 text-[#93C5FD]'
                  : 'border-transparent bg-[#1B2432]/70 text-[#94A3B8] group-hover:border-[#263449] group-hover:text-white'
              }`}
            >
              <svg
                viewBox="0 0 16 16"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                className={`h-3.5 w-3.5 transition-transform duration-150 ${
                  expanded ? 'rotate-180' : ''
                }`}
              >
                <path strokeLinecap="round" strokeLinejoin="round" d="m4.25 6.25 3.75 3.75 3.75-3.75" />
              </svg>
            </span>
          </div>
        </div>

        {/* Matching Excerpt Container */}
        {fullText &&
          (expanded ? (
            <div className="mt-2.5 w-full overflow-hidden rounded-lg border border-[#263449] border-l-[3px] border-l-[#3B82F6] bg-[#080C14] px-4 py-3 text-xs text-[#E2E8F0] shadow-inner shadow-black/25">
              <MarkdownContent content={fullText} compact />
            </div>
          ) : (
            <div
              className={`relative mt-2.5 w-full overflow-hidden rounded-lg border border-[#263449]/60 bg-[#080C14]/75 px-3.5 py-2 text-xs text-[#94A3B8] ${
                snippetHasTable ? 'max-h-24' : 'max-h-18'
              }`}
            >
              <MarkdownContent content={fullText} compact />
              {fullText.length > 120 && (
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-x-0 bottom-0 h-6 bg-gradient-to-t from-[#080C14] to-transparent"
                />
              )}
            </div>
          ))}
      </div>
    </div>
  )
}

const ARTIFACT_META = {
  infographic: { label: 'Infographic' },
  presentation: { label: 'Presentation' },
  analysis: { label: 'Data Analysis' },
}

export default function MessageBubble({
  message,
  onDownloadPresentation,
  rightSidebarOpen = true,
}) {
  const mine = message.sender === 'user'
  const [copied, setCopied] = useState(false)

  const rawImageUrl = message.image_url || message.imageUrl || null
  const imageUrl =
    rawImageUrl && rawImageUrl.startsWith('/') && !rawImageUrl.startsWith('//')
      ? `${getBaseUrl()}${rawImageUrl}`
      : rawImageUrl

  const isArtifact = !mine && Boolean(message.feature && ARTIFACT_META[message.feature])
  const artifactInfo = isArtifact ? ARTIFACT_META[message.feature] : null
  const artifactTheme = isArtifact ? ARTIFACT_THEME[message.feature] || null : null
  const presentationId = useMemo(() => {
    if (message.presentation?.id != null) return Number(message.presentation.id)
    if (message.presentationId != null) return Number(message.presentationId)
    const match = /^presentation:(\d+)$/i.exec(String(message.artifact_path || ''))
    return match ? Number(match[1]) : null
  }, [message.presentation?.id, message.presentationId, message.artifact_path])
  const isPresentationCard =
    !mine &&
    message.feature === 'presentation' &&
    Boolean(message.presentation || presentationId != null)

  const [resolvedPresMeta, setResolvedPresMeta] = useState(() => ({
    presentation: null,
    title: getCachedDeckTitle(presentationId, message.presentation?.updated_at),
  }))

  const handlePresMetaResolved = useCallback((meta) => {
    setResolvedPresMeta((prev) => {
      const nextPres = meta?.presentation || prev.presentation
      const nextTitle = meta?.title || prev.title
      if (prev.presentation === nextPres && prev.title === nextTitle) return prev
      return { presentation: nextPres, title: nextTitle }
    })
  }, [])

  const effectivePresentation = message.presentation || resolvedPresMeta.presentation
  const parsedAnalysisFile =
    message.feature === 'analysis'
      ? /^Analysis of \*\*(.+?)\*\*/.exec(String(message.content || ''))?.[1] || null
      : null
  const sourceFilename =
    message.source_filename ||
    (Array.isArray(message.sources) && message.sources[0]) ||
    parsedAnalysisFile ||
    null

  const artifactHeaderTitle = useMemo(() => {
    if (!isArtifact) return null

    if (message.feature === 'presentation') {
      return (
        resolvedPresMeta.title ||
        getCachedDeckTitle(presentationId, effectivePresentation?.updated_at) ||
        message.generatedTitle ||
        extractPresentationTitleFromContent(message.content) ||
        effectivePresentation?.title?.trim() ||
        null
      )
    }

    if (message.feature === 'infographic') {
      return (
        message.generatedTitle ||
        extractInfographicTitleFromContent(message.content) ||
        (sourceFilename ? displayFileName(sourceFilename) : null)
      )
    }

    if (message.feature === 'analysis') {
      return (
        message.generatedTitle ||
        resolveAnalysisGeneratedTitle(
          message,
          '',
          sourceFilename ? displayFileName(sourceFilename) : ''
        )
      )
    }

    return null
  }, [
    isArtifact,
    message,
    resolvedPresMeta.title,
    presentationId,
    effectivePresentation?.updated_at,
    effectivePresentation?.title,
    sourceFilename,
  ])

  const analysisCsvData = useMemo(
    () => (isArtifact && message.feature === 'analysis' ? extractMarkdownTableAsCsv(message.content) : null),
    [isArtifact, message.feature, message.content]
  )

  const downloadAnalysisCsv = useCallback(() => {
    if (!analysisCsvData) return
    const base = String(message.downloadName || artifactHeaderTitle || 'analysis-table')
      .replace(/\.(png|csv|xlsx)$/i, '')
      .replace(/[^a-zA-Z0-9._-]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 72) || 'analysis-table'
    const blob = new Blob([analysisCsvData], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${base}.csv`
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }, [analysisCsvData, message.downloadName, artifactHeaderTitle])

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

  const allSourcesExpanded =
    citations.length > 1 && citations.every((c) => Boolean(expandedMap[Number(c.n)]))

  const toggleAllSourcesExpanded = () => {
    if (allSourcesExpanded) {
      setExpandedMap({})
    } else {
      const next = {}
      citations.forEach((c) => {
        next[Number(c.n)] = true
      })
      setExpandedMap(next)
    }
  }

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

  const layoutKind = useMemo(() => {
    if (mine) return 'user'
    const hasTable = hasMarkdownTable(displayContent)
    const hasCodeFence = /```/.test(String(displayContent || ''))
    const hasOpenSourceTable =
      sourcesOpen && citations.some((c) => hasMarkdownTable(c?.text || ''))

    if (isArtifact || hasTable || hasCodeFence || hasOpenSourceTable || Boolean(imageUrl)) {
      return 'wide'
    }
    if (sourcesOpen || isLongMarkdownResponse(displayContent)) {
      return 'long'
    }
    return 'normal'
  }, [mine, displayContent, sourcesOpen, citations, isArtifact, imageUrl])

  const rowWidthCls =
    layoutKind === 'wide'
      ? rightSidebarOpen
        ? 'max-w-[1040px] xl:max-w-[1120px] 2xl:max-w-[1180px]'
        : 'max-w-[1120px] xl:max-w-[1220px] 2xl:max-w-[1280px]'
      : rightSidebarOpen
        ? 'max-w-[920px] xl:max-w-[960px]'
        : 'max-w-[980px] xl:max-w-[1040px]'

  const bubbleSizeCls =
    layoutKind === 'user'
      ? 'w-fit max-w-[88%] sm:max-w-[76%] lg:max-w-[660px]'
      : layoutKind === 'wide' || layoutKind === 'long'
        ? 'w-full'
        : 'w-fit max-w-full lg:max-w-[850px]'

  const timeFormatted = useMemo(
    () =>
      new Date(message.timestamp).toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
      }),
    [message.timestamp]
  )

  const copyContent = async () => {
    try {
      await navigator.clipboard.writeText(displayContent || '')
      setCopied(true)
      setTimeout(() => setCopied(false), 1600)
    } catch {
      // ignore clipboard errors
    }
  }

  // ---- User Message Presentation ----
  if (mine) {
    return (
      <div
        id={`chat-msg-${message.id}`}
        className={`mx-auto flex w-full flex-col items-end transition-[max-width] duration-200 ease-out ${rowWidthCls}`}
      >
        <div
          className={`min-w-0 ${bubbleSizeCls} rounded-2xl rounded-br-sm border border-[#60A5FA]/25 bg-gradient-to-br from-[#3B82F6] to-[#2563EB] px-4 py-2.5 text-sm text-white shadow-sm shadow-black/25`}
        >
          {message.feature && message.feature !== 'chat' && ARTIFACT_META[message.feature] && (
            <div className="mb-1.5 inline-flex items-center gap-1.5 rounded-md bg-white/15 px-2 py-0.5 text-[11px] font-medium text-white">
              <StudioFeatureIcon feature={message.feature} />
              <span>{ARTIFACT_META[message.feature].label}</span>
            </div>
          )}

          <div className="whitespace-pre-wrap break-words leading-relaxed">
            {message.content}
          </div>
        </div>

        <span className="mt-1 pr-1 text-[10.5px] tabular-nums text-[#94A3B8]/75 select-none">
          {timeFormatted}
        </span>
      </div>
    )
  }

  // ---- Assistant Message Presentation ----
  return (
    <div
      id={`chat-msg-${message.id}`}
      className={`mx-auto flex w-full justify-start transition-[max-width] duration-200 ease-out ${rowWidthCls}`}
    >
      <div
        className={`group/msg min-w-0 ${bubbleSizeCls} rounded-2xl rounded-bl-sm border border-[#263449] bg-[#1B2432] text-sm text-[#E2E8F0] overflow-hidden shadow-sm shadow-black/25 transition-[max-width,background-color,border-color] duration-200 ${
          artifactTheme ? artifactTheme.cardBorderLeft : ''
        }`}
      >
        {/* Studio Artifact Header Toolbar (Presentation / Infographic / Data Analysis) */}
        {isArtifact && artifactInfo && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#263449] bg-[#111827]/90 px-4 sm:px-5 py-2.5">
            <div className="flex min-w-0 flex-1 items-center gap-2 text-xs">
              <span
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-md border px-2 py-0.5 font-semibold ${
                  artifactTheme?.headerBadge || 'border-[#3B82F6]/45 bg-[#2563EB]/15 text-[#93C5FD]'
                }`}
              >
                <StudioFeatureIcon feature={message.feature} />
                <span>{artifactTheme?.label || artifactInfo.label}</span>
              </span>

              {artifactHeaderTitle && (
                <span
                  title={artifactHeaderTitle}
                  className="min-w-0 truncate text-[13px] font-semibold text-[#E2E8F0]"
                >
                  {artifactHeaderTitle}
                </span>
              )}

              {sourceFilename &&
                displayFileName(sourceFilename).toLowerCase() !==
                  String(artifactHeaderTitle || '').toLowerCase() && (
                  <span
                    title={sourceFilename}
                    className="hidden sm:inline-flex max-w-[180px] shrink-0 truncate rounded-md border border-[#263449] bg-[#090D14] px-2 py-0.5 text-[11px] text-[#94A3B8]"
                  >
                    {displayFileName(sourceFilename)}
                  </span>
                )}
            </div>

            <div className="flex shrink-0 items-center gap-1.5 text-xs">
              {displayContent && !isPresentationCard && (
                <button
                  type="button"
                  onClick={copyContent}
                  title="Copy response"
                  aria-label="Copy response"
                  className={`inline-flex h-7 items-center gap-1.5 rounded-lg border px-2.5 text-[11px] font-medium transition duration-150 cursor-pointer ${
                    copied
                      ? 'border-emerald-500/35 bg-emerald-500/12 text-emerald-300'
                      : 'border-[#263449] bg-[#1B2432] text-[#E2E8F0] hover:border-[#3B82F6] hover:text-white'
                  }`}
                >
                  <CopyFeedbackIcon copied={copied} />
                  <span>{copied ? 'Copied' : 'Copy'}</span>
                </button>
              )}

              {analysisCsvData && (
                <button
                  type="button"
                  onClick={downloadAnalysisCsv}
                  title="Export summary table (.csv)"
                  aria-label="Export summary table as CSV"
                  className={`inline-flex h-7 items-center gap-1 rounded-lg px-2.5 text-[11px] font-medium transition duration-150 cursor-pointer ${
                    artifactTheme?.primaryBtn || 'bg-[#059669] hover:bg-[#047857] text-white'
                  }`}
                >
                  <svg aria-hidden="true" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-3 w-3">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M7 2.25v6.5m0 0-2.25-2.25M7 8.75l2.25-2.25M2.75 11.5h8.5" />
                  </svg>
                  <span>.csv</span>
                </button>
              )}

              {imageUrl && (
                <>
                  <a
                    href={imageUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    title="Open full image in new tab"
                    aria-label="Open full image in new tab"
                    className="inline-flex h-7 w-7 items-center justify-center rounded-lg border border-[#263449] bg-[#1B2432] text-[#94A3B8] hover:border-[#3B82F6] hover:text-white transition duration-150"
                  >
                    <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
                      <path strokeLinecap="round" strokeLinejoin="round" d="M6.25 3.25H3.75a1 1 0 0 0-1 1v8a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1v-2.5M9.5 2.75h3.75V6.5M13 3 7.5 8.5" />
                    </svg>
                  </a>

                  <a
                    href={imageUrl}
                    download={
                      message.downloadName ||
                      (message.feature === 'analysis' ? 'analysis-chart.png' : 'infographic.png')
                    }
                    target="_blank"
                    rel="noopener noreferrer"
                    title="Download PNG image"
                    className={`inline-flex h-7 items-center gap-1 rounded-lg px-2.5 text-[11px] font-medium transition duration-150 ${
                      artifactTheme?.primaryBtn || 'bg-[#3B82F6] hover:bg-[#2563EB] text-white'
                    }`}
                  >
                    <svg aria-hidden="true" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-3 w-3">
                      <path strokeLinecap="round" strokeLinejoin="round" d="M7 2.25v6.5m0 0-2.25-2.25M7 8.75l2.25-2.25M2.75 11.5h8.5" />
                    </svg>
                    <span>.png</span>
                  </a>
                </>
              )}

              {effectivePresentation && effectivePresentation.status === 'COMPLETED' && (
                <button
                  type="button"
                  onClick={() =>
                    onDownloadPresentation?.({
                      ...effectivePresentation,
                      title: artifactHeaderTitle || effectivePresentation.title,
                    })
                  }
                  title="Download PowerPoint (.pptx)"
                  className={`inline-flex h-7 items-center gap-1 rounded-lg px-2.5 text-[11px] font-medium transition duration-150 cursor-pointer ${
                    artifactTheme?.primaryBtn || 'bg-[#2563EB] hover:bg-[#1D4ED8] text-white'
                  }`}
                >
                  <svg aria-hidden="true" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-3 w-3">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M7 2.25v6.5m0 0-2.25-2.25M7 8.75l2.25-2.25M2.75 11.5h8.5" />
                  </svg>
                  <span>.pptx</span>
                </button>
              )}
            </div>
          </div>
        )}

        {/* Assistant Response Body */}
        <div className="px-5 pt-4 pb-3">
          {isPresentationCard ? (
            <PresentationCard
              presentation={message.presentation || null}
              presentationId={presentationId}
              fallbackText={displayContent}
              onMetaResolved={handlePresMetaResolved}
            />
          ) : (
            <MarkdownContent
              content={displayContent}
              sourceByNum={sourceByNum}
              onSelectSource={jumpToSource}
              isAnalysis={message.feature === 'analysis'}
            />
          )}

          {imageUrl && (
            <div className="mt-4">
              <a
                href={imageUrl}
                target="_blank"
                rel="noopener noreferrer"
                title="Click to view full size"
                className="inline-block"
              >
                <img
                  src={imageUrl}
                  alt={message.feature === 'analysis' ? 'Generated analysis chart' : 'Generated infographic'}
                  loading="lazy"
                  className="max-h-[440px] max-w-full rounded-xl border border-[#263449] bg-[#090D14]/70 object-contain"
                />
              </a>
            </div>
          )}
        </div>

        {/* Visually Separated RAG Sources Panel underneath Assistant Response */}
        {citations.length > 0 && (
          <div className="border-t border-[#263449]/85 bg-[#111827]/60 px-5 py-2.5">
            <div className="flex items-center justify-between gap-2">
              <button
                type="button"
                onClick={() => setSourcesOpen((open) => !open)}
                aria-expanded={sourcesOpen}
                className="group inline-flex items-center gap-2 rounded-lg border border-transparent px-2 py-1 -ml-2 text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8] transition duration-150 hover:border-[#263449] hover:bg-[#1B2432]/75 hover:text-[#E2E8F0] cursor-pointer"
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
                <span>Sources</span>
                <span className="rounded-full border border-[#263449] bg-[#1B2432] px-1.5 py-0.2 text-[10px] font-semibold tabular-nums text-[#CBD5E1]">
                  {citations.length}
                </span>
              </button>

              {sourcesOpen && citations.length > 1 && (
                <button
                  type="button"
                  onClick={toggleAllSourcesExpanded}
                  className="rounded-md px-2 py-0.5 text-[11px] font-medium text-[#94A3B8] hover:bg-[#1B2432] hover:text-[#E2E8F0] transition duration-150 cursor-pointer"
                >
                  {allSourcesExpanded ? 'Collapse all' : 'Expand all'}
                </button>
              )}
            </div>

            {sourcesOpen && (
              <div className="mt-2.5 space-y-2 pb-0.5">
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

        {/* Subtle Assistant Footer: Timestamp + Hover-Revealed Compact Toolbar (non-artifact messages only so Artifact actions live exclusively in top-right header) */}
        <div className="flex items-center justify-between gap-4 border-t border-[#263449]/50 bg-[#141C29]/65 px-5 py-1.5">
          <div className="flex shrink-0 items-center gap-1.5 whitespace-nowrap text-[11px] text-[#94A3B8]/80 select-none">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                message.feature === 'analysis'
                  ? 'bg-[#10B981]/85'
                  : message.feature === 'infographic'
                    ? 'bg-violet-400/85'
                    : 'bg-[#3B82F6]/75'
              }`}
            />
            <span className="font-medium text-[#94A3B8]">Assistant</span>
            <span aria-hidden="true" className="text-[#263449]">
              ·
            </span>
            <span className="tabular-nums">{timeFormatted}</span>
          </div>

          {!isArtifact && (
            <div
              className={`flex items-center gap-1 transition-opacity duration-150 ${
                copied
                  ? 'opacity-100'
                  : 'max-lg:opacity-100 lg:opacity-0 lg:group-hover/msg:opacity-100 lg:group-focus-within:opacity-100'
              }`}
            >
              {citations.length > 0 && (
                <button
                  type="button"
                  onClick={() => setSourcesOpen((v) => !v)}
                  title={sourcesOpen ? 'Hide cited sources' : `View ${citations.length} cited sources`}
                  aria-label={sourcesOpen ? 'Hide cited sources' : 'View cited sources'}
                  className={`inline-flex h-6.5 items-center gap-1 rounded-md border px-2 text-[11px] font-medium transition duration-150 cursor-pointer ${
                    sourcesOpen
                      ? 'border-[#3B82F6]/40 bg-[#3B82F6]/15 text-[#93C5FD]'
                      : 'border-transparent text-[#94A3B8] hover:border-[#263449] hover:bg-[#1B2432] hover:text-[#E2E8F0]'
                  }`}
                >
                  <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M3 3.75h10M3 8h10M3 12.25h6.5" />
                  </svg>
                  <span className="tabular-nums">{citations.length}</span>
                </button>
              )}

              {imageUrl && (
                <a
                  href={imageUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Open image in new tab"
                  aria-label="Open image in new tab"
                  className="inline-flex h-6.5 w-6.5 items-center justify-center rounded-md border border-transparent text-[#94A3B8] hover:border-[#263449] hover:bg-[#1B2432] hover:text-white transition duration-150"
                >
                  <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M6.25 3.25H3.75a1 1 0 0 0-1 1v8a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1v-2.5M9.5 2.75h3.75V6.5M13 3 7.5 8.5" />
                  </svg>
                </a>
              )}

              {displayContent && (
                <button
                  type="button"
                  onClick={copyContent}
                  title={copied ? 'Copied to clipboard' : 'Copy response'}
                  aria-label="Copy response"
                  className={`inline-flex h-6.5 items-center gap-1 rounded-md border px-2 text-[11px] font-medium transition duration-150 cursor-pointer ${
                    copied
                      ? 'border-emerald-500/35 bg-emerald-500/12 text-emerald-300'
                      : 'border-transparent text-[#94A3B8] hover:border-[#263449] hover:bg-[#1B2432] hover:text-[#E2E8F0]'
                  }`}
                >
                  <CopyFeedbackIcon copied={copied} />
                  {copied && <span>Copied</span>}
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
