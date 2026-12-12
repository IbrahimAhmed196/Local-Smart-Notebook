import { useEffect, useMemo, useRef, useState } from 'react'
import { getBaseUrl } from '../services/api.js'
import { ARTIFACT_THEME, displayFileName } from '../ui.js'

function fmtSize(bytes) {
  const b = Number(bytes) || 0
  if (b < 1024) return `${b} B`
  const kb = b / 1024
  if (kb < 100) return `${kb.toFixed(1)} KB`
  if (kb < 1024) return `${Math.round(kb)} KB`
  return `${(kb / 1024).toFixed(1)} MB`
}

function fmtStudioTime(ts, includeSeconds = false) {
  if (!ts) return null
  const d = new Date(ts)
  if (Number.isNaN(d.getTime())) return null
  const now = new Date()
  const sameDay =
    d.getFullYear() === now.getFullYear() &&
    d.getMonth() === now.getMonth() &&
    d.getDate() === now.getDate()
  const timeOpts = includeSeconds
    ? { hour: '2-digit', minute: '2-digit', second: '2-digit' }
    : { hour: '2-digit', minute: '2-digit' }
  const timeStr = d.toLocaleTimeString([], timeOpts)
  if (sameDay) return timeStr
  const dateStr = d.toLocaleDateString([], { month: 'short', day: 'numeric' })
  return `${dateStr}, ${timeStr}`
}

function fmtFullTimestamp(ts) {
  if (!ts) return ''
  const d = new Date(ts)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString()
}

const STUDIO_KIND_BADGE = {
  analysis: {
    label: ARTIFACT_THEME.analysis.shortLabel,
    cls: ARTIFACT_THEME.analysis.studioBadge,
  },
  presentation: {
    label: ARTIFACT_THEME.presentation.shortLabel,
    cls: ARTIFACT_THEME.presentation.studioBadge,
  },
  infographic: {
    label: ARTIFACT_THEME.infographic.shortLabel,
    cls: ARTIFACT_THEME.infographic.studioBadge,
  },
}

const STATUS_META = {
  COMPLETED: {
    label: 'Ready',
    dot: 'bg-emerald-400',
    pill: 'border-emerald-500/25 bg-emerald-500/10 text-emerald-300',
  },
  PROCESSING: {
    label: 'Processing',
    dot: 'bg-amber-400 animate-pulse',
    pill: 'border-amber-500/25 bg-amber-500/10 text-amber-300',
  },
  QUEUED: {
    label: 'Processing',
    dot: 'bg-amber-400 animate-pulse',
    pill: 'border-amber-500/25 bg-amber-500/10 text-amber-300',
  },
  UPLOADED: {
    label: 'Auto-Index',
    dot: 'bg-[#60A5FA]',
    pill: 'border-[#3B82F6]/30 bg-[#3B82F6]/12 text-[#93C5FD]',
  },
  FAILED: {
    label: 'Failed',
    dot: 'bg-red-400',
    pill: 'border-red-500/30 bg-red-500/10 text-red-300',
  },
}

const STUDIO_TABS = [
  { id: 'all', label: 'All' },
  { id: 'analysis', label: 'Analysis' },
  { id: 'presentation', label: 'Presentations' },
  { id: 'infographic', label: 'Infographics' },
]

const SHEET_EXTS = new Set(['csv', 'xlsx', 'xlsm', 'xls'])
const isSpreadsheetDoc = (d) =>
  Boolean(d?.stored_in_db || SHEET_EXTS.has((d?.file_type || '').toLowerCase()))
const isUsableDoc = (d) =>
  !isSpreadsheetDoc(d) && (d.status === 'COMPLETED' || d.status === 'UPLOADED')

function FileTypeTile({ ext, isSheet }) {
  const cleanExt = (ext || 'file').toLowerCase()

  if (isSheet) {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-emerald-500/25 bg-emerald-500/10 text-emerald-300">
        <svg
          aria-hidden="true"
          viewBox="0 0 18 18"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          className="h-4 w-4"
        >
          <rect x="2.75" y="3" width="12.5" height="12" rx="1.75" />
          <path strokeLinecap="round" d="M2.75 7h12.5M2.75 11h12.5M7.25 3v12" />
        </svg>
      </span>
    )
  }

  if (cleanExt === 'pdf') {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-rose-500/25 bg-rose-500/10 text-rose-300">
        <svg
          aria-hidden="true"
          viewBox="0 0 18 18"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          className="h-4 w-4"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            d="M5.25 2.5h5L14 6.25v8.25A1.5 1.5 0 0 1 12.5 16h-7.25a1.5 1.5 0 0 1-1.5-1.5v-10.5a1.5 1.5 0 0 1 1.5-1.5Z"
          />
          <path strokeLinecap="round" strokeLinejoin="round" d="M10 2.5v3.75H14M6.5 10.5h5M6.5 13h3.25" />
        </svg>
      </span>
    )
  }

  if (cleanExt === 'docx') {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#3B82F6]/30 bg-[#3B82F6]/12 text-[#93C5FD]">
        <svg
          aria-hidden="true"
          viewBox="0 0 18 18"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          className="h-4 w-4"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            d="M5.25 2.5h5L14 6.25v8.25A1.5 1.5 0 0 1 12.5 16h-7.25a1.5 1.5 0 0 1-1.5-1.5v-10.5a1.5 1.5 0 0 1 1.5-1.5Z"
          />
          <path strokeLinecap="round" strokeLinejoin="round" d="M10 2.5v3.75H14M6.5 9.25h5M6.5 11.75h5M6.5 14h3" />
        </svg>
      </span>
    )
  }

  return (
    <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[#263449] bg-[#090D14]/85 text-[#94A3B8]">
      <svg
        aria-hidden="true"
        viewBox="0 0 18 18"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        className="h-4 w-4"
      >
        <path
          strokeLinecap="round"
          strokeLinejoin="round"
          d="M5.25 2.5h5L14 6.25v8.25A1.5 1.5 0 0 1 12.5 16h-7.25a1.5 1.5 0 0 1-1.5-1.5v-10.5a1.5 1.5 0 0 1 1.5-1.5Z"
        />
        <path strokeLinecap="round" strokeLinejoin="round" d="M6.5 9.5h5M6.5 12.25h3.5" />
      </svg>
    </span>
  )
}

