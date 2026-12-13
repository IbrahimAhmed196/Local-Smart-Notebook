import { useEffect, useMemo, useRef, useState } from 'react'
import * as api from '../services/api.js'
import { btnPrimary, displayFileName } from '../ui.js'

// Default mode is 'chat' (when no Studio tool pill is toggled on).
// Clicking an active Studio pill toggles it off and returns to default Chat mode.
const MODES = [
  { id: 'infographic', label: 'Infographic' },
  { id: 'presentation', label: 'Presentation' },
  { id: 'analysis', label: 'Data Analysis' },
]

const DOC_TYPES = new Set(['pdf', 'docx', 'txt'])
const SHEET_TYPES = new Set(['xlsx', 'xlsm', 'xls', 'csv'])

function ModeIcon({ id }) {
  if (id === 'infographic') {
    return (
      <svg aria-hidden="true" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
        <rect x="2.5" y="3" width="13" height="12" rx="2" />
        <circle cx="6.75" cy="7" r="1.2" />
        <path strokeLinecap="round" strokeLinejoin="round" d="m4 12.75 3.25-3 2.5 2.25 2.25-2 2 2.75" />
      </svg>
    )
  }
  if (id === 'presentation') {
    return (
      <svg aria-hidden="true" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
        <rect x="2.5" y="3" width="13" height="9" rx="1.75" />
        <path strokeLinecap="round" strokeLinejoin="round" d="M9 12v3M6.25 15h5.5M6 8.5V7.25M9 8.5V6M12 8.5V6.75" />
      </svg>
    )
  }
  return (
    <svg aria-hidden="true" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5">
      <path strokeLinecap="round" strokeLinejoin="round" d="M3 14.25h12M4.75 11.75l2.75-3 2.25 2 3.5-4.5" />
    </svg>
  )
}

function ChipDocIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" className="h-3.5 w-3.5 shrink-0 text-[#60A5FA]">
      <path strokeLinecap="round" strokeLinejoin="round" d="M4.75 2.25h4.5L12.5 5.5v8a1.25 1.25 0 0 1-1.25 1.25h-6.5A1.25 1.25 0 0 1 3.5 13.5v-10a1.25 1.25 0 0 1 1.25-1.25Z" />
      <path strokeLinecap="round" strokeLinejoin="round" d="M9 2.25V5.5h3.5" />
    </svg>
  )
}

