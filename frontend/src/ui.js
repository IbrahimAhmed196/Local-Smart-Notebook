// Shared Tailwind class strings & Artifact UI helpers for Local Smart Notebook.
// Palette:
//   Main Background:    #090D14
//   Sidebar Background: #111827
//   Cards / Panels:     #1B2432
//   Hover / Borders:    #263449
//   Primary Blue:       #3B82F6
//   Primary Text:       #E2E8F0
//   Secondary Text:     #94A3B8

export const inputCls =
  'w-full rounded-lg border border-[#263449] bg-[#090D14] px-3 py-2 text-sm text-[#E2E8F0] placeholder-[#94A3B8]/75 outline-none transition duration-150 focus:border-[#3B82F6] focus:ring-2 focus:ring-[#3B82F6]/25 disabled:opacity-50'

export const btnPrimary =
  'inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#3B82F6] px-3.5 py-2 text-sm font-medium text-white shadow-sm shadow-[#3B82F6]/15 transition duration-150 hover:bg-[#2563EB] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#3B82F6] disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer'

export const btnGhost =
  'inline-flex items-center justify-center gap-1.5 rounded-lg border border-[#263449] bg-[#1B2432]/80 px-3 py-1.5 text-sm font-medium text-[#E2E8F0] transition duration-150 hover:border-[#3B82F6]/60 hover:bg-[#263449]/70 hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#3B82F6] disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer'

export const errorBox =
  'rounded-lg border border-red-500/40 bg-red-950/50 px-3 py-2 text-sm text-red-200'

export const displayFileName = (name) =>
  String(name || '').replace(/\.(pdf|docx|txt|xlsx|xlsm|xls|csv)(?=$|\s*·)/i, '')

// Unified color coding across Chat Artifact Cards and Right Sidebar Studio Outputs:
//   - presentation: Blue (#2563EB / #3B82F6)
//   - infographic:  Existing Violet / Fuchsia styling preserved as-is
//   - analysis:     Emerald Green (#10B981 / #059669, rgba(16, 185, 129, 0.12) tint)
export const ARTIFACT_THEME = {
  presentation: {
    label: 'Presentation',
    shortLabel: 'Presentation',
    cardBorderLeft: 'border-l-[3px] border-l-[#3B82F6]',
    headerBadge: 'border-[#3B82F6]/45 bg-[#2563EB]/15 text-[#93C5FD]',
    primaryBtn: 'bg-[#2563EB] hover:bg-[#1D4ED8] text-white',
    studioTile: 'border-[#3B82F6]/40 bg-[#2563EB]/15 text-[#60A5FA]',
    studioBadge: 'border-[#3B82F6]/40 bg-[#2563EB]/15 text-[#93C5FD]',
    studioCardBorder: 'border-l-2 border-l-[#3B82F6]/80 hover:border-[#3B82F6]/55',
    studioTabActive: 'bg-[#2563EB]/20 text-[#93C5FD] border border-[#3B82F6]/45 shadow-xs',
    highlightRgba: 'rgba(59, 130, 246, 0.78)',
  },
  infographic: {
    label: 'Infographic',
    shortLabel: 'Infographic',
    cardBorderLeft: 'border-l-[3px] border-l-violet-500',
    headerBadge: 'border-violet-400/30 bg-violet-500/15 text-violet-200',
    primaryBtn: 'bg-[#3B82F6] hover:bg-[#2563EB] text-white',
    studioTile: 'border-fuchsia-400/25 bg-fuchsia-500/12 text-fuchsia-300',
    studioBadge: 'border-fuchsia-400/25 bg-fuchsia-500/10 text-fuchsia-300',
    studioCardBorder: 'border-l-2 border-l-violet-500/80 hover:border-violet-400/50',
    studioTabActive: 'bg-violet-500/20 text-violet-200 border border-violet-400/35 shadow-xs',
    highlightRgba: 'rgba(139, 92, 246, 0.78)',
  },
  analysis: {
    label: 'Data Analysis',
    shortLabel: 'Analysis',
    cardBorderLeft: 'border-l-[3px] border-l-[#10B981]',
    headerBadge: 'border-[#10B981]/50 bg-[#10B981]/[0.12] text-[#34D399]',
    primaryBtn: 'bg-[#059669] hover:bg-[#047857] text-white',
    studioTile: 'border-[#10B981]/50 bg-[#10B981]/[0.12] text-[#34D399]',
    studioBadge: 'border-[#10B981]/50 bg-[#10B981]/[0.12] text-[#34D399]',
    studioCardBorder: 'border-l-2 border-l-[#10B981]/80 hover:border-[#10B981]/55',
    studioTabActive: 'bg-[#10B981]/[0.16] text-[#34D399] border border-[#10B981]/45 shadow-xs',
    highlightRgba: 'rgba(16, 185, 129, 0.78)',
  },
}