function StudioKindTile({ kind, sizeCls = 'h-10 w-10' }) {
  if (kind === 'infographic') {
    return (
      <span className={`inline-flex ${sizeCls} shrink-0 items-center justify-center rounded-lg border ${ARTIFACT_THEME.infographic.studioTile}`}>
        <svg aria-hidden="true" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-4 w-4">
          <rect x="2.5" y="3" width="13" height="12" rx="2" />
          <circle cx="6.75" cy="7" r="1.15" />
          <path strokeLinecap="round" strokeLinejoin="round" d="m4 12.75 3.25-3 2.5 2.25 2.25-2 2 2.75" />
        </svg>
      </span>
    )
  }
  if (kind === 'presentation') {
    return (
      <span className={`inline-flex ${sizeCls} shrink-0 items-center justify-center rounded-lg border ${ARTIFACT_THEME.presentation.studioTile}`}>
        <svg aria-hidden="true" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-4 w-4">
          <rect x="2.5" y="3" width="13" height="9" rx="1.75" />
          <path strokeLinecap="round" strokeLinejoin="round" d="M9 12v3M6.25 15h5.5M6 8.5V7.25M9 8.5V6M12 8.5V6.75" />
        </svg>
      </span>
    )
  }
  return (
    <span className={`inline-flex ${sizeCls} shrink-0 items-center justify-center rounded-lg border ${ARTIFACT_THEME.analysis.studioTile}`}>
      <svg aria-hidden="true" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-4 w-4">
        <path strokeLinecap="round" strokeLinejoin="round" d="M3 14.25h12M4.75 11.75l2.75-3 2.25 2 3.5-4.5" />
      </svg>
    </span>
  )
}

