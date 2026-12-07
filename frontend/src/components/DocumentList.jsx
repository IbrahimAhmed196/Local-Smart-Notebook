import { useState } from 'react'
import { btnGhost, btnPrimary, displayFileName, errorBox, inputCls } from '../ui.js'

const BADGE = {
  UPLOADED: 'bg-amber-500/15 text-amber-300 border border-amber-500/40',
  QUEUED: 'bg-amber-500/15 text-amber-300 border border-amber-500/40',
  PROCESSING: 'bg-amber-500/15 text-amber-300 border border-amber-500/40',
  COMPLETED: 'bg-[#2563EB]/20 text-[#3B82F6] border border-[#3B82F6]/50 font-medium',
  FAILED: 'bg-red-500/15 text-red-300 border border-red-500/40',
}

const STATUS_LABEL = {
  UPLOADED: 'Processing',
  QUEUED: 'Processing',
  PROCESSING: 'Processing',
  COMPLETED: 'uploaded',
  FAILED: 'Failed',
}

const fmtSize = (b) => (b < 1024 * 1024 ? `${(b / 1024).toFixed(1)} KB` : `${(b / 1024 / 1024).toFixed(1)} MB`)

function DocItem({ d, selected, onSelectForChat, onReindex, onDownload, onDelete, onCheck, onSave, onInfographic }) {
  const [editing, setEditing] = useState(false)
  const [name, setName] = useState(d.filename)
  const [desc, setDesc] = useState(d.description || '')
  const [saving, setSaving] = useState(false)
  const [reindexing, setReindexing] = useState(false)

  const save = async (e) => {
    e.preventDefault()
    setSaving(true)
    const patch = { description: desc.trim() || null }
    if (name.trim() && name.trim() !== d.filename) patch.filename = name.trim()
    const ok = await onSave(d, patch)
    setSaving(false)
    if (ok) setEditing(false)
  }

  const handleReindex = async () => {
    if (!onReindex || reindexing) return
    setReindexing(true)
    try {
      await onReindex(d)
    } finally {
      setReindexing(false)
    }
  }

  return (
    <li
      className={`rounded-lg border p-3 text-sm ${selected ? 'border-[#3B82F6] bg-[#2563EB]/12' : 'border-[#262B38] bg-[#161922]'
        }`}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="font-medium text-white break-all">{displayFileName(d.filename)}</p>
        <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs ${BADGE[d.status] || BADGE.UPLOADED}`}>
          {STATUS_LABEL[d.status] || d.status}
        </span>
      </div>
      <p className="text-xs text-[#9CA3AF] mt-0.5">
        {d.file_type.toUpperCase()} · {fmtSize(d.file_size)} · {new Date(d.uploaded_at).toLocaleString()}
      </p>
      {d.description && !editing && <p className="text-xs text-[#9CA3AF] mt-1">{d.description}</p>}
      {d.error && <p className="text-xs text-red-300 mt-1">{d.error}</p>}

      {editing ? (
        <form onSubmit={save} className="mt-2 space-y-2">
          <input value={name} onChange={(e) => setName(e.target.value)} className={inputCls} aria-label="File name" />
          <input value={desc} onChange={(e) => setDesc(e.target.value)} maxLength={1000} placeholder="Description" className={inputCls} />
          <div className="flex gap-2">
            <button disabled={saving} className={`${btnPrimary} py-1 text-xs`}>{saving ? 'Saving…' : 'Save'}</button>
            <button type="button" onClick={() => { setEditing(false); setName(d.filename); setDesc(d.description || '') }} className={`${btnGhost} py-1 text-xs`}>Cancel</button>
          </div>
        </form>
      ) : (
        <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs">
          {onSelectForChat && (
            <button type="button" onClick={() => onSelectForChat(d)} className="font-semibold text-[#3B82F6] hover:text-white">
              {selected ? '✓ Selected' : 'Select'}
            </button>
          )}
          {onReindex && d.status !== 'COMPLETED' && (
            <button type="button" disabled={reindexing} onClick={handleReindex} className="font-medium text-[#3B82F6] hover:text-white disabled:opacity-50">
              {reindexing ? 'Indexing…' : 'Retry Index'}
            </button>
          )}
          <button onClick={() => onDownload(d)} className="text-[#9CA3AF] hover:text-white">Download</button>
          {onInfographic && (
            <button type="button" onClick={() => onInfographic(d)} className="font-medium text-[#3B82F6] hover:text-white">
              🎨 Infographic
            </button>
          )}
          <button onClick={() => setEditing(true)} className="text-[#9CA3AF] hover:text-white">Edit</button>
          <button onClick={() => onCheck(d)} className="text-[#9CA3AF] hover:text-white">Check status</button>
          <button onClick={() => onDelete(d)} className="text-[#9CA3AF] hover:text-red-300">Delete</button>
        </div>
      )}
    </li>
  )
}

export default function DocumentList({
  docs,
  total,
  loading,
  error,
  filters,
  onFilters,
  selectedDocId,
  onSelectForChat,
  onReindex,
  onRefresh,
  onDownload,
  onDelete,
  onCheck,
  onSave,
  onInfographic,
}) {
  const [search, setSearch] = useState(filters.search || '')

  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <h3 className="text-sm font-medium text-white">Sources{docs ? ` (${total})` : ''}</h3>
        <button onClick={onRefresh} disabled={loading} className="text-xs text-[#9CA3AF] hover:text-white disabled:opacity-40">
          {loading ? 'Loading…' : 'Refresh'}
        </button>
      </div>

      <form onSubmit={(e) => { e.preventDefault(); onFilters({ ...filters, search: search.trim() }) }} className="flex gap-2 mb-2">
        <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search by file name" className={`${inputCls} min-w-0 flex-1 py-1.5`} />
        <button className={`${btnGhost} py-1.5 text-xs`}>Search</button>
      </form>

      {error && <p className={`${errorBox} mb-2`}>✕ {error}</p>}
      <ul className="space-y-2">
        {(docs || []).map((d) => (
          <DocItem
            key={`${d.id}-${d.filename}-${d.description}-${d.status}`}
            d={d}
            selected={selectedDocId === d.id}
            onSelectForChat={onSelectForChat}
            onReindex={onReindex}
            onDownload={onDownload}
            onDelete={onDelete}
            onCheck={onCheck}
            onSave={onSave}
            onInfographic={onInfographic}
          />
        ))}
      </ul>
    </div>
  )
}