export function cleanSingleLine(value) {
  return String(value || '').replace(/\s+/g, ' ').trim()
}

function humanizeIdentifier(raw) {
  const s = cleanSingleLine(raw).replace(/[_-]+/g, ' ')
  if (!s) return ''
  return s.replace(/\b[a-z]/g, (ch) => ch.toUpperCase())
}

export function cleanPromptFallback(promptText, maxLen = 64) {
  let s = cleanSingleLine(promptText)
  if (!s) return ''
  s = s
    .replace(
      /^(?:please\s+|pls\s+|can you\s+|could you\s+|would you\s+|i want(?:\s+you)?\s+to\s+|help me\s+)+/i,
      ''
    )
    .replace(
      /^(?:create|generate|make|build|design|draw|plot|show(?:\s+me)?|give(?:\s+me)?|write|prepare|produce|run|perform)\s+(?:a\s+|an\s+|the\s+)?(?:presentation|slide\s*deck|slides|deck|infographic|visual|data\s+analysis|analysis|report|chart|graph)?\s*(?:about|on|for|of|from|showing|comparing)?\s*/i,
      ''
    )
    .replace(/[.?!:;,\s]+$/, '')
    .trim()
  if (!s) s = cleanSingleLine(promptText)
  s = s.charAt(0).toUpperCase() + s.slice(1)
  return s.length > maxLen ? `${s.slice(0, maxLen - 1).trimEnd()}…` : s
}

/**
 * Extracts generated title from an Infographic message caption when DB row isn't matched yet.
 * Matches `Infographic "<Title>" generated...` or `generated infographic ("<Title>"):`
 */
export function extractInfographicTitleFromContent(content) {
  const text = String(content || '')
  const m1 = /^Infographic\s+"(.+?)"\s+generated/i.exec(text)
  if (m1?.[1]) return cleanSingleLine(m1[1])
  const m2 = /generated infographic\s+\("(.+?)"\)/i.exec(text)
  if (m2?.[1]) return cleanSingleLine(m2[1])
  return null
}

/**
 * Extracts generated deck title from a completed Presentation message summary.
 * Matches `Presentation **<Title>** (N slides) is ready.`
 */
export function extractPresentationTitleFromContent(content) {
  const text = String(content || '')
  const m1 = /^Presentation\s+\*\*(.+?)\*\*/i.exec(text)
  if (m1?.[1]) return cleanSingleLine(m1[1])
  const m2 = /^Presentation\s+"(.+?)"\s+is ready/i.exec(text)
  if (m2?.[1]) return cleanSingleLine(m2[1])
  return null
}

/**
 * Extracts the most descriptive generated title from a Data Analysis response payload:
 * 1. Explicit `message.title` field if present
 * 2. Generated chart title in the Python code block (`plt.title(...)`, `ax.set_title(...)`, `suptitle(...)`, `.plot(..., title=...)`)
 * 3. Summary table metric headers (e.g. `| region | total_sales |` -> `Total Sales by Region`)
 * 4. Cleaned/concise fallback from prompt or dataset summary title (`<Dataset> Summary`)
 */
