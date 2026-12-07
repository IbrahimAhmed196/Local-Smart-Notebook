import { useEffect, useMemo, useRef, useState } from 'react'
import * as api from '../services/api.js'
import { btnPrimary } from '../ui.js'

// Default mode is 'chat' (when no tool pill is toggled on).
// Clicking an active tool pill toggles it off and returns to default Chat mode.
const MODES = [
  { id: 'infographic', label: 'Infographic', icon: '🎨' },
  { id: 'presentation', label: 'Presentation', icon: '📊' },
  { id: 'analysis', label: 'Data Analysis', icon: '📈' },
]

const DOC_TYPES = new Set(['pdf', 'docx', 'txt'])
const SHEET_TYPES = new Set(['xlsx', 'xlsm', 'xls', 'csv'])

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

  // Keep 'all' (all notebook documents) valid or reset if a chosen single doc was deleted
  useEffect(() => {
    setTargetDocId((cur) => {
      if (cur === 'all') return 'all'
      if (cur != null && documentFiles.some((d) => d.id === Number(cur))) return cur
      return 'all'
    })
  }, [documentFiles])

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
      return 'Describe the topic or instructions for your infographic...'
    }
    if (mode === 'presentation') {
      return 'Describe the topic or instructions for your presentation...'
    }
    if (mode === 'analysis') {
      return 'Ask for insights, summaries, or charts from this spreadsheet...'
    }
    if (selectedIndexedDocs.length === 0) {
      return 'Ask anything (Pure Chat mode — no files selected)...'
    }
    return 'Ask a question strictly across your selected sources...'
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
    })
    if (ok) setText('')
  }

  return (
    <form
      onSubmit={submit}
      className="rounded-2xl border border-[#1F2430] bg-[#14171F] p-3 shadow-xl shadow-black/50 space-y-2.5"
    >
      {/* Top Row: Optional Tool Mode Pills (Chat is the default when none is active) + Upload Status */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Studio tools">
          {MODES.map((m) => {
            const active = mode === m.id
            return (
              <button
                key={m.id}
                type="button"
                aria-pressed={active}
                disabled={blocked}
                title={active ? `Exit ${m.label} and return to Chat` : `Switch to ${m.label}`}
                onClick={() => setMode((cur) => (cur === m.id ? 'chat' : m.id))}
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold transition cursor-pointer disabled:opacity-40 ${
                  active
                    ? 'border-[#3B82F6] bg-[#2563EB] text-white shadow-sm'
                    : 'border-[#262B38] bg-[#161922] text-[#9CA3AF] hover:border-[#3B82F6]/50 hover:text-white'
                }`}
              >
                <span aria-hidden="true">{m.icon}</span>
                <span>{m.label}</span>
                {active && (
                  <span aria-hidden="true" className="ml-0.5 text-white/80 hover:text-white">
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
                ? 'border-amber-500/40 bg-amber-500/15 text-amber-300'
                : uploadStatus.state === 'error'
                  ? 'border-red-500/40 bg-red-500/15 text-red-300'
                  : 'border-[#3B82F6]/50 bg-[#2563EB]/20 text-[#60A5FA]'
            }`}
          >
            <span>
              {uploadStatus.state === 'indexing'
                ? '⏳'
                : uploadStatus.state === 'error'
                  ? '✕'
                  : '✅'}
            </span>
            <span className="max-w-[220px] truncate">{uploadStatus.text}</span>
          </span>
        )}
      </div>

      {/* Dynamic Context Bar per Mode */}
      <div className="flex flex-wrap items-center gap-1.5 min-h-6 text-xs">
        {mode === 'chat' && (
          <>
            {selectedIndexedDocs.length === 0 ? (
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-lg border border-[#262B38] bg-[#161922] px-2.5 py-1 text-xs font-medium text-[#F4F4F5]">
                  <span>💬</span>
                  <span>Pure Chat Mode (no files selected)</span>
                </span>
                {indexedDocs.length > 0 && (
                  <button
                    type="button"
                    onClick={selectAllIndexed}
                    className="text-[11px] font-semibold text-[#60A5FA] hover:text-white underline cursor-pointer"
                  >
                    Select all ({indexedDocs.length}) for RAG
                  </button>
                )}
                {indexedDocs.length === 0 && spreadsheetFiles.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setMode('analysis')}
                    className="text-[11px] font-semibold text-[#60A5FA] hover:text-white underline cursor-pointer"
                  >
                    Switch to 📈 Data Analysis →
                  </button>
                )}
              </div>
            ) : allIndexedSelected ? (
              <span className="inline-flex items-center gap-1.5 rounded-lg border border-[#3B82F6]/50 bg-[#2563EB]/15 px-2.5 py-1 text-xs font-medium text-white">
                <span>📚</span>
                <span>All Chat Sources ({indexedDocs.length})</span>
                <button
                  type="button"
                  onClick={() => onChangeSelectedIds?.([])}
                  title="Clear selection to switch to Pure Chat Mode"
                  className="ml-1 text-[#9CA3AF] hover:text-white cursor-pointer"
                >
                  ×
                </button>
              </span>
            ) : (
              <>
                {selectedIndexedDocs.map((d) => (
                  <span
                    key={d.id}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#3B82F6] bg-[#2563EB]/15 px-2 py-0.5 text-xs text-white"
                  >
                    <span>📄</span>
                    <span className="max-w-[160px] truncate">{d.filename}</span>
                    <button
                      type="button"
                      onClick={() => removeSelectedChip(d.id)}
                      aria-label={`Deselect ${d.filename}`}
                      className="ml-0.5 text-[#9CA3AF] hover:text-white cursor-pointer"
                    >
                      ×
                    </button>
                  </span>
                ))}
                <button
                  type="button"
                  onClick={selectAllIndexed}
                  className="ml-1 text-[11px] font-medium text-[#3B82F6] hover:text-white cursor-pointer"
                >
                  Select all ({indexedDocs.length})
                </button>
              </>
            )}
          </>
        )}

        {(mode === 'infographic' || mode === 'presentation') && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[#9CA3AF]">Target document:</span>
            {documentFiles.length > 0 ? (
              <select
                value={targetDocId ?? 'all'}
                onChange={(e) =>
                  setTargetDocId(e.target.value === 'all' ? 'all' : Number(e.target.value))
                }
                disabled={blocked}
                aria-label="Target document"
                className="max-w-xs truncate rounded-lg border border-[#262B38] bg-[#09090B] px-2.5 py-1 text-xs text-white outline-none focus:border-[#3B82F6]"
              >
                <option value="all">
                  📚 All chat documents ({documentFiles.length})
                </option>
                {documentFiles.map((d) => (
                  <option key={d.id} value={d.id}>
                    📄 {d.filename} ({d.file_type.toUpperCase()})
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

        {mode === 'analysis' && (
          <div className="w-full space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[#9CA3AF]">Target spreadsheet:</span>
              {spreadsheetFiles.length > 0 ? (
                <>
                  <select
                    value={targetSheetId ?? ''}
                    onChange={(e) => setTargetSheetId(e.target.value ? Number(e.target.value) : null)}
                    disabled={blocked}
                    aria-label="Target spreadsheet"
                    className="max-w-xs truncate rounded-lg border border-[#262B38] bg-[#09090B] px-2.5 py-1 text-xs text-white outline-none focus:border-[#3B82F6]"
                  >
                    {spreadsheetFiles.map((d) => (
                      <option key={d.id} value={d.id}>
                        📊 {d.filename} ({d.file_type.toUpperCase()})
                      </option>
                    ))}
                  </select>

                  {schemaInfo?.sheets?.length > 1 && (
                    <div className="flex items-center gap-1.5">
                      <span className="text-[#9CA3AF]">Sheet:</span>
                      <select
                        value={selectedSheet || schemaInfo.active_sheet || ''}
                        onChange={(e) => setSelectedSheet(e.target.value)}
                        disabled={blocked}
                        aria-label="Excel worksheet"
                        className="max-w-[160px] truncate rounded-lg border border-[#262B38] bg-[#09090B] px-2 py-1 text-xs text-white outline-none focus:border-[#3B82F6]"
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
                    <span className="text-[11px] text-[#9CA3AF]">Reading schema…</span>
                  ) : schemaInfo ? (
                    <>
                      <span className="rounded-md border border-[#262B38] bg-[#09090B] px-2 py-0.5 text-[11px] text-[#9CA3AF]">
                        {schemaInfo.rows.toLocaleString()} rows × {schemaInfo.columns.length} cols
                      </span>
                      <button
                        type="button"
                        onClick={() => setShowSchema((v) => !v)}
                        className={`rounded-md border px-2 py-0.5 text-[11px] font-medium transition cursor-pointer ${
                          showSchema
                            ? 'border-[#3B82F6] bg-[#2563EB]/20 text-white'
                            : 'border-[#262B38] bg-[#09090B] text-[#60A5FA] hover:border-[#3B82F6] hover:text-white'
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
              <pre className="custom-scroll max-h-40 overflow-auto rounded-xl border border-[#262B38] bg-[#09090B] p-2.5 font-mono text-[11px] leading-relaxed text-[#F4F4F5]">
                {schemaInfo.schema}
              </pre>
            )}
          </div>
        )}
      </div>

      {/* Bottom Row: + Upload Button + Textarea + Send CTA */}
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
              title="Upload source (.pdf, .docx, .txt, .xlsx, .csv)"
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#262B38] bg-[#09090B] text-xl font-semibold leading-none text-white transition hover:border-[#3B82F6] hover:bg-[#2563EB] disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
            >
              {uploading ? (
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
              ) : (
                '+'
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
            e.target.style.height = `${Math.min(e.target.scrollHeight, 144)}px`
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              e.currentTarget.form?.requestSubmit()
            }
          }}
          className="custom-scroll min-w-0 flex-1 max-h-36 resize-none overflow-y-auto rounded-xl border border-[#262B38] bg-[#09090B] px-3.5 py-2.5 text-sm text-white outline-none placeholder:text-[#9CA3AF] focus:border-[#3B82F6] focus:ring-2 focus:ring-[#3B82F6]/30 disabled:cursor-not-allowed disabled:opacity-50"
        />

        <button
          type="submit"
          disabled={blocked || !text.trim() || (mode === 'analysis' && !targetSheetId)}
          className={`${btnPrimary} shrink-0 rounded-xl px-4 py-2.5`}
        >
          {sending
            ? mode === 'chat'
              ? 'Sending…'
              : 'Generating…'
            : 'Send'}
        </button>
      </div>
    </form>
  )
}