export default function ChatInput({
  disabled,
  sending,
  onSend,
  onUpload,
  uploading,
  uploadStatus, // { state: 'indexing' | 'ready' | 'error', text: string } | null
  accept,
  docs,
  selectedFileIds,
  onChangeSelectedIds,
}) {
  const [text, setText] = useState('')
  const [mode, setMode] = useState('chat')
  const [targetDocId, setTargetDocId] = useState('all')
  const [presOptions, setPresOptions] = useState(null)
  const [presTheme, setPresTheme] = useState('modern')
  const [presSlideCount, setPresSlideCount] = useState('auto')
  const [presImageMode, setPresImageMode] = useState('generate')
  const [targetSheetId, setTargetSheetId] = useState(null)
  const [selectedSheet, setSelectedSheet] = useState('')
  const [schemaInfo, setSchemaInfo] = useState(null)
  const [schemaLoading, setSchemaLoading] = useState(false)
  const [showSchema, setShowSchema] = useState(false)

  const fileRef = useRef(null)
  const blocked = disabled || sending

  const allDocs = docs || []

  // Only text documents (.pdf, .docx, .txt) enter the RAG system; Excel/CSV live in SQLite DB
  const indexedDocs = useMemo(
    () =>
      allDocs.filter(
        (d) =>
          !d.stored_in_db &&
          !SHEET_TYPES.has((d.file_type || '').toLowerCase()) &&
          (d.status === 'COMPLETED' || d.status === 'UPLOADED')
      ),
    [allDocs]
  )

  const documentFiles = useMemo(
    () =>
      allDocs
        .filter((d) => DOC_TYPES.has((d.file_type || '').toLowerCase()))
        .sort((a, b) => b.id - a.id),
    [allDocs]
  )

  const spreadsheetFiles = useMemo(
    () =>
      allDocs
        .filter((d) => SHEET_TYPES.has((d.file_type || '').toLowerCase()))
        .sort((a, b) => b.id - a.id),
    [allDocs]
  )

  // Presentation generator supports both text docs (.pdf, .docx, .txt) and data files (.csv, .xlsx)
  const presentationFiles = useMemo(
    () =>
      allDocs
        .filter((d) => {
          const ext = (d.file_type || '').toLowerCase()
          return DOC_TYPES.has(ext) || SHEET_TYPES.has(ext)
        })
        .sort((a, b) => b.id - a.id),
    [allDocs]
  )

  // Fetch available presentation themes & slide limits once when Presentation mode is selected
  useEffect(() => {
    if (mode !== 'presentation' || presOptions) return
    let cancelled = false
    api
      .getPresentationOptions()
      .then((opts) => {
        if (cancelled || !opts) return
        setPresOptions(opts)
        if (Array.isArray(opts.themes) && opts.themes.length > 0) {
          setPresTheme((cur) => (opts.themes.includes(cur) ? cur : opts.themes[0]))
        }
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [mode, presOptions])

  const slideCountChoices = useMemo(() => {
    const min = presOptions?.min_slides ?? 3
    const max = presOptions?.max_slides ?? 15
    const presets = [4, 6, 8, 10, 12, 15].filter((n) => n >= min && n <= max)
    if (presOptions?.default_slides && !presets.includes(presOptions.default_slides)) {
      presets.push(presOptions.default_slides)
      presets.sort((a, b) => a - b)
    }
    return presets
  }, [presOptions])

  // Keep 'all' valid or reset if a chosen single doc was deleted
  useEffect(() => {
    const pool = mode === 'presentation' ? presentationFiles : documentFiles
    setTargetDocId((cur) => {
      if (cur === 'all') return 'all'
      if (cur != null && pool.some((d) => d.id === Number(cur))) return cur
      return 'all'
    })
  }, [mode, documentFiles, presentationFiles])

  // Auto-select most recently uploaded spreadsheet for Data Analysis
  useEffect(() => {
    setTargetSheetId((cur) => {
      if (cur != null && spreadsheetFiles.some((d) => d.id === cur)) return cur
      return spreadsheetFiles[0]?.id ?? null
    })
  }, [spreadsheetFiles])

  // Reset chosen worksheet when switching target spreadsheet file
  useEffect(() => {
    setSelectedSheet('')
    setSchemaInfo(null)
    setShowSchema(false)
  }, [targetSheetId])

  // Fetch live spreadsheet schema + Excel worksheet list when in Data Analysis mode
  useEffect(() => {
    if (mode !== 'analysis' || !targetSheetId) {
      return
    }
    let cancelled = false
    setSchemaLoading(true)
    api
      .getDocumentAnalysisSchema(targetSheetId, {
        sheet: selectedSheet || null,
      })
      .then((info) => {
        if (cancelled) return
        setSchemaInfo(info)
        if (!selectedSheet && info.active_sheet) {
          setSelectedSheet(info.active_sheet)
        }
      })
      .catch(() => {
        if (!cancelled) setSchemaInfo(null)
      })
      .finally(() => {
        if (!cancelled) setSchemaLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [mode, targetSheetId, selectedSheet])

  const selectedSet = useMemo(() => new Set(selectedFileIds || []), [selectedFileIds])
  const selectedIndexedDocs = useMemo(
    () => indexedDocs.filter((d) => selectedSet.has(d.id)),
    [indexedDocs, selectedSet]
  )

  const allIndexedSelected =
    indexedDocs.length > 0 && selectedIndexedDocs.length === indexedDocs.length

  const removeSelectedChip = (id) => {
    onChangeSelectedIds?.((selectedFileIds || []).filter((fid) => fid !== id))
  }

  const selectAllIndexed = () => {
    onChangeSelectedIds?.(indexedDocs.map((d) => d.id))
  }

  const placeholder = useMemo(() => {
    if (disabled) return 'Select or create a notebook first…'
    if (mode === 'infographic') {
      return 'Describe the topic or visual focus for your infographic…'
    }
    if (mode === 'presentation') {
      return 'Describe the topic or outline for your slide presentation…'
    }
    if (mode === 'analysis') {
      return 'Ask for insights, summary tables, or charts from this spreadsheet…'
    }
    if (selectedIndexedDocs.length === 0) {
      return 'Ask anything (Pure Chat mode — no files selected)…'
    }
    return 'Ask a question across your selected chat files…'
  }, [disabled, mode, selectedIndexedDocs.length])

  const submit = async (e) => {
    e.preventDefault()
    const value = text.trim()
    if (!value || blocked) return

    const singleFileId =
      mode === 'infographic' || mode === 'presentation'
        ? targetDocId === 'all'
          ? null
          : Number(targetDocId)
        : mode === 'analysis'
          ? targetSheetId
          : null

    const ok = await onSend(value, {
      mode,
      singleFileId,
      sheet: mode === 'analysis' ? selectedSheet || null : null,
      presentationOptions:
        mode === 'presentation'
          ? {
              theme: presTheme || 'classic',
              numSlides: presSlideCount === 'auto' ? 'auto' : Number(presSlideCount),
              imageMode: presImageMode || 'generate',
            }
          : null,
    })
    if (ok) setText('')
  }

  return (
    <form
      onSubmit={submit}
      className="rounded-2xl border border-[#263449] bg-[#111827] p-3 shadow-xl shadow-black/40 space-y-2.5 transition-colors duration-150 focus-within:border-[#3B82F6]/65"
    >
      {/* Section A: Studio Mode Selection Pills + Upload Status */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Studio tools">
          {MODES.map((m) => {
            const active = mode === m.id
            const activePillCls =
              m.id === 'presentation'
                ? 'border-[#3B82F6]/65 bg-[#2563EB]/20 text-[#DBEAFE] shadow-xs'
                : m.id === 'analysis'
                  ? 'border-[#10B981]/65 bg-[#10B981]/[0.14] text-[#D1FAE5] shadow-xs'
                  : 'border-violet-400/60 bg-violet-500/20 text-violet-100 shadow-xs'
            const activeIconCls =
              m.id === 'presentation'
                ? 'text-[#60A5FA]'
                : m.id === 'analysis'
                  ? 'text-[#34D399]'
                  : 'text-violet-300'
            return (
              <button
                key={m.id}
                type="button"
                aria-pressed={active}
                disabled={blocked}
                title={active ? `Exit ${m.label} and return to Chat` : `Switch to ${m.label}`}
                onClick={() => setMode((cur) => (cur === m.id ? 'chat' : m.id))}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition duration-150 cursor-pointer disabled:opacity-40 ${
                  active
                    ? activePillCls
                    : 'border-[#263449] bg-[#1B2432]/80 text-[#94A3B8] hover:border-[#3B82F6]/50 hover:bg-[#1B2432] hover:text-[#E2E8F0]'
                }`}
              >
                <span className={active ? activeIconCls : 'text-[#94A3B8]'}>
                  <ModeIcon id={m.id} />
                </span>
                <span>{m.label}</span>
                {active && (
                  <span aria-hidden="true" className="ml-0.5 opacity-80 hover:opacity-100 hover:text-white">
                    ×
                  </span>
                )}
              </button>
            )
          })}
        </div>

        {uploadStatus && (
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
              uploadStatus.state === 'indexing'
                ? 'border-amber-500/40 bg-amber-500/12 text-amber-300'
                : uploadStatus.state === 'error'
                  ? 'border-red-500/40 bg-red-500/12 text-red-300'
                  : 'border-emerald-500/40 bg-emerald-500/12 text-emerald-300'
            }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                uploadStatus.state === 'indexing'
                  ? 'bg-amber-400 animate-pulse'
                  : uploadStatus.state === 'error'
                    ? 'bg-red-400'
                    : 'bg-emerald-400'
              }`}
            />
            <span className="max-w-[220px] sm:max-w-xs truncate">{uploadStatus.text}</span>
          </span>
        )}
      </div>

      {/* Section B: Selected Sources & Mode Target Context */}
      <div className="flex flex-wrap items-center gap-1.5 min-h-6 text-xs border-t border-[#263449]/60 pt-2">
        {mode === 'chat' && (
          <>
            {selectedIndexedDocs.length === 0 ? (
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-md border border-[#263449] bg-[#1B2432]/75 px-2.5 py-1 text-[11px] font-medium text-[#94A3B8]">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#94A3B8]" />
                  <span>Pure Chat Mode (no files selected)</span>
                </span>
                {indexedDocs.length > 0 && (
                  <button
                    type="button"
                    onClick={selectAllIndexed}
                    className="text-[11px] font-medium text-[#3B82F6] hover:text-[#60A5FA] transition duration-150 cursor-pointer"
                  >
                    Select all ({indexedDocs.length}) files
                  </button>
                )}
                {indexedDocs.length === 0 && spreadsheetFiles.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setMode('analysis')}
                    className="text-[11px] font-medium text-[#34D399] hover:text-[#6EE7B7] transition duration-150 cursor-pointer"
                  >
                    Switch to Data Analysis →
                  </button>
                )}
              </div>
            ) : allIndexedSelected ? (
              <span className="inline-flex items-center gap-1.5 rounded-md border border-[#3B82F6]/45 bg-[#3B82F6]/12 px-2.5 py-1 text-xs font-medium text-[#E2E8F0]">
                <ChipDocIcon />
                <span>All Chat Sources ({indexedDocs.length})</span>
                <button
                  type="button"
                  onClick={() => onChangeSelectedIds?.([])}
                  title="Clear selection to switch to Pure Chat Mode"
                  className="ml-1 rounded px-0.5 text-[#94A3B8] hover:bg-[#263449] hover:text-white transition duration-150 cursor-pointer"
                >
                  ×
                </button>
              </span>
            ) : (
              <>
                {selectedIndexedDocs.map((d) => (
                  <span
                    key={d.id}
                    className="inline-flex items-center gap-1.5 rounded-md border border-[#3B82F6]/45 bg-[#3B82F6]/12 px-2 py-0.5 text-xs text-[#E2E8F0]"
                  >
                    <ChipDocIcon />
                    <span className="max-w-[160px] sm:max-w-[220px] truncate">{displayFileName(d.filename)}</span>
                    <button
                      type="button"
                      onClick={() => removeSelectedChip(d.id)}
                      aria-label={`Deselect ${d.filename}`}
                      className="ml-0.5 rounded px-0.5 text-[#94A3B8] hover:bg-[#263449] hover:text-white transition duration-150 cursor-pointer"
                    >
                      ×
                    </button>
                  </span>
                ))}
                <button
                  type="button"
                  onClick={selectAllIndexed}
                  className="ml-1 text-[11px] font-medium text-[#3B82F6] hover:text-[#60A5FA] transition duration-150 cursor-pointer"
                >
                  Select all ({indexedDocs.length})
                </button>
              </>
            )}
          </>
        )}

        {mode === 'infographic' && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[#94A3B8] font-medium">Target document:</span>
            {documentFiles.length > 0 ? (
              <select
                value={targetDocId ?? 'all'}
                onChange={(e) =>
                  setTargetDocId(e.target.value === 'all' ? 'all' : Number(e.target.value))
                }
                disabled={blocked}
                aria-label="Target document"
                className="max-w-xs sm:max-w-sm truncate rounded-lg border border-[#263449] bg-[#090D14] px-2.5 py-1 text-xs text-[#E2E8F0] outline-none transition duration-150 focus:border-[#3B82F6]"
              >
                <option value="all">
                  All chat documents ({documentFiles.length})
                </option>
                {documentFiles.map((d) => (
                  <option key={d.id} value={d.id}>
                    {displayFileName(d.filename)} ({d.file_type.toUpperCase()})
                  </option>
                ))}
              </select>
            ) : (
              <span className="text-amber-300">
                Upload a .pdf, .docx, or .txt file first (or enter full report text below).
              </span>
            )}
          </div>
        )}

        {mode === 'presentation' && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[#94A3B8] font-medium">Sources:</span>
            {presentationFiles.length > 0 ? (
              <>
                <select
                  value={targetDocId ?? 'all'}
                  onChange={(e) =>
                    setTargetDocId(e.target.value === 'all' ? 'all' : Number(e.target.value))
                  }
                  disabled={blocked}
                  aria-label="Presentation sources"
                  className="max-w-xs sm:max-w-sm truncate rounded-lg border border-[#263449] bg-[#090D14] px-2.5 py-1 text-xs text-[#E2E8F0] outline-none transition duration-150 focus:border-[#3B82F6]"
                >
                  <option value="all">
                    All chat files ({presentationFiles.length})
                  </option>
                  {presentationFiles.map((d) => (
                    <option key={d.id} value={d.id}>
                      {displayFileName(d.filename)} ({d.file_type.toUpperCase()})
                    </option>
                  ))}
                </select>

                <div className="flex items-center gap-1.5">
                  <span className="text-[#94A3B8]">Slides:</span>
                  <select
                    value={presSlideCount}
                    onChange={(e) => setPresSlideCount(e.target.value)}
                    disabled={blocked}
                    aria-label="Number of slides"
                    className="rounded-lg border border-[#263449] bg-[#090D14] px-2 py-1 text-xs text-[#E2E8F0] outline-none transition duration-150 focus:border-[#3B82F6]"
                  >
                    {presOptions?.supports_auto_slide_count !== false && (
                      <option value="auto">Auto</option>
                    )}
                    {slideCountChoices.map((n) => (
                      <option key={n} value={String(n)}>
                        {n} slides
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex items-center gap-1.5">
                  <span className="text-[#94A3B8]">Theme:</span>
                  <select
                    value={presTheme}
                    onChange={(e) => setPresTheme(e.target.value)}
                    disabled={blocked}
                    aria-label="Presentation theme"
                    className="rounded-lg border border-[#263449] bg-[#090D14] px-2 py-1 text-xs capitalize text-[#E2E8F0] outline-none transition duration-150 focus:border-[#3B82F6]"
                  >
                    {(presOptions?.themes || ['modern', 'classic', 'warm']).map((t) => (
                      <option key={t} value={t}>
                        {t.charAt(0).toUpperCase() + t.slice(1)}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex items-center gap-1.5">
                  <span className="text-[#94A3B8]">Images:</span>
                  <select
                    value={presImageMode}
                    onChange={(e) => setPresImageMode(e.target.value)}
                    disabled={blocked}
                    aria-label="Presentation images"
                    className="rounded-lg border border-[#263449] bg-[#090D14] px-2 py-1 text-xs text-[#E2E8F0] outline-none transition duration-150 focus:border-[#3B82F6]"
                  >
                    <option value="generate">AI Images</option>
                    <option value="none">No Images</option>
                  </select>
                </div>
              </>
            ) : (
              <span className="text-amber-300">
                Upload a document (.pdf, .docx, .txt) or spreadsheet (.csv, .xlsx) into this chat first.
              </span>
            )}
          </div>
        )}

        {mode === 'analysis' && (
          <div className="w-full space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[#94A3B8] font-medium">Target spreadsheet:</span>
              {spreadsheetFiles.length > 0 ? (
                <>
                  <select
                    value={targetSheetId ?? ''}
                    onChange={(e) => setTargetSheetId(e.target.value ? Number(e.target.value) : null)}
                    disabled={blocked}
                    aria-label="Target spreadsheet"
                    className="max-w-xs sm:max-w-sm truncate rounded-lg border border-[#263449] bg-[#090D14] px-2.5 py-1 text-xs text-[#E2E8F0] outline-none transition duration-150 focus:border-[#3B82F6]"
                  >
                    {spreadsheetFiles.map((d) => (
                      <option key={d.id} value={d.id}>
                        {displayFileName(d.filename)} ({d.file_type.toUpperCase()})
                      </option>
                    ))}
                  </select>

                  {schemaInfo?.sheets?.length > 1 && (
                    <div className="flex items-center gap-1.5">
                      <span className="text-[#94A3B8]">Sheet:</span>
                      <select
                        value={selectedSheet || schemaInfo.active_sheet || ''}
                        onChange={(e) => setSelectedSheet(e.target.value)}
                        disabled={blocked}
                        aria-label="Excel worksheet"
                        className="max-w-[160px] truncate rounded-lg border border-[#263449] bg-[#090D14] px-2 py-1 text-xs text-[#E2E8F0] outline-none transition duration-150 focus:border-[#3B82F6]"
                      >
                        {schemaInfo.sheets.map((s) => (
                          <option key={s} value={s}>
                            {s}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  {schemaLoading ? (
                    <span className="text-[11px] text-[#94A3B8]">Reading schema…</span>
                  ) : schemaInfo ? (
                    <>
                      <span className="rounded-md border border-[#263449] bg-[#090D14] px-2 py-0.5 text-[11px] text-[#94A3B8]">
                        {schemaInfo.rows.toLocaleString()} rows × {schemaInfo.columns.length} cols
                      </span>
                      <button
                        type="button"
                        onClick={() => setShowSchema((v) => !v)}
                        className={`rounded-md border px-2 py-0.5 text-[11px] font-medium transition duration-150 cursor-pointer ${
                          showSchema
                            ? 'border-[#3B82F6] bg-[#3B82F6]/20 text-white'
                            : 'border-[#263449] bg-[#090D14] text-[#60A5FA] hover:border-[#3B82F6] hover:text-white'
                        }`}
                      >
                        {showSchema ? 'Hide Schema' : 'Preview Schema'}
                      </button>
                    </>
                  ) : null}
                </>
              ) : (
                <span className="text-amber-300">
                  Upload a .xlsx or .csv spreadsheet to run Data Analysis.
                </span>
              )}
            </div>

            {showSchema && schemaInfo?.schema && (
              <pre className="custom-scroll max-h-40 overflow-auto rounded-xl border border-[#263449] bg-[#090D14] p-2.5 font-mono text-[11px] leading-relaxed text-[#E2E8F0]">
                {schemaInfo.schema}
              </pre>
            )}
          </div>
        )}
      </div>

      {/* Section C: Attach Button + Auto-Resizing Message Input + Send Button */}
      <div className="flex items-end gap-2">
        {onUpload && (
          <>
            <input
              ref={fileRef}
              type="file"
              multiple
              accept={accept}
              className="hidden"
              onChange={(e) => {
                const picked = Array.from(e.target.files || [])
                if (picked.length) onUpload(picked)
                e.target.value = ''
              }}
            />

            <button
              type="button"
              onClick={() => fileRef.current?.click()}
              disabled={disabled || uploading}
              aria-label="Upload source files"
              title="Attach files (.pdf, .docx, .txt, .xlsx, .csv)"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#263449] bg-[#1B2432] text-[#E2E8F0] transition duration-150 hover:border-[#3B82F6] hover:bg-[#263449] hover:text-white disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
            >
              {uploading ? (
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-[#3B82F6] border-t-transparent" />
              ) : (
                <svg
                  aria-hidden="true"
                  viewBox="0 0 20 20"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.9"
                  className="h-4.5 w-4.5"
                >
                  <path strokeLinecap="round" strokeLinejoin="round" d="M10 4.25v11.5M4.25 10h11.5" />
                </svg>
              )}
            </button>
          </>
        )}

        <textarea
          rows={1}
          value={text}
          disabled={blocked}
          placeholder={placeholder}
          onChange={(e) => {
            setText(e.target.value)
            e.target.style.height = 'auto'
            e.target.style.height = `${Math.min(e.target.scrollHeight, 152)}px`
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              e.currentTarget.form?.requestSubmit()
            }
          }}
          className="custom-scroll min-w-0 flex-1 max-h-38 resize-none overflow-y-auto rounded-xl border border-[#263449] bg-[#090D14] px-3.5 py-2.5 text-sm text-[#E2E8F0] outline-none placeholder:text-[#94A3B8]/80 transition duration-150 focus:border-[#3B82F6] focus:ring-2 focus:ring-[#3B82F6]/20 disabled:cursor-not-allowed disabled:opacity-50"
        />

        <button
          type="submit"
          disabled={blocked || !text.trim() || (mode === 'analysis' && !targetSheetId)}
          className={`${btnPrimary} h-10 shrink-0 rounded-xl px-4`}
        >
          <span>
            {sending
              ? mode === 'chat'
                ? 'Sending…'
                : 'Generating…'
              : 'Send'}
          </span>
          {!sending && (
            <svg
              aria-hidden="true"
              viewBox="0 0 18 18"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              className="h-3.5 w-3.5"
            >
              <path strokeLinecap="round" strokeLinejoin="round" d="M3.25 9h11.5M10.25 4.5 14.75 9l-4.5 4.5" />
            </svg>
          )}
        </button>
      </div>
    </form>
  )
}