export function resolveAnalysisGeneratedTitle(message, pairedPrompt = '', sourceName = '') {
  if (message?.title && cleanSingleLine(message.title)) {
    return cleanSingleLine(message.title)
  }

  const content = String(message?.content || '')

  // 1) Look for LLM-generated chart title inside the Python block
  const codeBlockMatch = /```python\s*([\s\S]*?)```/i.exec(content)
  if (codeBlockMatch?.[1]) {
    const code = codeBlockMatch[1]
    const titlePatterns = [
      /(?:plt\.title|ax\.set_title|fig\.suptitle)\(\s*f?(['"])([^'"\n{}]{3,90})\1/i,
      /\btitle\s*=\s*(['"])([^'"\n{}]{3,90})\1/i,
    ]
    for (const re of titlePatterns) {
      const m = re.exec(code)
      if (m?.[2]?.trim()) {
        return cleanSingleLine(m[2])
      }
    }
  }

  // 2) Inspect generated result Markdown table headers (for grouped aggregations / series)
  const withoutCode = content.replace(/```[\s\S]*?```/g, '')
  const lines = withoutCode.split(/\r?\n/)
  for (let i = 0; i < lines.length - 1; i++) {
    const row = lines[i].trim()
    const sep = lines[i + 1].trim()
    if (/^\|.*\|$/.test(row) && /^\|(?:\s*:?-{2,}:?\s*\|)+$/.test(sep)) {
      const cols = row
        .slice(1, -1)
        .split('|')
        .map((c) => c.trim())
        .filter(Boolean)
      if (cols.length >= 2 && cols.length <= 3) {
        const [first, second, third] = cols
        const firstGeneric = /^index$/i.test(first)
        const secondGeneric = /^value$/i.test(second)
        if (!firstGeneric && !secondGeneric) {
          const metrics = third
            ? `${humanizeIdentifier(second)} & ${humanizeIdentifier(third)}`
            : humanizeIdentifier(second)
          return `${metrics} by ${humanizeIdentifier(first)}`
        }
        if (firstGeneric && !secondGeneric) {
          return sourceName
            ? `${humanizeIdentifier(second)} — ${sourceName}`
            : `${humanizeIdentifier(second)} Summary`
        }
      }
      break
    }
  }

  // 3) Fallback to cleaned/truncated prompt or dataset summary title
  const cleanedPrompt = cleanPromptFallback(pairedPrompt)
  if (cleanedPrompt) return cleanedPrompt
  if (sourceName) return `${sourceName} Summary`
  return 'Dataset Analysis'
}

/**
 * Extracts the first Markdown pipe table from a Data Analysis report and converts it to CSV text
 * so the top-right header can offer a clean 1-click `.csv` export when tabular results exist.
 */
export function extractMarkdownTableAsCsv(content) {
  const withoutCode = String(content || '').replace(/```[\s\S]*?```/g, '')
  const lines = withoutCode.split(/\r?\n/)
  const tableLines = []
  let started = false

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim()
    if (!started) {
      const next = (lines[i + 1] || '').trim()
      if (/^\|.*\|$/.test(line) && /^\|(?:\s*:?-{2,}:?\s*\|)+$/.test(next)) {
        started = true
        tableLines.push(line)
        i += 1 // skip separator row
      }
    } else if (/^\|.*\|$/.test(line)) {
      tableLines.push(line)
    } else {
      break
    }
  }

  if (tableLines.length < 2) return null

  const csvRows = tableLines.map((row) => {
    const cells = row
      .slice(1, -1)
      .split(/(?<!\\)\|/)
      .map((c) => c.replace(/\\\|/g, '|').trim())
    return cells
      .map((cell) =>
        /[",\n]/.test(cell) ? `"${cell.replace(/"/g, '""')}"` : cell
      )
      .join(',')
  })

  return csvRows.join('\r\n')
}
