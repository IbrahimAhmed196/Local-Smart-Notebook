import { useEffect, useMemo, useRef, useState } from 'react'
import { getBaseUrl } from '../services/api.js'
import { btnPrimary } from '../ui.js'

const fmtSize = (b) =>
  b < 1024 * 1024 ? `${(b / 1024).toFixed(1)} KB` : `${(b / 1024 / 1024).toFixed(1)} MB`

const STATUS_STYLE = {
  COMPLETED: 'bg-[#2563EB]/20 text-[#60A5FA] border border-[#3B82F6]/45',
  PROCESSING: 'bg-amber-500/15 text-amber-300 border border-amber-500/40',
  QUEUED: 'bg-amber-500/15 text-amber-300 border border-amber-500/40',
  UPLOADED: 'bg-[#2563EB]/15 text-[#93C5FD] border border-[#3B82F6]/35',
  FAILED: 'bg-red-500/15 text-red-300 border border-red-500/40',
}

const STATUS_TEXT = {
  COMPLETED: 'Indexed',
  PROCESSING: 'Processing',
  QUEUED: 'Processing',
  UPLOADED: 'Auto-Index',
  FAILED: 'Failed',
}

const SHEET_EXTS = new Set(['csv', 'xlsx', 'xlsm', 'xls'])
const isSpreadsheetDoc = (d) =>
  Boolean(d?.stored_in_db || SHEET_EXTS.has((d?.file_type || '').toLowerCase()))
const isUsableDoc = (d) =>
  !isSpreadsheetDoc(d) && (d.status === 'COMPLETED' || d.status === 'UPLOADED')

function FileTypeBadge({ ext }) {
  const label = (ext || 'file').toUpperCase().slice(0, 4)
  return (
    <span className="inline-flex h-6 min-w-8 shrink-0 items-center justify-center rounded-md border border-[#262B38] bg-[#09090B] px-1.5 text-[10px] font-bold tracking-wider text-[#9CA3AF]">
      {label}
    </span>
  )
}