function StudioOutputCard({
  item,
  resolvedImg,
  needsSeconds,
  onOpen,
  onDownloadPresentation,
}) {
  const [thumbFailed, setThumbFailed] = useState(false)

  const theme = ARTIFACT_THEME[item.kind] || ARTIFACT_THEME.analysis
  const badge = STUDIO_KIND_BADGE[item.kind] || STUDIO_KIND_BADGE.analysis
  const timeLabel = fmtStudioTime(item.timestamp, needsSeconds)
  const fullTime = fmtFullTimestamp(item.timestamp)
  const canDownloadLegacyPres =
    item.kind === 'presentation' && item.status === 'COMPLETED' && Boolean(item.presentation)
  const canPreview = Boolean(item.messageId || resolvedImg || canDownloadLegacyPres)
  const showThumb = Boolean(resolvedImg && !thumbFailed)

  const showSourceLine =
    Boolean(item.sourceName) &&
    item.sourceName.toLowerCase() !== String(item.title || '').toLowerCase()

  const formatLabel = item.format || (item.kind === 'presentation' ? 'PPTX' : 'PNG')
  const tooltipParts = [
    item.title,
    `${badge.label} (${formatLabel})`,
    item.rawFilename ? `Source: ${item.rawFilename}` : item.sourceName ? `Source: ${item.sourceName}` : null,
    fullTime ? `Created: ${fullTime}` : null,
  ].filter(Boolean)

  const hoverActionBorderCls =
    item.kind === 'presentation'
      ? 'hover:border-[#3B82F6]/55'
      : item.kind === 'analysis'
        ? 'hover:border-[#10B981]/55'
        : 'hover:border-violet-400/50'

  return (
    <div
      className={`group flex items-center justify-between gap-2.5 rounded-xl border border-[#263449]/90 bg-[#1B2432]/75 p-2.5 text-xs hover:bg-[#1B2432] transition-all duration-150 ${theme.studioCardBorder}`}
    >
      <button
        type="button"
        title={tooltipParts.join('\n')}
        onClick={onOpen}
        disabled={!canPreview}
        className={`flex min-w-0 flex-1 items-start gap-2.5 text-left ${
          canPreview ? 'cursor-pointer' : 'cursor-default'
        }`}
      >
        {/* Actual Image Thumbnail when available; consistent Type Icon fallback */}
        {showThumb ? (
          <span className="relative inline-flex h-10 w-10 shrink-0 overflow-hidden rounded-lg border border-[#263449] bg-[#090D14]">
            <img
              src={resolvedImg}
              alt=""
              loading="lazy"
              onError={() => setThumbFailed(true)}
              className="h-full w-full object-cover transition-transform duration-200 group-hover:scale-105"
            />
          </span>
        ) : (
          <StudioKindTile kind={item.kind} />
        )}

        <span className="min-w-0 flex-1">
          {/* Primary Descriptive Generated Title */}
          <span className="block truncate text-[12.5px] font-semibold text-[#E2E8F0] leading-snug">
            {item.title}
          </span>

          {/* Type Badge · File Format · Timestamp */}
          <span className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] leading-none">
            <span className={`inline-flex items-center rounded border px-1.5 py-0.5 font-medium ${badge.cls}`}>
              {badge.label}
            </span>

            <span className="inline-flex items-center rounded border border-[#263449] bg-[#090D14]/85 px-1.5 py-0.5 font-mono text-[9.5px] font-medium uppercase tracking-wide text-[#94A3B8]">
              {formatLabel}
            </span>

            {timeLabel && (
              <span
                title={fullTime || undefined}
                className="tabular-nums text-[10.5px] text-[#94A3B8]"
              >
                {timeLabel}
              </span>
            )}
          </span>

          {/* Associated Dataset / Source Name */}
          {showSourceLine && (
            <span className="mt-1 flex items-center gap-1 truncate text-[10.5px] text-[#94A3B8]/90 leading-tight">
              <svg
                aria-hidden="true"
                viewBox="0 0 16 16"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
                className="h-3 w-3 shrink-0 text-[#94A3B8]/75"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M4.75 2.25h4.5L12.5 5.5v8a1.25 1.25 0 0 1-1.25 1.25h-6.5A1.25 1.25 0 0 1 3.5 13.5v-10a1.25 1.25 0 0 1 1.25-1.25Z"
                />
              </svg>
              <span className="truncate">{item.sourceName}</span>
            </span>
          )}
        </span>
      </button>

      {/* Preview / Jump + Download Actions */}
      <div className="flex shrink-0 items-center gap-1 self-center">
        {(item.messageId || resolvedImg) && (
          <button
            type="button"
            onClick={onOpen}
            title={item.messageId ? 'Jump to output in chat' : 'Open preview in new tab'}
            aria-label={item.messageId ? `View ${item.title} in chat` : `Preview ${item.title}`}
            className={`flex h-7 w-7 items-center justify-center rounded-lg border border-[#263449] bg-[#111827]/80 text-[#94A3B8] ${hoverActionBorderCls} hover:bg-[#263449] hover:text-white transition duration-150 cursor-pointer`}
          >
            {item.messageId ? (
              <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
                <path strokeLinecap="round" strokeLinejoin="round" d="M4.25 11.75 11.75 4.25M6.25 4.25h5.5v5.5" />
              </svg>
            ) : (
              <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
                <path strokeLinecap="round" strokeLinejoin="round" d="M1.75 8s2.25-4 6.25-4 6.25 4 6.25 4-2.25 4-6.25 4-6.25-4-6.25-4Z" />
                <circle cx="8" cy="8" r="1.75" />
              </svg>
            )}
          </button>
        )}

        {item.kind === 'presentation' && item.status === 'COMPLETED' && item.presentation && (
          <button
            type="button"
            onClick={() =>
              onDownloadPresentation?.({
                ...item.presentation,
                title: item.title || item.presentation.title,
              })
            }
            title={`Download ${item.title} (.pptx)`}
            className={`inline-flex h-7 items-center gap-1 rounded-lg px-2 text-[11px] font-medium transition duration-150 cursor-pointer ${theme.primaryBtn}`}
          >
            <span>.pptx</span>
            <svg aria-hidden="true" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-3 w-3">
              <path strokeLinecap="round" strokeLinejoin="round" d="M7 2.25v6.5m0 0-2.25-2.25M7 8.75l2.25-2.25M2.75 11.5h8.5" />
            </svg>
          </button>
        )}

        {item.kind === 'presentation' && item.status && item.status !== 'COMPLETED' && (
          <span className="inline-flex items-center rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-300">
            {item.status}
          </span>
        )}

        {(item.kind === 'infographic' || item.kind === 'analysis') && resolvedImg && (
          <a
            href={resolvedImg}
            download={item.downloadName || (item.kind === 'analysis' ? 'analysis-chart.png' : 'infographic.png')}
            target="_blank"
            rel="noopener noreferrer"
            title={`Download ${item.title} (.png)`}
            className={`inline-flex h-7 items-center gap-1 rounded-lg px-2 text-[11px] font-medium transition duration-150 ${theme.primaryBtn}`}
          >
            <span>.png</span>
            <svg aria-hidden="true" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.7" className="h-3 w-3">
              <path strokeLinecap="round" strokeLinejoin="round" d="M7 2.25v6.5m0 0-2.25-2.25M7 8.75l2.25-2.25M2.75 11.5h8.5" />
            </svg>
          </a>
        )}
      </div>
    </div>
  )
}

const SIDEBAR_INNER_WIDTH =
  'w-[min(92vw,380px)] lg:w-[340px] xl:w-[372px] 2xl:w-[400px]'

