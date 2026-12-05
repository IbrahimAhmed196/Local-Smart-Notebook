import { useEffect, useRef, useState } from 'react'
import ChatInput from './ChatInput.jsx'
import MessageBubble from './MessageBubble.jsx'
import { btnGhost, errorBox } from '../ui.js'

export default function ChatWindow({
  notebook,
  conversation,
  messages,
  loading,
  error,
  sending,
  onSend,
  onRefresh,
  onUpload,
  uploading,
  uploadingName,
  accept,
  docs,
  selectedDocId,
  onSelectDoc,
  docCount,
  documents,
}) {
  const endRef = useRef(null)
  const [panelOpen, setPanelOpen] = useState(false)
  useEffect(() => { setPanelOpen(false) }, [notebook?.id])
  useEffect(() => { endRef.current?.scrollIntoView({ block: 'end' }) }, [messages, conversation?.id])

  const selectedDoc = (docs || []).find((d) => d.id === selectedDocId) || null

  return (
    <section className="flex-1 min-w-0 flex flex-col">
      <div className="flex-1 overflow-y-auto px-4 py-6">
        <div className="mx-auto max-w-2xl space-y-3">
          {!notebook && <p className="text-mauve-200">Select or create a notebook in the sidebar.</p>}

          {notebook && (
            <div className="flex items-start justify-between gap-3 pb-2">
              <div className="min-w-0">
                <h2 className="text-xl font-semibold truncate">{conversation ? conversation.title : notebook.title}</h2>
                <p className="text-xs text-mauve-200">
                  {conversation
                    ? `Chat #${conversation.id} · ${messages.length} message${messages.length === 1 ? '' : 's'} stored on the server`
                    : `Notebook: ${notebook.title}`}
                </p>
              </div>
              {conversation && (
                <button onClick={onRefresh} disabled={loading} className={`${btnGhost} shrink-0 py-1 text-xs`}>
                  {loading ? 'Loading…' : 'Reload'}
                </button>
              )}
            </div>
          )}

          {error && <p className={errorBox}>✕ {error}</p>}

          {uploading && (
            <div className="rounded-xl border border-mauve-600 bg-mauve-950 px-4 py-3 text-xs text-mauve-100 flex items-center gap-2.5">
              <span className="h-3.5 w-3.5 shrink-0 animate-spin rounded-full border-2 border-white border-t-transparent" />
              <span>
                Uploading, chunking &amp; embedding{' '}
                <strong className="text-white">{uploadingName || 'document'}</strong> into ChromaDB…
              </span>
            </div>
          )}

          {notebook && !conversation && (
            <p className="text-sm text-mauve-200 border border-dashed border-mauve-700 rounded-xl px-4 py-6 text-center">
              Upload a file with <strong>+</strong> (it is chunked, embedded, and saved in ChromaDB), then ask a question below.
            </p>
          )}

          {conversation && messages.length === 0 && !loading && (
            <p className="text-sm text-mauve-200 text-center py-6">No messages yet.</p>
          )}

          {messages.map((m) => <MessageBubble key={m.id} message={m} />)}
          <div ref={endRef} />
        </div>
      </div>

      <div className="relative border-t border-mauve-800 bg-black px-4 py-3">
        {panelOpen && documents && (
          <div className="absolute inset-x-4 bottom-full mb-2 mx-auto max-w-2xl max-h-[60vh] overflow-y-auto rounded-2xl border border-mauve-700 bg-black p-4 shadow-lg shadow-black">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-semibold text-white"><span className="text-mauve-300">▍</span>Documents</h2>
              <button type="button" onClick={() => setPanelOpen(false)} aria-label="Close" className="text-mauve-300 hover:text-white">✕</button>
            </div>
            {documents}
          </div>
        )}
        <div className="mx-auto max-w-2xl space-y-2">
          <ChatInput disabled={!notebook} sending={sending} onSend={onSend}
            onUpload={onUpload} uploading={uploading} accept={accept}
            placeholder={
              !notebook
                ? 'Select a notebook first'
                : selectedDoc
                  ? `Ask a question about "${selectedDoc.filename}"… (Enter to send)`
                  : 'Ask a question about your uploaded documents… (Enter to send)'
            } />
          <div className="flex flex-wrap items-center justify-between gap-2">
            {notebook && docs && docs.length > 0 ? (
              <div className="flex min-w-0 items-center gap-2 text-xs text-mauve-200">
                <label htmlFor="rag-file-select" className="shrink-0 text-mauve-300">
                  Target file:
                </label>
                <select
                  id="rag-file-select"
                  value={selectedDocId ?? ''}
                  onChange={(e) => onSelectDoc?.(e.target.value ? Number(e.target.value) : null)}
                  disabled={sending}
                  className="max-w-xs truncate rounded-md border border-mauve-700 bg-black px-2 py-1 text-xs text-white outline-none focus:border-mauve-300"
                >
                  <option value="">All files in notebook ({docs.length})</option>
                  {docs.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.filename} (#{d.id} · {d.status === 'COMPLETED' ? 'Indexed' : d.status})
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <span className="text-xs text-mauve-300">
                {notebook ? 'No files uploaded yet — click + to upload & index a file.' : ''}
              </span>
            )}

            {notebook && (
              <button type="button" onClick={() => setPanelOpen((o) => !o)} aria-expanded={panelOpen}
                className="shrink-0 rounded-md border border-mauve-700 px-2 py-1 text-xs font-medium text-mauve-100 hover:border-mauve-300 hover:bg-mauve-800">
                Documents{docCount != null ? ` (${docCount})` : ''}
              </button>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}