export default function SourcesSidebar({
  notebook,
  conversation,
  docs,
  loading,
  error,
  uploading,
  uploadingName,
  accept,
  selectedFileIds,
  onChangeSelectedIds,
  onUpload,
  onReindex,
  onDownload,
  onDelete,
  onRefresh,
  studioItems,
  onDownloadPresentation,
  onJumpToMessage,
}) {
  const fileInputRef = useRef(null)
  const selectAllRef = useRef(null)
  const [reindexingId, setReindexingId] = useState(null)

  const allDocs = docs || []

  // Every COMPLETED or UPLOADED file in the notebook is available across all chats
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
    <aside className="h-full w-76 shrink-0 border-l border-[#1F2430] bg-[#111318] flex flex-col overflow-hidden">
      {/* Pinned Header */}
      <div className="shrink-0 flex items-center justify-between gap-2 border-b border-[#1F2430] px-4 py-3.5">
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold text-white">
            Chat Sources &amp; Studio
          </h2>
          <p className="truncate text-[11px] text-[#9CA3AF]">
            {conversation
              ? `Private to "${conversation.title}"`
              : 'New chat — files are not shared across chats'}
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          disabled={!notebook || loading}
          title="Refresh sources"
          className="rounded-md px-2 py-1 text-xs text-[#9CA3AF] hover:bg-[#161922] hover:text-white disabled:opacity-40 cursor-pointer"
        >
          ↻
        </button>
      </div>

      {/* Top Section: Notebook Sources */}
      <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
        <div className="shrink-0 p-3 space-y-2.5 border-b border-[#1F2430]">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept={accept}
            className="hidden"
            onChange={(e) => {
              const picked = Array.from(e.target.files || [])
              if (picked.length) onUpload?.(picked)
              e.target.value = ''
            }}
          />

          <button
            type="button"
            disabled={!notebook || uploading}
            onClick={() => fileInputRef.current?.click()}
            className={`${btnPrimary} w-full flex items-center justify-center gap-2 py-2.5`}
          >
            {uploading ? (
              <>
                <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white border-t-transparent" />
                <span className="truncate">Indexing {uploadingName || 'source'}…</span>
              </>
            ) : (
              <>
                <span className="text-base leading-none">+</span>
                <span>Upload Source</span>
              </>
            )}
          </button>

          {/* Master Select All Bar (RAG documents only; spreadsheets are DB-only) */}
          {notebook && selectableDocs.length > 0 && (
            <div className="flex items-center justify-between gap-2 rounded-lg border border-[#262B38] bg-[#14171F] px-2.5 py-1.5 text-xs">
              <label className="flex items-center gap-2 cursor-pointer select-none text-[#F4F4F5] font-medium">
                <input
                  ref={selectAllRef}
                  type="checkbox"
                  checked={allChecked}
                  disabled={selectableDocs.length === 0}
                  onChange={handleToggleAll}
                  className="h-4 w-4 rounded border-[#262B38] bg-[#09090B] accent-[#2563EB] cursor-pointer disabled:opacity-40"
                />
                <span>Select All RAG ({selectableDocs.length})</span>
              </label>
              <span className="text-[11px] text-[#9CA3AF]">
                {checkedCount}/{selectableDocs.length} connected
              </span>
            </div>
          )}
        </div>

        {/* Independently Scrollable Sources List */}
        <div className="custom-scroll flex-1 min-h-0 overflow-y-auto p-3 space-y-2">
          {!notebook && (
            <p className="text-xs text-[#9CA3AF] text-center py-6">
              Select or create a notebook on the left to manage sources.
            </p>
          )}

          {error && (
            <p className="rounded-lg border border-red-500/40 bg-red-950/60 px-2.5 py-2 text-xs text-red-200">
              ✕ {error}
            </p>
          )}

          {uploading && uploadingName && (
            <div className="rounded-xl border border-amber-500/40 bg-[#161922] p-2.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="truncate font-medium text-white">{uploadingName}</span>
                <span className="inline-flex shrink-0 items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                  <span className="h-1.5 w-1.5 animate-ping rounded-full bg-amber-300" />
                  Processing
                </span>
              </div>
              <p className="mt-1 text-[11px] text-[#9CA3AF]">
                {SHEET_EXTS.has((uploadingName.split('.').pop() || '').toLowerCase())
                  ? 'Saving spreadsheet directly into SQLite database…'
                  : 'Extracting, chunking & embedding into ChromaDB…'}
              </p>
            </div>
          )}

          {notebook && allDocs.length === 0 && !loading && !uploading && (
            <div className="rounded-xl border border-dashed border-[#262B38] px-3 py-6 text-center text-xs text-[#9CA3AF]">
              This chat has no files yet. Upload sources above or drop files into chat — files are private to each chat.
            </div>
          )}

          {allDocs.map((d) => {
            const isSheet = isSpreadsheetDoc(d)
            const usable = isUsableDoc(d)
            const isChecked = usable && selectedSet.has(d.id)
            const isBusy = reindexingId === d.id

            return (
              <div
                key={d.id}
                style={isChecked ? { backgroundColor: 'rgba(37, 99, 235, 0.12)' } : undefined}
                className={`group rounded-xl border p-2.5 text-xs transition-all ${
                  isChecked
                    ? 'border-[#3B82F6]'
                    : 'border-[#262B38] bg-[#161922] hover:border-[#3B82F6]/50'
                }`}
              >
                <div className="flex items-start gap-2.5">
                  {isSheet ? (
                    <span
                      title="Saved directly in SQLite database for Data Analysis (not sent to RAG)"
                      className="mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md border border-[#3B82F6]/40 bg-[#2563EB]/15 text-[11px] text-[#60A5FA]"
                    >
                      📊
                    </span>
                  ) : (
                    <input
                      type="checkbox"
                      checked={isChecked}
                      disabled={!usable}
                      onChange={() => handleToggleOne(d)}
                      aria-label={`Select ${d.filename}`}
                      className="mt-1 h-4 w-4 shrink-0 rounded border-[#262B38] bg-[#09090B] accent-[#2563EB] cursor-pointer disabled:cursor-not-allowed disabled:opacity-35"
                    />
                  )}

                  <div
                    onClick={() => usable && handleToggleOne(d)}
                    className={`min-w-0 flex-1 ${usable ? 'cursor-pointer' : ''}`}
                  >
                    <div className="flex items-start justify-between gap-1.5">
                      <span className="font-medium text-white break-all leading-snug">
                        {d.filename}
                      </span>
                      <span
                        className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] ${
                          isSheet
                            ? STATUS_STYLE.COMPLETED
                            : STATUS_STYLE[d.status] || STATUS_STYLE.UPLOADED
                        }`}
                      >
                        {isSheet
                          ? 'Saved in DB'
                          : isBusy
                            ? 'Processing'
                            : STATUS_TEXT[d.status] || d.status}
                      </span>
                    </div>

                    <div className="mt-1.5 flex items-center justify-between gap-2 text-[11px] text-[#9CA3AF]">
                      <span className="flex items-center gap-1.5">
                        <FileTypeBadge ext={d.file_type} />
                        <span>{fmtSize(d.file_size)}</span>
                      </span>

                      <span className="flex items-center gap-2 opacity-80 group-hover:opacity-100">
                        {!isSheet && d.status !== 'COMPLETED' && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={(e) => {
                              e.stopPropagation()
                              triggerReindex(d)
                            }}
                            className="font-semibold text-[#3B82F6] hover:text-white cursor-pointer"
                          >
                            {isBusy ? '…' : 'Index'}
                          </button>
                        )}
                        <button
                          type="button"
                          title="Download original file"
                          onClick={(e) => {
                            e.stopPropagation()
                            onDownload?.(d)
                          }}
                          className="hover:text-white cursor-pointer"
                        >
                          ↓
                        </button>
                        <button
                          type="button"
                          title="Delete source"
                          onClick={(e) => {
                            e.stopPropagation()
                            onDelete?.(d)
                          }}
                          className="hover:text-red-400 cursor-pointer"
                        >
                          ✕
                        </button>
                      </span>
                    </div>

                    {d.error && (
                      <p className="mt-1.5 text-[11px] text-red-300 line-clamp-2">{d.error}</p>
                    )}
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      </div>

      {/* Pinned Bottom Section: Studio Outputs */}
      <div className="shrink-0 border-t border-[#1F2430] bg-[#14171F] max-h-52 flex flex-col overflow-hidden">
        <div className="shrink-0 flex items-center justify-between px-4 py-2.5 border-b border-[#1F2430]">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#9CA3AF]">
            Studio Outputs ({studioItems?.length || 0})
          </span>
        </div>

        <div className="custom-scroll flex-1 min-h-0 overflow-y-auto p-3 space-y-1.5">
          {(!studioItems || studioItems.length === 0) && (
            <p className="text-[11px] text-[#9CA3AF] py-2 text-center">
              Generated infographics, presentations, and data reports appear here.
            </p>
          )}

          {(studioItems || []).map((item) => {
            const icon =
              item.kind === 'infographic'
                ? '🎨'
                : item.kind === 'presentation'
                  ? '📊'
                  : '📈'
            const rawImg = item.imageUrl
            const resolvedImg =
              rawImg && rawImg.startsWith('/') && !rawImg.startsWith('//')
                ? `${getBaseUrl()}${rawImg}`
                : rawImg

            return (
              <div
                key={item.key}
                className="flex items-center justify-between gap-2 rounded-lg border border-[#262B38] bg-[#161922] px-2.5 py-2 text-xs hover:border-[#3B82F6]/60 transition"
              >
                <button
                  type="button"
                  onClick={() => {
                    if (item.messageId) {
                      onJumpToMessage?.(item.messageId)
                    } else if (resolvedImg) {
                      window.open(resolvedImg, '_blank', 'noopener,noreferrer')
                    }
                  }}
                  className="flex min-w-0 flex-1 items-center gap-2 text-left cursor-pointer"
                >
                  <span className="shrink-0 text-sm">{icon}</span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium text-white">
                      {item.title}
                    </span>
                    <span className="block truncate text-[10px] text-[#9CA3AF]">
                      {item.subtitle}
                    </span>
                  </span>
                </button>

                {item.kind === 'presentation' && item.status === 'COMPLETED' && item.presentation && (
                  <button
                    type="button"
                    onClick={() => onDownloadPresentation?.(item.presentation)}
                    className="shrink-0 rounded-md bg-[#2563EB] px-2 py-1 text-[11px] font-semibold text-white hover:bg-[#1D4ED8] cursor-pointer"
                  >
                    .pptx ↓
                  </button>
                )}

                {item.kind === 'presentation' && item.status !== 'COMPLETED' && (
                  <span className="shrink-0 rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[10px] text-amber-300">
                    {item.status}
                  </span>
                )}

                {(item.kind === 'infographic' || item.kind === 'analysis') && resolvedImg && (
                  <a
                    href={resolvedImg}
                    download={item.kind === 'analysis' ? 'analysis-chart.png' : 'infographic.png'}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="shrink-0 rounded-md bg-[#2563EB] px-2 py-1 text-[11px] font-semibold text-white hover:bg-[#1D4ED8]"
                  >
                    .png ↓
                  </a>
                )}
              </div>
            )
          })}
        </div>
      </div>
    </aside>
  )
}