export default function SourcesSidebar({
  notebook,
  conversation,
  docs,
  loading,
  uploading,
  uploadingName,
  selectedFileIds,
  onChangeSelectedIds,
  onReindex,
  onDownload,
  onDelete,
  onRefresh,
  studioItems,
  onDownloadPresentation,
  onJumpToMessage,
  desktopOpen = true,
  onToggleDesktop,
  mobileOpen = false,
  onCloseMobile,
}) {
  const selectAllRef = useRef(null)
  const [reindexingId, setReindexingId] = useState(null)
  const [studioFilter, setStudioFilter] = useState('all')
  const [studioSearch, setStudioSearch] = useState('')
  const [studioSort, setStudioSort] = useState('newest')

  useEffect(() => {
    setStudioSearch('')
  }, [conversation?.id, notebook?.id])

  const allDocs = docs || []

  const selectableDocs = useMemo(
    () => allDocs.filter(isUsableDoc),
    [allDocs]
  )

  const selectedSet = useMemo(() => new Set(selectedFileIds || []), [selectedFileIds])
  const checkedCount = useMemo(
    () => selectableDocs.filter((d) => selectedSet.has(d.id)).length,
    [selectableDocs, selectedSet]
  )

  const allChecked = selectableDocs.length > 0 && checkedCount === selectableDocs.length
  const isIndeterminate = checkedCount > 0 && checkedCount < selectableDocs.length

  useEffect(() => {
    if (selectAllRef.current) {
      selectAllRef.current.indeterminate = isIndeterminate
    }
  }, [isIndeterminate])

  const studioCounts = useMemo(() => {
    const items = studioItems || []
    const counts = { all: items.length, analysis: 0, presentation: 0, infographic: 0 }
    for (const item of items) {
      if (counts[item.kind] != null) counts[item.kind] += 1
    }
    return counts
  }, [studioItems])

  const hasStudioTimestamps = useMemo(
    () => (studioItems || []).some((item) => Boolean(item.timestamp)),
    [studioItems]
  )

  const filteredStudioItems = useMemo(() => {
    const items = studioItems || []
    const byCategory =
      studioFilter === 'all' ? items : items.filter((item) => item.kind === studioFilter)

    const tokens = studioSearch.trim().toLowerCase().split(/\s+/).filter(Boolean)
    const bySearch =
      tokens.length === 0
        ? byCategory
        : byCategory.filter((item) => {
            const haystack = [
              item.title,
              item.sourceName,
              item.rawFilename,
              item.kind,
              item.kindLabel,
              item.format,
              item.searchExtra,
            ]
              .filter(Boolean)
              .join(' ')
              .toLowerCase()
            return tokens.every((tok) => haystack.includes(tok))
          })

    return [...bySearch].sort((a, b) => {
      const ta = a.timestamp ? Date.parse(a.timestamp) : NaN
      const tb = b.timestamp ? Date.parse(b.timestamp) : NaN
      const hasTa = !Number.isNaN(ta)
      const hasTb = !Number.isNaN(tb)

      if (hasTa && hasTb && ta !== tb) {
        return studioSort === 'newest' ? tb - ta : ta - tb
      }
      if (hasTa !== hasTb) return hasTa ? -1 : 1

      const idA = Number(a.id) || 0
      const idB = Number(b.id) || 0
      return studioSort === 'newest' ? idB - idA : idA - idB
    })
  }, [studioItems, studioFilter, studioSearch, studioSort])

  // Detect duplicate title+minute pairs so same-minute runs display seconds to stay distinguishable
  const duplicateTitleMinuteKeys = useMemo(() => {
    const seen = new Map()
    const dupes = new Set()
    for (const item of filteredStudioItems) {
      const minuteLabel = fmtStudioTime(item.timestamp, false) || ''
      const sig = `${String(item.title || '').toLowerCase()}|${minuteLabel}`
      if (seen.has(sig)) {
        dupes.add(sig)
      } else {
        seen.set(sig, true)
      }
    }
    return dupes
  }, [filteredStudioItems])

  const handleToggleAll = () => {
    if (selectableDocs.length === 0) return
    if (allChecked) {
      onChangeSelectedIds([])
    } else {
      onChangeSelectedIds(selectableDocs.map((d) => d.id))
    }
  }

  const handleToggleOne = (doc) => {
    if (!isUsableDoc(doc)) return
    if (selectedSet.has(doc.id)) {
      onChangeSelectedIds((selectedFileIds || []).filter((id) => id !== doc.id))
    } else {
      onChangeSelectedIds([...(selectedFileIds || []), doc.id])
    }
  }

  const triggerReindex = async (doc) => {
    if (!onReindex || reindexingId != null) return
    setReindexingId(doc.id)
    try {
      await onReindex(doc)
    } finally {
      setReindexingId(null)
    }
  }

  return (
    <aside
      aria-label="Chat Files and Studio"
      aria-hidden={!desktopOpen && !mobileOpen}
      className={`h-full shrink-0 bg-[#111827] border-[#263449]/80 overflow-hidden transition-all duration-200 ease-out max-lg:fixed max-lg:inset-y-0 max-lg:right-0 max-lg:z-40 max-lg:w-[min(92vw,380px)] max-lg:border-l ${
        mobileOpen
          ? 'max-lg:translate-x-0 max-lg:shadow-2xl max-lg:shadow-black/80'
          : 'max-lg:translate-x-full max-lg:pointer-events-none'
      } lg:relative ${
        desktopOpen
          ? 'lg:w-[340px] xl:w-[372px] 2xl:w-[400px] lg:border-l lg:opacity-100'
          : 'lg:w-0 lg:border-l-0 lg:opacity-0 lg:pointer-events-none'
      }`}
    >
      <div className={`h-full ${SIDEBAR_INNER_WIDTH} flex flex-col overflow-hidden`}>
        {/* Pinned Sidebar Header */}
        <div className="shrink-0 flex items-center justify-between gap-2 border-b border-[#263449]/75 px-4 py-3.5">
          <div className="min-w-0">
            <h2 className="truncate text-[13.5px] font-semibold text-[#E2E8F0] leading-tight">
              Chat Files &amp; Studio
            </h2>
            <p
              title={
                conversation
                  ? `Scoped to "${conversation.title}"`
                  : 'New chat — files stay private per chat'
              }
              className="truncate text-[11px] text-[#94A3B8] leading-tight mt-0.5"
            >
              {conversation
                ? `Scoped to "${conversation.title}"`
                : 'New chat — files stay private per chat'}
            </p>
          </div>

          <div className="flex shrink-0 items-center gap-1">
            <button
              type="button"
              onClick={onRefresh}
              disabled={!notebook || loading}
              title="Refresh chat files"
              aria-label="Refresh chat files"
              className="flex h-7 w-7 items-center justify-center rounded-lg text-[#94A3B8] hover:bg-[#1B2432] hover:text-white disabled:opacity-40 transition duration-150 cursor-pointer"
            >
              <svg
                aria-hidden="true"
                viewBox="0 0 16 16"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.6"
                className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M13.25 8A5.25 5.25 0 1 1 11.7 4.28M13.25 2.75v2.75H10.5"
                />
              </svg>
            </button>

            {onToggleDesktop && (
              <button
                type="button"
                onClick={onToggleDesktop}
                title="Collapse right sidebar"
                aria-label="Collapse right sidebar"
                className="hidden lg:flex h-7 w-7 items-center justify-center rounded-lg text-[#94A3B8] hover:bg-[#1B2432] hover:text-white transition duration-150 cursor-pointer"
              >
                <svg
                  aria-hidden="true"
                  viewBox="0 0 18 18"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  className="h-4 w-4"
                >
                  <rect x="2.5" y="3" width="13" height="12" rx="2" />
                  <path strokeLinecap="round" d="M11.25 3v12" />
                  <path strokeLinecap="round" strokeLinejoin="round" d="m6.75 7.25 2 1.75-2 1.75" />
                </svg>
              </button>
            )}

            {onCloseMobile && (
              <button
                type="button"
                onClick={onCloseMobile}
                aria-label="Close right sidebar"
                className="lg:hidden flex h-7 w-7 items-center justify-center rounded-lg text-[#94A3B8] hover:bg-[#1B2432] hover:text-white transition duration-150 cursor-pointer"
              >
                <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-4 w-4">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M4 4l8 8M12 4l-8 8" />
                </svg>
              </button>
            )}
          </div>
        </div>

        {/* Section A: Chat Files */}
        <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
          <div className="shrink-0 flex items-center justify-between px-4 pt-3 pb-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
              Chat Files
            </span>
            <span className="rounded-full border border-[#263449] bg-[#1B2432] px-2 py-0.5 text-[10.5px] font-medium text-[#94A3B8]">
              {allDocs.length} {allDocs.length === 1 ? 'file' : 'files'}
            </span>
          </div>

          {/* Visually Distinct Master Select All Files Control */}
          {notebook && selectableDocs.length > 0 && (
            <div className="shrink-0 px-3.5 pb-2.5">
              <div
                className={`flex items-center justify-between gap-2.5 rounded-xl border px-3 py-2 text-xs transition-colors duration-150 ${
                  checkedCount > 0
                    ? 'border-[#3B82F6]/40 bg-[#162033]'
                    : 'border-[#263449] bg-[#0E1420]'
                }`}
              >
                <label className="flex min-w-0 items-center gap-2.5 cursor-pointer select-none">
                  <input
                    ref={selectAllRef}
                    type="checkbox"
                    checked={allChecked}
                    disabled={selectableDocs.length === 0}
                    onChange={handleToggleAll}
                    className="h-4 w-4 shrink-0 rounded border-[#263449] bg-[#090D14] accent-[#3B82F6] cursor-pointer disabled:opacity-40"
                  />
                  <span className="truncate font-medium text-[#E2E8F0]">
                    Select All Files
                  </span>
                </label>

                <span
                  className={`shrink-0 rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                    checkedCount > 0
                      ? 'border-[#3B82F6]/35 bg-[#3B82F6]/15 text-[#93C5FD]'
                      : 'border-[#263449] bg-[#1B2432]/70 text-[#94A3B8]'
                  }`}
                >
                  {checkedCount} / {selectableDocs.length} selected
                </span>
              </div>
            </div>
          )}

          {/* Independently Scrollable Files List */}
          <div className="custom-scroll flex-1 min-h-0 overflow-y-auto px-3.5 pb-3.5 space-y-2">
            {!notebook && (
              <p className="text-xs text-[#94A3B8] text-center py-8">
                Select or create a notebook on the left to manage files.
              </p>
            )}

            {uploading && uploadingName && (
              <div className="rounded-xl border border-amber-500/35 bg-[#1B2432] p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span
                    title={uploadingName}
                    className="truncate font-medium text-[#E2E8F0]"
                  >
                    {displayFileName(uploadingName)}
                  </span>
                  <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                    <span className="h-1.5 w-1.5 animate-ping rounded-full bg-amber-300" />
                    Processing
                  </span>
                </div>
                <p className="mt-1.5 text-[11px] text-[#94A3B8]">
                  {SHEET_EXTS.has((uploadingName.split('.').pop() || '').toLowerCase())
                    ? 'Saving spreadsheet directly into SQLite database…'
                    : 'Extracting, chunking & embedding into ChromaDB…'}
                </p>
              </div>
            )}

            {notebook && allDocs.length === 0 && !loading && !uploading && (
              <div className="rounded-xl border border-dashed border-[#263449] bg-[#1B2432]/35 px-4 py-7 text-center text-xs text-[#94A3B8] leading-relaxed">
                No files in this chat yet. Click <strong className="text-[#E2E8F0]">+</strong> in the composer or drag &amp; drop files into the chat area.
              </div>
            )}

            {allDocs.map((d) => {
              const isSheet = isSpreadsheetDoc(d)
              const usable = isUsableDoc(d)
              const isChecked = usable && selectedSet.has(d.id)
              const isBusy = reindexingId === d.id
              const cleanName = displayFileName(d.filename)
              const extLabel = (d.file_type || 'file').toUpperCase()
              const sizeLabel = fmtSize(d.file_size)

              const statusInfo = isSheet
                ? {
                    label: 'DB Ready',
                    dot: 'bg-emerald-400',
                    pill: 'border-emerald-500/25 bg-emerald-500/10 text-emerald-300',
                  }
                : isBusy
                  ? STATUS_META.PROCESSING
                  : STATUS_META[d.status] || STATUS_META.UPLOADED

              const fullTooltip = `${d.filename} (${extLabel} · ${sizeLabel})`
              const needsIndexAction = !isSheet && d.status !== 'COMPLETED'

              return (
                <div
                  key={d.id}
                  className={`group rounded-xl border p-3 text-xs transition-all duration-150 ${
                    isChecked
                      ? 'border-[#3B82F6]/65 bg-gradient-to-r from-[#3B82F6]/12 to-[#1B2432]/95 shadow-xs'
                      : 'border-[#263449]/90 bg-[#1B2432]/70 hover:border-[#3B82F6]/40 hover:bg-[#1B2432]'
                  }`}
                >
                  <div className="flex items-start gap-2.5">
                    {/* Consistent Left Selection / DB Indicator Column */}
                    <div className="mt-2 flex w-4 shrink-0 items-center justify-center">
                      {isSheet ? (
                        <span
                          title="Stored in SQLite for Data Analysis (excluded from RAG)"
                          className="inline-flex h-4 w-4 items-center justify-center text-emerald-400/80"
                        >
                          <svg
                            aria-hidden="true"
                            viewBox="0 0 16 16"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="1.5"
                            className="h-3.5 w-3.5"
                          >
                            <ellipse cx="8" cy="3.75" rx="4.75" ry="1.75" />
                            <path strokeLinecap="round" d="M3.25 3.75v8.5c0 .97 2.13 1.75 4.75 1.75s4.75-.78 4.75-1.75v-8.5" />
                            <path strokeLinecap="round" d="M3.25 8c0 .97 2.13 1.75 4.75 1.75S12.75 8.97 12.75 8" />
                          </svg>
                        </span>
                      ) : (
                        <input
                          type="checkbox"
                          checked={isChecked}
                          disabled={!usable}
                          onChange={() => handleToggleOne(d)}
                          aria-label={`Select ${d.filename}`}
                          className="h-4 w-4 rounded border-[#263449] bg-[#090D14] accent-[#3B82F6] cursor-pointer disabled:cursor-not-allowed disabled:opacity-35"
                        />
                      )}
                    </div>

                    {/* File Type Icon Tile */}
                    <div
                      onClick={() => usable && handleToggleOne(d)}
                      className={usable ? 'cursor-pointer' : ''}
                      title={fullTooltip}
                    >
                      <FileTypeTile ext={d.file_type} isSheet={isSheet} />
                    </div>

                    {/* Filename, Metadata, Status Badge & Aligned File Actions */}
                    <div
                      onClick={() => usable && handleToggleOne(d)}
                      className={`min-w-0 flex-1 ${usable ? 'cursor-pointer' : ''}`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span
                          title={fullTooltip}
                          className="min-w-0 flex-1 truncate text-[13px] font-medium text-[#E2E8F0] leading-snug"
                        >
                          {cleanName}
                        </span>

                        {/* Secondary File Actions (Download / Delete) revealed cleanly on hover/focus */}
                        <div className="flex shrink-0 items-center gap-0.5 max-lg:opacity-100 lg:opacity-0 lg:group-hover:opacity-100 lg:group-focus-within:opacity-100 transition-opacity duration-150">
                          <button
                            type="button"
                            title={`Download ${d.filename}`}
                            aria-label={`Download ${cleanName}`}
                            onClick={(e) => {
                              e.stopPropagation()
                              onDownload?.(d)
                            }}
                            className="flex h-6.5 w-6.5 items-center justify-center rounded-md text-[#94A3B8] hover:bg-[#263449] hover:text-white transition duration-150 cursor-pointer"
                          >
                            <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
                              <path strokeLinecap="round" strokeLinejoin="round" d="M8 2.75v7.5m0 0-2.75-2.75M8 10.25l2.75-2.75M3.25 13h9.5" />
                            </svg>
                          </button>
                          <button
                            type="button"
                            title={`Delete ${d.filename}`}
                            aria-label={`Delete ${cleanName}`}
                            onClick={(e) => {
                              e.stopPropagation()
                              onDelete?.(d)
                            }}
                            className="flex h-6.5 w-6.5 items-center justify-center rounded-md text-[#94A3B8] hover:bg-red-950/60 hover:text-red-400 transition duration-150 cursor-pointer"
                          >
                            <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
                              <path strokeLinecap="round" strokeLinejoin="round" d="M3.5 4.5h9M6.25 4.5V3.25h3.5V4.5m-4.75 0 .45 8h5.1l.45-8" />
                            </svg>
                          </button>
                        </div>
                      </div>

                      {/* Metadata Row: Format · Size · Subtle Status Pill + Primary Index Action */}
                      <div className="mt-1.5 flex flex-wrap items-center justify-between gap-1.5 text-[11px] text-[#94A3B8]">
                        <div className="flex min-w-0 items-center gap-1.5">
                          <span className="font-semibold tracking-wider text-[#94A3B8]/95">
                            {extLabel}
                          </span>
                          <span aria-hidden="true" className="text-[#263449]">
                            ·
                          </span>
                          <span className="tabular-nums">{sizeLabel}</span>
                          <span aria-hidden="true" className="text-[#263449]">
                            ·
                          </span>
                          <span
                            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.2 text-[10px] font-medium ${statusInfo.pill}`}
                          >
                            <span className={`h-1.5 w-1.5 rounded-full ${statusInfo.dot}`} />
                            <span>{statusInfo.label}</span>
                          </span>
                        </div>

                        {needsIndexAction && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={(e) => {
                              e.stopPropagation()
                              triggerReindex(d)
                            }}
                            className="shrink-0 rounded-md border border-[#3B82F6]/40 bg-[#3B82F6]/12 px-2 py-0.5 text-[10.5px] font-medium text-[#93C5FD] hover:border-[#3B82F6] hover:bg-[#3B82F6]/20 hover:text-white disabled:opacity-40 transition duration-150 cursor-pointer"
                          >
                            {isBusy ? 'Indexing…' : 'Index'}
                          </button>
                        )}
                      </div>

                      {d.error && (
                        <p
                          title={d.error}
                          className="mt-1.5 rounded-md border border-red-500/25 bg-red-950/35 px-2 py-1 text-[11px] text-red-300 line-clamp-2"
                        >
                          {d.error}
                        </p>
                      )}
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        {/* Section B: Studio Outputs with Search, Filters, Sorting & Rich Output Cards */}
        <div
          className={`shrink-0 border-t border-[#263449]/80 bg-[#0E1420] ${
            studioCounts.all > 0 ? 'max-h-[48%]' : 'max-h-56'
          } flex flex-col overflow-hidden`}
        >
          <div className="shrink-0 px-4 pt-3 pb-2.5 border-b border-[#263449]/60 space-y-2">
            {/* Heading + Count + Timestamp Sort Toggle */}
            <div className="flex items-center justify-between gap-2">
              <div className="flex min-w-0 items-center gap-2">
                <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md border border-violet-400/30 bg-violet-500/15 text-violet-300">
                  <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3 w-3">
                    <path strokeLinecap="round" strokeLinejoin="round" d="m8 2.25 1.35 3.4 3.4 1.35-3.4 1.35L8 11.75l-1.35-3.4-3.4-1.35 3.4-1.35L8 2.25Z" />
                  </svg>
                </span>
                <span className="truncate text-[11.5px] font-semibold uppercase tracking-wider text-[#E2E8F0]">
                  Studio Outputs
                </span>
                <span className="rounded-full border border-[#263449] bg-[#1B2432] px-2 py-0.2 text-[10.5px] font-medium tabular-nums text-[#94A3B8]">
                  {studioFilter !== 'all' || studioSearch.trim()
                    ? `${filteredStudioItems.length}/${studioCounts.all}`
                    : studioCounts.all}
                </span>
              </div>

              {studioCounts.all > 1 && hasStudioTimestamps && (
                <button
                  type="button"
                  onClick={() => setStudioSort((cur) => (cur === 'newest' ? 'oldest' : 'newest'))}
                  title={
                    studioSort === 'newest'
                      ? 'Sorted: Newest first (click for Oldest first)'
                      : 'Sorted: Oldest first (click for Newest first)'
                  }
                  aria-label={`Sort Studio outputs, currently ${
                    studioSort === 'newest' ? 'newest first' : 'oldest first'
                  }`}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-[#263449] bg-[#111827] px-2 py-0.5 text-[10.5px] font-medium text-[#94A3B8] hover:border-violet-400/45 hover:bg-[#1B2432] hover:text-[#E2E8F0] transition duration-150 cursor-pointer"
                >
                  <svg
                    aria-hidden="true"
                    viewBox="0 0 14 14"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.6"
                    className="h-3 w-3 text-violet-300"
                  >
                    {studioSort === 'newest' ? (
                      <path strokeLinecap="round" strokeLinejoin="round" d="M4.25 2.75v8.5m0 0-2-2m2 2 2-2M8.25 4h3.5M8.25 7h2.5M8.25 10h1.5" />
                    ) : (
                      <path strokeLinecap="round" strokeLinejoin="round" d="M4.25 11.25v-8.5m0 0-2 2m2-2 2 2M8.25 10h3.5M8.25 7h2.5M8.25 4h1.5" />
                    )}
                  </svg>
                  <span>{studioSort === 'newest' ? 'Newest' : 'Oldest'}</span>
                </button>
              )}
            </div>

            {/* Frontend-Only Studio Search Input */}
            {studioCounts.all > 0 && (
              <div className="relative">
                <svg
                  aria-hidden="true"
                  viewBox="0 0 16 16"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[#94A3B8]"
                >
                  <circle cx="7" cy="7" r="4.25" />
                  <path strokeLinecap="round" d="m10.25 10.25 3 3" />
                </svg>

                <input
                  type="text"
                  value={studioSearch}
                  onChange={(e) => setStudioSearch(e.target.value)}
                  placeholder="Search title, source, or type…"
                  aria-label="Search Studio outputs"
                  className="h-7.5 w-full rounded-lg border border-[#263449] bg-[#090D14] pl-8 pr-7 text-xs text-[#E2E8F0] placeholder-[#94A3B8]/70 outline-none transition duration-150 focus:border-violet-400/70 focus:ring-1 focus:ring-violet-400/25"
                />

                {studioSearch && (
                  <button
                    type="button"
                    onClick={() => setStudioSearch('')}
                    title="Clear search"
                    aria-label="Clear search"
                    className="absolute right-1.5 top-1/2 -translate-y-1/2 flex h-5 w-5 items-center justify-center rounded text-[#94A3B8] hover:bg-[#1B2432] hover:text-white transition duration-150 cursor-pointer"
                  >
                    ×
                  </button>
                )}
              </div>
            )}

            {/* Category Filter Tabs: All | Analysis | Presentations | Infographics */}
            <div
              role="tablist"
              aria-label="Filter Studio outputs"
              className="flex items-center gap-1 rounded-xl border border-[#263449] bg-[#090D14] p-1"
            >
              {STUDIO_TABS.map((tab) => {
                const active = studioFilter === tab.id
                const count = studioCounts[tab.id] || 0
                const activeTabCls =
                  ARTIFACT_THEME[tab.id]?.studioTabActive ||
                  'bg-[#2563EB]/18 text-[#E2E8F0] border border-[#3B82F6]/40 shadow-xs'
                return (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    title={count > 0 ? `${tab.label} (${count})` : tab.label}
                    onClick={() => setStudioFilter(tab.id)}
                    className={`flex-auto rounded-lg px-2 py-1 text-[11px] font-medium whitespace-nowrap text-center transition duration-150 cursor-pointer ${
                      active
                        ? activeTabCls
                        : 'text-[#94A3B8] hover:bg-[#1B2432]/60 hover:text-[#E2E8F0] border border-transparent'
                    }`}
                  >
                    {tab.label}
                  </button>
                )
              })}
            </div>
          </div>

          <div className="custom-scroll flex-1 min-h-0 overflow-y-auto px-3.5 py-2.5 space-y-2">
            {/* Distinct Empty States: No outputs vs. No search matches vs. Empty category filter */}
            {filteredStudioItems.length === 0 && (
              <div className="rounded-xl border border-dashed border-[#263449]/80 bg-[#111827]/50 px-3.5 py-4 text-center text-xs text-[#94A3B8]">
                {studioCounts.all === 0 ? (
                  <>
                    <p className="font-medium text-[#E2E8F0]">No Studio outputs yet</p>
                    <p className="mt-1 text-[11px] leading-relaxed text-[#94A3B8]">
                      Generated data analyses, presentations, and infographics will appear here.
                    </p>
                  </>
                ) : studioSearch.trim() ? (
                  <>
                    <p className="font-medium text-[#E2E8F0] truncate">
                      No outputs match “{studioSearch.trim()}”
                    </p>
                    <p className="mt-0.5 text-[11px] text-[#94A3B8]">
                      {studioFilter !== 'all'
                        ? `Searched within ${
                            STUDIO_TABS.find((t) => t.id === studioFilter)?.label || studioFilter
                          }.`
                        : 'Try searching by title, dataset name, or format.'}
                    </p>
                    <div className="mt-2.5 flex flex-wrap items-center justify-center gap-2">
                      <button
                        type="button"
                        onClick={() => setStudioSearch('')}
                        className="rounded-lg border border-[#263449] bg-[#1B2432] px-2.5 py-1 text-[11px] font-medium text-[#E2E8F0] hover:border-violet-400/50 hover:text-white transition duration-150 cursor-pointer"
                      >
                        Clear search
                      </button>
                      {studioFilter !== 'all' && (
                        <button
                          type="button"
                          onClick={() => {
                            setStudioSearch('')
                            setStudioFilter('all')
                          }}
                          className="rounded-lg border border-violet-400/35 bg-violet-500/15 px-2.5 py-1 text-[11px] font-medium text-violet-200 hover:bg-violet-500/25 transition duration-150 cursor-pointer"
                        >
                          Reset all filters
                        </button>
                      )}
                    </div>
                  </>
                ) : (
                  <>
                    <p className="font-medium text-[#E2E8F0]">
                      No{' '}
                      {STUDIO_TABS.find((t) => t.id === studioFilter)?.label.toLowerCase() ||
                        studioFilter}{' '}
                      outputs yet
                    </p>
                    <button
                      type="button"
                      onClick={() => setStudioFilter('all')}
                      className="mt-2 rounded-lg border border-[#263449] bg-[#1B2432] px-2.5 py-1 text-[11px] font-medium text-[#E2E8F0] hover:border-violet-400/50 hover:text-white transition duration-150 cursor-pointer"
                    >
                      View all outputs ({studioCounts.all})
                    </button>
                  </>
                )}
              </div>
            )}

            {filteredStudioItems.map((item) => {
              const rawImg = item.imageUrl
              const resolvedImg =
                rawImg && rawImg.startsWith('/') && !rawImg.startsWith('//')
                  ? `${getBaseUrl()}${rawImg}`
                  : rawImg

              const minuteSig = `${String(item.title || '').toLowerCase()}|${
                fmtStudioTime(item.timestamp, false) || ''
              }`
              const needsSeconds = duplicateTitleMinuteKeys.has(minuteSig)

              const openItem = () => {
                if (item.messageId) {
                  onJumpToMessage?.(item.messageId, item.kind)
                  onCloseMobile?.()
                } else if (resolvedImg) {
                  window.open(resolvedImg, '_blank', 'noopener,noreferrer')
                } else if (
                  item.kind === 'presentation' &&
                  item.status === 'COMPLETED' &&
                  item.presentation
                ) {
                  onDownloadPresentation?.({
                    ...item.presentation,
                    title: item.title || item.presentation.title,
                  })
                }
              }

              return (
                <StudioOutputCard
                  key={item.key}
                  item={item}
                  resolvedImg={resolvedImg}
                  needsSeconds={needsSeconds}
                  onOpen={openItem}
                  onDownloadPresentation={onDownloadPresentation}
                />
              )
            })}
          </div>
        </div>
      </div>
    </aside>
  )
}
